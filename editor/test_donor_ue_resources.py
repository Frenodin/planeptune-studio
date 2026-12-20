"""Synthetic tests for the cooked UE4 registry and auxiliary resources."""
from io import StringIO
import json
from struct import pack
from types import SimpleNamespace
import unittest

from donor_ue_data import ue_rows
from donor_ue_preview import serve
from donor_ue_registry import PATH,Registry,_GUID
from donor_ue_resources import resource_rows
from donor_ue_search import search_rows
from donor_ue_shader import shader_rows
from four_go import ARCHIVE


def string(text):
    raw = text.encode("ascii")+b"\0"
    return pack("<i",len(raw))+raw


def registry(reciprocal=True):
    data = _GUID+pack("<II",1,2)
    for name in ("One","Two"):
        path = "/Game/Test/"+name
        keys = (path+"."+name,"/Game/Test","Sample","None",path,name)
        data += b"".join(string(k) for k in keys)
        data += pack("<i",1)+string("Description")+string(name)+pack("<iii",1,0,10)
    data += pack("<4i",1,0,0,1)
    data += pack("<3i",0,0,int(reciprocal))+(pack("<i",0) if reciprocal else b"")
    return data


def source(raw):
    keys = [PATH,"Test/One.uasset","Test/Two.uasset"]
    return SimpleNamespace(rows={k:(i+2,0,len(raw),b"") for i,k in enumerate(keys)},
                           read=lambda path:raw,game=13)


def search(index="1"):
    table = pack("<I",2)
    for i,name in enumerate(("Name","Example")):
        table += pack("<IIb",i,8,0)+string("")+string("")+string(name)
    data = pack("<II",2,len(table))+table
    return "".join(chr(b+1) for b in data)+json.dumps({"0":index})


def shader():
    # A header and a pair of descriptor words suffice. There is no executable shader.
    dxbc = b"DXBC"+bytes(16)+pack("<4I",1,52,1,36)+b"SHDR"+pack("<3I",8,0x40,2)
    optional = b"p\5\0\0\0\0\0u\4"+bytes(5)+b"\x0f"
    resources = bytes(24)+dxbc+optional
    name = string("Example")
    data = string("None")*2+bytes(20)+name+bytes(20)+pack("<3I",3,5,0)+string("None")
    data += pack("<3I",3,5,len(resources))+resources+bytes(28)
    return b"BMSG"+pack("<I",1)+name+pack("<I",12+len(name)+len(data))+data+bytes(4)


class RegistryTests(unittest.TestCase):
    def test_select_and_follow_all_levels(self):
        src = source(registry())
        head,one,two = ue_rows(src,ARCHIVE,PATH+"#2",2)
        self.assertIn("assets = 2",head["fields"])
        asset,tag,edge = ue_rows(src,ARCHIVE,one["link"],2)
        self.assertEqual(asset["link"],"Test/One.uasset")
        self.assertEqual(tag["kind"],"RegistryTag")
        self.assertEqual(edge["link"],two["link"])
        target,_,rev = ue_rows(src,ARCHIVE,two["link"],2)
        self.assertEqual(target["link"],"Test/Two.uasset")
        self.assertEqual(rev["link"],one["link"])
        for bad in (one["link"]+"x",one["link"].replace("One","Two"),PATH+"#3"):
            with self.assertRaises(ValueError):
                list(ue_rows(src,ARCHIVE,bad,2))

    def test_registry_protocol_recovers_from_bad_name(self):
        src = source(registry())
        name = "ue4/2/registry/0/One.asset"
        stream = StringIO()
        serve(src,ARCHIVE,PATH+"#2",2,["Registry_Sample","#DATA\t"+name+"x",
                                       "#LOCATE\t"+name,"#DATA\t"+name],stream)
        result = stream.getvalue().split("#END\n")
        self.assertIn("#TYPE\tRegistry_Sample\t2",result[0])
        self.assertIn(name,result[1])
        self.assertTrue(result[2].startswith("#ERROR"))
        self.assertEqual(json.loads(result[3]),"Registry_Sample")
        self.assertEqual(json.loads(result[4])[0]["link"],"Test/One.uasset")

    def test_no_phantom_reverse_dependencies(self):
        raw = registry(False)
        index = Registry(source(raw),raw,2)
        self.assertEqual(index.unpaired,{(0,1)})
        self.assertEqual(len(list(index.rows(index.assets[1].address))),2)
        for data in (raw[:-1],raw+b"\0",raw[:-16]+pack("<i",-1)+raw[-12:]):
            with self.assertRaises(ValueError):
                Registry(source(data),data,2)

    def test_search_text_directory(self):
        head,item = search_rows(search(),12)
        self.assertEqual(head["kind"],"FindInBlueprints")
        self.assertIn("Example",item["fields"])
        with self.assertRaises(ValueError):
            list(search_rows(search("5"),12))
        with self.assertRaises(ValueError):
            list(search_rows(search()[:16],12))


class ResourceTests(unittest.TestCase):
    def test_shader_directory_and_cross_checks(self):
        path = "Engine/GlobalShaderCache-PCD3D_SM4.bin"
        raw = shader()
        head,entry = shader_rows(raw,path)
        self.assertEqual(entry["kind"],"PixelShader")
        self.assertIn("4.0",entry["fields"])
        with self.assertRaises(ValueError):
            list(shader_rows(raw,path.replace("SM4","SM5")))
        with self.assertRaises(ValueError):
            list(shader_rows(raw[:-1],path))
        with self.assertRaises(ValueError):
            list(shader_rows(raw.replace(b"DXBC",b"ABCD"),path))

    def test_config_preserves_duplicates_and_unicode_offsets(self):
        src = source(b"")
        body = "[One]\r\n+Test=Я\r\n-Test=Z\r\nApi_Key=private\r\n"
        raw = body.encode("utf-16")
        _,group,first,last,sensitive = resource_rows(src,"Test.ini",raw)
        self.assertEqual(group["offset"],2)
        self.assertEqual(last["offset"],len(body.split("-Test")[0].encode("utf-16")))
        self.assertIn("Я",first["fields"])
        self.assertNotIn("private",sensitive["fields"])
        self.assertEqual(len(list(resource_rows(src,"BaseEditorLayout.ini",b""))),1)

    def test_versioned_parameter_and_plugin_links(self):
        src = source(b"")
        text = b"[CookSettings]\nVersionedIniParams=Engine:Test:Name:/Game/Test/One.One\n"
        result = list(resource_rows(src,"CookedIniVersion.txt",text))
        self.assertEqual(result[-1]["link"],"Test/One.uasset")
        src.rows["Plugins/Test.uplugin"] = (4,)
        body = b'{"FileVersion":3,"Plugins":[{"Name":"Test","Enabled":true}]}'
        _,plugin = resource_rows(src,"Sample.uproject",body)
        self.assertEqual(plugin["link"],"Plugins/Test.uplugin")

    def test_keyvalues_and_tps_bounds(self):
        src = source(b"")
        raw = b'group {\n "first" "value"\n}\n'
        group,item = resource_rows(src,"test.vdf",raw)
        self.assertIn("value",item["fields"])
        with self.assertRaises(ValueError):
            list(resource_rows(src,"test.vdf",raw[:-2]))
        _,item = resource_rows(src,"test.tps",b"<TpsData><Name>Example</Name></TpsData>")
        self.assertIn("Example",item["fields"])
        with self.assertRaises(ValueError):
            list(resource_rows(src,"test.tps",b"<!DOCTYPE test><TpsData/>"))


if __name__=="__main__":
    unittest.main()

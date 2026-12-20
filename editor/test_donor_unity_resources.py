"""Synthetic fixtures for Unity resource addresses, shader variants and managed metadata."""
import base64
from struct import pack,pack_into
from types import SimpleNamespace as NS
import unittest

from donor_unity_address import Locations
from donor_unity_fields import field_rows,_Data,_style_sheet
from donor_unity_metadata import Metadata,_TABLES
from donor_unity_resources import resident
from donor_unity_shader import _parameters,_Reader,dxbc,shader_rows
from donor_unity_startup import collation,_settings,_config,_xml


def aligned(text):
    raw = text.encode("utf8")
    return pack("<I",len(raw))+raw+bytes(-len(raw)%4)


class AddressTests(unittest.TestCase):
    def test_primary_alias_bucket(self):
        def enc(data):
            return base64.b64encode(data).decode()
        doc = dict(m_InternalIds=["Texture"],m_ProviderIds=["Resources"],m_resourceTypes=[{}],
                   m_KeyDataString=enc(pack("<IBI3sBi",2,0,3,b"tex",4,-8)),
                   m_BucketDataString=enc(pack("<7I",2,4,1,0,12,1,0)),
                   m_EntryDataString=enc(pack("<8i",1,0,0,-1,0,-1,0,0)),
                   m_ExtraDataString="")
        info = Locations(doc).full(0)
        self.assertEqual(info["aliasNames"],["tex",-8])
        doc["m_BucketDataString"] = enc(pack("<7I",2,4,1,0,12,1,1))
        with self.assertRaises(ValueError):
            Locations(doc)

    def test_sub_assets_and_missing_id(self):
        objects = {41:object(),42:object()}
        manager = NS(assets_file=NS(externals=[NS(name="local")]))
        refs = [("asset",dict(m_FileID=1,m_PathID=i)) for i in objects]
        catalog = NS(_legacy_resources=(manager,refs),assets={"local":NS(objects=objects)})
        self.assertEqual(resident(catalog,"Asset"),list(objects.values()))
        del objects[41]
        with self.assertRaises(ValueError):
            resident(catalog,"Asset")

    def test_deep_lists_and_long_text(self):
        items = list(field_rows("value","Test",0,[{"deep":list(range(130))}]*4100))
        self.assertIn("[4099]",items[-1]["fields"])
        self.assertIn("129",items[-1]["fields"])
        text = "a"*70000+"tail"
        parts = list(field_rows("value","Test",0,text))
        self.assertEqual("".join(p["fields"] for p in parts),'"'+text+'"')


class ShaderTests(unittest.TestCase):
    def test_dxbc_validates_offsets(self):
        data = bytearray(b"DXBC"+bytes(16)+pack("<4I4sIII",1,52,1,36,b"SHEX",8,0x10050,2))
        self.assertEqual(dxbc(data),[dict(name="SHEX",offset=36,bytes=8,stage=1,model="5.0")])
        pack_into("<I",data,32,40)
        with self.assertRaises(ValueError):
            dxbc(data)

    def test_parameter_table(self):
        data = pack("<I",1)+aligned("Test")+pack("<II",128,1)+aligned("value")
        data += pack("<6iII",0,1,4,0,0,64,0,1)+aligned("texture")+pack("<4I",0,3,7,4)
        blocks,bindings = _parameters(_Reader(data))
        self.assertEqual(blocks[0][2],[("value",0,1,4,0,0,64)])
        self.assertEqual(bindings,[("texture",0,3,7,4)])
        with self.assertRaises(ValueError):
            _parameters(_Reader(data[:-4]))

    def test_one_shader_variant(self):
        import lz4.block
        dx = b"DXBC"+bytes(16)+pack("<4I4sIII",1,52,1,36,b"SHEX",8,0x10050,2)
        raw = pack("<7i",202012090,16,1,0,0,1,1)+aligned("OPTION")
        raw += pack("<I",len(dx)+38)+bytes(38)+dx+bytes(2)+pack("<II",0,0)
        params = pack("<7i",202012090,1,0,0,0,0,0)
        block = pack("<7I",2,28,len(params),0,28+len(params),len(raw),0)+params+raw
        compressed = lz4.block.compress(block,store_size=False)
        variant = dict(m_KeywordIndices=[0],m_BlobIndex=1,m_GpuProgramType=16)
        program = dict(m_PlayerSubPrograms=[[variant]],m_ParameterBlobIndices=[[0]])
        shader = dict(m_KeywordNames=["OPTION"],m_KeywordFlags=[1],m_Name="Inline",
                      m_SubShaders=[dict(m_Passes=[dict(progVertex=program)])])
        tree = dict(platforms=[4],offsets=[[0]],compressedLengths=[[len(compressed)]],
                    decompressedLengths=[[len(block)]],compressedBlob=compressed,m_ParsedForm=shader)
        obj = NS(read_typetree=lambda:tree,byte_start=3)
        rows = list(shader_rows(obj))
        self.assertEqual(rows[-1]["kind"],"ShaderProgram")
        self.assertIn("OPTION",rows[-1]["text"])
        self.assertEqual(rows[-2]["kind"],"ShaderParameters")
        variant["m_KeywordIndices"] = [2]
        with self.assertRaises(ValueError):
            list(shader_rows(obj))


def miniature():
    parts = [b""]*31
    parts[2] = b"\0T\0A\0M\0\0"
    parts[5] = pack("<5iI4H",5,0,20,-1,-1,1,0,0,0,0)
    parts[19] = pack("<7iI8i8H2I",1,0,20,-1,-1,20,-1,0,-1,0,-1,-1,-1,-1,-1,-1,1,0,0,0,0,0,0,0,0,1)
    parts[20] = pack("<7iI2i",3,0,0,1,-1,0,-1,1,0,0)
    parts[21] = pack("<iI14i",0,1,-1,0,3,0,*([0]*10))
    parts[25] = pack("<II",0,0)
    body = bytearray(256)
    pack_into("<II",body,0,0xfab11baf,29)
    for i,chunk in enumerate(parts):
        pack_into("<II",body,8+8*i,len(body),len(chunk))
        body.extend(chunk)
    return body


class StartupTests(unittest.TestCase):
    def test_metadata_ownership_and_selection(self):
        data = Metadata(miniature())
        self.assertEqual(len(_TABLES),31)
        entry = data.path(0,19,0)
        self.assertEqual(entry,"unity/0/md/0/TypeDefinition/T.asset")
        rows = list(data.detail(0,entry))
        self.assertEqual([r["text"] for r in rows],["T","M"])
        self.assertIn("returnTypeName = ",rows[1]["fields"])
        self.assertEqual(data.decode_path(0,rows[1]["link"]),(5,0))
        with self.assertRaises(ValueError):
            data.decode_path(1,entry)
        with self.assertRaises(ValueError):
            data.decode_path(0,entry.replace("T.asset","X.asset"))

    def test_reject_inconsistent_owner_and_extent(self):
        raw = miniature()
        obj = Metadata(raw)
        pack_into("<i",raw,obj.offset(5,0)+4,1)
        with self.assertRaises(ValueError):
            Metadata(raw)
        with self.assertRaises(ValueError):
            Metadata(miniature()[:-1])

    def test_managed_collation(self):
        label = b"collation.core.bin"
        data = b"\3"+(pack("<I",2)+bytes([1,2]))*5
        raw = pack("<IIII",12+len(label),1,len(data),len(label))+label+data
        self.assertEqual(len(list(collation(raw))),6)
        with self.assertRaises(ValueError):
            list(collation(raw[:-1]))

    def test_config_settings_and_xml(self):
        settings = list(_settings(b"UNX0"+pack("<I",2)+bytes(56)))
        self.assertEqual((len(settings),settings[-1]["offset"]),(15,60))
        entries = list(_config(b"k=0\r\nk=1"))
        self.assertEqual([r["offset"] for r in entries],[0,5])
        self.assertEqual(len(list(_xml(b'<linker><assembly fullname="A"/></linker>'))),2)
        with self.assertRaises(ValueError):
            list(_xml(b"<!DOCTYPE linker><linker/>"))

    def test_tmp_styles_cross_check(self):
        body = bytes(28)+aligned("Sheet")+pack("<I",1)+aligned("style")+pack("<i",2)
        body += aligned("A")+aligned("B")+(pack("<4I",1,65,1,66))*2
        self.assertEqual(_style_sheet(_Data(body))["styles"][0]["closingDefinition"],"B")
        with self.assertRaises(ValueError):
            _style_sheet(_Data(body[:-4]+pack("<I",65)))


if __name__=="__main__":
    unittest.main()

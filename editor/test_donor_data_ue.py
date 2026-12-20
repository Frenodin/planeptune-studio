"""Synthetic UE4 package, tag and local resource checks."""
from io import BytesIO
from struct import pack, pack_into
import unittest
from unittest.mock import Mock

from donor_ue_data import Package, Properties, _locres, package
from four_go import ARCHIVE, FourGO, LARGE_MESH


def string(text, wide=False):
    data = (text+"\0").encode("utf-16-le" if wide else "utf-8")
    return pack("<i", -len(data)//2 if wide else len(data))+data


WORDS = ["None","/Script/CoreUObject","Class","DataTable","Group","RowStruct","ObjectProperty",
         "example","Name","StrProperty","List","ArrayProperty","NameProperty","ABC"]


def ref(key):
    return pack("<ii", WORDS.index(key), 0)


def build(version=0, levels=(), custom=0):
    def prop(key, typ, value, subtype=""):
        guid = b"\0" if not version or version >= 503 else b""
        return ref(key)+ref(typ)+pack("<ii",len(value),0)+(ref(subtype) if subtype else b"")+guid+value
    data = prop("RowStruct","ObjectProperty",pack("<i",-1))+ref("None")+pack("<ii",0,1)
    data += ref("example")+prop("Name","StrProperty",string("Б",True))
    data += prop("List","ArrayProperty",pack("<i",2)+ref("ABC")+ref("example"),"NameProperty")+ref("None")
    shift = custom*20
    level_names = b"".join(string(v) for v in levels)
    pre = bytearray(185+shift+len(level_names))
    names = b"".join(string(k)+(bytes(4) if not version or version >= 504 else b"") for k in WORDS)
    imp = len(pre)+len(names)
    exp = imp+28
    deps = exp+(68 if version == 482 else 72)
    start = deps+8
    pack_into("<Iiiiii",pre,0,0x9e2a83c1,-6,0,version,0,custom)
    pack_into("<i",pre,24+shift,start)
    pre[28+shift:37+shift] = string("None")
    pack_into("<9i",pre,41+shift,len(WORDS),len(pre),0,0,1,exp,1,imp,deps)
    pack_into("<i",pre,157+shift,len(levels))
    pre[161+shift:161+shift+len(level_names)] = level_names
    pack_into("<q",pre,len(pre)-16,start+len(data))
    raw = pre+names+ref("/Script/CoreUObject")+ref("Class")+pack("<i",0)+ref("DataTable")
    raw += pack("<3i",-1,0,0)+ref("Group")+pack("<3i",1,len(data),start)
    raw += bytes(deps-len(raw))+pack("<ii",1,-1)+data+pre[:4]
    return raw


class UEDataTests(unittest.TestCase):
    def test_tables_nested_names_and_versioned_layouts(self):
        for version in (0,482,498,504,505):
            raw = build(version, ("/Game/Level",), 1 if version == 505 else 0)
            pkg = Package(raw)
            self.assertEqual(pkg.levels,["/Game/Level"])
            obj, = pkg.exports
            self.assertEqual((obj.name,obj.kind,obj.dependencies), ("Group","DataTable",(-1,)))
            key, pos, row, refs = next(Properties(pkg).rows(obj))
            self.assertGreater(pos,obj.offset)
            self.assertEqual((key,row,refs), ("example",{"Name":"Б","List":["ABC","example"]},[]))

    def test_reject_bad_dependency_outer_and_serialized_size(self):
        original = build()
        pkg = Package(original)
        for pos, value in ((pkg.exports[0].position+24, 1 << 20), (pkg.imports[0].position+16, -2),
                           (pkg.start-4,9), (24,len(original)+1)):
            data = original.copy()
            pack_into("<i",data,pos,value)
            with self.assertRaises(ValueError):
                Package(data)

    def test_row_size_checked_against_export(self):
        data = build()
        start = data.index(ref("List")+ref("ArrayProperty"))
        pack_into("<i",data,start+16,1 << 20)
        pkg = Package(data)
        with self.assertRaises(ValueError):
            list(Properties(pkg).rows(pkg.exports[0]))

    def test_material_name_and_curve_width(self):
        pkg = Package(build())
        payload = pack("<ii5i",0,0,1,1,0,0,0)+ref("ABC")+pack("<If",1,0.5)
        pkg.raw = payload
        result = Properties(pkg).material("ScalarMaterialInput",0,len(payload))["ScalarMaterialInput"]
        self.assertEqual((result["expression"],result["constant"]),("ABC",(0.5,)))
        with self.assertRaises(ValueError):
            Properties(pkg).material("ScalarMaterialInput",0,len(payload)-1)
        pkg.raw = pack("<3B6f",1,2,3,4,5,6,7,8,9)
        self.assertEqual(Properties(pkg).native("RichCurveKey",0,27)[-1],9)

    def test_locres_keeps_index_and_hash(self):
        data = pack("<i",1)+string("UI")+pack("<i",1)+string("demo",True)+pack("<I",9)+string("ОК",True)
        row, = _locres(data)
        self.assertEqual((row["key"],row["text"]), ("demo","ОК"))
        self.assertIn("00000009",row["fields"])
        for blob in (data[:-1], data+b"x"):
            with self.assertRaises(ValueError):
                list(_locres(blob))

    def test_archive_ordinal_must_match(self):
        src = Mock(rows={"A.uasset":(1,0,0,b"")})
        with self.assertRaises(ValueError):
            package(src,ARCHIVE,"A.uasset#1",2)
        src.read.assert_not_called()

    def test_size_exception_is_scoped_and_header_checks_still_apply(self):
        source = FourGO.__new__(FourGO)
        source.pak = Mock()
        source.pak.open.return_value = BytesIO(bytes(53))
        source.rows = {k:(1,0,33 << 20,bytes(20)) for k in (LARGE_MESH, "Other.uasset")}
        with self.assertRaises(ValueError):
            source.read("Other.uasset")
        source.pak.open.assert_not_called()
        with self.assertRaises(ValueError):
            source.read(LARGE_MESH)
        source.pak.open.assert_called_once_with("rb")

"""Synthetic fixtures for the Unity data viewer. No game files or SDK required."""
from struct import pack
from types import SimpleNamespace
import unittest

from donor_cri_data import bank_rows
from donor_structured import data_rows
from donor_unity_data import _array_rows, _atlas_rows, _motion_values, _script, script_rows


def utf(value):
    strings = b"Bank\0Id\0"
    start = 32+5-8
    return (pack(">4sIHHIIIHHI", b"@UTF", start+4+len(strings), 1, start, start+4, start+4+len(strings),
                 0, 1, 4, 1)+pack(">BII",0x54,5,value)+strings)


class UnityDataTests(unittest.TestCase):
    def test_asset_keeps_local_cab_when_pointer_registers_another_file(self):
        from unittest.mock import patch
        from donor_unity_data import _asset
        registry = {}
        class Local:
            is_dependency = False
            @property
            def container(self):
                registry["attached"] = SimpleNamespace(is_dependency=False, container={"cue": None})
                return {"cue": SimpleNamespace(m_FileID=0, deref=lambda: "local sound bank")}
        registry["local"] = Local()
        registry["dep"] = SimpleNamespace(is_dependency=True, container={"cue": None})
        src = SimpleNamespace(ids={"Sound": 2},links={2:[3]},container_key=lambda _: "cue")
        with patch("donor_unity_data._pc_bundle",return_value=SimpleNamespace(assets=registry.values())):
            self.assertEqual(_asset(src,"Sound"),["local sound bank"])
        self.assertIn("attached",registry)

    def test_scenario_with_bom_double_cr_and_real_offsets(self):
        for sep in ("\t", ";"):
            prefix = ("\ufeffeSTART"+sep+"\r\r\n").encode("utf-8")
            values = ["eTALK_SET_ALL","1","2","3","000456","A","B"]+[""]*5+["一","line\\n2"]+[""]*7
            raw = prefix+sep.join(values).encode("utf-8")
            op, msg = script_rows(raw, 400, 6, "demo")
            self.assertEqual((op["kind"], op["offset"]), ("OP",403))
            self.assertEqual((msg["key"],msg["kind"],msg["offset"]), ("000456","dialogue",400+len(prefix)))
            self.assertIn("A  一", msg["text"])
            self.assertIn("B  line\\n2", msg["text"])
            self.assertIn("[20]", msg["fields"])

    def test_two_switch_scenario_layouts(self):
        for sep, languages in ((",",4), (";",5)):
            values = ["eTALK_SET_ALL","1","0","123","X"]+[""]*(languages-1)+["Z"]+[""]*(languages+1)
            msg, = script_rows(sep.join(values).encode(), 0, 18, "demo")
            self.assertEqual((msg["key"],msg["kind"]),("123","dialogue"))
            self.assertIn("X  Z",msg["text"])

    def test_named_skit_columns_and_blank_commands(self):
        raw = b"command;voice_no;name_eng;msg_eng;\nWIPE_TALK;001;X;Greetings;\nNEXT;;;;\n"
        header, msg, op = script_rows(raw, 0, 7, "demo")
        self.assertEqual((header["kind"],msg["key"],op["kind"]), ("CSV","001","OP"))
        self.assertIn("X  Greetings",msg["text"])
        self.assertIn("msg_eng",msg["fields"])

    def test_textasset_binary_validation(self):
        raw = pack("<I",3)+b"abc\0"+pack("<I",4)+b"\xff\x01\x00\x02"
        obj = SimpleNamespace(byte_start=40, get_raw_data=lambda:raw)
        self.assertEqual(_script(obj), ("abc",b"\xff\x01\x00\x02",52))
        raw = raw[:-1]
        with self.assertRaises(ValueError):
            _script(obj)

    def test_utf_offsets_and_bad_layout(self):
        raw = utf(123)
        row, = bank_rows(raw, base=100)
        self.assertEqual((row["kind"],row["key"],row["offset"]), ("Bank","123",137))
        for bad in (raw[:-1], raw[:26]+b"\0\1"+raw[28:], raw[:33]+b"\xff"*4+raw[37:]):
            with self.assertRaises(ValueError):
                list(bank_rows(bad))

    def test_route_grid_and_motion_arrays_keep_the_last_entry(self):
        rows = list(_array_rows("Route", "groups", [{"ix":i,"flag":1} for i in range(260)], 5, "T"))
        self.assertEqual(len(rows),3)
        self.assertIn("[259,1]",rows[-1]["fields"])
        data = {"inputdata":{f"param_int_{i}_":i for i in range(1,6)}}
        values = _motion_values(data)
        self.assertEqual(values["inputdata"]["param_int_[1..5]_"], [1,2,3,4,5])
        self.assertIn("param_int_1_",data["inputdata"])

    def test_empty_atlas_and_missing_page_are_distinct(self):
        data = {"m_PackedSprites":[], "m_PackedSpriteNamesToIndex":[], "m_RenderDataMap":[]}
        obj = SimpleNamespace(assets_file=SimpleNamespace(objects={}), byte_start=12, path_id=67,
                              read_typetree=lambda:data)
        empty, = _atlas_rows(None,"",obj,"demo","metadata")
        self.assertIn("0 / 0", empty["fields"])
        data["m_PackedSprites"] = [dict(m_FileID=1,m_PathID=200)]
        data["m_PackedSpriteNamesToIndex"] = ["test"]
        data["m_RenderDataMap"] = [((None,3), dict(texture=dict(m_FileID=0,m_PathID=700)))]
        head, sprite, rect = _atlas_rows(None,"",obj,"demo","metadata")
        self.assertIn("1 / 1",head["fields"])
        self.assertIn("PathID 700",head["fields"])
        self.assertEqual((sprite["key"],sprite["text"]), ("200","test"))
        self.assertIn("700",rect["fields"])

    def test_index_must_match_archive_and_address(self):
        source = SimpleNamespace(game=6,names=["Assets/test.asset"],links={0:()})
        with self.assertRaises(ValueError):
            list(data_rows(source,"test","Assets/other.asset",0))
        source = SimpleNamespace(game=18,files={"test.bundle":(1,2)},loose=False)
        with self.assertRaises(ValueError):
            list(data_rows(source,"Other","test.bundle#0",0))
        with self.assertRaises(ValueError):
            list(data_rows(source,"RomFS","test.bundle#1",0))

"""Synthetic fixtures for the two PC Tamsoft action games."""
from struct import pack, pack_into
import unittest

import donor_action_combat as combat
import donor_action_parameters as params
import donor_action_shader as shader
import donor_action_ui as ui


def anime(game, ref=0):
    slots, groups = (119,20) if game == 8 else (224,36)
    name = pack("<II32sI2I",114,1,b"voice",0,0,0)
    lane = bytes(20)+pack("<8HI",1,0,0,0,0,0,0,0,42)
    row = pack("<8iI6f",0,*([-1]*7),1,0,20,1,0,0,0)
    events = pack("<I4x12xI",0xffffffff,1)
    events += pack("<If8i",1,4,ref,*([-1]*7))+bytes(40)
    return name+lane+row*slots+events+bytes(4*(groups-5+slots-1))+bytes(564)


def attack(game):
    pattern = pack("<5i",2,0,1,0,1)+pack("<5i",0,-1,0,0,0)*12
    pre = pack("<II",105,1)+pattern+bytes(4*8)+pack("<I",1)
    ref = 82 if game == 8 else 131
    cmd = pack("<I5i5f", 1,0,0,2,ref,1,0,0,-2,-2,-2)
    return pre+cmd+bytes(4*16)


class ActionCombatTests(unittest.TestCase):
    def test_motion_track_group_and_event_reference(self):
        for g in (8,9):
            b = anime(g)
            rows = list(combat._anime(b,16,g))
            refs = [r for r in rows if r["kind"] == "ANIME_EVENT"]
            self.assertEqual(len(refs),1)
            self.assertIn("voice",refs[0]["text"])
            self.assertIn("0000002A",next(r for r in rows if r["kind"]=="ANIME_SLOT")["fields"])
            for invalid in (anime(g,1),b[:-4],b+bytes(4)):
                with self.assertRaises(ValueError):
                    list(combat._anime(invalid,0,g))

    def test_attack_patterns_are_bound_to_actual_slots(self):
        for g in (8,9):
            b = attack(g)
            rows = list(combat._attack(b,100,"ATTACK",g,"example.cat/9#1"))
            self.assertEqual([r["kind"] for r in rows],["ATTACK","ATTACK_PATTERN","ATTACK_SLOT","ATTACK_COMMAND"])
            self.assertEqual(rows[2]["link"],"example.cat/9#1")
            self.assertIn("131" if g==9 else "82",rows[2]["text"])
            with self.assertRaises(ValueError):
                list(combat._attack(b[:12]+pack("<I",1)+b[16:],0,"ATTACK",g,None))
            with self.assertRaises(ValueError):
                list(combat._attack(b[:-1],0,"ATTACK",g,None))

    def test_ai_preserves_extra_and_missing_targets(self):
        header = pack("<I",101)+bytes(8812)+pack("<I",1)
        u = list(combat._ai(header+bytes(128),0,8))
        self.assertIn("declared = false",u[-1]["fields"])
        mt = list(combat._ai(header+bytes(128)+pack("<4i",5,15,5,-1),0,9))
        self.assertIn("missing = [15]",mt[-1]["fields"])
        with self.assertRaises(ValueError):
            list(combat._ai(header+bytes(288),0,9))


class ActionParameterTests(unittest.TestCase):
    def test_nested_target_extent(self):
        header = pack("<3I64s3I",1,8,2,b"focus",0,1,80)
        node = pack("<4I",3,1,0,16)+pack("<fI64s",2.5,4,b"hand")
        rows = list(params._nodes(header+node,32,"TARGET"))
        self.assertEqual(len(rows),2)
        self.assertEqual(rows[1]["offset"],120)
        self.assertIn("hand",rows[1]["text"])
        self.assertIn("2.5",rows[1]["fields"])
        with self.assertRaises(ValueError):
            list(params._nodes(header+node[:-4],0,"TARGET"))

    def test_face_slots_are_range_checked(self):
        b = pack("<4I8B",1,1,1,0,1,2,0,0,1,4,0,0)
        rows = list(params._facial(b+pack("<I",1)+bytes(4),45,None))
        self.assertEqual([r["kind"] for r in rows],["FACE_GROUP","FACE_GROUP","FACIAL"])
        with self.assertRaises(ValueError):
            list(params._facial(b+pack("<II",1,2),45,None))

    def test_character_map_padding_and_bounds(self):
        self.assertEqual(ui._glyph_slot(159),(0,159))
        self.assertEqual(ui._glyph_slot(160),(1,0))
        self.assertEqual(ui._glyph_slot(3743),(14,255))
        with self.assertRaises(ValueError):
            ui._glyph_slot(3744)
        blob = ("\r\n".join(["aあ"*8]*234)).encode("cp932")
        mapping = list(ui._mapping(blob))
        self.assertEqual(mapping[16],(26,"a"))
        self.assertEqual(len(mapping),3744)
        with self.assertRaises(ValueError):
            list(ui._mapping(blob[:-2]))

    def test_touch_names(self):
        b = pack("<II4fI",1,28,2,3,4,5,0)+b"button\0"
        row, = ui._touch(b,1024)
        self.assertIn("button",row["text"])
        self.assertIn("string = 1052",row["fields"])
        with self.assertRaises(ValueError):
            list(ui._touch(b[:-1],0))

    def test_shader_directories_validate_layout(self):
        b = bytearray(128)
        pack_into("<4s10I",b,0,b"GXP\0",0x3500501,128,0,0,0,0,0,0,1,24)
        pack_into("<4I",b,64,16,0x1404,1,5)
        b[80:85] = b"tint\0"
        rows = list(shader._gxp(b,100,"test",0))
        self.assertEqual([r["kind"] for r in rows],["GXP","GXP_PARAM"])
        self.assertEqual(rows[1]["offset"],164)
        self.assertIn("tint",rows[1]["text"])
        pack_into("<I",b,64,4096)
        with self.assertRaises(ValueError):
            list(shader._gxp(b,0,"test",0))
        with self.assertRaises(ValueError):
            list(shader._ctab(b,0,0))

    def test_direct3d_table(self):
        version = 0xfffe0300
        ctab = pack("<7I",28,28,version,0,28,0,30)+b"x\0vs_3_0\0"+bytes(3)
        token = (len(ctab)//4+1)<<16 | 65534
        b = pack("<II4s",version,token,b"CTAB")+ctab+pack("<I",65535)
        row, = shader._ctab(b,100,3)
        self.assertIn("vs_3_0",row["text"])
        self.assertEqual(row["offset"],100)
        with self.assertRaises(ValueError):
            list(shader._ctab(b[:-1],100,3))


if __name__ == "__main__":
    unittest.main()

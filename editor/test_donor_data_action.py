"""Synthetic CAT records and scripts."""
from struct import pack
from types import SimpleNamespace
import unittest

from donor_action_data import _names, _pool, _scenario, _script, dlc_info, filenames, subtitles


class ActionDataTests(unittest.TestCase):
    def test_three_serialized_filename_slots_and_game_link(self):
        raw = pack("<4I32sI4s",1,0,32,64,b"T",1,b"A")+bytes(124)
        raw += pack("<64s64s64sI",b"cos/demo.cat",b"alias",b"demo",17)
        source = SimpleNamespace(_structured_paths={"cos/demo.cat":["cos/demo.cat/body.tmd0#0","cos/demo.cat/11#0"]})
        line, = filenames(raw,source)
        self.assertEqual((line["key"],line["offset"],line["link"]),("A",52,"cos/demo.cat/body.tmd0#0"))
        self.assertIn("alias",line["fields"])
        self.assertIn("17",line["fields"])
        with self.assertRaises(ValueError):
            list(filenames(raw[:-1],source))

    def test_names_and_dlc(self):
        data = pack("<4I32s64s",1,0,32,64,b"T",b"reference")
        self.assertEqual(list(_names(data)),[(16,"T","reference")])
        info, = dlc_info(pack("<4I32s128s",1,32,1,128,b"A",b"Costume"))
        self.assertEqual(info["text"],"Costume")
        self.assertIn("A",info["fields"])

    def test_cp932_script_uses_the_actual_delimiter(self):
        raw = "{冒頭}\r\n{台詞：名：Name：First\n[second]：0045：0}".encode("cp932")
        a,b = _script(raw,100,8,{"冒頭":"START"})
        self.assertEqual(a["offset"],100)
        self.assertIn("START",a["text"])
        self.assertEqual(b["offset"],100+raw.index(b"{",1))
        self.assertEqual((b["key"],b["kind"]),("0045","dialogue"))
        self.assertIn("[second]",b["text"])
        msg, = _script("[台詞：Name：Hello：id：：0]".encode("cp932"),0,9,{})
        self.assertEqual(msg["key"],"id")
        with self.assertRaises(ValueError):
            list(_script(raw[:-1],0,8,{}))

    def test_text_pools_offsets_and_subtitles(self):
        data = pack("<5I",2,20,7,22,10)+b"a\0b\0"
        self.assertEqual(list(_pool(data)), [(20,7,"a"),(22,10,"b")])
        with self.assertRaises(ValueError):
            list(_pool(data[:-1]))
        msg, = subtitles(pack("<3I",1,12,16)+b"key\0line\0",500)
        self.assertEqual((msg["key"],msg["text"],msg["offset"]), ("key","line",512))

    def test_two_quest_layouts_and_tail(self):
        for game,width,desc in ((8,584,320),(9,744,432)):
            raw = bytearray(pack("<I",1)+bytes(width))
            raw[4:6] = b"Q1"
            raw[4+desc:8+desc] = b"task"
            raw[-1] = 171
            line, = _scenario(raw,412,game,"QUEST")
            self.assertEqual((line["key"],line["offset"]), ("Q1",416))
            self.assertIn("task",line["text"])
            self.assertIn("AB000000",line["fields"])
            with self.assertRaises(ValueError):
                list(_scenario(raw,412,17-game,"QUEST"))

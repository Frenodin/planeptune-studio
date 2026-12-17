import struct
import unittest
from rebirth import Install, Record
from sega_hard_girls import equipment, MODELS


def gbnl(rows, text=b""):
    data = b"".join(rows)
    trailer = bytearray(64)
    trailer[:4] = b"GBNL"
    struct.pack_into("<6I", trailer, 24, len(rows), len(rows[0]), 0, len(data), 0, len(data))
    return data+text+trailer


def outfit(item_id, model, hdd=False):
    data = bytearray(296)
    struct.pack_into("<I", data, 4, item_id)
    struct.pack_into("<H", data, 18 if hdd else 12, model)
    struct.pack_into("<H", data, 82 if hdd else 14, 1)
    struct.pack_into("<H", data, 160, 5 if hdd else 3)
    return data


class ShgTests(unittest.TestCase):
    def setUp(self):
        player = bytearray(1528)
        struct.pack_into("<H", player, 8, 2)
        player[14:21] = b"Neptune"
        struct.pack_into("<H", player, 60, 2)
        struct.pack_into("<I", player, 372, 1902)
        struct.pack_into("<I", player, 380, 3107)
        self.player = player
        self.normal, self.hdd = outfit(1902,5), outfit(3107,301,True)

    def decode(self, rows):
        return equipment(gbnl([self.player]), gbnl(rows,b"label\0"))

    def test_outfit_slots(self):
        hero, forms = self.decode([self.hdd, self.normal])
        self.assertEqual(hero, 2)
        self.assertEqual(forms["normal"]["mesh"], "model/chara/005/002.ism2")
        self.assertEqual(forms["hdd"]["portrait"], "picture/chara/trans/002.tid")
        self.assertEqual(forms["hdd"]["modelId"], 301)
        self.assertEqual(forms["hdd"]["meshArchive"], MODELS)

    def test_rejects_missing_or_ambiguous_processor(self):
        for items in ([self.normal], [self.normal,self.hdd,self.hdd], [self.normal,outfit(3107,315,True)]):
            with self.assertRaises(ValueError):
                self.decode(items)

    def test_rejects_wrong_player(self):
        self.player[8] = 1
        with self.assertRaises(ValueError):
            self.decode([self.normal,self.hdd])

    def test_distinct_language_addons_and_duplicate_paths(self):
        game = Install.__new__(Install)
        rows = [Record(archive,1,"model",8,8,308) for archive in
                (MODELS,"data/GAME200001.pac","DLC_EN/a.pac","DLC_JP/a.pac","DLC_CN/a.pac")]
        game.entries = {"model":rows}
        self.assertEqual([r.dlc for r in rows], [False,False,True,True,True])
        self.assertEqual(game.choose("model",MODELS),rows[0])
        with self.assertRaises(ValueError):
            game.choose("model")


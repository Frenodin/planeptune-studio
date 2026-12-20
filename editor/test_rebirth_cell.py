"""Map selection in PC catalogues with duplicate base paths."""
from types import SimpleNamespace
import unittest

from rebirth import Record
from rebirth_preview import cell_entry


class CellSelectionTests(unittest.TestCase):
    path = "model/dungeon/map/0300/001/col_camera.ism2"

    def setUp(self):
        self.first = Record("data/GAME200000.pac", 5643, self.path, 10, 10, 128)
        self.second = Record("data/GAME200001.pac", 7604, self.path, 10, 10, 256)
        self.dlc = Record("DLC/01.pac", 7604, self.path, 10, 10, 512)
        self.source = SimpleNamespace(game=5, entries={self.path:[self.dlc,self.first,self.second]})

    def test_selects_both_base_archives_by_index(self):
        for expected in (self.first,self.second):
            entry = cell_entry(self.source,5,expected.index,self.path.upper())
            self.assertIs(entry,expected)

    def test_wrong_game_path_or_index_is_not_a_fallback(self):
        for game,index,path in ((4,5643,self.path),(5,123,self.path),(5,7604,"missing")):
            with self.assertRaisesRegex(ValueError,"Map ID"):
                cell_entry(self.source,game,index,path)

    def test_rejects_dlc_only_and_ambiguous_indices(self):
        duplicate = Record("data/GAME200002.pac", 7604, self.path, 10, 10, 384)
        for entries in ([self.dlc],[self.second,duplicate]):
            self.source.entries[self.path] = entries
            with self.assertRaisesRegex(ValueError,"Map ID"):
                cell_entry(self.source,5,7604,self.path)


if __name__=="__main__":
    unittest.main()

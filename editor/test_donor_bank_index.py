from pathlib import Path
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import donor_bank_index as bank


class CpkSelection(unittest.TestCase):
    def test_member_index_is_not_the_media_list_ordinal(self):
        members=[(0,"skip.bin",200,8,8),(1,"small.hca",210,8,12),(2,"a.hca",220,16,16),
                 (3,"cut.usm",0x90000000,12,12),(4,"empty.hca",260,0,0)]
        with patch.object(bank,"directory",return_value=members):
            items=list(bank.rows(None,"","",0))
        self.assertEqual([x["track"] for x in items],[None,None,2,3,None])
        self.assertEqual(items[3]["offset"],0x90000000)

    def test_switch_address_must_match_archive_and_id(self):
        src=SimpleNamespace(game=18,loose=False,files={"Data/Movie.CPK":(16,90)})
        with patch.object(bank,"switch_cpk",return_value=[]) as read:
            self.assertEqual(bank.directory(src,"RomFS","Data/Movie.CPK#0",0),[])
            for arc,name,num in (("x","Data/Movie.CPK#0",0),("RomFS","Data/Movie.CPK#1",0),
                                 ("RomFS","Data/Unknown.CPK#0",0),("RomFS","Data/Movie.CPK#0",-1)):
                with self.assertRaises(ValueError):
                    bank.directory(src,arc,name,num)
            self.assertEqual(read.call_count,1)

    def test_pc_no_file_access_for_wrong_id(self):
        src=SimpleNamespace(game=7,names=["a"],root=Path("data"),
                            extra=[(Path("data/Audio/Sound.CPK"),False,"Sound.CPK")])
        with self.assertRaises(ValueError):
            bank.directory(src,"Audio/Sound.CPK","Sound.CPK",0)
        with self.assertRaises(ValueError):
            bank.directory(src,"Unrelated.CPK","Sound.CPK",1)


if __name__=="__main__":
    unittest.main()

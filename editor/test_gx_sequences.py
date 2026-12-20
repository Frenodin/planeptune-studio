"""MSQP name resolution and native MTSQ marker and hold intervals."""
import base64
import struct
import unittest
from types import SimpleNamespace
from gx_sequences import chart,collect,describe,directory_rows,event_rows,groups,old_name,timeline
from viir_names import key


def track(game):
    head=struct.pack("<4I",9,32,1,16)+struct.pack("<32I",0xffffffff,144,*([0xffffffff]*30))
    row=struct.pack("<6I" if game==12 else "<I4BI",1,22,10,20,30,12)
    return head+row+struct.pack("<3I",0x80000001,4,6)


def listing(path):
    label=path.encode("ascii")+b"\0"
    return struct.pack("<13I",2,3,3,0,4,4,1,0,123,0x598a8375,0,0,len(label))+label


class SequenceTests(unittest.TestCase):
    def test_sparse_slots_compact_and_wide(self):
        for game in (12,21):
            data=track(game)
            self.assertEqual(timeline(data,game),(9,[(1,144,22,(10,20,30),
                                                     [(1,1,True),(4,6,False)])]))
            header,row=event_rows(data,game)
            self.assertIn("0x80000001",row["fields"])
            self.assertIn("4…6",row["fields"])
            view=chart(data,game)
            self.assertEqual((view["tracks"],view["frames"]),(1,10))
            curve,=view["channels"]
            self.assertEqual(struct.unpack("<10f",base64.b64decode(curve["values"])),
                             (0,1,0,0,1,1,1,0,0,0))

    def test_truncated_or_nonchronological(self):
        data=track(21)
        for pos,n in ((0,0),(4,33),(8,2),(12,0),(20,160),(144,2),(152,7),(156,1),(160,7),(164,10)):
            raw=bytearray(data)
            struct.pack_into("<I",raw,pos,n)
            with self.subTest(pos=pos),self.assertRaises(ValueError):
                timeline(raw,21)
        with self.assertRaises(ValueError):
            timeline(data[:-1],21)
        raw=struct.pack("<4I",3,32,0,0)+b"\xff"*128
        self.assertEqual(chart(raw,12)["channels"],[])

    def test_map_csh_identity_and_legacy_name(self):
        raw=listing("MODEL/CHARA/C001/MOTION/BASE/SEQUENCE/C001_02_01")
        label="MODEL_L/CHARA/C001/MOTION/BASE/SEQUENCE/C001_02_01"
        tab=[(0,len(raw),"msqp",0,0),(0,168,"mtsq",key(label),0x598a8375)]
        src=SimpleNamespace(game=21,archives={59:"arc"},starts={59:17},
            find=lambda i,kind,k:1 if (i,kind,k)==(59,"mtsq",key(label)) else None,
            table=lambda i:("arc",tab),register=lambda i:None,
            name=lambda i,j:f"059/{label}.mtsq#1",
            resolve=lambda *args:(59,0,None),read=lambda i,j,k:raw if j==0 else track(21))
        names={}
        collect(src,59,raw,names)
        self.assertEqual(names,{(59,1):label+".mtsq"})
        empty,link=directory_rows(src,59,raw)
        self.assertEqual(empty["link"],"")
        self.assertEqual(link["link"],src.name(59,1))
        self.assertEqual(old_name(src,59,1),f"059/MOTION/{key(label):08x}-598a8375.mtsq#1")
        self.assertEqual(describe(src,"arc","entry",17)["frames"],10)
        with self.assertRaises(ValueError):
            describe(src,"arc","entry",17,"not a member")
        src.find=lambda *args:None
        self.assertEqual(list(directory_rows(src,59,raw))[1]["link"],"")

    def test_invalid_listing_does_not_assign_a_path(self):
        for raw in (listing("../escape"),listing("a")[:-1],listing("a")+b"x"):
            with self.assertRaises(ValueError):
                list(groups(raw))
            names={}
            collect(None,0,raw,names)
            self.assertEqual(names,{})


if __name__=="__main__":
    unittest.main()

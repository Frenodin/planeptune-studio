"""Synthetic PS3 disc, texture and mesh fixtures. No game files required."""
from pathlib import Path
import tempfile
import struct
import unittest
from unittest.mock import Mock

from ps3_disc import Disc, title_id, tid, records
from ps3_mesh import tree
from rebirth_ism import parse


def sfo():
    return (struct.pack("<4s4I",b"\0PSF",0x101,52,69,2)
            +struct.pack("<HHIII",0,0x204,10,10,0)
            +struct.pack("<HHIII",9,0x204,6,6,10)
            +b"TITLE_ID\0VERSION\0BLUS30901\0"+b"01.02\0")


class PS3Test(unittest.TestCase):
    def test_disc_boundary(self):
        self.assertEqual(title_id(sfo()),("BLUS30901","01.02"))
        with self.assertRaises(ValueError):title_id(sfo()[:-2])
        with tempfile.TemporaryDirectory() as tmp:
            game=Path(tmp)/"disc/PS3_GAME"
            content=game/"USRDIR/contents"
            content.mkdir(parents=True)
            (game/"PARAM.SFO").write_bytes(sfo())
            for stem in ("game","movie","system"):(content/(stem+".cpk")).touch()
            for folder in (tmp,game.parent,game):
                self.assertEqual(Disc(folder,"unused",15).game,15)
                with self.assertRaises(ValueError):Disc(folder,"unused",16)
            (content/"game.cpk").unlink()
            with self.assertRaises(ValueError):Disc(tmp,"unused",15)

    def test_duplicate_ids(self):
        d=Disc.__new__(Disc)
        d.archives={"game":Path("GAME.CPK")}
        d.tables={}
        d.invoke=Mock(return_value=b"0\t12\t32\t1\t1\ta\n1\t12\t33\t1\t1\tb\n")
        rows=list(d.index())
        self.assertEqual([r[0] for r in rows],[12,12])
        self.assertEqual([r[1] for r in rows],["a#0","b#1"])
        d.tables.clear()
        d.invoke.return_value=b"0\t12\t32\t1\t1\t../a\n"
        with self.assertRaises(ValueError):list(d.index())

    def test_tid_argb(self):
        b=bytearray(128)
        struct.pack_into(">4sIII",b,0,b"TID\x93",192,128,1)
        struct.pack_into(">III",b,68,4,4,32)
        struct.pack_into(">II",b,88,64,128)
        b+=bytes([255,254,1,2])*16
        self.assertEqual(tid(bytes(b)).getpixel((0,0)),(254,1,2,255))
        with self.assertRaises(ValueError):tid(bytes(b[:-1]))

    def test_tid_dxt(self):
        b=bytearray(136)
        struct.pack_into(">4sIII",b,0,b"TID\x99",128,128,1)
        struct.pack_into(">III",b,68,4,4,0)
        struct.pack_into(">II",b,88,8,128)
        b[100:104]=b"1TXD"
        self.assertEqual(tid(bytes(b)).size,(4,4))
        b[100:104]=b"DXT1"
        with self.assertRaises(ValueError):tid(bytes(b))

    def test_bad_gbnb(self):
        b=bytearray(96)
        b[32:36]=b"GBNB"
        struct.pack_into(">II",b,56,2,16)
        struct.pack_into(">I",b,76,32)
        self.assertEqual(len(records(b,16)[0]),2)
        with self.assertRaises(ValueError):records(b,32)
        b[56]=255
        with self.assertRaises(ValueError):records(b,16)

    def test_pssg_structure(self):
        root=struct.pack(">4I",0,1,1,12)+b"PSSGDATABASE"+struct.pack(">4I",0,1,4,0)
        b=b"PSSG"+struct.pack(">I",len(root))+root
        self.assertEqual(len(tree(b)["PSSGDATABASE"]),1)
        with self.assertRaises(ValueError):tree(b[:-1])
        with self.assertRaises(ValueError):tree(b[:-4]+b"\0\0\0\1")

    def test_ism_wrong_version(self):
        for v in (15,16):
            with self.assertRaisesRegex(ValueError,"PS3 version"):
                parse(b"ISM2"+(b"\1\0\0\0" if v==15 else b"\0\1\0\0"),ps3=v)

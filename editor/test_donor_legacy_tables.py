"""Synthetic little- and big-endian event and portrait metadata."""
import struct
import unittest
from donor_legacy_tables import tables


def read(raw,name,game):
    return list(tables(raw,name,game))


class TableTests(unittest.TestCase):
    def test_local_description(self):
        for codec in ("cp932","utf8"):
            raw="001,資料\r\n02,a\r\n".encode(codec)
            a,b=read(raw,"ver100/DLC003.TXT",1)
            self.assertEqual((a["text"],b["offset"]),("001,資料",len(raw)-6))
        self.assertIsNone(tables(b"001,name","other/dlc003.txt",3))
        self.assertIsNone(tables(b"001,name","dlc003.txt",4))
        with self.assertRaises(ValueError):
            read(b"wrong","dlc003.txt",3)

    def test_psf_validates_spans(self):
        raw=struct.pack("<4s4I",b"\0PSF",0x101,52,60,2)
        raw+=struct.pack("<HHIIIHHIII",0,0x204,4,4,0,4,0x404,4,4,4)
        raw+=b"tag\0val\0abc\0"+struct.pack("<I",42)
        rows=read(raw,"sce_sys/param.sfo",5)
        self.assertEqual([(r["key"],r["offset"],r["text"]) for r in rows],
                         [("tag",60,"abc"),("val",64,"42")])
        with self.assertRaises(ValueError):
            read(raw[:-1],"sce_sys/param.sfo",2)

    def test_big_endian_control_points(self):
        raw=bytearray(48+260*18)
        struct.pack_into(">4s12xI",raw,0,b"MOTI",19)
        for i in range(18):
            struct.pack_into(">Iff",raw,48+260*i,1,i+.5,i+1)
        rows=read(raw,"event/face.MPB#82",14)
        self.assertEqual((len(rows),rows[0]["offset"],rows[-1]["key"]),(18,52,"17.0"))
        self.assertIn("17.5",rows[-1]["text"])
        struct.pack_into(">I",raw,48,33)
        with self.assertRaises(ValueError):
            read(raw,"face.mpb",14)

    def test_ma_layer_and_filename(self):
        raw=bytearray(288+780+180)
        struct.pack_into(">8s8x4I",raw,0,b"MAB0001",288,1,1068,1)
        struct.pack_into("256s",raw,288,b"D:\\not-a-real-directory\\named.tga")
        struct.pack_into(">40sI",raw,1068,b"part",54)
        header,f,item=read(raw,"part.ma#9",14)
        self.assertEqual((header["text"],f["text"],item["text"]),("MAB0001","named.tga","part"))
        self.assertIn("54",item["fields"])
        with self.assertRaises(ValueError):
            read(raw[:-1],"part.ma#9",14)

    def test_scope_and_sd_h(self):
        raw=bytearray(396)
        struct.pack_into(">HHf",raw,4,3,7,2.25)
        self.assertIn("2.25",read(raw,"MOTION/SCOPE/000.bin#3",15)[1]["text"])
        self.assertIsNone(tables(raw,"MOTION/OTHER/000.bin#3",15))
        for game,order in ((16,">"),(1,"<")):
            raw=struct.pack(order+"8s4IHHf",b"SD_H1.00",1,2,20,1,3,7,2.25)
            row,=read(raw,"m/scope/001.bin",game)
            self.assertEqual((row["kind"],row["offset"]),("SD_H",24))
            self.assertIn("2.25",row["text"])
            with self.assertRaises(ValueError):
                read(raw[:-1],"m/scope/001.bin",game)

    def test_ssa_declarations_and_tracks(self):
        raw=struct.pack("<4s7I",b"SSAD",0x33200,0,6,0,1,60,100)
        raw+=struct.pack("<4sI4sI4s",b"PART",0,b"NAME",4,b"Arm")
        raw+=struct.pack("<4s8I",b"POSX",20,0,1,2,0,27,5,51)
        header,part,name,track=read(raw,"frame.ssa",11)
        self.assertIn("60 Hz",header["fields"])
        self.assertIn("Arm",name["text"])
        self.assertTrue(track["fields"].endswith("0   27\n5   51"))
        with self.assertRaises(ValueError):
            read(raw[:-2],"frame.ssa",11)


if __name__=="__main__":
    unittest.main()

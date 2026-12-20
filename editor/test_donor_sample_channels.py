"""Source sample order, signed markers and native time axes."""
import base64
import struct
import unittest
from donor_legacy_tables import tables
from donor_sample_channels import describe, supported


def amb(order):
    magic=b"BMAM" if order=="<" else b"MAMB"
    head=struct.pack(order+"4sIf4I100x",magic,4,60,7,0,0,2)
    return head+struct.pack(order+"2f4i8f",0.5,-1.5,-1,2,3,4,*range(8))


def env(channels):
    return struct.pack("<4sI8sI2H2I2H4sI3B",b"RRRR",47,b"WAVEfmt ",16,1,channels,
                       120,120,2-channels,8,b"data",3,0,255,1)


class SampleTests(unittest.TestCase):
    def test_both_endians_and_sentinel(self):
        for order in ("<",">"):
            data=amb(order)
            r=describe(data,"amb","AMB")
            self.assertEqual((r["frames"],r["tracks"]),(2,7))
            first,second=r["channels"][:2]
            self.assertEqual((first["offset"],second["offset"],first["axis"]),(128,136,12))
            times=struct.unpack("<4f",base64.b64decode(first["keys"]))
            self.assertEqual((times[0],times[1],times[3]),(0,0.5,-1.5))
            self.assertAlmostEqual(times[2],1/60)
            self.assertEqual(struct.unpack("<ff",base64.b64decode(second["values"])),(-1,2))
            self.assertIn("i32",second["storage"])
            rows=list(tables(data,"x.AMB#345",16))
            self.assertEqual(len(rows),7)
            self.assertIn("[0]   -1",rows[1]["fields"])
            with self.assertRaises(ValueError):
                describe(data[:-4],"amb")

    def test_voice_keeps_bytes_even_for_odd_zero_alignment(self):
        for n in (1,2):
            r=describe(env(n),"envelope")
            self.assertEqual((r["frames"],r["tracks"],r["seconds"]),(3,1,3/120))
            c,=r["channels"]
            self.assertEqual(struct.unpack("<3f",base64.b64decode(c["values"])),(0,255,1))
            self.assertIn(f"{n} ch",c["storage"])
        with self.assertRaises(ValueError):
            describe(env(1)[:-1],"env")
        with self.assertRaises(ValueError):
            describe(env(1),"env","AMB")

    def test_placeholder_and_source_filter(self):
        self.assertTrue(supported(11,"path.amb#4"))
        self.assertTrue(supported(14,"event.ENV#12"))
        self.assertTrue(supported(21,"12/voice.envelope"))
        self.assertFalse(supported(4,"path.amb"))
        self.assertFalse(supported(21,"fake.env"))
        self.assertEqual(describe(bytes(8),"env")["channels"],[])
        row,=tables(bytes(8),"voice.env",4)
        self.assertEqual(row["text"],"∅")


if __name__=="__main__":
    unittest.main()

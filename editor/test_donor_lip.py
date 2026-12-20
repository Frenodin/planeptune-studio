"""Synthetic tests for the LIP timeline and all three supported catalog paths."""
from base64 import b64decode
import os
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import numpy as np

from donor_lip import describe, inspect_samples, supported
from motion_channels import read


def sample(start=0,labels=("SLT","A","I","U","E","O"),*,duration=None,rate=60):
    def stamp(t):
        minutes,ticks = divmod(t,60*rate)
        return f"{minutes:02}:{ticks//rate:02}:{ticks%rate:02}"

    lines = ["sample.wav", "SLT 5 A I U E O -43.0 0 0 100 67 67  ;  slt_level[dB]",
             f"{rate}\t; Hz", stamp(duration if duration is not None else start+len(labels)),
             "actor.cpd", f"{len(labels)}\t; n"]
    for i,mark in enumerate(labels):
        lines.append(f"{stamp(start+i)} {mark:>3}  {-1.25*i:.3f} {100*i:4} {'SCV'[i%3]} {i:4} ; {i*3} ")
    return "\r\n".join(lines).encode("ascii")+b"\r\n"


def values(row):
    return np.frombuffer(b64decode(row["values"],validate=True),"<f4")


class Lip(unittest.TestCase):
    def test_vowels_silence_codes_and_numeric_columns(self):
        raw = sample()
        view = describe(raw)
        self.assertEqual(view["members"],["LIP"])
        self.assertEqual((view["frames"],view["tracks"]),(6,13))
        self.assertAlmostEqual(view["seconds"],.1)
        self.assertEqual(view["lipFrames"],[r.decode("ascii").strip() for r in raw.splitlines()[6:]])
        tracks = view["channels"]
        self.assertEqual([x["discrete"] for x in tracks],[True]*9+[False]*4)
        matrix = np.stack([values(row) for row in tracks])
        np.testing.assert_array_equal(matrix[:6].argmax(axis=0),[5,0,1,2,3,4])
        np.testing.assert_array_equal(matrix[:6].sum(axis=0),np.ones(6))
        np.testing.assert_array_equal(matrix[6:9].argmax(axis=0),[2,0,1,2,0,1])
        np.testing.assert_array_equal(matrix[6:9].sum(axis=0),np.ones(6))
        np.testing.assert_array_equal(matrix[9:],np.outer([-1.25,100,1,3],np.arange(6)))
        for channel in tracks:
            self.assertEqual(channel["axis"],12)
            self.assertEqual(channel["keyStride"],2)
            keys = np.frombuffer(b64decode(channel["keys"]),"<f4").reshape(-1,2)
            np.testing.assert_allclose(keys[:,0],np.arange(6)/60)
            np.testing.assert_array_equal(keys[:,1],values(channel))
        for i,token in ((5,b"SLT"),(8,b"S"),(9,b"-0.000"),(10,b"0"),(11,b"0"),(12,b"0")):
            offset = tracks[i]["offset"]
            self.assertTrue(raw[offset:].startswith(token))

    def test_excerpt_starts_at_the_first_written_timecode(self):
        data = describe(sample(73,labels=("I","U")),"LIP")
        self.assertEqual((data["firstFrame"],data["sourceFrames"]),(73,75))
        self.assertEqual(data["frames"],2)
        keys = np.frombuffer(b64decode(data["channels"][0]["keys"]),"<f4")
        np.testing.assert_allclose(keys[::2],[73/60,74/60])
        self.assertIn("#73",data["lipInfo"])

    def test_keep_extra_tail_and_the_last_single_frame(self):
        with patch.dict(os.environ,SVS_EDITOR_LANG="en"):
            extra = describe(sample(duration=4))
        self.assertIn("4 frames",extra["lipInfo"])
        self.assertEqual(extra["frames"],6)
        self.assertEqual(values(extra["channels"][4])[-1],1)
        one = describe(sample(labels=("SLT",)))
        self.assertEqual(one["frames"],1)
        self.assertTrue(all(c["variation"]==0 for c in one["channels"]))
        self.assertEqual(values(one["channels"][5]).tolist(),[1])

    def test_rate_and_minute_rollover_come_from_header(self):
        view = describe(sample(1798,rate=30))
        self.assertAlmostEqual(view["step"],1/30)
        self.assertTrue(view["lipFrames"][2].startswith("01:00:00"))

    def test_reject_broken_timecodes_labels_and_boundaries(self):
        raw = sample()
        for bad in (raw.replace(b"SLT 5",b"SLT 4"),raw.replace(b"60\t",b"0\t"),
                    raw.replace(b"6\t; n",b"7\t; n"),raw.replace(b"00:00:02",b"00:00:03"),
                    raw.replace(b"00:00:00",b"00:00:60"),raw.replace(b"00:00:00",b"00:60:00"),
                    raw.replace(b"SLT  -",b"XYZ  -"),raw.replace(b" C ",b" M "),
                    raw.replace(b"-1.250",b"NaN"),raw.replace(b"; 15 ",b";?"),
                    raw.split(b"\r\n",1)[1],b"X"*(2**21+1)):
            with self.assertRaises(ValueError):
                describe(bad)
        with self.assertRaises(ValueError):
            describe(raw,"ENV")

    def test_recognise_only_lip_catalog_paths(self):
        for game in (1,2,3,4,5,15,16,17,21):
            self.assertTrue(supported(game,"facial/abc.LIP#4"))
        self.assertTrue(supported(12,"002/a15be242-78f0f4ac.txt#106"))
        self.assertFalse(supported(12,"finalizedWin64/MOVIE/VTUBER/SUBTITLE/EN/01011.txt"))
        self.assertFalse(supported(12,"000/ffffffff-11111111.txt#1"))
        self.assertFalse(supported(13,"abc.lip"))
        self.assertFalse(supported(4,"abc.env"))

    def test_motion_reader_validates_legacy_identity(self):
        rec = SimpleNamespace(index=8,size=len(sample()))
        s = SimpleNamespace(game=2,entries={},choose=lambda name,arc:rec,read=lambda _:sample())
        with patch("rebirth_build.open_donor",return_value=s):
            self.assertEqual(read("root","app.exe",2,"a","b.lip",8)["frames"],6)
            with self.assertRaises(ValueError):
                read("root","app.exe",2,"a","b.lip",9)

    def test_gx_kind_and_extent_are_checked_before_reading(self):
        for game,name,kind in ((12,"002/a15be242-78f0f4ac.txt#106","txt"),
                               (21,"051/FACIAL/a15be242-78f0f4ac.lip#1","lip")):
            row = [0,len(sample()),kind,0,0x78F0F4AC]
            def resolve(archive,path,index,allowed):
                self.assertEqual((archive,path,index,allowed),("arc",name,22,(kind,)))
                return 1,0,None
            s = SimpleNamespace(game=game,resolve=resolve,table=lambda i:("arc",[row]),
                                read=lambda i,j,k:sample())
            self.assertEqual(inspect_samples(s,"arc",name,22)["member"],"LIP")
            for row[1],row[-1] in ((0,0x78F0F4AC),(2**21+1,0x78F0F4AC),(16,1234)):
                with self.assertRaises(ValueError):
                    inspect_samples(s,"arc",name,22)


if __name__=="__main__":
    unittest.main()

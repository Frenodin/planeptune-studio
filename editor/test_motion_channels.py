from base64 import b64decode
import struct
import unittest

import numpy as np
from motion_channels import describe, PATH
from rebirth_motion import clips, motion


def fixture(order, *, legacy=False, fps=30):
    """Synthetic clip with one rotating joint and one linear segment."""
    data=bytearray(352)
    def write(i,fmt,*args):
        struct.pack_into(order+fmt,data,i,*args)
    write(0,"4s","ISM2".encode())
    write(16,"II",len(data),2)
    write(32,"4I",33,48,52,80)
    write(48,"IIII",33,12,1,65)
    write(65,"5s",b"root\0")
    write(80,"4I3fII",52,32,1,0,0 if legacy else 1/fps,4/fps,2/fps,0,128)
    write(128,"4I",80,32,1,0)
    write(160,"I",192)
    write(192,"3I",15,64,1)
    write(240,"I",2)
    write(256,"8I",68,32,6,0,12,3,0,0)
    write(288,"6f",0,1,4,3/fps,4,4)
    return data


def pack(entries):
    pos=560*len(entries)
    size=pos+sum(len(entry) for entry in entries.values())
    data=bytearray(224+size)
    struct.pack_into("<4s4I",data,0,b"CL3L",0,3,2,64)
    struct.pack_into("<32s3I",data,64,b"FILE_COLLECTION",len(entries),size,224)
    for i,(name,entry) in enumerate(entries.items()):
        struct.pack_into("<512sIII",data,224+i*560,name.encode(),0,pos,len(entry))
        data[224+pos:224+pos+len(entry)]=entry
        pos+=len(entry)
    return data


class Curves(unittest.TestCase):
    def test_endian_and_timing(self):
        for order in ("<",">"):
            for fps in (24,30,60):
                for legacy in (False,True):
                    clip=describe(fixture(order,fps=fps,legacy=legacy))
                    self.assertEqual(4,clip["frames"])
                    self.assertAlmostEqual(1/fps,clip["step"])
                    ch,=clip["channels"]
                    self.assertEqual(("root",2,1),(ch["name"],ch["axis"],ch["components"]))
                    self.assertAlmostEqual(3,ch["variation"],places=5)
                    self.assertEqual(10*4,len(b64decode(ch["keys"])))
                    np.testing.assert_allclose(np.frombuffer(b64decode(ch["values"]),"<f4"),[1,2,3,4],atol=1.e-6)

    def test_all_members(self):
        data=pack({"a.ism2":fixture("<"),"b.ism2":fixture(">",fps=24),"notes.bin":b"notes"})
        self.assertEqual(["a.ism2","b.ism2"],list(clips(data)))
        with self.assertRaises(ValueError):motion(data)
        with self.assertRaises(ValueError):describe(data,"unknown.ism2")
        self.assertEqual("a.ism2",describe(data)["member"])
        self.assertEqual(24,motion(data,member="b.ism2")["fps"])
        self.assertEqual("b.ism2",describe(data,"b.ism2")["member"])

    def test_paths(self):
        for path in ("chara/001/motion/base.cl3","weapon/012/motion/110.cl3",
                     "dungeon/map/object/001/motion/003.ism2","chara/109/motion/004_02.ism2"):
            self.assertTrue(PATH.fullmatch("model/"+path))
        for path in ("../motion/001.cl3","model/chara/001/motion/model.ism2","model/chara/001/001.ism2"):
            self.assertFalse(PATH.fullmatch(path))

    def test_reject_bad_key_range(self):
        for value in (float("nan"),-1):
            data=fixture(">")
            struct.pack_into(">f",data,300,value)
            with self.assertRaises(ValueError):describe(data)
        data=fixture("<")
        struct.pack_into("<I",data,264,0xfffffff0)
        with self.assertRaises(ValueError):describe(data)


if __name__=="__main__":
    unittest.main()

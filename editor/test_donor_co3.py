"""Synthetic textured quads, packed atlas indices and malformed child sizes."""
import struct
import unittest
from donor_co3 import Sprite


def sample(bits=8,strip=False):
    colors=2**bits
    points=[(0,0,0,0),(2,0,1,0),(2,2,1,1),(0,2,0,1)]
    if strip:points[-2:]=points[-2:][::-1]
    vertex=b"".join(struct.pack(">8f",x,y,1,1,1,1,u,v) for x,y,u,v in points)
    polygon=struct.pack(">II20s9I",192,1,b"Square",1,0,0,5 if strip else 6,2,32,324,4,0)+vertex
    sequence=struct.pack(">I16s3I",224,b"First",3,0,1)+polygon
    bank=struct.pack(">I20s3I",260,"水".encode("cp932"),1,0,1)+sequence+bytes(8)
    palette=bytes(4)+bytes.fromhex("ff0000ff 00ff0080 0000ffff")+bytes((colors-4)*4)
    indices=bytes.fromhex("1230" if bits==4 else "01020300")
    body=palette+indices
    tex=struct.pack(">I4s11I",20,b"COTR",0,1,0,len(body),0,bits//4,2,2,colors,0,0)+body
    return struct.pack(">I4s7I",36,b"CO3C",1,0,1,len(bank),1,len(tex),4)+bank+tex


class SpriteTests(unittest.TestCase):
    def test_strip_and_fan_decode_the_same_texture(self):
        for bits in (4,8):
            for strip in (False,True):
                sprite=Sprite(sample(bits,strip))
                info={}
                original=sprite.image(0,info)
                rendered=sprite.image(1,info)
                self.assertEqual(original.tobytes(),bytes.fromhex("ff0000ff 00ff0080 0000ffff 00000000"))
                self.assertEqual(original.tobytes(),rendered.tobytes())
                self.assertEqual((info["layers"],info["layer"],info["levels"]),(2,1,1))
                atlas,bank,frame,poly=sprite.rows()
                self.assertEqual((atlas["page"],frame["page"],poly["page"]),(0,1,1))
                self.assertEqual((frame["key"],poly["key"]),("0.0","0.0.0"))
                self.assertIn("水",bank["text"])
                self.assertIn("0…2",frame["fields"])
                self.assertIn("Strip" if strip else "Fan",poly["fields"])

    def test_bounds_and_unknown_commands(self):
        raw=sample()
        for pos in (0,4,8,16,20,24,28,32,36,68,72,92,100,104,144,148,152,156,160,164,168,192,300,304,308,324,332):
            bad=bytearray(raw)
            bad[pos:pos+4]=b"\xff"*4
            with self.subTest(pos=pos),self.assertRaises(ValueError):
                Sprite(bad)
        with self.assertRaises(ValueError):
            Sprite(raw[:-1])
        for page in (-1,2):
            with self.assertRaises(ValueError):
                Sprite(raw).image(page,{})


if __name__=="__main__":
    unittest.main()

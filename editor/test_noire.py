"""Hyperdevotion PC fixtures without game files."""
import io
import struct
import unittest
import zlib
from noire import directory,texture
from noire_mesh import entries,decode,color


def archive(off=48):
    return struct.pack("<8sII4s8sIIII4s",b"Filename",20,4,b"a\0\0\0",b"Pack    ",24,1,off,4,b"test")+b"1234"


def tex(data,fmt=0x81044000):
    return struct.pack("<8sIIIII",b"Texture ",28+len(data),fmt,len(data),2,1)+data


class NoireTests(unittest.TestCase):
    def test_pck(self):
        raw=archive()
        self.assertEqual(list(directory(io.BytesIO(raw),len(raw))),[(0,"a",48,4,False)])

    def test_zlib(self):
        raw=archive()
        payload=zlib.compress(raw)
        b=b"ZLIB"+struct.pack("<II",len(raw),len(payload))+payload
        self.assertEqual(list(directory(io.BytesIO(b),len(b))),[(0,"a",48,4,True)])
        with self.assertRaises(ValueError):list(directory(io.BytesIO(b),len(b)-1))

    def test_invalid_ranges(self):
        for raw in [archive(0),archive(50),b"Filename"]:
            with self.assertRaises(ValueError):list(directory(io.BytesIO(raw),len(raw)))
        with self.assertRaises(ValueError):list(entries(bytes(12)+struct.pack("<II",1,100),3))

    def test_bgra_lz77(self):
        pixel=bytes([10,20,30,255])
        data=b"LZ77"+struct.pack("<III",8,5,17)+b"\x08"+pixel+b"\x04\x01"
        self.assertEqual(texture(tex(data)).getpixel((1,0)),(30,20,10,255))
        self.assertEqual(texture(tex(data)).tobytes(),texture(tex(pixel*2,0x81004000)).tobytes())
        with self.assertRaises(ValueError):texture(tex(data[:-2]+b"\x09\x01"))

    def test_geometry_bounds(self):
        with self.assertRaises(ValueError):decode(struct.pack("<III",16,1,3),None)
        with self.assertRaises(ValueError):color(bytes(100))

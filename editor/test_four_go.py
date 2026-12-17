"""Small fixtures only. Does not require the donor, Unity or a game installation."""
from pathlib import Path
import tempfile
import struct
import unittest
import hashlib

from four_go import FourGO, Package, meshes, texture


def fixture():
    b=bytearray(305)
    struct.pack_into("<Ii",b,0,0x9e2a83c1,-6)
    struct.pack_into("<i",b,24,237)
    struct.pack_into("<ii",b,41,1,185)
    struct.pack_into("<ii",b,65,0,210)
    struct.pack_into("<i",b,185,-2)
    b[189:193]="星\0".encode("utf-16le")
    struct.pack_into("<4I8x",b,237,4,4,1,8)
    b[253:261]=b"PF_DXT1\0"
    struct.pack_into("<4IQ",b,269,1,72,8,8,293)
    return b


class FourGOTests(unittest.TestCase):
    def test_packages(self):
        b=fixture()
        p=Package(b)
        self.assertEqual(p.name(0),"星")
        with self.assertRaises(ValueError):p.ref(0)
        with self.assertRaises(ValueError):p.name(-1)
        for at,value in [(0,0),(41,65537),(45,-1),(65,512),(185,-4097),(191,99)]:
            data=b.copy()
            struct.pack_into("<i",data,at,value)
            with self.assertRaises(ValueError):Package(data)

    def test_texture_limits(self):
        b=fixture()
        self.assertEqual(texture(bytes(b)).size,(4,4))
        for at in (237,253,273,277,281,285):
            data=b.copy()
            data[at]^=1
            with self.assertRaises(ValueError):texture(bytes(data))
        with self.assertRaises(ValueError):texture(bytes(b[:300]))

    def test_separate_forms(self):
        normal,hdd=meshes("n00"),meshes("g00")
        self.assertEqual(len(set(normal+hdd)),8)
        self.assertTrue(hdd[3].endswith("g00Face00_00_nrEye00.uasset"))

    def test_bad_payload(self):
        with tempfile.TemporaryDirectory() as d:
            src=FourGO.__new__(FourGO)
            src.sources={}
            src.pak=Path(d)/"test.pak"
            sha=hashlib.sha1(b"test").digest()
            header=struct.pack("<QQQI20sBI",0,4,4,0,sha,0,0)
            src.rows={"x":(14,3,4,sha)}
            for record in (header+b"XXYY",header+b"te",bytes(53)+b"test"):
                src.pak.write_bytes(b"pad"+record)
                with self.assertRaises(ValueError):src.read("x")
            self.assertFalse(src.sources)
            src.pak.write_bytes(b"pad"+header+b"test")
            self.assertEqual(src.read("x"),b"test")
            self.assertEqual(src.sources["x"]["offset"],56)

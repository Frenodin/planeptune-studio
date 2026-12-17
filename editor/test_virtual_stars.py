"""Synthetic fixtures only. The local GOG sample is checked separately."""
import struct
import unittest
import zlib
from virtual_stars import inflate,keys,texture,labels
from virtual_stars_mesh import decode,alias


def wrap(data):
    stored=zlib.compress(data)
    return b"\0hsc"+bytes(124)+b"BILZ"+struct.pack(">III",len(data),len(stored),7)+stored


class StarsTests(unittest.TestCase):
    def test_inflate_limit_and_extra_stream(self):
        blob=wrap(bytes(100))
        self.assertEqual(inflate(blob,b"csh",100),bytes(100))
        with self.assertRaises(ValueError):inflate(blob,b"csh",99)
        with self.assertRaises(ValueError):inflate(blob[:132]+struct.pack(">I",20)+blob[136:],b"csh",100)
        with self.assertRaises(ValueError):inflate(blob+b"extra",b"csh",100)

    def test_csh_rejects_bad_offsets_and_id(self):
        args=[1,2,1,28,0x20000002,36,0x40000001,123,456,0]
        self.assertEqual(keys(wrap(struct.pack(">10I",*args)),1),[(123,456)])
        for k in (3,5,9):
            bad=args.copy()
            bad[k]+=1
            with self.assertRaises(ValueError):keys(wrap(struct.pack(">10I",*bad)),1)

    def test_sheet(self):
        b=struct.pack("<HHII",4,4,0x1d004112,0)+b"\x00\xf8"+bytes(6)
        self.assertEqual(texture(b).getpixel((0,0)),(255,0,0,255))
        with self.assertRaises(ValueError):texture(b[:-1])
        with self.assertRaises(ValueError):texture(b,True)

    def test_mesh_ranges(self):
        for b in (b"",bytes(52),struct.pack("<13I",65536,0,252,*([1]*10))):
            with self.assertRaises(ValueError):decode(b,False)

    def test_material_identity_and_order(self):
        from virtual_stars_mesh import material_paths
        path="MODEL/CHARA/C100/FA001/C100_FA001.mdl"
        prefix=b"material:"+path.encode()+b".dae:"
        mdc=struct.pack("<II40x",32,3)+b"M_b\0M_a\0special_01\0".ljust(32,b"\0")
        head=b"SSKKArchive"
        a=b"MODEL/CHARA/C100/TEXTURE/001/face_c.dds"
        b=b"MODEL/CHARA/C100/TEXTURE/001/face_parts_c.dds"
        table=head+prefix+b"M_a\0"+a+b"\0"+prefix+b"M_b\0"+b+b"\0"+prefix+b"special_01\0"
        self.assertEqual(material_paths(mdc,table,path),[b.decode(),a.decode(),"slot/special_01"])
        for bad,src in ((mdc[:-1],table),(mdc,table.replace(b"C100",b"C200"))):
            with self.assertRaises(ValueError):material_paths(bad,src,path)

    def test_bc1_mip_size(self):
        img=struct.pack("<HHII",256,256,0x9d004912,0)+bytes(43704)
        self.assertEqual(texture(img).size,(256,256))
        with self.assertRaises(ValueError):texture(img[:-1])

    def test_preview_skin_layout(self):
        import numpy as np
        from virtual_stars_mesh import preview_vertices
        raw=np.arange(64,dtype="u1").reshape(1,-1)
        layout=bytes.fromhex("000000000302000000000c00030202000000180003020e000000240003020f000000300002020800000038000407070000003c0004040100ffff000000000000")
        expanded=preview_vertices(raw,64,layout)
        self.assertEqual(expanded.shape,(1,68))
        np.testing.assert_array_equal(expanded[:,52:],raw[:,48:])
        with self.assertRaises(ValueError):preview_vertices(raw,64,layout[:-1])

    def test_separate_rigs(self):
        self.assertEqual(alias("BDB_Left_TOP_index_002_112_G4"),"L_index_01")
        self.assertEqual(alias("ID_BDBone_L_index_01_007"),"L_index_01")
        self.assertEqual(alias("ID_BDBone_L_Wing_64"),"spine_02")
        self.assertEqual(len(set(labels().values())),24)
        self.assertIn("C550",labels()[54,2882])

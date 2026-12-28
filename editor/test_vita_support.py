"""Synthetic assets for testing the Vita import paths without any game content."""
import base64
import io
import json
from pathlib import Path
from struct import pack, pack_into, unpack_from
import tempfile
import unittest
from unittest.mock import patch

from producing_perfection import ProducingPerfection, TITLE_ID
from test_producing_perfection import chunk, write_sfo
from vita_cpk import decompress, directory


def gxt():
    return (pack("<4s7I", b"GXT\0", 0x10000003, 1, 64, 128, 0, 0, 0)
            + pack("<6IHHB3x", 64, 128, 0xffffffff, 0, 0x60000000, 0x0C000000, 8, 4, 1)
            + bytes((17, 33, 54, 255))*32)


def fnm():
    return (pack("<4I32sI", 1, 0, 32, 64, b"Actors", 1)
            + pack("<32s96x64s64s64sI", b"sample", b"demo.cat", b"alias", b"Demo", 12))


def ifo():
    return pack("<IIII32s128s", 1, 32, 1, 128, b"TEST", b"Synthetic accessory")


def tmd():
    b = bytearray(800)
    def put(offset, fmt, *values):
        pack_into("<"+fmt, b, offset, *values)
    put(0, "8sI", b"tmd0\0\0\xe7\x08", 32)
    put(48, "2I", 152, 3)
    put(64, "10I", 160, 1, 292, 1, 492, 1, 500, 1, 3, 512)
    put(132, "4I", 608, 2, 736, 2)
    put(152, "3H", 0x2000, 0x4000, 0x3000)
    put(160, "3I", 2, 0, 1)
    put(492, "2I", 1, 0)
    put(500, "3H", 0, 1, 2)
    for i, (x, y) in enumerate(((0,0), (100,0), (0,100))):
        put(512+i*32, "3f4B4B4B", x, y, 0, 255,0,0,0, int(i==2),0,0,0, 128,128,255,0)
    for i in range(2):
        put(608+64*i, "16f", *(int(j%5==0) for j in range(16)))
        put(736+24*i, "I12xi", 100+i, i-1)
    return bytes(b)


def tmo():
    b = bytearray(300)
    pack_into("<4s15I", b, 0, b"tmo0", 12, 0, 1, 72, 0, 0, 0, 0, 64, 18, 76, 2, 292, 0, 0)
    pack_into("<IIHH", b, 64, 100,101, 2,2)
    pack_into("<II", b, 76+9*12, 0,2)
    pack_into("<hhhh", b, 292, 0,0, 2,1000)
    return bytes(b)


def cat(*parts):
    offset = 20 + 8*len(parts)
    sizes = [len(part) for part in parts]
    head = pack("<7I", 1,1,0, 28,offset+sum(sizes), 2,len(parts))
    sub = pack("<5I", 1,len(parts),2,16,0)
    return head+sub+b"".join(pack("<I", offset+sum(sizes[:i])) for i in range(len(parts))) + \
        b"".join(pack("<I", size) for size in sizes) + b"".join(parts)


def layla(bits):
    bits += "0"*(-len(bits)%8)
    stream = int(bits,2).to_bytes(len(bits)//8,"big")[::-1]
    return stream


def cpk(name, payload, decoded=None):
    head = chunk(b"CPK ",dict(ContentOffset=512,TocOffset=256))
    toc = chunk(b"TOC ",dict(DirName="demo", FileName=name, FileOffset=256,
                             FileSize=len(payload), ExtractSize=decoded or len(payload)))
    return head.ljust(256,b"\0")+toc.ljust(256,b"\0")+payload


def itoc(payload):
    block = chunk(b"DUMMY",dict(ID=17,FileSize=len(payload),ExtractSize=len(payload)))[16:]
    strings = b"DataL\0"
    end = 37+len(strings)
    raw = (pack(">4s5IHHI",b"@UTF",end+len(block),37,37,end,0,1,0,1)
           + pack(">BIII",0x3b,0,0,len(block)) + strings + block)
    toc = pack("<4sIQ",b"ITOC",0,len(raw))+raw
    head = chunk(b"CPK ",dict(ItocOffset=256,ContentOffset=512,Align=16))
    return head.ljust(256,b"\0")+toc.ljust(256,b"\0")+payload


def fixture(root):
    app = root/"app"/TITLE_ID
    write_sfo(app)
    rom = app/"romdata"
    rom.mkdir(exist_ok=True)
    (rom/"actors.cpk").write_bytes(cpk("demo.cat",cat(tmd(),tmo(),gxt())))
    (rom/"numbers.cpk").write_bytes(itoc(gxt()))
    (rom/"lookup.fnm").write_bytes(fnm())
    (rom/"info.ifo").write_bytes(ifo())
    (rom/"unknown.png").write_bytes(bytes(60))
    dlc = root/"addcont"/TITLE_ID/"NEPPCOS000000001"
    write_sfo(dlc,dlc.name,"ac")
    (dlc/(dlc.name+".ifo")).write_bytes(ifo())
    return rom


class Support(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.rom = fixture(self.root)
        self.game = ProducingPerfection(self.root)

    def args(self, status):
        i,row = next((i,r) for i,r in enumerate(self.game.assets) if r.status==status)
        return row.archive,row.name,i

    def test_tables_and_companion(self):
        from donor_data import read
        for i,row in enumerate(self.game.assets):
            if row.status in ("cat","model","table") or row.dlc:
                lines = read(self.root,"test",22,row.archive,row.name,i)
                self.assertEqual(len(lines), {"model":2,"cat":3}.get(row.status,1))
                if row.name.endswith(".fnm"):
                    self.assertIn("Demo", lines[0]["text"])
        self.assertEqual(self.game.assets[1].details["IFO rows"], "1")
        self.assertEqual(self.game.report()["statuses"]["table"], 2)

    def test_pose_and_channel_graph(self):
        from donor_model import preview_file
        from motion_channels import read
        archive,name,i = self.args("motion")
        graph = read(self.root,"test",22,archive,name,i)
        self.assertEqual(graph["frames"],3)
        self.assertEqual(graph["model"],name)
        self.assertEqual(len(graph["channels"]),1)
        key = base64.urlsafe_b64encode(archive.encode()).decode()
        scene = preview_file(self.root,"test",f"@file/22/{i}/{key}/{name}")
        anim = scene["animation"]["imported"]
        self.assertEqual((anim["bones"],anim["frames"]),(3,3))
        matrices = base64.b64decode(anim["matrices"])
        for f in range(3):
            self.assertAlmostEqual(unpack_from("<f",matrices, ((f*3+1)*12+3)*4)[0],f*.5)
        self.assertEqual(scene["missingDiffuse"],1)

    def test_ambiguous_rig(self):
        (self.rom/"actors.cpk").write_bytes(cpk("demo.cat",cat(tmd(),tmd(),tmo())))
        scene = ProducingPerfection(self.root)
        row = next(r for r in scene.assets if r.status=="motion")
        self.assertNotIn("Rig",row.details)
        self.assertEqual(row.details["Matches"],"2")

    def test_named_cat_and_numbered_assets(self):
        self.assertEqual(self.game.report()["statuses"]["image"],2)
        for i,r in enumerate(self.game.assets):
            if r.status=="image":
                img = self.game.image(r.archive,r.name,i,0,{},0)
                self.assertEqual(img.getpixel((1,1)),(17,33,54,255))
        self.assertTrue(any(r.name=="id/000017.gxt" for r in self.game.assets))

    def test_compression(self):
        literals = "".join("0"+format(c,"08b") for c in b"cba")
        bits = layla(literals+"1"+"0"*13+"00")
        data = pack("<8sII",b"CRILAYLA",6,len(bits))+bits+bytes(256)
        self.assertEqual(decompress(data,262),bytes(256)+b"abcabc")
        for raw,length in [(data,260),(data[:-2],262),(data[:16]+bytes(256),262)]:
            with self.assertRaises(ValueError):
                decompress(raw,length)
        raw = fnm()
        stream = layla("".join("0"+format(c,"08b") for c in raw[256:][::-1]))
        data = pack("<8sII",b"CRILAYLA",len(raw)-256,len(stream))+stream+raw[:256]
        (self.rom/"other.cpk").write_bytes(cpk("labels.fnm",data,len(raw)))
        game = ProducingPerfection(self.root)
        row = next(r for r in game.assets if r.name.endswith("labels.fnm"))
        self.assertEqual(row.status,"table")
        self.assertEqual(game.payload(row),raw)

    def test_bounds_and_paths(self):
        for bad in (cpk("../demo",bytes(16)),cpk("demo",bytes(16))[:-4],itoc(gxt())[:-1]):
            with self.assertRaises(ValueError):
                list(directory(io.BytesIO(bad),len(bad)))

    def test_diagnostics(self):
        (self.rom/"zero.txt").touch()
        (self.rom/"bad.fnm").write_bytes(bytes(96))
        (self.rom/"bad.cpk").write_bytes(b"CPK "+bytes(96))
        pfs = self.rom.parent/"sce_pfs"
        pfs.mkdir()
        for file in ("files.db","unicv.db"):
            (pfs/file).touch()
        report = ProducingPerfection(self.root).report()
        self.assertTrue(report["pfs_metadata"])
        self.assertEqual(report["linked_clips"],1)
        self.assertNotIn(str(self.root),json.dumps(report))
        for status in ("unsupported","invalid","unreadable","empty","model","motion"):
            self.assertEqual(report["statuses"][status],1)
        original = Path.open
        def deny(path,*args,**kwargs):
            if path.name=="unknown.png":
                raise PermissionError()
            return original(path,*args,**kwargs)
        with patch.object(Path,"open",deny):
            self.assertEqual(ProducingPerfection(self.root).report()["statuses"]["io"],1)


if __name__=="__main__":
    unittest.main()

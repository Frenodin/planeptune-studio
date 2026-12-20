"""Synthetic fixtures only. These tests require no donor files or installed game."""
import hashlib
import io
from pathlib import Path
import struct
import tempfile
from types import SimpleNamespace
import unittest
import wave

from donor_world import encode,open_scene,collect,Image,np
from donor_motion import MAP,validate,curve,read,path
from donor_media import bank,xwb,export
from unlimited_switch import Unlimited,palette


class ImportTests(unittest.TestCase):
    def test_bink_source_accepts_non_ansi_paths(self):
        import ctypes
        from donor_media import bink_source
        with tempfile.TemporaryDirectory() as folder:
            path=Path(folder)/"Клип 音.bk2"
            path.write_bytes(b"KB2j\x00\x01")
            with bink_source(path) as (address,flags):
                self.assertEqual(flags,0x04000000)
                self.assertEqual(ctypes.string_at(address,6),path.read_bytes())
            self.assertEqual(path.read_bytes(),b"KB2j\x00\x01")
        with bink_source(Path("cutscene.bk2")) as (address,flags):
            self.assertEqual(flags,0)
            self.assertEqual(ctypes.string_at(address),b"cutscene.bk2")

    def test_texture_stream_bgra_and_last_chunk(self):
        import json
        from donor_image import write_level
        im=Image.new("RGBA",(5,257),(255,2,1,39))
        im.putpixel((4,256),(13,14,15,16))
        meta={"width":5,"height":257,"codec":"試験","levels":1}
        stream=io.BytesIO()
        write_level(stream,meta,im)
        stream.seek(0)
        tag,size=struct.unpack("<4sI",stream.read(8))
        self.assertEqual(tag,b"TEX1")
        self.assertEqual(json.loads(stream.read(size)),meta)
        self.assertEqual(stream.read(),bytes([1,2,255,39])*1284+bytes([15,14,13,16]))
        for value in (float("nan"),"a"*65537):
            with self.assertRaises(ValueError):
                write_level(io.BytesIO(),dict(meta,codec=value),im)

    def test_texture_rejects_mismatched_selection(self):
        from donor_image import indexed_image
        for game,level,layer in [(20,0,1),(21,-1,0),(21,16,0),(21,0,-1),(21,0,4096)]:
            with self.subTest(game=game,level=level,layer=layer),self.assertRaises(ValueError):
                indexed_image(SimpleNamespace(game=21),game,"pack","entry",3,level,{},layer)

    def test_awb_ranges(self):
        from donor_streams import awb
        raw=struct.pack("<4s4BIHHHII",b"AFS2",2,4,2,0,1,16,0,42,26,38)+bytes(12)
        self.assertEqual(list(awb(io.BytesIO(raw),38)),[(42,32,6)])
        for end in (1,19,37):
            with self.assertRaises(ValueError):list(awb(io.BytesIO(raw[:end]),end))

    def test_stream_movie(self):
        from donor_streams import extract
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp).resolve()
            p=root/"clip.usm"
            p.write_bytes(b"KB2j"+bytes(256))
            def read(name,index=0):
                return extract(None,root,12,name,p.name,index,root/"out",-1)
            target=Path(read(p.name)["path"])
            self.assertEqual(target.suffix,".bk2")
            self.assertEqual(target.read_bytes(),p.read_bytes())
            with self.assertRaises(ValueError):read(p.name,1)
            with self.assertRaises(ValueError):read("../clip.usm")
            p.write_bytes(bytes(256))
            with self.assertRaises(ValueError):read(p.name)
            self.assertEqual(list(target.parent.iterdir()),[target])

    def test_preview_bank(self):
        from donor_media import preview
        from unittest.mock import patch
        with tempfile.TemporaryDirectory() as tmp,patch("donor_media.transfer") as transfer:
            args=(Path(tmp),None,2,"test.pac","voice.acb",3,Path(tmp))
            transfer.return_value={"waves":{"42":"A"}}
            self.assertEqual(preview(*args,-1),transfer.return_value)
            self.assertEqual(list(Path(tmp).iterdir()),[])
            transfer.return_value={"waves":{}}
            with self.assertRaises(ValueError):preview(*args,-1)
            clip=Path(tmp)/"test.wav"
            with wave.open(str(clip),"wb") as w:
                w.setparams((1,2,8000,0,"NONE",""))
                w.writeframes(bytes(8000))
            transfer.return_value={"path":str(clip)}
            self.assertEqual(preview(*args,42)["seconds"],0.5)
            transfer.assert_called_with(*args,42)

    def test_preview_bink_only_known_decoder(self):
        from donor_media import bink_movie
        from unittest.mock import patch
        with tempfile.TemporaryDirectory() as tmp,patch("studio_media.media_tool",return_value="ffmpeg"):
            folder=Path(tmp)
            for size in (2,380416):
                (folder/"bink2w64.dll").write_bytes(bytes(size))
                with self.assertRaisesRegex(ValueError,"bink2w64"):
                    bink_movie(folder,folder/"clip.bk2",folder/"preview.mp4")

    def test_map(self):
        def example(index):
            v=dict(vertices=np.eye(3),normals=np.zeros((3,3)),uv=np.zeros((3,2)),parts={"a":[[0,1,index]]})
            return encode([("ground",v,{"a":"test"})],{"test":None},{})
        scene=open_scene(example(2))
        self.assertEqual(len(scene["meshes"]),1)
        self.assertEqual(len(scene["textures"]),1)
        with self.assertRaises(ValueError):open_scene(example(3))
        with self.assertRaises(ValueError):open_scene(example(2)[:-1])
        with self.assertRaises(ValueError):collect(None,"../model/map/0001/001/model00.ism2")

    def test_cubic(self):
        header=bytes(64)+struct.pack("<8I",68,32,10,0,12,5,0,0)
        data=header+struct.pack("<10f",0,0,0,1,1,1,1,1,1,1)
        result=curve(data,0,np.array([0,.5,1.]),1/30)
        np.testing.assert_allclose(result[:,0],[0,.5,1])
        with self.assertRaises(ValueError):curve(data[:-1],0,np.array([.5]),1/30)

    def test_motion_face_hash(self):
        names=[("Character1_"+n).encode() for n in list(MAP.values())[:16]]
        motion=struct.pack("<4sHHf",b"SVM1",16,2,1/30)+b"".join(struct.pack("<64s",n) for n in names)
        motion+=struct.pack("<4h",0,0,0,32767)*32
        self.assertEqual(len(validate(motion)[0]),16)
        with self.assertRaises(ValueError):validate(motion+b"x")
        with self.assertRaises(ValueError):validate(motion[:-8]+bytes(8))
        face=io.BytesIO()
        Image.new("RGBA",(2,2)).save(face,"PNG")
        data=b"SVM2"+motion[4:]+face.getvalue()
        frame=struct.pack("<I",len(face.getvalue()))+face.getvalue()
        multi=b"SVM3"+motion[4:]+frame*6
        self.assertEqual(validate(multi)[0],validate(data)[0])
        for bad in (multi[:-1],multi+frame,b"SVM3"+motion[4:]+b"\xff"*4+frame):
            with self.assertRaises(ValueError):validate(bad)
        with tempfile.TemporaryDirectory() as root:
            key=hashlib.sha256(data).hexdigest()
            p=path(Path(root),key)
            p.parent.mkdir()
            p.write_bytes(data)
            self.assertEqual(read(Path(root),key),data)
            p.write_bytes(motion)
            with self.assertRaises(ValueError):read(Path(root),key)
            with self.assertRaises(ValueError):path(Path(root),"../test")

    def test_xwb(self):
        with tempfile.TemporaryDirectory() as folder:
            p=Path(folder)/"test.xwb"
            data=bytearray(172+8)
            struct.pack_into("<4s14I",data,0,b"WBND",46,44,52,96,148,24,0,0,0,0,172,8,0,1)
            struct.pack_into("<I",data,124,24)
            fmt=4|(48000<<5)|(2<<23)|(1<<31)
            struct.pack_into("<6I",data,148,4<<4,fmt,0,8,0,0)
            p.write_bytes(data)
            with wave.open(io.BytesIO(xwb(p,0))) as f:
                self.assertEqual((f.getnframes(),f.getframerate()),(4,48000))
            p.write_bytes(data[:-1])
            with self.assertRaises(ValueError):list(bank(p))

    def test_video_container(self):
        with tempfile.TemporaryDirectory() as d:
            for head,ext in ((b"KB2j",".bk2"),(b"CRID",".usm"),(b"\x30\x26\xb2\x75",".wmv")):
                data=head+bytes(128)
                file=Path(export(data,Path(d),"test.usm",True)["path"])
                self.assertEqual(file.suffix,ext)
                self.assertEqual(file.read_bytes(),data)
            with self.assertRaises(ValueError):export(b"?",Path(d),"bad.usm",True)

    def test_versioned_bundles(self):
        from unlimited_switch import layers,AA
        with tempfile.TemporaryDirectory() as d:
            root=Path(d).resolve()
            base=root/"Data/StreamingAssets"
            for n in (100,101,102):
                folder=base/"aa"/("Switch" if n==100 else f"Switch{n}")
                folder.mkdir(parents=True)
                name="file_assets_all.bundle" if n==100 else f"file__patch_{n}_assets_all.bundle"
                (folder/name).write_bytes(bytes([n]))
            key=AA+"file_assets_all.bundle"
            self.assertEqual(layers(root)[1][key][1],100)
            for i in (101,102):
                (base/"MASTER_VERSION").write_text(f"1.0{i-100}","utf-8-sig")
                self.assertEqual(layers(root)[1][key][0].read_bytes(),bytes([i]))
            for value in ("1.03","2.00"):
                (base/"MASTER_VERSION").write_text(value,"utf8")
                with self.assertRaises(ValueError):layers(root)

    def test_unlimited(self):
        with tempfile.TemporaryDirectory() as d:
            with self.assertRaises(ValueError):Unlimited(d)
        img=Image.new("RGBA",(1,1),(255,255,255,0))
        c=SimpleNamespace(r=.5,g=1,b=0)
        palette(img,Image.new("RGBA",(1,1),(255,0,0,0)),{"_PartsColor"+str(i):c for i in range(4)})
        self.assertEqual(img.getpixel((0,0)),(128,255,0,255))

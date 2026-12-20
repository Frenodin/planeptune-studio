import unittest
from types import SimpleNamespace
import numpy as np
from PIL import Image
from game_maker_mesh import animation_axes
from unlimited_switch import palette


class DonorFixes(unittest.TestCase):
    def test_cpk_lookup_cache_follows_the_selected_table_and_validates_each_source_id(self):
        from donor_model import ism_source
        from pathlib import Path
        a = {"hero.ism2":(5,18,0,2,2), "Image.TID":(6,19,2,2,2)}
        b = {"hero.ism2":(5,28,0,2,2), "IMAGE.tid":(6,29,2,2,2)}
        tables = {0:a, 1:b}
        source = SimpleNamespace(game=17,archives={0:Path("A.cpk"),1:Path("B.cpk")},
            table=tables.__getitem__,read=lambda k,p:(k,p))
        _,first,read_first=ism_source(source,"A.cpk","hero.ism2#5",18)
        self.assertIs(first,ism_source(source,"A.cpk","hero.ism2#5",18)[1])
        _,second,read_second=ism_source(source,"B.cpk","hero.ism2#5",28)
        self.assertIsNot(first,second)
        self.assertEqual(read_second("image.tid"),(1,"IMAGE.tid"))
        self.assertEqual(read_first("image.tid"),(0,"Image.TID"))
        with self.assertRaises(ValueError):
            ism_source(source,"B.cpk","hero.ism2#5",18)
        b["new.tid"]=(7,30,4,2,2)
        self.assertIn("new.tid",ism_source(source,"B.cpk","hero.ism2#5",28)[1])

    def test_media_control_pipe_allows_late_native_imports(self):
        import json,subprocess,sys
        from pathlib import Path
        import donor_media
        # The GUI waits for a JSON line before it closes the input pipe.
        # Exercise the actual --preview lifetime without requiring game assets.
        code = """
import runpy,sys,time
from pathlib import Path
from unittest.mock import patch
def fake(*args):
    time.sleep(.25)
    import numpy
    return dict(waves={'7': 1})
with patch("donor_streams.transfer",fake):
    sys.argv=sys.argv[1:]
    runpy.run_path(sys.argv[0],run_name="__main__")
"""
        from concurrent.futures import ThreadPoolExecutor
        path=Path(donor_media.__file__).resolve()
        cmd=[sys.executable,"-B","-c",code,str(path),".",".","12","a","b","0","--preview","-1"]
        with ThreadPoolExecutor(1) as pool, subprocess.Popen(cmd,cwd=path.parent,stdin=-1,stdout=-1,stderr=-1) as child:
            try:
                line=pool.submit(child.stdout.readline).result(timeout=25)
                self.assertEqual(json.loads(line),{"waves":{"7":1}})
                self.assertIsNone(child.poll())
                child.stdin.close()
                self.assertEqual(child.wait(timeout=8),0)
            finally:
                if child.poll() is None:child.kill()

    def test_rb2_atlas_and_cursor_alpha(self):
        import struct
        from rebirth_tid import texture
        for tag,pixel in [(0x9a,b"\x00\xff\xff\xff"),(0x80,b"\xff\xff\xff\x00")]:
            raw=bytearray(128)+pixel
            struct.pack_into("<3sB3I",raw,0,b"TID",tag,132,128,1)
            struct.pack_into("<3I2H",raw,68,1,1,32,1,1)
            struct.pack_into("<II",raw,88,4,128)
            self.assertEqual(texture(bytes(raw)).getpixel((0,0)),(255,255,255,0))

    def test_rb2_extra_level_requires_exact_blocks(self):
        import struct
        from rebirth_tid import texture
        raw=bytearray(128+5440)
        struct.pack_into("<3sB3I",raw,0,b"TID",0x94,128,128,1)
        struct.pack_into("<3I2H",raw,68,128,64,0,1,3)
        struct.pack_into("<II",raw,88,5440,128)
        raw[100:104]=b"DXT1"
        self.assertEqual(texture(bytes(raw)).size,(128,64))
        from donor_image import decode
        meta = {}
        self.assertEqual(decode(bytes(raw),5,"game2/accessory/test.tid",info=meta).size,(128,64))
        self.assertEqual(meta["codec"],"DXT1")
        struct.pack_into("<I",raw,88,5439)
        with self.assertRaises(ValueError):texture(bytes(raw[:-1]))
        with self.assertRaises(ValueError):decode(bytes(raw[:-1]),5,"game2/accessory/test.tid")

    def test_vii_big_endian_accessory_chain(self):
        import struct
        from megadimension import tid
        raw=bytearray(128+43704)
        raw[:4]=b"TID\x99"
        struct.pack_into(">3I",raw,4,128,128,1)
        struct.pack_into(">3I2H",raw,68,256,256,0,1,4)
        struct.pack_into(">II",raw,88,43704,128)
        raw[100:104]=b"1TXD"
        self.assertEqual(tid(bytes(raw)).size,(256,256))
        struct.pack_into(">I",raw,88,43703)
        with self.assertRaises(ValueError):tid(bytes(raw[:-1]))

    def test_shared_body_keeps_players_and_choices(self):
        from donor_sets import catalogue
        from unittest.mock import patch
        body=dict(mesh="same.ism2",item="Base",itemId=36)
        gear=[dict(mesh="same.ism2",name="Variant",id=47)]
        people=[dict(playerId=i,player="Neptune",defaults={},forms={"normal":body},
                     gear={"costume":gear}) for i in (1,31)]
        with patch("donor_sets.players",return_value=people):
            links=catalogue(SimpleNamespace(game=2))
        self.assertEqual([(x["player"],x["kind"],x["id"]) for x in links],
                         [("1","body",36),("1","costume",47),("31","body",36),("31","costume",47)])

    def test_model_preview_fallback_and_indices(self):
        from donor_model import single
        view=dict(vertices=np.eye(3),uv=np.zeros((3,2)),parts={"lamp":np.array([[0,1,2]])})
        scene=single(view,{})
        self.assertEqual(scene["missingDiffuse"],1)
        self.assertIn(scene["meshes"][0]["parts"][0]["texture"],scene["textures"])
        view["parts"]["lamp"][0,2]=3
        with self.assertRaises(ValueError):single(view,{})

    def test_model_preview_id_and_archive(self):
        from donor_model import ism_source
        record=SimpleNamespace(index=4,size=1234,archive="DLC/test.pac")
        source=SimpleNamespace(game=2,choose=lambda name,arc: record,entries={"mesh":[record]},
                               read=lambda row: row.archive)
        with self.assertRaises(ValueError):ism_source(source,"DLC/test.pac","mesh",5)
        mesh,_,read=ism_source(source,"DLC/test.pac","mesh",4)
        self.assertEqual(mesh,read("mesh"))

    def test_composite_origin(self):
        from donor_people import face_atlas
        image=Image.new("L",(1,2))
        image.putpixel((0,0),255)
        for game in (1,2,3,5):
            self.assertEqual(face_atlas(image,game).getpixel((0,1)),255)
        self.assertIs(face_atlas(image,4),image)

    def test_mask_is_not_transparency(self):
        colors={f"_PartsColor{i}":SimpleNamespace(r=r,g=g,b=b)
                for i,(r,g,b) in enumerate(((.2,.3,.4),(1,0,0),(0,1,0),(0,0,1)))}
        for channel,rgb in enumerate(((51,76,102),(255,0,0),(0,255,0),(0,0,255),(255,255,255))):
            mask=Image.new("RGBA",(1,2),tuple(255*int(i==channel) for i in range(4)))
            base=Image.new("RGBA",(2,2),"white")
            palette(base,mask,colors)
            self.assertEqual(base.getpixel((1,1))[:3],rgb)

    def test_imported_axes_keep_world_pivots(self):
        names=["Character1_LeftArm","Ribbon"]
        rest=np.repeat(np.eye(4)[None],2,axis=0)
        rest[0,:3,3]=[1,2,3]
        rest[0,0,0]=rest[0,1,1]=-1
        aligned=animation_axes(names,rest,{names[0]:(None,np.eye(4))})
        np.testing.assert_array_equal(aligned[0,:3,:3],np.eye(3))
        np.testing.assert_array_equal(aligned[:,:3,3],rest[:,:3,3])
        np.testing.assert_array_equal(aligned[1],rest[1])
        self.assertEqual(rest[0,0,0],-1)

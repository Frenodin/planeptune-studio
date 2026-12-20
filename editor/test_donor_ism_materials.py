"""Synthetic ISM2 surfaces, collision records and VII package references."""
import io
import struct
import unittest
from types import SimpleNamespace
from unittest.mock import patch
import numpy as np
from PIL import Image
import donor_ism_materials as mats
from donor_static import node_rows,_mirrored_patch


def tid(rgb=(40,65,215)):
    b=bytearray(128)+bytearray((*rgb,255))*16
    struct.pack_into("<4s3I",b,0,b"TID\x90",len(b),128,1)
    struct.pack_into("<3I2H",b,68,4,4,32,1,1)
    struct.pack_into("<II",b,88,64,128)
    return bytes(b)


def bundle(leaf="acce_c.dds.tid"):
    data=tid()
    blob=bytearray(128+560)+data
    struct.pack_into("<4s4I",blob,0,b"CL3L",0,3,2,64)
    blob[64:79]=b"FILE_COLLECTION"
    struct.pack_into("<3I",blob,96,1,len(blob)-128,128)
    blob[128:128+len(leaf)]=leaf.encode("ascii")
    struct.pack_into("<II",blob,128+516,560,len(data))
    return blob


class IsmMaterialTests(unittest.TestCase):
    def test_adjacent_panels_never_replace_a_missing_colour(self):
        root="model/map/0900/003/"
        path=root+"model03.ism2"
        mesh=root+"model05.ism2"
        image="model/map/texture/m09_display_03_c.tid"
        src=SimpleNamespace(game=4)
        src.entries={key:[SimpleNamespace(name=key,archive="mine",size=500,index=i,dlc=False)]
                     for i,key in enumerate((path,mesh,image))}
        def choose(key,archive):
            entry,=[e for e in src.entries[key] if e.archive==archive]
            return entry
        src.choose=choose
        pixels=tid()
        def read_many(entries):
            yield entries[0],b"front"
            yield entries[1],pixels
        src.read_many=read_many
        def panels(slot,leaf,z):
            quad=np.array([[0,0],[4,0],[0,2],[0,2],[4,0],[4,2]])
            xyz=np.column_stack([np.tile(quad,(2,1)),np.repeat([-z,z],6)])
            return dict(parts={slot:np.arange(12).reshape(4,3)},vertices=xyz,
                        normals=np.repeat([[0,0,1],[0,0,-1]],6,axis=0),
                        diffuseSamplers={slot:[leaf]})
        rear=panels("m09_screen","screen.dds",3.)
        front=panels("m09_display_03","m09_display_03_c.dds",2.95)
        initial=rear["vertices"].copy()
        def inspect():
            with patch("donor_static.rigid",return_value=front):
                bindings,images,issues,links=mats.resolve(src,"mine",path,0,rear,
                            src.entries,None,path,root)
            self.assertTrue(bindings["m09_screen"].endswith("/screen.tid"))
            self.assertFalse(images)
            self.assertEqual(issues[0]["reason"],"missing")
            np.testing.assert_array_equal(initial,rear["vertices"])
            return links.get("m09_screen",[])
        target,=inspect()
        self.assertEqual((target["archive"],target["index"],target["path"],target["role"]),
                         ("mine",2,image,"overlay"))
        for z in (3.,3.02,2.4):
            front=panels("m09_display_03","m09_display_03_c.dds",z)
            self.assertFalse(inspect())
        front=panels("m09_display_03","other.dds",2.95)
        self.assertFalse(inspect())
        front=panels("m09_display_03","m09_display_03_c.dds",2.95)
        front["vertices"][6:,0]+=.5
        self.assertFalse(inspect())
        front["vertices"][6:,0]-=.5
        front["normals"][0,2]=-1
        self.assertFalse(inspect())
        front["normals"][0,2]=1
        pixels=tid()[:-1]+b"\x00"
        self.assertFalse(inspect())
        pixels=tid()
        src.entries[image][0].archive="other"
        self.assertFalse(inspect())

    def test_blend_partition_does_not_change_source_faces(self):
        from donor_ism_blend import partition
        faces=np.arange(12,dtype="i4").reshape(4,3)
        alpha=np.array([0,0,0, 0,1,.5, 1,1,1, 0,0,0],float)
        out=partition(faces,alpha)
        self.assertEqual(list(out),[0,4,8])
        np.testing.assert_array_equal(out[0],faces[[0,3]])
        np.testing.assert_array_equal(out[4],faces[[1]])
        np.testing.assert_array_equal(out[8],faces[[2]])
        np.testing.assert_array_equal(faces.ravel(),np.arange(12))
        with self.assertRaises(ValueError):partition(faces,alpha,0)

    def test_blend_u8_and_half_streams(self):
        from donor_ism_blend import vertex_alpha
        for game,order,fmt in ((17,"<",3),(16,">",18)):
            b=bytearray(256)
            b[:4]=b"ISM2"
            def put(at,*args):struct.pack_into(order+str(len(args))+"I",b,at,*args)
            put(16,256,1)
            put(32,11,48)
            put(48,11,12,1,64)
            put(64,10,12,1,80)
            put(80,89,24,1,1,3,32,112)
            put(112,3,4,fmt,32,24,160)
            if fmt==3:
                for i,t in enumerate([0,128,255]):b[187+32*i]=t
            else:
                for i,t in enumerate([0,.5,1]):struct.pack_into(">e",b,190+32*i,t)
            np.testing.assert_allclose(vertex_alpha(b,game),[0,.5,1],atol=.002)

    def test_exact_diffuse_before_shared_detail(self):
        view=dict(parts={"m22_ground":[[0,1,2]]},
                  diffuseSamplers={"m22_ground":["grass_c.dds","m22_ground_c.psd"]})
        root="model/dungeon/map/2200/texture/"
        paths={root+"grass_c.tid":tid(),root+"m22_ground_c.tid":tid((1,2,3))}
        images,missing={},[]
        resolve=lambda:mats.map_materials(view,5,"model/dungeon/map/2200/002/",
                                          paths,paths.__getitem__,images,missing)
        choice=resolve()["m22_ground"]
        self.assertEqual(choice,root+"m22_ground_c.tid")
        self.assertEqual(Image.open(io.BytesIO(images[choice])).getpixel((0,0)),(1,2,3,255))
        self.assertEqual(resolve()["m22_ground"],choice)
        self.assertEqual(len(images),1)
        self.assertEqual(missing,[])

    def test_numeric_diffuse_and_unresolved_are_distinct(self):
        v=dict(parts={"lambert1":[],"wall":[]},diffuseColours={"lambert1":(128,128,128,255)},
               diffuseSamplers={"wall":["absent.dds"]})
        images,missing={},[]
        links=mats.map_materials(v,4,"model/map/0200/002/",{},None,images,missing)
        self.assertEqual(missing,[links["wall"]])
        self.assertIsNone(images[links["wall"]])
        self.assertEqual(Image.open(io.BytesIO(images[links["lambert1"]])).getpixel((0,0)),
                         (128,128,128,255))

    def test_cl3_indices_and_directory_bounds(self):
        file="model/attach/a0000/texture/001.cl3"
        src=SimpleNamespace(game=4,choose=lambda *_:SimpleNamespace(index=9,size=880),
                            read=lambda _:bundle())
        info={}
        p=mats.inner_image(src,"base",file+"#acce_c.dds.tid",9,info=info)
        self.assertEqual(p.getpixel((0,0)),(40,65,215,255))
        self.assertEqual(info["levels"],1)
        for key,index in [("#acce_c.dds.tid",8),("#../name.tid",9),("#absent.tid",9)]:
            with self.assertRaises(ValueError):mats.inner_image(src,"base",file+key,index)
        b=bundle()
        struct.pack_into("<I",b,128+516,559)
        for invalid in [b,bundle("../unsafe.tid"),bundle()[:-1]]:
            with self.assertRaises(ValueError):mats._members(invalid)

    def test_collision_layer_has_no_imaginary_source_image(self):
        for kind in ("ground","camera"):
            path="model/map/0000/001/col_"+kind+".ism2"
            b,i,e,l=mats.resolve(SimpleNamespace(game=4),"archive",path,0,{"parts":{"body":[]}},
                                 {},None,path,"")
            self.assertEqual(b["body"],"collision/"+kind)
            self.assertIn(b["body"],i)
            self.assertEqual((e,l),([],{}))

    def test_ps3_links_preserve_cpk_case_and_row(self):
        src=SimpleNamespace(game=15,archives={"game":SimpleNamespace(name="GAME.CPK")},
                            table=lambda _:{"MODEL/Tex_C.tid":(44,100,0,4,4)})
        key="model/tex_c.tid"
        link=mats._provenance(src,"GAME.CPK",{key:"MODEL/Tex_C.tid"},True)
        rec=mats._maps(link,key,["tex_c.dds","tex_n.dds"],lambda k:k==key,{})
        self.assertEqual(rec[0]["path"],"MODEL/Tex_C.tid#44")
        self.assertEqual(rec[0]["index"],100)
        self.assertEqual(rec[0]["original"],"tex_c.dds")
        self.assertEqual(rec[1]["role"],"missing")

    def test_mirror_needs_independent_matching_neighbours(self):
        a=np.array([[2,1,2],[2,0,0],[2,0,1],[2,1,0],[2,1,1]],float)
        f=np.array([[0,1,2],[0,2,3],[0,3,4],[0,4,1]])
        uv=np.tile(np.arange(10,dtype=float).reshape(5,2),(2,1))
        for intact in (True,False):
            xyz=np.vstack([a*[-1,1,1],a])
            xyz[0]=np.nan
            if not intact:xyz[3,1]+=0.5
            n=np.ones_like(xyz)
            n[0]=np.nan
            bad=np.isnan(xyz[:,0])
            fixed=_mirrored_patch(xyz,n,uv,[(0,np.concatenate((f,f+5)))],bad)
            self.assertEqual(fixed,int(intact))
            if intact:
                np.testing.assert_array_equal(xyz[0],[-2,1,2])
                np.testing.assert_array_equal(n[0],[-1,1,1])
            else:self.assertTrue(np.isnan(xyz[0]).all())

    def test_empty_pac_and_cpk_nodes(self):
        for order in ("<",">"):
            b=bytearray(100)
            b[:4]=b"ISM2"
            struct.pack_into(order+"2I",b,16,100,2)
            struct.pack_into(order+"8I",b,32,33,48,3,80,33,12,1,64)
            struct.pack_into(order+"2I",b,80,3,20)
            self.assertEqual(node_rows(b)[0]["kind"],"empty")
            b[89]=1
            with self.assertRaises(ValueError):node_rows(b)


if __name__=="__main__":
    unittest.main()

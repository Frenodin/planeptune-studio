"""Synthetic PS3 stream, material and reference checks. No game files needed."""
import struct
import unittest
from types import SimpleNamespace
import numpy as np
from donor_legacy_model import image,link
from donor_legacy_pssg import _constants,_geometry,_paths,_walk


def block():
    raw=b"".join(struct.pack(">3f2e",x,y,1.,x,y) for x,y in ((0,0),(1,0),(0,1)))
    fields=[("DATABLOCKSTREAM",dict(renderType=kind,dataType=fmt,offset=offset,stride=16),b"",[])
            for kind,fmt,offset in (("Vertex","float3",0),("ST","half2",12))]
    fields.append(("DATABLOCKDATA",{},raw,[]))
    blocks={"v":("DATABLOCK",dict(elementCount=3,size=len(raw)),b"",fields)}
    indices=("RENDERINDEXSOURCE",dict(format="ushort",primitive="triangles",count=3),b"",
             [("INDEXSOURCEDATA",{},struct.pack(">3H",0,1,2),[])])
    streams=[("RENDERSTREAM",dict(dataBlock="#v",subStream=j),b"",[]) for j in (0,1)]
    return blocks,("RENDERDATASOURCE",{},b"",[indices]+streams)


class PssgTests(unittest.TestCase):
    def test_interleaved_local_and_bind_space(self):
        blocks,data=block()
        matrix=np.eye(4)
        matrix[1,3]=3
        child=("RENDERSTREAMINSTANCE",dict(id="mesh"),b"",[])
        root=("ROOTNODE",{},b"",[("TRANSFORM",{},matrix.T.astype(">f4").tobytes(),[]),child])
        (tag,desc,world),=_walk(root,np.eye(4))
        self.assertEqual((tag,desc["id"]),("RENDERSTREAMINSTANCE","mesh"))
        static=_geometry(blocks,data,world,False)
        skin=_geometry(blocks,data,world,True)
        np.testing.assert_array_equal(static["vertices"][:,1],[3,3,4])
        np.testing.assert_array_equal(skin["vertices"][:,1],[0,0,1])
        np.testing.assert_array_equal(static["uv"],[[0,0],[1,0],[0,1]])
        np.testing.assert_array_equal(static["parts"]["main"],[[0,1,2]])
        data[3][0][1]["count"]=4
        with self.assertRaises(ValueError):_geometry(blocks,data,world,False)

    def test_group_constant_and_override(self):
        define=("SHADERINPUTDEFINITION",dict(name="diffuse"),b"",[])
        attr=dict(type="constant",format="float3",parameterID=0)
        default=("SHADERINPUT",attr,struct.pack(">3f",.5,.5,.5),[])
        custom=("SHADERINPUT",attr,struct.pack(">3f",.2,.4,.6),[])
        model={"SHADERGROUP":[("",dict(id="lambert"),b"",[define,default])],
               "SHADERINSTANCE":[("",dict(id="wall",shaderGroup="#lambert"),b"",[]),
                                 ("",dict(id="extra",shaderGroup="#lambert"),b"",[custom])]}
        self.assertEqual(dict(_constants(model)),{"wall":(128,128,128),"extra":(51,102,153)})

    def test_room_alternates_and_weapon_pairs(self):
        a,b="3D/Dungeon/0401/Tex001.PSSG","3D/Dungeon/0402/Tex001.PSSG"
        c="3D/Weapon/w_0001_d/0001_D/Tex001.PSSG"
        table={a:None,b:None,c:None}
        self.assertEqual(list(_paths(table,"3D/Dungeon/0401/0016/Model01.PSSG")),[a])
        self.assertEqual(list(_paths(table,"3D/Dungeon/0401/0016/Model001.PSSG")),[b,a])
        self.assertEqual(list(_paths(table,"3D/Weapon/w_0001_d/Model02.PSSG")),[c])

    def test_wrong_archive_row_or_index_is_rejected(self):
        src=SimpleNamespace(game=14,archives={"folder":SimpleNamespace(name="folder.cpk")},
                            table=lambda _:{"Tex.PSSG":(12,172,0,64)})
        ref=link(14,"folder.cpk","Tex.PSSG#12",172,5)
        self.assertEqual(ref["path"],"Tex.PSSG#12@texture/5.dds")
        for path,index in ((ref["path"],12),("Tex.PSSG#11@texture/5.dds",172),
                           ("Tex.PSSG#12@texture/../5.dds",172)):
            with self.assertRaises(ValueError):image(src,ref["archive"],path,index)


if __name__=="__main__":
    unittest.main()

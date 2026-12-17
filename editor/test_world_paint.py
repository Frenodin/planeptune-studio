import io
import base64
import struct
import unittest
import tempfile
import json
from pathlib import Path
import numpy as np
from PIL import Image
from world_nav import edit,generate,filename,weights_for
from world_project import read_cell,write_world,describe
from world_runtime import navigation
from catalog import sha


def grid(folder):
    v=np.array([(x,0,z) for z in range(7) for x in range(11)],float)
    f=np.array([face for z in range(6) for x in range(10) for i in [z*11+x]
                for face in [(i,i+11,i+1),(i+1,i+11,i+12)]])
    floor=dict(vertices=v,normals=np.tile([0.,1.,0.],(len(v),1)),uv=np.zeros((len(v),2)),parts={0:f})
    data=([("floor",floor,{0:"stone"})],{"stone":None},dict(source="floor",skipped=[],missing=[]))
    path=Path(write_world(folder,1,"studio","910264","001",[("001",data)])["path"])
    generate(path,"001",45,.3,.2,"up")
    return path


class NavPaint(unittest.TestCase):
    def test_detour_and_report(self):
        with tempfile.TemporaryDirectory() as folder:
            p=grid(folder)
            nav=filename(p,"001")
            report=nav.with_suffix(".nav-report.json")
            def change(op,*args):
                edit(p,"001",op,sha(nav),*args)
                return json.loads(report.read_bytes())
            def binary():return navigation(p,"001",[],[dict(movement=1)],[])
            self.assertEqual(struct.unpack_from("<i",binary())[0],1)
            change("start",.3,0,2.4)
            direct=change("end",9.3,0,2.4)
            self.assertEqual(direct["state"],"reachable")
            old=sha(nav)
            detour=change("area",5,0,2.5,1.3,1,20)
            self.assertEqual(detour["state"],"reachable")
            self.assertNotEqual(detour["faces"],direct["faces"])
            self.assertTrue(detour["costly"])
            with self.assertRaisesRegex(ValueError,"version"):edit(p,"001","undo",old)
            data=binary()
            version,n,k,b=struct.unpack_from("<4i",data)
            self.assertEqual((version,n,b),(2,120,0))
            costs=np.frombuffer(data,"<f4",n,16+36*n+16*k)
            self.assertEqual(int((costs==20).sum()),detour["costly"])
            self.assertFalse((costs[detour["faces"]]>1).any())
            generate(p,"001",40,.3,.2,"up")
            self.assertEqual(change("review")["faces"],detour["faces"])
            blocked=change("area",5,0,3,3.3,1,0)
            self.assertEqual(blocked["state"],"unreachable")
            self.assertFalse(blocked["faces"])
            colors=[Image.open(io.BytesIO(base64.b64decode(v))).getpixel((0,0))
                    for v in read_cell(p,"001:nav")["textures"].values()]
            self.assertIn((255,0,51),colors)
            self.assertEqual(change("undo")["faces"],detour["faces"])
            self.assertEqual(change("undo")["faces"],direct["faces"])
            self.assertEqual(change("area",9.3,0,2.4,.7,1,0)["state"],"blocked")
            self.assertTrue(describe(p)["nav"][0]["paint"]["areas"])
            for args in [(9,0,2,1,1,-1),(9,0,2,float("nan"),1,20),(9,0,2,1,1,101),(9,9,2,1,1,1)]:
                before=sha(nav)
                with self.assertRaises(ValueError):change("area",*args)
                self.assertEqual(sha(nav),before)

    def test_floor_band(self):
        t=np.zeros((2,3,3))
        t[1,:,1]=3
        self.assertEqual(weights_for(t,dict(areas=[[0,0,0,1,1,0]])).tolist(),[0,1])

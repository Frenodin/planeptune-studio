"""Run with the bundled interpreter and the local source client. No game launch."""
import copy
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from zipfile import ZipFile

from editor import game_assets, SOURCE, MANAGER
from map_export import compile_map, export_map, unique

KEY = "locator/8/2/set/1/1"
ANCHOR = "locator/8/2"
POSE = dict(x=-.11800026893616,y=0,z=-.088000059127808,angle=45,scale=1.3,
            px=-35.63199973106384,py=8,pz=-11.411999940872192)
DOC = dict(format=1, map=108001, build="11797782",
           source="Assets/Project/AppData/Patch/105/Game/Model/Map/1010/020/Division/FinalizeScene.unity",
           changes={KEY:POSE})


class MapExport(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.assets = cls.enterClassContext(game_assets(SOURCE))

    def test_npc_instances(self):
        template = "locator/1/49"
        key = "new/"+"a"*32
        new = dict(template=template,id=2001,slot=0,x=-2.5,y=3,z=4.75)
        doc = dict(format=1, map=107001, build="11797782",
                   source="Assets/Project/AppData/Patch/105/Game/Model/Map/1100/010/Division/FinalizeScene.unity",
                   changes={},added={key:new},removed={template:"NPC 401"})
        added, removed = compile_map(self.assets, doc)["changes"]
        self.assertEqual((added["kind"],added["action"],added["locatorType"],added["locator"],added["id"]),
                         ("npc","add",20,401,2001))
        self.assertEqual(added["layouts"], [40101])
        self.assertEqual(added["position"], [-2.5,3,4.75])
        self.assertEqual((removed["kind"],removed["action"],removed["locator"]),("npc","remove",401))
        for bad in [dict(id=401),dict(id=0),dict(id=65536),dict(template="locator/1/0")]:
            with self.assertRaises(ValueError):
                compile_map(self.assets, dict(doc,added={key:dict(new,**bad)}))
        with self.assertRaises(ValueError):
            compile_map(self.assets, dict(doc,added={key:new,"new/"+"b"*32:new}))

    def test_chest(self):
        from map_detail import scene_source
        key = "locator/8/0"
        chest = dict(id=2401,money=250,coins=7,items=[dict(id=100014,count=3),dict(id=100015,count=2)])
        doc = dict(format=1,map=102001,build="11797782",changes={},treasures={key:chest},
                   source=scene_source(self.assets,102001)[1])
        payload = compile_map(self.assets,doc)
        self.assertEqual(payload["changes"],[])
        self.assertEqual(payload["treasures"],[dict(chest,locator=1)])
        for bad in [dict(id=2402),dict(items=[dict(id=100014,count=51)]),dict(items=[dict(id=99999999,count=1)]),
                    dict(coins=-1),dict(money=1<<63),dict(items=chest["items"]*2),
                    dict(items=[chest["items"][0]]*2),dict(items=[dict(id=100014,count=False)])]:
            with self.assertRaises(ValueError):
                compile_map(self.assets,dict(doc,treasures={key:dict(chest,**bad)}))
        self.assertEqual(compile_map(self.assets,dict(doc,treasures={key:dict(chest,items=[])}))["treasures"][0]["items"],[])

    def test_routes(self):
        from map_detail import scene_source,semantic
        for number,key in [(107001,"locator/6/0"),(103002,"locator/8/6"),(108001,"locator/8/2")]:
            folder,source,*_=scene_source(self.assets,number)
            original=next(r for r in semantic(self.assets,folder,number) if r["key"]==key)["route"]
            def route(**options):
                return compile_map(self.assets,dict(DOC,map=number,source=source,changes={},
                    routes={key:dict(original,**options)}))["routes"][0]
            if number==108001:
                self.assertEqual(original["points"],[])
                self.assertEqual(len(route(points=[[0,0,0],[1,0,0]])["points"]),2)
            else:
                self.assertEqual(route(direction=2)["points"],original["points"])
            for bad in [dict(points=[]),dict(points=[[0,0,0],[0,0,0]]),dict(direction=4),
                        dict(flags=4),dict(speed=-2),dict(maximum=1000)]:
                with self.assertRaises(ValueError):
                    route(**bad)

    def test_links(self):
        door,exit_key="locator/7/0","locator/6/0"
        def tower(key,**values):
            return compile_map(self.assets,dict(DOC,changes={},links={key:values}))["links"][0]
        self.assertEqual(tower(door,mode=0)["locator"],10)
        self.assertEqual(tower(exit_key,destination=107001,point=7)["point"],7)
        self.assertEqual(tower(exit_key,mode=3,menu=3)["menu"],3)
        for key,data in [(door,dict(mode=3)),(exit_key,dict(destination=107001,point=987654)),
                         (exit_key,dict(mode=3)),(exit_key,dict(mode=True)),(ANCHOR,{})]:
            with self.assertRaises(ValueError):
                tower(key,**data)
        from map_detail import scene_source
        def warp(number):
            return compile_map(self.assets,dict(DOC,map=103001,source=scene_source(self.assets,103001)[1],
                changes={},links={"locator/0/0":dict(destination=number)}))["links"][0]
        self.assertEqual(warp(2)["destination"],2)
        for invalid in [0,3,200]:
            with self.assertRaises(ValueError):
                warp(invalid)

    def test_triggers(self):
        from map_detail import scene_source
        def document(map_id, key, field, bounds):
            zone=dict(target=key,field=field,option=0,bounds=bounds)
            return dict(format=1,map=map_id,build="11797782",changes={},volumes={f"{key}/0/{field}":zone},
                        source=scene_source(self.assets,map_id)[1])
        area=dict(center=[0,1,0],size=[4,2,3],radius=1)
        extra=dict(center=[4,1,0],size=[2.5,2,3],radius=1)
        doc=document(102001,"locator/9/0","collider_start_",[area,extra])
        trigger=compile_map(self.assets, doc)["volumes"][0]
        self.assertEqual((trigger["shape"],trigger["locator"],trigger["bounds"]),(1,1,[area,extra]))
        sphere=compile_map(self.assets, document(102001,"locator/8/0","collider_interact_",[area]))["volumes"][0]
        self.assertEqual(sphere["shape"],2)
        for bad in [[],[dict(area,size=[-1,2,3])],[dict(area,radius=float("nan"))],[dict(area,center=[1,2])]]:
            with self.assertRaises(ValueError):
                compile_map(self.assets,document(102001,"locator/9/0","collider_start_",bad))
        with self.assertRaises(ValueError):
            compile_map(self.assets,document(102001,"locator/8/0","collider_start_",[area]))

    def test_passability(self):
        from map_detail import scene_source
        key="object/952"
        door=compile_map(self.assets,dict(DOC,changes={},passable={key:True}))["changes"][0]
        self.assertTrue(door["passable"])
        self.assertEqual(door["targets"][0]["path"][-1]["name"],"door_joint001")
        for bad in [{key:1},{"object/1":True},{"locator/6/0":True}]:
            with self.assertRaises(ValueError):
                compile_map(self.assets,dict(DOC,changes={},passable=bad))
        def forest(key,field,opened):
            zone=dict(target=key,field=field,option=0,passable=opened,bounds=[dict(center=[1,2,3],size=[1,4,8],radius=1)])
            return compile_map(self.assets,dict(DOC,changes={},map=102001,source=scene_source(self.assets,102001)[1],
                volumes={f"{key}/0/{field}":zone}))["volumes"][0]
        for opened in [True,False]:
            wall=forest("locator/11/0","collider_wall_",opened)
            self.assertTrue(wall["solid"])
            self.assertEqual(wall["passable"],opened)
        with self.assertRaises(ValueError):
            forest("locator/9/0","collider_start_",True)

    def test_bad_inputs(self):
        for args in (dict(changes={}), dict(build="11797781"), dict(source="wrong"),
                     dict(changes={"object/99999999":POSE}), dict(changes={KEY:dict(POSE,scale=0)}),
                     dict(changes={KEY:dict(POSE,y=float("nan"))}), dict(changes={KEY:dict(POSE,stretchZ=100)})):
            with self.subTest(args=args), self.assertRaises(ValueError):
                compile_map(self.assets,dict(DOC,**args))
        with self.assertRaises(ValueError):
            json.loads('{"x":0,"x":1}', object_pairs_hook=unique)
        with self.assertRaises(ValueError):
            compile_map(self.assets,DOC,102001)

    def test_pin_and_group(self):
        result = compile_map(self.assets,DOC)["changes"]
        self.assertEqual(len(result),1)
        slot = result[0]
        self.assertEqual((slot["locator"],slot["variant"],slot["slot"],slot["pin"],slot["id"]),(3,0,1,2,112))
        for a,b in zip(slot["position"],[-35.75,8,-11.5]):
            self.assertAlmostEqual(a,b,5)
        self.assertEqual(slot["angles"],[0,45,0])
        self.assertEqual(slot["scale"],[1.3]*3)
        doc = copy.deepcopy(DOC)
        doc["changes"][ANCHOR] = dict(POSE,px=-33.32,pz=-14.29,x=0,z=0,y=2,angle=0,scale=1)
        members = [r for r in compile_map(self.assets,doc)["changes"] if r["kind"]=="field" and not r["variant"]]
        self.assertEqual(sorted(row["slot"] for row in members),[0,1,2])
        for member in members:
            self.assertAlmostEqual(member["position"][1],10,5)
            self.assertEqual(member["scale"],[1.3]*3 if member["slot"]==1 else [1]*3)

    def test_geometry_and_axis_factors(self):
        doc = dict(DOC,changes={"object/7242":dict(POSE,tiltX=-15,tiltZ=30,stretchY=2)})
        floor = compile_map(self.assets,doc)["changes"][0]
        self.assertEqual(floor["targets"][0]["path"][-1]["name"],"floor_model003")
        self.assertEqual(floor["angles"],[-15,45,30])
        self.assertEqual(floor["scale"],[1.3,2.6,1.3])

    def test_instance_operations(self):
        key = "new/"+"a"*32
        spec = dict(template=KEY,id=112,slot=3,x=-36,y=8,z=-12)
        doc = dict(DOC,changes={},added={key:spec},removed={KEY:"slot 2"})
        added,removed = compile_map(self.assets,doc)["changes"]
        self.assertEqual((added["action"],added["slot"],added["pin"],added["position"]),("add",3,4,[-36,8,-12]))
        self.assertEqual((removed["action"],removed["key"]),("remove",KEY))
        replacement = dict(doc,added={key:dict(spec,slot=1,id=110)})
        self.assertEqual(compile_map(self.assets,replacement)["changes"][0]["id"],110)
        for invalid in (dict(slot=0),dict(slot=6),dict(id=999999),dict(template=key),dict(y=float("nan"))):
            with self.subTest(invalid=invalid), self.assertRaises(ValueError):
                compile_map(self.assets,dict(doc,added={key:dict(spec,**invalid)}))
        with self.assertRaises(ValueError):
            compile_map(self.assets,dict(doc,added={key:spec,"new/"+"b"*32:spec}))
        with self.assertRaises(ValueError):
            compile_map(self.assets,dict(doc,added={},removed={KEY[:-1]+str(i):"del" for i in range(3)}))

    def test_visual_instance(self):
        key = "new/"+"c"*32
        spec = dict(template="object/7242",id=0,origin=[1,8,2],x=1,y=9,z=2)
        doc = dict(DOC,changes={},added={key:spec},removed={"object/7242":"floor"})
        added,removed = compile_map(self.assets,doc)["changes"]
        self.assertEqual(added["targets"][0]["id"],7242)
        self.assertEqual(added["offset"],[0,1,0])
        self.assertEqual(removed["action"],"remove")

    def test_regions(self):
        key="a"*32
        template=dict(id=key,name="Studio",center=[0,80,0],gate=[0,0,0],cell=2,height=5,interior=True,
                      layout=["S.#","..#","..E"])
        def areas(**kw):
            return compile_map(self.assets,dict(DOC,changes={},regions={key:dict(template,**kw)}))
        self.assertEqual(areas()["regions"],[template])
        self.assertFalse(areas(interior=False)["regions"][0]["interior"])
        for bad in [dict(center=[0,0,0]),dict(layout=["S.#","###","..E"]),dict(layout=["S..",".E","..."]),
                    dict(layout=["S..","..S","..E"]),dict(layout=["S..","..x","..E"]),dict(height=0),dict(cell=11)]:
            with self.assertRaises(ValueError):
                areas(**bad)
        other="b"*32
        with self.assertRaises(ValueError):
            compile_map(self.assets,dict(DOC,changes={},regions={key:template,other:dict(template,id=other,gate=[10,0,0])}))

    def test_lighting(self):
        env=dict(ambient="#445566",sky="#AABBCC",sun="#ffc488",fog="#778899",density=.04,intensity=1.2,yaw=255,elevation=40)
        doc=dict(DOC,changes={},environment=env)
        payload=compile_map(self.assets,doc)
        self.assertEqual(payload["changes"],[])
        self.assertEqual(payload["environment"],env)
        for bad in [dict(sky="#FFF"),dict(density=float("nan")),dict(elevation=92),dict(intensity=-1),dict(sun=None)]:
            with self.assertRaises(ValueError):
                compile_map(self.assets,dict(doc,environment=dict(env,**bad)))

    def test_decoration(self):
        key="new/"+"e"*32
        def body(**values):
            physics=dict(dict(mode=2,mass=4.5,gravity=True,size=[1,.9,.8]),**values)
            spec=dict(template="lod/31504",id=0,origin=[1,8,2],x=1,y=9,z=2,physics=physics)
            return compile_map(self.assets,dict(DOC,changes={},added={key:spec}))["changes"][0]
        self.assertEqual(body()["physics"]["mass"],4.5)
        self.assertEqual(body(mode=1)["physics"]["mode"],1)
        for bad in [dict(mass=0),dict(size=[0,1,1]),dict(mode=3),dict(gravity="false")]:
            with self.assertRaises(ValueError):
                body(**bad)

    def test_publish(self):
        with tempfile.TemporaryDirectory() as work:
            root = Path(work)
            path = root/"108001.svsmap.json"
            text = json.dumps(DOC)
            path.write_text(text,encoding="utf-8")
            def publish(snapshot=text):
                return export_map(self.assets,path,MANAGER/"gui/bin",108001,root/"out",snapshot)
            with self.assertRaises(ValueError):
                publish("changed")
            with patch("map_export.cli",side_effect=ValueError("test")), self.assertRaises(ValueError):
                publish()
            self.assertEqual(list((root/"out").iterdir()),[])
            first = publish()
            self.assertEqual(first,publish())
            with ZipFile(first["runtime"]) as z:
                adapter = json.loads(z.read("manifest.json"))
                self.assertEqual(adapter["id"], "local.svs.studio.transforms")
                self.assertGreaterEqual(tuple(map(int,adapter["version"].split("."))), (1,1,1))
            with ZipFile(first["archive"]) as z:
                manifest = json.loads(z.read("manifest.json"))
                self.assertEqual(manifest["dependencies"], [
                    dict(id=adapter["id"], version=f'>={adapter["version"]} <2.0.0')])
                self.assertEqual(len(z.namelist()),2)
                data = json.loads(z.read("payload/BepInEx/plugins/StudioMapTransforms/Maps/108001.json"))
                self.assertEqual(data,compile_map(self.assets,DOC))
            Path(first["archive"]).write_bytes(b"damaged")
            with self.assertRaises(FileExistsError):
                publish()
            self.assertEqual(path.read_text(encoding="utf-8"),text)


if __name__=="__main__":
    unittest.main()

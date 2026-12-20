"""Source-owned palettes, costume motion fallbacks and uncommon ISM2 layouts."""
from types import SimpleNamespace
import unittest
import numpy as np
from donor_console_gear import choices,select,weapon_grip
from donor_costume_motion import locate,pc_entry
from donor_motion import auxiliary_track
from donor_static import attach
from motion_catalog import mk2_channels
from rebirth_ism import signed_seam,skin_parents
from rebirth_rig import target_weights


def gear(kind,ident,model,colour):
    root=f"MODEL/CHARA/{model:03}/"
    return dict(name=f"Item {ident}",id=ident,mesh=root+"002.ism2",modelId=model,
                kind=kind,textureRoot=root+f"TEXTURE/{colour:03}/",textureSet=colour,linkOffset=ident*292)


def fixture():
    body=gear("costume",81,1,1)
    dress=gear("costume",82,2,4)
    weapon=gear("weapon",90,8,2)
    entry=dict(gear=dict(costume=[body,dress],weapon=[weapon],accessory=[]),
               defaults=dict(costume=81,weapon=90,accessory=91),
               missingDefaults=dict(accessory=["head.ism2"]))
    person=dict(playerId=1,forms={"normal":dict(itemId=81,mesh=body["mesh"])})
    source=SimpleNamespace(game=16,_console_gear={1:entry})
    paths={"MODEL/CHARA/001":{"001":("game","base/001"),"002":("game","base/002")},
           "MODEL/CHARA/002":{"002":("game","chosen/002"),"003":("game","chosen/003")}}
    return source,person,paths


class OutfitTests(unittest.TestCase):
    def test_choice_and_compatible_motion(self):
        src,person,paths=fixture()
        base=person["forms"]["normal"]["mesh"]
        row,=choices(src,[{"id":"1","forms":{"normal":base}}],paths)
        a,b=row["gear"]["costume"]
        self.assertNotIn("clips",a)
        self.assertEqual(b["clips"],["001","002","003"])
        self.assertEqual(b["nativeClips"],["001"])
        select(src,person,dict(slot="normal",costume=82,weapon=90))
        form=person["forms"]["normal"]
        self.assertEqual(form["textureSet"],4)
        self.assertEqual(form["textureRoot"],"MODEL/CHARA/002/TEXTURE/004/")
        self.assertEqual([x["id"] for x in form["outfit"]],[90])
        self.assertEqual(locate(paths,form,"001"),("game","base/001"))
        self.assertEqual(locate(paths,form,"002"),("game","chosen/002"))
        self.assertEqual(locate(paths,form,"003"),("game","chosen/003"))
        for key in ("0001","04","0/1","-01","../001","００１",1):
            with self.subTest(key=key),self.assertRaises(ValueError):locate(paths,form,key)

    def test_missing_part_visible_only_for_default(self):
        src,person,_=fixture()
        select(src,person,{},preview=True)
        self.assertEqual(person["forms"]["normal"]["missingParts"],["head.ism2"])
        for request in (dict(slot="normal",accessory=91),dict(slot="hdd",costume=82),
                        dict(slot="normal",weapon=82),dict(slot="normal",costume=90)):
            src,person,_=fixture()
            with self.subTest(request=request),self.assertRaises(ValueError):select(src,person,request)

    def test_outfit_does_not_change_default(self):
        src,person,_=fixture()
        select(src,person,dict(slot="normal",motion="001"))
        self.assertNotIn("outfit",person["forms"]["normal"])
        self.assertNotIn("motionOrigin",person["forms"]["normal"])
        self.assertNotIn("clips",src._console_gear[1]["gear"]["costume"][1])

    def test_pc_four_digit_identity_and_dlc(self):
        arc="data/GAME200000.pac"
        root="model/chara/002"
        urls=[root+"/motion/"+k+".cl3" for k in ("001","0001","006")]
        def choose(path,package):
            if path==urls[2] or package!=arc:raise ValueError("different source")
            return SimpleNamespace(name=path,size=4)
        src=SimpleNamespace(game=5,entries=dict.fromkeys(urls),choose=choose)
        form=dict(mesh=root+"/002.ism2",meshArchive=arc)
        self.assertEqual(pc_entry(src,form,"0001").name,urls[1])
        self.assertEqual(pc_entry(src,form,1).name,urls[0])
        with self.assertRaises(ValueError):pc_entry(src,form,6)
        with self.assertRaises(ValueError):pc_entry(src,dict(form,meshArchive=None),1)

    def test_intermediate_unweighted_joints(self):
        self.assertEqual(skin_parents({0:0,1:51},{0:-1,41:0},{51:50,50:41}),[-1,0])
        self.assertEqual(skin_parents({0:0,1:51},{0:-1,41:0},{}),[-1,-2])
        with self.assertRaises(ValueError):skin_parents({0:50},{0:-1},{50:51,51:50})

    def test_signed_uv_seam_preserves_source(self):
        positions=np.zeros((2,3))
        normals=np.ones((2,3))
        uv=np.array([[0,1],[1,1]])
        joints=np.array([[0,1,2,3]]*2)
        weights=np.array([[2,.25,-1.25,0]]*2)
        before=weights.copy()
        args=(positions,normals,uv,joints,weights)
        self.assertEqual(signed_seam(16,*args),[0,1])
        np.testing.assert_array_equal(weights,before)
        with self.assertRaises(ValueError):signed_seam(15,*args)
        positions[0,0]=1
        with self.assertRaises(ValueError):signed_seam(16,*args)

    def test_bound_mk2_toe_and_clip_scale(self):
        view=dict(mk2Bones=["root","L_foot_02"],bones=["root","L_toe"],parents=[-1,0],motionScale=71)
        channels={"root":{1:np.array([[0,.8,0]])},"L_foot_02":{2:"bound"},"L_toe":{2:"tip"}}
        local,track=mk2_channels(view,channels,"901")
        self.assertEqual(track["L_toe"][2],"bound")
        self.assertEqual(local["motionScale"],.71)
        self.assertEqual(view["motionScale"],71)
        self.assertEqual(mk2_channels(view,channels,"951")[0]["motionScale"],71)
        with self.assertRaises(ValueError):mk2_channels(dict(view,mk2Bones=["root"]),channels,"901")

    def test_signed_seam_requires_identical_inherited_head_transform(self):
        names=["head","hair1","hair2","hair3"]
        mesh=dict(joints=np.array([[1,2,3,0]]*2),weights=np.array([[2,.25,-1.25,0]]*2),
                  signedWeightVertices=[0,1],parents=[-1,0,1,1])
        rest=np.repeat(np.eye(4)[None],4,axis=0)
        rest[:,0,3]=np.arange(4)
        world=rest.copy()
        world[:,2,3]=.1
        joints,weights,records=target_weights(mesh,names,rest,world)
        self.assertEqual(len(records),2)
        self.assertEqual(records[0]["weights"],[2,.25,-1.25,0])
        self.assertEqual(weights.tolist(),[[1,0,0,0]]*2)
        self.assertTrue(np.all(joints==0))
        self.assertEqual(mesh["weights"][1,2],-1.25)
        for altered in (["neck",*names[1:]],names[:-1]+["R_hand"]):
            with self.assertRaises(ValueError):target_weights(mesh,altered,rest,world)
        world[3,0,3]+=.0001
        with self.assertRaises(ValueError):target_weights(mesh,names,rest,world)

    def test_motion_helpers_exclude_ancestors(self):
        names=["root","helper","neck","hair","head"]
        mesh=dict(bones=names,parents=[-1,0,1,4,2])
        self.assertFalse(auxiliary_track(mesh,"helper"))
        self.assertFalse(auxiliary_track(mesh,"neck"))
        self.assertTrue(auxiliary_track(mesh,"hair"))

    def test_world_grip_position_follows_hand(self):
        view=dict(bones=["root","R_hand","point","R_weapon","L_hand"],
                  parents=[-1,0,0,2,0],rest=np.repeat(np.eye(4)[None],5,axis=0),
                  vertices=np.zeros((1,3)),normals=np.zeros((1,3)),uv=np.zeros((1,2)),
                  joints=np.zeros((1,4),dtype=np.uint16),weights=np.zeros((1,4)),parts={})
        view["rest"][3,0,3]=-.6
        grip,driver=weapon_grip(view,"R")
        self.assertEqual((grip,driver),("R_weapon","R_hand"))
        self.assertEqual(weapon_grip(view,"L"),("L_hand",None))
        part=dict(vertices=np.zeros((3,3)),normals=np.zeros((3,3)),uv=np.zeros((3,2)),
                  parts={"prop":np.array([[0,1,2]])})
        attach(view,{},part,{"prop_c":object()},"weapon",grip,rigid_part=True,driver=driver)
        self.assertEqual(view["vertices"][1,0],-.6)
        self.assertEqual(view["rigidAttachments"],[(1,4,1)])
        self.assertTrue(np.all(view["joints"][1:,0]==1))
        view["parents"][3]=4
        self.assertEqual(weapon_grip(view,"R"),("R_weapon",None))


if __name__=="__main__":
    unittest.main()

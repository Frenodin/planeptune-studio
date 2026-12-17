import tempfile
import unittest
import json
from pathlib import Path
from catalog import game_assets
from stand import SOURCE
from records import Records,command


class RecordTests(unittest.TestCase):
    def setUp(self):
        ctx=game_assets(SOURCE)
        self.a=ctx.__enter__()
        self.addCleanup(ctx.__exit__,None,None,None)
        folder=tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root=Path(folder.name)
        self.rev=command(self.a,dict(cmd="list",kind="item"),self.root)["revision"]

    def call(self,kind,n,cmd="detail",**kw):
        result=command(self.a,dict(kind=kind,id=n,cmd=cmd,revision=self.rev,**kw),self.root)
        if "revision" in result:self.rev=result["revision"]
        return result

    def change(self,kind,origin,n=None,**fields):
        d=self.call(kind,origin)["detail"]
        values=dict(d["values"],**{k:str(v) for k,v in fields.items()})
        return self.call(kind,n or origin,"save",prototype=d["prototype"],values=values,create=bool(n))

    def db(self):
        return Records(self.a,json.loads((self.root/"Records.svsdata.json").read_bytes()))

    def test_inventory(self):
        for i,k in enumerate([100001,200502,300101,400001]):
            d=self.change("item",k,600001+i,name="Test "+str(k),buy=510,sell=125,str=17)["detail"]
            self.assertEqual(d["title"],"Test "+str(k))
        self.change("item",200502,buy=555)
        self.change("item",300102,sell=35)
        self.change("shop",91017,95000,item=600002,condition=0)
        self.change("shop",91017,active=0)
        db=self.db()
        self.assertIn(("shop",91017),db.deleted)
        self.assertEqual(db.row("shop",95000)["item_id_"],600002)
        self.assertEqual(db.row("item",600002)["param_"]["str_"],17)
        self.assertEqual(db.row("item",200502)["money_buy_"],555)
        self.assertEqual(db.row("item",300102)["money_sell_"],35)
        self.assertEqual(len(db.listing("item")),727)
        with self.assertRaises(ValueError):self.change("item",200502,stock=-1)
        with self.assertRaises(ValueError):self.change("item",200502,model=300101)
        with self.assertRaises(ValueError):self.change("shop",91017,item=999999)
        with self.assertRaises(ValueError):self.call("item",600002,"reset")
        with self.assertRaises(ValueError):self.change("item",200502,600001)
        out=self.call("shop",None,"export")
        self.assertEqual(len(out["bundles"]),3)
        self.assertEqual(out["total"],8)
        self.call("shop",95000,"reset")
        self.call("item",600002,"reset")
        self.assertEqual(len(self.db().listing("item")),726)
    def test_skills(self):
        self.change("effect",1,31,name="Пульс",power=8,interval=60,duration=600)
        self.change("skill",2011,15000,name="Test skill",action=1012,hero=1,level=31,status0=31,skill_power_=144)
        self.change("skill",2051,15001,name="Test EXE",hero=1,level=32,action=1051)
        db=self.db()
        skill=db.row("skill",15000)
        self.assertEqual(skill["unusual_id_"][0],31)
        self.assertEqual(skill["action_name_"],db.skills[1012]["action_name_"])
        self.assertEqual(db.row("skill",15001)["trans_direction_no_"],10)
        self.assertEqual(db.row("effect",31)["time_"],600)
        self.assertEqual(db.row("skill",15000)["skill_power_"],144)
        self.assertEqual(db.bindings[1]["originals"],[1051])
        self.assertEqual(db.bindings[0]["originals"],[1012])
        with self.assertRaises(ValueError):self.change("skill",2011,15002,action=1051)
        with self.assertRaises(ValueError):self.call("effect",31,"reset")
        with self.assertRaises(ValueError):self.change("skill",2011,15002,level=999)
        out=self.call("skill",None,"export")
        plugin=Path(out["path"])/"BepInEx/plugins/StudioSkillAssignments"
        self.assertTrue((plugin/"StudioSkillAssignments.dll").exists())
        self.assertEqual(json.loads((plugin/"assignments.json").read_bytes()),db.bindings)
        unlocks=next(v for k,v in db.output.items() if k.endswith("/DbUnlock.asset"))
        self.assertEqual([u["key_level_"] for u in unlocks.values()],[31,32])
    def test_branches_and_rewards(self):
        from records import validate
        db=Records(self.a,{"changes":{}})
        self.assertEqual(len(db.base["ai"]),230)
        self.assertEqual(len(db.base["reward"]),497)
        for k in ("ai","reward"):
            for n,r in db.base[k].items():
                vals=validate(db.schema(k,r),{key:str(value) for key,value in db.defaults(k,r).items()})
                if k=="ai":self.assertEqual(db.ai.apply(n,vals),db.ai.tree(n))
        self.change("ai",110,b0_AttackAction_wait_time_="1,25",b0_short_range_0_0=28,
                    b0_AttackAction_short_range__0_probability_=75,b0_AttackAction_short_range__1_probability_=25)
        with self.assertRaises(ValueError):self.change("ai",110,b0_Range_middle_to_long_=5)
        with self.assertRaises(ValueError):self.change("ai",110,b0_AttackAction_short_range__0_probability_=95)
        with self.assertRaises(ValueError):self.change("ai",110,b0_short_range_0_0=999)
        with self.assertRaises(ValueError):self.change("ai",110,b0_HatePoint_range_short_="nan")
        self.change("reward",1230,share=5)
        self.change("reward",2010001,item0=100001,count0=3)
        with self.assertRaises(ValueError):self.change("reward",2010001,item0=0)
        with self.assertRaises(ValueError):self.change("reward",2010001,item1=99999999,count1=1)
        db=self.db()
        act=db.ai_changes[db.ai.paths[110]]["AIList"][0]["AttackAction"]
        self.assertEqual(act["short_range_"][0]["action_name_"],[28])
        self.assertEqual(act["wait_time_"],1.25)
        self.assertEqual(db.row("reward",1230)["achieve_share_"],5)
        self.assertEqual(db.row("reward",2010001)["reward_"]["reward_item_"][0]["count_"],3)
        self.assertEqual(len(self.call("ai",None,"export")["bundles"]),2)
    def test_story(self):
        story=[dict(lane=0,kind="line",actor="А",text="Старт, выбор"),
               dict(lane=1,kind="line",actor="Б",text="Первая ветка"),
               dict(lane=1,kind="item",a=100001,b=1),
               dict(lane=2,kind="wait",a=200),
               dict(lane=2,kind="line",actor="В",text="Вторая ветка"),
               dict(lane=3,kind="shot",a=30,b=0,c=120,time=300)]
        text=json.dumps(story,ensure_ascii=False)
        self.change("story",41010,80001,name="Проверка",previous=1230,left="Да",right="Нет",script=text)
        self.change("camera",1,camera_offset_distance_="4,25")
        db=self.db()
        quest=db.row("story",80001)
        self.assertEqual(quest["event_"]["event_id_"],80080001)
        self.assertEqual(quest["event_"]["occur_"]["require_"][0]["target_"],1230)
        self.assertEqual(quest["event_"]["locate_"]["data_"],[102001,0])
        self.assertEqual(db.cam_tree["settings_"][0]["camera_offset_distance_"],4.25)
        self.assertEqual(len(db.base["camera"]),8)
        for k,r in db.base["camera"].items():self.assertEqual(len(db.defaults("camera",r)),21)
        with self.assertRaises(ValueError):self.change("camera",1,camera_offset_distance_=-2)
        with self.assertRaises(ValueError):self.change("story",80001,left="")
        with self.assertRaises(ValueError):self.change("story",80001,previous=80001)
        with self.assertRaises(ValueError):self.change("story",80001,script=text.replace("100001","99999999"))
        out=Path(self.call("story",None,"export")["path"])/"BepInEx/plugins/StudioStory"
        from quest_catalog import scene_data
        for key,english in [("jp",False),("multi",True)]:
            data=(out/"Resources"/f"80080001.{key}.csv").read_text("utf-8-sig")
            self.assertEqual(data.count("eROUTE_LABEL"),3)
            self.assertIn("eBG_SET_SCALE",data)
            result=scene_data(data,english)
            self.assertEqual(result["lines"][1]["text"],"Первая ветка")
            self.assertEqual(result["awards"][0]["id"],100001)
        self.assertTrue((out/"StudioStory.dll").is_file())


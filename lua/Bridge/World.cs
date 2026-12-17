using System;
using System.Collections.Generic;
using System.Linq;
using System.Reflection;
using System.Text.Json;
using UnityEngine;
using Game.Effect;
using World=System.Collections.Generic.Dictionary<string,object>;
using Obj=UnityEngine.Object;

namespace Svs.LuaHost;

public sealed partial class ScriptPump {
    static uint field;
    internal static bool Starting;
    static float fieldTime;
    static readonly Dictionary<int,MapLocator.LocatorType> objects=new();
    static readonly Dictionary<int,Transform> roots=new();
    static readonly Dictionary<int,(Transform Root,MapColliderComponent Hit,bool Sensor)> staged=new();
    static void ColliderReady(MapLocatorCollider __instance,GameObject __0,MapLocator.LocatorType __1,MapColliderComponent __result){
        try{
            int id=Key(__1); if(id==0 || __0==null || __result==null)return;
            if(!staged.TryGetValue(id,out var old) || !old.Sensor || __instance.is_trigger_)
                staged[id]=(__0.transform,__result,__instance.is_trigger_);
            if(field!=0 && objects.TryGetValue(id,out var loc) && loc.name_==__1.name_){
                roots[id]=__0.transform;
                if(__instance.is_trigger_)triggers[id]=__result;
            }
        }catch(Exception e){S?.Fault("collider",e);}
    }
    static readonly Dictionary<int,MapColliderComponent> triggers=new();
    static readonly Dictionary<int,RpgUnit> units=new();
    static readonly Dictionary<int,string> kinds=new();
    static readonly HashSet<uint> itemIds=new(),questIds=new(),skillIds=new();
    static Func<RpgUnit,bool>? isNext;
    static Func<RpgUnit,bool,bool>? requestNext;
    static bool inBattle;
    static float battleSince;
    static void FindHeroApi(){
        var type=AppDomain.CurrentDomain.GetAssemblies().Select(a=>a.GetType("Planeptune.Characters.HeroSkins")).FirstOrDefault(t=>t!=null);
        isNext=type?.GetMethod("IsNext")?.CreateDelegate<Func<RpgUnit,bool>>();
        requestNext=type?.GetMethod("RequestNext")?.CreateDelegate<Func<RpgUnit,bool,bool>>();
    }
    static string Form(RpgUnit u)=>isNext?.Invoke(u)==true?"next":u.IsTrans()?"hdd":"normal";
    internal static void Reset(){
        ReleaseScene(null,"reset");
        ReleaseRoutes(null,"reset");
        Starting=false;events.Clear();field=0;inBattle=false;objects.Clear();roots.Clear();triggers.Clear();units.Clear();kinds.Clear();
        seenEnemies.Clear();lastHero=0;lastForm="";inside.Clear();RestoreCamera();
        notice="";talk=null;lastLine=null;nextLineCheck=0;nextPoll=0;nextTimer=Time.unscaledTime+1;
    }
    internal static void Field(uint id){
        Reset();field=id;Starting=id!=0;fieldTime=Time.unscaledTime;
        if(id==0)return;
        try{
            var all=DungeonMain.GetDungeonMain()?.GetMapLocatorRuntime()?.locator_loader_?.map_locator_all_?.locator_type_list_;
            if(all!=null)for(int i=0;i<all.Count;i++){
                var list=all[i]?.locator_type_;if(list==null)continue;
                for(int j=0;j<list.Count;j++){
                    var row=list[j];int k=Key(row);
                    if(k>0 && row!=null)objects.TryAdd(k,row);
                }
            }
            foreach(var pair in staged){
                if(!objects.ContainsKey(pair.Key) || pair.Value.Root==null || pair.Value.Hit==null)continue;
                roots[pair.Key]=pair.Value.Root;
                if(pair.Value.Sensor)triggers[pair.Key]=pair.Value.Hit;
            }
            staged.Clear();
            RefreshUnits();
        }catch(Exception e){ScriptPlugin.session?.Fault("field",e);}
    }
    static void Collect(){
        foreach(var t in Obj.FindObjectsOfType<MapColliderComponent>()){
            if(t==null || t.locator_type_==null || t.collider_game_object_==null)continue;
            int k=Key(t.locator_type_);
            if(k==0 || !objects.ContainsKey(k))continue;
            var col=t.collider_game_object_.GetComponent<Collider>();
            if(col!=null && col.isTrigger)triggers.TryAdd(k,t);
            var parent=t.collider_game_object_.transform.parent;
            if(parent!=null && parent.name.Contains(t.locator_type_.name_))roots.TryAdd(k,parent);
        }
    }
    static int Key(MapLocator.LocatorType? loc){
        if(loc==null || loc.number_>999999)return 0;
        long key=((long)loc.locator_type_id_+1)*1000000+loc.number_;
        return key is >0 and <=int.MaxValue?(int)key:0;
    }
    static void RefreshUnits(){
        units.Clear();kinds.Clear();
        var session=S!;
        if(!session.Uses("hero") && !session.Uses("form") && !session.Uses("skill") && !session.Uses("animation") && !session.Uses("battle") && !session.Uses("enemy") && !session.Uses("npc") && !session.Listening("enemy.spawn"))return;
        void Add(RpgUnit? u,string kind,int slot){
            if(u==null || (slot>=0 && !u.gameObject.activeInHierarchy))return;
            int id=kind=="npc"?slot+1:(int)u.GetCharaID();
            if(id<1)return;
            int key=kind=="hero"?id:kind=="enemy"?10000000+slot:20000000+slot;
            units[key]=u;kinds[key]=kind;
        }
        for(int i=0;i<Math.Min(32,RpgCore.GetListRpgUnitPlayerMax());i++)Add(RpgCore.GetListRpgUnitPlayerUnit(i),"hero",i);
        if(inBattle && BattleMain.Exists)Add(BattleMain.Instance?.MainPlayerProduction?.RpgUnit,"hero",-1);
        if(!inBattle)Add(DungeonMain.GetDungeonMain()?.unit_control_?.GetRpgUnit(),"hero",-1);
        if(inBattle){
            for(uint i=0;i<Math.Min(256u,RpgCore.GetRpgUnitBattleEnemyListCount());i++)Add(RpgCore.GetRpgUnitBattleEnemyList(i),"enemy",(int)i);
        }else for(int i=0;i<Math.Min(256,RpgCore.GetListRpgUnitEnemyMax());i++)Add(RpgCore.GetListRpgUnitEnemyUnit(i),"enemy",i);
        for(int i=0;i<Math.Min(128,RpgCore.GetListRpgUnitNpcMax());i++)Add(RpgCore.GetListRpgUnitNpcUnit(i),"npc",i);
    }
    static RpgUnit? Unit(string type,int id){
        if(units.TryGetValue(id,out var exact) && exact!=null && kinds[id]==type)return exact;
        var found=units.Where(p=>kinds[p.Key]==type && p.Value!=null && (type=="npc"?p.Key-19999999==id:p.Value.GetCharaID()==id)).Take(2).ToList();
        return found.Count==1?found[0].Value:null;
    }
    static object Point(Vector3 p)=>new{x=p.x,y=p.y,z=p.z};
    internal static object Capture(string name,object data){
        if(S?.Inspecting==true && field!=0)RefreshUnits();
        var result=new World();
        World Section(string key){var next=new World();result[key]=next;return next;}
        var map=Section("map");map["current"]=map[field.ToString()]=new{id=field,objects=objects.Count,triggers=triggers.Count};
        Section("battle")["current"]=new{active=inBattle,playing=inBattle && BattleMain.Exists && BattleMain.Instance!=null && BattleMain.Instance.IsBattleStateMain(),seconds=inBattle?Time.time-battleSince:0f};
        Section("ui")["current"]=new{width=Screen.width,height=Screen.height,language=EnglishUI?"en":"ru"};
        if(field==0)return result;
        var hero=Section("hero");var npc=Section("npc");var enemy=Section("enemy");var form=Section("form");
        var session=S!;
        foreach(var entry in units){
            if(!session.Uses(kinds[entry.Key]) && !(session.Uses("form") && kinds[entry.Key]=="hero"))continue;
            var unit=entry.Value;if(unit==null)continue;
            string key=entry.Key.ToString();var pos=Point(unit.transform.position);
            switch(kinds[entry.Key]){
                case "hero":{
                    var p=unit.GetTotalParameter();if(p==null)continue;
                    string shape=Form(unit);
                    hero[key]=new{id=entry.Key,hp=unit.GetNowHp(),maxHp=unit.GetMaxHp(),level=unit.GetLevel(),str=p.Str,vit=p.Vit,@int=p.Int,men=p.Men,agi=p.Agi,tec=p.Tec,luc=p.Luk,form=shape,position=pos};
                    form[key]=new{id=entry.Key,name=shape};
                    if(!hero.ContainsKey("current") || unit.GetCharaID()==lastHero){hero["current"]=hero[key];form["current"]=form[key];}
                    break;
                }
                case "enemy":{
                    uint id=unit.GetCharaID();
                    enemy[key]=new{id,handle=entry.Key,hp=unit.GetNowHp(),maxHp=unit.GetMaxHp(),level=unit.GetLevel(),position=pos};
                    enemy.TryAdd(id.ToString(),enemy[key]);enemy.TryAdd("current",enemy[key]);break;
                }
                case "npc":npc[key]=new{id=entry.Key-19999999,handle=entry.Key,position=pos};npc[(entry.Key-19999999).ToString()]=npc[key];npc.TryAdd("current",npc[key]);break;
            }
        }
        var obj=Section("object");var trigger=Section("trigger");
        if(session.Uses("object"))foreach(var pair in objects.Take(512)){
            var l=pair.Value;if(l==null)continue;
            obj[pair.Key.ToString()]=new{id=pair.Key,name=l.name_,number=l.number_,type=(int)l.locator_type_id_,position=Point(l.position_)};
        }
        if(session.Uses("trigger"))foreach(var pair in triggers.Take(256))if(pair.Value!=null)trigger[pair.Key.ToString()]=new{id=pair.Key,active=pair.Value.IsActive(),inside=inside.Contains(pair.Key)};
        var bag=Section("inventory");var quests=Section("quest");var skills=Section("skill");
        if(session.Uses("inventory"))foreach(var id in itemIds.Take(128))if(DbDataManager.SearchItem(id)!=null)bag[id.ToString()]=new{id,count=DbPlayerCore.GetHaveItemStock(id)};
        if(session.Uses("quest"))foreach(var id in questIds.Take(128))if(DbDataManager.SearchQuest(id)!=null)quests[id.ToString()]=new{id,available=DbPlayerCore.IsQuestOccur(id),accepted=DbPlayerCore.IsQuestAccept(id),complete=DbPlayerCore.IsQuestAchieve(id)};
        if(session.Uses("skill"))foreach(var id in skillIds.Take(128))if(DbDataManager.SearchSkill(id) is {} sk)skills[id.ToString()]=new{id,exe=sk.SkillType==DefDatabase.SkillType.EXE_DRIVE};
        if(session.Uses("camera") && Camera.main is {} camera)Section("camera")["current"]=new{position=Point(camera.transform.position),fov=camera.fieldOfView};
        if(name.Contains(".")){
            string kind=name.Split('.')[0];if(result.TryGetValue(kind,out var v))((World)v).TryAdd("current",data);
            else Section(kind)["current"]=data;
        }
        return result;
    }
    static bool Learn(RpgUnit? u,uint skill,uint level){
        if(u==null || u.GetLevel()<level || DbDataManager.SearchSkill(skill)==null)return false;
        var save=u.GetCharaSave();if(save==null)return false;
        for(int i=0;i<DbDataManager.GetUnlockMax();i++){
            var row=DbDataManager.GetUnlock(i);
            if(row==null || row.data_id_!=skill || row.key_chara_id_!=u.GetCharaID() || DbUnlockAccessor.GetSkill(row)?.IdNumber!=skill)continue;
            return DbCharaSaveAccessor.CheckUnlock(save,row)||DbCharaSaveAccessor.AddUnlock(save,row,false,false);
        }
        return false;
    }
    static bool Stat(RpgUnit? u,string name,int change){
        if(u==null)return false;
        if(name=="hp")return u.AddNowHp(change);
        var p=u.GetTotalParameter();if(p==null)return false;
        int Add(int n)=>Math.Clamp(n+change,0,999999);
        switch(name){
            case "str":p.Str=Add(p.Str);break; case "int":p.Int=Add(p.Int);break;
            case "vit":p.Vit=Add(p.Vit);break; case "men":p.Men=Add(p.Men);break;
            case "agi":p.Agi=Add(p.Agi);break; case "tec":p.Tec=Add(p.Tec);break;
            case "luc":p.Luk=Add(p.Luk);break;default:return false;
        }
        return true;
    }
    static Camera? directed;
    static Quaternion before;
    static Vector3 focus;
    static float expires,began;
    static void RestoreCamera(){
        if(directed!=null)directed.transform.rotation=before;
        directed=null;
    }
    void LateUpdate(){
        if(scene!=null)TickScene();
        if(routes.Count>0)TickRoutes();
        if(directed==null)return;
        if(Time.unscaledTime>=expires || directed!=Camera.main){RestoreCamera();return;}
        var delta=focus-directed.transform.position;
        if(delta.sqrMagnitude>.0001f)directed.transform.rotation=Quaternion.Slerp(before,Quaternion.LookRotation(delta),Mathf.SmoothStep(0,1,(Time.unscaledTime-began)/.3f));
    }
    static bool Action(string op,JsonElement args){
        if(scene!=null && !sceneApplying && op is "animation.play" or "camera.focus")return false;
        if(op=="dialogue.say"){
            notice=args[0].GetString()+"\n"+args[1].GetString();until=Time.unscaledTime+6f;return true;
        }
        if(field==0 || DungeonMain.GetDungeonMain()==null || RpgCore.GetDungeonDatabase()?.IdNumber!=field)return false;
        int Id()=>args[0].GetInt32();
        Vector3 Pos(int k)=>new Vector3(args[k].GetSingle(),args[k+1].GetSingle(),args[k+2].GetSingle());
        RpgUnit? Hero()=>Unit("hero",Id());
        switch(op){
            case "hero.stat":return Stat(Hero(),args[1].GetString()!,args[2].GetInt32());
            case "hero.heal":return Hero()?.AddNowHp(Math.Min(999999,args[1].GetInt32()))==true;
            case "npc.move":case "enemy.move":{
                var u=Unit(op.Split('.')[0],Id());if(u==null)return false;
                u.transform.position=Pos(1);return true;
            }
            case "object.move":{
                if(!objects.TryGetValue(Id(),out var obj) || obj==null)return false;
                if(!roots.TryGetValue(Id(),out var root) || root==null)return false;
                Vector3 target=Pos(1);root.position+=target-obj.position_;obj.position_=target;
                // The runtime and the interaction collider can hold distinct locator wrappers.
                if(triggers.TryGetValue(Id(),out var sensor) && sensor!=null && sensor.locator_type_ is {} location)
                    location.position_=target;
                return true;
            }
            case "quest.reward":{
                uint item=args[0].GetUInt32();
                var def=DbDataManager.SearchItem(item);
                int count=args[1].GetInt32();
                if(def==null || count<1)return false;
                long before=DbPlayerCore.GetHaveItemStock(item);
                if(before+count>def.StockMax)return false;
                itemIds.Add(item);
                bool added=DbPlayerCore.AddHaveItem(item,count,false);
                return added && DbPlayerCore.GetHaveItemStock(item)==before+count;
            }
            case "inventory.give":{
                var id=(uint)Id();if(DbDataManager.SearchItem(id)==null)return false;
                itemIds.Add(id);return DbPlayerCore.AddHaveItem(id,args[1].GetInt32(),false);
            }
            case "skill.learn":return Learn(Hero(),args[1].GetUInt32(),args[2].GetUInt32());
            case "form.set":{
                var u=Hero();if(u==null)return false;
                var shape=args[1].GetString();
                if(shape=="next"){
                    // The optional hero plugin can load after the script adapter.
                    if(requestNext==null)FindHeroApi();
                    return requestNext?.Invoke(u,true)==true;
                }
                if(isNext?.Invoke(u)==true)requestNext?.Invoke(u,false);
                return (shape=="hdd")==u.IsTrans() || u.SetTrans(shape=="hdd");
            }
            case "quest.start":{
                var id=(uint)Id();if(DbDataManager.SearchQuest(id)==null)return false;
                questIds.Add(id);return DbPlayerCore.IsQuestAccept(id) || (DbPlayerCore.IsQuestOccur(id) && DbPlayerCore.AcceptQuest(id));
            }
            case "trigger.enable":{
                if(!triggers.TryGetValue(Id(),out var t)|| t==null)return false;
                t.SetActive(args[1].GetBoolean());return true;
            }
            case "battle.hp":{
                var u=Unit("enemy",Id());
                return inBattle && BattleMain.Exists && u!=null && u.GetNowHp()>0 && u.SetNowHp(Math.Min(u.GetMaxHp(),args[1].GetUInt32()));
            }
            case "battle.damage":return inBattle && BattleMain.Exists && Unit("enemy",Id())?.AddNowHp(-Math.Min(999999,args[1].GetInt32()))==true;
            case "camera.focus":{
                var cam=Camera.main;if(cam==null)return false;
                RestoreCamera();directed=cam;before=cam.transform.rotation;focus=Pos(0);began=Time.unscaledTime;expires=began+args[3].GetSingle();return true;
            }
            case "animation.play":{
                var animator=Hero()?.GetModelAnimator();if(animator==null)return false;
                var hash=Animator.StringToHash(args[1].GetString());
                if(!animator.HasState(0,hash))return false;
                animator.CrossFade(hash,.12f,0);return true;
            }
            case "sound.play":{
                if(!GameSound.Exists || !Enum.TryParse<GameSoundHeader.EnumSeCueSystem>(args[0].GetString(),out var cue) ||
                    !Enum.IsDefined(typeof(GameSoundHeader.EnumSeCueSystem),cue) || cue.ToString() is "MAX" or "INVALID")return false;
                GameSound.Instance.PlaySystemSE(cue);return true;
            }
            case "effect.play":{
                var effect=Obj.FindObjectsOfType<GameEffect>().FirstOrDefault(f=>f!=null && f.name==args[0].GetString() && f.IsSetup());
                if(effect==null)return false;
                var pos=Pos(1);
                var t=effect.transform;var old=t.position;
                GameEffectHandle? handle;
                try{t.position=pos;handle=effect.Play();}
                finally{t.position=old;}
                if(handle==null)return false;
                handle.transform.position=pos;
                return true;
            }
        }
        return false;
    }
}

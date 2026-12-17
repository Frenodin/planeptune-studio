using System;
using System.Collections.Generic;
using System.Linq;
using System.Text.RegularExpressions;
using HarmonyLib;
using UnityEngine;
using InHouseLibrary.ADV.Local;

namespace Svs.LuaHost;

public sealed partial class ScriptPump {
    static float nextPoll,nextTimer;
    static uint lastHero;
    static string lastForm="";
    static readonly HashSet<int> seenEnemies=new(),inside=new();
    static readonly Queue<(string Name,object Event)> events=new();
    static Session? S=>ScriptPlugin.session;
    internal static void Setup(Harmony hooks){
        FindHeroApi();
        void Register(Type type,string method,string cb,params Type[] args){
            try{
                var target=AccessTools.DeclaredMethod(type,method,args.Length>0?args:null)??throw new MissingMethodException(type.Name,method);
                hooks.Patch(target,postfix:new HarmonyMethod(typeof(ScriptPump),cb));
            }catch(Exception e){S!.Fault(cb,e);}
        }
        Register(typeof(MapLocatorCollider),"CreateColliderGameObject",nameof(ColliderReady));
        Register(typeof(BattleMain),"BattleStart",nameof(BeginBattle));
        Register(typeof(BattleMain),"EndBattle",nameof(EndBattle));
        Register(typeof(DungeonMain),"BattleEnd",nameof(FieldBattleEnd));
        if(devFolder!=null || S!.Listening("battle.hit")){
            var damage=AccessTools.DeclaredMethod(typeof(RpgCalculate),"ApplyCalcEffect");
            hooks.Patch(damage,prefix:new HarmonyMethod(typeof(ScriptPump),nameof(BeforeDamage)),
                postfix:new HarmonyMethod(typeof(ScriptPump),nameof(Hit)));
        }
        Register(typeof(BattlePlayerProduction),"SetUseSkill",nameof(Skill));

        if(devFolder!=null || S!.Listening("dialogue.line"))
            Register(typeof(Game.UI.NpcTalk.Local.GameUiNpcTalkLocal.Access),"SetMessage",nameof(NpcLine),typeof(string));
        Register(typeof(DungeonPartNpc),"ProgressTalkStart",nameof(Talk));
        Register(typeof(DbPlayerCore),"AddHaveItem",nameof(Item),typeof(uint),typeof(int),typeof(bool));
        Register(typeof(DbPlayerCore),"AcceptQuest",nameof(Quest));
        Register(typeof(DbPlayerCore),"AchieveQuest",nameof(Quest),typeof(uint),typeof(bool));
        Register(typeof(DungeonPartTreasure),"CheckStart",nameof(Treasure));
        Register(typeof(DungeonPartDoor),"CheckStart",nameof(Door));
        Register(typeof(DungeonPartSwitch),"CheckStart",nameof(Switch));
        Register(typeof(DungeonPartWarp),"CheckStart",nameof(Warp));
        IndexSources();
    }
    internal static void IndexSources(){
        itemIds.Clear();questIds.Clear();skillIds.Clear();
        foreach(string source in S!.Sources){
            foreach(Match m in Regex.Matches(source,@"\bsvs\.(inventory|skill|quest)\.\w+\s*\(\s*(\d{1,9})")){
                var ids=m.Groups[1].Value switch{"inventory"=>itemIds,"quest"=>questIds,_=>skillIds};
                if(ids.Count<128)ids.Add(uint.Parse(m.Groups[2].Value));
            }
        }
    }
    static void Push(string name,object data){
        if(S?.Listening(name)==true && events.Count<128)events.Enqueue((name,data));
    }
    static void BeginBattle(){
        ReleaseScene(null,"battle");
        inBattle=true;battleSince=Time.time;nextPoll=0;seenEnemies.Clear();Push("battle.start",new{map=field});
    }
    // SvS can return to the field without invoking BattleMain.EndBattle.
    static void FieldBattleEnd(BattleLinkData.ResultType __0)=>CompleteBattle(__0);
    static void EndBattle(){
        if(!inBattle)return;
        var result=BattleLinkData.ResultType.UNKNOWN;
        try{if(BattleMain.Exists)result=BattleMain.Instance?.BattleLinkData?.result_type_??result;}
        catch(Exception ex){S?.Fault("battle.result",ex);}
        CompleteBattle(result);
    }
    static void CompleteBattle(BattleLinkData.ResultType outcome){
        if(!inBattle)return;
        inBattle=false;nextPoll=0;seenEnemies.Clear();Push("battle.end",new{map=field,result=outcome.ToString()});
    }
    static void BeforeDamage(RpgUnit __0,DbCalculateCharaResult __1,out uint __state){
        __state=uint.MaxValue;
        try{
            if(inBattle && __0!=null && __1!=null && !DbCalculateCharaResultAccessor.IsMiss(__1))
                __state=__0.GetNowHp();
        }catch(Exception ex){S?.Fault("damage",ex);}
    }
    static void Hit(RpgUnit __0,DbCalculateCharaResult __1,uint __state){
        if(__state==uint.MaxValue || __0==null || __1==null)return;
        try{
            uint hp=__0.GetNowHp();
            if(hp>=__state)return;
            Push("battle.hit",new{source=__1.UseCharaStatus?.GetCharaID()??0,target=__0.GetCharaID(),
                hp,before=__state,damage=__state-hp,skill=__1.UseSkill?.IdNumber??0});
        }catch(Exception ex){S?.Fault("hit",ex);}
    }
    static void Skill(BattlePlayerProduction __instance,DbSkill __0){
        if(S?.Listening("skill.used")!=true || __0==null)return;
        try{skillIds.Add(__0.IdNumber);Push("skill.used",new{id=__0.IdNumber,hero=__instance.RpgUnit?.GetCharaID()??0,exe=__0.SkillType==DefDatabase.SkillType.EXE_DRIVE});}
        catch(Exception ex){S?.Fault("skill",ex);}
    }
    static void Item(uint __0,int __1,bool __result){
        if(!__result)return;
        itemIds.Add(__0);Push("inventory.changed",new{id=__0,delta=__1});
    }
    static void Quest(uint __0,bool __result){
        if(!__result)return;
        questIds.Add(__0);Push("quest.changed",new{id=__0});
    }
    static void Talk(DungeonPartNpc __instance){
        try{
            var point=__instance.rpg_point_;
            if(point!=null)Push("npc.interact",new{id=point.GetNpcID(),handle=Key(point.GetLocatorData()),map=field});
        }catch(Exception ex){S?.Fault("talk",ex);}
    }
    static AdvTalk? talk;
    static string? lastLine;
    static float nextLineCheck;
    static void PollDialogue(float now){
        if(now<nextLineCheck)return;
        if(talk==null || !talk.isActiveAndEnabled){
            talk=UnityEngine.Object.FindObjectOfType<AdvTalk>();
            if(talk==null){nextLineCheck=now+.2f;lastLine=null;return;}
        }
        nextLineCheck=now+.035f;
        if(!talk.IsSetup() || !talk.IsFlagOpen()){lastLine=null;return;}
        var body=talk.GetStringBody();
        if(string.IsNullOrWhiteSpace(body)){lastLine=null;return;}
        var speaker=talk.text_name_??"";
        var line=speaker+"\n"+body;
        if(line==lastLine)return;
        lastLine=line;
        Dialogue(body,speaker);
    }
    static void NpcLine(string __0){
        if(!string.IsNullOrWhiteSpace(__0))Dialogue(__0,"");
    }
    static void Dialogue(string __1,string __2){
        static string Limit(string? s)=>s==null?"":s.Length<=1024?s:s.Substring(0,1024);
        Push("dialogue.line",new{text=Limit(__1),second=Limit(__2)});
    }
    static void Interact(MapColliderComponent hit,string kind){
        try{
            var loc=hit?.locator_type_;
            if(loc!=null)Push("object.interact",new{id=Key(loc),number=loc.number_,name=loc.name_,kind,map=field});
        }catch(Exception ex){S?.Fault("interact",ex);}
    }
    static void Door(MapColliderComponent __1,MapLocatorTypeDoor __result){if(__result!=null)Interact(__1,"door");}
    static void Warp(MapColliderComponent __1,DungeonPartWarp __result){if(__result!=null)Interact(__1,"warp");}
    static void Switch(MapColliderComponent __1,DungeonPartSwitch __result){if(__result!=null)Interact(__1,"switch");}
    static void Treasure(MapColliderComponent __1,DungeonPartTreasure __result){if(__result!=null)Interact(__1,"treasure");}
    static void Poll(Session s){
        float now=Time.unscaledTime;
        if(Starting){
            if(triggers.Count==0 && now-fieldTime<1.0f)return;
            Starting=false;
            try{Collect();RefreshUnits();}catch(Exception e){s.Fault("collect",e);}
            s.Enter(field);
        }
        if(s.Map!=field){Reset();events.Clear();}
        // A defeat can open the loss screen without a field return or EndBattle.
        // Only accept a final engine result, never infer defeat from HP.
        if(inBattle && BattleMain.Exists && BattleMain.Instance?.BattleResult is {} result &&
            result.IsBattleResultFixed() && result.GetBattleResult()==BattleLinkData.ResultType.LOSS)
            CompleteBattle(BattleLinkData.ResultType.LOSS);
        if(now>=nextPoll && field!=0){
            nextPoll=now+.2f;
            var dungeon=DungeonMain.GetDungeonMain();
            var controlled=inBattle && BattleMain.Exists?BattleMain.Instance?.MainPlayerProduction?.RpgUnit:null;
            if(controlled!=null || (dungeon!=null && dungeon.unit_control_!=null)){
                RefreshUnits();
                var player=controlled??dungeon!.unit_control_.GetRpgUnit();
                if(player!=null){
                    uint id=player.GetCharaID();
                    var form=Form(player);
                    if(id!=lastHero){lastHero=id;lastForm="";Push("hero.changed",new{id});}
                    if(form!=lastForm){lastForm=form;Push("form.changed",new{id,form});}
                }
                if(s.Listening("enemy.spawn")){
                    foreach(var pair in units)if(kinds[pair.Key]=="enemy" && seenEnemies.Add(pair.Value.GetInstanceID()))
                        Push("enemy.spawn",new{id=pair.Value.GetCharaID(),handle=pair.Key,map=field});
                }
                if(!inBattle && dungeon!=null && dungeon.unit_control_!=null &&
                    (s.Listening("trigger.enter") || s.Listening("trigger.leave"))){
                    var point=dungeon.unit_control_.transform.position;
                    foreach(var pair in triggers){
                        var t=pair.Value;
                        var collider=t==null?null:t.collider_game_object_?.GetComponent<Collider>();
                        bool hit=collider!=null && collider.enabled && t!.IsActive() && collider.bounds.Contains(point) &&
                            (collider.ClosestPoint(point)-point).sqrMagnitude<.0001f;
                        if(hit?inside.Add(pair.Key):inside.Remove(pair.Key))
                            Push(hit?"trigger.enter":"trigger.leave",new{id=pair.Key,map=field});
                    }
                }
            }else if(!inBattle && dungeon==null){Reset();events.Clear();s.Enter(0);}
        }
        if(s.Listening("dialogue.line"))PollDialogue(now);
        if(now>=nextTimer){nextTimer=now+1;Push("timer",new{seconds=now,map=field});}
        if(!s.Dispatching && events.Count>0){var item=events.Dequeue();s.Emit(item.Name,item.Event);}
    }
}

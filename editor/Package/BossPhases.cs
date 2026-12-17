using System;
using Battle.BattleAI.AIBase.AiBattleBase;
using RangeList=Il2CppSystem.Collections.Generic.List<Battle.BattleAI.AIBase.AiBattleBase.AttackElement>;
using Planeptune.Rules;
using UnityEngine;
using System.Collections.Generic;
using System.Text.Json;
using Svs.Extender;

namespace Svs.Editor;

internal static class BossPhases {
    private sealed class State {
        internal BattleLogic? Logic;
        internal int Configured;
        internal Vector3? Original;
        internal readonly Dictionary<IntPtr,(RangeList near,RangeList mid,RangeList far,RangeList forced)> Choices=new();
        internal int Triggered;
        internal int Attack,Magic,Defense,Mind,Phase;
        internal State(DbParam p){Attack=p.str_;Magic=p.int_;Defense=p.vit_;Mind=p.men_;}
    }
    private static readonly Dictionary<uint,BattleEnemyAiActivity> brains=new();
    internal static void Track(BattleEnemyAiActivity __instance,RpgUnit __0){
        if(phases.Count>0 && __0!=null && phases.ContainsKey(__0.GetCharaData()?.IdNumber??0))
            brains[__0.GetSerial()]=__instance;
    }
    private readonly record struct Stage(int hp,int attack,int defense,int move,int delay,int size);
    private static readonly Dictionary<uint,List<Stage>> phases=new();
    private static readonly Dictionary<(uint,IntPtr),State> actors=new();
    static readonly Dictionary<uint,List<(uint id,int hp,uint template,int power,uint time,uint interval)>> effects=new();
    private static readonly Dictionary<uint,BattleRule[]> logic=new();
    internal static void Rules(uint id,JsonElement json){
        var rows=new List<BattleRule>();
        foreach(var e in json.EnumerateArray()){
            int N(string key)=>e.GetProperty(key).GetInt32();
            var rule=new BattleRule{after=N("after"),signal=N("signal"),hp=N("hp"),action=N("action"),amount=N("amount"),seconds=N("seconds"),limit=N("limit")};
            if(rows.Count>=12 || !rule.Valid(rows.Count))throw new FormatException("Invalid mechanic");
            rows.Add(rule);
        }
        logic.Add(id,rows.ToArray());
    }
    internal static void Clear(){brains.Clear();logic.Clear();phases.Clear();actors.Clear();effects.Clear();}
    internal static void Effects(uint id,JsonElement json){
        var list=new List<(uint,int,uint,int,uint,uint)>();
        foreach(var e in json.EnumerateArray()){
            var hp=e.GetProperty("hp").GetInt32();
            var power=e.GetProperty("power").GetInt32();
            var template=e.GetProperty("template").GetUInt32();
            var frames=e.GetProperty("time").GetUInt32();
            var interval=e.GetProperty("interval").GetUInt32();
            var key=e.GetProperty("id").GetUInt32();
            if(list.Count>=10 || key!=81000000+10*id+list.Count || hp is <1 or >100 || power is <1 or >100 ||
                template is <1 or >20 || frames is <1 or >36000 || interval>frames || (template==1||template==11)!=(interval>0))
                throw new FormatException("Invalid status effect");
            list.Add((key,hp,template,template>10?-power:power,frames,interval));
        }
        effects.Add(id,list);
    }
    internal static void Load(uint id,JsonElement json,JsonElement attacks){
        var allowed=new HashSet<int>{-1};
        foreach(var v in attacks.EnumerateArray())allowed.Add(v.GetInt32());
        var rows=new List<Stage>();
        int last=100;
        foreach(var r in json.EnumerateArray()){
            int hp=r.GetProperty("hp").GetInt32(),a=r.GetProperty("attack").GetInt32(),d=r.GetProperty("defense").GetInt32();
            if(rows.Count>=7 || hp<1 || hp>=last || a is <1 or >500 || d is <1 or >500)
                throw new FormatException("Invalid boss phase");
            int Field(string key,int value)=>r.TryGetProperty(key,out var f)?f.GetInt32():value;
            var stage=new Stage(hp,a,d,Field("move",-1),Field("delay",300),Field("size",100));
            if(!allowed.Contains(stage.move) || stage.delay is <0 or >10000 || stage.size is <25 or >300)
                throw new FormatException("Invalid phase behavior");
            rows.Add(stage);last=hp;
        }
        if(rows.Count>0)phases.Add(id,rows);
    }
    static RangeList Select(RangeList original,int move){
        if(move<0 || original==null || original.Count==0)return original!;
        var list=new RangeList();
        list.Add(new AttackElement((DefDatabase.ActionNameType)move,100));
        return list;
    }
    static void Apply(PackageContext owner,RpgUnit unit,State state,Stage stage){
        try{Configure(owner,unit,state,stage);}
        catch(Exception ex){state.Configured=state.Phase;owner.Info($"boss.behavior-error|{ex.Message}");}
    }
    static void Configure(PackageContext owner,RpgUnit unit,State state,Stage stage){
        var model=unit.GetModelObject();
        if(model==null)return;
        state.Original??=model.transform.localScale;
        model.transform.localScale=state.Original.Value*(stage.size*.01f);
        if(!brains.TryGetValue(unit.GetSerial(),out var activity) || activity.OwnRpgUnit?.Pointer!=unit.Pointer)return;
        var list=activity.AIDataList;
        if(list==null || list.Count==0)return;
        int changed=0;
        for(int i=0;i<list.Count;i++){
            var a=list[i]?.AttackAction;
            if(a==null)continue;
            if(!state.Choices.TryGetValue(a.Pointer,out var c)){
                c=(a.ShortRange,a.MiddleRange,a.LongRange,a.CompulsoryAction);
                state.Choices.Add(a.Pointer,c);
            }
            a.ShortRange=Select(c.near,stage.move);
            a.MiddleRange=Select(c.mid,stage.move);
            a.LongRange=Select(c.far,stage.move);
            a.CompulsoryAction=Select(c.forced,stage.move);
            a.wait_time_lag_=0;
            a.wait_time_=stage.delay*.001f;
            foreach(var r in new[]{a.ShortRange,a.MiddleRange,a.LongRange,a.CompulsoryAction}){
                if(r==null || r.Count==0)continue;
                if(stage.move>=0 && (int)r[0].ActionName[0]!=stage.move)throw new FormatException("Phase attack");
                changed++;
            }
            if(Math.Abs(a.wait_time_-stage.delay*.001f)>.001f)throw new FormatException("Phase timing");
        }
        state.Configured=state.Phase;
        owner.Info($"boss.behavior|unit={unit.GetSerial()}|phase={state.Phase+1}|ranges={changed}|move={stage.move}|ms={stage.delay}|scale={model.transform.localScale.x}");
    }
    static int Scale(int value,int factor)=>value<=0?value:(int)Math.Clamp(((long)value*factor+50)/100,1,int.MaxValue);
    internal static void Update(PackageContext owner){
        if(phases.Count==0 && effects.Count==0 && logic.Count==0)return;
        try{
            if(DbPlayerCore.GetNowGamePartID()!=GamePartID.BATTLE){actors.Clear();return;}
            uint count=RpgCore.GetRpgUnitBattleEnemyListCount();
            for(uint i=0;i<count;i++){
                var unit=RpgCore.GetRpgUnitBattleEnemyList(i);
                if(unit==null)continue;
                uint id=unit.GetCharaData()?.IdNumber??0;
                phases.TryGetValue(id,out var rows);
                effects.TryGetValue(id,out var states);
                logic.TryGetValue(id,out var rules);
                if(rows==null && states==null && rules==null)continue;
                var st=unit.GetCharaStatus();
                if(st==null)continue;
                uint hp=st.GetNowHp();
                var p=st.GetTotalParameter();
                if(hp==0 || p==null || p.hp_<=0)continue;
                var key=(unit.GetSerial(),st.Pointer);
                if(!actors.TryGetValue(key,out var state))actors.Add(key,state=new State(p));
                if(rules!=null && Time.timeScale>0){
                    state.Logic??=new BattleLogic(rules);
                    uint nextHp=state.Logic.Sample(hp,p.hp_,Time.timeAsDouble,(rule,count,a,b)=>
                        owner.Info($"mechanic|id={id}|rule={rule}|count={count}|before={a}|after={b}"));
                    if(nextHp!=hp){st.SetNowHp(nextHp);hp=nextHp;}
                }
                if(states!=null && st.GetBuffInfoList()!=null){
                    for(int j=0;j<states.Count;j++){
                        var e=states[j];
                        if((state.Triggered & (1<<j))!=0 || hp*100L>e.hp*(long)p.hp_)continue;
                        var template=DbDataManager.SearchUnusual(e.template);
                        if(template==null)continue;
                        var effect=new DbUnusual(template){id_=e.id,power_=e.power,time_=e.time,interval_=e.interval};
                        bool applied=st.AddBuff(effect);
                        state.Triggered|=1<<j;
                        owner.Info($"status|id={id}|effect={e.id}|template={e.template}|power={e.power}|applied={applied}");
                    }
                }
                if(rows==null)continue;
                int index=state.Phase;
                while(index<rows.Count && hp*100L<=rows[index].hp*(long)p.hp_)index++;
                if(index==state.Phase){
                    if(index>state.Configured)Apply(owner,unit,state,rows[index-1]);
                    continue;
                }
                var phase=rows[index-1];
                var next=new DbParam{hp_=p.hp_,ap_base_=p.ap_base_,ap_max_=p.ap_max_,agi_=p.agi_,tec_=p.tec_,spd_=p.spd_,luk_=p.luk_,
                    str_=Scale(state.Attack,phase.attack),int_=Scale(state.Magic,phase.attack),
                    vit_=Scale(state.Defense,phase.defense),men_=Scale(state.Mind,phase.defense)};
                st.param_total_=next;
                state.Phase=index;
                Apply(owner,unit,state,phase);
                owner.Info($"boss.phase|id={st.GetCharaID()}|unit={key.Item1}|phase={index+1}|hp={hp}|str={next.str_}|vit={next.vit_}");
            }
        }catch(Exception e){owner.Info("boss.failed|"+e.Message);Clear();}
    }
}

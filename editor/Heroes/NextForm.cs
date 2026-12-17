using System;
using System.Collections.Generic;
using System.Text.Json;
using UnityEngine;

namespace Planeptune.Characters;

// A charge belongs to a battle participant, never to the shared character database.
public sealed partial class HeroSkins {
    sealed class NextMode {
        internal readonly int Duration,Recharge,Attack,Defense;
        internal NextMode(JsonElement data){
            int Read(string key,int min,int max){
                var value=data.GetProperty(key).GetInt32();
                return value>=min && value<=max?value:throw new FormatException("NEXT "+key);
            }
            Duration=Read("duration",1,300);
            Recharge=Read("recharge",1,600);
            Attack=Read("attack",100,300);
            Defense=Read("defense",100,300);
        }
    }
    sealed class Charge {
        internal readonly NextMode Mode;
        internal readonly uint Hero;
        internal readonly int Actor;
        internal float Ready,End;
        internal DbCharaStatus? Status;
        DbParam? before,boost;
        internal Charge(uint hero,int actor,NextMode mode){
            Hero=hero;Actor=actor;Mode=mode;
        }
        static int Scale(int n,int factor)=>n<=0?n:(int)Math.Min(int.MaxValue,((long)n*factor+50)/100);
        internal void Enter(DbCharaStatus status){
            var p=status.GetTotalParameter();
            if(p==null || status.GetNowHp()==0)return;
            Status=status;
            End=Time.time+Mode.Duration;
            Apply(p);
            Debug.Log($"[StudioHeroes] NEXT.start id={Hero} actor={Actor} time={Mode.Duration} STR={p.str_}/{boost!.str_} VIT={p.vit_}/{boost.vit_}");
        }
        internal void Apply(DbParam p){
            before=p;
            boost=new DbParam{hp_=p.hp_,ap_base_=p.ap_base_,ap_max_=p.ap_max_,agi_=p.agi_,tec_=p.tec_,spd_=p.spd_,luk_=p.luk_,
                str_=Scale(p.str_,Mode.Attack),int_=Scale(p.int_,Mode.Attack),
                vit_=Scale(p.vit_,Mode.Defense),men_=Scale(p.men_,Mode.Defense)};
            Status!.param_total_=boost;
        }
        internal void Stop(){
            if(Status==null)return;
            // Do not overwrite another status recalculation that has already replaced our buffer.
            if(Status.param_total_?.Pointer==boost?.Pointer && before!=null)Status.param_total_=before;
            Status=null;before=null;boost=null;
            Ready=Time.time+Mode.Recharge;
            Debug.Log($"[StudioHeroes] NEXT.stop id={Hero} actor={Actor} cooldown={Mode.Recharge}");
        }
    }
    static readonly Dictionary<uint,NextMode> nextRules=new();
    static readonly Dictionary<int,Charge> charges=new();
    static readonly HashSet<int> seenCharges=new();
    static Charge? meter;
    static void ClearCharges(){
        foreach(var c in charges.Values)c.Stop();
        charges.Clear();meter=null;seenCharges.Clear();
    }
    static void BeginCharges(){
        meter=null;seenCharges.Clear();
        if(!BattleMain.Exists && charges.Count>0)ClearCharges();
    }
    static void EndCharges(){
        stale.Clear();
        foreach(var pair in charges)if(!seenCharges.Contains(pair.Key)){
            pair.Value.Stop();stale.Add(pair.Key);
        }
        foreach(var actor in stale)charges.Remove(actor);
    }
    static void CheckCharge(RpgUnit unit,uint hero,int actor,bool hdd){
        if(!BattleMain.Exists || !nextRules.TryGetValue(hero,out var mode) || !seenCharges.Add(actor))return;
        if(!charges.TryGetValue(actor,out var c) || c.Hero!=hero){
            c?.Stop();
            charges[actor]=c=new Charge(hero,actor,mode);
        }
        if(BattleMain.Instance.MainPlayerProduction?.RpgUnit?.Pointer==unit.Pointer && hdd)meter=c;
        if(!hdd || !nextActive.TryGetValue(actor,out var index) || index!=0 || failed.Contains(nextForms[hero][0])){
            c.Stop();return;
        }
        var status=unit.GetCharaStatus();
        if(status==null || status.GetNowHp()==0 || c.Ready>Time.time ||
            c.Status!=null && (Time.time>=c.End || c.Status.Pointer!=status.Pointer)){
            c.Stop();nextActive.Remove(actor);return;
        }
        // Start consuming charge only once the NEXT prefab is available.
        var f=nextForms[hero][0];
        if(c.Status==null && f.Source.Get(f.Address)!=null)c.Enter(status);
    }
    public void OnGUI(){
        FormMenu.Draw();
        var c=meter;
        if(c==null || !BattleMain.Exists || !BattleMain.Instance.IsBattleStateMain())return;
        bool active=c.Status!=null;
        float amount=Mathf.Clamp01(active?(c.End-Time.time)/c.Mode.Duration:1-(c.Ready-Time.time)/c.Mode.Recharge);
        string text=active?"NEXT   "+Mathf.CeilToInt(c.End-Time.time)+" s":
            amount>=1?"NEXT   Ctrl + N":"NEXT   "+Mathf.FloorToInt(amount*100)+"%";
        var old=GUI.color;
        try{
            float y=Screen.height*.17f;
            GUI.Box(new Rect(18,y,176,32),text);
            GUI.color=active?new Color(.97f,.46f,.98f):new Color(.35f,.86f,1);
            GUI.DrawTexture(new Rect(23,y+24,166*amount,4),Texture2D.whiteTexture);
        }finally{GUI.color=old;}
    }
}

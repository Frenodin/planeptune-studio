using System;
using System.Collections.Generic;
using System.Text.Json;
using Svs.Extender;
using A=DbCharaSaveAccessor;
using Key=DefDatabase.ComboKey;
using Stage=DefDatabase.ComboStage;

namespace Planeptune.Characters;

internal static class HeroCombat {
    static readonly Dictionary<uint,JsonElement> plans=new();
    static readonly Dictionary<uint,JsonElement> tactics=new();
    internal static void Add(uint id,JsonElement hero){
        if(hero.TryGetProperty("tactics",out var p))tactics[id]=p.Clone();
        if(hero.TryGetProperty("combat",out var c))plans[id]=c.Clone();
    }
    internal static void Clear(){plans.Clear();tactics.Clear();}
    internal static void Enter(PackageContext owner){
        foreach(var (id,p) in tactics){
            try{
                var row=DbDataManager.GetLibCharaPlayer()?.SearchData(id,false);
                var status=DbPlayerCore.GetPartyCharaStatus(id);
                if(row==null || row.name_id_!=7300000+id*2 || status==null || status.GetCharaID()!=id)continue;
                uint Get(string key)=>p.GetProperty(key).GetUInt32();
                var template=DbDataManager.GetLibTactics().SearchData(Get("id"),false);
                if(template==null || Get("heal")>100 || Get("skill")>100 || Get("search")<1 || Get("search")>3600)
                    throw new FormatException("DbTactics");
                var personal=new DbTactics(template){search_time_=Get("search"),heal_rate_=Get("heal"),tactical_skill_rate_=Get("skill")};
                status.database_tactics_=personal;
                owner.Info($"tactics|id={id}|type={personal.type_}|search={status.GetTacticsSearchTime()}|heal={status.GetTacticsHealRate()}|skill={status.GetTacticsTacticalSkillRate()}");
            }catch(Exception e){owner.Info($"tactics.failed|id={id}|{e.Message}");}
        }
        foreach(var (id,c) in plans){
            try{
                var row=DbDataManager.GetLibCharaPlayer()?.SearchData(id,false);
                var save=DbPlayerCore.SearchPartyCharaSave(id);
                if(row==null || row.name_id_!=7300000+id*2 || save==null || save.ID!=id)continue;
                uint[] List(string field){
                    var data=new List<uint>();
                    foreach(var x in c.GetProperty(field).EnumerateArray())data.Add(x.GetUInt32());
                    return data.ToArray();
                }
                var values=List("correction");
                var ids=List("unlocks");
                if(values.Length!=3 || Array.Exists(values,x=>x<1||x>500) || ids.Length!=8 || ids[0]==0 || ids[4]==0)
                    throw new FormatException("combo");
                var skills=new uint[8];
                bool learned=true;
                for(int i=0;i<8;i++){
                    if(ids[i]==0)continue;
                    var u=DbDataManager.GetLibUnlock().SearchData(ids[i],false);
                    if(u==null || u.key_chara_id_!=id || ids[i]/10000!=7400+id)throw new FormatException("unlock");
                    learned&=A.CheckUnlock(save,u);
                    skills[i]=u.data_id_;
                }
                if(!learned){owner.Info($"combat.deferred|id={id}|level={save.Level}");continue;}
                uint Read(int i)=>i%4==0?A.GetComboStartID(save,(Key)(i/4)):A.GetComboSlotID(save,(Key)(i/4),(Stage)(i%4-1));
                void Write(int i,uint val){
                    if(i%4==0)A.SetComboStartID(save,(Key)(i/4),val);
                    else A.SetComboSlotID(save,(Key)(i/4),(Stage)(i%4-1),val);
                }
                var prev=new uint[8];for(int i=0;i<8;i++)prev[i]=Read(i);
                try{
                    for(int i=0;i<8;i++)Write(i,ids[i]);
                    for(int i=0;i<8;i++){
                        if(Read(i)!=ids[i])throw new FormatException("slot "+i);
                        if(ids[i]==0)continue;
                        var skill=i%4==0?A.GetComboStartSkill(save,(Key)(i/4)):A.GetComboSlotSkill(save,(Key)(i/4),(Stage)(i%4-1));
                        if(skill==null || skill.id_!=skills[i])throw new FormatException("skill "+i);
                    }
                }catch{for(int i=0;i<8;i++)Write(i,prev[i]);throw;}
                row.combo_correction_rapid_=values[0];row.combo_correction_power_=values[1];row.combo_correction_break_=values[2];
                var status=DbPlayerCore.GetPartyCharaStatus(id);
                if(status!=null && status.GetCharaID()==id){
                    status.combo_correction_rapid_=(int)values[0];status.combo_correction_power_=(int)values[1];status.combo_correction_break_=(int)values[2];
                }
                owner.Info($"combat|id={id}|skills={string.Join(",",skills)}|style={string.Join(",",values)}");
            }catch(Exception e){owner.Info($"combat.failed|id={id}|{e.Message}");}
        }
    }
}

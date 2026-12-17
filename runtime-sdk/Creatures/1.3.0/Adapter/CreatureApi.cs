using System;
using System.Collections.Generic;
using System.IO;
using System.Reflection;
using System.Text.Json;
using Battle.BattleAI;
using Battle.BattleAI.DataBase;
using BepInEx;
using BepInEx.Unity.IL2CPP;
using HarmonyLib;
using Svs.Extender;
using UnityEngine;

[assembly: AssemblyVersion("1.3.0.0")]
namespace Svs.Creatures;

[BepInProcess("neptunia-sisters-vs-sisters.exe")]
[BepInPlugin(Guid,"SVS Creature Adapter","1.3.0")]
[BepInDependency(CorePlugin.Guid,">=1.0.0 <2.0.0")]
public sealed class CreatureAdapter : BasePlugin, IModPackage
{
    public const string Guid="local.svs.creatures";
    private Harmony? hooks;
    public override void Load()
    {
        if(ModApi.Register("svs.creatures",1,this) && ModApi.GameBuild=="11797782")AddComponent<CreatureMonitor>();
    }
    public void Start(PackageContext owner)
    {
        CreatureApi.Context=owner;
        hooks=new Harmony(Guid);
        var set=AccessTools.DeclaredMethod(typeof(DbBattleSetAccessor),"CreateBattleSet",new[]{typeof(DbBattleSet),typeof(DbBattle)});
        hooks.Patch(set,postfix:new HarmonyMethod(typeof(CreatureApi),nameof(CreatureApi.Spawn)){priority=Priority.First});
        hooks.Patch(AccessTools.DeclaredMethod(typeof(DbPath),"CreateCharacterBattleAiDataPath"),prefix:new HarmonyMethod(typeof(CreatureApi),nameof(CreatureApi.ProfilePath)));
        hooks.Patch(AccessTools.DeclaredMethod(typeof(RpgUnit),"CreateBattleAiDataPath"),prefix:new HarmonyMethod(typeof(CreatureApi),nameof(CreatureApi.UnitProfile)));
        hooks.Patch(AccessTools.DeclaredMethod(typeof(RpgUnit),"CreateMotionParameterPath"),prefix:new HarmonyMethod(typeof(CreatureApi),nameof(CreatureApi.HeroMotions)));
        hooks.Patch(AccessTools.DeclaredMethod(typeof(BattleEnemyAiActivity),"AIInit"),postfix:new HarmonyMethod(typeof(CreatureApi),nameof(CreatureApi.TrackBrain)));
        var ai=AccessTools.DeclaredMethod(typeof(AIControlCommon),"AISet",new[]{typeof(AIScriptableObject),typeof(BattleEnemyAiActivity)});
        hooks.Patch(ai,prefix:new HarmonyMethod(typeof(CreatureApi),nameof(CreatureApi.Profile)){priority=Priority.First});
    }
    public void Stop(){hooks?.UnpatchSelf();CreatureApi.Stop();}
}

public sealed class CreatureMonitor : MonoBehaviour
{
    public CreatureMonitor(IntPtr ptr):base(ptr) {}
    private double next;
    private bool ready;
    private void Update()
    {
        double now=Time.realtimeSinceStartupAsDouble;
        if(now<next)return;
        next=now+.2;
        if(!ready){
            ready=DungeonMain.GetDungeonMain()?.IsReadyUI()==true;
            if(!ready)return;
        }
        CreatureApi.Refresh();
        CreatureApi.StartBrains();
    }
}

public static class CreatureApi
{
    internal static PackageContext? Context;
    private sealed class Entry
    {
        internal string Key="",Name="",Description="",CrestBone="";
        internal Color CrestColor;
        internal DefDatabase.CharaRank Rank;
        internal uint Id,Prototype,Hero,NameId,DescriptionId,Map,Battle,Locator,Source,Exp,Money,Coins,Item,Probability;
        internal int Slot,Hp;
        internal uint? Level;
        internal DbParam? Stats;
        internal int[]? Attacks;
        internal float X,Z,Scale,Wait;
        internal DbChara? Row;
        internal DbString? NameRow,DescriptionRow;
        internal AIScriptableObject? Brain;
        internal IntPtr SourceBrain;
    }
    private sealed class Resource
    {
        internal bool AcceptsGroup, Tried;
        internal readonly List<Entry> Members = new();
    }
    private static readonly Dictionary<string, Resource> resources = new();
    private static readonly Dictionary<uint,Entry> bound=new();
    private static DbLibCharaEnemy? enemies;
    private static DbStringLibrary? texts;
    private static IntPtr enemyList,textList;
    private static readonly Dictionary<uint,AIScriptableObject> sourceProfiles=new();
    private sealed class PendingBrain
    {
        internal Entry Entry=null!;
        internal BattleEnemyProduction Body=null!;
        internal BattleEnemyAiActivity Activity=null!;
    }
    private static readonly List<PendingBrain> waiting=new();

    public static string Register(PackageContext owner,string name,string relativeJson)
    {
        return RegisterResource(owner, name, relativeJson, false);
    }

    public static string RegisterGroup(PackageContext owner, string name, string relativeJson)
    {
        return RegisterResource(owner, name, relativeJson, true);
    }

    private static string RegisterResource(PackageContext owner, string name, string relativeJson, bool acceptsGroup)
    {
        string key = owner.RegisterText(name, relativeJson);
        resources.Add(key, new Resource { AcceptsGroup = acceptsGroup });
        return key;
    }

    public static void Unregister(string key)
    {
        if (!resources.TryGetValue(key, out var resource)) return;
        ClearMembers(resource);
        resources.Remove(key);
    }

    private static void Parse(Entry e, JsonElement j)
    {
        uint Num(JsonElement o,string k)=>o.GetProperty(k).GetUInt32();
        string Str(string k)=>j.GetProperty(k).GetString() is string s && s.Length>0?s:throw new InvalidDataException(k);
        e.Id=Num(j,"id");e.Prototype=Num(j,"prototype");e.NameId=Num(j,"nameId");e.DescriptionId=Num(j,"descriptionId");
        e.Name=Str("name");e.Description=Str("description");e.Hp=j.GetProperty("hp").GetInt32();e.Scale=j.GetProperty("scalePercent").GetSingle();
        if(!Enum.TryParse(Str("rank"),false,out e.Rank) || e.Rank>=DefDatabase.CharaRank.MAX)throw new InvalidDataException("rank");
        e.Hero=j.TryGetProperty("heroSource",out var hero)?hero.GetUInt32():0;
        e.Level=j.TryGetProperty("level",out var level)?level.GetUInt32():null;
        if(e.Level==0 || e.Level>int.MaxValue)throw new InvalidDataException("level");
        e.Stats=null;
        if(j.TryGetProperty("stats",out var stats)){
            int Stat(string key){
                int value=stats.GetProperty(key).GetInt32();
                return value>=0?value:throw new InvalidDataException("stats."+key);
            }
            e.Stats=new DbParam{hp_=Stat("hp"),ap_base_=Stat("ap_base"),ap_max_=Stat("ap_max"),str_=Stat("str"),
                vit_=Stat("vit"),int_=Stat("int"),men_=Stat("men"),agi_=Stat("agi"),tec_=Stat("tec"),spd_=Stat("spd"),luk_=Stat("luk")};
            if(e.Stats.hp_!=e.Hp)throw new InvalidDataException("hp differs from stats.hp");
        }
        e.Attacks=null;
        if(j.TryGetProperty("attacks",out var attacks)){
            var selected=new List<int>();
            foreach(var attack in attacks.EnumerateArray()){
                int id=attack.GetInt32();
                if(id<0 || selected.Contains(id))throw new InvalidDataException("attacks");
                selected.Add(id);
            }
            if(selected.Count==0)throw new InvalidDataException("Empty attack selection");
            e.Attacks=selected.ToArray();
        }
        if(j.TryGetProperty("crestBone",out _)){
            e.CrestBone=Str("crestBone");
            string color=Str("crestColor");
            if(color.Length!=6 || !uint.TryParse(color,System.Globalization.NumberStyles.HexNumber,System.Globalization.CultureInfo.InvariantCulture,out uint rgb))throw new InvalidDataException("crestColor");
            e.CrestColor=new Color(((rgb>>16)&255)/255f,((rgb>>8)&255)/255f,(rgb&255)/255f);
        }
        var s=j.GetProperty("spawn");e.Map=Num(s,"map");e.Battle=Num(s,"battle");e.Locator=Num(s,"locator");e.Slot=s.GetProperty("slot").GetInt32();
        e.X=s.GetProperty("x").GetSingle();e.Z=s.GetProperty("z").GetSingle();
        var a=j.GetProperty("ai");e.Source=Num(a,"source");e.Probability=Num(a,"compulsoryProbability");e.Wait=a.GetProperty("waitTime").GetSingle();
        var r=j.GetProperty("reward");e.Exp=Num(r,"exp");e.Money=Num(r,"money");e.Coins=Num(r,"discCoins");e.Item=Num(r,"item");
        if(e.Id==0 || e.Id==e.Prototype || e.NameId==0 || e.NameId==e.DescriptionId || e.DescriptionId==0 || e.Hp<=0 ||
           e.Scale<=0 || !float.IsFinite(e.Scale) || e.Slot<0 || e.Probability>100 || !float.IsFinite(e.Wait) || e.Wait<0 ||
           !float.IsFinite(e.X) || !float.IsFinite(e.Z))throw new InvalidDataException("Invalid creature, spawn or AI parameters");
    }
    private static void Add<T>(DbLibrary<T> lib,T row) where T:DbStructBase,new()
    {
        var rows=lib.GetList();rows.Add(row);
        try{if(lib.is_create_dictionary_)lib.datas_dictionary_.Add(row.IdNumber,row);}
        catch{rows.Remove(row);throw;}
    }
    private static void Remove<T>(DbLibrary<T>? lib,T? row) where T:DbStructBase,new()
    {
        if(lib==null || row==null)return;
        var dict=lib.datas_dictionary_;
        if(dict!=null && dict.ContainsKey(row.IdNumber) && dict[row.IdNumber].Pointer==row.Pointer)dict.Remove(row.IdNumber);
        lib.GetList()?.Remove(row);
    }
    private static void Detach(Entry e)
    {
        if(bound.TryGetValue(e.Id,out var current) && ReferenceEquals(e,current))bound.Remove(e.Id);
        Remove(enemies,e.Row);Remove(texts,e.DescriptionRow);Remove(texts,e.NameRow);
        e.Row=null;e.NameRow=e.DescriptionRow=null;
        if(e.Brain!=null)UnityEngine.Object.Destroy(e.Brain);
        e.Brain=null;e.SourceBrain=IntPtr.Zero;
    }

    private static void ClearMembers(Resource resource)
    {
        foreach (var member in resource.Members) {
            waiting.RemoveAll(p => ReferenceEquals(p.Entry, member));
            Detach(member);
        }
        resource.Members.Clear();
    }

    private static void BindResource(Resource resource, string key, string json)
    {
        using var doc = JsonDocument.Parse(json);
        var root = doc.RootElement;
        try {
            if (resource.AcceptsGroup && root.TryGetProperty("creatures", out var members)) {
                foreach (var data in members.EnumerateArray()) {
                    var member = new Entry();
                    Parse(member, data);
                    member.Key = key + "/" + member.Id;
                    resource.Members.Add(member);
                }
                if (resource.Members.Count == 0) throw new InvalidDataException("Empty encounter");
                resource.Members.Sort((first, second) => first.Slot.CompareTo(second.Slot));
                var first = resource.Members[0];
                for (int i = 1; i < resource.Members.Count; i++) {
                    var member = resource.Members[i];
                    if (member.Battle != first.Battle || member.Map != first.Map || member.Locator != first.Locator ||
                        member.Slot != first.Slot + i)
                        throw new InvalidDataException("Encounter members must occupy consecutive slots in one battle");
                }
            } else {
                var member = new Entry { Key = key };
                Parse(member, root);
                resource.Members.Add(member);
            }
            foreach (var member in resource.Members) Bind(member);
        } catch {
            ClearMembers(resource);
            throw;
        }
    }
    private static DbString Text(uint id,string s)=>new(){id_=id,jpText_=s,enText_=s,chText_=s,chs_text_=s,krText_=s};
    private static void Bind(Entry e)
    {
        var el=enemies!;var tl=texts!;
        Context!.Info($"creature.bind.begin|{e.Key}|prototype={e.Prototype}");
        var p=el.SearchData(e.Prototype,false);
        if(p==null || el.SearchData(e.Id,false)!=null || DbDataManager.SearchCharaPlayer(e.Id,false)!=null ||
            tl.SearchData(e.NameId,false)!=null || tl.SearchData(e.DescriptionId,false)!=null || el.SearchData(e.Source,false)==null ||
            (e.Item!=0 && DbDataManager.SearchItem(e.Item)==null))throw new InvalidDataException("Creature, prototype, reward or text ID");
        foreach(var other in bound.Values)if(other.Battle==e.Battle && other.Slot==e.Slot)throw new InvalidDataException("Conflicting encounter slot");
        Context.Info($"creature.bind.prototype|{e.Key}|model={p.BaseModelNum}");
        var appearance=e.Hero==0?p:DbDataManager.SearchCharaPlayer(e.Hero,false);
        if(appearance==null || appearance.chara_action_id_!=p.chara_action_id_ ||
            ((e.Attacks!=null || e.Stats!=null) && appearance.chara_action_id_!=el.SearchData(e.Source,false).chara_action_id_))
            throw new InvalidDataException("Incompatible source and enemy action tables");
        var v=appearance.Param;
        var stats=e.Stats??new DbParam{hp_=e.Hp,ap_base_=v.ap_base_,ap_max_=v.ap_max_,str_=v.str_,vit_=v.vit_,int_=v.int_,men_=v.men_,
            agi_=v.agi_,tec_=v.tec_,spd_=v.spd_,luk_=v.luk_};
        Context.Info($"creature.bind.copy|{e.Key}");
        var row=new DbChara();
        Context.Info($"creature.bind.identity|{e.Key}");
        row.id_=e.Id;row.sort_id_=e.Id;row.name_id_=e.NameId;row.description_id_=e.DescriptionId;
        row.flag_=p.flag_;row.training_pop_max_=p.training_pop_max_;row.status_table_id_=p.status_table_id_;
        row.level_=e.Level??appearance.level_;row.chara_rank_=e.Rank;row.voice_state_battle_count_=p.voice_state_battle_count_;
        row.param_=stats;row.attribute_=p.attribute_;row.size_adjust_=e.Scale;row.effect_scale_adjust_=p.effect_scale_adjust_;
        Context.Info($"creature.bind.model|{e.Key}");
        row.base_model_num_=appearance.base_model_num_;row.base_color_num_=appearance.base_color_num_;row.base_voice_id_=appearance.base_voice_id_;
        row.base_motion_parameter_name_=appearance.base_motion_parameter_name_;row.base_icon_key_name_=appearance.base_icon_key_name_;
        row.enemy_parts_attach_=p.enemy_parts_attach_;row.enemy_parts_color_=p.enemy_parts_color_;row.enemy_parts_size_adjust_=p.enemy_parts_size_adjust_;
        row.trans_model_num_=p.trans_model_num_;row.trans_color_num_=p.trans_color_num_;row.trans_voice_id_=p.trans_voice_id_;
        row.trans_motion_parameter_name_=p.trans_motion_parameter_name_;row.trans_icon_key_name_=p.trans_icon_key_name_;
        row.trans_parts_attach_=p.trans_parts_attach_;row.trans_parts_color_=p.trans_parts_color_;
        row.trans_effect_active_=p.trans_effect_active_;row.trans_effect_end_=p.trans_effect_end_;
        row.walk_speed_=p.walk_speed_;row.run_speed_=p.run_speed_;row.equip_weapon_=appearance.equip_weapon_;
        row.equip_costume_=appearance.equip_costume_;row.equip_armor_=appearance.equip_armor_;row.chara_action_id_=p.chara_action_id_;
        row.combo_correction_rapid_=p.combo_correction_rapid_;row.combo_correction_power_=p.combo_correction_power_;row.combo_correction_break_=p.combo_correction_break_;
        row.tactical_gauge_max_=p.tactical_gauge_max_;row.tactical_gauge_heal_=p.tactical_gauge_heal_;
        row.exe_drive_gauge_max_=p.exe_drive_gauge_max_;row.exe_drive_gauge_up_correction_=p.exe_drive_gauge_up_correction_;
        row.exe_drive_gauge_down_correction_=p.exe_drive_gauge_down_correction_;
        row.guard_break_point_=p.guard_break_point_;row.guard_recovery_start_frame_=p.guard_recovery_start_frame_;
        row.guard_recovery_point_=p.guard_recovery_point_;row.guard_reduction_per_=p.guard_reduction_per_;
        row.anger_keep_frame_=p.anger_keep_frame_;row.anger_player_reduction_=p.anger_player_reduction_;
        row.together_lottery_group_id_=p.together_lottery_group_id_;row.friend_call_slot_=p.friend_call_slot_;
        Context.Info($"creature.bind.reward|{e.Key}");
        row.reward_exp_=e.Exp;row.reward_money_=e.Money;row.reward_disc_coin_=e.Coins;row.reward_share_=0;
        Context.Info($"creature.bind.drop|{e.Key}");
        // The native default constructor allocates two fixed and five lottery slots on each new DbChara.
        // Populate that native row directly to preserve ownership and its IL2CPP array type.
        var guaranteed=row.drop_decision_item_num_;
        var lottery=row.drop_lottery_item_num_;
        var chances=row.drop_lottery_item_ratio_;
        if(guaranteed==null || guaranteed.Length!=2 || lottery==null || lottery.Length!=5 || chances==null || chances.Length!=5)
            throw new InvalidDataException("Unexpected native reward slot count");
        guaranteed[0]=e.Item;
        if(guaranteed[1]!=0 || p.drop_decision_item_num_.Pointer==guaranteed.Pointer)
            throw new InvalidDataException("Shared or occupied guaranteed drop slot");
        try {
            Context.Info($"creature.bind.insert|{e.Key}");
            var name=Text(e.NameId,e.Name);Add(tl,name);e.NameRow=name;
            var description=Text(e.DescriptionId,e.Description);Add(tl,description);e.DescriptionRow=description;
            Add(el,row);e.Row=row;
            if(DbDataManager.SearchCharaEnemy(e.Id,false)?.Pointer!=row.Pointer || DbCharaAccessor.GetName(row)!=e.Name)throw new InvalidDataException("Native creature lookup");
            bound.Add(e.Id,e);Context!.Info($"creature.bound|{e.Key}|id={e.Id}|model={row.BaseModelNum}|hp={row.Param.hp_}|exp={e.Exp}|money={e.Money}|item={e.Item}");
        }catch{Detach(e);throw;}
    }
    internal static void Refresh()
    {
        if(Context==null || resources.Count==0)return;
        var el=DbDataManager.GetLibCharaEnemy();var tl=DbStrManager.GetLibDataComponent(DbStrManager.ComponentList.DATABASE);
        var en=el?.GetList();var tx=tl?.GetList();
        if(en==null || tx==null || en.Count==0 || tx.Count==0)return;
        if(en.Pointer!=enemyList || tx.Pointer!=textList){
            foreach(var resource in resources.Values){ClearMembers(resource);resource.Tried=false;}
            sourceProfiles.Clear();
            enemies=el;texts=tl;enemyList=en.Pointer;textList=tx.Pointer;
        }
        foreach (var pair in resources) {
            var resource = pair.Value;
            if (resource.Tried || !ModApi.TryGetText(pair.Key, out string json)) continue;
            resource.Tried = true;
            try { BindResource(resource, pair.Key, json); }
            catch (Exception ex) { Context.Info($"creature.rejected|{pair.Key}|{ex.Message}"); }
        }
    }
    internal static void Spawn(DbBattleSet __0,DbBattle __1,bool __result)
    {
        if(!__result || __1==null || __0==null)return;
        var groups = new List<Resource>();
        foreach (var resource in resources.Values) {
            if (resource.Members.Count == 0) continue;
            var first = resource.Members[0];
            if (__1.IdNumber == first.Battle && __1.DungeonID == first.Map && __1.LocateNum == first.Locator)
                groups.Add(resource);
        }
        groups.Sort((first, second) => first.Members[0].Slot.CompareTo(second.Members[0].Slot));
        foreach (var group in groups) {
            if (group.Members[0].Slot != __0.EnemyPopCount) continue;
            try { SpawnMembers(__0, __1, group.Members); }
            catch (Exception ex) { Context?.Info($"creature.spawn-error|{group.Members[0].Key}|{ex.Message}"); }
        }
    }

    private static void SpawnMembers(DbBattleSet set, DbBattle source, List<Entry> members)
    {
        var table = set.EnemyTable.Enemy;
        var stock = source.EnemyTable.Enemy;
        int first = members[0].Slot;
        if (members.Count > table.Length - first || members.Count > stock.Length - first)
            throw new InvalidDataException("Not enough native encounter slots");
        var prior = new DbBattleEnemy[members.Count];
        var replacement = new DbBattleEnemy[members.Count];
        for (int i = 0; i < members.Count; i++) {
            var member = members[i];
            prior[i] = table[member.Slot];
            if (prior[i]?.EnemyID != 0 || stock[member.Slot]?.EnemyID != 0)
                throw new InvalidDataException($"Encounter slot {member.Slot} is occupied");
            replacement[i] = new DbBattleEnemy { enemy_id_ = member.Id, pin_point_ = 0,
                position_x_ = member.X, position_z_ = member.Z };
        }
        int written = 0;
        try {
            for (; written < members.Count; written++) table[first + written] = replacement[written];
            set.enemy_pop_count_ += (uint)members.Count;
        } catch {
            for (int i = 0; i < written; i++) table[first + i] = prior[i];
            throw;
        }
        foreach (var member in members)
            Context?.Info($"creature.spawn|{member.Key}|battle={member.Battle}|slot={member.Slot}|count={set.EnemyPopCount}");
    }
    internal static void ProfilePath(ref uint __1,bool __2)
    {
        if(!__2 && bound.TryGetValue(__1,out var e))__1=e.Source;
    }
    internal static bool UnitProfile(RpgUnit __instance,ref string __0,ref bool __result)
    {
        var row=__instance.GetCharaData();
        if(row==null || !bound.TryGetValue(row.IdNumber,out var e) || (e.Hero==0 && e.Attacks==null && e.Stats==null))return true;
        __result=DbPath.CreateCharacterBattleAiDataPath(out __0,e.Source,false);
        return false;
    }
    internal static bool HeroMotions(RpgUnit __instance,ref string __0,ref bool __result)
    {
        var row=__instance.GetCharaData();
        if(row==null || !bound.TryGetValue(row.IdNumber,out var e) || e.Hero==0)return true;
        __result=DbPath.CreateCharacterMotionParameterPath(out __0,row.BaseModelNum,row.base_motion_parameter_name_,true);
        return false;
    }
    internal static void TrackBrain(BattleEnemyAiActivity __instance,RpgUnit __0,BattleEnemyProduction __2)
    {
        var row=__0?.GetCharaData();
        if(row==null || !bound.TryGetValue(row.IdNumber,out var e))return;
        if(e.CrestBone.Length!=0)CreatureCrest.Attach(__0!,e.Id,e.CrestBone,e.CrestColor);
        waiting.Add(new PendingBrain{Entry=e,Body=__2,Activity=__instance});
    }
    private static AIScriptableObject Brain(Entry e,AIScriptableObject source)
    {
        if(e.Brain!=null && (e.Brain.Pointer==source.Pointer || e.SourceBrain==source.Pointer))return e.Brain;
        var clone=UnityEngine.Object.Instantiate(source);
        try{
            clone.name=$"SVS.Creature.{e.Id}";clone.hideFlags=HideFlags.DontUnloadUnusedAsset;
            if(clone.AIList.Count==0)throw new InvalidDataException("Empty AI");
            if(e.Attacks!=null)CreatureAttacks.Apply(clone,source,e.Attacks);
            for(int i=0;i<clone.AIList.Count;i++){
                var a=clone.AIList[i].AttackAction;
                if(a.Pointer==source.AIList[i].AttackAction.Pointer)throw new InvalidDataException("Shared attack profile");
                a.compulsory_probability_=e.Probability;a.wait_time_=e.Wait;
            }
        }catch{UnityEngine.Object.Destroy(clone);throw;}
        if(e.Brain!=null)UnityEngine.Object.Destroy(e.Brain);
        e.SourceBrain=source.Pointer;e.Brain=clone;
        return clone;
    }
    internal static void Profile(ref AIScriptableObject __0,BattleEnemyAiActivity __1)
    {
        if(__0==null || bound.Count==0)return;
        if(uint.TryParse(__0.name,out uint sourceId))sourceProfiles[sourceId]=__0;
        var row=__1?.OwnRpgUnit?.GetCharaData();
        if(row==null || !bound.TryGetValue(row.IdNumber,out var e))return;
        try{
            if(e.Attacks!=null && __0.Pointer!=e.Brain?.Pointer && sourceId!=e.Source)
                throw new InvalidDataException($"Expected AI {e.Source}, loaded {__0.name}");
            __0=Brain(e,__0);
            Context?.Info($"creature.ai|{e.Key}|profile={__0.name}|wait={e.Wait}|probability={e.Probability}|source={e.Source}|attacks={(e.Attacks==null?"native":string.Join(",",e.Attacks))}");
        }catch(Exception ex){Context?.Info($"creature.ai-error|{e.Key}|{ex.Message}");}
    }
    internal static void StartBrains()
    {
        for(int i=waiting.Count-1;i>=0;i--){
            var p=waiting[i];
            if(p.Body==null){waiting.RemoveAt(i);continue;}
            var control=p.Body.BattleEnemyAiControl;
            if(control==null)continue;
            if(p.Entry.Brain!=null && control.IsAISettingEnd()){waiting.RemoveAt(i);continue;}
            if(!sourceProfiles.TryGetValue(p.Entry.Source,out var source) || source==null)continue;
            waiting.RemoveAt(i);
            try{
                var brain=Brain(p.Entry,source);
                var flags=p.Activity.FlagUseAIControl;
                flags.Off((ulong)CONTROL_FLAG.FAILED_TO_LOAD);
                control.AISet(brain,p.Activity);
                Context?.Info($"creature.ai-start|{p.Entry.Key}|ready={control.IsAISettingEnd()}|flags={flags.flags_}");
            }catch(Exception ex){Context?.Info($"creature.ai-error|{p.Entry.Key}|{ex.Message}");}
        }
    }
    internal static void Stop()
    {
        foreach (var resource in resources.Values) ClearMembers(resource);
        resources.Clear();bound.Clear();waiting.Clear();sourceProfiles.Clear();enemies=null;texts=null;enemyList=textList=IntPtr.Zero;Context=null;CreatureCrest.Clear();
    }
}

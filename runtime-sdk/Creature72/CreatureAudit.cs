using System;
using System.Collections.Generic;
using System.IO;
using Battle.BattleAI;
using Battle.BattleAI.AIBase.AIBattleBaseEnemy;
using Battle.BattleAI.DataBase;
using HarmonyLib;
using UnityEngine;
using UnityEngine.InputSystem;
using AttackList = Il2CppSystem.Collections.Generic.List<Battle.BattleAI.AIBase.AiBattleBase.AttackElement>;

public sealed partial class DialogueAudit
{
    private const uint StockEnemyID = 4100, Herb = 100001;
    private const uint DogooID = 110;
    private const string PlacementPhoto = "Появление противников.png";
    private static uint DropItem = 100002;
    private static uint[] sentinelIDs = {7201}, sourceHeroes = {}, sourceEnemies = {}, monitoredItems = {100002};
    private static bool HasSource => sourceHeroes.Length!=0 || sourceEnemies.Length!=0;
    private static bool creatureActive, customRun, groupScreen, placementRun;
    private static double placementPhotoTime;
    private static readonly uint placementMap=uint.Parse(Environment.GetEnvironmentVariable("SVS_AUDIT_PLACEMENT_MAP")??"103001");
    private static readonly uint placementBattle=uint.Parse(Environment.GetEnvironmentVariable("SVS_AUDIT_PLACEMENT_BATTLE")??"1021");
    private static readonly uint placementLocator=uint.Parse(Environment.GetEnvironmentVariable("SVS_AUDIT_PLACEMENT_LOCATOR")??"24");
    private static readonly bool soloDogoo=Environment.GetEnvironmentVariable("SVS_AUDIT_PLACEMENT_SOLO")=="1";
    private static readonly string? customCenter=Environment.GetEnvironmentVariable("SVS_AUDIT_CUSTOM_CENTER");
    private static readonly uint conditionQuest=uint.Parse(Environment.GetEnvironmentVariable("SVS_AUDIT_CONDITION_QUEST")??"0");
    private static readonly bool conditionCompleted=Environment.GetEnvironmentVariable("SVS_AUDIT_CONDITION_STATE")=="completed";
    private static bool conditionAllowed;
    private static Vector3 conditionCenter;
    private static double blockedSince, nextGateSample, nextHelpCheck;
    private static double triggerDeadline;
    private static double titleReadySince;
    private static bool titleOpened;
    private static bool placementTravelled;
    private static int placementFirstReady=-1;
    private static bool SourceMapSettled(DungeonMain dungeon)
    {
        var source=MapManager.GetMapPlay();
        bool ready=source!=null && source.IsMapReady() && source.IsLoadLocatorReady()
            && dungeon.UnitPartyIsReady() && !dungeon.walk_start_ && dungeon.part_base_component_==null;
        if(!ready){placementFirstReady=-1;return false;}
        if(placementFirstReady<0)placementFirstReady=Time.frameCount;
        return Time.frameCount>placementFirstReady;
    }

    static partial void ReleasePlacementText()
    {
        if(!placementRun)return;
        int released=0;
        // TMP marks generated subobjects DontSave. Restrict results to the active scene UI.
        foreach(var sub in UnityEngine.Resources.FindObjectsOfTypeAll<TMPro.TMP_SubMeshUI>()){
            if(sub==null || !sub.isActiveAndEnabled || !sub.gameObject.activeInHierarchy)continue;
            for(var parent=sub.transform;parent!=null;parent=parent.parent){
                if(parent.name!="GameUi(Clone)")continue;
                sub.enabled=false;
                released++;
                break;
            }
        }
        Debug.Log($"SVS placement text released={released}");
    }
    private static double placementReadySince;
    private static double creatureStart, rewardUiProbe;
    private static bool rewardUiCaptured;
    private static readonly Dictionary<uint,BattleEnemyProduction> creatureBodies = new();
    private static BattleEnemyProduction? stockCreature;
    private static readonly HashSet<uint> attackersWithHits = new(), photographed = new();
    private static readonly HashSet<string> firstCreatureEvents = new();
    private static readonly Dictionary<IntPtr,(int victim,uint skill,uint source,int unit)> creatureRolls = new();
    private static uint CreatureID(RpgUnit? unit) => unit?.GetCharaData()?.IdNumber ?? 0;
    private static bool Focused(uint id) => customRun ? Array.IndexOf(sentinelIDs,id)>=0 : id==StockEnemyID;
    private static uint[] EnvironmentIDs(string name,params uint[] fallback)
    {
        string? configured=Environment.GetEnvironmentVariable(name);
        if(string.IsNullOrEmpty(configured))return fallback;
        var ids=new List<uint>();
        foreach(string value in configured.Split(',')){
            uint id=uint.Parse(value);
            if(id!=0 && !ids.Contains(id))ids.Add(id);
        }
        return ids.ToArray();
    }
    private static string CreaturePosition(Vector3 p) => string.Create(C,$"{p.x:F5},{p.y:F5},{p.z:F5}");
    private static double fieldBodiesReadySince, lastRestage;
    private static bool EditorFieldReady()
    {
        var lead=field?.unit_control_?.GetComponentInChildren<CharacterController>(true);
        return lead!=null && lead.enabled && lead.gameObject.activeInHierarchy && lead.bounds.size.y>0 &&
            field!.IsEventEnd() && field.IsReadyUI() && field.part_base_component_==null && !field.walk_start_;
    }

    static partial void CheckCreaturePlacement(ref bool ready,ref double timeout)
    {
        if(!creatureActive || !HasSource || (phase!="load" && phase!="approach"))return;
        timeout=75;
        if(phase!="load")return;
        double now=Time.realtimeSinceStartupAsDouble;
        if(!EditorFieldReady())fieldBodiesReadySince=0;
        else if(fieldBodiesReadySince==0)fieldBodiesReadySince=now;
        ready=ready && fieldBodiesReadySince!=0 && now-fieldBodiesReadySince>.5;
    }

    static partial void CreatureApproach(double now,ref bool handled)
    {
        if(!creatureActive || !HasSource)return;
        if(now-since>75)throw new TimeoutException("Forest battle locator approach");
        if(!EditorFieldReady()){Packet();handled=true;return;}
        var current=field.unit_control_.GetPosition();
        if(now-lastRestage>1 && Vector3.Distance(current,marker)>Vector3.Distance(start,marker)+2){
            float yaw=Quaternion.LookRotation(Vector3.ProjectOnPlane(marker-start,Vector3.up)).eulerAngles.y;
            field.TeleportPosition(start,yaw,true);Packet();handled=true;lastRestage=now;
            Notice("creature.restage",$"from={CreaturePosition(current)}|start={CreaturePosition(start)}");
        }
    }

    static partial void CreatureEndState(BattleLinkData? link)
    {
        if(!creatureActive || !HasSource || link==null)return;
        var party=new List<string>();
        foreach(var body in UnityEngine.Object.FindObjectsOfType<BattlePlayerProduction>()){
            var unit=body?.RpgUnit;
            if(unit!=null)party.Add($"{CreatureID(unit)}:{unit.GetNowHp()}");
        }
        Notice("creature.end-state",$"result={link.result_type_}|party={string.Join(",",party)}");
        if(link.result_type_==BattleLinkData.ResultType.LOSS || link.result_type_==BattleLinkData.ResultType.ESCAPE)
            throw new InvalidOperationException($"Forest battle ended with {link.result_type_}");
    }
    private static string CreatureStats(DbChara row)
    {
        var p = row.Param;
        return $"{p.hp_},{p.ap_base_},{p.ap_max_},{p.str_},{p.vit_},{p.int_},{p.men_},{p.agi_},{p.tec_},{p.spd_},{p.luk_}";
    }

    static partial void InstallCreatureAudit(Harmony harmony)
    {
        var mode=Environment.GetEnvironmentVariable("SVS_AUDIT_CREATURE");
        creatureActive=mode=="control" || mode=="1"; customRun=mode=="1";
        if(!creatureActive)return;
        placementRun=customRun && Environment.GetEnvironmentVariable("SVS_AUDIT_PLACEMENT")=="1";
        sentinelIDs=EnvironmentIDs("SVS_AUDIT_CREATURE_ID",7201);
        if(customRun && !placementRun)storyBattleTimeLimit+=180*Math.Max(0,sentinelIDs.Length-1);
        sourceHeroes=EnvironmentIDs("SVS_AUDIT_HERO_SOURCE");
        sourceEnemies=EnvironmentIDs("SVS_AUDIT_ENEMY_SOURCE");
        monitoredItems=EnvironmentIDs("SVS_AUDIT_REWARD_ITEM",100002);
        if(monitoredItems.Length==0)monitoredItems=new uint[]{100002};
        DropItem=monitoredItems[0];
        void Watch(Type type,string method,string? prefix,string? postfix,Type[]? args=null){
            var target=AccessTools.DeclaredMethod(type,method,args) ?? throw new MissingMethodException(type.FullName,method);
            HarmonyMethod? Callback(string? name)=>name==null?null:new HarmonyMethod(typeof(DialogueAudit),name){priority=Priority.Last};
            harmony.Patch(target,prefix:Callback(prefix),postfix:Callback(postfix));
        }
        Watch(typeof(BattleEnemyAiActivity),"AIInit",null,nameof(CreatureInit));
        if(loadTrial)Watch(typeof(BattleLinkData),"EnemyLoadStart",null,nameof(LoadCrowd));
        if(placementRun){
            if(customCenter!=null){
                Watch(typeof(DungeonMain),"BattleRequestEncount",nameof(SkipStockSymbol),null);
                Watch(typeof(DungeonMain),"BattleRequest",nameof(OnlyAuthoredRequest),null);
                Watch(typeof(DungeonMain),"Update",null,nameof(CheckAuthoredTrigger));
            }
            return;
        }
        Watch(typeof(AIControlCommon),"AISet",null,nameof(CreatureProfile),new[]{typeof(AIScriptableObject),typeof(BattleEnemyAiActivity)});
        Watch(typeof(AIBattleBaseEnemy),"SetTargetUnit",null,nameof(CreatureTarget));
        Watch(typeof(AIBattleBaseEnemy),"SelectAttackAction",null,nameof(CreatureChoice));
        Watch(typeof(AIBattleBaseEnemy),"SetActionName",nameof(CreatureAction),null);
        Watch(typeof(BattleCharacterProduction),"SetActionName",nameof(CreatureBodyOrder),null);
        Watch(typeof(BattleEnemyAIBrainControl),"CheckAllDeath",null,nameof(CreatureDeathCheck));
        Watch(typeof(BattleDamageCalculate),"Damage",null,nameof(CreatureRoll));
        Watch(typeof(RpgCalculate),"ApplyCalcEffect",nameof(CreatureHpBefore),nameof(CreatureHpAfter));
        Watch(typeof(RpgCore),"ExecBattleEndStatusWin",nameof(CreaturePreWin),nameof(CreaturePostWin));
        Watch(typeof(RpgCore),"ExecBattleResultReward",nameof(CreaturePayoutStart),nameof(CreaturePayoutEnd));
    }

    private static bool SkipStockSymbol(MapUnitBaseComponent __0) =>
        __0!=null && __0.GetComponent<MapUnitTypeEnemyComponent>()?.db_battle_set_?.BattleID==placementBattle;
    static partial void ReadyPlacementTitle(TitleManager title,double now)
    {
        RbTitle(title);
        if((customCenter==null && !roomTest) || titleOpened)return;
        if(title.GetControlPart()!=TitleManager.ControlPart.READY || title.TitleScreenManager==null){titleReadySince=0;return;}
        if(titleReadySince==0)titleReadySince=now;
        if(now-titleReadySince<8)return;
        titleOpened=true;
        title.OpenTitle();
        Notice("placement.title","open");
    }
    private static bool OnlyAuthoredRequest(DbBattleSet __0) => __0!=null && __0.BattleID==placementBattle;
    private static bool CloseFieldTutorial(DungeonMain dungeon)
    {
        if (conditionQuest==0 || dungeon.part_base_component_?.TryCast<DungeonPartHelpPlay>()==null) return false;
        double now=Time.realtimeSinceStartupAsDouble;
        if (now>=nextHelpCheck) {
            nextHelpCheck=now+.5;
            var help=UnityEngine.Object.FindObjectOfType<Game.UI.GameUiHelp>();
            if (help!=null && help.IsRunning()) { help.Close(false); Notice("placement.tutorial","closed"); }
        }
        return true;
    }

    private static void CheckAuthoredTrigger()
    {
        if(triggerDeadline==0 || finished)return;
        if (field!=null) CloseFieldTutorial(field);
        if(conditionQuest!=0 && !conditionAllowed && field!=null) {
            double now=Time.realtimeSinceStartupAsDouble;
            var leader=field.unit_control_;
            var position=leader==null ? Vector3.zero : leader.GetPosition();
            var offset=position-conditionCenter;
            bool inside=leader!=null && offset.x*offset.x+offset.z*offset.z<.36f && Mathf.Abs(offset.y)<1.8f;
            bool free=leader!=null && DbPlayerCore.GetNowGamePartID()==GamePartID.DUNGEON &&
                field.IsReadyUI() && field.IsEventEnd() && !field.IsEncounterBattle() && !field.battle_request_use_ &&
                field.part_base_component_==null && !field.walk_start_;
            bool marker=GameObject.Find("Planeptune Studio · Encounter "+placementBattle)!=null;
            if (now>=nextGateSample) {
                Notice("placement.field-probe",$"position={CreaturePosition(position)}|free={free}|part={field.part_base_component_?.GetIl2CppType()?.Name}|walk={field.walk_start_}|ready={field.IsReadyUI()}|marker={marker}");
                nextGateSample=now+1;
                if (free && !inside) field.TeleportPosition(conditionCenter,0,true);
            }
            if (inside && free && !marker) {
                if (blockedSince==0) blockedSince=now;
                if (now-blockedSince>=1.2) {
                    Notice("placement.blocked",$"map={placementMap}|battle={placementBattle}|position={CreaturePosition(position)}|seconds={(now-blockedSince).ToString("F2",C)}");
                    triggerDeadline=0; Finish(null); return;
                }
            } else blockedSince=0;
        }
        if(arena!=null && RpgCore.GetBattleSetDatabase()?.BattleID==placementBattle){triggerDeadline=0;return;}
        if(Time.realtimeSinceStartupAsDouble>triggerDeadline){
            triggerDeadline=0;
            Finish(new TimeoutException("The custom field encounter did not start at the selected point"));
        }
    }

    static partial void BootPlacementMap(DungeonMain? dungeon,ref bool handled)
    {
        if(rbTeam.Length>0){handled=true;RebirthField(dungeon);return;}
        if(roomTest) { handled=true; CheckRoomEntrance(dungeon); return; }
        if(placementBattle==1021 || Environment.GetEnvironmentVariable("SVS_AUDIT_PLACEMENT")!="1")return;
        handled=true;
        if (dungeon!=null && RpgCore.GetDungeonDatabase()?.IdNumber==placementMap && CloseFieldTutorial(dungeon)) return;
        bool onField=dungeon!=null && dungeon.unit_control_!=null && dungeon.IsReadyUI() && dungeon.IsEventEnd();
        bool onWorld=WorldManager.GetWorldManager()!=null && DbPlayerCore.GetNowGamePartID()==GamePartID.WORLD && RpgCore.IsReadyWorldSystem();
        if(!onField && !onWorld)return;
        if(!onField || RpgCore.GetDungeonDatabase()?.IdNumber!=placementMap){
            if(placementTravelled)return;
            if(onField && !SourceMapSettled(dungeon!))return;
            placementTravelled=true;
            if(!RpgCore.ShiftRpgDungeon(placementMap,0,false,null,false))throw new InvalidOperationException($"Cannot enter map {placementMap}");
            Notice("placement.travel",$"map={placementMap}");
            return;
        }
        double now=Time.realtimeSinceStartupAsDouble;
        if(placementReadySince==0)placementReadySince=now;
        if(now-placementReadySince<1)return;
        field=dungeon!; originalEncounters=field.GetEncounter(); field.SetEncounter(customCenter!=null);
        pad=InputSystem.AddDevice("DualSenseGamepadHID","SVS placement input",null)?.TryCast<Gamepad>()
            ?? throw new InvalidOperationException("Placement input unavailable");
        pad.MakeCurrent(); install!(); coldSlot=false; Stage("dialogue"); Packet();
        Notice("placement.field",$"map={RpgCore.GetDungeonDatabase()?.IdNumber}|folder={MapManager.GetMapPlay()?.folder_path_assets_}");
        if(customCenter!=null){
            var xyz=Array.ConvertAll(customCenter.Split(','),s=>float.Parse(s,C));
            var destination=new Vector3(xyz[0],xyz[1],xyz[2]);
            if (conditionQuest!=0) {
                var count=DbPlayerCore.GetQuestAchieveCount(conditionQuest);
                conditionAllowed=(count>0)==conditionCompleted;
                conditionCenter=destination;
                Notice("placement.condition",$"quest={conditionQuest}|count={count}|allowed={conditionAllowed}");
            }
            var before=field.unit_control_.GetComponentInChildren<CharacterController>(true).transform.position;
            field.TeleportPosition(destination,0,true);
            triggerDeadline=Time.realtimeSinceStartupAsDouble+15;
            Notice("placement.trigger",$"from={CreaturePosition(before)}|to={CreaturePosition(destination)}");
            return;
        }
        PrepareSkillFighter();
        if(!RpgCore.ShiftRpgEventBattle(placementBattle))throw new InvalidOperationException($"Cannot enter encounter {placementBattle}");
    }

    static partial void PrepareSkillFighter();

    static partial void PreparePlacementEncounter(DbBattleSet encounter)
    {
        if(customCenter!=null || !placementRun || encounter==null || encounter.BattleID!=placementBattle ||
           encounter.DungeonID!=placementMap || encounter.LocateNum!=placementLocator)return;
        if(crowdTest){CrowdSet(encounter);return;}
        var working=encounter.EnemyTable.Enemy;
        var original=DbDataManager.SearchBattle(encounter.BattleID).EnemyTable.Enemy;
        if(original.Pointer==working.Pointer || DbDataManager.SearchCharaEnemy(DogooID,false)==null)
            throw new InvalidOperationException("Cannot stage a private Dogoo encounter");
        int stockCount=0;
        while(stockCount<original.Length && original[stockCount]?.EnemyID>0)stockCount++;
        if(soloDogoo){
            // Check the installed slot first. Isolate that same row for the one-enemy preview.
            if(sentinelIDs.Length!=1 || stockCount>=working.Length || working[stockCount]?.EnemyID!=sentinelIDs[0])
                throw new InvalidOperationException("Placed Dogoo missing from the installed encounter");
            var placed=working[stockCount];
            Notice("placement.slot",string.Create(C,$"slot={stockCount}|char={placed.EnemyID}|x={placed.PositionX:R}|z={placed.PositionZ:R}"));
            working[0]=placed;
            for(int i=1;i<=stockCount;i++)working[i]=new DbBattleEnemy();
            encounter.enemy_pop_count_=1;
            return;
        }
        for(int i=0;i<stockCount;i++){
            var prior=working[i];
            if(prior?.EnemyID!=original[i].EnemyID)throw new InvalidOperationException("Original encounter slot differs");
            working[i]=new DbBattleEnemy {enemy_id_=DogooID, pin_point_=prior.pin_point_,
                position_x_=prior.position_x_, position_z_=prior.position_z_};
        }
    }

    static bool formulaAttack;
    static uint formulaHp;
    static bool FormulaTest(double now){
        if(Environment.GetEnvironmentVariable("SVS_AUDIT_DAMAGE_RULE")!="1" || sentinelIDs.Length!=1 || sentinelIDs[0]!=7301 || !soloDogoo)return false;
        var enemy=creatureBodies[7301];
        var unit=enemy.RpgUnit;
        if(now-creatureStart>9)throw new TimeoutException("Damage trial");
        if(!formulaAttack){
            formulaHp=unit.GetNowHp();
            formulaAttack=true;
            Notice("formula.attack",$"hp0={formulaHp}");
        }
        if(unit.GetNowHp()<formulaHp){
            Notice("formula.hit",$"hp0={formulaHp}|hp1={unit.GetNowHp()}");
            Finish(null);return true;
        }
        var player=arena!.MainPlayerProduction;
        int pulse=(int)((now-creatureStart)/.16);
        int face=pulse%2==0?(pulse%4==0?comboOne:comboTwo):0;
        var aim=Vector3.ProjectOnPlane(enemy.transform.position-player.transform.position,Vector3.up);
        var cam=Camera.main;
        if(aim.sqrMagnitude<1.2f || cam==null){Packet(face:face);return true;}
        var forward=Vector3.ProjectOnPlane(cam.transform.forward,Vector3.up).normalized;
        Packet(Vector3.Dot(aim.normalized,Vector3.Cross(Vector3.up,forward)),Vector3.Dot(aim.normalized,forward),face:face);
        return true;
    }
    static bool statusCheck;
    static double statusAt;
    static bool StatusTest(double now){
        if(Environment.GetEnvironmentVariable("SVS_AUDIT_STATUS")!="1" || sentinelIDs.Length!=1 || sentinelIDs[0]!=7301 || !soloDogoo)return false;
        if(now<statusAt)return true;
        var st=creatureBodies[7301].RpgUnit.GetCharaStatus();
        var effects=st.GetBuffInfoList()?.BuffInfoList;
        if(effects==null || st.GetCharaID()!=7301)throw new InvalidOperationException("status");
        int Power(int k)=>effects.ContainsKey((DefDatabase.Buff)k)?effects[(DefDatabase.Buff)k].Buff.Power:0;
        Notice("status.sample",$"hp={st.GetNowHp()}|str={Power(3)}|vit={Power(4)}|original={DbDataManager.SearchUnusual(4).power_},{DbDataManager.SearchUnusual(15).power_}");
        if(statusCheck){Finish(null);return true;}
        st.SetNowHp(144);
        statusCheck=true;statusAt=now+.35;
        return true;
    }
    static int bossSample;
    static double bossTime;
    static bool BossTest(double now){
        if(Environment.GetEnvironmentVariable("SVS_AUDIT_BOSS")!="1" || sentinelIDs.Length!=1 || sentinelIDs[0]!=7301 || !soloDogoo)return false;
        if(now<bossTime)return true;
        var unit=creatureBodies[7301].RpgUnit;
        var st=unit.GetCharaStatus();
        var p=st.GetTotalParameter();
        if(p.hp_!=288 || st.GetCharaID()!=7301)throw new InvalidOperationException("unexpected phase subject");
        Notice("boss.sample",$"hp={st.GetNowHp()}|str={p.str_}|vit={p.vit_}|int={p.int_}|men={p.men_}");
        uint[] hp={145,144,72,200};
        if(bossSample==hp.Length)return false;
        st.SetNowHp(hp[bossSample++]);
        bossTime=now+(bossSample==2 && Environment.GetEnvironmentVariable("SVS_AUDIT_MECHANIC")=="1"?1.5:.25);
        return true;
    }
    static partial void CapturePlacement(ref bool handled)
    {
        if(loadTrial){handled=true;MeasureLoad();return;}
        if(rbTeam.Length>0){handled=true;RebirthBattle();return;}
        if(!placementRun)return;
        handled=true;
        Packet();
        double now=Time.realtimeSinceStartupAsDouble;
        if(creatureStart==0)creatureStart=now;
        string path=Path.Combine(folder,PlacementPhoto);
        if(placementPhotoTime==0){
            if(now-creatureStart<.6)return;
            foreach(var id in sentinelIDs){
                if(creatureBodies.TryGetValue(id,out var body) && body.RpgUnit?.GetModelObject()!=null)continue;
                if(now-creatureStart<5)return;
                throw new InvalidOperationException($"Missing battle model for #{id}");
            }
            if(Environment.GetEnvironmentVariable("SVS_AUDIT_PARTY")=="1" && soloDogoo){
                var team=new List<uint>();
                foreach(var body in UnityEngine.Object.FindObjectsOfType<BattlePlayerProduction>()){
                    if(body.RpgUnit!=null && body.gameObject.activeInHierarchy)team.Add(CreatureID(body.RpgUnit));
                }
                var saved=(uint[])DbPlayerCore.GetPartySave().FormationSave.BattleMember;
                var units=new List<uint>();
                foreach(var u in arena!.BattleUnitDataManager.ListPlayerBattleUnitData)units.Add(CreatureID(u.RpgUnit));
                Notice("party.sample",$"units={string.Join(",",units)}|active={string.Join(",",team)}|leader={DbPlayerCore.GetPartyLeader()}|saved={string.Join(",",saved)}");
                Finish(null);return;
            }
            if(BossTest(now) || FormulaTest(now) || StatusTest(now))return;
            foreach(var pair in creatureBodies){
                var unit=pair.Value.RpgUnit;
                Notice("creature.main",$"char={pair.Key}|unit={unit.GetInstanceID()}|model={unit.GetModelObject().name}");
            }
            ScreenCapture.CaptureScreenshot(path);
            placementPhotoTime=now;
            return;
        }
        if(File.Exists(path) && new FileInfo(path).Length>0){
            Notice("creature.placement",$"file={PlacementPhoto}");
            Finish(null);
        }else if(now-placementPhotoTime>5)throw new IOException("Missing placement screenshot");
    }

    static partial void CreatureArena(BattleLinkData link)
    {
        if(!creatureActive || link?.GetDbBattleSet()?.BattleID!=placementBattle)return;
        var encounter=link.GetDbBattleSet();
        void ObserveSource(DbChara original,string kind){
            if(original!=null)
                Notice("creature.original",$"kind={kind}|id={original.IdNumber}|model={original.BaseModelNum}|motion={original.base_motion_parameter_name_}|hp={original.Param.hp_}|actions={original.chara_action_id_}|level={original.level_}|stats={CreatureStats(original)}");
        }
        foreach(var id in sourceHeroes)ObserveSource(DbDataManager.SearchCharaPlayer(id,false),"hero");
        foreach(var id in sourceEnemies)ObserveSource(DbDataManager.SearchCharaEnemy(id,false),"enemy");
        var stock=DbDataManager.SearchBattle(encounter.BattleID).EnemyTable.Enemy;
        for(int i=0;i<stock.Length;i++){
            if(stock[i]?.EnemyID>0)Notice("creature.master",$"index={i}|char={stock[i].EnemyID}|x={stock[i].PositionX}|z={stock[i].PositionZ}");
        }
        for(uint i=0;i<link.GetEnemyIndexCount();i++){
            var row=link.GetEnemyIndexToUnitEnemy(i);
            var unit=row.GetRpgUnit(); var def=unit.GetCharaData();
            if(HasSource && customRun && Focused(def.IdNumber))
                Notice("creature.copy-stats",$"id={def.IdNumber}|level={def.level_}|stats={CreatureStats(def)}");
            Notice("creature.arena",$"battle={encounter.BattleID}|map={encounter.DungeonID}|locator={encounter.LocateNum}|index={i}|char={def.IdNumber}|unit={unit.GetInstanceID()}|name={DbCharaAccessor.GetName(def)}|pin={row.pin_number_}|yaw={row.rotation_degree_y_.ToString("F2",C)}|local={CreaturePosition(link.GetEnemyIndexPositionLocal(i))}|world={CreaturePosition(link.GetEnemyIndexPositionWorld(i))}|convert={CreaturePosition(link.GetLocalToWorldPosition(row.local_position_))}|center={CreaturePosition(link.area_center_position_)}|hp={unit.GetNowHp()}|rewardExp={def.RewardExp}|rewardMoney={def.RewardMoney}|rewardCoins={def.RewardDiscCoin}|drop={string.Join(",",def.DropDecisionItemNum)}");
        }
        if(!placementRun)CreatureBalance("before");
    }

    private static void CreatureInit(BattleEnemyAiActivity __instance,RpgUnit __0,BattleEnemyProduction __2)
    {
        uint id=CreatureID(__0);
        if(id!=StockEnemyID && !Focused(id))return;
        if(crowdTest && Focused(id))PlaceCrowd(__0,__2);
        Notice("creature.init",$"char={id}|unit={__0.GetInstanceID()}|body={__2.GetInstanceID()}|owner={__instance.OwnRpgUnit?.GetInstanceID()}|position={CreaturePosition(__2.transform.position)}|yaw={__2.transform.eulerAngles.y.ToString("F2",C)}");
        if(Focused(id))creatureBodies[id]=__2;
        if(crowdTest && Focused(id))crowdBodies[__0.GetInstanceID()]=__2;
        if (placementRun && conditionQuest!=0 && !finished && Array.TrueForAll(sentinelIDs,creatureBodies.ContainsKey)) {
            if (!conditionAllowed) { Finish(new InvalidOperationException("The locked encounter spawned its enemies")); return; }
            Notice("placement.admitted",$"battle={placementBattle}|quest={conditionQuest}|bodies={creatureBodies.Count}");
            Finish(null);
        }
        if(id==StockEnemyID)stockCreature=__2;
    }
    private static void CreatureDeathCheck(BattleEnemyAIBrainControl __instance,bool __result)
    {
        var list=__instance.list_battle_character_;
        if(list==null || list.Count==0)return;
        var ids=new List<string>();var states=new List<string>();
        foreach(var body in list){
            var u=body?.TryCast<BattleEnemyProduction>()?.RpgUnit;
            if(u==null)continue;
            uint id=CreatureID(u);
            ids.Add($"{id}:{u.IsDeath()}");states.Add($"{id}:{u.GetNowHp()}:{u.GetInstanceID()}");
        }
        uint boss=CreatureID(__instance.BossProduction?.RpgUnit);
        if(firstCreatureEvents.Add($"death-check:{boss}:{__result}:{string.Join(",",ids)}"))
            Notice("creature.death-check",$"boss={boss}|allDead={__result}|states={string.Join(",",states)}");
    }
    private static void CreatureProfile(AIScriptableObject __0,BattleEnemyAiActivity __1)
    {
        var unit=__1?.OwnRpgUnit; uint id=CreatureID(unit);
        if((id!=StockEnemyID && !Focused(id)) || __0==null || __0.AIList.Count==0)return;
        var action=__0.AIList[0].AttackAction;
        var choices=new SortedSet<int>();
        void Collect(params AttackList[] ranges){
            foreach(var list in ranges)
                if(list!=null)foreach(var entry in list)
                    if(entry?.ActionName!=null)foreach(var choice in entry.ActionName)choices.Add((int)choice);
        }
        foreach(var row in __0.AIList){
            var a=row.AttackAction;
            Collect(a.ShortRange,a.MiddleRange,a.LongRange,a.CompulsoryAction,a.SupportAction);
            if(row.ExceptionAction?.CountAttackList is {} counters)
                foreach(var counter in counters)Collect(counter.ShortRange,counter.MiddleRange,counter.LongRange,counter.SupportAction);
        }
        Notice("creature.ai-profile",string.Create(C,$"char={id}|unit={unit!.GetInstanceID()}|profile={__0.name}|instance={__0.GetInstanceID()}|rows={__0.AIList.Count}|probability={action.CompulsoryProbability}|wait={action.WaitTime:F3}|attacks={string.Join(",",choices)}"));
    }
    private static void CreatureChoice(AIBattleBaseEnemy __instance,DefDatabase.ActionNameType __result)
    {
        var unit=__instance.OwnRpgUnit;
        uint id=CreatureID(unit);
        if(Focused(id) && firstCreatureEvents.Add($"choice:{id}:{(int)__result}"))
            Notice("creature.choice",$"char={id}|unit={unit.GetInstanceID()}|action={(int)__result}|name={__result}");
    }
    private static void CreatureTarget(AIBattleBaseEnemy __instance,RpgUnit __0)
    {
        uint id=CreatureID(__instance.OwnRpgUnit);
        if(!Focused(id) || __0==null || !firstCreatureEvents.Add($"target:{id}:{__0.GetInstanceID()}"))return;
        Notice("creature.target",$"char={id}|unit={__instance.OwnRpgUnit.GetInstanceID()}|target={CreatureID(__0)}|targetUnit={__0.GetInstanceID()}");
    }
    private static void CreatureAction(AIBattleBaseEnemy __instance,string __0)
    {
        uint id=CreatureID(__instance.OwnRpgUnit);
        if(!Focused(id))return;
        var target=__instance.OwnBattleCharacter?.GetTargetUnit();
        if(!firstCreatureEvents.Add($"order:{id}:{__0}:{CreatureID(target)}"))return;
        Notice("creature.action",$"char={id}|unit={__instance.OwnRpgUnit.GetInstanceID()}|action={__0}|target={CreatureID(target)}|targetUnit={target?.GetInstanceID()}");
    }
    private static void CreatureBodyOrder(BattleCharacterProduction __instance,string __0)
    {
        var enemy=__instance.TryCast<BattleEnemyProduction>();
        uint id=CreatureID(enemy?.RpgUnit);
        if(Focused(id) && firstCreatureEvents.Add($"body:{id}:{__0}"))
            Notice("creature.body-action",$"char={id}|unit={enemy!.RpgUnit.GetInstanceID()}|body={__instance.GetInstanceID()}|action={__0}");
    }
    private static void CreatureRoll(RpgUnit __0,RpgUnit __1,DbSkill __2,ref DbCalculateCharaResult __5)
    {
        if(__0==null || __1==null || __2==null || __5==null)return;
        uint source=CreatureID(__0);
        uint victim=CreatureID(__1);
        if(Focused(source) || Focused(victim) || source==StockEnemyID || victim==StockEnemyID)
            creatureRolls[__5.Pointer]=(__1.GetInstanceID(),__2.IdNumber,source,__0.GetInstanceID());
    }
    private static void CreatureHpBefore(RpgUnit __0,DbCalculateCharaResult __1,out uint __state)
    {
        __state=uint.MaxValue;
        if(__0!=null && __1!=null && creatureRolls.TryGetValue(__1.Pointer,out var pair) &&
            pair.victim==__0.GetInstanceID() && pair.skill==__1.UseSkill?.IdNumber)__state=__0.GetNowHp();
    }
    private static void CreatureHpAfter(RpgUnit __0,DbCalculateCharaResult __1,uint __state)
    {
        if(__state==uint.MaxValue || !creatureRolls.Remove(__1.Pointer,out var p))return;
        uint hp=__0.GetNowHp(); if(hp>=__state)return;
        if(Focused(p.source))attackersWithHits.Add(p.source);
        creatureBodies.TryGetValue(p.source,out var attacker);
        Notice("creature.hit",$"source={p.source}|unit={p.unit}|victim={CreatureID(__0)}|victimUnit={p.victim}|skill={p.skill}|hp0={__state}|hp1={hp}|motion={attacker?.MotionParameter?.action_name_}|skillMotion={__1.UseSkill?.action_name_}");
    }

    private static bool ObserveVisibleBody(uint id,BattleEnemyProduction body,List<Action<string>> pending)
    {
        if(body==null || body.RpgUnit==null || body.RpgUnit.GetNowHp()==0)return false;
        var point=Camera.main.WorldToViewportPoint(body.transform.position+Vector3.up);
        if(point.z<=0 || point.x<=0 || point.x>=1 || point.y<=0 || point.y>=1)return false;
        var model=body.RpgUnit.GetModelObject();
        if(model==null)return false;
        string skin="";
        MeshRenderer? crest=null;
        if(HasSource){
            foreach(var renderer in model.GetComponentsInChildren<SkinnedMeshRenderer>())
                if(renderer.isVisible && renderer.sharedMesh!=null)skin+=renderer.sharedMesh.name+",";
            foreach(var renderer in model.GetComponentsInChildren<MeshRenderer>()){
                var mesh=renderer.GetComponent<MeshFilter>()?.sharedMesh;
                if(renderer.isVisible && mesh!=null)skin+=mesh.name+",";
            }
        }else if(customRun){
            foreach(var renderer in model.GetComponentsInChildren<MeshRenderer>())
                if(renderer.name=="SVS.Creature.7201.Crest"){crest=renderer;break;}
        }
        if(customRun && skin.Length==0 && !(crest!=null && crest.isVisible))return false;
        if(photographed.Add(id))pending.Add(file=>{
            if(HasSource)Notice("creature.model",$"char={id}|unit={body.RpgUnit.GetInstanceID()}|base={body.RpgUnit.GetCharaData().BaseModelNum}|object={model.name}|meshes={skin}|file={file}");
            Notice("creature.screen",$"char={id}|unit={body.RpgUnit.GetInstanceID()}|viewport={CreaturePosition(point)}|crest={crest?.name}|bone={crest?.transform.parent?.name}|visible={crest?.isVisible}|vertices={crest?.GetComponent<MeshFilter>()?.sharedMesh?.vertexCount}|material={crest?.sharedMaterial?.name}|file={file}");
        });
        return true;
    }

    private static double nextCreaturePhoto;
    private static double nextLockCheck;
    static partial void CreatureOpening(BattlePlayerProduction player,ref bool handled)
    {
        if(!creatureActive || creatureBodies.Count==0)return;
        double now=Time.realtimeSinceStartupAsDouble;
        if(creatureStart==0){
            creatureStart=now;
            foreach(var pair in creatureBodies){
                var body=pair.Value; var u=body.RpgUnit;
                Notice("creature.main",$"char={pair.Key}|unit={u.GetInstanceID()}|body={body.GetInstanceID()}|hp={u.GetNowHp()}|model={u.GetModelObject()?.name}|position={CreaturePosition(body.transform.position)}|ai={body.BattleEnemyAiControl.Enabled}");
            }
        }
        bool grouped=customRun && sentinelIDs.Length>1;
        if(!groupScreen && now-creatureStart>.6 && now>=nextCreaturePhoto && Camera.main!=null){
            nextCreaturePhoto=now+.2;
            var visible=new List<uint>();
            var pending=new List<Action<string>>();
            foreach(var pair in creatureBodies)
                if(ObserveVisibleBody(pair.Key,pair.Value,pending))visible.Add(pair.Key);
            groupScreen=visible.Count==(customRun?sentinelIDs.Length:1);
            if(pending.Count>0 || groupScreen){
                string file=!customRun?"Штатный бой.png":!HasSource?"Янтарный дозорный в бою.png":
                    !grouped?"Противник в бою.png":groupScreen?"Противники вместе в бою.png":
                    $"Противники {string.Join("-",visible)} в бою.png";
                // Unity keeps only the last capture request in a frame. All visible units share this frame.
                ScreenCapture.CaptureScreenshot(Path.Combine(folder,file));
                foreach(var record in pending)record(file);
                if(grouped && groupScreen)Notice("creature.group-screen",$"ids={string.Join(",",visible)}|file={file}");
            }
        }
        BattleEnemyProduction? alive=null, waitingForHit=null;
        foreach(var pair in creatureBodies){
            var body=pair.Value;
            if(body==null || body.RpgUnit?.GetNowHp()==0)continue;
            alive??=body;
            if(!attackersWithHits.Contains(pair.Key)){waitingForHit=body;break;}
        }
        var preferred=waitingForHit??alive??stockCreature;
        if(customRun && preferred!=null && preferred.RpgUnit?.GetNowHp()>0){
            target=preferred;
            // Match the player's lock-on to the enemy the test controller is approaching.
            if(grouped && waitingForHit==null && now>=nextLockCheck && arena?.GetBattleTargetSystem!=null &&
                arena.BattleTargetSystemtoTargetRpgUnit?.Pointer!=target.RpgUnit.Pointer){
                arena.GetBattleTargetSystem.SetTarget(target.RpgUnit);
                nextLockCheck=now+1;
                if(firstCreatureEvents.Add("driver-target:"+target.RpgUnit.GetInstanceID()))
                    Notice("creature.driver-target",$"unit={target.RpgUnit.GetInstanceID()}|char={CreatureID(target.RpgUnit)}|lock={CreatureID(arena.BattleTargetSystemtoTargetRpgUnit)}");
            }
        }
        if(waitingForHit!=null && now-creatureStart<(grouped?24:6)){
            var dir=Vector3.ProjectOnPlane(waitingForHit.transform.position-player.transform.position,Vector3.up);
            if(Camera.main!=null && dir.sqrMagnitude>2.25f){
                var ahead=Vector3.ProjectOnPlane(Camera.main.transform.forward,Vector3.up).normalized;
                Packet(Vector3.Dot(dir.normalized,Vector3.Cross(Vector3.up,ahead)),Vector3.Dot(dir.normalized,ahead));
            }else Packet();
            handled=true;
        }
    }

    private static void CreatureBalance(string when)
    {
        var members=new List<string>();
        foreach(var row in DbPlayerCore.GetPartySave().PartyCharacter)
            if(row!=null && row.ID!=0)members.Add($"{row.ID}:{row.Exp}");
        foreach(var id in monitoredItems)
            Notice("creature.inventory",$"when={when}|item={id}|stock={DbPlayerCore.GetHaveItemStock(id)}");
        Notice("creature.balance",$"when={when}|money={DbPlayerCore.GetPartyMoney()}|coins={DbPlayerCore.GetPartyDiscCoin()}|exp={string.Join(",",members)}|item={DropItem}|stock={DbPlayerCore.GetHaveItemStock(DropItem)}|itemName={DbItemAccessor.GetDataName(DbDataManager.SearchItem(DropItem))}|herb={DbPlayerCore.GetHaveItemStock(Herb)}|herbName={DbItemAccessor.GetDataName(DbDataManager.SearchItem(Herb))}");
    }
    static partial void CreatureResultUI()
    {
        double now=Time.realtimeSinceStartupAsDouble;
        if(!creatureActive || !sawVictory || rewardUiCaptured || now<rewardUiProbe)return;
        rewardUiProbe=now+.2;
        string drop=DbItemAccessor.GetDataName(DbDataManager.SearchItem(DropItem));
        string herb=DbItemAccessor.GetDataName(DbDataManager.SearchItem(Herb));
        var matches=new List<string>();
        foreach(var label in UnityEngine.Object.FindObjectsOfType<TMPro.TextMeshProUGUI>()){
            if(!label.isActiveAndEnabled || label.alpha<.5f || string.IsNullOrWhiteSpace(label.text))continue;
            string value=label.text;
            if(value.Contains("Победа",StringComparison.OrdinalIgnoreCase) || value.Contains("опыт",StringComparison.OrdinalIgnoreCase) ||
               value.Contains("Victory",StringComparison.OrdinalIgnoreCase) || value.Contains("EXP",StringComparison.OrdinalIgnoreCase) ||
               (!string.IsNullOrEmpty(drop) && value.Contains(drop,StringComparison.OrdinalIgnoreCase)) ||
               (!string.IsNullOrEmpty(herb) && value.Contains(herb,StringComparison.OrdinalIgnoreCase)))matches.Add(value);
        }
        if(matches.Count==0)return;
        string file="Итоги боя.png";
        ScreenCapture.CaptureScreenshot(Path.Combine(folder,file));rewardUiCaptured=true;
        Notice("creature.result-ui",$"file={file}|labels={string.Join(" / ",matches)}");
    }
    private static void CreatureReward(string when)
    {
        var items=new List<string>();
        uint count=RpgCore.GetBattleResultDropItemCount();
        for(uint i=0;i<count;i++){
            var drop=RpgCore.GetBattleResultDropItem(i);
            if(drop!=null)items.Add($"{drop.DatabaseItemID}:{drop.Stock}");
        }
        Notice("creature.result",$"when={when}|totalExp={RpgCore.GetBattleResultTotalExp()}|totalMoney={RpgCore.GetBattleResultTotalMoney()}|items={string.Join(",",items)}");
    }
    private static void CreaturePreWin(){CreatureBalance("win-entry");CreatureReward("win-entry");}
    private static void CreaturePostWin(){CreatureReward("win-exit");CreatureBalance("win-exit");}
    private static void CreaturePayoutStart(){CreatureReward("payout-entry");CreatureBalance("payout-entry");}
    private static void CreaturePayoutEnd(){CreatureReward("payout-exit");CreatureBalance("payout-exit");}
    static partial void CreatureWorld()
    {
        if(!creatureActive)return;
        CreatureBalance("world");
        Notice("creature.win",$"part={DbPlayerCore.GetNowGamePartID()}|victory={sawVictory}|enemies={RpgCore.GetRpgUnitBattleEnemyListCount()}");
    }
    static partial void CreatureColdWorld(ref bool handled)
    {
        if(Environment.GetEnvironmentVariable("SVS_AUDIT_CREATURE")!="reload")return;
        Capture("loaded",false);
        CreatureBalance("reload");
        Notice("creature.reloaded",$"part={DbPlayerCore.GetNowGamePartID()}|slot={Path.GetFileName(readPath)}|quest1170={DbPlayerCore.IsQuestAchieve(1170)}");
        // The title/world-only run has no field, motion trace or controller to snapshot.
        // Leave the field route unstarted so its original cleanup only closes the save observers.
        coldRaw=true;
        handled=true;
        Finish(null);
    }
}

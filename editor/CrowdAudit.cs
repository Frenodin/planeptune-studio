using System;
using System.IO;
using System.Collections;
using System.Collections.Generic;
using HarmonyLib;
using UnityEngine;
using Il2CppInterop.Runtime.InteropTypes.Arrays;

// Only the isolated route requests this variant. Never edit the game's master table.
public sealed partial class DialogueAudit {
    // Opt-in stand-only measurement. Keep custom encounters and the normal six slots intact.
    static readonly int loadSize=int.TryParse(Environment.GetEnvironmentVariable("SVS_AUDIT_LOAD_SIZE"),out var size)
        && size is 1 or 6 or 12 or 30 ? size : 0;
    static bool loadTrial=>loadSize>0 && placementMap==102001 && placementBattle==1011 &&
        placementLocator==1 && rbTeam.Length==0 && customCenter==null && placementRun;
    static void LoadTrialSet(DbBattleSet set){
        var db=DbDataManager.SearchBattle(placementBattle);
        var dog=DbDataManager.SearchCharaEnemy(DogooID,false);
        if(db.EnemyTable.Pointer==set.EnemyTable.Pointer || db.EnemyTable.Enemy.Length!=6 ||
           db.EnemyTable.Enemy[0].EnemyID!=4101 || dog.level_!=1 || dog.Param.hp_!=288)
            throw new InvalidDataException("Load trial source mismatch");
        var slots=new Il2CppReferenceArray<DbBattleEnemy>(Math.Max(6,loadSize));
        for(int i=0;i<slots.Length;i++){
            int cols=Math.Min(loadSize,6);
            slots[i]=i>=loadSize?new DbBattleEnemy():new DbBattleEnemy{
                enemy_id_=DogooID,pin_point_=0,position_x_=(i%cols-(cols-1)*.5f)*1.6f,
                position_z_=1f+i/cols*1.45f};
        }
        set.EnemyTable.enemy_=slots;
        set.enemy_pop_count_=(uint)loadSize;
        Notice("load.plan",$"stock=6|group={loadSize}|id={DogooID}|hp={dog.Param.hp_}|level={dog.level_}");
    }
    static void MeasureLoad(){
        if(sampleFrame==Time.frameCount)return;
        sampleFrame=Time.frameCount;
        Packet();
        double now=Time.realtimeSinceStartupAsDouble;
        if(began==0){
            if(crowdBodies.Count<loadSize && now-arenaSince<6)return;
            began=now;
        }
        // Exclude the setup and screenshot frames from the short live sample.
        if(lastFrame>0)frames.Add((now-lastFrame)*1000);
        lastFrame=now;
        if(shots==0 && frames.Count>=60){
            int ready=0,visible=0,alive=0;
            foreach(var pair in crowdBodies){
                var b=pair.Value;
                if(!b || b.RpgUnit==null)continue;
                var unit=b.RpgUnit;
                var model=unit.GetModelObject();
                if(!model)continue;
                bool mesh=false,seen=false;
                foreach(var renderer in model!.GetComponentsInChildren<Renderer>(true)){
                    if(!renderer.enabled || renderer.forceRenderingOff || !renderer.gameObject.activeInHierarchy)continue;
                    if(!renderer.TryCast<SkinnedMeshRenderer>() && !renderer.TryCast<MeshRenderer>())continue;
                    mesh=true;seen|=renderer.isVisible;
                }
                if(mesh)ready++;
                if(seen)visible++;
                if(unit.GetNowHp()>0)alive++;
                Notice("load.actor",$"unit={pair.Key}|body={b.GetInstanceID()}|root={model.GetInstanceID()}|mesh={mesh}|visible={seen}|position={CreaturePosition(b.transform.position)}");
            }
            Notice("load.sample",$"count={crowdBodies.Count}|ready={ready}|visible={visible}|alive={alive}|frames={frames.Count}");
            File.WriteAllLines(Path.Combine(folder,"frames-ms.txt"),frames.ConvertAll(x=>x.ToString("F4",C)));
            ScreenCapture.CaptureScreenshot(Path.Combine(folder,"formation.png"));
            shots=1;return;
        }
        if(shots==1 && File.Exists(Path.Combine(folder,"formation.png"))){
            Notice("load.end",loadSize.ToString());Finish(null);
        }else if(now-began>15)throw new TimeoutException("Load trial");
    }
    const uint crowdBase=7831;
    static bool crowdTest=>loadTrial || Environment.GetEnvironmentVariable("SVS_AUDIT_CROWD")=="noire30"
        && rbTeam.Length==1 && rbTeam[0]==2 && placementMap==102001 && placementBattle==1011;
    static readonly Dictionary<int,BattleEnemyProduction> crowdBodies=new();
    static Action<RpgUnit>? visitSkin;
    static bool inVisit;
    static double began,lastFrame,nextHealth;
    static int sampleFrame=-1,shots;
    static readonly List<double> frames=new();
    static readonly Dictionary<int,Vector3> starts=new();
    static readonly HashSet<int> moved=new();
    static void CrowdPrepare(){
        foreach(var id in (uint[])DbPlayerCore.GetPartySave().FormationSave.BattleMember)
            if(id!=0 && id!=2)DbPlayerCore.OutBattleMember(id);
        if(DbPlayerCore.GetBattleMemberID(0)!=2 || DbPlayerCore.GetBattleMemberID(1)!=0 || DbPlayerCore.GetBattleMemberID(2)!=0)
            throw new InvalidOperationException("Noire must be the sole fighter");
        var skins=AccessTools.TypeByName("Planeptune.Characters.HeroSkins");
        var forms=(IDictionary)AccessTools.Field(skins,"forms").GetValue(null)!;
        for(uint i=0;i<4;i++){
            var row=DbDataManager.SearchCharaEnemy(crowdBase+i,false);
            if(row==null || row.BaseModelNum!=100)throw new InvalidOperationException("Neptune enemy "+i);
            if(i>0)forms[(crowdBase+i,false)]=forms[(15u+i,false)]??throw new InvalidOperationException("Missing RB"+i);
        }
        var visit=AccessTools.Method(skins,"Visit");
        new Harmony("studio.test.noire30").Patch(visit,prefix:new HarmonyMethod(typeof(DialogueAudit),nameof(VisitCrowd)));
        visitSkin=visit.CreateDelegate<Action<RpgUnit>>();
        new Harmony("studio.test.noire30.load").Patch(AccessTools.Method(typeof(BattleLinkData),"EnemyLoadStart"),
            postfix:new HarmonyMethod(typeof(DialogueAudit),nameof(LoadCrowd)));
        Notice("crowd.ready","hero=2|variants=4");
    }
    // Visit once inside the live-set pass so mounts stay alive between frames.
    static int visitFrame=-1;
    static void VisitCrowd(){
        if(inVisit || !BattleMain.Exists || visitFrame==Time.frameCount || visitSkin==null)return;
        visitFrame=Time.frameCount;
        inVisit=true;
        try{
            foreach(var body in crowdBodies.Values)if(body && body.RpgUnit!=null && CreatureID(body.RpgUnit)!=crowdBase)
                visitSkin(body.RpgUnit);
        }finally{inVisit=false;}
    }
    static void CrowdSet(DbBattleSet set){
        if(loadTrial){LoadTrialSet(set);return;}
        var db=DbDataManager.SearchBattle(placementBattle);
        if(db.EnemyTable.Pointer==set.EnemyTable.Pointer || db.EnemyTable.Enemy.Length!=6 ||
           db.EnemyTable.Enemy[0].EnemyID!=4101 || set.EnemyPopCount!=5)
            throw new InvalidDataException("Unexpected source or unbound group");
        for(int i=0;i<4;i++)if(set.EnemyTable.Enemy[i+1].EnemyID!=crowdBase+i)throw new InvalidDataException("Missing clone "+i);
        var slots=new Il2CppReferenceArray<DbBattleEnemy>(30);
        for(int i=0;i<slots.Length;i++){
            var row=i/6;var col=i%6;
            slots[i]=new DbBattleEnemy{enemy_id_=crowdBase+(uint)(i%4),pin_point_=0,
                position_x_=(col-2.5f)*1.62f,position_z_=-1f+row*1.52f};
        }
        set.EnemyTable.enemy_=slots;
        set.enemy_pop_count_=(uint)slots.Length;
        Notice("crowd.slots",$"stock={db.EnemyTable.Enemy.Length}|count={set.EnemyTable.Enemy.Length}");
    }
    static readonly Dictionary<int,Vector3> crowdPositions=new();
    static void PlaceCrowd(RpgUnit u,BattleEnemyProduction body){
        if(!crowdPositions.TryGetValue(u.GetInstanceID(),out var target))return;
        body.transform.position=target;
        var model=u.GetModelObject();
        if(model && model!.transform!=body.transform && !model.transform.IsChildOf(body.transform))
            model.transform.position=target;
    }
    static void LoadCrowd(BattleLinkData __instance,bool __result){
        var link=__instance;
        var set=link.GetDbBattleSet();
        int count=loadTrial?loadSize:30;
        if(set?.BattleID!=placementBattle || set.EnemyPopCount!=count)return;
        var list=link.unit_enemy_list_;
        Notice("crowd.loader",$"success={__result}|rows={list.Count}|count={link.GetEnemyIndexCount()}");
        if(list.Count!=6)return;
        var first=list[0];
        for(uint i=6;i<count;i++){
            var entry=set.EnemyTable.Enemy[(int)i];
            var data=DbDataManager.SearchCharaEnemy(entry.EnemyID,false);
            var position=new Vector3(entry.PositionX,0,entry.PositionZ);
            var world=link.GetLocalToWorldPosition(position);
            var add=link.EnemyLoadOne(data,world,new Vector3(0,first.rotation_degree_y_,0),i,false);
            if(add==null || add.GetRpgUnit()==null)throw new InvalidOperationException("Failed enemy "+i);
            crowdPositions[add.GetRpgUnit().GetInstanceID()]=world;
            add.world_position_=world;add.local_position_=position;
            add.rotation_degree_y_=first.rotation_degree_y_;
            add.enemy_set_index_=first.enemy_set_index_;
            add.pin_number_=0;
            if(list.Count==i)list.Add(add);
            if(list.Count!=i+1 || list[(int)i].Pointer!=add.Pointer)throw new InvalidOperationException("Invalid enemy list");
        }
        Notice("crowd.loaded",$"rows={list.Count}|count={link.GetEnemyIndexCount()}");
    }
    static void CrowdFight(){
        if(sampleFrame==Time.frameCount)return;
        sampleFrame=Time.frameCount;
        double now=Time.realtimeSinceStartupAsDouble;
        var player=arena!.MainPlayerProduction;
        if(player==null || player.RpgUnit==null)return;
        if(CreatureID(player.RpgUnit)!=2)throw new InvalidOperationException("Expected Noire");
        if(began==0){
            if(crowdBodies.Count<30 && now-arenaSince<8)return;
            if(crowdBodies.Count!=30)throw new InvalidOperationException("Expected 30 actors, got "+crowdBodies.Count);
            began=now;
            Notice("crowd.main",$"bodies={crowdBodies.Count}|hp={player.RpgUnit.GetNowHp()}|rss={Environment.WorkingSet}");
        }
        double t=now-began;
        if(lastFrame>0)frames.Add((now-lastFrame)*1000);
        lastFrame=now;
        if(t>=nextHealth){
            int alive=0,ai=0,shown=0,stock=0,linked=0,hp=0;
            foreach(var pair in crowdBodies){
                var b=pair.Value;
                if(!b || b.RpgUnit==null)continue;
                var u=b.RpgUnit;
                var id=CreatureID(u);
                if(u.GetNowHp()>0)alive++;
                hp+=(int)u.GetNowHp();
                if(b.BattleEnemyAiControl!=null && b.BattleEnemyAiControl.Enabled)ai++;
                var p=b.transform.position;
                if(!starts.TryGetValue(pair.Key,out var start))starts.Add(pair.Key,p);
                else if((p-start).sqrMagnitude>.04f)moved.Add(pair.Key);
                var model=u.GetModelObject();
                if(!model)continue;
                var visual=model!.transform.Find("Studio.Visual");
                string mesh="";
                bool visible=false;
                if(id==crowdBase){
                    foreach(var r in model.GetComponentsInChildren<SkinnedMeshRenderer>(true))
                        if(r.enabled && !r.forceRenderingOff && r.gameObject.activeInHierarchy){
                            mesh=r.sharedMesh?.name??"";visible|=r.isVisible;
                        }
                    if(mesh!="")stock++;
                }else if(visual && visual!.gameObject.activeInHierarchy){
                    var skin=visual.GetComponentInChildren<SkinnedMeshRenderer>();
                    if(skin!=null && skin.enabled && !skin.forceRenderingOff){
                        mesh=skin.sharedMesh.name;visible=skin.isVisible;
                        if(mesh.StartsWith("rb_",StringComparison.Ordinal))linked++;
                    }
                }
                if(visible)shown++;
                if(nextHealth==0 || nextHealth==1)
                    Notice("crowd.actor",$"sample={nextHealth}|id={id}|unit={pair.Key}|body={b.GetInstanceID()}|root={model.GetInstanceID()}|mesh={mesh}|visible={visible}|position={CreaturePosition(p)}");
            }
            Notice("crowd.sample",string.Create(C,$"t={t:F3}|alive={alive}|ai={ai}|inView={shown}|stock={stock}|linked={linked}|moved={moved.Count}|hp={hp}|noire={player.RpgUnit.GetNowHp()}|rss={Environment.WorkingSet}|frame={frames.Count}"));
            nextHealth+=1;
        }
        if(shots==0 && t>=.1 || shots==1 && t>=2.6){
            ScreenCapture.CaptureScreenshot(Path.Combine(folder,shots==0?"formation.png":"fight.png"));
            Notice("crowd.shot",frames.Count.ToString());shots++;
        }
        if(t>=10 || player.RpgUnit.GetNowHp()==0){
            Packet();
            File.WriteAllLines(Path.Combine(folder,"frames-ms.txt"),frames.ConvertAll(x=>x.ToString("F4",C)));
            Notice("crowd.end",string.Create(C,$"seconds={t:F3}|frames={frames.Count}|hp={player.RpgUnit.GetNowHp()}"));
            Finish(null);return;
        }
        BattleEnemyProduction? nearest=null;
        float range=float.MaxValue;
        foreach(var body in crowdBodies.Values){
            if(!body || body.RpgUnit==null || body.RpgUnit.GetNowHp()==0)continue;
            float sq=(body.transform.position-player.transform.position).sqrMagnitude;
            if(sq<range){range=sq;nearest=body;}
        }
        if(nearest==null || t<.6){Packet();return;}
        var aim=Vector3.ProjectOnPlane(nearest.transform.position-player.transform.position,Vector3.up);
        int pulse=(int)(t/.16);
        int face=pulse%2==0?(pulse%4==0?comboOne:comboTwo):0;
        if(aim.sqrMagnitude<1.2f || Camera.main==null){Packet(face:face);return;}
        var forward=Vector3.ProjectOnPlane(Camera.main.transform.forward,Vector3.up).normalized;
        Packet(Vector3.Dot(aim.normalized,Vector3.Cross(Vector3.up,forward)),Vector3.Dot(aim.normalized,forward),face:face);
    }
}

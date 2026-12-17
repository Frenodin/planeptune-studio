using System;
using System.IO;
using System.Collections.Generic;
using BepInEx;
using BepInEx.Unity.IL2CPP;
using HarmonyLib;
using UnityEngine;

namespace Planeptune.Maps;

[BepInProcess("neptunia-sisters-vs-sisters.exe")]
[BepInPlugin("local.svs.studio.transforms","Planeptune Studio · Map transforms","1.11.0")]
public sealed partial class StudioMapTransforms : BasePlugin
{
    private static readonly Dictionary<uint,MapFile> maps=new();
    private static Action<string> warn = _=>{};
    public override void Load() {
        warn=s=>Log.LogWarning(s);
        string dir=Path.Combine(Path.GetDirectoryName(typeof(StudioMapTransforms).Assembly.Location)!,"Maps");
        if(!Directory.Exists(dir))return;
        foreach(var file in Directory.GetFiles(dir,"*.json")) {
            try {
                var m=MapFile.Read(File.ReadAllText(file));
                if(Path.GetFileNameWithoutExtension(file)!=m.map.ToString())throw new FormatException(file);
                maps.Add(m.map,m);
            } catch(Exception e){warn(e.Message);}
        }
        if(maps.Count==0)return;
        var hooks=new Harmony("local.svs.studio.transforms");
        HarmonyMethod Patch(string name)=>new HarmonyMethod(typeof(StudioMapTransforms),name);
        var active=new List<MapFile>(maps.Values);
        if(active.Exists(m=>m.regions.Length!=0)){
            hooks.Patch(AccessTools.DeclaredMethod(typeof(DungeonMain),"Update"),postfix:Patch(nameof(UpdateAreas)));
        }
        if(active.Exists(m=>m.environment!=null)){
            hooks.Patch(AccessTools.DeclaredMethod(typeof(MapPlay),"DelegateProgressSetup"),prefix:Patch(nameof(RestoreAtmosphere)));
            hooks.Patch(AccessTools.DeclaredMethod(typeof(MapPlay),"DelegateProgressUnitStart"),postfix:Patch(nameof(LightMap)));
        }
        if(active.Exists(m=>m.routes.Length!=0)){
            hooks.Patch(AccessTools.DeclaredMethod(typeof(MapUnitTypeEnemyComponent),"Setup"),postfix:Patch(nameof(Patrol)));
        }
        if(active.Exists(m=>m.links.Length!=0))
            hooks.Patch(AccessTools.DeclaredMethod(typeof(RpgCore),"SetupMapLocatorPoint"),prefix:Patch(nameof(ApplyLinks)));
        if(active.Exists(m=>m.volumes.Length!=0)){
            hooks.Patch(AccessTools.DeclaredMethod(typeof(MapLocatorCollider),"CreateColliderGameObject"),postfix:Patch(nameof(TriggerBounds)));
        }
        if(active.Exists(m=>m.treasures.Length!=0)){
            hooks.Patch(AccessTools.DeclaredMethod(typeof(RpgCore),"GetTreasureSetData"),postfix:Patch(nameof(ChestContents)));
            hooks.Patch(AccessTools.DeclaredMethod(typeof(RpgPoint),"GetTreasureSetData"),postfix:Patch(nameof(PointContents)));
        }
        if(active.Exists(m=>Array.Exists(m.changes,c=>c.kind=="npc"))){
            hooks.Patch(AccessTools.DeclaredMethod(typeof(RpgCore),"SetupMapLocatorPoint"),prefix:Patch(nameof(PrepareNpcs)));
            hooks.Patch(AccessTools.DeclaredMethod(typeof(RpgCore),"GetNpcLayoutData"),prefix:Patch(nameof(NpcLayout)));
        }
        hooks.Patch(AccessTools.DeclaredMethod(typeof(MapLocatorRuntime),"Setup"),prefix:Patch(nameof(Locate)));
        hooks.Patch(AccessTools.DeclaredMethod(typeof(MapPlay),"DelegateProgressUnitStart"),prefix:Patch(nameof(Scene)));
        hooks.Patch(AccessTools.DeclaredMethod(typeof(BattleLinkData),"Setup"),prefix:Patch(nameof(Center)));
        hooks.Patch(AccessTools.DeclaredMethod(typeof(BattleLinkData),"EnemyLoadOne"),
            prefix:Patch(nameof(Spawn)),postfix:Patch(nameof(Loaded)));
        hooks.Patch(AccessTools.DeclaredMethod(typeof(BattleLinkData),"UnitEnemyPositionSetup"),postfix:Patch(nameof(Placed)));
        hooks.Patch(AccessTools.DeclaredMethod(typeof(BattleMain),"BattleStart"),prefix:Patch(nameof(BindFormation)));
        hooks.Patch(AccessTools.DeclaredMethod(typeof(BattleEnemyAiActivity),"AIInit"),prefix:Patch(nameof(InitializeBody)));
        hooks.Patch(AccessTools.DeclaredMethod(typeof(BattleCharacterProduction),"GamePlayStart"),postfix:Patch(nameof(StartBody)));
        hooks.Patch(AccessTools.DeclaredMethod(typeof(BattleLinkData),"EnemyReleaseAll"),prefix:Patch(nameof(Release)));
    }

    private static Vector3 V(float[] a)=>new(a[0],a[1],a[2]);
    private static Vector3 Apply(Pose p,Vector3 position) =>
        V(p.pivot)+V(p.offset)+Quaternion.Euler(V(p.angles))*Vector3.Scale(position-V(p.pivot),V(p.scale));
    private static Quaternion Rotation(Change c) {
        var q=Quaternion.identity;
        foreach(var p in c.parents)q=Quaternion.Euler(V(p.angles))*q;
        return Quaternion.Euler(V(c.angles))*q;
    }
    private static Vector3 Scale(Change c) {
        var s=V(c.scale);
        foreach(var p in c.parents)s=Vector3.Scale(s,V(p.scale));
        return s;
    }
    private static uint Current()=>RpgCore.GetDungeonDatabase()?.IdNumber??0;

    // Resolve the precise collider field, since exits, ladders and doors
    // can have several overlapping interaction and blocking volumes.
    private static MapLocatorCollider? SourceCollider(MapLocator.LocatorType locator,VolumeSet v){
        int i=v.option;
        switch(v.subtype+"/"+v.field){
            case "skit_event/collider_start_":return locator.type_skit_event_[i].collider_start_;
            case "in/collider_out_":return locator.type_in_[i].collider_out_;
            case "in/collider_blockade_":return locator.type_in_[i].collider_blockade_;
            case "npc/collider_interact_":return locator.type_npc_[i].collider_interact_;
            case "treasure/collider_interact_":return locator.type_treasure_[i].collider_interact_;
            case "order/collider_interact_":return locator.type_order_[i].collider_interact_;
            case "door/collider_interact_":return locator.type_door_[i].collider_interact_;
            case "warp/collider_interact_":return locator.type_warp_[i].collider_interact_;
            case "switch/collider_interact_":return locator.type_switch_[i].collider_interact_;
            case "destroy_object/collider_interact_":return locator.type_destroy_object_[i].collider_interact_;
            case "safe_area/collider_interact_":return locator.type_safe_area_[i].collider_interact_;
            case "ladder/collider_activation_":return locator.type_ladder_[i].collider_activation_;
            case "ladder/collider_up_":return locator.type_ladder_[i].collider_up_;
            case "ladder/collider_down_":return locator.type_ladder_[i].collider_down_;
            case "sensor/collider_sensor_":return locator.type_sensor_[i].collider_sensor_;
            case "barricade/collider_wall_":return locator.type_barricade_[i].collider_wall_;
            default:return null;
        }
    }
    private static void TriggerBounds(MapLocatorCollider __instance,GameObject __0,MapLocator.LocatorType __1,MapColliderComponent __result){
        if(__result==null || __0==null || __1==null || !maps.TryGetValue(Current(),out var map))return;
        foreach(var v in map.volumes){
            if(v.solid==__instance.is_trigger_ || v.locator!=__1.number_ || v.locatorName!=__1.name_ || v.locatorType!=(int)__1.locator_type_id_ || v.shape!=(int)__instance.type_)continue;
            try {
                if(SourceCollider(__1,v)?.Pointer!=__instance.Pointer)continue;
                var go=__result.collider_game_object_;
                if(go==null)return;
                var box=go.GetComponent<BoxCollider>();
                var sphere=go.GetComponent<SphereCollider>();
                var capsule=go.GetComponent<CapsuleCollider>();
                // Additional shapes belong to the same object, so the existing
                // action, activation state and collision layer are shared.
                var transform=go.transform;
                var origin=box!=null?box.center:sphere!=null?sphere.center:capsule!=null?capsule.center:Vector3.zero;
                for(int n=0;n<v.bounds.Length;n++){
                    var b=v.bounds[n];
                    var delta=__0.transform.TransformVector(V(b.center)-__instance.center_position_);
                    var center=origin+transform.InverseTransformVector(delta);
                    if(v.shape==1 && box!=null && box.isTrigger==!v.solid){
                        var part=n==0?box:go.AddComponent<BoxCollider>();
                        part.isTrigger=!v.solid;part.center=center;part.size=V(b.size);
                        if(v.passable)part.enabled=false;
                        else if(n>0)part.enabled=box.enabled;
                    }else if(v.shape==2 && sphere!=null && sphere.isTrigger){
                        var part=n==0?sphere:go.AddComponent<SphereCollider>();
                        part.isTrigger=true;part.center=center;part.radius=b.radius;
                    }else if(v.shape==2 && capsule!=null && capsule.isTrigger){
                        var part=n==0?capsule:go.AddComponent<CapsuleCollider>();
                        part.isTrigger=true;part.center=center;part.direction=capsule.direction;
                        part.radius=b.radius;part.height=__instance.height_;
                    }else{warn("Unsupported trigger "+v.locatorName);return;}
                }
            }catch(Exception e){warn("Trigger "+v.locatorName+" "+e.Message);}
        }
    }

    // Each fixed chest creates its own reward set. Replace the arrays on the
    // set only, keeping the database, randomized rewards and open flags intact.
    private static void PointContents(RpgPoint __instance,ref DbTreasureSet __result){
        if(__instance!=null && __instance.IsCategoryTreasure())ChestContents(__instance.GetNumber(),ref __result);
    }
    private static void ChestContents(uint __0,ref DbTreasureSet __result){
        if(__result==null || !maps.TryGetValue(Current(),out var map))return;
        foreach(var chest in map.treasures){
            if(chest.id!=__result.treasure_id_ || chest.locator!=__0)continue;
            var ids=new uint[3];
            var counts=new uint[3];
            for(int i=0;i<chest.items.Length;i++){
                ids[i]=chest.items[i].id;
                counts[i]=chest.items[i].count;
            }
            __result=new DbTreasureSet {treasure_id_=chest.id,item_id_=ids,item_stock_=counts,
                item_count_=(uint)chest.items.Length,money_=chest.money,disc_coin_=chest.coins};
            return;
        }
    }

    // NPCs are map points. Register a separate locator before the game creates
    // those points and let its standard quest checks choose the active layout.
    private static readonly Dictionary<uint,Change> npcSources=new();
    private static uint npcMap;
    private static void PrepareNpcs(MapLocatorLoader __0) {
        npcSources.Clear();
        npcMap=Current();
        if(__0==null || !maps.TryGetValue(npcMap,out var map))return;
        var list=__0.GetTypeList(LocatorTitle.TypeId.NPC);
        if(list==null)return;
        foreach(var c in map.changes){
            if(c.kind!="npc" || c.action!="add")continue;
            var name="MapLocator_NPC_"+c.id;
            var existing=__0.FindTypeTypeNumber(LocatorTitle.TypeId.NPC,(int)c.id);
            if(existing!=null){
                if(existing.name_==name)npcSources[c.id]=c;
                continue;
            }
            var source=__0.FindTypeTypeNumber(LocatorTitle.TypeId.NPC,c.locator);
            if(source==null || source.name_!=c.locatorName){warn("Missing NPC template "+c.key);continue;}
            var clone=source.CreateCopy();
            if(clone==null || clone.Pointer==source.Pointer){warn("Cannot copy NPC "+c.key);continue;}
            var q=c.baseRotation;
            clone.number_=(int)c.id;
            clone.name_=name;
            clone.runtime_rpg_point_=null;
            clone.position_=V(c.position);
            clone.quaternion_=Rotation(c)*new Quaternion(q[0],q[1],q[2],q[3]);
            clone.scale_=Vector3.Scale(V(c.baseScale),Scale(c));
            list.Add(clone);
            npcSources[c.id]=c;
        }
        foreach(var c in map.changes){
            if(c.kind!="npc" || c.action!="remove")continue;
            for(int i=list.Count-1;i>=0;i--)
                if(list[i].number_==c.locator && list[i].name_==c.locatorName)list.RemoveAt(i);
        }
    }
    private static bool NpcLayout(uint __0,ref DbNpcLayout __result) {
        if(!npcSources.TryGetValue(__0,out var copy) || npcMap!=Current())return true;
        var source=RpgCore.GetNpcLayoutData((uint)copy.locator);
        __result=source!=null && Array.IndexOf(copy.layouts,source.IdNumber)>=0?
            new DbNpcLayout(source){locate_=__0}:null!;
        return false;
    }

    // Change the map's own locator instances. A field member is deliberately
    // resolved later by its battle slot, never by moving the entire symbol.
    private static void ApplyLinks(MapLocatorLoader __0) {
        if(__0==null || !maps.TryGetValue(Current(),out var map))return;
        foreach(var l in map.links) {
            var anchor=__0.FindTypeTypeNumber((LocatorTitle.TypeId)l.locatorType,l.locator);
            if(anchor==null || anchor.name_!=l.locatorName)continue;
            if(l.subtype=="door" && anchor.type_door_?.Count==1)
                anchor.type_door_[0].open_type_=(MapLocatorTypeDoorData.OpenType)l.mode;
            if(l.subtype=="warp" && anchor.type_warp_?.Count==1)
                anchor.type_warp_[0].destination_warp_locator_=l.destination;
            if(l.subtype=="in" && anchor.type_in_?.Count==1){
                var data=anchor.type_in_[0];
                data.out_type_=(MapLocatorTypeInData.OutType)l.mode;
                if(l.mode==0){
                    data.dungeon_id_=(uint)l.destination;
                    data.dungeon_in_point_=(uint)l.point;
                }
                if(l.mode==3)data.select_menu_group_id_=l.menu;
            }
        }
    }
    private static void Patrol(MapLocator.LocatorType __1, MapUnitTypeEnemyComponent __result){
        if(__1==null || __result==null || !maps.TryGetValue(Current(),out var map))return;
        foreach(var r in map.routes){
            if(r.subtype!="enemy" || r.locator!=__1.number_ || r.locatorName!=__1.name_)continue;
            if(r.speed>0)__result.move_speed_patrol=r.speed;
            if(r.maximum>0)__result.move_speed_chase_=r.maximum;
        }
    }
    private static void ApplyRoutes(MapLocatorLoader loader,MapFile map){
        foreach(var r in map.routes){
            var anchor=loader.FindTypeTypeNumber((LocatorTitle.TypeId)r.locatorType,r.locator);
            if(anchor==null || anchor.name_!=r.locatorName)continue;
            var routes=r.subtype=="enemy"?anchor.type_enemy_?[0].point_route_:anchor.type_npc_walker_?[0].point_route_;
            if(routes==null || routes.Count>1)continue;
            var path=new PointRoute{route_bit_mode_=(uint)r.flags,move_direction_=r.direction};
            foreach(var p in r.points)path.OneAdd(V(p));
            path.Finalize(Matrix4x4.TRS(anchor.position_,anchor.quaternion_,anchor.scale_));
            if(routes.Count==0)routes.Add(path);
            else routes[0]=path;
            if(r.subtype=="npc_walker"){
                var walker=anchor.type_npc_walker_[0];
                walker.speed_minimum_=r.speed;
                walker.speed_maximum_=r.maximum;
            }
        }
    }
    private static void Locate(MapPlay __0) {
        if(__0==null || !maps.TryGetValue(Current(),out var m))return;
        var loader=__0.locator_loader_;
        if(loader==null)return;
        ApplyLinks(loader);
        foreach(var c in m.changes) {
            if(c.kind!="locator" && c.kind!="resident")continue;
            var anchor=loader.FindTypeTypeNumber((LocatorTitle.TypeId)c.locatorType,c.locator);
            if(anchor==null || anchor.name_!=c.locatorName)continue;
            if(c.kind=="resident") {
                var npc=anchor.runtime_rpg_point_??RpgCore.SearchPointNpc((uint)c.locator);
                if(npc?.database_npc_layout_?.IdNumber!=c.layout)continue;
            }
            var q=c.baseRotation;
            anchor.position_=V(c.position);
            anchor.quaternion_=Rotation(c)*new Quaternion(q[0],q[1],q[2],q[3]);
            anchor.scale_=Vector3.Scale(V(c.baseScale),Scale(c));
        }
        ApplyRoutes(loader,m);
    }

    private static readonly Dictionary<int,Transform> placed=new();
    private static readonly Dictionary<string,GameObject> copies=new();
    private static readonly Dictionary<string,GameObject> propBodies=new();
    private static void ConfigureBody(Transform part,Change edit,Decoration settings){
        var mesh=part.GetComponent<MeshFilter>()?.sharedMesh;
        if(mesh==null)return;
        var bounds=mesh.bounds;
        var size=Vector3.Scale(bounds.size,V(settings.size));
        var box=part.gameObject.AddComponent<BoxCollider>();
        box.center=bounds.center;
        box.size=new Vector3(Math.Max(.001f,size.x),Math.Max(.001f,size.y),Math.Max(.001f,size.z));
        if(settings.mode!=2)return;
        // A multi-part decoration shares one body. Keep it under the scene
        // root, independent from the source mesh's parents and their scripts.
        if(!propBodies.TryGetValue(edit.key,out var group) || group==null){
            group=new GameObject("Studio body "+edit.key);
            group.transform.SetParent(part.root,false);
            group.transform.position=Apply(edit,V(edit.pivot));
            propBodies[edit.key]=group;
        }
        part.SetParent(group.transform,true);
        var body=group.GetComponent<Rigidbody>()??group.AddComponent<Rigidbody>();
        body.mass=settings.mass;
        body.useGravity=settings.gravity;
    }
    private static IntPtr lastScene;
    private static bool reparented;
    private static void Scene(MapPlay __instance) {
        if(!maps.TryGetValue(Current(),out var map))return;
        var scene=__instance.model_play_?.map_play_scene_;
        if(scene==null || scene.scene_root_game_object_==null)return;
        if(lastScene!=scene.Pointer){placed.Clear();copies.Clear();propBodies.Clear();lastScene=scene.Pointer;reparented=false;}
        if(reparented)return;
        Transform? Resolve(Target target) {
            if(target.path.Length==0)return null;
            Transform? tr=null;
            foreach(var root in scene.scene_root_game_object_) {
                if(root==null || root.name!=target.path[0].name)continue;
                if(tr!=null){tr=null;break;}
                tr=root.transform;
            }
            for(int i=1;i<target.path.Length && tr!=null;i++) {
                var part=target.path[i];
                var child=part.index>=0 && part.index<tr.childCount?tr.GetChild(part.index):null;
                if(child==null || child.name!=part.name) {
                    child=null;
                    for(int j=0;j<tr.childCount;j++) {
                        var candidate=tr.GetChild(j);
                        if(candidate.name!=part.name)continue;
                        if(child!=null){child=null;break;}
                        child=candidate;
                    }
                }
                tr=child;
            }
            return tr;
        }
        // Resolve every original sibling path before changing the first edge.
        var moves=new List<(Transform child,Transform parent)>();
        foreach(var edge in map.hierarchy){
            var child=Resolve(edge.child);
            var parent=Resolve(edge.parent);
            if(child==null || parent==null || child.parent==null){
                warn("Missing hierarchy target "+edge.child.id);
                return;
            }
            moves.Add((child,parent));
        }
        foreach(var edit in map.changes)foreach(var target in edit.targets) {
            var tr=Resolve(target);
            if(tr==null){warn("Missing scene object "+edit.key);continue;}
            int id=tr.GetInstanceID();
            if(edit.passable){
                var barrier=tr.GetComponent<MeshCollider>();
                if(barrier==null){warn("Missing MeshCollider "+edit.key);continue;}
                barrier.enabled=false;
            }
            if(edit.action=="remove"){
                var visual=tr.GetComponent<Renderer>();
                if(visual!=null)visual.enabled=false;
                continue;
            }
            if(edit.action=="add") {
                string key=edit.key+"/"+id;
                if(copies.TryGetValue(key,out var existing) && existing!=null)continue;
                // Only copy visual geometry. Never duplicate scripts or quest triggers.
                var src=tr.GetComponent<MeshFilter>();
                var renderer=tr.GetComponent<MeshRenderer>();
                if(src==null || renderer==null){warn("Missing static mesh "+key);continue;}
                var clone=new GameObject("Studio "+key){layer=tr.gameObject.layer};
                clone.transform.SetParent(tr.parent,false);
                clone.transform.localPosition=tr.localPosition;
                clone.transform.localRotation=tr.localRotation;
                clone.transform.localScale=tr.localScale;
                clone.AddComponent<MeshFilter>().sharedMesh=src.sharedMesh;
                clone.AddComponent<MeshRenderer>().sharedMaterials=renderer.sharedMaterials;
                copies[key]=clone;tr=clone.transform;id=tr.GetInstanceID();
            }
            if(placed.TryGetValue(id,out var old) && old==tr)continue;
            tr.position=Apply(edit,tr.position);
            tr.rotation=Rotation(edit)*tr.rotation;
            tr.localScale=Vector3.Scale(tr.localScale,Scale(edit));
            if(edit.physics!=null)ConfigureBody(tr,edit,edit.physics);
            placed[id]=tr;
        }
        foreach(var move in moves){
            if(move.child==move.parent || move.parent.IsChildOf(move.child)){
                warn("Hierarchy cycle "+move.child.name);
                continue;
            }
            move.child.SetParent(move.parent,true);
        }
        reparented=moves.Count!=0;
    }

    private static readonly Dictionary<IntPtr,uint[]> slots=new();
    private static void Center(ref DbBattleSet __0,ref Vector3 __1,MapLocatorTypeEnemyData __5) {
        if(__0==null || !maps.TryGetValue(Current(),out var map))return;
        foreach(var c in map.changes)
            if(c.kind=="battle" && c.battle==__0.BattleID)__1=V(c.position);
        var source=__0.EnemyTable?.Enemy;
        if(source==null || slots.ContainsKey(__0.Pointer))return;
        var ids=new uint[source.Length];
        for(int i=0;i<ids.Length;i++)ids[i]=source[i]?.EnemyID??0;
        uint anchor=Anchor(__0,__5,map);
        uint[]? plan;
        try { plan=map.Roster(map.map,__0.BattleID,anchor,__0.SelectIndex,ids); }
        catch(InvalidOperationException ex){warn(ex.Message);return;}
        if(plan==null)return;
        var rows=new DbBattleEnemy[plan.Length];
        var sourceSet=__0;
        var original=new uint[plan.Length];
        int count=0;
        for(int i=0;i<plan.Length;i++) {
            if(plan[i]==0)continue;
            original[count]=(uint)i;
            var add=Array.Find(map.changes,c=>c.action=="add" && c.slot==i &&
                ((c.kind=="stock" && c.battle==sourceSet.BattleID) ||
                 (c.kind=="field" && c.locator==anchor && c.variant==sourceSet.SelectIndex)));
            if(add==null)rows[count++]=source[i];
            else {
                var delta=V(add.position)-__1;
                rows[count++]=new DbBattleEnemy {enemy_id_=add.id,pin_point_=add.pin,
                    position_x_=delta.x,position_z_=delta.z};
            }
        }
        for(int i=count;i<rows.Length;i++)rows[i]=new DbBattleEnemy();
        __0=new DbBattleSet {
            battle_id=sourceSet.battle_id,dungeon_id_=sourceSet.dungeon_id_,locate_num_=sourceSet.locate_num_,
            bgm_num_=sourceSet.bgm_num_,sub_leader_pop_=sourceSet.sub_leader_pop_,trans_all_=sourceSet.trans_all_,
            menu_open_=sourceSet.menu_open_,lose_event_=sourceSet.lose_event_,battle_tutorial_=sourceSet.battle_tutorial_,
            select_index_=sourceSet.select_index_,enemy_table_=new DbBattleEnemyTable {enemy_=rows},enemy_pop_count_=(uint)count
        };
        slots[__0.Pointer]=original;
    }
    private static uint Anchor(DbBattleSet set,MapLocatorTypeEnemyData? data,MapFile map) {
        uint locator=set.LocateNum;
        // A dynamically selected field formation can lack a DbBattle ID.
        // Match it by the native locator data, never by character ID alone.
        if(locator==0 && data!=null) {
            var loader=MapManager.GetMapPlay()?.locator_loader_;
            foreach(var c in map.changes) {
                if(c.kind!="field")continue;
                var entry=loader?.FindTypeTypeNumber(LocatorTitle.TypeId.ENEMY,c.locator)?.type_enemy_;
                if(entry!=null && entry.Length>0 && entry[0]?.Pointer==data.Pointer) {
                    locator=(uint)c.locator;break;
                }
            }
        }
        return locator;
    }
    private static Change? Resolve(BattleLinkData link,uint index,uint id) {
        var set=link.db_battle_set_;
        if(set==null || !maps.TryGetValue(Current(),out var map))return null;
        var rows=set.EnemyTable?.Enemy;
        if(rows==null || index>=rows.Length || rows[(int)index]?.EnemyID!=id)return null;
        var pin=rows[(int)index].pin_point_;
        if(slots.TryGetValue(set.Pointer,out var original) && index<original.Length)index=original[index];
        return map.Enemy(map.map,set.BattleID,Anchor(set,link.locator_data_,map),set.SelectIndex,index,id,pin);
    }
    private static void Spawn(BattleLinkData __instance,DbChara __0,ref Vector3 __1,ref Vector3 __2,
                              uint __3,bool __4,out Change? __state) {
        __state=__4 || __0==null?null:Resolve(__instance,__3,__0.IdNumber);
        if(__state==null)return;
        __1=V(__state.position);
        __2=(Rotation(__state)*Quaternion.Euler(__2)).eulerAngles;
    }

    private sealed class Pending {
        public Change pose=null!;
        public Transform? model;
        public Vector3 originalScale;
        public float heading;
        public bool initialized,started;
    }
    private static readonly Dictionary<IntPtr,Pending> pending=new();
    private static void Loaded(BattleLinkData.UnitEnemy? __result,Change? __state,Vector3 __2) {
        if(__state==null || __result==null)return;
        pending[__result.Pointer]=new Pending {pose=__state,heading=__2.y};
        __result.rotation_degree_y_=__2.y;
    }
    private static void Placed(BattleLinkData __instance,BattleLinkData.UnitEnemy __0) {
        if(__0==null || !pending.TryGetValue(__0.Pointer,out var data))return;
        var p=V(data.pose.position);
        __0.world_position_=p;
        // Use the game's local basis, including its native angular convention.
        var origin=__instance.GetLocalToWorldPosition(Vector3.zero);
        Vector3 d=p-origin;
        float Axis(Vector3 axis)=>Vector3.Dot(d,__instance.GetLocalToWorldPosition(axis)-origin);
        __0.local_position_=new Vector3(Axis(Vector3.right),Axis(Vector3.up),Axis(Vector3.forward));
        __0.rotation_degree_y_=data.heading;
    }

    // Native formation setup can replace the spawn transform from a pin and
    // reset model scale. Bind the finished roster by runtime unit, not enemy ID.
    private static readonly Dictionary<IntPtr,Pending> bodies=new();
    private static void BindFormation(BattleLinkData __1) {
        bodies.Clear();
        if(__1==null || pending.Count==0)return;
        for(uint i=0;i<__1.GetEnemyIndexCount();i++) {
            var row=__1.GetEnemyIndexToUnitEnemy(i);
            if(row==null || !pending.TryGetValue(row.Pointer,out var data))continue;
            var unit=row.GetRpgUnit();
            if(unit!=null)bodies[unit.Pointer]=data;
        }
    }
    private static void InitializeBody(RpgUnit __0,BattleEnemyProduction __2) {
        if(__0==null || __2==null || !bodies.TryGetValue(__0.Pointer,out var data) || data.initialized)return;
        ApplyBody(__0,__2,data);
        data.initialized=true;
        if(data.started)bodies.Remove(__0.Pointer);
    }
    private static void StartBody(BattleCharacterProduction __instance) {
        if(bodies.Count==0)return;
        var unit=__instance.RpgUnit;
        if(unit==null || !bodies.TryGetValue(unit.Pointer,out var data) || data.started)return;
        // Finalize once before simulation. Never pin a moving enemy in place.
        ApplyBody(unit,__instance,data);
        data.started=true;
        if(data.initialized)bodies.Remove(unit.Pointer);
    }
    private static void ApplyBody(RpgUnit unit,BattleCharacterProduction body,Pending data) {
        var p=V(data.pose.position);
        var root=body.transform;
        root.position=p;
        var physics=body.Rigidbody;
        if(physics!=null && physics.transform==root)physics.position=p;
        var obj=unit.GetModelObject();
        if(obj==null)return;
        var t=obj.transform;
        if(data.model!=t) {
            data.originalScale=t.localScale;
            data.model=t;
        }
        t.localScale=Vector3.Scale(data.originalScale,Scale(data.pose));
    }
    private static void Release() {
        foreach(var data in pending.Values)
            if(data.model!=null)data.model.localScale=data.originalScale;
        bodies.Clear();pending.Clear();slots.Clear();
    }
}

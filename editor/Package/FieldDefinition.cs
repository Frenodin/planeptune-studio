using System;
using System.Collections.Generic;
using System.Text.Json;
using Svs.Extender;
using UnityEngine;

namespace Svs.Editor;

internal sealed class FieldDefinition
{
    private const float TriggerRadius = 1.6f;
    private readonly PackageContext owner;
    private readonly string resource;
    private DbBattle? battle;
    private DbLibBattle? library;
    private MapLocator.LocatorType? anchor;
    private RpgPoint? point;
    private MapLocatorTypeEnemyData? areaData;
    private Il2CppSystem.Collections.Generic.List<MapLocator.LocatorType>? anchors;
    private MapLocatorManagerEnemy? fieldManager;
    private MapLocatorRuntimeEnemy? symbol;
    private string? locatorFolder;
    private uint map, number, locator, bgm;
    private int partyLimit;
    internal int Limit(DbBattleSet set)=>Ready() && set.BattleID==number && set.DungeonID==map && set.LocateNum==locator?partyLimit:0;
    private uint storyQuest;
    private bool requireCompleted;
    private bool? fieldAvailable;
    private Vector3 center;
    private float radius;
    private readonly List<(uint id, float x, float z)> rows = new();
    private readonly Dictionary<uint,float> headings = new();
    private bool loaded, rejected, entered;
    private GameObject? marker;
    private Material? ink;
    private Mesh? ring;
    private bool markerUnavailable;

    internal FieldDefinition(PackageContext context, string key) { owner=context; resource=key; }

    private void ReadDefinition(string json)
    {
        using var doc = JsonDocument.Parse(json);
        var creatures = doc.RootElement.GetProperty("creatures");
        if(doc.RootElement.TryGetProperty("partyLimit",out var limit)){
            partyLimit=limit.GetInt32();
            if(partyLimit is <1 or >3)throw new FormatException("Party limit");
        }
        var first = creatures[0].GetProperty("spawn");
        map=first.GetProperty("map").GetUInt32(); number=first.GetProperty("battle").GetUInt32(); locator=first.GetProperty("locator").GetUInt32();
        foreach (var creature in creatures.EnumerateArray()) {
            if(creature.TryGetProperty("rules",out var rules))
                BossPhases.Rules(creature.GetProperty("id").GetUInt32(),rules);
            if(creature.TryGetProperty("effects",out var effects))
                BossPhases.Effects(creature.GetProperty("id").GetUInt32(),effects);
            if(creature.TryGetProperty("damage",out var formula))
                EncounterDamage.Register(owner,creature.GetProperty("id").GetUInt32(),formula);
            if(creature.TryGetProperty("phases",out var stages))
                BossPhases.Load(creature.GetProperty("id").GetUInt32(),stages,creature.GetProperty("attacks"));
            var spawn=creature.GetProperty("spawn");
            if (!spawn.TryGetProperty("yaw",out var field)) continue;
            int yaw=field.GetInt32();
            if (yaw is < 0 or > 359 || spawn.GetProperty("map").GetUInt32()!=map || spawn.GetProperty("battle").GetUInt32()!=number ||
                spawn.GetProperty("locator").GetUInt32()!=locator) throw new InvalidOperationException("Invalid spawn facing");
            headings.Add(creature.GetProperty("id").GetUInt32(),yaw);
        }
        if (!doc.RootElement.TryGetProperty("encounter", out var area)) return;
        map = area.GetProperty("map").GetUInt32();
        number = area.GetProperty("battle").GetUInt32();
        locator = area.GetProperty("locator").GetUInt32();
        bgm = area.GetProperty("bgm").GetUInt32();
        if (area.TryGetProperty("condition",out var condition)) {
            storyQuest=condition.GetProperty("questId").GetUInt32();
            if (storyQuest==0) throw new InvalidOperationException("Missing story quest ID");
            requireCompleted=condition.GetProperty("state").GetString() switch {
                "completed" => true, "incomplete" => false, _ => throw new InvalidOperationException("Unknown story condition")
            };
        }
        radius = area.GetProperty("radius").GetSingle();
        var xyz = area.GetProperty("center");
        center = new Vector3(xyz.GetProperty("x").GetSingle(), xyz.GetProperty("y").GetSingle(), xyz.GetProperty("z").GetSingle());
        foreach (var e in doc.RootElement.GetProperty("creatures").EnumerateArray()) {
            var spawn = e.GetProperty("spawn");
            if (spawn.GetProperty("slot").GetInt32()!=rows.Count || spawn.GetProperty("battle").GetUInt32()!=number ||
                spawn.GetProperty("map").GetUInt32()!=map || spawn.GetProperty("locator").GetUInt32()!=locator)
                throw new InvalidOperationException("Encounter roster differs from its spawn definition");
            rows.Add((e.GetProperty("id").GetUInt32(), spawn.GetProperty("x").GetSingle(), spawn.GetProperty("z").GetSingle()));
        }
        if (rows.Count is < 1 or > 6 || !float.IsFinite(radius) || radius is < 3 or > 30)
            throw new InvalidOperationException("Invalid encounter area or roster");
    }

    private bool Ready()
    {
        if (loaded) return true;
        if (rejected || !ModApi.TryGetText(resource,out var json)) return false;
        try { ReadDefinition(json); loaded=true; }
        catch (Exception ex) { rejected=true; owner.Info("encounter.invalid|"+resource+"|"+ex.Message); }
        return loaded;
    }

    internal bool TryFacing(DbBattleSet set, uint id, out float yaw)
    {
        yaw=0;
        return Ready() && set.BattleID==number && set.DungeonID==map && set.LocateNum==locator && headings.TryGetValue(id,out yaw);
    }

    // Both initial entry and native retries build the formation in the authored coordinate frame.
    internal void SetArea(DbBattleSet __0, ref Vector3 __1, ref float __3, ref float __4, ref MapLocatorTypeEnemyData __5)
    {
        if (battle == null || __0 == null || __0.BattleID!=number || __0.DungeonID!=map || __0.LocateNum!=locator) return;
        __1 = center; __3 = radius; __4 = 0; __5 = areaData!;
    }

    private bool CurrentMap() => DbPlayerCore.GetNowGamePartID()==GamePartID.DUNGEON ?
        RpgCore.GetDungeonDatabase()?.IdNumber==map : (RpgCore.GetEventBattleDungeon()??RpgCore.GetDungeonDatabase())?.IdNumber==map;

    private bool ConditionMet() => storyQuest==0 || (DbPlayerCore.GetPlayerSave()!=null &&
        DbDataManager.SearchQuest(storyQuest)?.Event?.EventID>0 &&
        (DbPlayerCore.GetQuestAchieveCount(storyQuest)>0)==requireCompleted);

    internal bool Blocks(DbBattleSet set) => storyQuest!=0 && set.BattleID==number &&
        set.DungeonID==map && set.LocateNum==locator && !ConditionMet();

    internal void IncludeAnchor(MapLocatorLoader __instance, LocatorTitle.TypeId __0, ref Il2CppSystem.Collections.Generic.List<MapLocator.LocatorType> __result)
    {
        if (__0!=LocatorTitle.TypeId.ENEMY || anchor==null || __instance.folder_path_assets_!=locatorFolder || !CurrentMap()) return;
        if (fieldAvailable!=true) { __result?.Remove(anchor); return; }
        if (__result==null) __result=new Il2CppSystem.Collections.Generic.List<MapLocator.LocatorType>();
        if (!__result.Contains(anchor)) __result.Add(anchor);
        anchors=__result;
    }

    internal bool OwnFormation(Il2CppSystem.Collections.Generic.List<DbBattleLocate> __0, ref DbBattleSet __result)
    {
        if (__0==null || areaData==null || battle==null || __0.Pointer!=areaData.db_battle_locates_.Pointer) return true;
        __result=DbBattleSetAccessor.CreateBattleSet(battle);
        return false;
    }
    internal void FindLocator(MapLocatorLoader __instance,LocatorTitle.TypeId __0,int __1,ref MapLocator.LocatorType __result)
    {
        if (fieldAvailable==true && __result==null && __0==LocatorTitle.TypeId.ENEMY && __1==locator && anchor!=null &&
            __instance.folder_path_assets_==locatorFolder && CurrentMap()) __result=anchor;
    }

    internal void FindPoint(uint __0,ref RpgPoint __result)
    {
        if (fieldAvailable==true && __result==null && __0==locator && point!=null && CurrentMap()) __result=point;
    }

    private void CreateLocator()
    {
        var pins=new Il2CppSystem.Collections.Generic.List<EnemyPinData>();
        foreach (var member in rows) pins.Add(new EnemyPinData {position_=new Vector3(member.x,0,member.z)});
        var layout=new MapLocatorTypeEnemyData.EnemySet {pin_list_=pins};
        areaData=new MapLocatorTypeEnemyData {battle_area_radius_=radius,
            enemy_set_=new Il2CppSystem.Collections.Generic.List<MapLocatorTypeEnemyData.EnemySet>(),
            point_route_=new Il2CppSystem.Collections.Generic.List<PointRoute>(),
            db_battle_locates_=new Il2CppSystem.Collections.Generic.List<DbBattleLocate>()};
        areaData.enemy_set_.Add(layout);
        var members=new DbBattleLocateEnemy[6];
        for(int i=0;i<members.Length;i++)
            members[i]=new DbBattleLocateEnemy {chara_id_=i<rows.Count?rows[i].id:0, pin_point_=(uint)i+1};
        areaData.db_battle_locates_.Add(new DbBattleLocate {require_=new[]{new DbRequire(),new DbRequire()},
            ratio_=100, enemy_=members,dungeon_loaming_id_=65535});
        anchor=new MapLocator.LocatorType(LocatorTitle.TypeId.ENEMY) {number_=(int)locator,
            name_="Planeptune Studio "+number, position_=center, quaternion_=Quaternion.identity,
            scale_=Vector3.one, bit_mode_=9, type_enemy_=new[]{areaData}};
        point=new RpgPoint {category_=RpgPoint.Category.ENEMY, number_=locator,
            locator_data_=anchor, check_setup_=true, data_=new uint[4], flag_=new DbFlag()};
        anchor.runtime_rpg_point_=point;
    }

    private void AttachToField(DungeonMain field)
    {
        var play=MapManager.GetMapPlay();
        var manager=play?.map_locator_runtime_?.manager_enemy_;
        if (manager==null || fieldManager?.Pointer==manager.Pointer) return;
        var loader=play!.locator_loader_;
        if (loader==null || !loader.IsReady()) return;
        locatorFolder=loader.folder_path_assets_;
        loader.GetTypeList(LocatorTitle.TypeId.ENEMY);
        symbol=manager.SearchLocatorNumber((int)locator);
        if (symbol==null) {
            symbol=MapLocatorRuntimeEnemy.Setup(field.GetMapUnitRuntime(),anchor);
            if (symbol==null) throw new InvalidOperationException("The game could not register the encounter locator");
            var symbols=manager.GetLocatorList();
            if (!symbols.Contains(symbol)) symbols.Add(symbol);
        } else if (storyQuest!=0) symbol.SetActive(true);
        fieldManager=manager;
        owner!.Info($"encounter.locator|map={map}|battle={number}|locator={locator}");
    }

    private void RegisterBattle(DbLibBattle lib)
    {
        if (DbDataManager.SearchBattle(number)!=null) throw new InvalidOperationException("Encounter ID is already registered: "+number);
        CreateLocator();
        var table = new DbBattleEnemy[6];
        for (int i=0; i<table.Length; i++)
            table[i] = i<rows.Count ? new DbBattleEnemy { EnemyID=rows[i].id, PositionX=rows[i].x, PositionZ=rows[i].z } : new DbBattleEnemy();
        var entry = new DbBattle { id_=number, DungeonID=map, LocateNum=locator, BgmNum=bgm,
            Flag=new DbFlag(), EnemyTable=new DbBattleEnemyTable { enemy_=table } };
        lib.GetList().Add(entry);
        try { if (lib.is_create_dictionary_) lib.datas_dictionary_.Add(number,entry); }
        catch { lib.GetList().Remove(entry); throw; }
        battle=entry; library=lib;
        owner!.Info($"encounter.registered|map={map}|battle={number}|locator={locator}|count={rows.Count}");
    }

    private void ShowMarker()
    {
        if (marker!=null || markerUnavailable) return;
        var shader=Shader.Find("Sprites/Default");
        if (shader==null) return;
        if (ink==null) ink=new Material(shader);
        if (ring==null) {
            const int count=48;
            var vertices=new Vector3[count*2];
            var colors=new Color32[vertices.Length];
            var indices=new int[count*6];
            for (int i=0;i<count;i++) {
                float a=i*2*Mathf.PI/count;
                var radial=new Vector3(Mathf.Cos(a),0,Mathf.Sin(a));
                int j=i*2, k=(i+1)%count*2;
                vertices[j]=radial*(TriggerRadius-.1f); vertices[j+1]=radial*TriggerRadius;
                colors[j]=colors[j+1]=new Color32(102,222,252,238);
                indices[i*6]=j; indices[i*6+1]=k; indices[i*6+2]=j+1;
                indices[i*6+3]=k; indices[i*6+4]=k+1; indices[i*6+5]=j+1;
            }
            ring=new Mesh {name="Planeptune Studio · Trigger",vertices=vertices,colors32=colors,triangles=indices};
            ring.RecalculateNormals(); ring.RecalculateBounds();
        }
        marker=new GameObject("Planeptune Studio · Encounter " + number);
        marker.transform.position=center+Vector3.up*.09f;
        marker.AddComponent<MeshFilter>().sharedMesh=ring;
        marker.AddComponent<MeshRenderer>().sharedMaterial=ink;
    }

    internal bool Tick(DungeonMain field, bool allowEntry, ref bool inContact)
    {
        if (!Ready() || rows.Count==0) return false;
        if (RpgCore.GetDungeonDatabase()?.IdNumber!=map) {
            entered=false; fieldAvailable=null;
            if (marker!=null) UnityEngine.Object.Destroy(marker);
            marker=null; return false;
        }
        var lib=DbDataManager.GetLibBattle();
        if (lib==null || DbDataManager.SearchCharaEnemy(rows[0].id,false)==null) return false;
        FieldEncounter.EnsureHooks();
        bool available=ConditionMet();
        if (fieldAvailable!=available) {
            fieldAvailable=available;
            if (storyQuest!=0)
                owner.Info($"encounter.condition|map={map}|battle={number}|quest={storyQuest}|available={available}");
            if (!available) {
                if (marker!=null) UnityEngine.Object.Destroy(marker);
                marker=null; entered=false;
                if (fieldManager!=null && fieldManager.Pointer==MapManager.GetMapPlay()?.map_locator_runtime_?.manager_enemy_?.Pointer) {
                    symbol?.SetActive(false);
                    if (anchor!=null) anchors?.Remove(anchor);
                }
                fieldManager=null; symbol=null; anchors=null;
            }
        }
        if (!available) return false;
        if (library?.Pointer!=lib.Pointer) RegisterBattle(lib);
        AttachToField(field);
        try { ShowMarker(); }
        catch (Exception ex) { markerUnavailable=true; owner!.Info("encounter.marker-unavailable|"+ex.Message); }
        var leader=field.unit_control_;
        if (leader==null || field.unit_player_component_==null || field.walk_start_) return false;
        var d=leader.GetPosition()-center;
        float distance=d.x*d.x+d.z*d.z;
        if (distance>9 || Mathf.Abs(d.y)>3) { entered=false; return false; }
        inContact=true;
        if (!allowEntry || entered || distance>TriggerRadius*TriggerRadius || Mathf.Abs(d.y)>1.8f || field.battle_request_use_ ||
            field.part_base_component_!=null) return false;
        entered=RpgCore.ShiftRpgEventBattle(number);
        if (entered) owner!.Info($"encounter.entered|map={map}|battle={number}|locator={locator}");
        return entered;
    }

    internal void Clear()
    {
        if (library!=null && battle!=null) {
            var dictionary=library.datas_dictionary_;
            if (dictionary!=null && dictionary.ContainsKey(number) && dictionary[number].Pointer==battle.Pointer) dictionary.Remove(number);
            library.GetList()?.Remove(battle);
        }
        if (marker!=null) UnityEngine.Object.Destroy(marker);
        if (ink!=null) UnityEngine.Object.Destroy(ink);
        if (ring!=null) UnityEngine.Object.Destroy(ring);
        if (fieldManager!=null && symbol!=null) symbol.SetActive(false);
        if (anchor!=null) anchors?.Remove(anchor);
        fieldManager=null; symbol=null; anchors=null; locatorFolder=null;
        marker=null; ink=null; ring=null; markerUnavailable=false; battle=null; library=null; anchor=null; point=null; areaData=null;
        entered=false; rows.Clear();
    }
}

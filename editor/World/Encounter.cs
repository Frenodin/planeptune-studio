using System;
using UnityEngine;

namespace Planeptune.Worlds;

public sealed partial class StudioWorld {
    static DbBattle? battle;
    static DbLibBattle? library;
    static MapLocator.LocatorType? anchor;
    static MapLocatorTypeEnemyData? zone;
    static RpgPoint? point;
    static Vector3 center;
    static uint battleId,locator;
    static MapLocatorRuntimeEnemy? symbol;
    static MapLocatorManagerEnemy? manager;
    static Il2CppSystem.Collections.Generic.List<MapLocator.LocatorType>? anchors;
    static bool ActorFormation(Il2CppSystem.Collections.Generic.List<DbBattleLocate> __0,ref DbBattleSet __result){
        if(__0==null || zone==null || battle==null || __0.Pointer!=zone.db_battle_locates_.Pointer)return true;
        __result=DbBattleSetAccessor.CreateBattleSet(battle);
        return false;
    }
    static bool Encounter(DungeonMain d,Actor enemy){
        ClearEncounter();
        if(DbDataManager.SearchCharaEnemy(enemy.Record,false)==null)return false;
        var lib=DbDataManager.GetLibBattle();
        if(lib==null)return false;
        uint number=91019000;
        while(number<91020000 && DbDataManager.SearchBattle(number)!=null)number++;
        if(number>=91020000)throw new InvalidOperationException("No free battle ID");
        uint id=60000;
        var loader=MapManager.GetMapPlay()?.locator_loader_;
        while(id<65000 && (RpgCore.SearchPointEnemy(id)!=null ||
            loader?.FindTypeTypeNumber(LocatorTitle.TypeId.ENEMY,(int)id)!=null))id++;
        if(id>=65000)throw new InvalidOperationException("No free encounter locator");
        center=enemy.Body!.transform.position;
        var pins=new Il2CppSystem.Collections.Generic.List<EnemyPinData>();
        pins.Add(new EnemyPinData{position_=Vector3.zero});
        var area=new MapLocatorTypeEnemyData{battle_area_radius_=7,
            enemy_set_=new Il2CppSystem.Collections.Generic.List<MapLocatorTypeEnemyData.EnemySet>(),
            point_route_=new Il2CppSystem.Collections.Generic.List<PointRoute>(),
            db_battle_locates_=new Il2CppSystem.Collections.Generic.List<DbBattleLocate>()};
        area.enemy_set_.Add(new MapLocatorTypeEnemyData.EnemySet{pin_list_=pins});
        var members=new DbBattleLocateEnemy[6];
        var table=new DbBattleEnemy[6];
        for(int i=0;i<6;i++){
            uint record=i==0?enemy.Record:0;
            members[i]=new DbBattleLocateEnemy{chara_id_=record,pin_point_=(uint)i+1};
            table[i]=new DbBattleEnemy{EnemyID=record,PositionX=0,PositionZ=0};
        }
        area.db_battle_locates_.Add(new DbBattleLocate{require_=new[]{new DbRequire(),new DbRequire()},ratio_=100,
            enemy_=members,dungeon_loaming_id_=65535});
        var a=new MapLocator.LocatorType(LocatorTitle.TypeId.ENEMY){number_=(int)id,name_="Studio world "+enemy.Id,
            position_=center,quaternion_=Quaternion.identity,scale_=Vector3.one,bit_mode_=9,type_enemy_=new[]{area}};
        var p=new RpgPoint{category_=RpgPoint.Category.ENEMY,number_=id,locator_data_=a,check_setup_=true,
            data_=new uint[4],flag_=new DbFlag()};
        a.runtime_rpg_point_=p;
        var entry=new DbBattle{id_=number,DungeonID=map,LocateNum=id,BgmNum=0,Flag=new DbFlag(),
            EnemyTable=new DbBattleEnemyTable{enemy_=table}};
        lib.GetList().Add(entry);
        try{if(lib.is_create_dictionary_)lib.datas_dictionary_.Add(number,entry);}
        catch{lib.GetList().Remove(entry);throw;}
        library=lib;battle=entry;anchor=a;point=p;zone=area;battleId=number;locator=id;
        manager=MapManager.GetMapPlay()?.map_locator_runtime_?.manager_enemy_??throw new InvalidOperationException("Enemy manager");
        anchors=loader!.GetTypeList(LocatorTitle.TypeId.ENEMY);
        if(anchors!=null && !anchors.Contains(a))anchors.Add(a);
        symbol=MapLocatorRuntimeEnemy.Setup(d.GetMapUnitRuntime(),a)??throw new InvalidOperationException("Map symbol");
        var symbols=manager.GetLocatorList();
        if(!symbols.Contains(symbol))symbols.Add(symbol);
        var set=DbBattleSetAccessor.CreateBattleSet(entry);
        bool started=d.BattleRequest(set);
        note($"world.encounter|actor={enemy.Id}|record={enemy.Record}|battle={number}|map={map}|at={center}|started={started}");
        if(!started){ClearEncounter();return false;}
        enemy.Body.SetActive(false);
        enemy.Enabled=false;
        return true;
    }
    static void ClearEncounter(){
        if(symbol!=null && manager!=null && MapManager.GetMapPlay()?.map_locator_runtime_?.manager_enemy_?.Pointer==manager.Pointer){
            symbol.SetActive(false);
            manager.GetLocatorList()?.Remove(symbol);
            if(anchor!=null)anchors?.Remove(anchor);
        }
        manager=null;symbol=null;anchors=null;
        if(battle!=null && library!=null && DbDataManager.GetLibBattle()?.Pointer==library.Pointer){
            var dict=library.datas_dictionary_;
            if(dict!=null && dict.ContainsKey(battleId) && dict[battleId].Pointer==battle.Pointer)dict.Remove(battleId);
            library.GetList()?.Remove(battle);
        }
        library=null;battle=null;anchor=null;point=null;zone=null;locator=0;battleId=0;
    }
    static void ActorArea(DbBattleSet __0,ref Vector3 __1,ref float __3,ref float __4,ref MapLocatorTypeEnemyData __5){
        if(battle==null || __0==null || __0.BattleID!=battleId || __0.DungeonID!=map || __0.LocateNum!=locator)return;
        __1=center;__3=7;__4=0;__5=zone!;
        note($"world.arena|battle={battleId}|at={center}");
    }
    static void ActorPoint(uint __0,ref RpgPoint __result){
        if(point!=null && __0==locator && __result==null && RpgCore.GetDungeonDatabase()?.IdNumber==map)__result=point;
    }
    static void ActorLocator(LocatorTitle.TypeId __0,int __1,ref MapLocator.LocatorType __result){
        if(anchor!=null && __0==LocatorTitle.TypeId.ENEMY && __1==locator && __result==null &&
           RpgCore.GetDungeonDatabase()?.IdNumber==map)__result=anchor;
    }
}

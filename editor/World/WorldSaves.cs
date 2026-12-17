using System;
using System.IO;
using System.Collections.Generic;
using System.Text.Json;
using HarmonyLib;
using SDU;
using SDU.PlatformPC;
using UnityEngine;

namespace Planeptune.Worlds;
public sealed partial class StudioWorld {
    static State state=new();
    static bool restoring;
    static float warmed;
    static IntPtr warming;
    static string identity="";
    static readonly Dictionary<IntPtr,string> pendingWrites=new();
    static string Identity()=>identity!=""?identity:(identity=SectionKey(path));
    static float[] Pose(Vector3 v,float angle)=>new[]{v.x,v.y,v.z,angle};
    static Vector3 Position(float[] v){
        CheckPose(v);
        return new Vector3(v[0],v[1],v[2]);
    }
    static void RememberWorld(DungeonMain d){
        if(root==null || d==null || d.unit_control_==null || d.Pointer!=owner)return;
        var player=d.unit_control_;
        var area=new Area{Source=Identity(),Player=Pose(player.GetPosition(),player.GetRotationDegreeY())};
        foreach(var e in events.Values)area.Flags[e.Id]=(e.Active?1:0)|(e.Complete?2:0)|(e.Inside?4:0);
        foreach(var a in actors){
            if(a.Body==null)continue;
            var t=a.Body.transform;
            area.Units[a.Id]=Pose(t.position,t.eulerAngles.y);
            if(a.Returning)area.Flags["r"+a.Id]=1;
        }
        state.Map=map;state.Current=selectedWorld;state.Areas[selectedWorld]=area;
    }
    static void RecallWorld(){
        identity="";
        if(!state.Areas.TryGetValue(selectedWorld,out var area))return;
        if(area.Source!=Identity()){state.Areas.Remove(selectedWorld);note("world.save.changed");return;}
        foreach(var e in events.Values)if(area.Flags.TryGetValue(e.Id,out int flags)){
            e.Complete=(flags&2)!=0;e.Inside=(flags&4)!=0;
            SetActive(e,(flags&1)!=0);
        }
        foreach(var a in actors)if(area.Units.TryGetValue(a.Id,out var values)){
            a.Restored=Position(values);a.Yaw=values[3];a.Returning=area.Flags.ContainsKey("r"+a.Id);
        }
    }
    static void InstallWorldSaves(Harmony hook){
        void Watch(Type type,string method,string? before=null,string? after=null){
            HarmonyMethod? Method(string? name)=>name==null?null:new HarmonyMethod(typeof(StudioWorld),name);
            hook.Patch(AccessTools.DeclaredMethod(type,method),Method(before),Method(after));
        }
        Watch(typeof(GameSaveUtility),"SaveCopyTemporaryDataCallback",nameof(BeforeCopy),nameof(AfterCopy));
        Watch(typeof(DbPlayerCore),"CopyPlayerSave",null,nameof(SafeCopy));
        Watch(typeof(ListLoadTaskPC),"ProcReadData",nameof(ReadState));
        Watch(typeof(ListLoadTaskPC),"ProcComplete",null,nameof(LoadedState));
        Watch(typeof(ListLoadTaskPC),"ProcError",null,nameof(CancelLoad));
        Watch(typeof(TitleManager),"OpenTitle",null,nameof(ResetState));
        Watch(typeof(TitleTitleScreenManager),"OpenNewGame",null,nameof(ResetState));
        Watch(typeof(ListSaveTaskPC),"ProcWriteData",nameof(WriteSlot));
        Watch(typeof(ListSaveTaskPC),"EndComplete",nameof(WriteDone));
        Watch(typeof(BackgroundSaveTaskPC),"ProcWriteData",nameof(WriteAuto));
        Watch(typeof(BackgroundSaveTaskPC),"EndComplete",nameof(AutoDone));
    }
    static void SafeCopy(DbPlayerSave __0){
        if(root!=null && __0!=null && __0.Pointer!=DbPlayerCore.GetPlayerSave()?.Pointer)Anchor(__0);
    }
    static void Anchor(DbPlayerSave record){
        var saved=record.rpg_core_save_;
        if(saved==null)return;
        saved.dungeon_player_position_x_=home.x;saved.dungeon_player_position_y_=home.y;saved.dungeon_player_position_z_=home.z;
        saved.dungeon_player_rotate_y_=rotation;
        note($"world.save.copy|home={home}");
    }
    static void BeforeCopy(out float[]? __state){
        __state=null;
        if(root==null)return;
        __state=Pose(RpgCore.GetSaveDungeonPlayerPosition(),RpgCore.GetSaveDungeonPlayerRotateY());
        RpgCore.SetSaveDungeonPlayerPosition(home);RpgCore.SetSaveDungeonPlayerRotateY(rotation);
        note($"world.save.anchor|pos={home}");
    }
    static void AfterCopy(Il2CppSystem.Object __0,float[]? __state){
        if(__state==null)return;
        var dest=__0?.TryCast<DbPlayerSave>();
        if(dest!=null && dest.Pointer!=DbPlayerCore.GetPlayerSave()?.Pointer)Anchor(dest);
        else note("world.save.type|"+__0?.GetIl2CppType()?.FullName);
        RpgCore.SetSaveDungeonPlayerPosition(Position(__state));RpgCore.SetSaveDungeonPlayerRotateY(__state[3]);
    }
    static bool ValidSlot(string file){
        if(string.IsNullOrEmpty(file) || !file.EndsWith(".sav",StringComparison.OrdinalIgnoreCase))return false;
        string? group=Path.GetFileName(Path.GetDirectoryName(file));
        return group=="SAVELIST" || group=="SAVELISTAUTO";
    }
    static void WriteSlot(ListSaveTaskPC __instance)=>BeginWrite(__instance.Pointer,__instance.save_path_);
    static void WriteAuto(BackgroundSaveTaskPC __instance)=>BeginWrite(__instance.Pointer,__instance.save_path_);
    static void BeginWrite(IntPtr id,string file){
        if(ValidSlot(file))pendingWrites[id]=file;
    }
    static void WriteDone(ListSaveTaskPC __instance)=>Commit(__instance.Pointer);
    static void AutoDone(BackgroundSaveTaskPC __instance)=>Commit(__instance.Pointer);
    static void Commit(IntPtr id){
        if(!pendingWrites.Remove(id,out var file))return;
        try{
            if(root!=null)RememberWorld(DungeonMain.GetDungeonMain());
            else if(!restoring)state.Current=-1;
            if(state.Areas.Count==0)return;
            state.Version=1;state.Slot=Hash(file);
            var data=JsonSerializer.SerializeToUtf8Bytes(state);
            if(data.Length>16<<20)throw new InvalidDataException("World slot size");
            string side=file+".svsworldstate",tmp=side+"."+Guid.NewGuid().ToString("N")+".tmp";
            try{File.WriteAllBytes(tmp,data);File.Move(tmp,side,true);}
            finally{if(File.Exists(tmp))File.Delete(tmp);}
            note($"world.saved|file={Path.GetFileName(file)}|section={state.Current}|bytes={data.Length}");
        }catch(Exception e){note("world.save.error|"+e);}
    }
    static string pendingSlot="";
    static IntPtr reading;
    static bool recoveryNotice;
    static float noticeUntil;
    static void CancelLoad(){pendingSlot="";reading=IntPtr.Zero;}
    static void ResetState(){
        CancelLoad();state=new State();restoring=false;warming=IntPtr.Zero;
        recoveryNotice=false;noticeUntil=0;selectedWorld=0;identity="";
        if(root!=null)Clear();
    }
    static void ReadState(ListLoadTaskPC __instance){
        if(reading!=__instance.Pointer)CancelLoad();
        if(!ValidSlot(__instance.load_path_))return;
        reading=__instance.Pointer;pendingSlot=__instance.load_path_;
    }
    static void LoadedState(ListLoadTaskPC __instance){
        string file=reading==__instance.Pointer?pendingSlot:__instance.load_path_;
        if(!ValidSlot(file)){CancelLoad();return;}
        ResetState();
        try{
            state=LoadSlot(file,worlds);
            restoring=state.Current>=0;
            note($"world.read|section={state.Current}|map={state.Map}|slot={Path.GetFileName(file)}");
        }catch(Exception e){SafeReturn("world.read.error|"+e.Message);}
    }
    static void SafeReturn(string reason){
        restoring=false;state=new State();recoveryNotice=true;
        note("world.safe.return|"+reason);
    }
    static void ShowRecovery(){
        if(recoveryNotice){
            recoveryNotice=false;noticeUntil=Time.unscaledTime+12;
            note("world.safe.prompt");
        }
        if(noticeUntil<=Time.unscaledTime || root!=null)return;
        WorldPrompt.Frame=Time.frameCount;
        WorldPrompt.Text="Мир или сохранение изменились. Вы на исходной карте.\n"+
            "Можно продолжить здесь или вернуть прежнюю версию мода\nи загрузить этот слот снова. Сохраняйтесь в другой слот.";
    }
    static bool RestorePosition(DungeonMain field){
        if(!restoring || RpgCore.GetDungeonDatabase()==null)return false;
        // The native map applies its saved position again at the end of the arrival sequence.
        if(warming!=field.Pointer){warming=field.Pointer;warmed=Time.time;}
        if(field.walk_start_ || field.part_base_component_!=null){warmed=Time.time;return true;}
        if(Time.time-warmed<1.6f)return true;
        restoring=false;
        if(state.Map!=RpgCore.GetDungeonDatabase().IdNumber){SafeReturn("world.save.map.changed");return true;}
        if(root!=null)Clear();
        selectedWorld=state.Current;path=worlds[selectedWorld];identity="";
        var area=state.Areas[selectedWorld];
        if(area.Source!=Identity()){SafeReturn("world.save.changed");return true;}
        var p=Position(area.Player);
        Toggle(field);
        if(root==null){SafeReturn("world.save.open.failed");return true;}
        field.TeleportPosition(p+Vector3.up*.12f,area.Player[3],true);
        note($"world.resumed|section={selectedWorld}|pos={p}|home={home}");
        return true;
    }
}

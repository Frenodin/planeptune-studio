using System;
using System.Globalization;
using System.IO;
using System.Reflection;
using System.Collections.Generic;
using BepInEx;
using HarmonyLib;
using UnityEngine;
using SDU;
using SDU.PlatformPC;

public sealed partial class DialogueAudit
{
    private static string progressMode="", lastProgress="", lastSaveStatus="", lastMarkers="";
    private static volatile string writtenPath="", readPath="";
    private static readonly object eventLock=new();
    private static StreamWriter? changes, samples;
    private static TaskHandle? saveTask;
    private static double saveStart, decisionTime, bootReady;
    private static bool choseSlot, saveStarted, coldRaw;
    private static string equipmentStep="";
    private static string dlcStep="";
    static partial void InstallDlc(Harmony harmony);
    static partial void InstallEquipment(Harmony harmony);
    static partial void ConfigureDialogueLoad(Harmony harmony);
    static partial void SelectDialogueLoad(GameSaveInterface ui, ref int selected);
    static partial void ScheduleActorObserver(Harmony harmony);
    static partial void StartActorObserver();
    static partial void EquipmentTick();
    private static readonly uint[] keyQuests={1140,1150,1160,1170};
    private static void Notice(string what, string value="")
    {
        lock(eventLock){
            if(changes==null)return;
            changes.WriteLine(string.Create(C,$"{Time.frameCount}\t{Time.realtimeSinceStartupAsDouble:F6}\t{GetCurrentThreadId()}\t{phase}\t{what}\t{value.Replace('\t',' ').Replace('\n',' ').Replace('\r',' ')}"));
            changes.Flush();
        }
    }
    static partial void ProgressConfigure(Harmony harmony)
    {
        progressMode=Environment.GetEnvironmentVariable("SVS_AUDIT_QUEST")??"";
        if(progressMode=="")return;
        equipmentStep=Environment.GetEnvironmentVariable("SVS_AUDIT_EQUIPMENT")??"";
        storyBattle=progressMode=="battle";
        if(progressMode!="write" && progressMode!="load" && !storyBattle)throw new InvalidOperationException(progressMode);
        coldSlot=progressMode=="load" || storyBattle;
        if(storyBattle){routeQuest=1160;routeMarker=4;}
        changes=Open("quest-events.tsv"); changes.WriteLine("frame\treal_s\ttid\tphase\tevent\tvalue");
        dlcStep=Environment.GetEnvironmentVariable("SVS_AUDIT_DLC")??"";
        if(dlcStep!="")InstallDlc(harmony);
        if(storyBattle)ScheduleActorObserver(harmony);
        samples=Open("quest-state.tsv"); samples.WriteLine("stage\tframe\tscope\tkey\tvalue");
        harmony.Patch(AccessTools.DeclaredMethod(typeof(ListLoadTaskPC),"ProcReadData"),
            prefix:new HarmonyMethod(typeof(DialogueAudit),nameof(LoadingSlot)));
        if(coldSlot)ConfigureDialogueLoad(harmony);
        if(coldSlot)harmony.Patch(AccessTools.DeclaredMethod(typeof(GameSaveInterface),"Decision"),
            prefix:new HarmonyMethod(typeof(DialogueAudit),nameof(ConfirmLoadRow)));
    }
    private static void ConfirmLoadRow(GameSaveInterface __instance)
    {
        if(__instance.SaveList==null || readPath!="")return;
        StartActorObserver();
        // The title probe calls Decision directly. The stock control loop copies the UI row into Select first.
        int selected=__instance.SaveList.Select;
        SelectDialogueLoad(__instance,ref selected);
        Notice("load.select",$"ui={selected}|native={__instance.select_}|no={__instance.select_no_}");
        __instance.select_=selected;
    }
    private static void LoadingSlot(ListLoadTaskPC __instance)
    {
        if(string.IsNullOrEmpty(__instance.load_path_) || readPath==__instance.load_path_)return;
        readPath=__instance.load_path_;
        Notice("slot.read",readPath);
    }
    static partial void ProgressInstall(Harmony harmony)
    {
        if(equipmentStep!=""){
            harmony.Patch(AccessTools.DeclaredMethod(typeof(ListSaveTaskPC),"ProcWriteData"),
                prefix:new HarmonyMethod(typeof(DialogueAudit),nameof(WritingSlot)));
            InstallEquipment(harmony);
            return;
        }
        if(progressMode!="write" && !storyBattle)return;
        void Observe(Type type,string name,string prefix,Type[]? args=null,string? post=null)
        {
            harmony.Patch(AccessTools.DeclaredMethod(type,name,args),prefix:new HarmonyMethod(typeof(DialogueAudit),prefix),
                postfix:post==null?null:new HarmonyMethod(typeof(DialogueAudit),post));
        }
        Observe(typeof(DbPlayerCore),"AchieveQuest",nameof(QuestAchieveID),new[]{typeof(uint),typeof(bool)});
        Observe(typeof(DbPlayerCore),"AchieveQuest",nameof(QuestAchieveRow),new[]{typeof(DbQuest)});
        Observe(typeof(DbPlayerCore),"OccurQuest",nameof(QuestOccurID));
        Observe(typeof(DbPlayerCore),"SetGlobalFlag",nameof(GlobalFlag));
        Observe(typeof(DbPlayerCore),"SetGlobalMemoryIntValue",nameof(GlobalMemory));
        Observe(typeof(RpgCore),"ExecEventPointReset",nameof(ResetPoints));
        Observe(typeof(ListSaveTaskPC),"ProcWriteData",nameof(WritingSlot));
        if(storyBattle)InstallQuestBattle(harmony);
    }
    static partial void InstallQuestBattle(Harmony harmony);
    static partial void QuestBattleTick(ref bool handled);
    static partial void CreatureColdWorld(ref bool handled);
    private static void QuestAchieveID(uint __0,bool __1)=>Notice("quest.achieve.id",$"{__0}|{__1}");
    private static void QuestAchieveRow(DbQuest __0)=>Notice("quest.achieve.row",$"{__0?.IdNumber}");
    private static void QuestOccurID(uint __0)=>Notice("quest.occur",$"{__0}");
    private static void GlobalFlag(uint __0,bool __1)=>Notice("global.set",$"{__0}|{__1}");
    private static void GlobalMemory(uint __0,int __1)=>Notice("memory.set",$"{__0}|{__1}");
    private static void ResetPoints()=>Notice("points.reset");
    private static void WritingSlot(ListSaveTaskPC __instance)
    {
        if(string.IsNullOrEmpty(__instance.save_path_) || writtenPath==__instance.save_path_)return;
        writtenPath=__instance.save_path_; Notice("slot.write",writtenPath);
    }
    private static string Words(DbFlag? value)
    {
        var words=value?.Flags;
        if(words==null)return "";
        var hex=new string[words.Length];
        for(int i=0;i<hex.Length;i++)hex[i]=words[i].ToString("X8");
        return string.Join(",",hex);
    }
    private static string PublicFlags(uint id)=>$"{DbPlayerCore.IsNewQuest(id)}|{DbPlayerCore.IsQuestOccur(id)}|{DbPlayerCore.IsQuestAccept(id)}|{DbPlayerCore.IsQuestAchieve(id)}|{DbPlayerCore.GetQuestAchieveCount(id)}|{DbPlayerCore.IsQuestClearCompleted(id)}";
    private static void Capture(string stage,bool withMap)
    {
        if(samples==null)return;
        int frame=Time.frameCount;
        void Save(string scope,object key,object? value)=>samples.WriteLine($"{stage}\t{frame}\t{scope}\t{key}\t{value}");
        var ps=DbPlayerCore.GetPlayerSave();
        Save("player","clear_event",ps.ClearEventID);
        Save("player","next_hint",ps.NextHintID);
        Save("player","share",ps.Share);
        Save("player","game_part",ps.NowGamePartID);
        Save("player","save_no",ps.Header.SaveNumber);
        Save("player","save_count",ps.Header.SaveCount);
        Save("player","global_flags",Words(ps.FlagSave.Global));
        Save("player","system_flags",Words(ps.FlagSave.System));
        Save("player","reserved_flags",string.Join(",",ps.FlagSave.Reserve));
        Save("player","global_memory",string.Join(",",ps.GlobalMemory));
        Save("player","quest_count",ps.QuestSaveCount);
        Save("transient","auto_before",DbPlayerCore.GetEventAutoSaveBeforeQuestID());
        Save("transient","auto_after",DbPlayerCore.GetEventAutoSaveAfterQuestID());
        var records=ps.QuestSave;
        for(int i=0;i<ps.QuestSaveCount;i++){
            var r=records[i]; if(r==null || r.ID==0)continue;
            Save("quest",r.ID,$"{r.Category}|{Words(r.Flag)}|{r.AchieveCount}|{r.Locate?.Timing}|{(r.Locate?.Data==null?"":string.Join(",",r.Locate.Data))}");
        }
        var system=DbPlayerCore.GetSystemSave();
        Save("system","quest_count",system.QuestSaveCount);
        var systemRecords=system.QuestSave;
        for(int i=0;i<system.QuestSaveCount;i++){
            var r=systemRecords[i]; if(r!=null && r.ID!=0)Save("gallery",r.ID,Words(r.Flag));
        }
        foreach(uint id in keyQuests){
            var q=DbDataManager.SearchQuest(id);
            Save("status",id,PublicFlags(id));
            Save("system_status",id,$"{DbPlayerCore.IsOpenSystemQuest(id)}|{DbPlayerCore.IsNewSystemQuest(id)}");
            if(q?.Event==null)continue;
            Save("definition",id,$"{q.Category}|{q.Event.EventID}|{q.Event.Locate.Timing}|{string.Join(",",q.Event.Locate.Data)}|{q.Next.NextType}|{string.Join(",",q.Next.Data)}|{q.NextHintID}|{q.AchieveShare}");
            var req=q.Event.Occur?.Require;
            if(req!=null)for(int i=0;i<req.Length;i++){
                var test=req[i]; if(test!=null)Save("require",$"{id}.{i}",$"{test.Type}|{test.Func}|{test.Target}|{test.Data}");
            }
        }
        if(withMap){
            Save("field","map",RpgCore.GetDungeonDatabase()?.IdNumber);
            for(uint i=0;i<RpgCore.GetPointEventCount();i++){
                var p=RpgCore.GetPointEvent(i); var l=p?.GetLocatorData();
                if(p==null || l==null)continue;
                var q=p.GetEventQuestData(); var v=l.position_;
                Save("marker",l.number_,string.Create(C,$"{l.name_}|{q?.IdNumber??0}|{q?.Event.EventID??0}|{MapLocatorTypeSkitEvent.IsView(l,p)}|{MapLocatorTypeSkitEvent.IsInteract(l,p)}|{v.x:F5},{v.y:F5},{v.z:F5}"));
            }
        }
        samples.Flush(); Notice("snapshot",stage);
    }
    static partial void ProgressObserve(string stage)
    {
        if(storyBattle && stage=="event-entry")Capture(stage,true);
        if(progressMode=="write" && (stage=="takeoff" || stage=="event-entry" || stage=="return" || stage=="ground"))
            Capture(stage,true);
    }
    private static void PollProgress()
    {
        var ps=DbPlayerCore.GetPlayerSave();
        string value=$"{ps.ClearEventID}|{ps.NextHintID}|{PublicFlags(1150)}|{PublicFlags(1160)}";
        if(value!=lastProgress){
            lastProgress=value; Notice("quest.change",value);
            if(phase=="dialogue")Capture("commit",true);
        }
        if(phase!="approach" && phase!="dialogue" && phase!="return" && phase!="ground")return;
        var points=new List<string>();
        for(uint i=0;i<RpgCore.GetPointEventCount();i++){
            var p=RpgCore.GetPointEvent(i); var l=p?.GetLocatorData();
            if(p==null || l==null || (l.number_!=3 && l.number_!=4))continue;
            points.Add($"{l.number_}:{p.GetEventQuestData()?.IdNumber??0}:{MapLocatorTypeSkitEvent.IsView(l,p)}:{MapLocatorTypeSkitEvent.IsInteract(l,p)}");
        }
        string markers=string.Join("|",points);
        if(markers!=lastMarkers){lastMarkers=markers; Notice("markers.change",markers);}
    }
    static partial void ProgressTick(ref bool handled)
    {
        if(equipmentStep!=""){
            handled=true;
            if(saveStarted) PollCheckpoint(); else EquipmentTick();
            return;
        }
        if(storyBattle){QuestBattleTick(ref handled);return;}
        if(progressMode!="write")return;
        PollProgress();
        if(phase=="ground" && Time.realtimeSinceStartupAsDouble-since>.45){
            BeginCheckpoint(); handled=true; return;
        }
        if(!saveStarted)return;
        handled=true;
        PollCheckpoint();
    }
    private static void BeginCheckpoint()
    {
        Packet(); Stage("checkpoint"); Capture("before-save",true);
        saveStart=Time.realtimeSinceStartupAsDouble; saveStarted=true;
        saveTask=GameSaveUtility.StartListSave();
        Notice("save.start",saveTask?.ID.ToString()??"null");
    }
    private static void PollCheckpoint()
    {
        double now=Time.realtimeSinceStartupAsDouble;
        if(now-saveStart>45)throw new TimeoutException("Manual save "+lastSaveStatus+" path="+writtenPath);
        var ui=UnityEngine.Object.FindObjectOfType<GameSaveInterface>();
        string status=$"{saveTask?.IsRun}|{saveTask?.Finish}|{saveTask?.ExitCode}|{ui?.Result}|{ui?.SaveList?.Select}|{ui?.NodesLength}|confirm={ui?.Confirm?.IsOpen}";
        if(status!=lastSaveStatus){lastSaveStatus=status;Notice("save.ui",status);}
        if(!choseSlot && now-saveStart>1.5 && ui?.SaveList!=null && ui.NodesLength>0){
            int choice=-1;
            for(int i=0;i<(int)ui.NodesLength;i++){
                var n=ui.GetNode(i); if(n==null || n.IsKindNone)continue;
                Notice("save.node",$"{i}|{n.Kind}|{n.Info?.SaveNo}|{n.Info?.ClearEventID}");
                if(n.Kind==(uint)SaveInterface.EnumKind.kNewSave && choice<0)choice=i;
            }
            if(choice>=0){
                ui.SaveList.SetSelect(choice); ui.select_=ui.SaveList.Select; ui.select_no_=checked((uint)ui.select_);
                ui.Decision(); choseSlot=true; decisionTime=now; Notice("save.select",choice.ToString());
            }
        }
        if(choseSlot && now-decisionTime>.45){
            int pulse=(int)((now-decisionTime)/.23)%4;
            Packet(face:pulse==0?32:0);
        }
        if(saveTask?.Finish==true && saveTask.ExitCode!=ExitCode.Complete)throw new InvalidOperationException("Manual save "+saveTask.ExitCode);
        if(saveTask?.Finish!=true || writtenPath=="" || !File.Exists(writtenPath))return;
        var file=new FileInfo(writtenPath);
        var profile=new DirectoryInfo(Path.Combine(Paths.GameRootPath,"test-saves-benchmark"));
        if(file.Directory?.Name!="SAVELIST" || file.Directory.Parent?.Parent?.FullName!=profile.FullName)
            throw new InvalidOperationException("Unexpected manual save path: "+file.FullName);
        File.Copy(file.FullName,Path.Combine(folder,"checkpoint.sav"));
        Capture("saved",true); Notice("save.complete",file.Name);
        if(equipmentStep!="")Debug.Log("SVS equipment completed "+equipmentStep+" map="+RpgCore.GetDungeonDatabase()?.IdNumber);
        Debug.Log("SVS quest manual checkpoint completed"); Stage("finished"); Finish(null);
    }
    static partial void BootPlacementMap(DungeonMain? dungeon,ref bool handled);
    static partial void ReadyPlacementTitle(TitleManager title,double now);
    static partial void ProgressBoot(ref bool? allowOriginal)
    {
        if(finished){allowOriginal=false;return;}
        double now=Time.realtimeSinceStartupAsDouble;
        if(now>85)throw new TimeoutException("Cold slot: "+readPath);
        var title=TitleManager.GetTitleManager();
        if(title!=null || now<15){
            if(title!=null)ReadyPlacementTitle(title,now);
            allowOriginal=true;return;
        }
        var d=DungeonMain.GetDungeonMain();
        bool placementHandled=false;
        if(readPath!="")BootPlacementMap(d,ref placementHandled);
        if(placementHandled){allowOriginal=false;return;}
        if(!coldRaw && readPath!="" && d==null && WorldManager.GetWorldManager()!=null &&
            DbPlayerCore.GetNowGamePartID()==GamePartID.WORLD && RpgCore.IsReadyWorldSystem()){
            bool recorded=false;
            CreatureColdWorld(ref recorded);
            if(recorded){allowOriginal=false;return;}
            Capture("loaded",false); coldRaw=true;
            bool ok=RpgCore.ShiftRpgDungeon(103001,0,false,null,false);
            Notice("reload.travel",$"103001|{ok}");
            if(!ok)throw new InvalidOperationException("Cannot revisit forest from the cold world map");
            allowOriginal=false;return;
        }
        if(readPath=="" || d==null || d.unit_control_==null || !d.IsReadyUI() || !d.IsEventEnd()){
            allowOriginal=d==null;
            return;
        }
        allowOriginal=false;
        if(!coldRaw){Capture("loaded",true);coldRaw=true;}
        if(bootReady==0)bootReady=now;
        if(now-bootReady<2.0)return;
        Capture("reload-field",true);
        if(storyBattle || equipmentStep!=""){
            if(!DbPlayerCore.IsQuestAchieve(1150) || !DbPlayerCore.IsQuestOccur(1160) || DbPlayerCore.IsQuestOccur(1170))
                throw new InvalidOperationException("The selected slot is not the pre-1160 checkpoint");
            coldSlot=false; waitingForMap=true; mapSince=now;
            return;
        }
        Debug.Log($"SVS quest cold checkpoint completed map={RpgCore.GetDungeonDatabase()?.IdNumber}");
        Finish(null);
    }
    static partial void ProgressClose()
    {
        samples?.Dispose();
        lock(eventLock){changes?.Dispose();changes=null;}
    }
}

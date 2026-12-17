using System;
using System.Collections;
using System.Collections.Generic;
using System.Globalization;
using System.IO;
using System.Reflection;
using System.Runtime.InteropServices;
using BepInEx;
using BepInEx.Unity.IL2CPP;
using HarmonyLib;
using UnityEngine;
using UnityEngine.InputSystem;
using UnityEngine.InputSystem.Utilities;
using InHouseLibrary.ADV.Local;

[BepInPlugin("local.svs.audit.dialogue", "SVS Field Dialogue Audit", "1.0.0")]
[BepInDependency("local.svs.audit.routes")]
public sealed partial class DialogueAudit : BasePlugin
{
    private static Type probe = null!;
    private static string folder = "";
    private static bool finished, originalEncounters;
    private static Gamepad pad = null!;
    private static DungeonMain field = null!;
    private static MethodInfo queue = null!;
    private static FieldInfo leader = null!, stateOwner = null!, active = null!, count = null!;
    private static PropertyInfo distance = null!;
    private static IDictionary members = null!;
    private static object trail = null!;
    private static StreamWriter log = null!;
    private static Action? install;
    private static readonly List<object> states = new();
    private static readonly Dictionary<int,(int model, int actor, int owner, int id, CharacterController body)> original = new();
    private static object? physical;
    private static MapUnitBaseComponent? walker;
    private static DbQuest quest = null!;
    private static Vector3 marker, start;
    private static string phase = "", lastStatus = "";
    private static double since, acceptedAt, lineAt, lastPageAt;
    private static int seq, lines, faceInteract, lastPacket = -1, lastStatusFrame = -20;
    private static string lastLine = "";
    private static bool waitingForMap;
    private static double mapSince, mapReadyAt;
    private static double nextBoot, lastHelp;
    private static bool fieldInventory;
    private static GameAdv? story;
    private static AdvTalk? talk;
    private static uint observedScenario;
    private static readonly Dictionary<int, MapUnitBaseComponent> trackedBodies = new();
    private static readonly HashSet<int> partyOwners = new();
    private const int FloorMask = (1 << 22) | (1 << 27) | (1 << 28) | (1 << 29);
    [DllImport("kernel32.dll")] private static extern uint GetCurrentThreadId();
    private static CultureInfo C => CultureInfo.InvariantCulture;
    static partial void ProgressConfigure(Harmony harmony);
    static partial void ProgressInstall(Harmony harmony);
    static partial void ProgressObserve(string stage);
    static partial void ProgressTick(ref bool handled);
    static partial void ProgressBoot(ref bool? allowOriginal);
    static partial void DlcFrame(ref bool? allowOriginal);
    static partial void ProgressClose();
    static partial void DeferTitleExit(Exception? error, ref bool deferred);
    static partial void WeaponBattleTick(RpgUnit hero, RpgUnit enemy);
    static partial void InstallDialogueCycle(Harmony harmony, Type flight);
    static partial void SampleDialogueCycle();
    static partial void CheckPlacementReady(ref bool ready);
    static partial void CheckCreaturePlacement(ref bool ready,ref double timeout);
    static partial void TestPageInput(double now, ref bool challenge);
    private static bool coldSlot;
    private static bool storyBattle;
    private static uint routeQuest=1150;
    private static int routeMarker=3;
    private static StreamWriter Open(string name) => new(new FileStream(Path.Combine(folder,name),
        FileMode.CreateNew, FileAccess.Write, FileShare.Read), new System.Text.UTF8Encoding(false), 65536);

    public override void Load()
    {
        var path = Environment.GetEnvironmentVariable("SVS_AUDIT_DIALOGUE");
        if (string.IsNullOrEmpty(path)) return;
        if (!File.Exists(Path.Combine(Paths.GameRootPath, ".svs-audit-clone")) ||
            Environment.GetEnvironmentVariable("SVS_STAND_EXPLORE_PROBE") != "Inventory")
            throw new InvalidOperationException("The dialogue route requires the isolated field fixture.");
        folder = Path.GetDirectoryName(path)!;
        probe = Assembly.Load("SvsStandSaves").GetType("SvsStand.ExplorationProbe", true)!;
        var harmony = new Harmony("local.svs.audit.dialogue");
        ProgressConfigure(harmony);
        void Watch(Type t, string method, string? pre=null, string? post=null, Type[]? args=null)
        {
            var target=AccessTools.DeclaredMethod(t,method,args) ?? throw new MissingMethodException(t.FullName,method);
            HarmonyMethod? Hook(string? n) => n==null ? null : new HarmonyMethod(typeof(DialogueAudit),n);
            harmony.Patch(target,prefix:Hook(pre),postfix:Hook(post));
        }
        Watch(probe,"FlyCameraRoute",nameof(Begin));
        if(Environment.GetEnvironmentVariable("SVS_STAND_DIALOGUE_SURVEY")!="1")
        {
            Watch(probe,"LateUpdate",nameof(Drive));
            install=() => {
            var mod=Assembly.Load("SvsFix");
            var flight=mod.GetType("SvsFix.FieldFlight",true)!;
            queue=AccessTools.DeclaredMethod(Assembly.Load("SvsStandSaves").GetType("SvsStand.MenuSmoke",true)!,"QueueState");
            members=(IDictionary)AccessTools.Field(flight,"members").GetValue(null)!;
            leader=AccessTools.Field(flight,"leader"); stateOwner=AccessTools.Field(flight,"owner"); active=AccessTools.Field(flight,"active");
            trail=AccessTools.Field(flight,"trail").GetValue(null)!;
            count=AccessTools.Field(trail.GetType(),"count"); distance=AccessTools.Property(trail.GetType(),"Distance");
            log=Open("dialogue.tsv");
            log.WriteLine("seq\tframe\treal_s\tfixed_s\tin_fixed\ttid\tphase\tevent\tmodel\tactor\towner\tbody\tenabled\thierarchy\tstate\tair\tcontrol\tmembers\tpoints\ttrail_m\tx\ty\tz\tax\tay\taz\tvalue\tdetail");
            Watch(typeof(DungeonPartEventAdventure),"CheckStart",nameof(Trigger),nameof(TriggerResult));
            Watch(typeof(DungeonPartEventAdventure),"EventAdventureStart",nameof(AdventureStart));
            Watch(typeof(DungeonMain),"EventStart",nameof(EventStart),nameof(EventResult));
            foreach(var n in new[]{"EventDelegateProgressStart","EventDelegateProgressMapHide","EventDelegateProgressPlayStart",
                "EventDelegateProgressPlayEndMemoryOptimizationWait","EventDelegateProgressDungeonRecovery","EventDelegateUnitPartyRenewal",
                "EventDelegateProgressPlayEnd"}) Watch(typeof(DungeonMain),n,nameof(DelegateStage));
            Watch(typeof(GameAdv),"Run",nameof(QuestRun),args:new[]{typeof(DbQuest)});
            Watch(typeof(Game.ADV.Local.AdvEngineCustom),"EntryScenario",nameof(Scenario));
            Watch(flight,"Bind",post:nameof(Bind));
            Watch(flight,"Reset",nameof(Reset),nameof(ResetDone));
            Watch(flight,"EndFlight",nameof(EndAir));
            Watch(flight,"RunPhysics",nameof(Physical),nameof(PhysicalDone));
            Watch(flight,"ReadAxis",post:nameof(Axis));
            Watch(trail.GetType(),"Start",post:nameof(TrailStart));
            Watch(trail.GetType(),"Record",post:nameof(Record));
            Watch(trail.GetType(),"ClosestAhead",post:nameof(Follow));
            Watch(typeof(MapMoveWalkPad),"DelegateMove",nameof(Walk),nameof(WalkDone));
            Watch(typeof(GameInput),"GetStickL",post:nameof(Stick));
            Watch(typeof(MapMovePoint),"DelegateMove",nameof(Point));
            Watch(flight,"AfterGroundPhysics",post:nameof(NativeFixed));
            InstallDialogueCycle(harmony,flight);
            ProgressInstall(harmony);
            };
        }
        Log.LogInfo("DIALOGUE AUDIT READY");
    }

    private static void Inventory()
    {
        using var quests = Open("quests.tsv");
        quests.WriteLine("quest\tcategory\tevent\ttiming\tlocate\tnext\tnext_data\toccur\taccepted\tachieved\tname");
        for(int i=0;i<DbDataManager.GetQuestMainMax();i++)
        {
            var q=DbDataManager.GetQuestMain(i);
            if(q?.Event?.Locate == null) continue;
            var e=q.Event;
            quests.WriteLine($"{q.IdNumber}\t{q.Category}\t{e.EventID}\t{e.Locate.Timing}\t{string.Join(",",e.Locate.Data)}\t{q.Next.NextType}\t{string.Join(",",q.Next.Data)}\t{DbPlayerCore.IsQuestOccur(q.IdNumber)}\t{DbPlayerCore.IsQuestAccept(q.IdNumber)}\t{DbPlayerCore.IsQuestAchieve(q.IdNumber)}\t{q.Name}");
        }
        using var loc = Open("locators.tsv");
        loc.WriteLine("map\tpoint\tname\tx\ty\tz\tquest\tevent\tvisible\tinteract");
        for(uint i=0;i<RpgCore.GetPointEventCount();i++)
        {
            var point=RpgCore.GetPointEvent(i);
            var l=point?.GetLocatorData();
            if(l==null || point==null) continue;
            var pos=l.position_;
            var q=point.GetEventQuestData();
            loc.WriteLine(string.Create(C,$"{RpgCore.GetDungeonDatabase().IdNumber}\t{l.number_}\t{l.name_}\t{pos.x:F5}\t{pos.y:F5}\t{pos.z:F5}\t{q?.IdNumber}\t{q?.Event?.EventID}\t{MapLocatorTypeSkitEvent.IsView(l,point)}\t{MapLocatorTypeSkitEvent.IsInteract(l,point)}"));
        }
    }

    private static bool Begin(object __instance,DungeonMain __0)
    {
        if(finished || phase.Length!=0 || coldSlot) return false;
        if(Environment.GetEnvironmentVariable("SVS_STAND_SINGLE_SAVE")=="benchmark")
        {
            try {
                Travel();
            } catch(Exception e){Finish(e);}
            return false;
        }
        if((int)AccessTools.Field(probe,"cameraLeg").GetValue(__instance)! < 0) return true;
        field=__0;
        pad=(Gamepad)AccessTools.Field(probe,"cameraPad").GetValue(__instance)!;
        originalEncounters=(bool)AccessTools.Field(probe,"cameraEncounters").GetValue(__instance)!;
        AccessTools.Field(probe,"cameraAudit").SetValue(null,null);
        try {
            Inventory();
            if(Environment.GetEnvironmentVariable("SVS_STAND_DIALOGUE_SURVEY")=="1") {
                Debug.Log("SVS dialogue survey completed"); Finish(null); return false;
            }
            install!(); Stage("setup");
            PrepareEntry();
        } catch(Exception e) { Finish(e); }
        return false;
    }

    private static int Id(UnityEngine.Object? o) => o==null ? 0 : o.GetInstanceID();
    private static object? State(MapUnitBaseComponent? m) => m==null ? null : members[Id(m)];
    private static int Tag(object? s)
    {
        if(s==null)return 0;
        int i=states.IndexOf(s);
        if(i>=0)return i+1;
        states.Add(s); return states.Count;
    }
    private static bool Air(object? s) => s!=null && (bool)active.GetValue(s)!;
    private static bool Live => phase.Length!=0 && !finished;
    private static bool All(bool airborne)
    {
        if(field==null || field.unit_party_list_==null || field.unit_party_list_.Count!=3 || members.Count!=3) return false;
        foreach(var m in field.unit_party_list_) if(State(m) is not {} s || Air(s)!=airborne) return false;
        return true;
    }
    private static void Row(string ev,int model=0,int actor=0,int owner=0,int body=0,CharacterController? cc=null,
        object? state=null,bool control=false,Vector3 aux=default,float value=0,string detail="")
    {
        if(!Live)return;
        var p=cc==null ? Vector3.zero : cc.transform.position;
        log.WriteLine(string.Create(C,$"{++seq}\t{Time.frameCount}\t{Time.realtimeSinceStartupAsDouble:F6}\t{Time.fixedTimeAsDouble:F6}\t{(Time.inFixedTimeStep?1:0)}\t{GetCurrentThreadId()}\t{phase}\t{ev}\t{model}\t{actor}\t{owner}\t{body}\t{(cc!=null && cc.enabled?1:0)}\t{(cc!=null && cc.gameObject.activeInHierarchy?1:0)}\t{Tag(state)}\t{(Air(state)?1:0)}\t{(control?1:0)}\t{members.Count}\t{count.GetValue(trail)}\t{(float)distance.GetValue(trail)!:F6}\t{p.x:F6}\t{p.y:F6}\t{p.z:F6}\t{aux.x:F6}\t{aux.y:F6}\t{aux.z:F6}\t{value:F6}\t{detail}"));
    }
    private static void Member(string ev,MapUnitBaseComponent? m,Vector3 arg=default,float val=0,string detail="")
    {
        if(!Live || m==null)return;
        var u=m.GetRpgUnit(); var s=State(m); var cc=m.GetComponentInChildren<CharacterController>(true);
        if(cc!=null && s!=null)trackedBodies[Id(cc)]=m;
        Row(ev,(int)(u?.GetCharaData()?.BaseModelNum??0),Id(u),Id(m),Id(cc),cc,s,field!=null && m==field.unit_control_,arg,val,detail);
    }
    private static void With(string ev,object? s,float v=0,Vector3 a=default)
    { if(Live && s!=null)Member(ev,(MapUnitBaseComponent?)stateOwner.GetValue(s),a,v); }
    private static void Snapshot(string ev)
    {
        if(field!=null && field.unit_party_list_!=null) foreach(var m in field.unit_party_list_) Member(ev,m);
        foreach(var o in original.Values)
            Row("original",o.model,o.actor,o.owner,o.id,o.body,detail:o.body==null?"destroyed":"alive");
    }
    private static void Stage(string name)
    {
        phase=name; since=Time.realtimeSinceStartupAsDouble;
        Row("phase"); Snapshot("phase.party"); log.Flush();
        ProgressObserve(name);
        Debug.Log($"SVS dialogue stage {name}");
    }
    private static void Packet(float x=0,float y=0,bool up=false,bool down=false,int face=0)
    {
        int px=Mathf.Clamp(Mathf.RoundToInt(128+126*x),1,255), py=Mathf.Clamp(Mathf.RoundToInt(128-126*y),1,255);
        int key=px+(py<<8)+(face<<16)+(up?1<<26:0)+(down?1<<27:0);
        if(key==lastPacket) return;
        lastPacket=key;
        var bytes=new byte[64]; bytes[0]=1; bytes[1]=(byte)px; bytes[2]=(byte)py;
        bytes[3]=bytes[4]=128; bytes[5]=(byte)(down?255:0); bytes[6]=(byte)(up?255:0);
        bytes[8]=(byte)(8|face); bytes[9]=(byte)((up?8:0)|(down?4:0));
        queue.Invoke(null,new object[]{pad,bytes,new FourCC('H','I','D')});
        Row("packet",aux:new Vector3(x,y,face),value:bytes[9]);
    }
    private static void Device()
    {
        var stick=pad.leftStick.ReadValue();
        int face=(pad.buttonSouth.isPressed?32:0)|(pad.buttonEast.isPressed?64:0)|(pad.buttonWest.isPressed?16:0)|(pad.buttonNorth.isPressed?128:0);
        Row("device",aux:new Vector3(stick.x,stick.y,pad.rightTrigger.ReadValue()),value:pad.leftTrigger.ReadValue(),
            detail:$"current={pad.deviceId==Gamepad.current?.deviceId},enabled={pad.enabled},focus={Application.isFocused},face={face}");
    }
    private static void Status()
    {
        field=DungeonMain.GetDungeonMain();
        var status=field==null?"no-field":$"eventEnd={field.IsEventEnd()},ready={field.IsReadyUI()},pause={field.dungeon_pause_},walk={field.walk_start_},part={field.part_base_component_?.GetIl2CppType()?.Name},quest={field.event_db_quest_?.IdNumber},interact={field.ui_interact_kind_now_},battle={field.battle_request_use_||field.IsEncounterBattle()}";
        if(status!=lastStatus) {lastStatus=status; Row("gate",detail:status); Snapshot("gate.party"); log.Flush();}
        Device();
        if(Time.frameCount-lastStatusFrame>=8) {lastStatusFrame=Time.frameCount; Snapshot("sample");}
    }
    private static int Interact()
    {
        var key=DbPlayerCore.GetConfigKeyDungeon(DefDatabase.DungeonKey.INTERACT);
        return FaceBinding(key);
    }
    private static int FaceBinding(DefDatabase.ConfigKey key)
    {
        var stock=key switch {DefDatabase.ConfigKey.BUTTON_DOWN=>"South",DefDatabase.ConfigKey.BUTTON_RIGHT=>"East",
            DefDatabase.ConfigKey.BUTTON_LEFT=>"West",DefDatabase.ConfigKey.BUTTON_UP=>"North",_=>throw new InvalidOperationException($"Interact {key}")};
        var type=Assembly.Load("SvsFix").GetType("SvsFix.GamepadRemapping",true)!;
        var button=Enum.Parse(type.GetNestedType("Button",BindingFlags.Public|BindingFlags.NonPublic)!,stock);
        var assigned=AccessTools.DeclaredMethod(type,"Assigned").Invoke(null,new[]{button})!.ToString();
        Row("binding",detail:$"{key}/{assigned}");
        return assigned switch {"West"=>16,"South"=>32,"East"=>64,"North"=>128,_=>throw new InvalidOperationException(assigned)};
    }
    private static void PrepareEntry()
    {
        RpgPoint? trigger=null;
        for(uint i=0;i<RpgCore.GetPointEventCount();i++){
            var p=RpgCore.GetPointEvent(i);
            if(p?.GetEventQuestData()?.IdNumber==routeQuest){trigger=p;break;}
        }
        if(trigger==null)throw new InvalidOperationException("The saved story locator is inactive.");
        var loc=trigger.GetLocatorData();
        quest=trigger.GetEventQuestData(); marker=loc.position_;
        var shape=MapLocatorTypeSkitEvent.GetData(loc).collider_start_;
        Row("locator",aux:marker,value:quest.IdNumber,detail:$"{loc.name_}|{quest.Category}|event={quest.Event.EventID}|next={quest.Next.NextType}|visible={MapLocatorTypeSkitEvent.IsView(loc,trigger)}|interact={MapLocatorTypeSkitEvent.IsInteract(loc,trigger)}|shape={shape?.type_},r={shape?.radius_},h={shape?.height_},size={shape?.size_},center={shape?.center_position_}");
        faceInteract=Interact();
        if(storyBattle) {
            PrepareGroundEntry(loc.quaternion_*Vector3.forward,shape?.size_??Vector3.zero,shape?.radius_??0);
            return;
        }
        var type=Assembly.Load("SvsFix").GetType("SvsFix.FieldFlight",true)!;
        var ceiling=AccessTools.DeclaredMethod(type,"ColumnCeiling").CreateDelegate<Func<Vector3,float,float,float,float>>();
        var rise=AccessTools.DeclaredMethod(type,"Rise").CreateDelegate<Func<Vector3,float,float,float>>();
        var body=field.unit_control_.GetComponentInChildren<CharacterController>(true);
        float radius=body.radius, head=body.bounds.max.y-body.transform.position.y;
        float best=float.PositiveInfinity;
        float dist=Mathf.Max(7f,.5f*Mathf.Max(shape?.size_.x??0,shape?.size_.z??0)+2.5f);
        Vector3 outside=loc.quaternion_*Vector3.forward;
        for(int angle=0;angle<360;angle+=15)
        {
            var dir=Quaternion.Euler(0,angle,0)*outside;
            var pos=marker+dir*dist;
            float cost=0; bool good=true;
            for(int j=0;j<=8;j++){
                var test=pos-dir*(dist*j/8f);
                if(!Physics.Raycast(test+Vector3.up*3,Vector3.down,out var hit,6f,FloorMask,QueryTriggerInteraction.Ignore) || hit.normal.y<.85f)
                {good=false;break;}
                var feet=hit.point; var top=feet+Vector3.up*(head-radius);
                if(ceiling(feet,feet.y,radius,head+2)<feet.y+head+.8f ||
                    rise(top,radius,.1f)<.09f || rise(top+Vector3.up*.27f,radius,.1f)<.09f ||
                    rise(top+Vector3.up*.56f,radius,.1f)<.09f){good=false;break;}
                cost+=Mathf.Abs(hit.point.y-marker.y);
                if(j==0)pos.y=hit.point.y;
            }
            if(!good || cost>=best)continue;
            best=cost; start=pos+Vector3.up*.06f;
        }
        if(float.IsPositiveInfinity(best))throw new InvalidOperationException("No flat approach at the locator.");
        float yaw=Quaternion.LookRotation(Vector3.ProjectOnPlane(marker-start,Vector3.up)).eulerAngles.y;
        field.TeleportPosition(start,yaw,true); Packet(); Row("spawn",aux:start,value:yaw);
    }
    static partial void PrepareGroundEntry(Vector3 forward,Vector3 size,float radius);
    private static void Aim(Vector3 direction,int face=0)
    {
        var cam=field.map_camera_collision_.camera_;
        var forward=Vector3.ProjectOnPlane(cam.transform.forward,Vector3.up).normalized;
        var right=Vector3.Cross(Vector3.up,forward);
        direction=Vector3.ProjectOnPlane(direction,Vector3.up).normalized;
        Packet(Vector3.Dot(direction,right),Vector3.Dot(direction,forward),face:face);
    }
    private static bool Drive()
    {
        bool? allowOriginal=null;
        try { DlcFrame(ref allowOriginal); }
        catch(Exception e){Finish(e);return false;}
        if(allowOriginal.HasValue)return allowOriginal.Value;
        if(coldSlot){
            try { ProgressBoot(ref allowOriginal); }
            catch(Exception e){Finish(e);return false;}
            if(allowOriginal.HasValue)return allowOriginal.Value;
        }
        if(!Live && !finished && !waitingForMap && Environment.GetEnvironmentVariable("SVS_STAND_SINGLE_SAVE")=="benchmark" &&
            Time.realtimeSinceStartupAsDouble>Math.Max(nextBoot,29)){
            nextBoot=Time.realtimeSinceStartupAsDouble+1;
            try{
                var world=WorldManager.GetWorldManager();
                var dungeon=DungeonMain.GetDungeonMain();
                bool ready=RpgCore.IsReadyWorldSystem();
                var part=DbPlayerCore.GetNowGamePartID();
                bool eligible=DbPlayerCore.IsQuestOccur(1150);
                Debug.Log($"SVS dialogue boot part={part} world={world?.GetControlPart()} worldReady={ready} dungeon={dungeon!=null} eligible={eligible} title={TitleManager.GetTitleManager()!=null}");
                if(TitleManager.GetTitleManager()==null && dungeon==null && eligible && (world!=null || part==GamePartID.BASE || part==GamePartID.WORLD)){
                    Travel(); return false;
                }
                if(Time.realtimeSinceStartupAsDouble>68 && dungeon==null)throw new TimeoutException($"No loadable field: {part}, quest 1150={eligible}");
            } catch(Exception e){Finish(e);return false;}
        }
        if(waitingForMap && !finished){
            try{
                var now=Time.realtimeSinceStartupAsDouble;
                if(now-mapSince>60)throw new TimeoutException("Loading map 103001");
                var d=DungeonMain.GetDungeonMain();
                if(d!=null && d.IsReadyUI() && d.IsEventEnd() && d.unit_control_!=null &&
                    RpgCore.GetDungeonDatabase()?.IdNumber==103001 && MapManager.GetMapPlay()?.folder_path_assets_?.Contains("/1300/")==true) {
                    if(mapReadyAt==0)mapReadyAt=now;
                    if(now-mapReadyAt>.9){
                        waitingForMap=false; field=d; originalEncounters=field.GetEncounter();
                        pad=InputSystem.AddDevice("DualSenseGamepadHID","SVS story input",null)?.TryCast<Gamepad>()
                            ?? throw new InvalidOperationException("DualSense creation failed.");
                        pad.MakeCurrent(); install!(); Stage("load"); Packet();
                    }
                } else mapReadyAt=0;
            } catch(Exception e){Finish(e);}
            return false;
        }
        if(!Live)return !finished;
        try { Tick(); } catch(Exception e){Finish(e);}
        return false;
    }
    private static void Travel()
    {
        waitingForMap=true; mapSince=Time.realtimeSinceStartupAsDouble;
        if(DungeonMain.GetDungeonMain()!=null && RpgCore.GetDungeonDatabase()?.IdNumber==103001)return;
        uint entrance=0;
        for(int i=0;i<DbDataManager.GetDungeonTravelMax();i++){
            var t=DbDataManager.GetDungeonTravel(i);
            if(t.DungeonID==103001){entrance=t.Locate;break;}
        }
        bool ok=RpgCore.ShiftRpgDungeon(103001,entrance,false,null,false);
        Debug.Log($"SVS dialogue travel dungeon=103001 entrance={entrance} accepted={ok}");
        if(!ok)throw new InvalidOperationException("Forest travel failed.");
    }
    private static void Tick()
    {
        if(!storyBattle || phase=="load" || phase=="setup" || phase=="approach")Status();
        SampleDialogueCycle();
        bool handled=false;
        ProgressTick(ref handled);
        if(handled)return;
        double now=Time.realtimeSinceStartupAsDouble, dt=now-since;
        if(phase=="load" && !fieldInventory && field!=null && RpgCore.GetDungeonDatabase()?.IdNumber==103001){
            Inventory(); fieldInventory=true;
            Debug.Log($"SVS dialogue forest map=103001 {MapManager.GetMapPlay()?.folder_path_assets_}");
        }
        double phaseLimit=phase=="dialogue"?100:phase=="return"?50:25;
        bool placementReady=true;
        if(phase=="load" && fieldInventory && field!=null) CheckPlacementReady(ref placementReady);
        CheckCreaturePlacement(ref placementReady,ref phaseLimit);
        if(dt>phaseLimit) throw new TimeoutException($"{phase}, last {lastStatus}, lines={lines}");
        switch(phase)
        {
            case "load" when lastStatus.Contains("part=DungeonPartHelpPlay"):
                int press=(int)(dt/.18)%6;
                Packet(face:press==0?32:press==3?64:0);
                if(dt>5 && now-lastHelp>1){
                    var help=UnityEngine.Object.FindObjectOfType<Game.UI.GameUiHelp>();
                    Row("setup.help",detail:$"visible={help!=null},running={help?.IsRunning()}");
                    if(help!=null && help.IsRunning())help.Close(false);
                    lastHelp=now;
                }
                break;
            case "load" when fieldInventory && placementReady && field!=null && field.IsEventEnd() && field.IsReadyUI() &&
                (storyBattle ? field.unit_control_?.GetRpgUnit()!=null : All(false)) && dt>.9:
                originalEncounters=field.GetEncounter();
                if(!storyBattle)field.SetEncounter(false);
                Stage("setup"); PrepareEntry(); break;
            case "setup" when dt>.7 && All(false):
                foreach(var m in field.unit_party_list_){
                    var cc=m.GetComponentInChildren<CharacterController>(true); var u=m.GetRpgUnit();
                    partyOwners.Add(Id(m));
                    original[Id(cc)]=((int)u.GetCharaData().BaseModelNum,Id(u),Id(m),Id(cc),cc);
                }
                Stage("takeoff"); Packet(up:true); break;
            case "takeoff" when All(true) && field.unit_control_.GetPosition().y>start.y+.52f:
                Stage("approach"); Aim(marker-field.unit_control_.GetPosition()); break;
            case "approach":
                var delta=Vector3.ProjectOnPlane(marker-field.unit_control_.GetPosition(),Vector3.up);
                int interact=delta.magnitude<4 && (int)(dt/.17)%2==0?faceInteract:0;
                if(delta.magnitude>.25f) Aim(delta,interact); else Packet(face:interact);
                if(Time.frameCount%12==0)Member("approach",field.unit_control_,marker,delta.magnitude);
                break;
            case "dialogue":
                ReadPage();
                if(acceptedAt!=0 && field!=null && field.IsEventEnd() && now-acceptedAt>.4 && (lines>0 || dt>5)) {
                    Stage("return"); Packet(.8f); break;
                }
                bool challenge=dt<3.0 || (lines>0 && now-lineAt<1.6);
                TestPageInput(now,ref challenge);
                bool advance=lines>0 ? now-lineAt>1.3 : dt>5;
                bool alternate=lines>0 ? now-lastPageAt>4 : dt>9;
                int confirm=advance && (int)(dt/.18)%2==0 ? (alternate && (int)(dt/.36)%2==0?64:32) : 0;
                Packet(.8f,up:challenge,face:confirm);
                break;
            case "return" when field!=null && field.IsEventEnd() && field.IsReadyUI() && All(false):
                field.SetEncounter(false); Stage("ground"); Packet(.8f); break;
            case "ground" when dt>1.15: Stage("neutral"); Packet(); break;
            case "neutral" when dt>.3: Stage("retakeoff"); Packet(up:true); break;
            case "retakeoff" when All(true) && dt>.5: Stage("reflight"); Packet(-.9f); break;
            case "reflight" when dt>1.25: Stage("land"); Packet(down:true); break;
            case "land" when dt>.35 && All(false): Stage("landed"); Packet(); break;
            case "landed" when dt>.35: Stage("finished"); Finish(null); break;
        }
    }
    static partial void ReleasePlacementText();
    private static void Finish(Exception? error)
    {
        if(finished)return;
        if(error!=null){Row("failure",detail:error.ToString().Replace('\n',' ').Replace('\r',' ')); Debug.LogError($"SVS dialogue failed: {error}");}
        else if(Live)Debug.Log("SVS dialogue route completed");
        finished=true; phase=""; log?.Dispose();
        bool deferred=false;
        DeferTitleExit(error,ref deferred);
        if(!deferred)ProgressClose();
        if(field!=null)field.SetEncounter(originalEncounters);
        if(pad!=null)InputSystem.RemoveDevice(pad);
        if(!deferred){
            try { if(error==null)ReleasePlacementText(); }
            finally { Application.Quit(); }
        }
    }

    private static void Trigger(MapColliderComponent __1,MapUnitBaseComponent __2,out bool __state)
    {
        __state=Live && phase=="approach" && __1!=null && __1.locator_type_?.number_==routeMarker;
        if(__state)Member("trigger.before",__2,detail:__1.locator_type_.name_+"|"+__1.collider_type_);
    }
    private static void TriggerResult(bool __result,bool __state){if(__state)Row("trigger.after",value:__result?1:0);}
    private static void AdventureStart(DbQuest __1){if(Live)Row("adventure.start",value:__1.IdNumber);}
    private static void EventStart(DbQuest __0)
    {
        if(!Live)return;
        Row("event.before",value:__0.IdNumber,detail:$"{__0.Category}|{__0.Event.EventID}|{__0.Next.NextType}");
        ProgressObserve("event-entry");
        Snapshot("entry.party");
    }
    private static void EventResult(bool __result,DbQuest __0)
    {
        if(!Live)return;
        Row("event.after",value:__result?1:0,detail:field.IsEventEnd().ToString());
        if(__result && __0.IdNumber==quest?.IdNumber && phase=="approach"){
            acceptedAt=Time.realtimeSinceStartupAsDouble; Stage("dialogue");
            if(storyBattle)Packet(); else Packet(.8f,up:true);
        }
    }
    private static readonly HashSet<string> delegates = new();
    private static void DelegateStage(MethodBase __originalMethod)
    { if(Live && delegates.Add(__originalMethod.Name)){Row("event.delegate",detail:__originalMethod.Name); Snapshot("delegate.party");} }
    private static void QuestRun(DbQuest __0){if(Live)Row("adv.quest",value:__0.IdNumber,detail:__0.Event.EventID.ToString());}
    private static void Scenario(uint __0){if(Live)Row("adv.scenario",value:__0);}
    private static void ReadPage()
    {
        if(storyBattle && (story==null || !story.IsRunning()) && Time.frameCount%4==0) {
            foreach(var candidate in UnityEngine.Object.FindObjectsOfType<GameAdv>())
                if(candidate.IsRunning()){story=candidate;break;}
        } else if(story==null && Time.frameCount%4==0)story=UnityEngine.Object.FindObjectOfType<GameAdv>();
        if(story==null || !story.IsRunning())return;
        if(observedScenario!=story.ScenarioNo){observedScenario=story.ScenarioNo; lastLine=""; Row("adv.running",value:observedScenario);}
        if(talk==null && Time.frameCount%4==0)talk=UnityEngine.Object.FindObjectOfType<AdvTalk>();
        if(talk!=null && talk.isActiveAndEnabled && talk.IsSetup()){
            var body=talk.GetStringBody();
            if(Time.frameCount%30==0)Row("adv.ui",value:body?.Length??0,detail:$"scenario={story.ScenarioNo},talk={Id(talk)},open={talk.IsFlagOpen()}");
            Line(body);
        }
    }
    private static void Line(string? str)
    {
        if(!Live || phase!="dialogue" || string.IsNullOrWhiteSpace(str))return;
        uint hash=2166136261;
        foreach(char c in str)hash=unchecked((hash^c)*16777619);
        string key=hash.ToString("x8");
        if(lastLine==key)return;
        lastLine=key;
        lastPageAt=Time.realtimeSinceStartupAsDouble;
        if(lines++==0)lineAt=lastPageAt;
        Row("dialogue.line",value:str.Length,detail:$"AdvTalk.GetStringBody|{key}");
        if(storyBattle)log.Flush();
    }
    private static void Bind(MapUnitBaseComponent __0,bool __3)
    { if(Live && __0!=null && State(__0) is {} s && !states.Contains(s))Member("bind",__0,val:__3?1:0); }
    private static void Reset(out bool __state)
    {__state=Live && members.Count>0; if(__state){Row("reset.before");Snapshot("reset.party");}}
    private static void ResetDone(bool __state){if(__state)Row("reset.after");}
    private static void EndAir(object __instance){if(Live && Air(__instance))With("endflight",__instance);}
    private static void Physical(object __instance){if(Live)physical=__instance;}
    private static void PhysicalDone(bool __result){With("physics",physical,__result?1:0);physical=null;}
    private static void Axis(float __result)=>With("axis",physical,__result);
    private static void TrailStart(Vector3 __0){if(Live)With("trail.start",leader.GetValue(null),a:__0);}
    private static void Record(Vector3 __0)=>With("trail.record",physical,a:__0);
    private static void Follow(float __result)=>With("trail.follow",physical,__result);
    private static void Walk(MapUnitBaseComponent __0){if(Live)walker=__0;}
    private static void WalkDone(){walker=null;}
    private static void Stick(Vector2 __result){if(walker!=null)Member("stick",walker,new Vector3(__result.x,0,__result.y));}
    private static void Point(MapMovePoint __instance,MapUnitBaseComponent __0)
    {
        if(Live && __0!=null && (partyOwners.Contains(Id(__0)) || State(__0)!=null))
            Member("ai.point",__0,__instance.point_goal_);
    }
    private static void NativeFixed(MapUnitCollisionCharacterControllerComponent __0)
    {
        if(!Live)return;
        var cc=__0.character_controller_;
        int id=Id(cc); if(id==0)return;
        if(trackedBodies.TryGetValue(id,out var m) && m!=null)Member("capsule.fixed",m);
    }
}

using System;
using System.IO;
using UnityEngine;
using HarmonyLib;
using SDU;
using SDU.PlatformPC;

// Stand-only UI test. Drive Unity keyboard state, not the Lua callback.
public sealed partial class DialogueAudit {
    static double nextView;
    static bool LookoutTick(double t){
        if(t>30)throw new TimeoutException("lookout");
        if(reported.Contains("return")){
            if(t>11 && WorldManager.GetWorldManager()!=null && RpgCore.IsReadyWorldSystem() && DungeonMain.GetDungeonMain()==null){
                Check("world ready");Check("done");Finish(null);
            }
            return true;
        }
        bool move=(t>2.65 && t<3.12)||(t>5.05 && t<5.4)||(t>6.65 && t<7.05)||(t>7.95 && t<8.35);
        Packet(x:move?.82f:0);
        foreach(double start in new[]{2.0,6.1,7.25}){
            if(t>=start && reported.Add("press"+start))PressPanel(true);
            if(t>=start+.28 && reported.Add("release"+start))PressPanel(false);
        }
        if(t>=nextView && field!=null && field.unit_control_!=null && Camera.main!=null){
            nextView=t+.064;
            var u=field.unit_control_;
            var a=u.GetRpgUnit()?.GetModelAnimator();
            var q=Camera.main.transform.rotation;
            var p=u.GetPosition();
            string clip="-";
            if(a!=null)foreach(var row in a.GetCurrentAnimatorClipInfo(0))if(row.clip!=null && row.weight>.4f)clip=row.clip.name;
            Check(FormattableString.Invariant($"view {t:F3} {u.GetRpgUnit()?.GetCharaID()} {p.x:F4} {p.y:F4} {p.z:F4} {q.x:F5} {q.y:F5} {q.z:F5} {q.w:F5} {u.IsPause()} {pad.leftStick.ReadValue().x:F3} {clip}"));
        }
        if(t>4.05 && reported.Add("shot"))ScreenCapture.CaptureScreenshot(Path.Combine(folder,"vista.png"));
        if(t>9.2 && reported.Add("return")){
            if(!RpgCore.ShiftRpgWorld())throw new InvalidOperationException("world");
            Check("leave field");
        }
        return true;
    }
    static TaskHandle? watchSave;
    static double watchAt,watchChoice;
    static int watchStep;
    static bool WatchTick(double t){
        if(t>54)throw new TimeoutException("Watch duty save");
        if(t<1.6 || t<watchAt)return true;
        int cycles=Case=="watchpay"?3:1;
        if(watchStep==0 || watchStep==2*cycles+1){
            var label=watchStep==0?"before":"after";
            Check($"stock {label} {DbPlayerCore.GetHaveItemStock(200502)}");
            ScreenCapture.CaptureScreenshot(Path.Combine(folder,label+".png"));
            watchStep++;watchAt=t+.65;return true;
        }
        if(watchStep<=2*cycles){
            PressPanel(watchStep++%2==1);
            watchAt=t+.45;return true;
        }
        if(Case=="watchback"){
            if(reported.Add("watch-world")){
                if(!RpgCore.ShiftRpgWorld())throw new InvalidOperationException("World transition");
                Check("leave field");watchAt=t+1.5;return true;
            }
            if(WorldManager.GetWorldManager()!=null && RpgCore.IsReadyWorldSystem() && DungeonMain.GetDungeonMain()==null){
                Check("world ready");Check("done");Finish(null);
            }
            return true;
        }
        if(watchSave==null){
            Check("save start");
            watchSave=GameSaveUtility.StartListSave()??throw new InvalidOperationException("No list save task");
            watchAt=t+1.6;return true;
        }
        if(watchChoice==0 && !watchSave.Finish){
            var ui=UnityEngine.Object.FindObjectOfType<GameSaveInterface>();
            if(ui?.SaveList!=null){
                for(int i=0;i<(int)ui.NodesLength;i++){
                    var node=ui.GetNode(i);
                    if(node==null || node.IsKindNone || node.Kind!=(uint)SaveInterface.EnumKind.kNewSave)continue;
                    ui.SaveList.SetSelect(i);
                    ui.select_=ui.SaveList.Select;
                    ui.select_no_=checked((uint)ui.select_);
                    if(ui.select_!=i)throw new InvalidDataException("Save selection");
                    ui.Decision();watchChoice=t;Check("save new "+i);break;
                }
            }
        }
        if(watchChoice>0 && !watchSave.Finish && t-watchChoice>.45)
            Packet(face:(int)((t-watchChoice)/.23)%4==0?32:0);
        if(!watchSave.Finish)return true;
        if(watchSave.ExitCode!=ExitCode.Complete)throw new IOException("Manual save "+watchSave.ExitCode);
        Packet(face:0);Check("saved");Check("done");Finish(null);return true;
    }
    static double patrolNext;
    static int nativeTicks;
    static MapUnitBaseComponent? watching;
    static void NativeUpdate(MapUnitBaseComponent __instance,bool __runOriginal){
        if(__runOriginal && watching!=null && watching==__instance)nativeTicks++;
    }
    static void EnemyUpdate(MapUnitTypeEnemyComponent __instance,bool __runOriginal){
        if(__runOriginal && watching!=null && watching==__instance.unit_base_)nativeTicks++;
    }
    static bool PatrolTick(double t){
        if(Case=="patrolnpc" && !reported.Contains("visit") && t>.4){
            for(uint i=0;i<RpgCore.GetPointNpcCount();i++){
                var point=RpgCore.GetPointNpc(i);
                if(point==null || !point.IsNpcTalkExist() || point.GetLocatorData()==null)continue;
                var dest=point.GetLocatorData().position_-Vector3.forward*2.7f;
                field.TeleportPosition(dest,0,true);
                Check("visit "+dest);reported.Add("visit");break;
            }
        }
        if(reported.Add("watch")){
            var npcCase=Case=="patrolnpc";
            new Harmony("svs.audit.patrol").Patch(AccessTools.DeclaredMethod(npcCase?typeof(MapUnitBaseComponent):typeof(MapUnitTypeEnemyComponent),"Update"),
                postfix:new HarmonyMethod(typeof(DialogueAudit),npcCase?nameof(NativeUpdate):nameof(EnemyUpdate)));
        }
        if(t>=6.35 && reported.Add("press"))PressPanel(true);
        if(t>=6.72 && reported.Add("release"))PressPanel(false);
        if(t>=patrolNext){
            patrolNext=t+.1;
            bool npc=Case=="patrolnpc";
            var n=npc?RpgCore.GetListRpgUnitNpcMax():RpgCore.GetListRpgUnitEnemyMax();
            for(int i=0;i<n;i++){
                var u=npc?RpgCore.GetListRpgUnitNpcUnit(i):RpgCore.GetListRpgUnitEnemyUnit(i);
                if(u==null || !u.gameObject.activeInHierarchy)continue;
                var body=field.UnitGetRpgUnitToMapUnit(u)??u.GetComponentInParent<MapUnitBaseComponent>();
                var p=u.transform.position;
                watching=body;
                Check(FormattableString.Invariant($"patrol {t:F3} {i} {u.GetCharaID()} {p.x:F4} {p.y:F4} {p.z:F4} native {nativeTicks} pause {body?.IsPause()} root {body?.transform.position}"));
                break;
            }
        }
        if(t>9){Check("done");Finish(null);}
        return true;
    }
    static int panelStep;
    static double panelNext;
    static bool originalEnglish;
    static bool language(bool? target=null){
        var type=System.Reflection.Assembly.Load("SvsFix").GetType("SvsFix.ModMenuText",true)!;
        bool Read()=>(bool)AccessTools.PropertyGetter(type,"English").Invoke(null,null)!;
        if(target.HasValue && Read()!=target.Value){
            var entry=AccessTools.Field(type,"language").GetValue(null)!;
            var config=AccessTools.PropertyGetter(entry.GetType(),"ConfigFile").Invoke(entry,null)!;
            var auto=AccessTools.Property(config.GetType(),"SaveOnConfigSet");
            var before=auto.GetValue(config);
            auto.SetValue(config,false);
            try{AccessTools.DeclaredMethod(type,"Toggle").Invoke(null,null);}
            finally{auto.SetValue(config,before);}
        }
        Check("english "+Read());
        return Read();
    }
    static void PressPanel(bool down,bool second=false){
        var k=UnityEngine.InputSystem.Keyboard.current??throw new InvalidOperationException("Keyboard");
        var bytes=new byte[k.stateBlock.alignedSizeInBytes];
        int key=(int)(second?UnityEngine.InputSystem.Key.F2:UnityEngine.InputSystem.Key.F1);
        if(down)bytes[key/8]|=(byte)(1<<(key%8));
        var queue=AccessTools.DeclaredMethod(System.Reflection.Assembly.Load("SvsStandSaves").GetType("SvsStand.MenuSmoke",true)!,"QueueState");
        queue.Invoke(null,new object?[]{k,bytes,null});
        Check($"f{(second?2:1)} {down} focus {Application.isFocused}");
    }
    static bool PanelTick(double t){
        if(t<panelNext || t<1)return true;
        void Shot(string name){
            Check("shot "+name);
            ScreenCapture.CaptureScreenshot(Path.Combine(folder,name+".png"));
        }
        panelNext=t+.42;
        var streak=Environment.GetEnvironmentVariable("SVS_LIVE_STREAK");
        if(streak=="legacy" || streak=="upgrade" || streak=="resume"){
            int step=panelStep++;
            int clicks=streak=="legacy"?2:streak=="upgrade"?3:1;
            if(step==0)Shot("before");
            else if(step<=clicks*2)PressPanel(step%2==1);
            else if(step==clicks*2+1)Shot("after");
            else if(streak!="legacy" && step<=clicks*2+5)PressPanel(step%2==0,step<=clicks*2+3);
            else {Check("done");Finish(null);}
            return true;
        }
        switch(panelStep++){
            case 0:originalEnglish=language();language(false);break;
            case 1:Shot("ru");break;
            case 2:PressPanel(true);break;
            case 3:PressPanel(false);language(true);break;
            case 4:Shot("en");break;
            case 5:case 7:case 9:case 12:case 15:PressPanel(true);break;
            case 6:case 8:case 10:case 13:case 16:PressPanel(false);break;
            case 11:Shot("after-disable");break;
            case 14:Shot("after-close");break;
            case 17:language(originalEnglish);DevInput(true);break;
            case 18:case 20:
                DevInput(false);
                var menu=System.Reflection.Assembly.Load("SvsFix").GetType("SvsFix.ModMenu",true)!;
                Check("menu "+AccessTools.PropertyGetter(menu,"IsOpen").Invoke(null,null));
                break;
            case 19:DevInput(true);break;
            case 21:Check("done");Finish(null);break;
        }
        return true;
    }
}

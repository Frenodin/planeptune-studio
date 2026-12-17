using System;
using System.IO;
using System.Reflection;
using System.Runtime.InteropServices;
using HarmonyLib;
using UnityEngine;
using UnityEngine.InputSystem;

public sealed partial class DialogueAudit
{
    private static readonly bool roomTest=Environment.GetEnvironmentVariable("SVS_AUDIT_DEVROOM")=="1";
    private static int roomStep;
    private static double roomAt;
    private static double gatePhotoAt,galleryPhotoAt;
    private static bool gateCaptured;
    private static float fieldTimeScale;
    private static Vector3 groundPosition,entryPosition;
    private static Key roomKey;
    private static Keyboard? roomKeyboard;
    private static Func<bool>? airborne;
    private static MethodInfo? roomQueue;
    [StructLayout(LayoutKind.Sequential)] private struct RoomRect { public int Left,Top,Right,Bottom; }
    [DllImport("user32.dll",CharSet=CharSet.Unicode)] private static extern IntPtr FindWindowEx(IntPtr parent,IntPtr after,string cls,string? title);
    [DllImport("user32.dll")] private static extern uint GetWindowThreadProcessId(IntPtr window,out uint process);
    [DllImport("user32.dll")] private static extern bool GetClientRect(IntPtr window,out RoomRect rect);
    [DllImport("user32.dll",EntryPoint="PostMessageW")] private static extern bool PostRoomMouse(IntPtr window,uint message,IntPtr flags,IntPtr point);
    private static void BackButton(bool down)
    {
        IntPtr window=IntPtr.Zero;
        while((window=FindWindowEx(IntPtr.Zero,window,"UnityWndClass",null))!=IntPtr.Zero) {
            GetWindowThreadProcessId(window,out uint process);
            if(process!=Environment.ProcessId)continue;
            if(!GetClientRect(window,out var rect))break;
            int x=(Screen.width-63)*(rect.Right-rect.Left)/Screen.width, y=16*(rect.Bottom-rect.Top)/Screen.height;
            var point=new IntPtr((y<<16)|x);
            if(down)PostRoomMouse(window,0x0200,IntPtr.Zero,point);
            if(PostRoomMouse(window,down?0x0201u:0x0202u,down?new IntPtr(1):IntPtr.Zero,point))return;
            break;
        }
        throw new InvalidOperationException("The private game's Back button could not receive the mouse event");
    }
    private static void RoomKey(Key value)
    {
        if(roomKey==value)return;
        var bytes=new byte[roomKeyboard!.stateBlock.alignedSizeInBytes];
        if(value!=Key.None)bytes[(int)value/8]=(byte)(1<<((int)value%8));
        roomQueue!.Invoke(null,new object?[]{roomKeyboard,bytes,null});
        roomKey=value;
    }
    private static void NextRoomStep(string result)
    {
        Notice("room.step",roomStep+"|"+result);
        roomStep++;roomAt=Time.realtimeSinceStartupAsDouble;
    }
    private static bool HasExhibits(GameObject? gallery)
    {
        var group=gallery?.transform.Find("Exhibits");
        var camera=gallery?.GetComponentInChildren<Camera>();
        return group!=null && group.childCount==4 && group.GetComponentsInChildren<Renderer>(false).Length>=5 &&
            camera!=null && camera.targetTexture!=null && camera.targetTexture.IsCreated() && Time.timeScale==0;
    }
    private static void CheckRoomEntrance(DungeonMain? d)
    {
        double now=Time.realtimeSinceStartupAsDouble, elapsed=now-roomAt;
        if(roomStep>0 && elapsed>18)throw new TimeoutException("Developer room step "+roomStep+
            " pos="+d?.unit_control_?.GetPosition()+" keyboard="+roomKeyboard?.pageUpKey?.isPressed+" focus="+Application.isFocused);
        if(d?.unit_control_==null || RpgCore.GetDungeonDatabase()?.IdNumber!=102001) {
            bool canTravel=d!=null && d.IsReadyUI() && d.IsEventEnd() || DbPlayerCore.GetNowGamePartID()==GamePartID.WORLD && RpgCore.IsReadyWorldSystem();
            if(!placementTravelled && canTravel) {
                if(!RpgCore.ShiftRpgDungeon(102001,1,false,null,false))throw new InvalidOperationException("Forest travel declined");
                placementTravelled=true;
            }
            return;
        }
        var body=d.unit_control_.GetComponentInChildren<CharacterController>(true);
        if(body==null || !body.enabled || !body.gameObject.activeInHierarchy)return;
        var gate=GameObject.Find("Planeptune Studio · Forest entrance");
        var gallery=GameObject.Find("Planeptune Studio · Gallery");
        var pos=body.transform.position;
        if(d.IsEncounterBattle())throw new InvalidOperationException("Unexpected encounter");
        switch(roomStep) {
            case 0:
                if(gate==null || !d.IsReadyUI() || !d.IsEventEnd() || d.part_base_component_!=null || d.walk_start_)return;
                if(gatePhotoAt==0) {
                    roomKeyboard=Keyboard.current??throw new InvalidOperationException("No game keyboard");
                    roomQueue=AccessTools.DeclaredMethod(Assembly.Load("SvsStandSaves").GetType("SvsStand.MenuSmoke",true)!,"QueueState");
                    airborne=AccessTools.PropertyGetter(Assembly.Load("SvsFix").GetType("SvsFix.FieldFlight",true)!,"LeaderAirborne").CreateDelegate<Func<bool>>();
                    field=d; originalEncounters=field.GetEncounter(); field.SetEncounter(false); fieldTimeScale=Time.timeScale;
                    gatePhotoAt=now;return;
                }
                if(now-gatePhotoAt<1)return;
                if(!gateCaptured) {
                    float approach=Vector3.ProjectOnPlane(gate.transform.position-pos,Vector3.up).magnitude;
                    if(approach<3 || approach>5) throw new InvalidOperationException("Unexpected distance from playable arrival "+approach);
                    ScreenCapture.CaptureScreenshot(Path.Combine(folder,"Вход в лесу.png"));
                    Notice("room.arrival",CreaturePosition(pos)); gateCaptured=true;return;
                }
                if(now-gatePhotoAt<1.6)return;
                var direction=Vector3.ProjectOnPlane(gate.transform.position-pos,Vector3.up);
                if(direction.magnitude>.4f) {
                    if(now-gatePhotoAt>8)throw new TimeoutException("Walk to the entrance "+CreaturePosition(pos));
                    var forward=Vector3.ProjectOnPlane(d.map_camera_collision_.camera_.transform.forward,Vector3.up).normalized;
                    float x=Vector3.Dot(direction,Vector3.Cross(Vector3.up,forward)),z=Vector3.Dot(direction,forward);
                    RoomKey(Mathf.Abs(x)>Mathf.Abs(z)?(x>0?Key.D:Key.A):(z>0?Key.W:Key.S));return;
                }
                RoomKey(Key.None); NextRoomStep("walked under the ring");
                break;
            case 1:
                if(elapsed<1)return;
                if(gallery!=null || airborne!() || Math.Abs(pos.y)>.6f ||
                    Vector3.ProjectOnPlane(pos-gate!.transform.position,Vector3.up).magnitude>1.1f)
                    throw new InvalidOperationException("Ground bypass or unsupported start position "+pos);
                groundPosition=pos;
                RoomKey(Key.F8); NextRoomStep("ground closed; F8 down");break;
            case 2:
                if(gallery==null)return;
                RoomKey(Key.None); NextRoomStep("F8 opened");break;
            case 3:
                if(!HasExhibits(gallery))return;
                NextRoomStep("camera and three exhibits");break;
            case 4:
                if(elapsed<.65)return;
                if(galleryPhotoAt==0) {
                    var cam=gallery!.GetComponentInChildren<Camera>();
                    Notice("room.camera",CreaturePosition(cam.transform.position)+"|renderers="+gallery.GetComponentsInChildren<Renderer>(false).Length);
                    ScreenCapture.CaptureScreenshot(Path.Combine(folder,"Комната в игре.png"));
                    galleryPhotoAt=now;return;
                }
                if(now-galleryPhotoAt<.5)return;
                RoomKey(Key.F8); NextRoomStep("F8 exit");break;
            case 5:
                if(gallery!=null)return;
                RoomKey(Key.None);
                if(Time.timeScale!=fieldTimeScale || Vector3.Distance(pos,groundPosition)>.75f)throw new InvalidOperationException("F8 return state "+pos);
                NextRoomStep("returned on foot");break;
            case 6:
                if(elapsed<.75)return;
                RoomKey(Key.PageUp); NextRoomStep("flight input");break;
            case 7:
                if(gallery==null)return;
                RoomKey(Key.None); entryPosition=pos;
                if(!airborne!() || pos.y-groundPosition.y<1.78f)throw new InvalidOperationException("Room opened without physical flight "+pos);
                NextRoomStep("airborne portal "+CreaturePosition(pos));break;
            case 8:
                if(!HasExhibits(gallery))return;
                BackButton(true); NextRoomStep("portal room rendered; Back mouse down");break;
            case 9:
                if(elapsed<.15)return;
                BackButton(false); NextRoomStep("Back mouse up");break;
            case 10:
                if(gallery!=null)return;
                if(Time.timeScale!=fieldTimeScale || Vector3.Distance(pos,entryPosition)>.7f)throw new InvalidOperationException("Portal return state "+pos);
                NextRoomStep("returned in air");break;
            case 11:
                if(elapsed<1.2)return;
                if(gallery!=null || !airborne!() || Time.timeScale!=fieldTimeScale)throw new InvalidOperationException("Unexpected re-entry or lost flight");
                Notice("room.passed","map=102001|pos="+CreaturePosition(pos)+"|air=True|scale="+Time.timeScale);
                Finish(null);break;
        }
    }
}

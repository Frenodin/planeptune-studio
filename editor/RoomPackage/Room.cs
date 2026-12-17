using System;
using System.Collections.Generic;
using System.Linq;
using System.Reflection;
using System.Text.Json;
using BepInEx;
using BepInEx.Unity.IL2CPP;
using HarmonyLib;
using Game.UI.MainMenu;
using Svs.Extender;
using UnityEngine;
using UnityEngine.InputSystem;

[assembly: AssemblyVersion("1.1.0.0")]

namespace Svs.Editor.Room;

[BepInProcess("neptunia-sisters-vs-sisters.exe")]
[BepInPlugin(Id,"Planeptune Studio · Developer Room","1.1.0")]
[BepInDependency("local.svs.extender",">=1.0.0 <2.0.0")]
public sealed class RoomPackage : BasePlugin, IModPackage
{
    public const string Id="local.svs.editor.devroom";
    private Harmony? hooks;
    private static PackageContext? owner;
    internal static void Note(string text) => owner?.Info(text);
    public override void Load()
    {
        if (ModApi.Register(Id,1,this) && ModApi.GameBuild=="11797782") AddComponent<RoomWindow>();
    }
    public void Start(PackageContext context)
    {
        owner=context;
        RoomWindow.Resource=context.RegisterText("exhibits","room.json");
        hooks=new Harmony(Id);
        try {
            var guard=new HarmonyMethod(typeof(RoomWindow),nameof(RoomWindow.AllowFieldInput));
            foreach (var m in typeof(DungeonConfig).GetMethods(BindingFlags.Public|BindingFlags.Static|BindingFlags.DeclaredOnly)) {
                if ((m.Name.StartsWith("GetPad") && m.ReturnType==typeof(float)) ||
                    (m.Name.StartsWith("IsPad") && m.ReturnType==typeof(bool))) hooks.Patch(m,prefix:guard);
            }
            Note("room.ready|shortcut=F8|entrance=102001");
        } catch { Stop(); throw; }
    }
    public void Stop() { RoomWindow.Resource=null; hooks?.UnpatchSelf(); hooks=null; owner=null; }
}

public sealed class RoomWindow : MonoBehaviour
{
    public RoomWindow(IntPtr ptr) : base(ptr) { }
    internal static string? Resource;
    private static bool fieldLocked;
    private static int closedFrame=-1;
    internal static bool AllowFieldInput() => !fieldLocked && closedFrame!=Time.frameCount;
    private RoomSession? session;
    private readonly ForestEntrance entrance=new();
    internal static bool PreferEnglish;
    private bool heldKey;
    private void Update()
    {
        bool key=Keyboard.current?.f8Key?.isPressed==true, pressed=key && !heldKey;
        heldKey=key;
        if (session!=null) {
            if (Resource==null || pressed || session.Closed || !session.StillInField()) { Close(pressed?"F8":"return"); return; }
            session.Tick(); return;
        }
        if (Resource==null) return;
        var field=DungeonMain.GetDungeonMain();
        bool arrived=entrance.Approach(field);
        if (!pressed && !arrived) return;
        if (field==null || !field.IsReadyUI() || !field.IsEventEnd() || field.dungeon_pause_ || field.IsEncounterBattle() ||
            DbPlayerCore.GetNowGamePartID()!=GamePartID.DUNGEON || Time.timeScale<=0 ||
            UnityEngine.Object.FindObjectOfType<GameUiMainMenu>()?.IsControl()==true || !ModApi.TryGetText(Resource,out string json)) return;
        try {
            session=new RoomSession(json,field);
            session.Open();
            fieldLocked=true; entrance.Latch();
            RoomPackage.Note("room.open|via="+(pressed?"F8":"portal")+"|map="+RpgCore.GetDungeonDatabase()?.IdNumber);
        } catch (Exception ex) { RoomPackage.Note("room.open-failed|"+ex); entrance.Latch(); Close("error"); }
    }
    private void OnGUI() { if (session!=null) session.Draw(); else if (Resource!=null) entrance.Draw(PreferEnglish); }
    private void OnDestroy() { try { Close("unload"); } finally { entrance.Dispose(); } }
    private void Close(string via) { var room=session; session=null; if (room==null) return;
        try {room.Dispose();} finally {fieldLocked=false; closedFrame=Time.frameCount; RoomPackage.Note("room.closed|via="+via); } }
}

internal sealed class RoomSession : IDisposable
{
    private readonly JsonDocument document;
    private readonly List<JsonElement> stands;
    private readonly DungeonMain field;
    private readonly GalleryScene gallery=new();
    private readonly float oldTime;
    private readonly bool oldCursor;
    private readonly CursorLockMode oldLock;
    private List<JsonElement> results=new(), arms=new();
    private string query="", message="", details="";
    private int section, index, weaponIndex;
    private bool hdd, english, paused, selected;
    internal bool Closed { get; private set; }
    private string T(string ru,string en) => english?en:ru;
    private static string S(JsonElement e,string k) => e.GetProperty(k).GetString()!;
    private static int N(JsonElement e,string k) => e.GetProperty(k).GetInt32();
    private string Title(JsonElement e) => S(e,english?"en":"name")+" #"+N(e,"id");
    internal RoomSession(string json,DungeonMain origin)
    {
        document=JsonDocument.Parse(json); stands=document.RootElement.GetProperty("stands").EnumerateArray().ToList();
        field=origin; oldTime=Time.timeScale; oldCursor=Cursor.visible; oldLock=Cursor.lockState; english=RoomWindow.PreferEnglish;
    }
    internal void Open()
    {
        gallery.Open(field);
        paused=true; Time.timeScale=0; Cursor.lockState=CursorLockMode.None; Cursor.visible=true;
        Filter();
    }
    internal bool StillInField() => DungeonMain.GetDungeonMain()?.Pointer==field.Pointer &&
        DbPlayerCore.GetNowGamePartID()==GamePartID.DUNGEON && !field.IsEncounterBattle();

    private void Filter()
    {
        string[] kinds={"normal","enemy","weapon","part","guest"};
        string term=query.Trim().TrimStart('#');
        bool exact=int.TryParse(term,out int number);
        results=stands.Where(e=>{
            string kind=S(e,"kind");
            if (kind!=kinds[section] && !(section==0 && kind=="hdd")) return false;
            return exact ? N(e,"id")==number : term.Length==0 || new[]{S(e,"name"),S(e,"en"),S(e,"jp"),kind}.Any(
                v=>v.Contains(term,StringComparison.OrdinalIgnoreCase));
        }).ToList();
        index=0; Select();
    }
    private void Select()
    {
        arms.Clear(); weaponIndex=0; hdd=false;
        if (results.Count>0) {
            var e=results[index]; var kind=S(e,"kind");
            if (kind!="enemy") {
                int owner=N(e,"owner");
                arms=stands.Where(v=>S(v,"kind")=="weapon" && N(v,"owner")==owner).ToList();
                int id=kind=="weapon"?N(e,"id"):e.TryGetProperty("defaultWeapon",out var item)?item.GetInt32():0;
                weaponIndex=Math.Max(0,arms.FindIndex(v=>N(v,"id")==id)); hdd=kind=="hdd";
            }
        }
        Rebuild();
    }
    private void Rebuild()
    {
        selected=false; message=""; details="";
        var exhibits=new List<Exhibit>();
        if (results.Count==0) { gallery.Load(exhibits); return; }
        var row=results[index]; string kind=S(row,"kind");
        details=Title(row)+"   ·   "+S(row,"source").Split('/')[^1];
        if (row.TryGetProperty("hp",out var hp)) details+="   ·   Lv "+N(row,"level")+"   HP "+hp.GetInt32();
        if (kind=="enemy") {
            // A short row of adjacent exhibits keeps the entire bestiary browsable on a small GPU.
            int start=Math.Max(0,Math.Min(index-1,results.Count-3));
            for (int i=start;i<Math.Min(start+3,results.Count);i++) exhibits.Add(Actor(results[i],null));
        } else {
            JsonElement weapon=arms[weaponIndex];
            foreach (var actor in stands) {
                string form=S(actor,"kind");
                if (form!="normal" && form!="hdd" && form!="guest") continue;
                if (N(actor,"owner")==N(row,"owner") && (kind!="part" || form=="hdd")) exhibits.Add(Actor(actor,weapon));
            }
            if (kind=="part") exhibits.Add(Actor(row,null));
            else {
                var part=weapon.GetProperty(hdd?"transformed":"parts")[0];
                exhibits.Add(new Exhibit(S(part,"asset"),Title(weapon)+(hdd?" · HDD":""),1,true));
            }
        }
        try { gallery.Load(exhibits); selected=true; }
        catch (Exception ex) { message=ex.Message; }
    }
    private Exhibit Actor(JsonElement e,JsonElement? weapon)
    {
        string kind=S(e,"kind");
        var item=new Exhibit(S(e,"asset"), Title(e)+(kind=="hdd"?" · HDD":""),e.GetProperty("scale").GetSingle());
        void Mount(JsonElement parts) {
            foreach (var p in parts.EnumerateArray()) item.Mounts.Add((S(p,"socket"),S(p,"asset")));
        }
        if (e.TryGetProperty("parts",out var extras)) Mount(extras);
        if (weapon.HasValue) Mount(weapon.Value.GetProperty(kind=="hdd"?"transformed":"parts"));
        return item;
    }
    internal void Tick()
    {
        if (!selected) return;
        try { if (!gallery.Ready) { gallery.Tick(); if (gallery.Ready) RoomPackage.Note("gallery.loaded|"+gallery.Label); } }
        catch (Exception ex) { message=ex.Message; selected=false; RoomPackage.Note("gallery.failed|"+ex); }
    }
    internal void Draw()
    {
        int w=Screen.width,h=Screen.height;
        GUI.depth=-10000;
        var tint=GUI.color;
        GUI.color=new Color(.095f,.085f,.13f,1);
        GUI.DrawTexture(new Rect(0,0,w,h),Texture2D.whiteTexture);
        GUI.color=tint;
        float side=Mathf.Clamp(w*.28f,170,295), panel=side-18, right=w-side-14;
        GUI.Label(new Rect(10,6,side+210,24),T("Planeptune Studio · Комната разработчика","Planeptune Studio · Developer room"));
        if (GUI.Button(new Rect(w-172,4,50,24),english?"RU":"EN")) { RoomWindow.PreferEnglish=english=!english; Rebuild(); }
        if (GUI.Button(new Rect(w-116,4,106,24),T("Назад · F8","Back · F8"))) { Closed=true; return; }
        string[] sections={T("Богини","Goddesses"),T("Противники","Enemies"),T("Оружие","Weapons"),T("Детали HDD","HDD parts"),T("Гости","Guests")};
        for (int i=0;i<sections.Length;i++) {
            float width=(w-20f)/sections.Length;
            if (GUI.Toggle(new Rect(10+i*width,32,width,24),section==i,sections[i]) && section!=i) {
                section=i; query=""; Filter();
            }
        }
        GUI.Label(new Rect(10,61,panel,22),T("Имя или ID","Name or ID"));
        string next=GUI.TextField(new Rect(10,84,panel,25),query,80);
        if (next!=query) { query=next; Filter(); }
        int perPage=Math.Max(1,(h-188)/28), first=index/perPage*perPage;
        for (int i=first;i<Math.Min(first+perPage,results.Count);i++) {
            string label=Title(results[i])+(S(results[i],"kind")=="hdd"?" · HDD":"");
            if (GUI.Button(new Rect(10,115+(i-first)*28,panel,26),(index==i?"› ":"")+label) && index!=i) { index=i; Select(); }
        }
        if (GUI.Button(new Rect(10,h-64,45,26),"◀") && first>0) { index=first-perPage; Select(); }
        GUI.Label(new Rect(60,h-62,panel-96,24),(results.Count>0?index+1:0)+" / "+results.Count);
        if (GUI.Button(new Rect(side-54,h-64,45,26),"▶") && first+perPage<results.Count) { index=first+perPage; Select(); }
        var screen=new Rect(side,62,right,Mathf.Max(70,h-188));
        if (gallery.Image!=null) GUI.DrawTexture(screen,gallery.Image,ScaleMode.ScaleToFit);
        var ev=Event.current;
        if (ev!=null && screen.Contains(ev.mousePosition)) {
            if (ev.type==EventType.MouseDrag && ev.button==0) { gallery.Orbit(-ev.delta.x*.55f,ev.delta.y*.45f); ev.Use(); }
            if (ev.type==EventType.ScrollWheel) { gallery.Zoom(Mathf.Pow(1.09f,ev.delta.y)); ev.Use(); }
        }
        GUI.Label(new Rect(side,h-123,right,24),details);
        GUI.Label(new Rect(side,h-100,right,24),gallery.Label);
        if (arms.Count>0 && results.Count>0 && S(results[index],"kind")!="part") {
            bool choose=S(results[index],"kind")!="weapon";
            if (choose && GUI.Button(new Rect(side,h-73,34,25),"◀")) { weaponIndex=(weaponIndex+arms.Count-1)%arms.Count; Rebuild(); }
            GUI.Label(new Rect(side+40,h-71,Mathf.Max(70,right-180),24),Title(arms[weaponIndex]));
            if (choose && GUI.Button(new Rect(w-152,h-73,34,25),"▶")) { weaponIndex=(weaponIndex+1)%arms.Count; Rebuild(); }
            if (stands.Any(s=>S(s,"kind")=="hdd" && N(s,"owner")==N(arms[weaponIndex],"owner"))) {
                bool value=GUI.Toggle(new Rect(w-110,h-72,90,25),hdd,"HDD");
                if (value!=hdd) { hdd=value; Rebuild(); }
            }
        }
        GUI.Label(new Rect(10,h-32,w-110,24),message.Length>0?message:results.Count==0?T("Нет совпадений","No matches"):
            gallery.Ready?T("ЛКМ — вращение, колесо — масштаб","Drag to rotate, scroll to zoom"):T("Загрузка моделей…","Loading models…"));
        if (GUI.Button(new Rect(w-100,h-34,90,25),T("Общий вид","Frame all"))) gallery.Reset();
    }
    public void Dispose()
    {
        try { if (paused) { Time.timeScale=oldTime; Cursor.lockState=oldLock; Cursor.visible=oldCursor; } }
        finally { gallery.Dispose(); document.Dispose(); }
    }
}

using System;
using System.Collections.Generic;
using System.Reflection;
using BepInEx;
using BepInEx.Unity.IL2CPP;
using Game.UI.MainMenu;
using HarmonyLib;
using Svs.Extender;
using UnityEngine;
using UnityEngine.InputSystem;

[assembly: AssemblyVersion("1.0.0.0")]
namespace Svs.Dialogues;

[BepInProcess("neptunia-sisters-vs-sisters.exe")]
[BepInPlugin(Guid,"SVS Dialogue Adapter","1.0.0")]
[BepInDependency(CorePlugin.Guid,">=1.0.0 <2.0.0")]
public sealed class DialogueAdapter : BasePlugin, IModPackage
{
    public const string Guid="local.svs.dialogues";
    private Harmony? hooks;
    public override void Load()
    {
        if(ModApi.Register("svs.dialogues",1,this) && ModApi.GameBuild=="11797782") AddComponent<DialoguePlayer>();
    }
    public void Start(PackageContext owner)
    {
        if(ModApi.GameBuild!="11797782") return;
        DialogueApi.Context=owner;
        hooks=new Harmony(Guid);
        var filter=new HarmonyMethod(typeof(DialogueApi),nameof(DialogueApi.AllowFieldInput));
        foreach(var method in typeof(DungeonConfig).GetMethods(BindingFlags.Public|BindingFlags.Instance|BindingFlags.Static|BindingFlags.DeclaredOnly))
            if((method.Name.StartsWith("GetPad") && method.ReturnType==typeof(float)) ||
                (method.Name.StartsWith("IsPad") && method.ReturnType==typeof(bool)))
                hooks.Patch(method,prefix:filter);
    }
    public void Stop(){DialogueApi.Stop();hooks?.UnpatchSelf();}
}

public sealed class DialoguePlayer : MonoBehaviour
{
    public DialoguePlayer(IntPtr ptr):base(ptr) {}
    private int previous;
    private void Update()
    {
        var keys=Keyboard.current;
        int held=(keys?.enterKey.isPressed==true ? 1:0) | (keys?.digit1Key.isPressed==true ? 2:0) |
                 (keys?.digit2Key.isPressed==true ? 4:0) | (keys?.escapeKey.isPressed==true ? 8:0);
        int pressed=held & ~previous;
        previous=held;
        DialogueApi.Update(pressed);
    }
}

public static class DialogueApi
{
    private enum Page { Intro, Question, Reply, Outcome, Recall }
    internal static PackageContext? Context;
    private static readonly Dictionary<string,DialogueDefinition?> entries=new();
    private static string? activeKey;
    private static DialogueDefinition? active;
    private static Branch? answer;
    private static DialogueView? view;
    private static Page page;
    private static int closedFrame=-2;
    private static float fieldScale;

    public static bool IsOpen => active!=null;
    public static bool AllowFieldInput() => !IsOpen && Time.frameCount!=closedFrame;

    public static string Register(PackageContext owner,string name,string jsonPath)
    {
        string key=owner.RegisterText(name,jsonPath);
        entries.Add(key,null);
        return key;
    }

    private static DialogueDefinition? Resolve(string key)
    {
        if(!entries.ContainsKey(key)) return null;
        // Check all active packages before any one of them claims a cell.
        foreach(string other in new List<string>(entries.Keys))
            if(entries[other]==null && ModApi.TryGetText(other,out string json))
                entries[other]=new DialogueDefinition(json);
        var definition=entries[key];
        if(definition!=null)
            foreach(var pair in entries)
                if(pair.Key!=key && pair.Value?.Memory==definition.Memory)
                    throw new InvalidOperationException("Memory cell shared by "+key+" and "+pair.Key);
        return definition;
    }

    public static bool Open(string key)
    {
        if(IsOpen || Context==null || Time.timeScale<=0f) return false;
        try {
            var definition=Resolve(key);
            var field=DungeonMain.GetDungeonMain();
            if(definition==null || field==null || !field.IsReadyUI() || !field.IsEventEnd() ||
               RpgCore.GetDungeonDatabase()?.IdNumber!=definition.Map || !DbPlayerCore.IsQuestAchieve(definition.RequireQuest) ||
               UnityEngine.Object.FindObjectOfType<GameUiMainMenu>()?.IsControl()==true) return false;
            int memory=DbPlayerCore.GetGlobalMemoryIntValue(definition.Memory);
            var prior=definition.Recall(memory);
            if(memory!=0 && prior==null) {
                Context.Info($"dialogue.refused|{key}|occupied={memory}");
                return false;
            }
            view??=new DialogueView();
            fieldScale=Time.timeScale;
            activeKey=key; active=definition; answer=prior;
            Time.timeScale=0f;
            Context.Info($"dialogue.open|{key}|memory={memory}|fieldScale={fieldScale}");
            Show(prior==null ? Page.Intro : Page.Recall);
            return true;
        } catch(Exception error) {Fail(error); return false;}
    }

    private static void Show(Page next)
    {
        page=next;
        var d=active!;
        Speech line=next switch { Page.Intro=>d.Intro, Page.Question=>d.Question, Page.Reply=>answer!.Reply,
            Page.Outcome=>answer!.Outcome, _=>answer!.Recall };
        view!.Show(d.Title,line,next==Page.Question?d.First.Answer:null,next==Page.Question?d.Second.Answer:null);
        Context?.Info($"dialogue.page|{activeKey}|phase={next.ToString().ToLowerInvariant()}|{line.Speaker}|{line.Text}");
    }

    private static void Choose(Branch branch)
    {
        uint index=active!.Memory;
        int value=DbPlayerCore.GetGlobalMemoryIntValue(index);
        if(value!=0) {
            answer=active.Recall(value);
            if(answer==null) Close(); else Show(Page.Recall);
            return;
        }
        if(!DbPlayerCore.SetGlobalMemoryIntValue(index,branch.Value) || DbPlayerCore.GetGlobalMemoryIntValue(index)!=branch.Value)
            throw new InvalidOperationException("Game did not retain the chosen branch");
        answer=branch;
        Context?.Info($"dialogue.commit|{activeKey}|index={index}|value={branch.Value}");
        Show(Page.Reply);
    }

    internal static void Update(int pressed)
    {
        if(active==null) return;
        try {
            if(DungeonMain.GetDungeonMain()==null || (pressed&8)!=0) { Close(); return; }
            if(page==Page.Question) {
                if((pressed&6)==2) Choose(active.First);
                if((pressed&6)==4) Choose(active.Second);
            } else if((pressed&1)!=0) {
                if(page==Page.Intro) Show(Page.Question);
                else if(page==Page.Reply) Show(Page.Outcome);
                else Close();
            }
        } catch(Exception error) { Fail(error); }
    }

    private static void Close()
    {
        if(active==null) return;
        active=null; answer=null;
        Time.timeScale=fieldScale;
        closedFrame=Time.frameCount;
        view?.Hide();
        Context?.Info($"dialogue.close|{activeKey}|fieldScale={Time.timeScale}");
        activeKey=null;
    }
    private static void Fail(Exception error)
    {
        Context?.Info($"dialogue.error|{error}");
        Close();
    }
    internal static void Stop()
    {
        Close(); view?.Dispose(); view=null; entries.Clear(); Context=null;
    }
}

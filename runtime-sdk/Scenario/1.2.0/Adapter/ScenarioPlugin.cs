using System;
using System.Collections.Generic;
using System.IO;
using System.Reflection;
using System.Security.Cryptography;
using System.Text;
using BepInEx;
using BepInEx.Logging;
using BepInEx.Unity.IL2CPP;
using Game.ADV.Local;
using HarmonyLib;
using Il2CppInterop.Runtime.InteropTypes.Arrays;
using InHouseLibrary.ADV;
using InHouseLibrary.ADV.Local;
using SDU.PlatformPC;
using Svs.Extender;
using UnityEngine;

[assembly: AssemblyVersion("1.0.0.0")]
[assembly: AssemblyFileVersion("1.2.0.0")]

namespace Svs.Scenarios;

[BepInProcess("neptunia-sisters-vs-sisters.exe")]
[BepInPlugin(Id, "SVS Scenario Adapter", "1.2.0")]
[BepInDependency(CorePlugin.Guid, ">=1.0.0 <2.0.0")]
public sealed class ScenarioPlugin : BasePlugin, IModPackage
{
    public const string Id = "svs.scenario";
    public override void Load()
    {
        if (!ModApi.Register(Id, 1, this)) throw new InvalidOperationException("Failed to register " + Id);
    }
    public void Start(PackageContext package) => ScenarioApi.Start(package,Log);
    public void Stop() => ScenarioApi.Stop();
}

public static class ScenarioApi
{
    internal const string Command = "SDK_EVENT_V1";
    internal const string BranchCommand = "SDK_BRANCH_V1";
    private const int Opcode = 0x53560001;
    private const int BranchOpcode = 0x53560002;
    private const int UnknownOpcode = 0x53560003;
    private static readonly List<string> registered = new();
    private static readonly List<DialogueEvent> definitions = new();
    private static readonly Dictionary<string,DialogueEvent> active = new(StringComparer.Ordinal);
    private static readonly HashSet<string> disabled = new(StringComparer.Ordinal);
    private static readonly Dictionary<IntPtr,Branch> branches = new();
    private static PackageContext? context;
    private static ManualLogSource? logger;
    private static Harmony? harmony;
    private static bool resolved, watching;
    private static volatile string? slot;
    private static string? runningSlot;
    private static uint scenario;

    private sealed class Branch
    {
        internal readonly string Id;
        internal readonly IntPtr Item;
        internal readonly uint Start, Else, End;
        internal string? Selected;

        internal Branch(DialogueEvent def, AdvFileScenario.Item item)
        {
            Id=def.Id;
            Item=item.Pointer;
            Start=item.progress_;
            Else=checked(Start+(uint)def.Then.Rows+1);
            End=checked(Else+(uint)def.Else.Rows+1);
        }

        internal string? Arm(uint row)
        {
            if (row>Start && row<Else) return "then";
            if (row>Else && row<End) return "else";
            return null;
        }
    }

    public static void RegisterDialogue(PackageContext package, string key, string resource)
    {
        string id = package.RegisterText(key, resource);
        registered.Add(id);
        package.Info("scenario.register|" + id);
    }

    internal static void Start(PackageContext package,ManualLogSource log)
    {
        context = package;
        logger = log;
        if (package.Build != "11797782") { package.Info("scenario.disabled|unsupported-build"); return; }
        try {
            foreach (int opcode in new[]{Opcode,BranchOpcode,UnknownOpcode}) {
                if (Enum.IsDefined(typeof(ENUM_ADV_PROC), opcode) || Enum.IsDefined(typeof(ENUM_ADV_PROC_CUSTOM), opcode))
                    throw new InvalidOperationException("SDK opcode collides with game enum: "+opcode);
            }
            harmony = new Harmony(ScenarioPlugin.Id);
            Watch(typeof(ListLoadTaskPC),"ProcComplete",nameof(ReadSlot));
            Watch(typeof(ListLoadTaskPC),"ProcError",nameof(ClearSlot));
            Watch(typeof(TitleManager),"OpenTitle",nameof(ClearSlot));
            Watch(typeof(TitleTitleScreenManager),"OpenNewGame",nameof(ClearSlot));
            Watch(typeof(GameAdv),"Run",nameof(SelectScenario),typeof(Game.ADV.Header.EnumAdvMode),typeof(uint));
        } catch (Exception ex) { StopHooks(); Report("adapter-disabled",ex); }
    }

    private static void Watch(Type type, string name, string before, params Type[] args)
    {
        var method = AccessTools.DeclaredMethod(type,name,args) ?? throw new MissingMethodException(type.FullName,name);
        harmony!.Patch(method, prefix:new HarmonyMethod(typeof(ScenarioApi),before));
    }

    private static void InstallAdv()
    {
        if (watching) return;
        var parser=AccessTools.DeclaredMethod(typeof(AdvFuncCustom),"GetEnumValueProc",new[]{typeof(string)})
            ?? throw new MissingMethodException(nameof(AdvFuncCustom),"GetEnumValueProc");
        harmony!.Patch(parser,prefix:new HarmonyMethod(typeof(ScenarioApi),nameof(Parse)),
            postfix:new HarmonyMethod(typeof(ScenarioApi),nameof(ResolveUnknown)){priority=Priority.Last});
        Watch(typeof(AdvWorkExtend),"WorkMain",nameof(Dispatch),typeof(int),typeof(bool));
        Watch(typeof(AdvFileScenario.Item),"Setup",nameof(PrepareBytes),typeof(Il2CppStructArray<byte>));
        watching=true;
    }

    private static void ReadSlot(ListLoadTaskPC __instance)
    {
        string? path = __instance.load_path_;
        slot = null;
        if (string.IsNullOrEmpty(path) || !Path.IsPathFullyQualified(path) || !File.Exists(path)) return;
        string loaded=Path.GetFullPath(path);
        slot = loaded;
        context?.Info("scenario.slot|" + loaded);
        foreach (var id in registered) {
            try { StateFor(loaded,id).Read(); }
            catch (Exception ex) { Report("state-unavailable|"+id,ex); }
        }
    }

    private static EventState StateFor(string path,string id) => new(path,id,LogMigration);
    private static void LogMigration(string id,string phase,string file) =>
        context?.Info($"scenario.migrated|{id}|from=1|to=2|phase={phase}|completions={(phase=="done"?1:0)}|file={file}");

    private static void ClearSlot() => slot=null;

    private static void Resolve()
    {
        if (resolved) return;
        resolved=true;
        var anchors = new HashSet<(uint,int)>();
        foreach (string id in registered) {
            try {
                if (!ModApi.TryGetText(id, out var text)) continue;
                var def = new DialogueEvent(id,text);
                if (!anchors.Add((def.Scenario,def.Row))) throw new InvalidDataException("Anchor already registered");
                definitions.Add(def);
            } catch (Exception ex) { Report("invalid-definition|"+id,ex); }
        }
    }

    private static void SelectScenario(uint __1)
    {
        active.Clear();
        disabled.Clear();
        branches.Clear();
        scenario=__1;
        runningSlot=slot;
        try { InstallAdv(); }
        catch (Exception ex) { StopHooks(); Report("adapter-disabled",ex); return; }
        if (runningSlot==null) return;
        Resolve();
        foreach (var def in definitions) {
            if (def.Scenario != scenario) continue;
            if (def.CompletedFlag!=null) {
                active.Add(def.Id,def); // The condition is read from the slot when the interpreter reaches IF.
                continue;
            }
            try {
                string phase=StateFor(runningSlot,def.Id).Read();
                Trace("state",def.Id,phase);
                if (phase!="done") active.Add(def.Id,def);
            } catch (Exception ex) { Report("state-unavailable|"+def.Id,ex); }
        }
    }

    private static byte[]? Expand(byte[] original)
    {
        string hash=Convert.ToHexString(SHA256.HashData(original)).ToLowerInvariant();
        string text=Encoding.UTF8.GetString(original);
        string newline=text.Contains("\r\n",StringComparison.Ordinal)?"\r\n":"\n";
        var lines=new List<string>(text.Split(new[]{newline},StringSplitOptions.None));
        if (lines.Count < 2 || !lines[0].TrimStart('\ufeff').StartsWith("eSTART",StringComparison.Ordinal)) return null;
        char delimiter=lines[0].Contains(';')?';':',';
        var selected=new List<DialogueEvent>(active.Values);
        selected.Sort((a,b)=>b.Row.CompareTo(a.Row));
        int added=0;
        foreach (var def in selected) {
            if (!string.Equals(def.AssetHash,hash,StringComparison.OrdinalIgnoreCase)) { Trace("asset-skipped",def.Id,hash); continue; }
            if (def.Row>lines.Count || disabled.Contains(def.Id)) continue;
            string anchor=lines[def.Row-1];
            if (!anchor.StartsWith("eTALK_SET_ALL"+delimiter,StringComparison.Ordinal)) continue;
            try {
                string[] program=def.Expand(anchor,delimiter);
                lines.InsertRange(def.Row-1,program);
                added+=program.Length;
                Trace("asset-match",def.Id,hash);
            } catch (InvalidDataException ex) { Report("anchor-mismatch|"+def.Id,ex); }
        }
        return added==0 ? null : Encoding.UTF8.GetBytes(string.Join(newline,lines));
    }

    private static void PrepareBytes(ref Il2CppStructArray<byte> __0)
    {
        if (active.Count==0 || __0==null) return;
        try {
            byte[] original=__0;
            byte[]? bytes=Expand(original);
            if (bytes!=null) {
                __0=bytes;
                Trace("overlay","bytes",bytes.Length+"|"+Convert.ToHexString(SHA256.HashData(bytes)).ToLowerInvariant());
            }
        } catch (Exception ex) { Report("overlay-unavailable",ex); }
    }

    private static bool Parse(string __0, ref int __result)
    {
        if (active.Count==0 || (__0!=Command && __0!=BranchCommand)) return true;
        __result=__0==BranchCommand ? BranchOpcode : Opcode;
        Trace("parse",__0,__result.ToString());
        return false;
    }

    private static bool IsDeclared<T>(string token) where T : struct,Enum =>
        Enum.TryParse<T>(token,true,out var value) && Enum.IsDefined(typeof(T),value);

    private static void ResolveUnknown(string __0,ref int __result)
    {
        // NONE is both a valid instruction and the parser's fallback. Preserve valid names and empty input.
        if (__result != (int)ENUM_ADV_PROC.NONE || string.IsNullOrWhiteSpace(__0)) return;
        if (!IsDeclared<ENUM_ADV_PROC>(__0) && !IsDeclared<ENUM_ADV_PROC_CUSTOM>(__0)) __result=UnknownOpcode;
    }

    private static bool Dispatch(AdvWorkExtend __instance, int __0, ref AdvWork.ENUM_RETURN __result)
    {
        bool owned=__0==Opcode || __0==BranchOpcode || __0==UnknownOpcode;
        if (!branches.TryGetValue(__instance.Pointer,out var branch) && !owned) return true;
        __result=AdvWork.ENUM_RETURN.NEXT;
        try {
            var item=__instance.m_ptScenarioItem;
            uint row=item.progress_;
            if (branch!=null && (branch.Item!=item.Pointer || row<branch.Start || row>branch.End)) {
                branches.Remove(__instance.Pointer);
                branch=null;
            }
            if (branch?.Arm(row) is string arm) {
                bool take=arm==branch.Selected && runningSlot!=null && runningSlot==slot && !disabled.Contains(branch.Id);
                Trace("step",branch.Id,$"{arm}|{(take?"take":"skip")}|row={row+1}|op={__0}");
                if (!take) return false; // NEXT advances the cursor without queuing a talk, wait or state write.
            }
            if (!owned) return true;
            if (__0==UnknownOpcode) {
                string token=item.Get(0u);
                logger?.LogWarning($"SVS_SDK|warning|{ScenarioPlugin.Id}|scenario.unknown-command|{Time.frameCount}|{scenario}|row={row+1}|command={token}|action=skip");
                return false; // WorkMain returns NEXT. The ADV engine advances the cursor exactly once.
            }
            string id=item.Get(1u), action=item.Get(2u);
            if (!active.TryGetValue(id,out var def)) { Trace("unknown",id,action); return false; }
            if (__0==BranchOpcode) {
                if (action=="if" && def.CompletedFlag!=null) {
                    branch=new Branch(def,item);
                    branches[__instance.Pointer]=branch;
                    if (item.Get(branch.Else,1u)!=id || item.Get(branch.Else,2u)!="else" ||
                        item.Get(branch.End,1u)!=id || item.Get(branch.End,2u)!="end")
                        throw new InvalidDataException("Mismatched branch boundaries for "+id);
                    if (runningSlot!=null && runningSlot==slot) {
                        string phase=StateFor(runningSlot,def.CompletedFlag).Read();
                        branch.Selected=phase=="done" ? "then" : "else";
                        Trace("condition",id,$"{def.CompletedFlag}|{phase}|{branch.Selected}|row={row+1}");
                    }
                } else if (branch!=null && branch.Id==id && action=="else" && row==branch.Else) {
                    Trace("else",id,$"row={row+1}");
                } else if (branch!=null && branch.Id==id && action=="end" && row==branch.End) {
                    branches.Remove(__instance.Pointer);
                    Trace("join",id,$"{branch.Selected ?? "skipped"}|row={row+1}");
                } else {
                    Report("branch-marker|"+id,new InvalidDataException(action));
                }
                return false;
            }
            if (runningSlot==null || runningSlot!=slot || disabled.Contains(id)) return false;
            try {
                var change=StateFor(runningSlot,id).Apply(action);
                Trace("dispatch",id,$"{action}|{change.Previous}|{change.Current}|row={item.progress_+1}");
            } catch (Exception ex) { disabled.Add(id); Report("transition-failed|"+id,ex); }
        } catch (Exception ex) { Report("dispatch-failed",ex); return !owned && branch==null; }
        return false;
    }

    private static void Trace(string what,string id,string detail) =>
        context?.Info($"scenario.{what}|{Time.frameCount}|{scenario}|{id}|{detail}");
    private static void Report(string what,Exception ex) =>
        context?.Info($"scenario.error|{what}|{ex.GetType().Name}|{ex.Message}");
    private static void StopHooks() { harmony?.UnpatchSelf(); harmony=null; watching=false; }
    internal static void Stop()
    {
        StopHooks();
        registered.Clear(); definitions.Clear(); active.Clear(); disabled.Clear(); branches.Clear();
        resolved=false; slot=null; runningSlot=null; context=null; logger=null;
    }
}

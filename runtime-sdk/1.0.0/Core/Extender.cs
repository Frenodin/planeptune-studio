using System;
using System.Collections.Generic;
using System.IO;
using BepInEx.Logging;

namespace Svs.Extender;

public interface IModPackage
{
    void Start(PackageContext context);
    void Stop();
}

public sealed class PackageContext
{
    public string Id { get; }
    public string? Build => ModApi.GameBuild;
    private readonly string resources;
    internal readonly Dictionary<string, string> Texts = new(StringComparer.Ordinal);
    internal Action<uint>? Field;
    internal bool Starting;

    internal PackageContext(string id, IModPackage package)
    {
        Id = id;
        resources = Path.Combine(Path.GetDirectoryName(package.GetType().Assembly.Location)!, "Resources");
    }

    public void Info(string message) => ModApi.Write($"message|{Id}|{message}");

    public string RegisterText(string key, string relativeFile)
    {
        CheckRegistration();
        if (!ModApi.IsName(key) || Texts.ContainsKey(key)) throw new ArgumentException($"Invalid or duplicate key: {key}");
        if (string.IsNullOrWhiteSpace(relativeFile) || Path.IsPathRooted(relativeFile) || relativeFile.Contains(':'))
            throw new ArgumentException("Expected a relative resource path", nameof(relativeFile));
        string path = Path.GetFullPath(relativeFile, resources);
        if (!path.StartsWith(resources + Path.DirectorySeparatorChar, StringComparison.OrdinalIgnoreCase))
            throw new ArgumentException("Resource path leaves the Resources directory", nameof(relativeFile));
        Texts.Add(key, File.ReadAllText(path));
        ModApi.Write($"resource|{Id}:{key}");
        return Id + ":" + key;
    }

    public bool OnFieldEntered(Action<uint> handler)
    {
        CheckRegistration();
        ArgumentNullException.ThrowIfNull(handler);
        if (Field != null) throw new InvalidOperationException("Field handler already registered");
        if (Build == null) {
            ModApi.Write($"adapter-skipped|{Id}|field.entered|unsupported-build");
            return false;
        }
        Field = handler;
        ModApi.Write($"subscribed|{Id}|field.entered");
        return true;
    }

    private void CheckRegistration()
    {
        ModApi.RequireThread();
        if (!Starting) throw new InvalidOperationException("Resources and handlers must be registered during Start");
    }
}

public static class ModApi
{
    public const int ApiMajor = 1;
    public static string? GameBuild { get; internal set; }
    private enum Phase { Closed, Registering, Starting, Running, Stopping }
    private static Phase phase;
    private static int thread;
    private static ManualLogSource output = null!;
    private sealed class Entry
    {
        internal readonly IModPackage Package;
        internal readonly PackageContext Context;
        internal bool Active;
        internal Entry(string id, IModPackage package) { Package = package; Context = new PackageContext(id, package); }
    }
    private static readonly List<Entry> order = new();
    private static readonly Dictionary<string, Entry> byId = new(StringComparer.Ordinal);
    internal static bool Listening { get; private set; }

    internal static void Open(ManualLogSource log)
    {
        if (phase != Phase.Closed) throw new InvalidOperationException("SDK already active");
        output = log;
        thread = Environment.CurrentManagedThreadId;
        phase = Phase.Registering;
        Write($"open|{CorePlugin.Version}|{Environment.ProcessId}");
    }

    internal static void RequireThread()
    {
        if (Environment.CurrentManagedThreadId != thread) throw new InvalidOperationException("SDK requires the Unity main thread");
    }

    internal static bool IsName(string name)
    {
        if (string.IsNullOrEmpty(name)) return false;
        foreach (char ch in name) {
            if (!(ch is >= 'a' and <= 'z' or >= '0' and <= '9' or '.' or '-' or '_')) return false;
        }
        return true;
    }

    internal static void Write(string message) => output.LogInfo("SVS_SDK|" + message);

    public static bool Register(string id, int apiMajor, IModPackage package)
    {
        RequireThread();
        ArgumentNullException.ThrowIfNull(package);
        string? rejection = phase != Phase.Registering ? "registration-closed"
            : apiMajor != ApiMajor ? $"api-expected-{ApiMajor}-received-{apiMajor}"
            : !IsName(id) ? "invalid-id" : byId.ContainsKey(id) ? "duplicate-id" : null;
        if (rejection != null) {
            Write($"rejected|{id}|{rejection}");
            return false;
        }
        var entry = new Entry(id, package);
        byId.Add(id, entry);
        order.Add(entry);
        Write($"registered|{id}");
        return true;
    }

    public static bool TryGetText(string qualifiedId, out string text)
    {
        RequireThread();
        text = string.Empty;
        int split = qualifiedId.IndexOf(':');
        return split > 0 && byId.TryGetValue(qualifiedId[..split], out var owner) && owner.Active &&
            owner.Context.Texts.TryGetValue(qualifiedId[(split + 1)..], out text!);
    }

    internal static void StartPackages()
    {
        if (phase != Phase.Registering) return;
        phase = Phase.Starting;
        Write("chainloader-finished");
        foreach (var entry in order) {
            var ctx = entry.Context;
            ctx.Starting = true;
            Write($"starting|{ctx.Id}");
            try {
                entry.Package.Start(ctx);
                entry.Active = true;
                Listening |= ctx.Field != null;
                Write($"started|{ctx.Id}");
            } catch (Exception ex) {
                output.LogError($"SVS_SDK|start-error|{ctx.Id}|{ex}");
                ctx.Starting = false;
                Stop(entry);
            } finally { ctx.Starting = false; }
        }
        phase = Phase.Running;
        Write("ready");
    }

    internal static void PublishField(uint map)
    {
        if (phase != Phase.Running) return;
        Write($"field.entered|{map}");
        foreach (var entry in order) {
            if (!entry.Active || entry.Context.Field == null) continue;
            try { entry.Context.Field(map); }
            catch (Exception ex) {
                entry.Context.Field = null;
                output.LogError($"SVS_SDK|handler-error|{entry.Context.Id}|{ex}");
            }
        }
        Listening = order.Exists(entry => entry.Active && entry.Context.Field != null);
    }

    internal static void DisableField(Exception ex)
    {
        Listening = false;
        output.LogError($"SVS_SDK|field-disabled|{ex}");
    }

    private static void Stop(Entry entry)
    {
        try { entry.Package.Stop(); }
        catch (Exception ex) { output.LogError($"SVS_SDK|stop-error|{entry.Context.Id}|{ex}"); }
        entry.Context.Field = null;
        entry.Context.Texts.Clear();
        entry.Active = false;
        Write($"stopped|{entry.Context.Id}");
    }

    internal static void StopPackages()
    {
        if (phase is Phase.Closed or Phase.Stopping) return;
        phase = Phase.Stopping;
        Listening = false;
        Write("stopping");
        for (int i = order.Count - 1; i >= 0; --i) {
            if (order[i].Active) Stop(order[i]);
        }
        order.Clear();
        byId.Clear();
        GameBuild = null;
        phase = Phase.Closed;
        Write("closed");
    }
}

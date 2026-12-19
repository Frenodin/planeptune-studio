# A first game plugin for SvsExtender

The `local.svs.extender` core in source directory `1.0.0` handles C# package startup, text resources and field entry notifications. The `studio.routewatch` example keeps an in-memory visit counter for Planeptower's Entrance Floor and logs a line from its resources. You can check compilation without changing game data.

## Project files

Create the following layout in your workspace. Put the UTF-8 line `Tower visit` in `tower.txt`.

```text
Lab/
  RouteWatch/
    RouteWatch.cs
    Resources/
      tower.txt
```

Save the plugin source in `RouteWatch.cs`.

```csharp
using BepInEx;
using BepInEx.Unity.IL2CPP;
using Svs.Extender;

[BepInProcess("neptunia-sisters-vs-sisters.exe")]
[BepInPlugin("studio.routewatch", "Route Watch", "1.0.0")]
[BepInDependency(CorePlugin.Guid, ">=1.0.0 <2.0.0")]
public sealed class RouteWatch : BasePlugin, IModPackage
{
    private int visits;

    public override void Load()
    {
        if (!ModApi.Register("studio.routewatch", ModApi.ApiMajor, this))
            Log.LogWarning("Registration declined");
    }

    public void Start(PackageContext context)
    {
        visits = 0;
        string label = context.RegisterText("tower", "tower.txt");
        bool listening = context.OnFieldEntered(map =>
        {
            if (map != 108001) return;
            if (ModApi.TryGetText(label, out string text))
                context.Info(text.Trim() + " #" + ++visits);
        });
        if (!listening) context.Info("Field events unavailable");
    }

    public void Stop() => visits = 0;
}
```

Registration in `Load` queues the package. The resource and handler are declared during `Start`. The counter lasts for this process. On the first visit to map `108001` expect `SVS_SDK|message|studio.routewatch|Tower visit #1` and on the next visit number 2. The map check runs before the text lookup.

## Compile without installing

Set `$client` and `$out` using the [build instructions](script-runtime.md) and run these commands at the source root.

```powershell
$kit = '.\runtime-sdk\1.0.0\Build.ps1'
& $kit -Client $client -Output "$out/Packages"
& $kit -Client $client -Output "$out/RouteWatch" `
    -PackageSource '.\Lab\RouteWatch' -Name RouteWatch `
    -CoreDll "$out/Packages/SvsExtender/SvsExtender.dll"
Get-ChildItem -LiteralPath "$out/RouteWatch" -Recurse
```

The first call creates the core and `supported-build.json` under `Packages/SvsExtender`. The second compiles `RouteWatch.dll` and copies `Resources/tower.txt`. Check both files and the text content. These commands do not produce a `.svsmod` archive. When packaging, include a dependency on `local.svs.extender` version `>=1.0.0 <2.0.0` and keep the resources directory beside the DLL.

The script uses C# 10 with `null` checking. It reads top-level `*.cs` files in `-PackageSource` ordered by name. Nested resources copy recursively. The `-Name` argument starts with an ASCII letter and can contain letters, digits and periods. For other DLLs and shared source files use the `-AdditionalReference` and `-AdditionalSource` arrays.

## Public core contract

| Member | Purpose |
|---|---|
| `ModApi.ApiMajor` | Integer `1` |
| `ModApi.GameBuild` | Verified build string or `null` |
| `ModApi.Register(string id, int apiMajor, IModPackage package)` | Returns `bool`. Available during registration. Use a unique nonempty ID made of `a–z`, digits, `.`, `-` and `_` |
| `IModPackage.Start(PackageContext context)` | Initializes packages after loading in registration order. Has no return value |
| `IModPackage.Stop()` | Releases resources in reverse order. Also called when this package fails to start |
| `PackageContext.Id`, `PackageContext.Build` | Own ID and the same build string as `ModApi.GameBuild` |
| `context.Info(string message)` | Logs with your ID and the `SVS_SDK` prefix |
| `context.RegisterText(string key, string relativeFile)` | During `Start` reads text relative to `Resources`. The local key is unique under the ID rules. Returns the string `id:key` |
| `ModApi.TryGetText(string qualifiedId, out string text)` | Returns `true` for a known key of an active package. Read your own text after `Start` completes |
| `context.OnFieldEntered(Action<uint> handler)` | Registers one map handler during `Start`. Returns `false` on an unsupported build |

Registration, subscription and shared text lookups require the Unity main thread. Use a relative filename inside `Resources`. Absolute paths, colons in names and paths outside that directory are rejected.

## Diagnose the lifecycle

In `SVS_SDK` logs look for `registered`, `chainloader-finished`, `starting`, `started` and `ready`. For `rejected` check the phase, API number and ID uniqueness. For `start-error` make sure the resources exist. Implement `Stop` to handle partial initialization.

The core checks Unity `2021.2.5f1`, architecture `X64` and the hashes of `GameAssembly.dll` and `global-metadata.dat` against the [build profile](https://github.com/Frenodin/planeptune-studio/blob/v0.1-beta.1/runtime-sdk/1.0.0/Core/supported-build.json). A mismatch leaves `Build` unset and skips field subscription. Check `Build` in your own game-specific code too.

On supported builds the monitor waits for a field with a controlled character and a positive ID. The `field.entered` event fires when the detected ID changes, including transitions from no map to a map. An exception in a handler removes its subscription and produces `handler-error`. A failure of the monitor itself produces `field-disabled`. See [Extender.cs](https://github.com/Frenodin/planeptune-studio/blob/v0.1-beta.1/runtime-sdk/1.0.0/Core/Extender.cs).

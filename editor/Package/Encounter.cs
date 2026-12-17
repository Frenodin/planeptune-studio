using System.Reflection;
using System;
using System.IO;
using System.Collections.Generic;
using System.Text.Json;
using BepInEx;
using BepInEx.Unity.IL2CPP;
using Svs.Creatures;
using Svs.Extender;

[assembly: AssemblyVersion("1.10.0.0")]

namespace Svs.Editor;

[BepInProcess("neptunia-sisters-vs-sisters.exe")]
[BepInPlugin(Id, "Planeptune Studio Encounter", "1.10.0")]
[BepInDependency(CreatureAdapter.Guid, ">=1.3.0 <2.0.0")]
public sealed class Encounter : BasePlugin, IModPackage
{
    public const string Id = "local.svs.editor.encounter";
    public override void Load()
    {
        if (ModApi.Register(Id, 1, this) && ModApi.GameBuild == "11797782") AddComponent<FieldEncounter>();
    }
    private readonly List<string> resources = new();
    public void Start(PackageContext owner)
    {
        string index = Path.Combine(Path.GetDirectoryName(typeof(Encounter).Assembly.Location)!, "Resources", "encounters.json");
        try {
            if (File.Exists(index)) {
                using var doc = JsonDocument.Parse(File.ReadAllText(index));
                foreach (var member in doc.RootElement.GetProperty("battles").EnumerateArray()) {
                    uint number = member.GetUInt32();
                    resources.Add(CreatureApi.RegisterGroup(owner, "enemy-"+number, "encounters/"+number+".json"));
                }
                if (resources.Count==0) throw new InvalidDataException("Empty encounter index");
            } else resources.Add(CreatureApi.RegisterGroup(owner, "enemy", "creature.json"));
            foreach (string key in resources) FieldEncounter.Configure(owner, key);
        } catch { Stop(); throw; }
    }
    public void Stop()
    {
        FieldEncounter.Stop();
        foreach (string key in resources) CreatureApi.Unregister(key);
        resources.Clear();
    }
}

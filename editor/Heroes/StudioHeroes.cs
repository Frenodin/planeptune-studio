using System;
using System.IO;
using System.Collections.Generic;
using BepInEx;
using BepInEx.Unity.IL2CPP;
using Svs.Extender;
using Svs.Heroes;

namespace Planeptune.Characters;

[BepInProcess("neptunia-sisters-vs-sisters.exe")]
[BepInPlugin(Id,"Planeptune Studio · Playable heroes","1.17.1")]
[BepInDependency(HeroAdapter.Guid,">=1.2.0 <2.0.0")]
public sealed class StudioHeroes:BasePlugin,IModPackage {
    public const string Id="local.svs.studio.heroes";
    private readonly List<string> roster=new();
    public override void Load(){ModApi.Register(Id,1,this);AddComponent<HeroSkins>();}
    public void Start(PackageContext owner){
        if(owner.Build!="11797782")return;
        var root=Path.Combine(Path.GetDirectoryName(typeof(StudioHeroes).Assembly.Location)!,"Resources");
        if(!Directory.Exists(root))return;
        foreach(var file in Directory.GetFiles(root,"hero*.json")){
            try{
                var name=Path.GetFileNameWithoutExtension(file);
                if(!uint.TryParse(name.Substring(4),out var n) || name!="hero"+n || n<15 || n>99)continue;
                using var doc=System.Text.Json.JsonDocument.Parse(File.ReadAllText(file));
                var hero=doc.RootElement;
                if(hero.GetProperty("id").GetUInt32()!=n)throw new InvalidDataException(name);
                byte[] Image(string suffix)=>File.ReadAllBytes(Path.Combine(root,name+"-"+suffix+".png"));
                string key=HeroApi.Register(owner,name,name+".json",Image("normal"),Image("hdd"),Image("card"));
                roster.Add(key);
                HeroProgression.Add(owner,n,hero);
                HeroCombat.Add(n,hero);
                foreach(var pair in new[]{("Stand_{0}","card"),("Damage_{0}","damage"),("Dead_{0}","dead")}){
                    if(File.Exists(Path.Combine(root,name+"-hdd-"+pair.Item2+".png")))
                        HeroApi.RegisterPortraitFormat(key,pair.Item1,Image(pair.Item2),Image("hdd-"+pair.Item2));
                }
                HeroVoices.Add(n,hero,Path.Combine(root,name));
                HeroSkins.Add(n,hero,root);
                owner.Info("registered|"+key);
            }catch(Exception e){owner.Info("rejected|"+e.Message);}
        }
        owner.OnFieldEntered(map=>{
            if(DbPlayerCore.GetPartySave()==null || DbPlayerCore.GetPartyLeader()==0)return;
            foreach(string k in roster){
                try{owner.Info("reserve|"+k+"|"+HeroApi.RecruitReserve(k));}
                catch(Exception e){owner.Info("reserve failed|"+k+"|"+e.Message);}
            }
            HeroCombat.Enter(owner);
        });
    }
    public void Stop(){HeroCombat.Clear();HeroProgression.Clear();HeroVoices.Clear();HeroSkins.Clear();roster.Clear();}
}

using System;
using System.IO;
using System.Text.Json;
using System.Collections.Generic;
using HarmonyLib;
using UnityEngine;
using CriWare;
using Il2CppInterop.Runtime.InteropTypes.Arrays;

namespace Planeptune.Characters;

internal static class HeroVoices {
    static readonly Dictionary<(uint,bool,uint),string> files=new();
    static readonly Dictionary<string,JsonElement> overrides=new();
    const uint PoolId=0x53565348;
    sealed class Line {
        public Il2CppStructArray<byte> Data=null!;
        public byte[] Levels=null!;
        public int Channels,Rate;
    }
    sealed class Speaker {
        public readonly CriAtomExPlayer Player=new();
        public Line? Current;
    }
    static readonly Dictionary<string,Line> cache=new();
    static readonly Dictionary<int,Speaker> speakers=new();
    static CriAtomExWaveVoicePool? pool;
    static Harmony? hooks;
    internal static int Mouth(GameObject actor){
        if(speakers.TryGetValue(actor.GetInstanceID(),out var speaker) && speaker.Current is {} line &&
            speaker.Player.GetStatus()==CriAtomExPlayer.Status.Playing){
            long ms=speaker.Player.GetTime();
            return VoiceEnvelope.At(line.Levels,ms);
        }
        return 0;
    }
    internal static void Add(uint id,JsonElement hero,string prefix){
        if(!hero.TryGetProperty("voices",out var list))return;
        foreach(var entry in list.EnumerateArray()){
            bool hdd=entry.GetProperty("hdd").GetBoolean();
            uint cat=entry.GetProperty("category").GetUInt32();
            var path=prefix+"-voice-"+(hdd?1:0)+"-"+cat+".wav";
            if(!File.Exists(path))continue;
            if(hooks==null){
                hooks=new Harmony(StudioHeroes.Id+".voice");
                hooks.Patch(AccessTools.DeclaredMethod(typeof(RpgUnit),"PlayCharaVoice"),
                    prefix:new HarmonyMethod(typeof(HeroVoices),nameof(Play)));
            }
            files[(id,hdd,cat)]=path;
            if(entry.TryGetProperty("cues",out var cues))overrides[path]=cues.Clone();
            else overrides.Remove(path);
            cache.Remove(path);
        }
    }
    static Line Read(string path){
        if(cache.TryGetValue(path,out var clip) && clip!=null)return clip;
        var data=File.ReadAllBytes(path);
        if(data.Length<46 || BitConverter.ToInt32(data,0)!=0x46464952 || BitConverter.ToInt32(data,8)!=0x45564157 ||
            BitConverter.ToInt32(data,36)!=0x61746164 || BitConverter.ToInt32(data,40)!=data.Length-44 ||
            BitConverter.ToInt16(data,20)!=1 || BitConverter.ToInt16(data,34)!=16)throw new InvalidDataException(path);
        int channels=BitConverter.ToInt16(data,22),rate=BitConverter.ToInt32(data,24);
        if(channels<1 || channels>2 || rate<8000 || rate>48000 || data.Length-44>rate*channels*60 ||
            (data.Length-44)%(channels*2)!=0)throw new InvalidDataException(path);
        clip=new Line{Data=data,Levels=VoiceEnvelope.Read(data),Channels=channels,Rate=rate};
        if(overrides.TryGetValue(path,out var spans)){
            int end=0;
            foreach(var cue in spans.EnumerateArray())
                end=VoiceEnvelope.Overlay(clip.Levels,end,cue.GetProperty("start").GetInt32(),
                    cue.GetProperty("duration").GetInt32(),cue.GetProperty("level").GetInt32());
        }
        cache[path]=clip;
        return clip;
    }
    static bool Play(RpgUnit __instance,ulong __0,ref bool __result){
        try{
            if(__instance.GetCharaData() is not {} row || !files.TryGetValue((row.IdNumber,__instance.IsTrans(),(uint)(__0/100%1000)),out var path))return true;
            if(__instance.GetCharaStatus()?.IsVoiceOff()==true){__result=false;return false;}
            var clip=Read(path);
            pool??=new CriAtomExWaveVoicePool(8,2,48000,false,PoolId);
            int actor=__instance.gameObject.GetInstanceID();
            if(!speakers.TryGetValue(actor,out var source)){
                if(speakers.Count>=8){
                    int expired=0;
                    foreach(var pair in speakers){
                        var status=pair.Value.Player.GetStatus();
                        if(status==CriAtomExPlayer.Status.Playing || status==CriAtomExPlayer.Status.Prep)continue;
                        expired=pair.Key;break;
                    }
                    if(expired==0)return true;
                    speakers[expired].Player.Dispose();
                    speakers.Remove(expired);
                }
                speakers[actor]=source=new Speaker();
            }
            var player=source.Player;
            player.Stop(true);
            player.SetVoicePoolIdentifier(PoolId);
            player.SetFormat(CriAtomEx.Format.WAVE);
            player.SetNumChannels(clip.Channels);
            player.SetSamplingRate(clip.Rate);
            player.SetData(clip.Data,clip.Data.Length);
            source.Current=clip;
            player.Start();
            if(player.GetStatus()==CriAtomExPlayer.Status.Error)return true;
            __result=true;return false;
        }catch(Exception e){Debug.LogError("[StudioHeroes] "+e);return true;}
    }
    internal static void Clear(){
        hooks?.UnpatchSelf();hooks=null;
        foreach(var s in speakers.Values){s.Player.Stop(true);s.Player.Dispose();}
        pool?.Dispose();pool=null;
        cache.Clear();files.Clear();speakers.Clear();overrides.Clear();
    }
}

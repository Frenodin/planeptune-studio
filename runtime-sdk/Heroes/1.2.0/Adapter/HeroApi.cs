using System;
using System.Collections.Generic;
using System.IO;
using System.Reflection;
using System.Text.Json;
using BepInEx;
using BepInEx.Unity.IL2CPP;
using HarmonyLib;
using Svs.Extender;
using UnityEngine;
using Game.UI.Global.Resource;
using Game.UI.Local;

[assembly: AssemblyVersion("1.0.0.0")]
namespace Svs.Heroes;

[BepInProcess("neptunia-sisters-vs-sisters.exe")]
[BepInPlugin(Guid, "SVS Hero Adapter", "1.2.0")]
[BepInDependency(CorePlugin.Guid, ">=1.0.0 <2.0.0")]
public sealed class HeroAdapter : BasePlugin, IModPackage
{
    public const string Guid = "local.svs.heroes";
    private Harmony? hooks;
    public override void Load()
    {
        if (ModApi.Register("svs.heroes", 1, this) && ModApi.GameBuild == "11797782") AddComponent<HeroMonitor>();
    }
    public void Start(PackageContext owner)
    {
        HeroApi.Context = owner;
        hooks = new Harmony(Guid);
        foreach (var m in new[]{"GetSpriteFace","GetSpriteBattleNormal","GetSpriteBattleDamage","GetSpriteBattleDead"}){
            var prefix=m=="GetSpriteBattleDamage"?nameof(HeroApi.DamageFace):m=="GetSpriteBattleDead"?nameof(HeroApi.DeadFace):nameof(HeroApi.Face);
            hooks.Patch(AccessTools.DeclaredMethod(typeof(GameUiSpriteGlobal.CharaFace),m),prefix:new HarmonyMethod(typeof(HeroApi),prefix));
        }
        hooks.Patch(AccessTools.DeclaredMethod(typeof(GameUiSpriteAtlasesChara),"GetSprite"),prefix:new HarmonyMethod(typeof(HeroApi),nameof(HeroApi.AtlasFace)));
        hooks.Patch(AccessTools.DeclaredMethod(typeof(DbCharaStatus),"CreateTransDirectionPath"),prefix:new HarmonyMethod(typeof(HeroApi),nameof(HeroApi.Direction)));
    }
    public void Stop() { hooks?.UnpatchSelf(); HeroApi.Stop(); }
}

public sealed class HeroMonitor : MonoBehaviour
{
    public HeroMonitor(IntPtr ptr) : base(ptr) { }
    private double next;
    private bool ready;
    private void Update()
    {
        double now=Time.realtimeSinceStartupAsDouble;
        if (now<next) return;
        next=now+.16;
        if(!ready){
            var title=TitleManager.GetTitleManager();
            ready=title?.GetControlPart()==TitleManager.ControlPart.TITLE || DungeonMain.GetDungeonMain()?.IsReadyUI()==true;
            if(!ready)return;
        }
        HeroApi.Refresh();
        HeroApi.UpdateModels();
    }
}

public static class HeroApi
{
    internal sealed class Entry
    {
        internal string Key="", Name="", Description="";
        internal uint Id, Prototype, Sort, NameId, DescriptionId, FirstUnlock;
        internal Color Crystal, Metal;
        internal Sprite BaseFace=null!, HddFace=null!, Card=null!;
        internal readonly Dictionary<string,(Sprite Base,Sprite Hdd)> AdditionalPortraits=new();
        internal DbChara? Row;
        internal DbString? NameRow, DescriptionRow;
        internal readonly List<DbUnlock> Skills=new();
        internal readonly List<uint> TemplateUnlocks=new();
        internal bool Tried, NativeAppearance, ExternalUnlocks;
        internal bool DecorateModel = true;
    }
    private static readonly Dictionary<string,Entry> entries=new();
    private static readonly Dictionary<uint,Entry> bound=new();
    private static DbLibCharaPlayer? characters;
    private static DbLibUnlock? unlocks;
    private static DbStringLibrary? texts;
    private static IntPtr charList, unlockList, textList;
    internal static PackageContext? Context;

    public static string Register(PackageContext owner,string name,string resource,byte[] basePng,byte[] hddPng,byte[] cardPng)
    {
        string key=owner.RegisterText(name,resource);
        var e=new Entry{Key=key};
        e.BaseFace=Portrait(basePng,key+".normal");
        try { e.HddFace=Portrait(hddPng,key+".hdd"); e.Card=Portrait(cardPng,key+".card"); entries.Add(key,e); }
        catch { DestroyPortrait(e.BaseFace); if(e.HddFace!=null)DestroyPortrait(e.HddFace);if(e.Card!=null)DestroyPortrait(e.Card);throw; }
        return key;
    }
    // Independent playable row, but all model, icon, name and voice resources are the prototype's.
    public static string RegisterNativeAppearance(PackageContext owner,string name,string resource)
    {
        string key=owner.RegisterText(name,resource);
        entries.Add(key,new Entry{Key=key,NativeAppearance=true,DecorateModel=false});
        return key;
    }
    public static void RegisterPortraitFormat(string key,string format,byte[] normal,byte[] hdd)
    {
        if(!entries.TryGetValue(key,out var entry) || entry.NativeAppearance || entry.AdditionalPortraits.ContainsKey(format))
            throw new InvalidDataException("Unavailable hero portrait format "+format);
        var face=Portrait(normal,key+"."+format+".normal");
        try {entry.AdditionalPortraits.Add(format,(face,Portrait(hdd,key+"."+format+".hdd")));}
        catch {DestroyPortrait(face);throw;}
    }
    private static void ReadDefinition(Entry e,string json)
    {
        using var doc=JsonDocument.Parse(json);
        var j=doc.RootElement;
        uint Get(string p) => j.GetProperty(p).GetUInt32() is uint n && n>0 ? n : throw new InvalidDataException(p);
        string Str(string p) => j.GetProperty(p).GetString() is string s && s.Length>0 ? s : throw new InvalidDataException(p);
        Color Tint(string p) {
            string s=Str(p);
            if(s.Length!=6 || !uint.TryParse(s,System.Globalization.NumberStyles.HexNumber,System.Globalization.CultureInfo.InvariantCulture,out uint rgb))throw new InvalidDataException(p);
            return new Color(((rgb>>16)&255)/255f,((rgb>>8)&255)/255f,(rgb&255)/255f);
        }
        e.Id=Get("id");e.Prototype=Get("prototype");e.Sort=Get("sort");e.FirstUnlock=Get("firstUnlock");
        if (e.Id==e.Prototype) throw new InvalidDataException("Overlapping hero IDs");
        if (!e.NativeAppearance) {
            e.NameId=Get("nameId");e.DescriptionId=Get("descriptionId");e.Name=Str("name");e.Description=Str("description");
            if(e.NameId==e.DescriptionId)throw new InvalidDataException("Overlapping text IDs");
            e.DecorateModel=!j.TryGetProperty("decorateModel",out var decorate) || decorate.GetBoolean();
            if(e.DecorateModel){e.Crystal=Tint("crystal");e.Metal=Tint("metal");}
        }
        e.TemplateUnlocks.Clear();
        e.ExternalUnlocks=j.TryGetProperty("externalUnlocks",out var externalUnlocks) && externalUnlocks.GetBoolean();
        foreach(var value in j.GetProperty("prototypeUnlocks").EnumerateArray()){
            uint id=value.GetUInt32();
            if(e.TemplateUnlocks.Contains(id))throw new InvalidDataException("Duplicate unlock "+id);
            e.TemplateUnlocks.Add(id);
        }
    }

    private static Sprite Portrait(byte[] bytes,string key)
    {
        var tex=new Texture2D(2,2);
        try {
            if(!ImageConversion.LoadImage(tex,bytes,true) || tex.width<32 || tex.height<32)throw new InvalidDataException(key);
            tex.name=key; tex.wrapMode=TextureWrapMode.Clamp;tex.hideFlags=HideFlags.DontUnloadUnusedAsset;
            var sprite=Sprite.Create(tex,new Rect(0,0,tex.width,tex.height),new Vector2(.5f,.5f));
            sprite.name=key; sprite.hideFlags=HideFlags.DontUnloadUnusedAsset; return sprite;
        } catch { UnityEngine.Object.Destroy(tex); throw; }
    }
    private static void DestroyPortrait(Sprite s) { var t=s.texture;UnityEngine.Object.Destroy(s);UnityEngine.Object.Destroy(t); }
    private static DbString Text(uint id,string s)=>new(){id_=id,jpText_=s,enText_=s,chText_=s,chs_text_=s,krText_=s};
    private static void Add<T>(DbLibrary<T> lib,T row) where T:DbStructBase,new()
    {
        var list=lib.GetList();list.Add(row);
        try { if(lib.is_create_dictionary_)lib.datas_dictionary_.Add(row.IdNumber,row); }
        catch {list.Remove(row);throw;}
    }
    private static void Remove<T>(DbLibrary<T>? lib,T? row) where T:DbStructBase,new()
    {
        if(lib==null || row==null)return;
        var dict=lib.datas_dictionary_;
        if(dict!=null && dict.ContainsKey(row.IdNumber) && dict[row.IdNumber].Pointer==row.Pointer)dict.Remove(row.IdNumber);
        lib.GetList()?.Remove(row);
    }
    private static void Detach(Entry e)
    {
        if(e.Row!=null)bound.Remove(e.Id);
        Remove(characters,e.Row);
        foreach(var u in e.Skills)Remove(unlocks,u);
        Remove(texts,e.DescriptionRow); Remove(texts,e.NameRow);
        e.Skills.Clear(); e.Row=null;e.NameRow=e.DescriptionRow=null;
    }
    private static void Bind(Entry e)
    {
        var cl=characters!;var ul=unlocks!;var tl=texts!;
        var p=cl.SearchData(e.Prototype,false);
        if(p==null || p.TransModelNum==p.BaseModelNum || cl.SearchData(e.Id,false)!=null ||
            (!e.NativeAppearance && (tl.SearchData(e.NameId,false)!=null || tl.SearchData(e.DescriptionId,false)!=null)) ||
            DbDataManager.SearchCharaEnemy(e.Id,false)!=null)throw new InvalidDataException("Hero, prototype or text ID");
        var learned=new List<DbUnlock>();
        foreach(uint templateId in e.TemplateUnlocks){
            var original=ul.SearchData(templateId,false);
            if(original==null || original.key_chara_id_!=e.Prototype)throw new InvalidDataException("Prototype unlock "+templateId);
            uint id=checked(e.FirstUnlock+original.IdNumber);
            if(ul.SearchData(id,false)!=null)throw new InvalidDataException("Occupied unlock "+id);
            learned.Add(new DbUnlock(original){id_=id,key_chara_id_=e.Id});
        }
        if(learned.Count==0 && !e.ExternalUnlocks)throw new InvalidDataException("No prototype unlocks");
        var row=new DbChara(p){id_=e.Id,sort_id_=e.Sort,flag_=new DbFlag(p.Flag)};
        DbFlagAccessor.SetFlag(row.Flag,(uint)DefDatabase.CharaFlag.PLAYER_TROPHY,(uint)DefDatabase.CharaFlag.MAX,false);
        if(!DbCharaAccessor.IsPlayer(row) || DbCharaAccessor.IsPlayerTrophy(row))throw new InvalidDataException("Playable hero flags");
        try {
            if(!e.NativeAppearance){
                var name=Text(e.NameId,e.Name);var desc=Text(e.DescriptionId,e.Description);
                Add(tl,name);e.NameRow=name;Add(tl,desc);e.DescriptionRow=desc;
                row.name_id_=e.NameId;row.description_id_=e.DescriptionId;
            }
            foreach(var u in learned){Add(ul,u);e.Skills.Add(u);}
            Add(cl,row);e.Row=row;
            if(DbDataManager.SearchCharaPlayer(e.Id,false)?.Pointer!=row.Pointer ||
                DbCharaAccessor.GetName(row)!=(e.NativeAppearance?DbCharaAccessor.GetName(p):e.Name))throw new InvalidDataException("Native hero lookup");
            bound.Add(e.Id,e);
            Context!.Info($"hero.bound|{e.Key}|id={e.Id}|model={row.BaseModelNum}/{row.TransModelNum}|unlocks={e.Skills.Count}");
        }catch{Detach(e);throw;}
    }
    internal static void Refresh()
    {
        if(Context==null || entries.Count==0)return;
        var cl=DbDataManager.GetLibCharaPlayer();var ul=DbDataManager.GetLibUnlock();
        var tl=DbStrManager.GetLibDataComponent(DbStrManager.ComponentList.DATABASE);
        var c=cl?.GetList();var u=ul?.GetList();var t=tl?.GetList();
        if(c==null || u==null || t==null || c.Count==0 || u.Count==0 || t.Count==0)return;
        if(c.Pointer!=charList || u.Pointer!=unlockList || t.Pointer!=textList){
            foreach(var e in entries.Values){Detach(e);e.Tried=false;}
            characters=cl;unlocks=ul;texts=tl;charList=c.Pointer;unlockList=u.Pointer;textList=t.Pointer;
        }
        foreach(var e in entries.Values)if(!e.Tried && ModApi.TryGetText(e.Key,out string json)){
            e.Tried=true;try{ReadDefinition(e,json);Bind(e);}catch(Exception ex){Context.Info($"hero.rejected|{e.Key}|{ex.Message}");}
        }
    }
    public static bool RecruitReserve(string key)
    {
        Refresh();
        if(!entries.TryGetValue(key,out var e) || e.Row==null)return false;
        return DbPlayerCore.IsInPartyMember(e.Id) || DbPlayerCore.InPartyMember(e.Id,false);
    }
    public static bool RecruitLeader(string key)
    {
        Refresh();
        if(!entries.TryGetValue(key,out var e) || e.Row==null)return false;
        bool present=DbPlayerCore.IsInPartyMember(e.Id);
        if(present && DbPlayerCore.GetBattleMemberID(0)==e.Id && DbPlayerCore.GetPartyLeader()==e.Id)return true;
        var formation=DbPlayerCore.GetPartySave().FormationSave;
        uint[] members=formation.BattleMember, partners=formation.PartnerMember;
        uint previous=DbPlayerCore.GetPartyLeader();
        if(!present && !DbPlayerCore.InPartyMember(e.Id,false))return false;
        bool selected=false;
        try {
            if(DbPlayerCore.GetBattleMemberID(0)!=e.Id && !DbPlayerCore.InBattleMember(e.Id,0))return false;
            if(DbPlayerCore.GetPartyLeader()!=e.Id && !DbPlayerCore.SetPartyLeader(e.Id,true))return false;
            selected=DbPlayerCore.GetPartyLeaderCharaStatus()?.GetCharaID()==e.Id;
            return selected;
        } finally {
            if(!selected){
                if(!present)DbPlayerCore.OutPartyMember(e.Id);
                for(int i=0;i<members.Length;i++)formation.BattleMember[i]=members[i];
                for(int i=0;i<partners.Length;i++)formation.PartnerMember[i]=partners[i];
                DbPlayerCore.SetPartyLeader(previous,true);
            }
        }
    }
    private static bool ResolveFace(DbChara row,string format,ref Sprite result)
    {
        if(row==null || !bound.TryGetValue(row.IdNumber,out var e) || e.Row?.Pointer!=row.Pointer)return true;
        // The native atlas formats the row's inherited face names using THIS row's saved
        // transformation. Keeping its ID preserves two simultaneous, independent forms.
        if(e.NativeAppearance)return true;
        var save=DbPlayerCore.SearchPartyCharaSave(e.Id);
        bool hdd=save!=null && DbCharaSaveAccessor.GetTransLevel(save)==DefDatabase.TransLevel.Level_1;
        if(e.AdditionalPortraits.TryGetValue(format,out var portraits))result=hdd?portraits.Hdd:portraits.Base;
        else result=format=="Stand_{0}"?e.Card:(hdd?e.HddFace:e.BaseFace);
        return false;
    }
    internal static bool Face(DbChara __0,ref Sprite __result)=>ResolveFace(__0,"Face_{0}",ref __result);
    internal static bool DamageFace(DbChara __0,ref Sprite __result)=>ResolveFace(__0,"Damage_{0}",ref __result);
    internal static bool DeadFace(DbChara __0,ref Sprite __result)=>ResolveFace(__0,"Dead_{0}",ref __result);
    private static readonly HashSet<string> portraitFormats=new();
    internal static bool AtlasFace(string __0,DbChara __1,ref Sprite __result)
    {
        bool native=ResolveFace(__1,__0,ref __result);
        if(!native){
            if(portraitFormats.Add(__0))Context?.Info("hero.portrait-format|"+__0);
        }
        return native;
    }
    // On this build the direction-number getter shares its native body with GetCharaID.
    // Only the cinematic resource path is inherited from the prototype.
    internal static bool Direction(DbCharaStatus __instance,ref string __0,ref bool __result)
    {
        if(!bound.TryGetValue(__instance.GetCharaID(),out var e) || DbPlayerCore.GetPartyCharaStatus(e.Prototype) is not {} p)return true;
        __result=p.CreateTransDirectionPath(out string path);__0=path;return false;
    }
    internal static void UpdateModels(){if(bound.Count!=0)HeroModels.Update(bound);}
    internal static void Stop()
    {
        HeroModels.Clear();
        foreach(var e in entries.Values){
            Detach(e);
            if(!e.NativeAppearance){DestroyPortrait(e.BaseFace);DestroyPortrait(e.HddFace);DestroyPortrait(e.Card);}
            foreach(var pair in e.AdditionalPortraits.Values){DestroyPortrait(pair.Base);DestroyPortrait(pair.Hdd);}
            e.AdditionalPortraits.Clear();
        }
        entries.Clear();bound.Clear();portraitFormats.Clear();charList=unlockList=textList=IntPtr.Zero;characters=null;unlocks=null;texts=null;Context=null;
    }
}

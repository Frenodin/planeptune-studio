using System;
using System.Collections.Generic;
using System.IO;
using System.Reflection;
using System.Text.Json;
using BepInEx;
using BepInEx.Unity.IL2CPP;
using Game.UI.MainMenu.Local;
using Game.UI.MainMenu.Top.List;
using HarmonyLib;
using Svs.Extender;
using UnityEngine;

[assembly: AssemblyVersion("1.0.0.0")]
namespace Svs.Quests;

[BepInProcess("neptunia-sisters-vs-sisters.exe")]
[BepInPlugin(Guid,"SVS Quest Adapter","1.0.0")]
[BepInDependency(CorePlugin.Guid,">=1.0.0 <2.0.0")]
public sealed class QuestAdapter : BasePlugin, IModPackage
{
    public const string Guid="local.svs.quests";
    private Harmony? hooks;
    public override void Load()
    {
        if(ModApi.Register("svs.quests",1,this) && ModApi.GameBuild=="11797782") AddComponent<QuestMonitor>();
    }
    public void Start(PackageContext owner)
    {
        QuestApi.Context=owner;
        hooks=new Harmony(Guid);
        foreach(string method in new[]{"IsExceptionNode","IsSystemLockNode"})
            hooks.Patch(AccessTools.DeclaredMethod(typeof(GameUiMainMenuTopList),method),
                postfix:new HarmonyMethod(typeof(QuestApi),nameof(QuestApi.FieldJournal)));
    }
    public void Stop(){hooks?.UnpatchSelf();QuestApi.Stop();}
}

public sealed class QuestMonitor : MonoBehaviour
{
    public QuestMonitor(IntPtr ptr):base(ptr){}
    private double nextCheck;
    private void Update()
    {
        double now=Time.realtimeSinceStartupAsDouble;
        if(now<nextCheck)return;
        nextCheck=now+.2;
        if(DungeonMain.GetDungeonMain()?.IsReadyUI()==true ||
           (TitleManager.GetTitleManager()==null && WorldManager.GetWorldManager()!=null && RpgCore.IsReadyWorldSystem()))
            QuestApi.Refresh();
    }
}

public static class QuestApi
{
    internal static PackageContext? Context;
    private sealed class Entry
    {
        internal string Key="", Name="", Comment="";
        internal uint Id,Account,NameId,CommentId,Prerequisite,Map,Needed,Amount,Reward,Quantity;
        internal bool Tried;
        internal DbTweetOrder? Row;
        internal DbString? TitleText,CommentText;
    }
    private static readonly Dictionary<string,Entry> entries=new();
    private static DbLibTweetOrder? orders;
    private static DbStringLibrary? strings;
    private static IntPtr orderList,textList;

    public static string RegisterCollection(PackageContext owner,string name,string jsonPath)
    {
        string key=owner.RegisterText(name,jsonPath);
        entries.Add(key,new Entry{Key=key});
        return key;
    }
    private static void Parse(Entry e,string json)
    {
        using var doc=JsonDocument.Parse(json);
        var j=doc.RootElement;
        uint Number(JsonElement obj,string key)=>obj.GetProperty(key).GetUInt32();
        e.Id=Number(j,"id"); e.Account=Number(j,"account");
        e.NameId=Number(j,"nameId"); e.CommentId=Number(j,"commentId");
        e.Name=j.GetProperty("name").GetString()??""; e.Comment=j.GetProperty("comment").GetString()??"";
        e.Prerequisite=Number(j,"requireQuest"); e.Map=Number(j,"map");
        var goal=j.GetProperty("objective"); e.Needed=Number(goal,"item");e.Amount=Number(goal,"count");
        var reward=j.GetProperty("reward"); e.Reward=Number(reward,"item");e.Quantity=Number(reward,"count");
        if(e.Id==0 || e.NameId==0 || e.CommentId==0 || e.NameId==e.CommentId || e.Name.Length==0 || e.Comment.Length==0 ||
           e.Amount==0 || e.Amount>int.MaxValue || e.Quantity==0 || e.Quantity>int.MaxValue)
            throw new InvalidDataException("Invalid order IDs, text or quantities");
    }
    private static void Add<T>(DbLibrary<T> lib,T row) where T:DbStructBase,new()
    {
        var list=lib.GetList(); list.Add(row);
        try{if(lib.is_create_dictionary_)lib.datas_dictionary_.Add(row.IdNumber,row);}
        catch{list.Remove(row);throw;}
    }
    private static void Remove<T>(DbLibrary<T>? lib,T? row) where T:DbStructBase,new()
    {
        if(lib==null || row==null)return;
        var dict=lib.datas_dictionary_;
        if(dict!=null && dict.ContainsKey(row.IdNumber) && dict[row.IdNumber].Pointer==row.Pointer)dict.Remove(row.IdNumber);
        lib.GetList()?.Remove(row);
    }
    private static void Unbind(Entry e)
    {
        Remove(orders,e.Row); Remove(strings,e.CommentText);Remove(strings,e.TitleText);
        e.Row=null;e.CommentText=e.TitleText=null;
    }
    private static DbString Text(uint id,string value)=>new(){id_=id,jpText_=value,enText_=value,chText_=value,chs_text_=value,krText_=value};
    private static DbRequire Require(DefDatabase.RequireType type,uint target)=>new(){
        type_=type,func_=DefDatabase.RequireFunc.EQUAL,target_=target,data_=1
    };
    private static void Bind(Entry e)
    {
        var lib=orders!;var text=strings!;
        if(lib.SearchData(e.Id,false)!=null || text.SearchData(e.NameId,false)!=null || text.SearchData(e.CommentId,false)!=null)
            throw new InvalidDataException("Order or text ID already occupied");
        if(DbDataManager.SearchTweetAccount(e.Account)==null || DbDataManager.SearchQuest(e.Prerequisite)==null ||
           DbDataManager.SearchDungeon(e.Map)==null || DbDataManager.SearchItem(e.Needed)==null || DbDataManager.SearchItem(e.Reward)==null)
            throw new InvalidDataException("Missing account, story quest, map or item");
        var row=new DbTweetOrder{id_=e.Id,account_id_=e.Account,order_type_=DefDatabase.TweetOrderType.ITEM_COLLECTION,
            title_id_=e.NameId,comment_id_=e.CommentId,start_timing_require_=Require(DefDatabase.RequireType.QUEST_ACHIEVE,e.Prerequisite),
            end_timing_require_=Require(DefDatabase.RequireType.ORDER_ACHIEVE,e.Id)};
        var goal=row.target_ ?? new DbTweetOrderTarget();
        row.target_=goal;goal.target_data_=e.Needed;goal.target_count_=e.Amount;
        var reward=row.reward_ ?? new DbTweetOrderReward();
        row.reward_=reward;
        var slots=reward.reward_item_;
        if(slots==null || slots.Length==0) throw new InvalidDataException("Missing native reward slots");
        slots[0]=new DbTweetOrderRewardItem{item_id_=e.Reward,count_=e.Quantity};
        try{
            var title=Text(e.NameId,e.Name);Add(text,title);e.TitleText=title;
            var comment=Text(e.CommentId,e.Comment);Add(text,comment);e.CommentText=comment;
            Add(lib,row);e.Row=row;
            if(DbDataManager.SearchTweetOrder(e.Id)?.Pointer!=row.Pointer || DbTweetOrderAccessor.GetTitle(row)!=e.Name ||
               DbTweetOrderAccessor.GetComment(row)!=e.Comment)throw new InvalidDataException("Native quest journal lookup");
            Context!.Info($"quest.bound|{e.Key}|id={e.Id}|name={e.Name}|objective={e.Needed}:{e.Amount}|reward={e.Reward}:{e.Quantity}");
        }catch{Unbind(e);throw;}
    }
    internal static void Refresh()
    {
        if(Context==null || entries.Count==0)return;
        var lib=DbDataManager.GetLibTweetOrder();var text=DbStrManager.GetLibDataComponent(DbStrManager.ComponentList.TWEET);
        var rows=lib?.GetList();var words=text?.GetList();
        if(rows==null || words==null || rows.Count==0 || words.Count==0)return;
        if(rows.Pointer!=orderList || words.Pointer!=textList){
            foreach(var e in entries.Values){Unbind(e);e.Tried=false;}
            orders=lib;strings=text;orderList=rows.Pointer;textList=words.Pointer;
        }
        foreach(var e in entries.Values){
            if(!e.Tried && ModApi.TryGetText(e.Key,out string content)){
                e.Tried=true;
                try{Parse(e,content);Bind(e);}catch(Exception ex){Context.Info($"quest.rejected|{e.Key}|{ex.Message}");}
            }
            if(e.Row!=null && DbPlayerCore.IsQuestAchieve(e.Prerequisite) && DbPlayerCore.GetTweetOrderSave(e.Id,false)==null){
                var rec=DbPlayerCore.GetTweetOrderSave(e.Id,true);
                if(rec!=null){DbTweetOrderSaveAccessor.SetNew(rec,true);Context.Info($"quest.available|{e.Key}|id={rec.ID}");}
            }
        }
    }
    private static bool InField(Entry e)=>e.Row!=null && DungeonMain.GetDungeonMain() is {} field &&
        field.IsReadyUI() && field.IsEventEnd() && RpgCore.GetDungeonDatabase()?.IdNumber==e.Map && DbPlayerCore.IsQuestAchieve(e.Prerequisite);
    internal static void FieldJournal(EnumContentsKind __0,ref bool __result)
    {
        if(__0!=EnumContentsKind.MUTTER || !__result)return;
        foreach(var e in entries.Values)if(InField(e)){__result=false;return;}
    }
    public static bool AcceptInField(string key)
    {
        Refresh();
        return entries.TryGetValue(key,out var e) && InField(e) && !DbPlayerCore.IsTweetOrderAchieve(e.Id) &&
            DbPlayerCore.IsExecTweetOrderAccept(e.Id) && DbPlayerCore.ExecTweetOrderAccept(e.Id);
    }
    public static bool ReportInField(string key)
    {
        Refresh();
        return entries.TryGetValue(key,out var e) && InField(e) && DbPlayerCore.IsTweetOrderAccept(e.Id) &&
            !DbPlayerCore.IsTweetOrderAchieve(e.Id) && DbPlayerCore.IsExecTweetOrderAchieve(e.Id) &&
            DbPlayerCore.ExecTweetOrderAchieve(e.Id,out _);
    }
    internal static void Stop()
    {
        foreach(var e in entries.Values)Unbind(e);
        entries.Clear();orders=null;strings=null;orderList=textList=IntPtr.Zero;Context=null;
    }
}

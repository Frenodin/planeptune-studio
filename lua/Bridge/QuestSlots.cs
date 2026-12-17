using System;
using System.Collections.Generic;
using System.IO;
using System.Security.Cryptography;
using System.Text.Json;

namespace Svs.LuaHost;

internal sealed partial class Session {
    internal const string QuestSuffix=".svsquests.json";
    private readonly Dictionary<string,JsonElement> books=new(StringComparer.Ordinal);
    private bool badBook;
    private static string DigestSlot(string path)=>Convert.ToHexString(SHA256.HashData(File.ReadAllBytes(path)));
    private void ReadBooks(string? path){
        books.Clear();badBook=false;
        if(path==null || !File.Exists(path+QuestSuffix))return;
        try{
            using var doc=JsonDocument.Parse(Read(path+QuestSuffix,8*1024*1024));
            var root=doc.RootElement;
            if(root.GetProperty("format").GetInt32()!=1 || root.GetProperty("sha256").GetString()!=DigestSlot(path))
                throw new InvalidDataException("quest data does not match save slot");
            foreach(var mod in root.GetProperty("mods").EnumerateObject()){
                if(mod.Name.Length>80 || books.Count>=128 || mod.Value.ValueKind!=JsonValueKind.Object)
                    throw new InvalidDataException("invalid quest book");
                books.Add(mod.Name,mod.Value.Clone());
            }
            log("lua.quests|loaded|"+Path.GetFileName(path)+"|"+books.Count);
        }catch(Exception e){
            books.Clear();badBook=true;Fault("quest.load",e);
        }
    }
    private JsonElement? Book(string id)=>books.TryGetValue(id,out var book)?book:null;
    internal Dictionary<string,JsonElement>? CopyBooks()=>badBook?null:new(books,StringComparer.Ordinal);
    internal void SaveBooks(string path,Dictionary<string,JsonElement>? snapshot){
        if(snapshot==null || !File.Exists(path) || (snapshot.Count==0 && !File.Exists(path+QuestSuffix)))return;
        string side=path+QuestSuffix,temp=side+"."+Guid.NewGuid().ToString("N")+".tmp";
        try{
            var payload=JsonSerializer.SerializeToUtf8Bytes(new{format=1,sha256=DigestSlot(path),mods=snapshot});
            if(payload.Length>8*1024*1024)throw new InvalidDataException("quest book size");
            File.WriteAllBytes(temp,payload);
            File.Move(temp,side,true);
            log("lua.quests|saved|"+Path.GetFileName(path)+"|"+snapshot.Count);
        }catch(Exception e){Fault("quest.save",e);}
        finally{
            try{if(File.Exists(temp))File.Delete(temp);}catch(Exception e){Fault("quest.cleanup",e);}
        }
    }
}

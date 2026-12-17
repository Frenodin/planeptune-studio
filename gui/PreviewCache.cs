using System;
using System.Collections.Generic;
using System.IO;
using System.Text;
using System.Security.Cryptography;

namespace Svs.ModManager {
    internal static class PreviewCache {
        sealed class Item {
            internal string Key;
            internal object Value;
            internal long Bytes;
        }
        const long Limit=192L*1024*1024;
        static readonly LinkedList<Item> order=new LinkedList<Item>();
        static readonly Dictionary<string,LinkedListNode<Item>> items=new Dictionary<string,LinkedListNode<Item>>();
        internal static long Bytes,Hits;
        internal static T Get<T>(string key) where T:class {
            lock(order){
                LinkedListNode<Item> node;
                if(!items.TryGetValue(key,out node))return null;
                order.Remove(node);order.AddFirst(node);
                Hits++;
                return (T)node.Value.Value;
            }
        }
        internal static void Put(string key,object value,long bytes){
            if(bytes<0 || bytes>Limit/2)return;
            lock(order){
                if(items.ContainsKey(key))return;
                Bytes+=bytes;
                items.Add(key,order.AddFirst(new Item{Key=key,Value=value,Bytes=bytes}));
                while(Bytes>Limit || items.Count>1024){
                    var last=order.Last.Value;
                    Bytes-=last.Bytes;
                    items.Remove(last.Key);
                    order.RemoveLast();
                }
            }
        }
        internal static string Hash(string payload){
            using(var sha=SHA256.Create()){
                using(var stream=new CryptoStream(Stream.Null,sha,CryptoStreamMode.Write))
                using(var writer=new StreamWriter(stream,new UTF8Encoding(false),16384))
                    writer.Write(payload);
                return Convert.ToBase64String(sha.Hash);
            }
        }
        internal static string Motion(string source,IEnumerable<string> paths){
            var value=new StringBuilder(source);
            foreach(string path in paths){
                if(String.IsNullOrEmpty(path))continue;
                var file=new FileInfo(path);
                value.Append('|').Append(path);
                if(file.Exists)value.Append(':').Append(file.Length).Append(':').Append(file.LastWriteTimeUtc.Ticks);
            }
            return "pose/"+Hash(value.ToString())+"/";
        }
    }
}

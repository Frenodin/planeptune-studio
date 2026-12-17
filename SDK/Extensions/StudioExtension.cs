// Public wire contract shared by Planeptune Studio and the standalone C# SDK.
using System;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using System.Text;
using System.Text.RegularExpressions;
using System.Web.Script.Serialization;

namespace Planeptune.Extensions {
    public sealed class Operation {
        public string id, kind, ru, en;
        public string[] categories;
    }
    public sealed class Manifest {
        public int api;
        public string id, ru, en, entry, sha256;
        public string[] capabilities;
        public Operation[] actions;

        static void Check(bool valid,string reason){
            if(!valid)throw new InvalidDataException(reason);
        }
        static bool Key(string input){
            return input!=null && Regex.IsMatch(input,@"\A[a-z][a-z0-9._-]{0,62}\z");
        }
        static bool Title(string s){
            return !String.IsNullOrWhiteSpace(s) && s.Length<=100 && !s.Any(Char.IsControl);
        }
        public void Validate(int hostApi,string[] available,bool english){
            Check(api==hostApi,(english?"Requires API ":"Требуется API ")+api+
                (english?", editor supports ":", редактор поддерживает ")+hostApi);
            Check(Key(id) && Title(ru) && Title(en),"id / ru / en");
            Check(entry!=null && Regex.IsMatch(entry,@"\A[A-Za-z0-9][A-Za-z0-9_-]{0,63}\.exe\z"),"entry · .exe");
            Check(sha256!=null && Regex.IsMatch(sha256,@"\A[0-9a-f]{64}\z"),"SHA-256");
            Check(capabilities!=null && capabilities.Length<=12 && capabilities.All(Key) &&
                capabilities.Distinct().Count()==capabilities.Length,"capabilities");
            foreach(string item in capabilities)
                Check(available.Contains(item),(english?"Unavailable capability · ":"Возможность недоступна · ")+item);
            Check(capabilities.Contains("selection.read"),"selection.read");
            Check(actions!=null && actions.Length>=1 && actions.Length<=12,"actions · 1–12");
            var ids=new HashSet<string>();
            foreach(var a in actions){
                Check(a!=null && Key(a.id) && ids.Add(a.id) && Title(a.ru) && Title(a.en),"action · id / ru / en");
                Check(a.kind=="panel" || a.kind=="command","action · kind");
                Check(a.kind!="panel" || capabilities.Contains("panel.show"),"panel.show");
                Check(a.categories==null || (a.categories.Length>=1 && a.categories.Length<=64 && a.categories.All(Key)),
                    "categories");
            }
        }
    }
    public sealed class Selection {
        public string kind,name,modelKey;
        public int id,level;
        public Dictionary<string,int> stats;
    }
    public sealed class Request {
        public int api;
        public string language,action;
        public Selection selection;
    }
    public sealed class Reply {
        public string command,message;
        public static Reply Note(string message){return new Reply{command="message",message=message};}
        public static Reply Pin(string message){return new Reply{command="pin",message=message};}
        public void Validate(Manifest manifest){
            if(command!="message" && command!="pin")throw new InvalidDataException("command");
            if(command=="pin" && !manifest.capabilities.Contains("record.pin"))throw new InvalidDataException("record.pin");
            if(String.IsNullOrWhiteSpace(message) || message.Length>1000 || message.Any(Char.IsControl))
                throw new InvalidDataException("message · 1–1000");
        }
    }
    public static class Api {
        public const int Version=2;
        public const string Ready="STUDIO-READY-2";
        public static readonly string[] Available={"selection.read","panel.show","record.pin"};
        public static JavaScriptSerializer Json(){
            return new JavaScriptSerializer{MaxJsonLength=65536,RecursionLimit=10};
        }
        public static int Run(Func<Request,Reply> handler){
            try{
                Console.InputEncoding=new UTF8Encoding(false);
                Console.OutputEncoding=new UTF8Encoding(false);
                var request=Json().Deserialize<Request>(Console.ReadLine());
                if(request==null || request.api!=Version || request.selection==null)
                    throw new InvalidDataException("Requires API "+Version+" and selection.read");
                Console.WriteLine(Ready);
                Console.Out.Flush();
                var result=handler(request);
                Console.WriteLine(Json().Serialize(result));
                return 0;
            }catch(Exception e){
                Console.Error.WriteLine(e.GetBaseException().Message);
                return 1;
            }
        }
    }
}

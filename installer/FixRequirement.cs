using System;
using System.IO;
using System.Linq;
using System.Security.Cryptography;

namespace Svs.ModManager {
    public static class FixRequirement {
        public const string GameExe="neptunia-sisters-vs-sisters.exe";
        public const string Current="1.0.3";
        public const string Releases="https://github.com/Frenodin/neptunia-svs-fix/releases/";
        public const string Release=Releases+"tag/v"+Current;
        public const string SetupName="SVS-Fix-"+Current+"-Setup-x64.exe";
        // SVS Fix 1.0.3 x64. The Doorstop paths are configurable, so check their values separately.
        const string PluginHash="750367F9DA2CAE488F28547F8D92181F00EC51E292F2F70D9737694C4C417BCE";
        static readonly string[] Loader={
            @"winhttp.dll",
            @"doorstop_config.ini",
            @"dotnet\coreclr.dll",
            @"BepInEx\core\BepInEx.Unity.IL2CPP.dll",
            @"BepInEx\core\BepInEx.Core.dll",
            @"BepInEx\core\Il2CppInterop.Runtime.dll",
            @"BepInEx\core\Il2CppInterop.HarmonySupport.dll",
            @"BepInEx\core\0Harmony.dll",
            @"BepInEx\core\BepInEx.Preloader.Core.dll",
            @"BepInEx\svs-native\svs_floor.dll",
        };
        static readonly string[] LoaderHashes={
            "0F39399EBA05DEA9419781187AE2A6B0555AFCDF1859F1319B6213BE7729013B",
            null,
            "FE0AE2120E2B298E1C40F8FDA3845AA44D3DA6AFE3037AF4F982B0DD63E4356E",
            "E46B8D51D34F09317897AD0797302055E193C5FDAD7DD2CAC8710C41C28A76B7",
            "8C3FF9591881426EB4A271CDD1969EEC5B7E3F29F164EE070FBDDAED18A465AF",
            "7603CB8859C78492266CC10A80B6C47D580F6FB61131F50B2D0B3A3CAA771491",
            "05F6D8BC198A42DD3B35986EC39106FA1E820DB4566105F3557B585675CB3953",
            "6C898933B52149E8BCF6722305C7E4D94ADD47C9E53B364096F91721624C0877",
            "FB95E1CD0204F7D3335EAB98AF516F87383FB2ACA9ED2C637465ED1C967C1774",
            "85DD3C838F51446C5FC73AA2600115D0EC873EADD551111F0518AA6273CC0265",
        };
        static bool Doorstop(string file){
            string section="";
            var required=new System.Collections.Generic.Dictionary<string,string>(StringComparer.OrdinalIgnoreCase){
                {"General.enabled","true"},{"General.target_assembly",@"BepInEx\core\BepInEx.Unity.IL2CPP.dll"},
                {"Il2Cpp.coreclr_path",@"dotnet\coreclr.dll"},{"Il2Cpp.corlib_dir","dotnet"}
            };
            var seen=new System.Collections.Generic.HashSet<string>(StringComparer.OrdinalIgnoreCase);
            foreach(string raw in File.ReadLines(file)){
                string line=raw.Trim();
                if(line.StartsWith("[") && line.EndsWith("]")){section=line.Substring(1,line.Length-2).Trim();continue;}
                int eq=line.IndexOf('=');
                if(eq<1 || line.StartsWith(";") || line.StartsWith("#"))continue;
                string key=section+"."+line.Substring(0,eq).Trim(),expected;
                if(!required.TryGetValue(key,out expected))continue;
                string value=line.Substring(eq+1).Trim().Replace('/','\\');
                if(value.StartsWith(@".\"))value=value.Substring(2);
                if(!seen.Add(key) || !String.Equals(value,expected,StringComparison.OrdinalIgnoreCase))return false;
            }
            return seen.Count==required.Count;
        }
        static string Hash(string path){
            using(var file=File.OpenRead(path))using(var sha=SHA256.Create())
                return BitConverter.ToString(sha.ComputeHash(file)).Replace("-","");
        }
        static string MissingFiles(string[] missing,bool en){
            return (en?"Incomplete loader. Missing or empty files\n":"Загрузчик установлен не полностью. Отсутствуют или пусты файлы\n")+
                String.Join(", ",missing)+"\n"+Repair(en);
        }
        static string Repair(bool en){
            return en?"Open SVS Fix 1.0.3 and choose Repair / update.":
                "В установщике SVS Fix 1.0.3 нажмите «Обновить / восстановить».";
        }
        public static string Guide(bool en){
            return (en?"Use Frenodin's SVS Fix for Neptunia: Sisters VS Sisters. BepInEx IL2CPP is included.":
                "Нужен SVS Fix от Frenodin для Neptunia: Sisters VS Sisters. BepInEx IL2CPP уже в комплекте.")+"\n"+SetupName;
        }
        public static string Inspect(string game,bool en,out string version){
            version=null;
            try{
                if(String.IsNullOrWhiteSpace(game) || !Path.IsPathRooted(game) || !File.Exists(Path.Combine(game,GameExe)))
                    return en?"Choose the game folder containing "+GameExe:"Выберите папку игры с файлом "+GameExe;
                string be=Path.Combine(game,"BepInEx");
                var missing=Loader.Where(rel=>!File.Exists(Path.Combine(game,rel))||new FileInfo(Path.Combine(game,rel)).Length==0).ToArray();
                if(missing.Length==Loader.Length)return en?"Install SVS Fix in the selected Steam game folder.":"Установите SVS Fix в выбранную папку игры Steam.";
                var plugins=new[]{@"plugins\SvsFix.dll",@"plugins\SvsFix\SvsFix.dll"}
                    .Select(rel=>Path.Combine(be,rel)).Where(File.Exists).ToArray();
                if(missing.Length>0 && plugins.Length==0)return MissingFiles(missing,en);
                if(plugins.Length==0)return en?"Install SvS Fix by Frenodin, then check again. SvsFix.dll is missing.":"Установите SVS Fix от Frenodin и повторите проверку. Отсутствует SvsFix.dll.";
                if(plugins.Length>1)return en?"Two copies of SvS Fix detected. Keep one active copy.":"Обнаружены две копии SvS Fix. Оставьте одну активную копию.";
                switch(Hash(plugins[0])){
                    case PluginHash:break;
                    case "8D7E0956984020F5A26E1FD9FE8BC2D623465FB015E580575AFC17EA737CECDD":
                    case "42A1A20AA5C7E8CFFE34EE55CAEE8E7FEA9A1B600801A4063F562E785A203CC9":
                        return (en?"Earlier build of SVS Fix 1.0.2. ":"Предыдущая сборка SVS Fix 1.0.2. ")+Repair(en);
                    case "CB1C9BB2DF6E8B1589337E39D31B3CFFB9576B6BE0E1D7CE5CE25E20FEB22632":
                    case "631A7AEABA253B930A8FC1E6976C0DFF085512C6334311551668B75F8A42125C":
                        return (en?"Outdated SVS Fix. ":"Устаревший SVS Fix. ")+Repair(en);
                    default:
                        return (en?"Unrecognized SvS Fix. Check the source of this file before installing Frenodin's version.\n":"Неизвестный SvS Fix. Проверьте происхождение файла перед установкой версии Frenodin.\n")+plugins[0];
                }
                if(missing.Length>0)return MissingFiles(missing,en);
                for(int i=0;i<Loader.Length;i++)
                    if(LoaderHashes[i]!=null && Hash(Path.Combine(game,Loader[i]))!=LoaderHashes[i])
                        return (en?"Loader mismatch. ":"Несовместимый загрузчик. ")+Loader[i]+"\n"+Repair(en);
                if(!Doorstop(Path.Combine(game,"doorstop_config.ini")))
                    return (en?"Check Doorstop settings. ":"Проверьте параметры Doorstop. ")+"doorstop_config.ini\\n"+Repair(en);
                version=Current;
                return null;
            }catch(Exception e){return e.Message;}
        }
        public static bool Required{get{return File.Exists(Path.Combine(AppDomain.CurrentDomain.BaseDirectory,"Planeptune.portable"));}}
    }
}

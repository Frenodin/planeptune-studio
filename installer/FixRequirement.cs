using System;
using System.IO;
using System.Linq;
using System.Security.Cryptography;

namespace Svs.ModManager {
    public static class FixRequirement {
        public const string GameExe="neptunia-sisters-vs-sisters.exe";
        public const string Current="1.0.2";
        public const string Releases="https://github.com/Frenodin/neptunia-svs-fix/releases/";
        public const string Release=Releases+"tag/v"+Current;
        public const string SetupName="SVS-Fix-"+Current+"-Setup-x64.exe";
        static readonly string[] Loader={"winhttp.dll","doorstop_config.ini",@"dotnet\coreclr.dll",@"BepInEx\core\BepInEx.Unity.IL2CPP.dll"};
        // Both 1.0.2 releases use the same file name. Only the revised payload is current.
        const string PluginHash="8D7E0956984020F5A26E1FD9FE8BC2D623465FB015E580575AFC17EA737CECDD";
        static readonly string[] LoaderHashes={
            "D3B62F4C9C3E2196EF82603C52D6B98C043A0D6C125C081FD33D7CA3798B41B8",
            null, // doorstop_config.ini is user-configurable
            "04377968C540F704AAE92ECB0EC9BBFD5FDDFE226DFCA30AA3EEB52006A44FD8",
            "D77B1D354F74DB1602ED4DC10B4F0EC204387E483672CD5B66A65EDA223930D1"
        };
        static string Hash(string path){
            using(var file=File.OpenRead(path))using(var sha=SHA256.Create())
                return BitConverter.ToString(sha.ComputeHash(file)).Replace("-","");
        }
        static string Repair(bool en){
            return en?"Open SVS Fix 1.0.2 (Revised) and choose Repair / update.":
                "В установщике SVS Fix 1.0.2 (Revised) нажмите «Обновить / восстановить».";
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
                if(missing.Length>0)return (en?"Incomplete loader. Missing or empty files\n":"Загрузчик установлен не полностью. Отсутствуют или пусты файлы\n")+
                    String.Join(", ",missing)+(en?"\nClose the game and run Frenodin's setup. Back up your mods before resolving any conflicts.":
                    "\nЗакройте игру и запустите установщик Frenodin. Перед устранением конфликтов сохраните копию модов.");
                var plugins=new[]{@"plugins\SvsFix.dll",@"plugins\SvsFix\SvsFix.dll"}
                    .Select(rel=>Path.Combine(be,rel)).Where(File.Exists).ToArray();
                if(plugins.Length==0)return en?"Install SvS Fix by Frenodin, then check again. SvsFix.dll is missing.":"Установите SVS Fix от Frenodin и повторите проверку. Отсутствует SvsFix.dll.";
                if(plugins.Length>1)return en?"Two copies of SvS Fix detected. Keep one active copy.":"Обнаружены две копии SvS Fix. Оставьте одну активную копию.";
                switch(Hash(plugins[0])){
                    case PluginHash:break;
                    case "42A1A20AA5C7E8CFFE34EE55CAEE8E7FEA9A1B600801A4063F562E785A203CC9":
                        return (en?"Earlier build of SVS Fix 1.0.2. ":"Предыдущая сборка SVS Fix 1.0.2. ")+Repair(en);
                    case "CB1C9BB2DF6E8B1589337E39D31B3CFFB9576B6BE0E1D7CE5CE25E20FEB22632":
                    case "631A7AEABA253B930A8FC1E6976C0DFF085512C6334311551668B75F8A42125C":
                        return (en?"Outdated SVS Fix. ":"Устаревший SVS Fix. ")+Repair(en);
                    default:
                        return (en?"Unrecognized SvS Fix. Check the source of this file before installing Frenodin's version.\n":"Неизвестный SvS Fix. Проверьте происхождение файла перед установкой версии Frenodin.\n")+plugins[0];
                }
                for(int i=0;i<Loader.Length;i++)
                    if(LoaderHashes[i]!=null && Hash(Path.Combine(game,Loader[i]))!=LoaderHashes[i])
                        return (en?"Loader mismatch. ":"Несовместимый загрузчик. ")+Loader[i]+"\n"+Repair(en);
                version=Current;
                return null;
            }catch(Exception e){return e.Message;}
        }
        public static bool Required{get{return File.Exists(Path.Combine(AppDomain.CurrentDomain.BaseDirectory,"Planeptune.portable"));}}
    }
}

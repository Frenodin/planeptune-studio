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
                foreach(string rel in new[]{@"plugins\SvsFix.dll",@"plugins\SvsFix\SvsFix.dll"}){
                    var path=Path.Combine(be,rel);if(!File.Exists(path))continue;
                    if(version!=null)return en?"Two copies of SvS Fix detected. Keep one active copy.":"Обнаружены две копии SvS Fix. Оставьте одну активную копию.";
                    using(var file=File.OpenRead(path))using(var sha=SHA256.Create()){
                        var digest=BitConverter.ToString(sha.ComputeHash(file)).Replace("-","");
                        if(digest=="42A1A20AA5C7E8CFFE34EE55CAEE8E7FEA9A1B600801A4063F562E785A203CC9")version=Current;
                        else if(digest=="CB1C9BB2DF6E8B1589337E39D31B3CFFB9576B6BE0E1D7CE5CE25E20FEB22632")version="1.0.0";
                        else if(digest=="631A7AEABA253B930A8FC1E6976C0DFF085512C6334311551668B75F8A42125C")version="0.16.12";
                        else return (en?"Unrecognized SvS Fix. Check the source of this file before installing Frenodin's version.\n":"Неизвестный SvS Fix. Проверьте происхождение файла перед установкой версии Frenodin.\n")+path;
                    }
                }
                if(version==null)return en?"Install SvS Fix by Frenodin, then check again. SvsFix.dll is missing.":"Установите SVS Fix от Frenodin и повторите проверку. Отсутствует SvsFix.dll.";
                return null;
            }catch(Exception e){return e.Message;}
        }
        public static bool Required{get{return File.Exists(Path.Combine(AppDomain.CurrentDomain.BaseDirectory,"Planeptune.portable"));}}
    }
}

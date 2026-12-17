using System;
using System.IO;
using System.Security.Cryptography;

namespace Svs.ModManager {
    public static class FixRequirement {
        public const string GameExe="neptunia-sisters-vs-sisters.exe";
        public static string Inspect(string game,bool en,out string version){
            version=null;
            try{
                if(String.IsNullOrWhiteSpace(game) || !Path.IsPathRooted(game) || !File.Exists(Path.Combine(game,GameExe)))
                    return en?"Choose the game folder containing "+GameExe:"Выберите папку игры с файлом "+GameExe;
                string be=Path.Combine(game,"BepInEx");
                if(!File.Exists(Path.Combine(be,"core","BepInEx.Unity.IL2CPP.dll")))
                    return en?"Install SvS Fix with its BepInEx loader in the game folder.":"Установите SvS Fix вместе с загрузчиком BepInEx в папку игры.";
                foreach(string rel in new[]{@"plugins\SvsFix.dll",@"plugins\SvsFix\SvsFix.dll"}){
                    var path=Path.Combine(be,rel);if(!File.Exists(path))continue;
                    if(version!=null)return en?"Two copies of SvS Fix detected. Keep one active copy.":"Обнаружены две копии SvS Fix. Оставьте одну активную копию.";
                    using(var file=File.OpenRead(path))using(var sha=SHA256.Create()){
                        var digest=BitConverter.ToString(sha.ComputeHash(file)).Replace("-","");
                        if(digest=="CB1C9BB2DF6E8B1589337E39D31B3CFFB9576B6BE0E1D7CE5CE25E20FEB22632")version="1.0.0";
                        else if(digest=="631A7AEABA253B930A8FC1E6976C0DFF085512C6334311551668B75F8A42125C")version="0.16.12";
                        else return en?"Unrecognized SvS Fix. This build supports 1.0.0 and 0.16.12.":"Сборка SvS Fix не распознана. Проверены версии 1.0.0 и 0.16.12.";
                    }
                }
                if(version==null)return en?"Install SvS Fix in BepInEx\\plugins or BepInEx\\plugins\\SvsFix, then retry.":"Установите SvS Fix в BepInEx\\plugins или BepInEx\\plugins\\SvsFix и повторите проверку.";
                return null;
            }catch(Exception e){return e.Message;}
        }
        public static bool Required{get{return File.Exists(Path.Combine(AppDomain.CurrentDomain.BaseDirectory,"Planeptune.portable"));}}
    }
}

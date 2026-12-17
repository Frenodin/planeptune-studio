using System;
using System.Diagnostics;
using System.IO;
using System.Text;

namespace Svs.ModManager
{
    internal static class EditorRuntime
    {
        internal static readonly string Python = Path.Combine(AppDomain.CurrentDomain.BaseDirectory, "EditorRuntime", "python.exe");
        private static Locations locations;
        internal static string ManagerCli {get{return locations.Cli;}}
        internal static ManagerPreferences Preferences {get{return locations.Preferences;}}

        internal static string Projects {get{return Active??locations.Preferences.Get("Projects");}}
        internal static string Active {get;private set;}
        internal static string Script {get;private set;}
        internal static void Bind(string root,string script){
            Script=script;Active=null;
            string marker=Path.Combine(root,"Studio","active.txt");
            if(!File.Exists(marker))return;
            string key=File.ReadAllText(marker);
            Guid id;
            if(!Guid.TryParseExact(key,"N",out id))return;
            string folder=Path.Combine(root,"Studio",key);
            if(File.Exists(Path.Combine(folder,"Project.svsstudio.json")))Active=folder;
        }
        internal static void Checkpoint(){
            if(Active==null)return;
            using(var child=Process.Start(Command(Python,Script,"workspace",true))){
                child.StandardInput.Write("{\"cmd\":\"checkpoint\"}");child.StandardInput.Close();
                var stdout=child.StandardOutput.ReadToEndAsync();
                string errors=child.StandardError.ReadToEnd();
                child.WaitForExit();stdout.GetAwaiter().GetResult();
                if(child.ExitCode!=0)throw new IOException(errors);
            }
        }

        internal static string ToolScript(string root,string name)
        {
            // Developer builds use the historical source tree. Distributed
            // builds only load the editor shipped with their own executable.
            bool release=File.Exists(Path.Combine(AppDomain.CurrentDomain.BaseDirectory,"Planeptune.portable"));
            if(release && !String.Equals(new DirectoryInfo(root).FullName.TrimEnd('\\'),
                AppDomain.CurrentDomain.BaseDirectory.TrimEnd('\\'),StringComparison.OrdinalIgnoreCase))return null;
            return Path.Combine(root,release?"Tools":"Инструменты","ModManager","editor",name);
        }

        internal static void Configure(Locations paths)
        {
            locations = paths;
        }

        internal static ProcessStartInfo Command(string python, string script, string arguments, bool input = false)
        {
            foreach (string file in new[] { python, Path.Combine(Path.GetDirectoryName(python), "python312.dll") })
                if (!File.Exists(file))
                    throw new FileNotFoundException(String.Format(EditorText.T("Не найден файл среды редактора «{0}». Восстановите папку EditorRuntime рядом с Planeptune Studio.exe."), file), file);
            if (!File.Exists(script))
                throw new FileNotFoundException(String.Format(EditorText.T("Не найден скрипт редактора «{0}»."), script), script);

            var start = new ProcessStartInfo(python, "-E -s -B -X utf8 " + StatusScreen.Argument(script) + " " + arguments) {
                UseShellExecute = false, CreateNoWindow = true, RedirectStandardInput = input,
                RedirectStandardOutput = true, RedirectStandardError = true,
                StandardOutputEncoding = Encoding.UTF8, StandardErrorEncoding = Encoding.UTF8
            };
            start.EnvironmentVariables["SVS_EDITOR_LANG"] = EditorText.English ? "en" : "ru";
            var preferences = locations.Preferences;
            start.EnvironmentVariables["SVS_EDITOR_MEDIA"]=preferences.Get("Media")??"";
            start.EnvironmentVariables["SVS_EDITOR_SLOT_LIBRARY"]=preferences.Get("Library")??"";
            start.EnvironmentVariables["SVS_EDITOR_SLOT_TOOLS"]=Path.GetDirectoryName(locations.Cli)??"";
            start.EnvironmentVariables["SVS_STUDIO_ROOT"]=preferences.Get("Projects");
            start.EnvironmentVariables["SVS_EDITOR_PROJECTS"] = Active??preferences.Get("Projects");
            start.EnvironmentVariables["SVS_EDITOR_EXPORTS"] = Active==null ? preferences.Get("Export") ?? "" : Path.Combine(Active,"Exports");
            if(Active!=null){
                start.EnvironmentVariables["SVS_STUDIO_ACTIVE"]="1";
                foreach(string kind in new[]{"MATERIAL","SKILL","QUEST","DIALOGUE"})
                    start.EnvironmentVariables.Remove("SVS_EDITOR_"+kind+"_PROJECT");
            }
            if (locations.SharedStand != null)
                start.EnvironmentVariables["SVS_EDITOR_SHARED_STAND"] = locations.SharedStand;
            return start;
        }
    }
}

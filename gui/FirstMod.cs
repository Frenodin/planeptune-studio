using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.IO;
using System.Reflection;
using System.Text;
using System.Threading.Tasks;
using System.Web.Script.Serialization;
using System.Windows;
using System.Windows.Controls;
using System.Windows.Markup;

namespace Svs.ModManager {
    internal sealed class FirstMod {
        const string Preference="firstModTour";
        readonly Window window;
        readonly ManagerPreferences preferences;
        readonly bool startup;
        readonly TextBox game,greeting;
        bool english,busy;
        int step;
        string version;

        internal static bool Needed(Locations paths) {
            if(!FixRequirement.Required)return false;
            string ignored;
            return paths.Preferences.Get(Preference)==null ||
                FixRequirement.Inspect(paths.Game,EditorText.English,out ignored)!=null;
        }
        internal static bool Show(Window owner,Locations paths) {
            var tour=new FirstMod(owner,paths);
            return tour.window.ShowDialog()==true;
        }
        T UI<T>(string name) where T:FrameworkElement {return (T)window.FindName(name);}
        Button B(string name){return UI<Button>(name);}
        TextBlock Text(string name){return UI<TextBlock>(name);}
        string L(string ru,string en){return english?en:ru;}
        string Example {get{return L("Добро пожаловать в Геймдустри!","Welcome to Gamindustri!");}}
        string GamePath {get{return game.Text.Trim().Trim('"');}}
        void ShowOnly(string name,bool value){
            UI<FrameworkElement>(name).Visibility=value?Visibility.Visible:Visibility.Collapsed;
        }

        FirstMod(Window owner,Locations paths) {
            preferences=paths.Preferences;
            english=EditorText.English;
            startup=owner==null;
            using(var s=Assembly.GetExecutingAssembly().GetManifestResourceStream("FirstMod.xaml"))
                window=(Window)XamlReader.Load(s);
            if(!startup){window.Owner=owner;window.WindowStartupLocation=WindowStartupLocation.CenterOwner;}
            var work=SystemParameters.WorkArea;
            window.MinWidth=Math.Min(window.MinWidth,work.Width);
            window.MinHeight=Math.Min(window.MinHeight,work.Height);
            window.MaxWidth=work.Width;
            window.MaxHeight=work.Height;
            EditorText.Brand(window);
            game=UI<TextBox>("Game");greeting=UI<TextBox>("Greeting");
            game.Text=preferences.Get("Game")??"";
            game.IsReadOnly=!startup || preferences.Argument("Game")!=null || preferences.ReadError;
            game.TextChanged+=delegate{Status("",false);};
            greeting.Text=Example;
            greeting.TextChanged+=delegate{Sample();Status("",false);};
            B("Language").Click+=delegate{
                bool example=greeting.Text==Example;
                english=!english;
                if(example)greeting.Text=Example;
                Render();
            };
            B("Browse").Click+=delegate{
                var picker=new Microsoft.Win32.OpenFileDialog{
                    FileName=FixRequirement.GameExe,Filter="Neptunia: Sisters VS Sisters|"+FixRequirement.GameExe,
                    CheckFileExists=true,Title=L("Выберите игру","Select game")};
                if(Directory.Exists(GamePath))picker.InitialDirectory=GamePath;
                if(picker.ShowDialog(window)==true)game.Text=Path.GetDirectoryName(picker.FileName);
            };
            B("Back").Click+=delegate{step--;Render();};
            B("Skip").Click+=async delegate{
                if(!startup){window.Close();return;}
                await Advance(true);
            };
            B("Next").Click+=async delegate{await Advance(false);};
            B("Folder").Click+=delegate{
                try{
                    var folder=Path.GetDirectoryName(UI<TextBox>("Package").Text);
                    if(!Directory.Exists(folder))throw new DirectoryNotFoundException(folder);
                    Process.Start(new ProcessStartInfo(folder){UseShellExecute=true});
                }catch(Exception e){Status(e.Message,true);}
            };
            window.Closing+=delegate(object sender,System.ComponentModel.CancelEventArgs e){if(busy)e.Cancel=true;};
            Render();
        }

        void Sample(){
            var value=greeting.Text.Trim().Replace("\\","\\\\").Replace("\"","\\\"");
            Text("Code").Text="svs.on(\"field.enter\", function(e)\n    svs.ui.notify(\""+value+"\")\nend)";
        }

        void Status(string text,bool error){
            var field=Text("Status");
            field.SetResourceReference(TextBlock.ForegroundProperty,error?"ErrorInk":"Muted");
            field.Text=text;
            if(error)field.BringIntoView();
        }

        void Render() {
            window.Title="Planeptune Studio 0.1 Beta.2 · "+L("Первый мод","First mod");
            Text("Progress").Text=L("Первый мод  ·  Шаг ","First mod  ·  Step ")+(step+1)+L(" из 3"," of 3");
            UI<Border>("Second").SetResourceReference(Border.BackgroundProperty,step>=1?"Accent":"Line");
            UI<Border>("Third").SetResourceReference(Border.BackgroundProperty,step>=2?"Accent":"Line");
            ShowOnly("SelectGame",step==0);
            ShowOnly("Compose",step==1);
            ShowOnly("Result",step==2);
            ShowOnly("Language",startup && step<2);
            ShowOnly("Browse",!game.IsReadOnly);
            ShowOnly("Back",step==1);
            ShowOnly("Skip",step!=2);
            B("Language").Content=L("English","Русский");
            B("Back").Content=L("Назад","Back");
            B("Skip").Content=startup?L("Пропустить","Skip"):L("Закрыть","Close");
            if(step==0){
                Text("Heading").Text=L("Выберите игру","Select your game");
                Text("Intro").Text=L("Соберите мод, который покажет ваше приветствие при входе на карту. Для урока не нужно запускать игру или менять её файлы.",
                    "Build a mod that greets you when you enter a map. The lesson leaves your game closed and its files untouched.");
                UI<Label>("GameLabel").Content=L("Папка игры","Game folder");
                B("Browse").Content=L("Выбрать…","Browse…");
                Text("GameHint").Text=game.IsReadOnly?
                    (preferences.Argument("Game")!=null?L("Путь задан параметром --game.","Location supplied by --game."):
                    L("Путь из настроек менеджера.","Using the folder from manager settings.")):
                    L("Укажите папку с файлом ","Select the folder containing ")+FixRequirement.GameExe;
                B("Next").Content=L("Проверить SvS Fix","Check SvS Fix");
                var issue=FixRequirement.Inspect(GamePath,english,out version);
                Status(issue??("SvS Fix "+version+"   ·   "+L("Обучение можно повторить через F1.","Repeat this lesson from F1 help.")),issue!=null);
            }else if(step==1){
                Text("Heading").Text=L("Напишите приветствие","Write a greeting");
                Text("Intro").Text="SvS Fix "+version+L(" проверен. Измените сообщение и соберите пакет. Редактор проверит событие входа на карту локально.",
                    " verified. Edit the message and build your package. Studio will simulate entering a map.");
                UI<Label>("Prompt").Content=L("Текст уведомления","Notification text");
                B("Next").Content=L("Собрать мод","Build mod");
                Sample();
                Status(L("Исходник Lua и файл .svsmod сохранятся в папке экспорта.","Studio saves the Lua source and .svsmod in your export folder."),false);
            }else{
                Text("Heading").Text=L("Первый мод готов","Your first mod is ready");
                Text("Intro").Text=L("Пакет проверен. Чтобы изменить сообщение, откройте main.lua из папки Scripts в разделе «Редактор игры → Скрипты».",
                    "Package verified. To edit the greeting, open main.lua from the Scripts folder in Game editor → Scripts.");
                Text("Event").Text=L("Локальная проверка","Local preview")+"   ·   field.enter";
                B("Next").Content=L("Готово","Done");
                B("Folder").Content=L("Открыть папку","Open folder");
                Status(L("Мод не установлен. Для игры нужны SVS Extender и Planeptune Lua.","Mod not installed. In-game use requires SVS Extender and Planeptune Lua."),false);
            }
            UI<ScrollViewer>("Scroll").ScrollToHome();
        }

        async Task Advance(bool skip) {
            if(busy)return;
            busy=true;
            bool finish=false;
            try{
                if(step!=2){
                    string issue=FixRequirement.Inspect(GamePath,english,out version);
                    if(issue!=null){step=0;Render();Status(issue,true);return;}
                }
                if(skip || step==2){
                    if(startup && !preferences.ReadError){
                        var changes=new Dictionary<string,string>{{Preference,skip?"skipped":"built"}};
                        if(!game.IsReadOnly && !String.Equals(GamePath,preferences.Get("Game"),StringComparison.OrdinalIgnoreCase))
                            changes["Game"]=Path.GetFullPath(GamePath);
                        window.IsEnabled=false;
                        await preferences.Save(english,changes,null);
                    }
                    finish=true;
                }else if(step==0){
                    step=1;Render();greeting.Focus();greeting.SelectAll();
                }else{
                    string message=greeting.Text.Trim();
                    if(message.Length==0){Status(L("Введите приветствие.","Enter a greeting."),true);return;}
                    var exports=preferences.Get("Export");
                    if(String.IsNullOrWhiteSpace(exports))throw new IOException(L("Выберите папку экспорта в настройках.","Choose an export folder in Settings."));
                    string folder=Path.GetFullPath(Path.Combine(exports,"First Mod"));
                    var gameRoot=Path.GetFullPath(GamePath).TrimEnd('\\','/')+"\\";
                    if((folder+"\\").StartsWith(gameRoot,StringComparison.OrdinalIgnoreCase))
                        throw new IOException(L("Папка экспорта должна находиться вне игры.","Choose an export folder outside the game."));
                    Status(L("Проверяем событие и собираем пакет…","Checking the event and building the package…"),false);
                    window.IsEnabled=false;
                    var reply=await Task.Run(()=>Build(folder,message));
                    UI<TextBox>("Package").Text=reply["file"];
                    Text("Preview").Text=reply["preview"];
                    step=2;Render();
                }
            }catch(Exception e){Status(e.GetBaseException().Message,true);}
            finally{busy=false;window.IsEnabled=true;}
            if(finish)window.DialogResult=true;
        }

        static Dictionary<string,string> Build(string folder,string greeting){
            var helper=Path.Combine(AppDomain.CurrentDomain.BaseDirectory,"Editor","lua_package.py");
            var start=EditorRuntime.Command(EditorRuntime.Python,helper,"lesson - "+StatusScreen.Argument(folder),true);
            var json=new JavaScriptSerializer();
            using(var worker=Process.Start(start)){
                var result=worker.StandardOutput.ReadToEndAsync();
                var errors=worker.StandardError.ReadToEndAsync();
                byte[] input=Encoding.UTF8.GetBytes(json.Serialize(greeting));
                worker.StandardInput.BaseStream.Write(input,0,input.Length);
                worker.StandardInput.Close();
                if(!worker.WaitForExit(60000)){worker.Kill();throw new TimeoutException("Lua");}
                if(worker.ExitCode!=0)throw new IOException(errors.GetAwaiter().GetResult().Trim());
                return json.Deserialize<Dictionary<string,string>>(result.GetAwaiter().GetResult());
            }
        }
    }
}

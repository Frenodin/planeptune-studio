using System;
using System.IO;
using System.Linq;
using System.Text;
using System.Text.RegularExpressions;
using System.Collections.Generic;
using System.Threading;
using System.Threading.Tasks;
using System.Web.Script.Serialization;
using System.Windows;
using System.Windows.Controls;
using System.Windows.Input;
using System.Windows.Media;
using System.Windows.Threading;
using System.Windows.Automation;
using Svs.LuaHost;
using Dict=System.Collections.Generic.Dictionary<string,object>;

namespace Svs.ModManager {
    internal sealed partial class GameEditor {
        private ScriptEditor scripts;
        private void InitializeScripts(){scripts=new ScriptEditor(window);}
    }
    internal sealed partial class ScriptEditor {
        readonly Window window;
        readonly TabItem tab;
        readonly TextBox code,id,output,console;
        readonly ListBox menu;
        readonly ComboBox events;
        readonly Worker checker,runner;
        readonly JavaScriptSerializer json=new JavaScriptSerializer();
        readonly DispatcherTimer timer=new DispatcherTimer{Interval=TimeSpan.FromMilliseconds(400)};
        readonly HashSet<int> marks=new HashSet<int>();
        readonly List<string> api=new List<string>{"svs.on","svs.state.get","svs.state.set","svs.log","print","assert","pairs","ipairs","tostring","tonumber"};
        readonly CancellationTokenSource lifetime=new CancellationTokenSource();
        object state=new Dict();
        object previewQuests=new Dict();
        object[] previewPanel;
        string file,saved,savedId;
        Dict metadata=new Dict();
        bool loading,active,paused,closed,started;
        int revision,errorLine,pausedLine;
        static string L(string ru,string en){return EditorText.English?en:ru;}
        T C<T>(string name) where T:FrameworkElement{return (T)window.FindName("Script"+name);}
        Button B(string name){return C<Button>(name);}
        TextBlock T(string name){return C<TextBlock>(name);}
        void ButtonLabel(string name,string label,string tip){
            var b=B(name);b.Content=label;b.ToolTip=tip;AutomationProperties.SetName(b,label);
        }
        internal ScriptEditor(Window owner){
            window=owner;tab=C<TabItem>("sTab");code=C<TextBox>("Code");id=C<TextBox>("Id");events=C<ComboBox>("Event");
            output=C<TextBox>("Output");console=C<TextBox>("Console");menu=C<ListBox>("Suggestions");
            checker=new Worker(AppDomain.CurrentDomain.BaseDirectory);runner=new Worker(AppDomain.CurrentDomain.BaseDirectory);
            Labels(); InitView();InitExchange();
            C<CheckBox>("Live").Checked+=delegate{ConsoleLabel();Enable();};
            C<CheckBox>("Live").Unchecked+=delegate{ConsoleLabel();Enable();};
            liveTimer.Tick+=async delegate{await DebugStand("status");};
            var recent=C<ComboBox>("Recent");
            recent.DropDownOpened+=delegate{
                try{
                    recent.Items.Clear();recent.Items.Add(L("В проекте","In project"));
                    if(Directory.Exists(Root))foreach(string path in Directory.GetDirectories(Root).OrderBy(p=>p))
                        if(File.Exists(Path.Combine(path,"main.lua")))recent.Items.Add(Path.GetFileName(path));
                    recent.SelectedIndex=0;
                }catch(Exception e){Status(e.Message,true);}
            };
            recent.DropDownClosed+=delegate{
                if(recent.SelectedIndex<=0)return;
                string path=Path.Combine(Root,(string)recent.SelectedItem,"main.lua");
                recent.SelectedIndex=0;
                if(MayLeave())try{LoadScript(path);}catch(Exception e){Status(e.Message,true);}
            };
            code.IsVisibleChanged+=async delegate{
                if(!tab.IsSelected || started)return;
                started=true;Fresh();await Schema();
            };
            window.Closed+=delegate{closed=true;timer.Stop();liveTimer.Stop();lifetime.Cancel();checker.Dispose();runner.Dispose();};
            B("New").Click+=delegate{if(MayLeave())Fresh();};
            B("Save").Click+=delegate{Save();};
            B("Open").Click+=delegate{Open();};
            B("Complete").Click+=delegate{Suggest();};
            B("Check").Click+=async delegate{await Check(true);};
            B("Run").Click+=delegate{Run("run");};
            B("Profile").Click+=delegate{ShowProfile();};
            B("Guide").Click+=delegate{ShowGuide();};
            menu.SelectionChanged+=delegate{GuideHint();};
            B("Debug").Click+=delegate{Run(paused?"continue":"debug");};
            B("Step").Click+=delegate{Run("step");};
            B("Stop").Click+=delegate{Run("stop");};
            B("Eval").Click+=delegate{Run("console");};
            B("Reload").Click+=async delegate{await ReloadStand();};
            B("Clear").Click+=delegate{output.Clear();T("Metrics").Text="";state=new Dict();previewQuests=new Dict();previewPanel=null;};
            timer.Tick+=async delegate{timer.Stop();await Check(false);};
            T("Status").MouseLeftButtonDown+=delegate{Go(errorLine);};
            code.TextChanged+=delegate{if(!loading){revision++;timer.Stop();timer.Start();menu.Visibility=Visibility.Collapsed;PathLabel();errorLine=0;Status(L("Проверка…","Checking…"),false);} PaintSoon();};
            id.TextChanged+=delegate{if(!loading)PathLabel();};
        }
        internal void Labels(){
            C<CheckBox>("Watch").Content=L("Следить за файлом","Watch file");
            C<CheckBox>("Watch").ToolTip=L("Загружать сохранённые изменения после проверки без запуска","Reload saved changes after syntax validation without execution");
            ButtonLabel("Import",L("Импорт…","Import…"),".svsmod");
            ButtonLabel("Export",L("Экспорт","Export"),".svsmod");
            C<TextBox>("Version").ToolTip=L("Версия мода","Mod version");
            tab.Header=L("Скрипты","Scripts");
            var recent=C<ComboBox>("Recent");recent.Items.Clear();recent.Items.Add(L("В проекте","In project"));recent.SelectedIndex=0;
            ButtonLabel("New",L("Новый","New"),"Ctrl+N");
            ButtonLabel("Open",L("Открыть…","Open…"),"Ctrl+O");
            ButtonLabel("Save",L("Сохранить","Save"),"Ctrl+S");
            ButtonLabel("Check",L("Проверить","Check"),L("Только синтаксис","Syntax only"));
            ButtonLabel("Complete",L("Подсказки","Complete"),"Ctrl+Space");
            ButtonLabel("Run",L("Запустить локально","Run locally"),L("Без изменений игры · F5","No game changes · F5"));
            ButtonLabel("Debug",paused?L("Продолжить","Continue"):L("Отладка","Debug"),"F9 · "+L("Изменить точку остановки","Toggle breakpoint"));
            ButtonLabel("Step",L("Шаг","Step"),"F10");
            ButtonLabel("Stop",L("Остановить","Stop"),"Shift+F5");
            ButtonLabel("Eval",L("Выполнить","Evaluate"),"Enter");
            ButtonLabel("Clear",L("Сброс","Reset"),L("Очистить консоль и локальное состояние","Clear console and local state"));
            ButtonLabel("Profile",L("Профилировщик","Profiler"),L("Локальные вызовы и журналы игры","Local calls and game logs"));
            ButtonLabel("Guide",L("Справка Lua","Lua reference"),"F1");
            C<Canvas>("Lines").ToolTip=L("Нажмите номер строки для точки остановки","Click a line number to toggle a breakpoint");
            events.ToolTip=L("Тестовое событие","Simulated event");
            ConsoleLabel();
            DebugLabel();
            id.ToolTip=L("Идентификатор мода, например local.demo","Mod identifier, e.g. local.demo");
            if(started && !paused){timer.Stop();timer.Start();PaintSoon();}
        }
        static readonly UTF8Encoding Utf=new UTF8Encoding(false,true);
        string Root{get{return Path.Combine(EditorRuntime.Projects,"Scripts");}}
        bool Changed{get{return started && (code.Text!=saved || id.Text!=savedId || version.Text!=savedVersion);}}
        void PathLabel(){
            var label=T("Path");
            label.Text=(Changed?"●  ":"")+(file==null?"main.lua":Path.GetFileName(Path.GetDirectoryName(file))+" / "+Path.GetFileName(file));
            label.ToolTip=file??Root;
        }
        internal bool MayLeave(){
            if(active || paused){Status(L("Сначала завершите отладку","Finish debugging first"),true);return false;}
            if(!Changed)return true;
            var result=MessageBox.Show(window,L("Сохранить изменения скрипта?","Save script changes?"),"Lua",MessageBoxButton.YesNoCancel,MessageBoxImage.Question);
            return result==MessageBoxResult.No || (result==MessageBoxResult.Yes && Save());
        }
        void Fresh(){
            int n=1;string key="local.example";
            while(Directory.Exists(Path.Combine(Root,key)))key="local.example"+(++n);
            SetDocument(null,key,"svs.on(\"field.enter\", function(e)\r\n    local visits = (svs.state.get(\"visits\") or 0) + 1\r\n    svs.state.set(\"visits\", visits)\r\n    print(e.map, visits)\r\n    svs.ui.notify(\""+L("Вход на карту","Entered map")+" #\" .. e.map)\r\nend)\r\n",new Dict());
            events.SelectedItem="field.enter";
        }
        void SetDocument(string path,string key,string text,Dict info){
            loading=true;
            try{
                file=path;observed=DateTime.MinValue;metadata=info;id.Text=key;version.Text=savedVersion=info.ContainsKey("version")?(string)info["version"]:"1.0.0";code.IsUndoEnabled=false;code.Text=text;code.IsUndoEnabled=true;
                saved=code.Text;savedId=id.Text;revision++;marks.Clear();state=new Dict();output.Clear();console.Clear();
                previewQuests=new Dict();previewPanel=null;
                errorLine=pausedLine=0;T("Metrics").Text="";PathLabel();menu.Visibility=Visibility.Collapsed;
                code.CaretIndex=0;timer.Stop();timer.Start();PaintSoon();
            }finally{loading=false;}
        }
        static string Read(string path,int limit){
            var f=new FileInfo(path);
            if(!f.Exists || f.Length>limit || (f.Attributes & FileAttributes.ReparsePoint)!=0)throw new InvalidDataException(path);
            return File.ReadAllText(path,Utf);
        }
        void Open(){
            if(!MayLeave())return;
            var dialog=new Microsoft.Win32.OpenFileDialog{InitialDirectory=Directory.Exists(Root)?Root:EditorRuntime.Projects,Filter="Lua (*.lua)|*.lua"};
            if(dialog.ShowDialog(window)!=true)return;
            try{LoadScript(dialog.FileName);}catch(Exception ex){Status(ex.Message,true);}
        }
        void LoadScript(string path){
            string folder=Path.GetDirectoryName(path),manifest=Path.Combine(folder,"script.json");
            var meta=File.Exists(manifest)&&Path.GetFileName(path)=="main.lua"?json.Deserialize<Dict>(Read(manifest,16384)):new Dict();
            string key=meta.ContainsKey("id")?(string)meta["id"]:"local.script";
            SetDocument(path,key,Read(path,131072),meta);
        }
        static void Write(string path,string text){
            string tmp=path+"."+Guid.NewGuid().ToString("N")+".tmp";
            try{File.WriteAllText(tmp,text,Utf);if(File.Exists(path))File.Replace(tmp,path,null);else File.Move(tmp,path);}
            finally{if(File.Exists(tmp))File.Delete(tmp);}
        }
        static bool ValidId(string key){
            return key!=null && Regex.IsMatch(key,@"\A[a-z0-9][a-z0-9_.-]{0,79}\z") && key.Contains(".") && !key.Contains("..") && !key.EndsWith(".") && !Regex.IsMatch(key,@"^(con|prn|aux|nul|com\d|lpt\d)(\.|$)");
        }
        bool Save(){
            try{
                if(!ValidId(id.Text))throw new InvalidDataException(L("Укажите ID с точкой, например local.demo. Допустимы a–z, 0–9, дефис и _","Enter an ID such as local.demo using letters a–z, digits, dot, dash and underscore."));
                if(Utf.GetByteCount(code.Text)>131072)throw new InvalidDataException("Lua > 128 KiB");
                string folder=Path.Combine(Root,id.Text),dest=Path.Combine(folder,"main.lua");
                if(Directory.Exists(folder) && ((File.GetAttributes(folder)&FileAttributes.ReparsePoint)!=0 || !String.Equals(Path.GetFullPath(dest),file,StringComparison.OrdinalIgnoreCase)))
                    throw new IOException(L("Такой ID уже занят. Откройте main.lua или выберите другой ID.","ID already in use. Open main.lua or choose another ID."));
                if(String.Equals(file,dest,StringComparison.OrdinalIgnoreCase) && File.Exists(dest) && Read(dest,131072).Replace("\r\n","\n")!=saved.Replace("\r\n","\n"))throw new IOException(L("Файл изменён извне. Откройте его заново или смените ID.","File changed externally. Reopen or change the ID."));
                Directory.CreateDirectory(folder);
                if(!Regex.IsMatch(version.Text,@"^[0-9]{1,6}\.[0-9]{1,6}\.[0-9]{1,6}$"))throw new InvalidDataException(L("Укажите версию, например 1.0.0","Use a version such as 1.0.0"));
                metadata["version"]=version.Text;
                metadata["format"]=1;metadata["id"]=id.Text;
                if(!metadata.ContainsKey("enabled"))metadata["enabled"]=true;
                if(!metadata.ContainsKey("order"))metadata["order"]=0;
                metadata["events"]=Subscribers();
                Write(Path.Combine(folder,"script.json"),json.Serialize(metadata));Write(dest,code.Text);
                file=dest;saved=code.Text;savedId=id.Text;savedVersion=version.Text;PathLabel();Log(L("Сохранено","Saved")+" · "+file);return true;
            }catch(Exception ex){Status(ex.Message,true);return false;}
        }
        string[] Subscribers(){
            return Regex.Matches(code.Text,@"\bsvs\s*\.\s*on\s*\(\s*['""]([a-z.]+)['""]").Cast<Match>().Select(m=>m.Groups[1].Value).Distinct().ToArray();
        }
        async Task<Dict> Ask(Worker worker,object request){
            string line=request as string??json.Serialize(request);
            string result=await worker.Ask(line,lifetime.Token);
            return (Dict)json.DeserializeObject(result);
        }
        async Task Schema(){
            try{
                var result=await Ask(checker,new{protocol=1,mode="api",source=""});
                foreach(object name in (object[])result["domains"])api.Add("svs."+name+".get");
                foreach(object[] action in (object[])result["actions"])api.Add("svs."+action[0]);
                if(result.ContainsKey("functions"))
                    foreach(object[] fn in (object[])result["functions"])api.Add("svs."+fn[0]);
                foreach(string ev in (object[])result["events"])events.Items.Add(ev);
                events.SelectedItem="field.enter";api.Sort(StringComparer.Ordinal);
                try{LoadGuide(result);}catch(Exception ex){B("Guide").IsEnabled=false;Log(ex.Message);}
                await Check(false);
            }catch(Exception e){Status(e.Message,true);}
        }
        void Status(string text,bool issue){
            var item=T("Status");item.Text=text.Replace("\r","").Split('\n')[0];item.ToolTip=text;
            item.SetResourceReference(TextBlock.ForegroundProperty,issue?"ErrorInk":"Muted");
        }
        void Log(string text){
            if(output.Text.Length>65536)output.Text=output.Text.Substring(output.Text.Length-32768);
            output.AppendText(text+Environment.NewLine);output.ScrollToEnd();
        }
        void Problem(Dict result,bool detail){
            errorLine=Convert.ToInt32(result["line"]);string text=(string)result["error"];
            Status(text,true);
            if(detail){Log(text);Go(errorLine);}
            PaintSoon();
        }
        async Task Check(bool explicitCheck){
            int stamp=revision;
            try{
                var result=await Ask(checker,new{protocol=1,mode="check",source=code.Text});
                if(closed || revision!=stamp || active || paused)return;
                if(!(bool)result["ok"]){Problem(result,explicitCheck);return;}
                errorLine=0;PaintSoon();
                var unknown=Subscribers().FirstOrDefault(name=>events.Items.Count>0 && !events.Items.Contains(name));
                string msg=unknown==null?result["version"]+L(" · Синтаксис проверен"," · Syntax OK"):L("Неизвестное событие · ","Unknown event · ")+unknown;
                Status(msg,unknown!=null);if(explicitCheck)Log(msg);
            }catch(Exception ex){if(!closed)Status(ex.Message,true);}
        }
        void Enable(){
            C<CheckBox>("Live").IsEnabled=!active && !paused;
            foreach(var name in new[]{"New","Save","Open","Run","Eval","Clear","Complete","Check","Import","Export"})B(name).IsEnabled=!active && !paused;
            code.IsReadOnly=active||paused;id.IsReadOnly=version.IsReadOnly=code.IsReadOnly;C<ComboBox>("Recent").IsEnabled=!active&&!paused;events.IsEnabled=!code.IsReadOnly;
            B("Debug").IsEnabled=!active;
            foreach(var name in new[]{"Step","Stop"}){B(name).Visibility=paused?Visibility.Visible:Visibility.Collapsed;B(name).IsEnabled=!active;}
            DebugLabel();
        }
        async void Run(string mode){
            if(active || (paused && mode!="continue" && mode!="step" && mode!="stop"))return;
            if(C<CheckBox>("Live").IsChecked==true && (mode=="debug" || liveToken!=null)){
                await DebugStand(mode=="debug"?"attach":mode=="stop"?"detach":mode);return;
            }
            if(mode=="console" && C<CheckBox>("Live").IsChecked==true){await InspectStand();return;}
            if(!paused && events.SelectedItem==null){await Schema();if(events.SelectedItem==null)return;}
            bool command=mode=="console";active=true;timer.Stop();Enable();
            try{
                object request=mode;
                if(!paused){
                    var name=command?"timer":(string)events.SelectedItem;
                    profileEvent=command?"console":name;
                    profileId=id.Text.Trim();
                    string source=command?"svs.on('timer', function(e) "+console.Text+"\nend)":code.Text;
                    if(command){Log("› "+console.Text);console.Clear();}
                    else Log("▶ "+name+" · "+L("Локальная проверка","Local preview"));
                    var target=metadata.ContainsKey("target")?metadata["target"] as Dict:null;
                    int map=target==null?108001:Convert.ToInt32(target["map"]),handle=target==null?110:Convert.ToInt32(target["id"]);
                    int enemyId=metadata.ContainsKey("enemy")?Convert.ToInt32(metadata["enemy"]):110;
                    object data=new{map=map,id=handle,handle=handle,hero=1,enemy=enemyId,level=1,slot=1,damage=1,seconds=0};
                    if(name=="field.enter")previewPanel=null;
                    if(name=="ui.click" && previewPanel!=null)
                        data=new{map=map,key=previewPanel[0],value=previewPanel[3],maximum=previewPanel[4],slot=1,language=L("ru","en")};
                    var world=new{map=new{current=new{id=map}},battle=new{current=new{active=true,seconds=0}},@object=new Dict{{handle.ToString(),target}},hero=new Dict{{"1",new{id=1,level=1}}},enemy=new Dict{{enemyId.ToString(),new{id=enemyId,hp=288,maxHp=288,level=1}}}};
                    request=new{protocol=1,mode=command?"run":mode,source=source,@event=name,data=data,world=world,state=state,quests=previewQuests,breakpoints=marks.ToArray()};
                }
                var answer=await Ask(runner,request);
                if(closed)return;
                paused=answer.ContainsKey("paused");pausedLine=paused?(int)answer["line"]:0;errorLine=0;
                if(paused)ShowVariables(answer);
                if(paused){
                    Go(pausedLine);Status(L("Пауза · строка ","Paused · line ")+pausedLine,false);
                    Log("⏸ main.lua:"+pausedLine);return;
                }
                if(mode=="stop"){Status(L("Остановлено","Stopped"),false);return;}
                if(!(bool)answer["ok"]){if(command)Log((string)answer["error"]);else Problem(answer,true);return;}
                if(!(bool)answer["handled"]){Log(L("Для события нет обработчика","No handler for event"));return;}
                foreach(string line in (object[])answer["logs"])Log(line);
                foreach(Dict op in (object[])answer["commands"]){
                    var args=(object[])op["args"];string action=(string)op["op"];
                    if(action=="ui.panel" && (previewPanel==null || Equals(previewPanel[0],args[0])))previewPanel=args;
                    if(action=="mod.disable" || (action=="ui.close" && previewPanel!=null && Equals(previewPanel[0],args[0])))previewPanel=null;
                    Log("→ svs."+(action=="quest.reward"?"quest.claim":action)+" "+json.Serialize(args));
                }
                if(answer.ContainsKey("quests"))previewQuests=answer["quests"];
                state=answer["state"];var metrics=(Dict)answer["profile"];
                TrackProfile(Convert.ToInt64(metrics["micros"]),Convert.ToInt64(metrics["memory"]));
                T("Metrics").Text=metrics["micros"]+" µs  ·  "+(Convert.ToInt64(metrics["memory"])/1024)+" KiB";
                Status(L("Выполнено локально · игра не изменена","Finished locally · game unchanged"),false);
            }catch(Exception e){paused=false;pausedLine=0;if(!closed){Status(e.Message,true);Log(e.Message);}}
            finally{active=false;if(!closed){if(!paused)HideVariables();Enable();PaintSoon();}}
        }
    }
}

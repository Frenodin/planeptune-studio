using System;
using System.Collections.Generic;
using System.IO;
using System.IO.Compression;
using System.Linq;
using System.Reflection;
using System.Security.Cryptography;
using System.Text;
using System.Text.RegularExpressions;
using System.Threading.Tasks;
using System.Web.Script.Serialization;
using System.Windows;
using System.Windows.Automation;
using System.Windows.Controls;

namespace Svs.ModManager {
    internal sealed partial class IssueReport {
        // Only fixed stage names and result codes enter the ring buffer.
        // Never keep command arguments, exception text, paths or elapsed wall time.
        sealed class Trace {
            public int sequence {get;set;}
            public string stage {get;set;}
            public string result {get;set;}
        }
        static readonly Queue<Trace> events=new Queue<Trace>();
        static int counter;
        static readonly HashSet<string> stages=new HashSet<string>(StringComparer.Ordinal){
            "status","list","select","create","preview","import","add","disable","remove","move","verify","audit","export","export-set",
            "resolve-field","apply-preview","apply","rollback","rollback-preview","recover","stand-status","snapshot","trust","queue",
            "mod-settings","cleanup","cleanup-preview","saves","mod-list","impact","delta","update-file","preview-file","diagnose",
            "relocate","catalog","save","battle","placement","skill-battle","workspace","model","map","quest","skills","other"
        };
        internal static void Event(bool editor,string action,Exception error){
            if(action=="support")return;
            string stage=(editor?"editor.":"library.")+(stages.Contains(action)?action:"other");
            Add(stage,error==null?"OK":error is OperationCanceledException?"Cancelled":Classify(error).ToString());
        }
        static void Add(string stage,string result){
            lock(events){
                if(events.Count==64)events.Dequeue();
                events.Enqueue(new Trace{sequence=++counter,stage=stage,result=result});
            }
        }
        sealed class Release {
            public string archive_sha256 {get;set;}
            public string version {get;set;}
        }
        sealed class Inventory {
            public string status {get;set;}
            public Release[] active {get;set;}
        }
        sealed class Summary {
            public string manager {get;set;}
            public string target_build {get;set;}
            public Inventory library {get;set;}
        }
        static string Hash(Stream stream){
            using(var h=SHA256.Create())return BitConverter.ToString(h.ComputeHash(stream)).Replace("-","").ToLowerInvariant();
        }
        static string FileDigest(string path){
            try{
                if((File.GetAttributes(path)&FileAttributes.ReparsePoint)!=0)return null;
                using(var f=File.OpenRead(path))return Hash(f);
            }catch(Exception){return null;}
        }
        static string VersionCode(string s){
            return s!=null && Regex.IsMatch(s,@"\A[0-9]{1,6}\.[0-9]{1,6}\.[0-9]{1,6}\z")?s:null;
        }
        static string Json(object value){return new JavaScriptSerializer{MaxJsonLength=Int32.MaxValue}.Serialize(value);}
        // The build and incident fields are constrained to ASCII identifiers.
        // Leave the line-oriented event log and checksum list untouched.
        static string Pretty(object value){
            string raw=Json(value);
            var result=new StringBuilder();
            int depth=0;
            bool quoted=false,escaped=false;
            foreach(char c in raw){
                if(quoted){
                    result.Append(c);
                    if(escaped)escaped=false;
                    else if(c=='\\')escaped=true;
                    else if(c=='"')quoted=false;
                    continue;
                }
                if(c=='"')quoted=true;
                if(c=='}' || c==']')result.Append('\n').Append(' ',2*--depth);
                result.Append(c);
                if(c=='{' || c=='[')result.Append('\n').Append(' ',2*++depth);
                else if(c==',')result.Append('\n').Append(' ',2*depth);
                else if(c==':')result.Append(' ');
            }
            return result.ToString();
        }
        static string Releases(Inventory library){
            if(library==null || library.status!="ok" || library.active==null)return "{\"status\":\"unavailable\",\"active\":[]}";
            var rows=new List<string>();
            foreach(var item in library.active){
                if(item==null || item.archive_sha256==null || !Regex.IsMatch(item.archive_sha256,@"\A[a-f0-9]{64}\z"))
                    return "{\"status\":\"invalid\",\"active\":[]}";
                rows.Add("    "+Json(new {version=VersionCode(item.version),archive_sha256=item.archive_sha256}));
            }
            return "{\n  \"status\": \"ok\",\n  \"active\": [\n"+String.Join(",\n",rows)+"\n  ]\n}";
        }
        async Task<Dictionary<string,string>> Collect(){
            Trace[] recentEvents;
            lock(events)recentEvents=events.ToArray();
            var failure=recentEvents.LastOrDefault(x=>x.result!="OK" && x.result!="Cancelled");
            var incident=new {schema="planeptune.diagnostics.v1",area=((Area)area.SelectedIndex).ToString(),
                problem=((Problem)problem.SelectedIndex).ToString(),last_failure=failure};
            string manager=EditorRuntime.ManagerCli;
            string home=EditorRuntime.Preferences.Get("Library");
            Summary summary=null;
            try{
                if(!String.IsNullOrWhiteSpace(home))
                    summary=await ModLibrary.Request<Summary>(manager,home,"support",null);
            }catch(Exception){ /* A broken manager must still have a local report. */ }
            var assembly=typeof(IssueReport).Assembly;
            var folder=AppDomain.CurrentDomain.BaseDirectory;
            return await Task.Run(()=>{
                var files=new Dictionary<string,string>();
                files["failure.json"]=Pretty(incident);
                var tools=new[]{
                    new {component="studio",sha256=FileDigest(assembly.Location)},
                    new {component="manager",sha256=FileDigest(manager)},
                    new {component="python",sha256=FileDigest(EditorRuntime.Python)},
                    new {component="lua",sha256=FileDigest(Path.Combine(folder,"svs-lua.exe"))}
                };
                files["build.json"]=Pretty(new {studio_build=assembly.ManifestModule.ModuleVersionId.ToString("D"),
                    manager_version=summary==null?null:VersionCode(summary.manager),
                    target_build=summary!=null && summary.target_build=="11797782"?"11797782":null,
                    language=en?"en":"ru",runtime=Environment.Version.ToString(),process_bits=IntPtr.Size*8,tools=tools});
                files["packages.json"]=Releases(summary==null?null:summary.library);
                files["events.jsonl"]=String.Join("\n",recentEvents.Select(x=>Json(x)));
                return files;
            });
        }
        static Dictionary<string,string> Snapshot(Dictionary<string,string> all,bool include){
            var files=all.Where(x=>include || x.Key!="packages.json").ToDictionary(x=>x.Key,x=>x.Value);
            var lines=new List<string>();
            foreach(var file in files)
                using(var input=new MemoryStream(Encoding.UTF8.GetBytes(file.Value)))
                    lines.Add(Hash(input)+"  "+file.Key);
            files.Add("checksums.sha256",String.Join("\n",lines));
            return files;
        }
        void LocalBundle(object sender,RoutedEventArgs args){
            if(sending || closed)return;
            
            var panel=new DockPanel{Margin=new Thickness(18)};
            var dialog=new Window{Owner=window,Content=panel,Title=L("Локальная диагностика","Local diagnostics"),
                WindowStartupLocation=WindowStartupLocation.CenterOwner,Width=Math.Min(880,SystemParameters.WorkArea.Width),
                Height=Math.Min(590,SystemParameters.WorkArea.Height),MinWidth=590,MinHeight=450,
                Background=window.Background,Foreground=window.Foreground};
            AutomationProperties.SetAutomationId(dialog,"SupportWindow");
            var top=new StackPanel();
            var bottom=new StackPanel();
            DockPanel.SetDock(top,Dock.Top);DockPanel.SetDock(bottom,Dock.Bottom);panel.Children.Add(top);panel.Children.Add(bottom);
            top.Children.Add(new TextBlock{Text=L("Проверка содержимого ZIP","Review ZIP contents"),FontWeight=FontWeights.SemiBold,FontSize=20});
            top.Children.Add(new TextBlock{Text=L("Версии, SHA-256, выбранная проблема и до 64 событий текущего сеанса. В журнале только этапы и коды результатов. Сохранения, пути и содержимое модов исключены. Архив останется на компьютере.",
                "Versions, SHA-256 hashes, selected issue and up to 64 events from this session. Only stages and result codes are logged. No saves, paths or mod contents. The archive stays on this computer."),
                TextWrapping=TextWrapping.Wrap,Margin=new Thickness(0,6,0,9)});
            var include=new CheckBox{IsChecked=true,IsEnabled=false,Content=L("Включить версии и SHA-256 активных пакетов в порядке загрузки","Include active package versions and SHA-256 in load order")};
            AutomationProperties.SetAutomationId(include,"SupportInclude");top.Children.Add(include);
            var view=new Grid{Margin=new Thickness(0,10,0,8)};
            view.ColumnDefinitions.Add(new ColumnDefinition{Width=new GridLength(176)});view.ColumnDefinitions.Add(new ColumnDefinition());
            var list=new ListBox{Margin=new Thickness(0,0,8,0)};
            AutomationProperties.SetAutomationId(list,"SupportList");view.Children.Add(list);
            var content=new TextBox{IsReadOnly=true,VerticalContentAlignment=VerticalAlignment.Top,TextWrapping=TextWrapping.Wrap,FontFamily=new System.Windows.Media.FontFamily("Consolas"),
                FontSize=14,Padding=new Thickness(8),VerticalScrollBarVisibility=ScrollBarVisibility.Auto};
            AutomationProperties.SetAutomationId(content,"SupportPreview");Grid.SetColumn(content,1);view.Children.Add(content);
            panel.Children.Add(view);
            var state=new TextBlock{Text=L("Подготовка…","Preparing…"),TextWrapping=TextWrapping.Wrap,Margin=new Thickness(0,0,0,7)};
            AutomationProperties.SetAutomationId(state,"SupportState");bottom.Children.Add(state);
            var line=new DockPanel();
            bottom.Children.Add(line);
            Func<string,string,Button> button=(id,label)=>{
                var control=new Button{Content=label,Margin=new Thickness(0,0,6,0),Padding=new Thickness(9,4,9,4)};
                control.SetResourceReference(FrameworkElement.StyleProperty,"MenuButton");
                AutomationProperties.SetAutomationId(control,"Support"+id);line.Children.Add(control);return control;
            };
            var back=button("Back",L("Назад","Back"));back.IsCancel=true;
            var browse=button("Browse",L("Куда…","Location…"));
            var save=button("Save",L("Сохранить ZIP","Save ZIP"));save.IsEnabled=false;
            var path=new TextBox{VerticalContentAlignment=VerticalAlignment.Center,Padding=new Thickness(6,2,6,2)};
            ToolTipService.SetShowOnDisabled(save,true);
            save.ToolTip=L("Укажите новый файл через «Куда…» или введите путь справа.","Choose a new file via Location or enter its path on the right.");
            AutomationProperties.SetAutomationId(path,"SupportPath");AutomationProperties.SetName(path,L("Путь к новому ZIP","Path to new ZIP"));line.Children.Add(path);
            Dictionary<string,string> files=null;
            bool writing=false;
            Action refresh=()=>save.IsEnabled=!writing && files!=null && !String.IsNullOrWhiteSpace(path.Text);
            path.TextChanged+=delegate{refresh();path.ToolTip=path.Text;};
            browse.Click+=delegate{
                var picker=new Microsoft.Win32.SaveFileDialog{Title=dialog.Title,Filter="ZIP|*.zip",DefaultExt=".zip",FileName="Planeptune-diagnostics-"+DateTime.Now.ToString("yyyyMMdd-HHmmss")+".zip"};
                if(picker.ShowDialog(dialog)==true)path.Text=picker.FileName;
            };
            list.SelectionChanged+=delegate{
                string name=list.SelectedItem as string;
                content.Text=name==null?"":files[name];
                content.ScrollToHome();
            };
            dialog.Closing+=(s,e)=>{if(writing)e.Cancel=true;};
            dialog.Loaded+=async delegate{
                try{
                    var all=await Collect();
                    Action update=()=>{
                        string key=list.SelectedItem as string;
                        files=Snapshot(all,include.IsChecked==true);
                        list.ItemsSource=files.Keys.ToArray();
                        list.SelectedItem=key!=null && files.ContainsKey(key)?key:"failure.json";
                        state.Text=include.IsChecked==true && !all["packages.json"].Contains("\"status\": \"ok\"")?
                            L("Состав библиотеки недоступен. Остальные файлы готовы.","Library inventory unavailable. Other files are ready."):
                            L("Выберите файл слева, чтобы прочитать его перед сохранением.","Select a file on the left to inspect it before saving.");
                        AutomationProperties.SetItemStatus(state,"ready");
                        refresh();
                    };
                    include.Checked+=delegate{update();};include.Unchecked+=delegate{update();};
                    include.IsEnabled=true;update();
                }catch(Exception){state.Text=L("Не удалось подготовить диагностику.","Could not prepare diagnostics.");}
            };
            save.Click+=async delegate{
                if(writing || files==null)return;
                writing=true;panel.IsEnabled=false;
                try{
                    string dest=path.Text.Trim();
                    await Task.Run(()=>ExportZip(dest,files));
                    state.Text=L("Архив сохранён на компьютере. Отправки не было.","Saved locally. Nothing sent.");
                    AutomationProperties.SetItemStatus(state,"saved");
                }catch(Exception){
                    state.Text=L("Проверьте папку и укажите новое имя файла .zip. Существующий файл не заменяется.",
                        "Check the folder and choose a new .zip file. Existing files are preserved.");
                    AutomationProperties.SetItemStatus(state,"error");
                }finally{writing=false;panel.IsEnabled=true;refresh();}
            };
            dialog.ShowDialog();
        }
        static void ExportZip(string destination,Dictionary<string,string> files){
            if(!Path.IsPathRooted(destination) || Path.GetPathRoot(destination).Length<3 ||
                !String.Equals(Path.GetExtension(destination),".zip",StringComparison.OrdinalIgnoreCase) ||
                destination.Substring(Path.GetPathRoot(destination).Length).Contains(":"))throw new InvalidDataException();
            var target=Path.GetFullPath(destination);
            var tmp=Path.Combine(Path.GetDirectoryName(target),"."+Guid.NewGuid().ToString("N")+".tmp");
            bool owned=false;
            try{
                using(var file=new FileStream(tmp,FileMode.CreateNew,FileAccess.Write,FileShare.None)){
                    owned=true;
                    using(var zip=new ZipArchive(file,ZipArchiveMode.Create,true)){
                        foreach(var entry in files){
                            var item=zip.CreateEntry(entry.Key,CompressionLevel.Optimal);
                            item.LastWriteTime=new DateTimeOffset(2000,1,1,0,0,0,TimeSpan.Zero);
                            using(var output=item.Open()){
                                byte[] bytes=Encoding.UTF8.GetBytes(entry.Value);
                                output.Write(bytes,0,bytes.Length);
                            }
                        }
                    }
                    file.Flush(true);
                }
                File.Move(tmp,target);owned=false;
            }finally{if(owned && File.Exists(tmp))File.Delete(tmp);}
        }
    }
}

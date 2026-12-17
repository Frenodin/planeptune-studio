#pragma warning disable 0649
using System;
using System.IO;
using System.Linq;
using System.Reflection;
using System.Diagnostics;
using System.Windows;
using System.Windows.Controls;
using System.Windows.Markup;
using System.Windows.Input;
using System.Threading.Tasks;

namespace Svs.ModManager {
    internal sealed partial class GameEditor {
        private bool reopen;
        private static GameEditor shortcutOwner;
        private static bool historyInstalled;
        private void RegisterProjectShortcuts(){
            shortcutOwner=this;
            window.Closed+=delegate{if(shortcutOwner==this)shortcutOwner=null;};
            if(historyInstalled)return;
            historyInstalled=true;
            // Bubble after local undo handlers (text, map transforms and history).
            EventManager.RegisterClassHandler(typeof(Window),Keyboard.KeyDownEvent,new KeyEventHandler(ProjectShortcut));
        }
        private static void ProjectShortcut(object sender,KeyEventArgs e){
            var editor=shortcutOwner;
            if(editor==null || editor.busy || editor.dirty || EditorRuntime.Active==null || e.Handled || e.IsRepeat ||
                Keyboard.Modifiers!=ModifierKeys.Control || (e.Key!=Key.Z && e.Key!=Key.Y) || Keyboard.FocusedElement is TextBox)return;
            var child=(Window)sender;
            if(child==editor.window || child.FindName("HubPages")!=null || child.FindName("RelinkSearch")!=null || child.FindName("DetailUndo")!=null)return;
            var root=child;
            while(root!=null && root!=editor.window)root=root.Owner;
            if(root==null)return;
            e.Handled=true;
            string command=e.Key==Key.Z?"undo":"redo";
            if(MessageBox.Show(child,EditorText.English?
                "Close the current editors to step through saved project history? Unsaved input may be lost.":
                "Закрыть вложенные окна и перейти по истории сохранений проекта? Несохранённый ввод может быть потерян.",
                child.Title,MessageBoxButton.YesNo,MessageBoxImage.Question,MessageBoxResult.No)!=MessageBoxResult.Yes)return;
            editor.window.Dispatcher.BeginInvoke(new Action(delegate{
                while(child!=null && child!=editor.window){
                    var next=child.Owner;
                    child.Close();
                    if(child.IsVisible)return;
                    child=next;
                }
                if(child==editor.window && child.IsVisible)editor.Studio(command);
            }));
        }
        private void Studio(string shortcut){
            if(busy)return;
            if(dirty){Message(EditorText.English?"Save your current encounter first.":"Сначала сохраните изменения встречи.",null,true);return;}
            var hub=new ProjectHub(this);
            if(hub.Show(shortcut)){reopen=true;window.Close();}
        }
        private sealed partial class ProjectHub {
            public class Project {public string key,name;public override string ToString(){return name;}}
            public class Document {public string path,sha;public long size; public override string ToString(){return path+"   ·   "+size.ToString("N0")+" B";}}
            public class Version {public string path,before,after,time;}
            public class Data {
                public Project[] choices;public string key,folder,name,error,revision;
                public Document[] files;public Version[] history;public int cursor;
                public TemplateOption[] templates,sources;
                public string[] invalidTemplates;
                public string selectedTemplate;
                public TemplateResult created;
                public NamedVersion[] namedVersions;
                public string[] differences,invalidVersions;
                public string savedVersion;
                public Project restoredProject;
                public IdRow[] idRows;
                public string[] plan,issues;
                public string approval,idProfile;
                public string ticket;
                public Match[] relink;
                public string[] conflicts;
                public SavedGroup[] mapGroups;
                public Pattern[] patterns;
                public string groupTicket;
                public string[] groupPlan;
                public int scanned,skipped,resources,recovered;
            }
            readonly Window w;
            readonly GameEditor owner;
            Data current;
            bool waiting,reload;
            T E<T>(string name) where T:DependencyObject{return (T)w.FindName("Hub"+name);}
            Button Btn(string name){return E<Button>(name);}
            TextBlock Label(string name){return E<TextBlock>(name);}
            ComboBox Projects{get{return E<ComboBox>("Projects");}}
            string D(string ru,string en){return EditorText.English?en:ru;}
            public ProjectHub(GameEditor editor){
                owner=editor;
                using(var src=Assembly.GetExecutingAssembly().GetManifestResourceStream("ProjectHub.xaml"))w=(Window)XamlReader.Load(src);
                w.Owner=editor.window;EditorText.Apply(w);w.MaxWidth=SystemParameters.WorkArea.Width;w.MaxHeight=SystemParameters.WorkArea.Height;
                w.Title=Label("Title").Text=D("Проект мода","Mod project");
                Btn("Back").Content=D("← Назад","← Back");
                Btn("Folder").Content=D("Открыть папку","Open folder");
                Btn("Folder").Click+=delegate{if(current!=null && Directory.Exists(current.folder))
                    Process.Start(new ProcessStartInfo(current.folder){UseShellExecute=true});};
                Label("Active").Text=D("Выбор проекта","Select project");
                Label("New").Text=D("Название нового проекта","New project name");
                Btn("Create").Content=D("Создать","Create");
                Btn("Switch").Content=D("Открыть","Open");
                Btn("Undo").Content=D("Отменить · Ctrl+Z","Undo · Ctrl+Z");
                Btn("Redo").Content=D("Повторить · Ctrl+Y","Redo · Ctrl+Y");
                E<TabItem>("Contents").Header=D("Состав","Contents");
                E<TabItem>("Changes").Header=D("История","History");
                E<TabItem>("Review").Header=D("Проверка проекта","Project review");
                E<TabItem>("Health").Header=D("Диагностика","Diagnostics");
                SetupTemplates();
                SetupVersions();
                SetupIds();
                SetupRelink();
                SetupGroups();
                Btn("Compare").Content=D("Сравнить с игрой","Compare with game");
                Btn("ExportProject").Content=D("Собрать проект","Build project");
                Btn("OpenExport").Content=D("Открыть сборку","Open build");
                Btn("ExportProject").Click+=async delegate{await Review("export-project");};
                Btn("OpenExport").Click+=delegate{
                    if(lastOutput!=null && Directory.Exists(lastOutput))
                        Process.Start(new ProcessStartInfo(lastOutput){UseShellExecute=true});
                };
                Btn("Preflight").Content=D("Проверить экспорт","Test export");
                Btn("References").Content=D("Найти ссылки","Find references");
                Btn("Journal").Content=D("Обновить журнал","Refresh journal");
                Btn("Check").Content=D("Сверить файлы игры","Verify game files");
                Btn("LogFolder").Content=D("Папка журналов","Log folder");
                Btn("IssueReport").Content=D("Отчёт об ошибке…","Report a problem…");
                Btn("IssueReport").Click+=delegate{IssueReport.Show(w,true);};
                Label("Help").Text=D("Проверяется сохранённая версия. Поиск по ID включает таблицы, сцены и документы проекта. Совпадения из других категорий возможны.",
                    "Reviews saved data. ID search includes tables, scenes and project documents. Different categories can share IDs.");
                Label("Advice").Text=D("Последние 500 событий редактора. После обновления игры изменённые файлы проверяются автоматически. Полная сверка читает все контейнеры игры.",
                    "Last 500 editor events. Changed files are checked automatically after updates. Full verification reads all game containers.");
                var selected=editor.heroes.SelectedItem as CatalogRecord;
                E<TextBox>("Target").Text=selected==null?"":selected.id.ToString();
                E<TextBox>("Target").ToolTip="ID";
                Btn("Compare").Click+=async delegate{await Review("compare");};
                Btn("Preflight").Click+=async delegate{await Review("preflight");};
                Btn("References").Click+=async delegate{await Review("references");};
                Btn("Audit").Content=D("Цепочки квестов…","Quest chains…");
                Btn("Audit").Click+=async delegate{
                    if(current==null || current.error!=null)return;
                    var revision=current.revision;
                    new QuestAudit(owner,w,current.key,0).Show();
                    if(await Execute("list") && revision!=current.revision)reload=true;
                };
                E<TextBox>("Log").Text=D("Нажмите «Обновить журнал», чтобы прочитать события.","Select Refresh journal to read events.");
                Btn("Journal").Click+=async delegate{await Review("diagnostics");};
                Btn("Check").Click+=async delegate{await Review("compatibility");};
                Btn("LogFolder").Click+=delegate{
                    string dir=Path.Combine(owner.preferences.Get("Projects"),"Diagnostics");
                    Directory.CreateDirectory(dir);Process.Start(new ProcessStartInfo(dir){UseShellExecute=true});
                };
                Btn("Create").Click+=async delegate{await Execute("create");};
                Btn("Switch").Click+=async delegate{await Execute("activate");};
                Btn("Undo").Click+=async delegate{await Execute("undo");};
                Btn("Redo").Click+=async delegate{await Execute("redo");};
                w.PreviewKeyDown+=async (s,e)=>{
                    if(Keyboard.Modifiers!=ModifierKeys.Control || Keyboard.FocusedElement is TextBox)return;
                    if(e.Key==Key.Z || e.Key==Key.Y){e.Handled=true;await Execute(e.Key==Key.Z?"undo":"redo");}
                };
                w.Closing+=delegate(object s,System.ComponentModel.CancelEventArgs e){if(waiting)e.Cancel=true;};
            }
            string lastOutput;
            public class Report {public string[] lines;public int errors;public string output;}
            async Task Review(string cmd){
                if(waiting || current==null)return;
                bool health=cmd=="diagnostics"||cmd=="compatibility";
                var area=E<TextBox>(health?"Log":"Output");
                try{
                    waiting=true;w.IsEnabled=false;
                    if(cmd=="export-project")Btn("OpenExport").Visibility=Visibility.Collapsed;
                    string target=E<TextBox>("Target").Text;
                    area.Text=Label("Status").Text=D("Чтение файлов…","Reading files…");
                    var req=new{cmd=cmd,key=current.key,target=target};
                    var report=await Task.Run(()=>owner.json.Deserialize<Report>(owner.Backend("workspace",null,input:owner.json.Serialize(req))));
                    if(cmd=="export-project" && report.errors==0 && !String.IsNullOrEmpty(report.output)){
                        lastOutput=report.output;
                        Btn("OpenExport").Visibility=Visibility.Visible;
                    }
                    area.Text=report.lines.Length==0?D("Нет записей.","No entries."):String.Join(Environment.NewLine+Environment.NewLine,report.lines);
                    area.ScrollToHome();
                    Label("Status").Text=D("Строк · ","Lines · ")+report.lines.Length+D("     Ошибок · ","     Errors · ")+report.errors;
                }catch(Exception e){area.Text=Label("Status").Text=e.GetBaseException().Message;}
                finally{waiting=false;w.IsEnabled=true;}
            }
            async Task<bool> Execute(string cmd){
                if(waiting)return false;
                try{
                    waiting=true;w.IsEnabled=false;
                    var choice=Projects.SelectedItem as Project;
                    string key=cmd=="activate" && choice!=null?choice.key:current==null?"":current.key;
                    string name=E<TextBox>("Name").Text;
                    if(cmd=="create" && current!=null && current.choices.Any(p=>String.Equals(p.name,name.Trim(),StringComparison.OrdinalIgnoreCase)))
                        throw new InvalidDataException(D("Такой проект уже есть.","Project name already exists."));
                    var source=E<ComboBox>(cmd=="save-template"?"TemplateSources":"Library").SelectedItem as TemplateOption;
                    string title=E<TextBox>(cmd=="save-template"?"TemplateName":"InstanceName").Text;
                    var req=new{cmd=cmd,key=key,action=groupAction,group=GroupKey(),pattern=PatternKey(),groupTicket=groupTicket,
                        values=GroupValues(cmd),remap=Replacements(cmd),approval=approval,name=name,template=source==null?null:source.key,title=cmd.StartsWith("groups-")?E<TextBox>("GroupName").Text:title,cursor=current==null?0:current.cursor,
                        versionA=VersionKey("A"),versionB=VersionKey("B"),versionName=E<TextBox>("VersionName").Text,copyName=E<TextBox>("CopyName").Text,
                        revision=current==null?null:current.revision,bound=current!=null?current.key:EditorRuntime.Active==null?"":Path.GetFileName(EditorRuntime.Active)};
                    current=await Task.Run(()=>owner.json.Deserialize<Data>(owner.Backend("workspace",null,input:owner.json.Serialize(req))));
                    if(cmd=="create" || cmd=="activate" || cmd=="undo" || cmd=="redo" || cmd=="use-template" || cmd=="id-apply" || cmd=="groups-apply")reload=true;
                    Btn("OpenExport").Visibility=Visibility.Collapsed;
                    E<TextBox>("Output").Clear();E<TextBox>("Log").Clear();
                    Projects.ItemsSource=current.choices;
                    Projects.SelectedItem=current.choices.FirstOrDefault(x=>x.key==current.key);
                    Label("Title").Text=w.Title+(current.name==null?"":"   ·   "+current.name);
                    Label("Info").Text=current.name==null?D("Создайте проект для общей истории и отдельных ресурсов мода. Старые проекты доступны в общем разделе.",
                        "Create a project to group resources and track history. Existing projects remain in the shared section."):
                        D("Здесь сохраняются герои, медиа, встречи, карты, материалы, навыки, записи, квесты и диалоги.",
                          "Heroes, media, encounters, maps, materials, skills, records, quests and dialogue are saved here.");
                    E<ListBox>("Files").ItemsSource=current.files;
                    E<ListBox>("History").ItemsSource=current.history.Select((v,i)=>
                        (current.history.Length-i<=current.cursor?"●  ":"○  ")+v.time.Substring(0,19).Replace("T"," ")+" UTC    "+
                        (v.before==null?"+ ":v.after==null?"− ":"Δ ")+v.path).ToArray();
                    Label("Position").Text=current.cursor+" / "+current.history.Length;
                    Btn("Undo").IsEnabled=current.cursor>0;
                    Btn("Redo").IsEnabled=current.cursor<current.history.Length;
                    E<TextBox>("Path").Text=current.folder;
                    Label("Status").Text=current.error??(D("Файлов проекта · ","Project files · ")+current.files.Length+
                        (reload?D("    Изменения вступят в силу при возврате в редактор.","    Return to the editor to reload."):""));
                    RefreshTemplates(cmd);
                    RefreshVersions(cmd);
                    RefreshIds(cmd);
                    RefreshGroups(cmd);
                    Btn("Resources").IsEnabled=!String.IsNullOrEmpty(current.key);
                    return true;
                }catch(Exception e){
                    Label("Status").Text=e.GetBaseException().Message;
                    if(cmd.StartsWith("id-"))InvalidatePlan();
                    if(cmd.StartsWith("groups-")){ClearGroupPreview();E<TextBox>("GroupPlan").Text=Label("Status").Text;}
                    if(E<TabItem>("Templates").IsSelected)Label("TemplateResult").Text=Label("Status").Text;
                    if(E<TabItem>("Versions").IsSelected)Label("VersionHint").Text=Label("Status").Text;
                    return false;
                }
                finally{waiting=false;w.IsEnabled=true;}
            }
            public bool Show(string shortcut){
                w.Loaded+=async delegate{
                    if(await Execute("list") && shortcut!=null){
                        E<TabControl>("Pages").SelectedIndex=1;await Execute(shortcut);
                    }
                };
                w.ShowDialog();return reload;
            }
        }
    }
}

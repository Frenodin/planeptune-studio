using System;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using System.Threading;
using System.Threading.Tasks;
using System.Windows;
using System.Windows.Automation;
using System.Windows.Controls;
using System.Windows.Data;
using Microsoft.Win32;

namespace Svs.ModManager {
    internal sealed partial class ModLibrary {
        sealed class ImportQueue {
            sealed class Job {
                public string key {get;set;}
                public string id {get;set;}
                public string version {get;set;}
                public string path {get;set;}
                public string state {get;set;}
                public string detail {get;set;}
                public string sha256 {get;set;}
                public string FileName {get{return Path.GetFileName(path);}}
                public string StateLabel {
                    get{
                        switch(state){
                            case "pending":return T("В очереди","Queued");
                            case "checking":return T("Проверка…","Checking…");
                            case "ready":return T("Проверен","Verified");
                            case "committing":return T("Импорт…","Importing…");
                            case "done":return T("Добавлен","Imported");
                            case "paused":return T("На паузе","Paused");
                            case "duplicate":return T("Дубликат","Duplicate");
                            case "damaged":return T("Архив повреждён","Damaged archive");
                            case "missing":return T("Файл не найден","File missing");
                            case "changed":return T("Файл изменился","File changed");
                            default:return T("Ошибка","Failed");
                        }
                    }
                }
            }
            sealed class QueueData {
                public Job[] jobs {get;set;}
                public string next {get;set;}
            }
            static string T(string ru,string en){return EditorText.English?en:ru;}
            readonly ModLibrary lib;
            readonly Window dialog;
            readonly DataGrid grid;
            readonly TextBlock status,summary;
            readonly TextBox details;
            readonly Button files,fromInput,remove,clear,run,skip,stop,retry,back;
            readonly string profile;
            QueueData data;
            LibraryResult baseline;
            CancellationTokenSource active;
            bool working,halt;
            Job selected{get{return grid.SelectedItem as Job;}}
            static Button Make(Panel panel,string key,string title){
                var b=new Button{Content=title,Padding=new Thickness(10,5,10,5),Margin=new Thickness(0,2,6,2)};
                b.SetResourceReference(FrameworkElement.StyleProperty,"MenuButton");
                AutomationProperties.SetAutomationId(b,"Queue"+key);panel.Children.Add(b);return b;
            }
            public ImportQueue(ModLibrary lib,LibraryResult baseline){
                this.lib=lib;this.baseline=baseline;profile=baseline.profile;
                var panel=new DockPanel{Margin=new Thickness(16)};
                dialog=new Window{Owner=lib.window,Content=panel,Title=T("Очередь импорта","Import queue")+" · "+profile,
                    WindowStartupLocation=WindowStartupLocation.CenterOwner,Width=Math.Min(950,SystemParameters.WorkArea.Width),
                    Height=Math.Min(620,SystemParameters.WorkArea.Height),MinWidth=650,MinHeight=485,
                    Background=lib.window.Background,Foreground=lib.window.Foreground};
                AutomationProperties.SetAutomationId(dialog,"ImportQueueWindow");
                var top=new StackPanel();
                DockPanel.SetDock(top,Dock.Top);panel.Children.Add(top);
                summary=new TextBlock{FontSize=17,FontWeight=FontWeights.SemiBold,TextWrapping=TextWrapping.Wrap};
                AutomationProperties.SetAutomationId(summary,"QueueSummary");
                top.Children.Add(summary);
                top.Children.Add(new TextBlock{Text=T("Каждый .svsmod проверяется отдельно. Архивы на паузе можно продолжить после перезапуска. Удаление строки сохраняет исходный файл и уже добавленные моды.",
                    "Each .svsmod is checked separately. Paused jobs can resume after restarting. Removing a row keeps the source file and imported mods."),
                    TextWrapping=TextWrapping.Wrap,Margin=new Thickness(0,5,0,9)});
                var tools=new WrapPanel{Margin=new Thickness(0,0,0,8)};top.Children.Add(tools);
                files=Make(tools,"Files",T("Добавить файлы…","Add files…"));
                fromInput=Make(tools,"Input",T("Из поля библиотеки","Use library paths"));
                retry=Make(tools,"Retry",T("Вернуть в очередь","Requeue"));
                remove=Make(tools,"Remove",T("Убрать строку","Remove row"));
                clear=Make(tools,"Clear",T("Очистить завершённые","Clear finished"));
                var foot=new StackPanel();
                DockPanel.SetDock(foot,Dock.Bottom);panel.Children.Add(foot);
                details=new TextBox{IsReadOnly=true,TextWrapping=TextWrapping.Wrap,Height=78,VerticalScrollBarVisibility=ScrollBarVisibility.Auto,Padding=new Thickness(7),Margin=new Thickness(0,8,0,7)};
                AutomationProperties.SetAutomationId(details,"QueueDetails");foot.Children.Add(details);
                status=new TextBlock{TextWrapping=TextWrapping.Wrap,MaxHeight=52,Margin=new Thickness(0,0,0,7)};
                AutomationProperties.SetAutomationId(status,"QueueStatus");foot.Children.Add(status);
                var actions=new WrapPanel();foot.Children.Add(actions);
                run=Make(actions,"Run",T("Начать импорт","Start import"));
                skip=Make(actions,"Pause",T("Отложить текущий","Pause current"));
                stop=Make(actions,"Stop",T("Остановить очередь","Stop queue"));
                back=Make(actions,"Back",T("Назад","Back"));
                grid=new DataGrid{AutoGenerateColumns=false,IsReadOnly=true,CanUserAddRows=false,CanUserSortColumns=false,
                    HeadersVisibility=DataGridHeadersVisibility.Column,GridLinesVisibility=DataGridGridLinesVisibility.Horizontal,
                    SelectionMode=DataGridSelectionMode.Single,EnableRowVirtualization=true};
                AutomationProperties.SetAutomationId(grid,"QueueRows");panel.Children.Add(grid);
                Action<string,string,double> column=(id,caption,width)=>{
                    var style=new Style(typeof(TextBlock));
                    style.Setters.Add(new Setter(TextBlock.TextTrimmingProperty,TextTrimming.CharacterEllipsis));
                    style.Setters.Add(new Setter(FrameworkElement.MarginProperty,new Thickness(6,7,5,7)));
                    grid.Columns.Add(new DataGridTextColumn{Header=caption,Binding=new Binding(id),ElementStyle=style,
                        Width=new DataGridLength(width,DataGridLengthUnitType.Star)});
                };
                column("FileName",T("Архив","Archive"),1.65);column("id","ID",1.17);
                column("version",T("Версия","Version"),.6);column("StateLabel",T("Состояние","State"),1.05);
                grid.SelectionChanged+=delegate{Describe();Controls();};
                dialog.Closing+=delegate(object s,System.ComponentModel.CancelEventArgs e){
                    if(working){e.Cancel=true;Pause(true);}
                };
                dialog.Loaded+=async delegate{await Work(async delegate{await Refresh("list");});};
                files.Click+=async delegate{
                    var pick=new OpenFileDialog{Filter="Planeptune Studio|*.svsmod",Multiselect=true};
                    if(pick.ShowDialog(dialog)==true)await Enqueue(pick.FileNames);
                };
                fromInput.Click+=async delegate{await Enqueue(lib.InputPaths());};
                remove.Click+=async delegate{await Work(async delegate{await Refresh("remove",selected.key);});};
                clear.Click+=async delegate{await Work(async delegate{await Refresh("clear");});};
                retry.Click+=async delegate{await Work(async delegate{await Refresh("retry",selected.key);});};
                run.Click+=async delegate{await Work(Run);};
                skip.Click+=delegate{Pause(false);};
                stop.Click+=delegate{Pause(true);};
                back.Click+=delegate{dialog.Close();};
                Controls();
            }
            public void Show(){dialog.ShowDialog();}
            void Message(string text){status.Text=text;status.ToolTip=text;}
            void Describe(){
                var j=selected;
                details.Text=j==null?"":j.StateLabel+"   ·   "+j.path+"\n"+j.detail+(j.sha256==""?"":"\nSHA-256   "+j.sha256);
                details.ScrollToHome();
            }
            void Controls(){
                var jobs=data==null?new Job[0]:data.jobs;
                bool idle=!working && data!=null;
                bool paused=jobs.Any(j=>j.state=="paused");
                bool pending=jobs.Any(j=>j.state=="ready" || j.state=="pending");
                files.IsEnabled=idle;
                fromInput.IsEnabled=idle && lib.InputPaths().Length!=0;
                retry.IsEnabled=idle && selected!=null && new[]{"failed","paused","missing","damaged"}.Contains(selected.state);
                remove.IsEnabled=idle && selected!=null;
                clear.IsEnabled=idle && jobs.Any(j=>j.state=="done" || j.state=="duplicate");
                run.IsEnabled=idle && (pending || paused);
                run.Content=paused?T("Продолжить импорт","Resume import"):T("Начать импорт","Start import");
                skip.IsEnabled=active!=null && !active.IsCancellationRequested;
                stop.IsEnabled=working && !halt && active!=null;
                back.IsEnabled=!working;
                summary.Text=profile+T("    ·    Всего ","    ·    Total ")+jobs.Length+T("    ·    Добавлено ","    ·    Imported ")+jobs.Count(j=>j.state=="done")+
                    T("    ·    Дубликаты ","    ·    Duplicates ")+jobs.Count(j=>j.state=="duplicate")+
                    T("    ·    На паузе ","    ·    Paused ")+jobs.Count(j=>j.state=="paused")+
                    T("    ·    Ошибки ","    ·    Errors ")+jobs.Count(j=>new[]{"damaged","missing","failed","changed"}.Contains(j.state));
            }
            async Task Work(Func<Task> action){
                if(working)return;
                working=true;halt=false;Controls();
                Message(T("Обновление очереди…","Refreshing queue…"));
                try{
                    await action();
                    Message(halt?T("Очередь остановлена.","Queue stopped."):
                        T("Очередь сохранена. Подробности доступны в выбранной строке.","Queue saved. Select a row for details."));
                }catch(Exception e){Message(e.GetBaseException().Message);}
                finally{working=false;Controls();}
            }
            Task Enqueue(string[] paths){
                return Work(async delegate{
                    if(paths.Any(p=>!p.EndsWith(".svsmod",StringComparison.OrdinalIgnoreCase)))
                        throw new InvalidDataException(T("Очередь принимает только архивы .svsmod.","The queue accepts only .svsmod archives."));
                    var args=new List<string>{"add"};int n=0;
                    foreach(string path in paths){
                        if(n+path.Length>22000 && args.Count>1){await Refresh(args.ToArray());args.RemoveRange(1,args.Count-1);n=0;}
                        args.Add(path);n+=path.Length+4;
                    }
                    if(args.Count>1)await Refresh(args.ToArray());
                });
            }
            void Draw(QueueData result,string focus){
                data=result;grid.ItemsSource=result.jobs;
                grid.SelectedItem=data.jobs.FirstOrDefault(x=>x.key==focus)??data.jobs.FirstOrDefault();
                if(selected!=null)grid.ScrollIntoView(selected);
                Describe();Controls();
            }
            async Task Refresh(params string[] args){
                var key=selected==null?null:selected.key;
                Draw(await Request<QueueData>(lib.cli,lib.store,"queue",profile,args),key);
            }
            void Pause(bool all){
                if(all)halt=true;
                if(active!=null)active.Cancel();
                Controls();
                Message(T("Ожидание остановки…","Waiting for the operation to stop…"));
            }
            async Task Run(){
                await Refresh("list");
                foreach(var paused in data.jobs.Where(j=>j.state=="paused").ToArray()){
                    if(halt)return;
                    await Refresh("retry",paused.key);
                }
                baseline=await lib.Read("status",profile,new string[0]);
                while(!halt){
                    var job=data.jobs.FirstOrDefault(j=>j.state=="pending")??data.jobs.FirstOrDefault(j=>j.key==data.next);
                    if(job==null)break;
                    bool checking=job.state=="pending";
                    string error=null;
                    bool paused=false;
                    using(var source=new CancellationTokenSource()){
                        active=source;
                        try{
                            job.state=checking?"checking":"committing";
                            grid.Items.Refresh();grid.SelectedItem=job;grid.ScrollIntoView(job);Describe();Controls();
                            Message(job.StateLabel+"    "+job.FileName);
                            if(checking){
                                var result=await RequestWithStop<QueueData>(lib.cli,lib.store,"queue",profile,source.Token,"check",job.key);
                                Draw(result,job.key);
                            }else{
                                await Import(job,source.Token);
                            }
                        }catch(OperationCanceledException){paused=true;}
                        catch(Exception ex){error=ex.GetBaseException().Message;}
                        finally{active=null;}
                        paused|=source.IsCancellationRequested;
                    }
                    if(paused)await Refresh("pause",job.key);
                    else if(error!=null)await Refresh("fail",job.key,"· "+error);
                    else if(!checking)await Refresh("list");
                }
            }
            async Task Import(Job job,CancellationToken cancel){
                var args=new[]{"--job",job.key,job.path};
                LibraryResult preview=null;
                try{preview=await RequestWithStop<LibraryResult>(lib.cli,lib.store,"preview",profile,cancel,args);}
                catch(InvalidDataException){/* Resolve version mismatches using the same review as individual imports. */}
                cancel.ThrowIfCancellationRequested();
                if(preview==null){
                    var plan=await ModDependencies.Preview(dialog,lib.cli,lib.store,profile,args,cancel);
                    if(plan==null)throw new OperationCanceledException();
                    args=args.Concat(new[]{"--solution",plan}).ToArray();
                    preview=await RequestWithStop<LibraryResult>(lib.cli,lib.store,"preview",profile,cancel,args);
                }
                cancel.ThrowIfCancellationRequested();
                if(!preview.space.ok)throw new InvalidDataException(preview.space.Shortage);
                var changed=preview.packages.Where(r=>r.active && !baseline.packages.Any(p=>p.active && p.sha256==r.sha256));
                if(!ModEntry.ConfirmCode(dialog,changed))throw new OperationCanceledException();
                cancel.ThrowIfCancellationRequested();
                baseline=await RequestWithStop<LibraryResult>(lib.cli,lib.store,"import",profile,cancel,
                    args.Concat(new[]{"--expect",preview.token}).ToArray());
            }
        }
    }
}

using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.IO;
using System.Linq;
using System.Text;
using System.Threading.Tasks;
using System.Web.Script.Serialization;
using System.Windows;
using System.Windows.Automation;
using System.Windows.Controls;

namespace Svs.ModManager {
    internal sealed partial class SettingsPage {
        void TransferLibrary(){
            string source=preferences.Get("Library");
            if(saving || preferences.ReadError || String.IsNullOrWhiteSpace(source) ||
                !File.Exists(Path.Combine(source,"library.json")) || !String.Equals(source,fields["Library"].Text.Trim(),StringComparison.OrdinalIgnoreCase)){
                Error(EditorText.English?"Check the saved library path first.":"Сначала проверьте сохранённый путь библиотеки.");
                return;
            }
            var transfer=new TransferWindow(this,source);
            transfer.Show();
            if(transfer.Saved!=null){
                fields["Library"].Text=transfer.Saved;
                notes["Library"].Text=EditorText.English?"Verified and saved":"Проверено и сохранено";
            }
        }
        sealed class TransferWindow {
            sealed class Report {
                public bool verified {get;set;}
                public bool stand_checked {get;set;}
                public long copied {get;set;}
                public long reused {get;set;}
                public int profiles {get;set;}
                public int files {get;set;}
                public int history_files {get;set;}
                public int snapshots {get;set;}
                public string sha256 {get;set;}
            }
            readonly Window dialog;
            readonly SettingsPage host;
            readonly string source;
            readonly TextBox target;
            readonly TextBlock status;
            readonly Button back,choose,run,stop;
            public string Saved {get;private set;}
            bool running,cancel,switching;
            Process proc;
            static string T(string ru,string en){return EditorText.English?en:ru;}
            static Button Make(Panel panel,string id,string title){
                var b=new Button{Content=title,Padding=new Thickness(10,5,10,5),Margin=new Thickness(0,4,7,0)};
                b.SetResourceReference(FrameworkElement.StyleProperty,"MenuButton");
                AutomationProperties.SetAutomationId(b,"Transfer"+id);panel.Children.Add(b);return b;
            }
            public TransferWindow(SettingsPage host,string source){
                this.host=host;this.source=source;
                var panel=new StackPanel{Margin=new Thickness(18)};
                dialog=new Window{Owner=host.window,Content=new ScrollViewer{Content=panel,VerticalScrollBarVisibility=ScrollBarVisibility.Auto,HorizontalScrollBarVisibility=ScrollBarVisibility.Disabled},
                    Title=T("Перенос библиотеки","Transfer library"),WindowStartupLocation=WindowStartupLocation.CenterOwner,
                    Width=Math.Min(780,SystemParameters.WorkArea.Width),Height=Math.Min(468,SystemParameters.WorkArea.Height),
                    MinWidth=525,MinHeight=350,Background=host.window.Background,Foreground=host.window.Foreground};
                AutomationProperties.SetAutomationId(dialog,"TransferWindow");
                panel.Children.Add(new TextBlock{Text=T("Перенос библиотеки","Transfer library"),FontWeight=FontWeights.SemiBold,FontSize=20});
                panel.Children.Add(new TextBlock{Text=T("Исходная папка","Source")+"   ·   "+source,TextWrapping=TextWrapping.Wrap,Margin=new Thickness(0,8,0,6)});
                panel.Children.Add(new TextBlock{Text=T("Укажите новую папку. После паузы укажите тот же путь. Менеджер проверит файлы и сразу сохранит новый путь. Исходная папка останется на месте, история откатов останется рядом со стендом.",
                    "Enter a new folder. To resume, enter the same path. The manager verifies the copy and saves the new path immediately. The original stays in place and rollback history stays with the stand."),
                    TextWrapping=TextWrapping.Wrap,Margin=new Thickness(0,4,0,10)});
                panel.Children.Add(new TextBlock{Text=T("Новая папка библиотеки","New library folder"),FontWeight=FontWeights.SemiBold});
                target=new TextBox{Margin=new Thickness(0,6,0,0),Padding=new Thickness(5),HorizontalScrollBarVisibility=ScrollBarVisibility.Auto};
                AutomationProperties.SetAutomationId(target,"TransferTarget");
                AutomationProperties.SetName(target,T("Новая папка библиотеки","New library folder"));panel.Children.Add(target);
                var actions=new WrapPanel{Margin=new Thickness(0,5,0,10)};panel.Children.Add(actions);
                choose=Make(actions,"Browse",T("Выбрать диск или папку…","Choose drive or folder…"));
                run=Make(actions,"Start",T("Перенести или продолжить","Transfer or resume"));
                stop=Make(actions,"Pause",T("Пауза","Pause"));
                back=Make(actions,"Back",T("Назад","Back"));
                status=new TextBlock{TextWrapping=TextWrapping.Wrap};
                AutomationProperties.SetAutomationId(status,"TransferStatus");panel.Children.Add(status);
                choose.Click+=delegate{
                    using(var chooser=new System.Windows.Forms.FolderBrowserDialog{Description=T("Родительская папка для новой библиотеки","Parent folder for the new library")}){
                        if(chooser.ShowDialog()==System.Windows.Forms.DialogResult.OK)target.Text=Path.Combine(chooser.SelectedPath,"Studio Library");
                    }
                };
                target.TextChanged+=delegate{Toggle();};
                run.Click+=async delegate{await Copy();};
                stop.Click+=delegate{Pause();};
                back.Click+=delegate{dialog.Close();};
                dialog.Closing+=(s,e)=>{if(running){e.Cancel=true;Pause();}};
                Toggle();
            }
            public void Show(){dialog.ShowDialog();}
            void Toggle(){
                target.IsEnabled=choose.IsEnabled=!running && Saved==null;
                run.IsEnabled=target.IsEnabled && !String.IsNullOrWhiteSpace(target.Text);
                back.IsEnabled=!running;
                stop.IsEnabled=running && !switching && !cancel;
            }
            void Pause(){
                if(!running || switching || cancel)return;
                cancel=true;Toggle();
                status.Text=T("Остановка…","Pausing…");
                if(proc!=null)try{proc.StandardInput.Close();}catch(IOException){}
            }
            async Task Copy(){
                if(running)return;
                running=true;cancel=switching=false;Toggle();
                status.Text=T("Сверяем исходник, копируем файлы и проверяем результат…","Checking the source, copying files and verifying the result…");
                AutomationProperties.SetItemStatus(status,"running");
                try{
                    var raw=target.Text.Trim();
                    if(!Path.IsPathRooted(raw) || Path.GetPathRoot(raw).Length<3)throw new IOException(T("Укажите полный путь.","Enter an absolute path."));
                    var to=Path.GetFullPath(raw).TrimEnd('\\','/');
                    var args=new List<string>{"library","relocate","--library",source,"--target",to,"--cancel-stdin","--hold"};
                    var stand=host.paths.SharedStand;
                    if(!String.IsNullOrWhiteSpace(stand) && (Directory.Exists(stand)||Directory.Exists(stand.TrimEnd('\\','/')+".library-history"))){
                        args.Add("--stand");args.Add(stand);
                    }
                    var info=new ProcessStartInfo(host.paths.Cli,String.Join(" ",args.Select(StatusScreen.Argument))){
                        UseShellExecute=false,CreateNoWindow=true,RedirectStandardInput=true,RedirectStandardOutput=true,RedirectStandardError=true,
                        StandardOutputEncoding=Encoding.UTF8,StandardErrorEncoding=Encoding.UTF8};
                    using(var worker=Process.Start(info)){
                        proc=worker;
                        var error=worker.StandardError.ReadToEndAsync();
                        Report report=null;
                        try{
                            var line=await worker.StandardOutput.ReadLineAsync();
                            if(!cancel && line!=null && line.StartsWith("@",StringComparison.Ordinal)){
                                report=new JavaScriptSerializer().Deserialize<Report>(line.Substring(1));
                                if(!report.verified || worker.HasExited || (args.Contains("--stand") && !report.stand_checked))
                                    throw new IOException(T("Сверка не завершена.","Verification incomplete."));
                                switching=true;Toggle();
                                await host.preferences.Save(EditorText.English,new Dictionary<string,string>{{"Library",to}},null);
                                Saved=to;
                            }
                        }finally{if(!cancel)worker.StandardInput.Close();}
                        await worker.StandardOutput.ReadToEndAsync();
                        string detail=await error;
                        worker.WaitForExit();
                        if(cancel){
                            status.Text=T("Перенос приостановлен. Исходный путь сохранён.","Paused. Source path retained.");
                            AutomationProperties.SetItemStatus(status,"paused");
                            return;
                        }
                        if(report==null)throw new IOException(String.IsNullOrWhiteSpace(detail)?T("Нет подтверждения переноса.","Missing transfer receipt."):detail.Trim());
                        status.Text=T("Путь проверен и сохранён. Исходная папка сохранена.","Path verified and saved. Original folder retained.")+"\n"+
                            T("Скопировано ","Copied ")+ModDisplay.Size(report.copied)+"  ·  "+T("Повторно использовано ","Reused ")+ModDisplay.Size(report.reused)+"\n"+
                            T("Файлы","Files")+" "+report.files+"  ·  "+T("Профили","Profiles")+" "+report.profiles+"  ·  "+T("Снимки","Snapshots")+" "+report.snapshots+"\n"+
                            (report.stand_checked?T("Сверено файлов истории — ","History files checked — ")+report.history_files:T("Стенд не настроен.","No stand configured."))+"\nSHA-256   "+report.sha256;
                        AutomationProperties.SetItemStatus(status,"saved");
                    }
                }catch(Exception e){
                    status.Text=e.GetBaseException().Message;
                    AutomationProperties.SetItemStatus(status,"error");
                }finally{proc=null;running=false;Toggle();}
            }
        }
    }
}

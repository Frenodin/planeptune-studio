using System;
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
    internal sealed partial class ModLibrary {
        sealed class Diagnosis {
            sealed class Step {
                public int number {get;set;}
                public string phase {get;set;}
                public string[] ids {get;set;}
                public string[] conflicts {get;set;}
                public bool observe {get;set;}
            }
            sealed class Result {
                public string status {get;set;}
                public string target {get;set;}
                public string[] roots {get;set;}
                public string[] dependencies {get;set;}
                public bool restored {get;set;}
            }
            static string T(string ru,string en){return EditorText.English?en:ru;}
            readonly ModLibrary lib;
            readonly Window dialog;
            readonly LibraryResult review;
            readonly TextBlock status;
            readonly TextBox log;
            readonly Button auto,guided,yes,no,stop,back;
            TaskCompletionSource<string> response;
            bool working,cancel;
            static Button Make(Panel panel,string id,string title){
                var b=new Button{Content=title,Padding=new Thickness(10,5,10,5),Margin=new Thickness(0,3,7,3)};
                b.SetResourceReference(FrameworkElement.StyleProperty,"MenuButton");
                AutomationProperties.SetAutomationId(b,"Diagnostic"+id);
                panel.Children.Add(b);
                return b;
            }
            public Diagnosis(ModLibrary lib,LibraryResult review){
                this.lib=lib;this.review=review;
                var panel=new DockPanel{Margin=new Thickness(18)};
                dialog=new Window{Owner=lib.window,Content=panel,Title=T("Поиск конфликта","Find a conflict")+" · "+review.profile,
                    WindowStartupLocation=WindowStartupLocation.CenterOwner,Width=Math.Min(880,SystemParameters.WorkArea.Width),
                    Height=Math.Min(590,SystemParameters.WorkArea.Height),MinWidth=620,MinHeight=465,
                    Background=lib.window.Background,Foreground=lib.window.Foreground};
                AutomationProperties.SetAutomationId(dialog,"DiagnosisWindow");
                var top=new StackPanel();
                DockPanel.SetDock(top,Dock.Top);panel.Children.Add(top);
                top.Children.Add(new TextBlock{Text=review.profile+"   ·   "+T("Активных модов — ","Active mods — ")+review.active_count,
                    FontSize=20,FontWeight=FontWeights.SemiBold,TextWrapping=TextWrapping.Wrap});
                top.Children.Add(new TextBlock{Text=T("Автопоиск проверяет конфликты файлов и полей. В пошаговом режиме проверяйте один и тот же признак на каждом наборе. Менеджер временно применяет совместимые наборы на стенде и откатывает каждый. Игра не запускается.",
                    "Automatic checks find file and field conflicts. In guided mode, check the same symptom in each trial. The manager temporarily applies compatible sets and rolls each one back. The game stays closed."),TextWrapping=TextWrapping.Wrap,Margin=new Thickness(0,6,0,6)});
                var modes=new WrapPanel();top.Children.Add(modes);
                auto=Make(modes,"Auto",T("Автопоиск","Automatic"));
                guided=Make(modes,"Guided",T("Пошаговая проверка","Guided check"));
                var bottom=new StackPanel();
                DockPanel.SetDock(bottom,Dock.Bottom);panel.Children.Add(bottom);
                var scroller=new ScrollViewer{MaxHeight=110,VerticalScrollBarVisibility=ScrollBarVisibility.Auto,HorizontalScrollBarVisibility=ScrollBarVisibility.Disabled};
                status=new TextBlock{TextWrapping=TextWrapping.Wrap,FontWeight=FontWeights.SemiBold,Margin=new Thickness(0,4,0,6)};
                AutomationProperties.SetAutomationId(status,"DiagnosticStatus");
                scroller.Content=status;bottom.Children.Add(scroller);
                var actions=new WrapPanel();bottom.Children.Add(actions);
                yes=Make(actions,"Yes",T("Проблема есть","Problem present"));
                no=Make(actions,"No",T("Проблемы нет","No problem"));
                stop=Make(actions,"Stop",T("Остановить","Stop"));
                back=Make(actions,"Back",T("Назад","Back"));
                log=new TextBox{IsReadOnly=true,TextWrapping=TextWrapping.Wrap,VerticalScrollBarVisibility=ScrollBarVisibility.Auto,
                    Margin=new Thickness(0,9,0,6),Padding=new Thickness(9),AcceptsReturn=true};
                AutomationProperties.SetAutomationId(log,"DiagnosticLog");panel.Children.Add(log);
                log.Text=lib.stand+Environment.NewLine+String.Join(", ",review.packages.Where(x=>x.active).Select(x=>x.id+" "+x.version));
                status.Text=review.unresolved==0?T("Выберите режим проверки.","Choose a check mode."):
                    T("Для пошаговой проверки сначала разрешите конфликты файлов и полей.","Resolve file and field conflicts before using guided mode.");
                auto.Click+=async delegate{await Run("steps");};
                guided.Click+=async delegate{await Run("guided");};
                yes.Click+=delegate{Reply("problem");};
                no.Click+=delegate{Reply("ok");};
                stop.Click+=delegate{Cancel();};
                back.Click+=delegate{dialog.Close();};
                dialog.Closing+=(s,e)=>{if(working){e.Cancel=true;Cancel();}};
                Toggle();
            }
            public void Show(){dialog.ShowDialog();}
            void Toggle(){
                auto.IsEnabled=back.IsEnabled=!working;
                guided.IsEnabled=!working && review.unresolved==0;
                yes.IsEnabled=no.IsEnabled=response!=null && !cancel;
                stop.IsEnabled=working && !cancel;
            }
            void Cancel(){
                cancel=true;
                status.Text=T("Остановка и проверка отката…","Stopping and checking rollback…");
                Reply("stop");
            }
            void Reply(string answer){
                var pending=response;response=null;Toggle();
                if(pending!=null)pending.TrySetResult(answer);
            }
            static string Phase(string phase){
                switch(phase){
                    case "base":return T("Без модов профиля","Baseline");
                    case "full":return T("Весь профиль","Full profile");
                    case "repeat":return T("Повтор","Repeat");
                    default:return T("Поднабор","Subset");
                }
            }
            static string Summary(Result r){
                switch(r.status){
                    case "confirmed":return T("Проблема повторилась. Проверьте ","Reproduced. Check ")+String.Join(", ",r.roots)+
                        (r.dependencies.Length==0?"":T("  ·  Зависимости — ","  ·  Dependencies — ")+String.Join(", ",r.dependencies))+
                        (r.target==null?"":"  ·  "+r.target);
                    case "unstable":return T("Повтор не подтвердил проблему.","Problem did not recur on repeat.");
                    case "clear":return T("Проверяемый конфликт не обнаружен.","No matching problem found.");
                    case "baseline":return T("Проблема есть и без модов профиля.","Problem occurs even without profile mods.");
                    case "stopped":return T("Проверка остановлена.","Stopped.");
                    case "limit":return T("Достигнут предел в 160 проверок.","Reached the 160-trial limit.");
                    case "partial":return T("Другие конфликты помешали проверить все наборы.","Other conflicts prevented some checks.");
                    default:throw new InvalidDataException(r.status);
                }
            }
            async Task Run(string mode){
                if(working || !ModEntry.ConfirmCode(dialog,review.packages.Where(x=>x.active),true))return;
                working=true;cancel=false;Toggle();
                AutomationProperties.SetItemStatus(status,"running");
                log.Text=lib.stand+Environment.NewLine;
                status.Text=T("Проверяем стенд…","Checking stand…");
                try{
                    var args=new[]{"library","diagnose","--library",lib.store,"--profile",review.profile,"--stand",lib.stand,"--expect",review.approval,mode};
                    var info=new ProcessStartInfo(lib.cli,String.Join(" ",args.Select(StatusScreen.Argument))){
                        UseShellExecute=false,CreateNoWindow=true,RedirectStandardInput=true,RedirectStandardOutput=true,RedirectStandardError=true,
                        StandardOutputEncoding=Encoding.UTF8,StandardErrorEncoding=Encoding.UTF8};
                    var json=new JavaScriptSerializer{MaxJsonLength=Int32.MaxValue};
                    using(var process=Process.Start(info)){
                        var error=process.StandardError.ReadToEndAsync();
                        string line;
                        try{
                            while((line=await process.StandardOutput.ReadLineAsync())!=null && line.StartsWith("@",StringComparison.Ordinal)){
                                var step=json.Deserialize<Step>(line.Substring(1));
                                log.AppendText(Environment.NewLine+step.number+"  ·  "+Phase(step.phase)+"   "+String.Join(", ",step.ids));
                                if(step.conflicts.Length>0)log.AppendText(Environment.NewLine+T("Конфликт до установки — ","Blocked before install — ")+String.Join(", ",step.conflicts));
                                log.ScrollToEnd();
                                string answer="next";
                                if(!cancel && step.observe){
                                    status.Text=T("Проблема воспроизводится в этом наборе?","Can you reproduce the problem with this set?");
                                    response=new TaskCompletionSource<string>();Toggle();
                                    answer=await response.Task;
                                    if(answer!="stop")log.AppendText("   ·   "+(answer=="problem"?yes.Content:no.Content));
                                }
                                if(!cancel)status.Text=T("Проверяем откат…","Verifying rollback…");
                                process.StandardInput.WriteLine(cancel?"stop":answer);
                            }
                        } finally {process.StandardInput.Close();}
                        string result=line+await process.StandardOutput.ReadToEndAsync();
                        var detail=await error;
                        process.WaitForExit();
                        if(process.ExitCode!=0)throw new InvalidDataException(detail.Trim());
                        var report=json.Deserialize<Result>(result);
                        if(report==null || !report.restored)throw new InvalidDataException(T("Откат не подтверждён.","Rollback not verified."));
                        status.Text=Summary(report)+Environment.NewLine+T("Стенд восстановлен. Профиль не изменён.","Stand restored. Profile unchanged.");
                        AutomationProperties.SetItemStatus(status,report.status);
                    }
                }catch(Exception e){
                    status.Text=e.GetBaseException().Message;
                    AutomationProperties.SetItemStatus(status,"error");
                }finally{response=null;working=false;Toggle();}
            }
        }
    }
}

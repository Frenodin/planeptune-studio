using System;
using System.IO;
using System.Linq;
using System.Text;
using System.Windows;
using System.Security.Cryptography;
using System.Threading.Tasks;
using System.Windows.Controls;
using System.Windows.Threading;
using Dict=System.Collections.Generic.Dictionary<string,object>;

namespace Svs.ModManager {
    internal sealed partial class ScriptEditor {
        readonly DispatcherTimer liveTimer=new DispatcherTimer{Interval=TimeSpan.FromMilliseconds(250)};
        string liveToken;
        int liveSequence;
        bool polling;
        void HideVariables(){
            var grid=(Grid)C<DockPanel>("Inspector").Parent;
            grid.ColumnDefinitions[0].Width=new GridLength(1,GridUnitType.Star);
            grid.ColumnDefinitions[2].Width=new GridLength(0);
            C<DockPanel>("Inspector").Visibility=C<GridSplitter>("InspectorSplit").Visibility=Visibility.Collapsed;
            C<TextBox>("Variables").Clear();T("InspectTitle").Text="";
        }
        void ShowVariables(Dict reply){
            var vars=reply.ContainsKey("variables")?reply["variables"] as Dict:null;
            if(vars==null){HideVariables();return;}
            var pane=C<DockPanel>("Inspector");
            string heading=L("Переменные","Variables")+" · "+id.Text.Trim()+" · "+events.SelectedItem+" · "+pausedLine;
            var title=T("InspectTitle");title.Text=heading;title.ToolTip=heading;
            var lines=new StringBuilder();
            lines.AppendLine(L("Локальные","Locals"));
            foreach(Dict pair in (object[])vars["locals"])lines.AppendLine("  "+pair["name"]+" = "+pair["value"]);
            foreach(string k in new[]{"saved","current"}){
                lines.AppendLine().AppendLine(k=="saved"?L("До вызова","Before call"):L("Текущее состояние","Current state"));
                var values=(Dict)vars[k];
                if(values.Count==0)lines.AppendLine("  —");
                foreach(string key in values.Keys.OrderBy(x=>x,StringComparer.Ordinal))lines.AppendLine("  "+key+" = "+json.Serialize(values[key]));
            }
            var box=C<TextBox>("Variables");
            box.Text=lines.ToString();box.ScrollToHome();
            System.Windows.Automation.AutomationProperties.SetName(box,heading);
            if(pane.Visibility!=Visibility.Visible){
                var grid=(Grid)pane.Parent;
                grid.ColumnDefinitions[2].Width=new GridLength(1,GridUnitType.Star);
                pane.Visibility=C<GridSplitter>("InspectorSplit").Visibility=Visibility.Visible;
            }
        }
        void DebugLabel(){
            bool live=C<CheckBox>("Live").IsChecked==true;
            B("Reload").IsEnabled=live && !active && !paused;
            ButtonLabel("Debug",paused?L("Продолжить","Continue"):live?L("Подключить","Attach"):L("Отладка","Debug"),
                live?L("Стенд · Ctrl+F11 в игре, F9 на строке, выберите событие","Stand · Ctrl+F11 in game, F9 on a line, choose an event"):"F9");
            ButtonLabel("Stop",live?L("Отключить","Detach"):L("Остановить","Stop"),"Shift+F5");
            events.ToolTip=live?L("Событие запущенного мода для остановки","Live mod event to intercept"):L("Тестовое событие","Simulated event");
            if(liveToken!=null)B("Debug").IsEnabled=B("Step").IsEnabled=!active && pausedLine>0;
        }
        void DropStand(){
            HideVariables();
            liveTimer.Stop();liveToken=null;liveSequence=0;paused=false;pausedLine=0;
        }
        async Task DebugStand(string op){
            if(closed || active || (op=="status" && (polling || liveToken==null)))return;
            if((op=="continue" || op=="step") && pausedLine==0)return;
            string key=id.Text.Trim(),ev=events.SelectedItem as string;
            if(op=="attach" && (marks.Count==0 || marks.Count>128 || key.Length==0 || ev==null)){
                Status(L("Укажите мод, событие и от 1 до 128 точек остановки (F9)","Select mod, event and 1 to 128 breakpoints (F9)"),true);
                return;
            }
            bool poll=op=="status";
            if(poll)polling=true;
            else{
                liveTimer.Stop();active=true;timer.Stop();Enable();
                // Serialize buttons and heartbeat without blocking the window.
                while(polling && !closed)await Task.Delay(20);
                if(closed)return;
                if(op!="attach" && liveToken==null){active=false;Enable();return;}
            }
            string prefix="["+key+" · "+ev+"] ";
            try{
                string hash=null;
                if(op=="attach")using(var sha=SHA256.Create()){
                    hash=BitConverter.ToString(sha.ComputeHash(Utf.GetBytes(code.Text.Replace("\r\n","\n").TrimStart('\ufeff')))).Replace("-","");
                }
                var request=json.Serialize(new{protocol=1,op=op,id=key,token=liveToken,sequence=liveSequence,
                    @event=ev,hash=hash,marks=op=="attach"?marks.ToArray():null});
                var result=await Task.Run(()=>ExchangeStand(request,lifetime.Token));
                if(closed)return;
                var reply=(Dict)json.DeserializeObject(result);
                if((string)reply["id"]!=key)throw new InvalidDataException("Mod ID");
                if(!(bool)reply["ok"]){
                    string msg=(string)reply["error"];
                    switch(msg){
                        case "Source mismatch":msg=L("Текст отличается от версии на стенде","Source differs from the installed script");break;
                        case "Unknown or disabled mod":msg=L("Мод не найден или выключен",msg);break;
                        case "Event not subscribed":msg=L("Мод не подписан на выбранное событие",msg);break;
                        case "Debugger busy":msg=L("Отладчик уже занят",msg);break;
                        case "Debugger disconnected":msg=L("Сеанс отладки завершён",msg);break;
                    }
                    throw new InvalidOperationException(msg);
                }
                string status=(string)reply["status"];
                if(status=="finished" || status=="detached"){
                    DropStand();
                    string msg=status=="finished"?L("Обработчик завершён","Handler finished"):L("Отладчик отключён","Debugger detached");
                    var problem=reply.ContainsKey("error")?reply["error"] as string:null;
                    Status(prefix+(problem??msg),problem!=null);Log(prefix+(problem??msg));
                    return;
                }
                paused=true;liveToken=(string)reply["token"];
                int sequence=(int)reply["sequence"];
                pausedLine=(int)reply["line"];errorLine=0;
                if(status=="paused" && liveSequence!=sequence){
                    liveSequence=sequence;Go(pausedLine);
                    ShowVariables(reply);
                    Status(prefix+L("Пауза · строка ","Paused · line ")+pausedLine,false);
                    Log(prefix+"⏸ main.lua:"+pausedLine);
                }else if(!poll){
                    HideVariables();
                    string msg=op=="attach"?L("Ожидание события на стенде","Waiting for live event"):L("Выполнение на стенде","Running on stand");
                    Status(prefix+msg,false);Log(prefix+msg);
                }
            }catch(Exception e){
                DropStand();
                if(!closed){
                    string msg=e is TimeoutException || e is IOException || e is ObjectDisposedException || e is OperationCanceledException
                        ?L("Связь прервана. Проверьте Ctrl+F11 и Lua 1.1.6 на стенде.","Disconnected. Check Ctrl+F11 and Lua 1.1.6 on stand."):e.Message;
                    Status(prefix+msg,true);Log(prefix+msg);
                }
            }finally{
                if(poll)polling=false;else active=false;
                if(!closed){
                    Enable();PaintSoon();
                    if(liveToken!=null && !active)liveTimer.Start();
                }
            }
        }
    }
}

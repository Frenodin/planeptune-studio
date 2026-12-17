using System;
using System.IO;
using System.IO.Pipes;
using System.Security.Principal;
using System.Threading;
using System.Threading.Tasks;
using System.Windows.Controls;
using Svs.LuaHost;
using Dict=System.Collections.Generic.Dictionary<string,object>;

namespace Svs.ModManager {
    internal sealed partial class ScriptEditor {
        void ConsoleLabel(){
            var live=C<CheckBox>("Live");
            live.Content=L("Стенд","Live stand");
            live.ToolTip=L("Только чтение. На общем стенде нажмите Ctrl+F11 и укажите ID активного мода.",
                "Read only. Press Ctrl+F11 on the shared stand and enter an active mod ID.");
            bool useStand=live.IsChecked==true;
            B("Reload").Visibility=useStand?System.Windows.Visibility.Visible:System.Windows.Visibility.Collapsed;
            ButtonLabel("Reload",L("Обновить на стенде","Reload on stand"),
                L("Ctrl+Shift+F11 в игре. Применить открытый текст до перезапуска, сохранив состояние мода.",
                "Ctrl+Shift+F11 in game. Apply this source until restart and retain the mod state."));
            console.ToolTip=useStand?"print(svs.map.get().id, svs.hero.get().hp)":L("Локальная команда Lua, например print(2+2)","Local Lua command, e.g. print(2+2)");
            ButtonLabel("Eval",useStand?L("Запросить","Query"):L("Выполнить","Evaluate"),"Enter");
        }
        static async Task<string> ExchangeStand(string text,CancellationToken cancel){
            using(var limit=CancellationTokenSource.CreateLinkedTokenSource(cancel))
            using(var pipe=new NamedPipeClientStream(".",StandWire.Name,PipeDirection.InOut,PipeOptions.Asynchronous,TokenImpersonationLevel.Identification)){
                limit.CancelAfter(5000);
                using(limit.Token.Register(()=>pipe.Dispose())){
                    pipe.Connect(900);
                    await StandWire.Write(pipe,text,StandWire.RequestMax,limit.Token).ConfigureAwait(false);
                    return await StandWire.Read(pipe,StandWire.ResponseMax,limit.Token).ConfigureAwait(false);
                }
            }
        }
        async Task ReloadStand(){
            if(active || paused || C<CheckBox>("Live").IsChecked!=true)return;
            string key=id.Text.Trim();
            if(key.Length==0 || key.Length>80 || Utf.GetByteCount(code.Text)>131072 || code.Text.Length==0){
                Status(L("Укажите ID и текст Lua до 128 КиБ","Enter a mod ID and Lua text up to 128 KiB"),true);
                return;
            }
            string prefix="["+key+"] ";
            active=true;timer.Stop();Enable();
            try{
                string text=json.Serialize(new{protocol=1,op="reload",id=key,utf8=Convert.ToBase64String(Utf.GetBytes(code.Text))});
                var result=await Task.Run(()=>ExchangeStand(text,lifetime.Token));
                if(closed)return;
                var response=(Dict)json.DeserializeObject(result);
                if((string)response["id"]!=key)throw new InvalidDataException("Mod ID");
                if(!(bool)response["ok"]){
                    string error=(string)response["error"];
                    switch(error){
                        case "Reload disabled":error=L("Разрешите обновление в игре через Ctrl+Shift+F11","Enable reload in game with Ctrl+Shift+F11");break;
                        case "Unknown or disabled mod":error=L("Мод не найден или выключен",error);break;
                        case "No active map":case "Map changed":error=L("Сначала откройте карту на стенде",error);break;
                        case "Debugger busy":error=L("Завершите отладку мода",error);break;
                        case "no handlers":error=L("Нет обработчиков событий",error);break;
                    }
                    var match=System.Text.RegularExpressions.Regex.Match(error,@"main\.lua:(\d+)");
                    if(match.Success){errorLine=Int32.Parse(match.Groups[1].Value);Go(errorLine);}
                    var msg=prefix+L("Обновление отклонено · ","Reload rejected · ")+error;
                    Status(msg,true);Log(msg);return;
                }
                errorLine=0;
                var names=String.Join(", ",(object[])response["events"]);
                var label=prefix+((bool)response["changed"]?L("Обновлено до перезапуска","Updated until restart"):L("Без изменений","Unchanged"))+" · "+names;
                Log(label);Status(label,false);
            }catch(Exception e){
                if(closed)return;
                var problem=prefix+L("Нет подтверждения от стенда. Проверьте Lua 1.1.7 и Ctrl+Shift+F11.","No confirmation. Check Lua 1.1.7 and Ctrl+Shift+F11.");
                Log(problem+" "+e.Message);Status(problem,true);
            }finally{active=false;if(!closed){Enable();PaintSoon();}}
        }
        async Task InspectStand(){
            string key=id.Text.Trim(),source=console.Text.Trim();
            if(source.Length==0 || source.Length>4096 || key.Length==0 || key.Length>80){
                Status(L("Укажите ID мода и команду до 4096 символов","Enter a mod ID and a command up to 4096 characters"),true);return;
            }
            active=true;timer.Stop();Enable();
            string prefix="["+key+"] ";
            try{
                Log(prefix+"› "+source);
                Status(L("Запрос к стенду…","Querying stand…"),false);
                string request=json.Serialize(new{protocol=1,op="inspect",id=key,source=source});
                string result=await Task.Run(()=>ExchangeStand(request,lifetime.Token));
                if(closed)return;
                var reply=json.Deserialize<Dict>(result);
                if((string)reply["id"]!=key)throw new InvalidDataException("Mod ID");
                if(!(bool)reply["ok"]){
                    var error=(string)reply["error"];
                    if(error=="Unknown or disabled mod")error=L("Мод не найден или выключен",error);
                    if(error=="No active map")error=L("Сначала откройте карту на стенде",error);
                    if(error.Contains("read-only console"))error=L("Консоль стенда доступна только для чтения","Read-only console");
                    Log(prefix+error);Status(error,true);return;
                }
                foreach(string line in (System.Collections.IEnumerable)reply["logs"])Log(prefix+line.Replace("\n","\n"+prefix));
                if(console.Text.Trim()==source)console.Clear();
                Status(L("Стенд · только чтение","Live stand · read only"),false);
            }catch(Exception e){
                if(closed)return;
                var message=e is TimeoutException || e is IOException || e is OperationCanceledException || e is ObjectDisposedException
                    ?L("Нет связи. Включите Ctrl+F11 на общем стенде с Lua 1.1.5 или новее.","Offline. Press Ctrl+F11 on the shared stand with Lua 1.1.5 or later."):e.Message;
                Log(prefix+message);Status(message,true);
            }finally{active=false;if(!closed)Enable();}
        }
    }
}

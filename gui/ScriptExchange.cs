using System;
using System.IO;
using System.Diagnostics;
using System.Windows.Threading;
using System.Text;
using System.Threading.Tasks;
using System.Windows;
using System.Windows.Controls;
using Dict=System.Collections.Generic.Dictionary<string,object>;

namespace Svs.ModManager {
    internal sealed partial class ScriptEditor {
        TextBox version;
        string savedVersion;
        readonly DispatcherTimer watch=new DispatcherTimer{Interval=TimeSpan.FromMilliseconds(850)};
        bool refreshing;
        DateTime observed;
        void InitExchange(){
            var box=C<CheckBox>("Watch");
            box.Checked+=delegate{observed=DateTime.MinValue;watch.Start();};
            box.Unchecked+=delegate{watch.Stop();};
            window.Closed+=delegate{watch.Stop();};
            watch.Tick+=async delegate{
                if(file==null || paused || active || refreshing || !tab.IsSelected)return;
                refreshing=true;
                try{
                    string path=file;var stamp=File.GetLastWriteTimeUtc(path);
                    if(stamp==observed)return;
                    var text=Read(path,131072);
                    if(text.Replace("\r\n","\n")==saved.Replace("\r\n","\n")){observed=stamp;return;}
                    if(Changed){Status(L("Изменения снаружи и в редакторе. Сохраните копию под другим ID.","Both versions changed. Save a copy with a different ID."),true);return;}
                    var check=await Ask(checker,new{protocol=1,mode="check",source=text});
                    if(path!=file || active || paused || Changed || !watch.IsEnabled || closed || File.GetLastWriteTimeUtc(path)!=stamp)return;
                    observed=stamp;
                    if(!(bool)check["ok"]){Log((string)check["error"]);Status(L("Внешний файл содержит ошибку. Оставлена рабочая версия.","External syntax error. Kept the last working version."),true);return;}
                    var caret=code.CaretIndex;code.Text=text;code.CaretIndex=Math.Min(code.Text.Length,caret);saved=code.Text;PathLabel();
                    Log(L("Обновлено с диска без запуска","Reloaded from disk without running")+" · "+path);
                }catch(Exception e){Status(e.Message,true);}
                finally{refreshing=false;}
            };
            version=C<TextBox>("Version");
            version.TextChanged+=delegate{if(!loading)PathLabel();};
            B("Export").Click+=delegate{if(Save())Exchange(false,Path.GetDirectoryName(file));};
            B("Import").Click+=delegate{
                if(!MayLeave())return;
                var picker=new Microsoft.Win32.OpenFileDialog{Filter="Lua (*.svsmod)|*.svsmod"};
                if(picker.ShowDialog(window)==true)Exchange(true,picker.FileName);
            };
        }
        async void Exchange(bool import,string input){
            active=true;Enable();timer.Stop();
            try{
                var helper=Path.Combine(AppDomain.CurrentDomain.BaseDirectory,"Editor","lua_package.py");
                var start=EditorRuntime.Command(EditorRuntime.Python,helper,"");
                string root=start.EnvironmentVariables["SVS_EDITOR_EXPORTS"];
                string dest=Path.Combine(String.IsNullOrEmpty(root)?Path.Combine(EditorRuntime.Projects,"Exports"):root,"Lua");
                start.Arguments+=" "+(import?"import":"export")+" "+StatusScreen.Argument(input)+" "+StatusScreen.Argument(dest);
                string reply=await Task.Run(async delegate{
                    using(var process=Process.Start(start)){
                        var result=process.StandardOutput.ReadToEndAsync();var errors=process.StandardError.ReadToEndAsync();
                        if(!process.WaitForExit(45000)){process.Kill();throw new TimeoutException("Lua package");}
                        if(process.ExitCode!=0)throw new InvalidDataException((await errors).Trim());
                        return await result;
                    }
                });
                var doc=(Dict)json.DeserializeObject(reply);
                if(import){
                    var info=(Dict)doc["info"];
                    string key=(string)info["id"];
                    if(Directory.Exists(Path.Combine(Root,key))){
                        string stem=key.Substring(0,Math.Min(64,key.Length)).TrimEnd('.');
                        int index=0;
                        do{key=stem+".copy"+(++index);}while(Directory.Exists(Path.Combine(Root,key)));
                    }
                    SetDocument(null,key,(string)doc["source"],info);
                    savedId=null;PathLabel();
                    Log(L("Импортировано в черновик, код не запущен","Imported as a draft without running code")+" · "+input);
                }else{
                    string path=(string)doc["file"];Log(L("Экспортирован пакет","Exported package")+" · "+path);
                    Status(path,false);
                }
            }catch(Exception e){Status(e.Message,true);Log(e.Message);}
            finally{active=false;Enable();}
        }
        internal void BindGraph(int enemy,string source){
            if(!MayLeave())return;
            tab.IsSelected=true;
            window.Dispatcher.BeginInvoke(new Action(delegate{
                string key="local.logic.enemy"+enemy;
                if(Directory.Exists(Path.Combine(Root,key)))key+=".v"+DateTime.UtcNow.Ticks;
                SetDocument(null,key,source,new Dict{{"enemy",enemy}});savedId=null;PathLabel();
                events.SelectedItem="battle.start";
            }),DispatcherPriority.ContextIdle);
        }
        EventHandler pendingTarget;
        internal void BindTarget(Window mapWindow,int map,int handle,string label,string ev){
            string key="local.map"+map+".object"+handle+"."+ev;
            string dest=Path.Combine(Root,key,"main.lua");
            if(pendingTarget!=null)mapWindow.Closed-=pendingTarget;
            pendingTarget=delegate{
                pendingTarget=null;
                window.Dispatcher.BeginInvoke(new Action(delegate{
                    if(closed || !MayLeave())return;
                    tab.IsSelected=true;
                    window.Dispatcher.BeginInvoke(new Action(delegate{
                        try{
                            if(File.Exists(dest)){LoadScript(dest);return;}
                            string test=ev=="field.enter"?"":ev=="npc.interact"?" or e.handle ~= "+handle:" or e.id ~= "+handle;
                            string text="-- "+label.Replace("\n"," ").Replace("\r"," ")+"\r\nsvs.on(\""+ev+"\", function(e)\r\n"+
                                "    if e.map ~= "+map+test+" then return end\r\n"+
                                "    local object = svs.object.get("+handle+")\r\n"+
                                "    if object then svs.ui.notify(object.name) end\r\nend)\r\n";
                            SetDocument(null,key,text,new Dict{{"target",new Dict{{"map",map},{"id",handle},{"name",label},{"event",ev}}}});
                            events.SelectedItem=ev;savedId=null;PathLabel();
                        }catch(Exception e){Status(e.Message,true);}
                    }),System.Windows.Threading.DispatcherPriority.ContextIdle);
                }));
            };
            mapWindow.Closed+=pendingTarget;
        }
    }
}

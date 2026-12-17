#pragma warning disable 0649
using System;
using System.IO;
using System.Linq;
using System.Reflection;
using System.Threading;
using System.Threading.Tasks;
using System.Windows;
using System.Windows.Automation;
using System.Windows.Controls;
using System.Windows.Markup;

namespace Svs.ModManager {
    internal sealed partial class GameEditor {
        private sealed partial class ProjectHub {
            public class Match {
                public string path {get;set;}
                public string sha {get;set;}
                public string[] documents,options;
                public string Title {get{return System.IO.Path.GetFileNameWithoutExtension(path).Substring(0,12)+"…"+System.IO.Path.GetExtension(path);}}
                public string Owners {get{return String.Join(", ",documents);}}
                public bool CanPick {get{return options.Length>0;}}
                public string[] Choices {get;set;}
                public Action<Match> changed;
                string pick;
                public string Pick {get{return pick;}set{if(value!=null && value!=pick){pick=value;if(changed!=null)changed(this);}}}
                public bool Pending {get{return options.Length>1 && Pick==Choices[0];}}
                public bool Selected {get{return CanPick && !Pending && Array.IndexOf(Choices,Pick)>=Choices.Length-options.Length;}}
            }

            void SetupRelink(){
                Btn("Resources").Content=D("Найти ресурсы…","Find resources…");
                Btn("Resources").Click+=async delegate{
                    if(waiting || current==null || String.IsNullOrEmpty(current.key))return;
                    var dialog=new Relink(this);
                    if(dialog.Show()){
                        reload=true;
                        await Execute("list");
                    }
                };
            }

            sealed class Relink {
                readonly ProjectHub hub;
                readonly Window view;
                CancellationTokenSource stop;
                Match[] matches;
                string ticket;
                bool busy,modified;
                T Control<T>(string name) where T:DependencyObject{return (T)view.FindName("Relink"+name);}
                Button Btn(string name){return Control<Button>(name);}
                TextBlock Text(string name){return Control<TextBlock>(name);}
                TextBox Folder {get{return Control<TextBox>("Path");}}
                ListBox Rows {get{return Control<ListBox>("Rows");}}
                string D(string ru,string en){return hub.D(ru,en);}
                public Relink(ProjectHub hub){
                    this.hub=hub;
                    using(var src=Assembly.GetExecutingAssembly().GetManifestResourceStream("ProjectRelink.xaml"))view=(Window)XamlReader.Load(src);
                    view.Owner=hub.w;EditorText.Apply(view);
                    view.MaxWidth=SystemParameters.WorkArea.Width;view.MaxHeight=SystemParameters.WorkArea.Height;
                    view.Title=Text("Title").Text=D("Поиск ресурсов","Find resources")+"   ·   "+hub.current.name;
                    Btn("Back").Content=D("← Назад","← Back");
                    Btn("Choose").Content=D("Папка…","Folder…");
                    Btn("Apply").Content=D("Восстановить","Restore");
                    Btn("Undo").Content=D("Отменить восстановление","Undo restoration");
                    Text("Help").Text=D("Выберите папку с перенесёнными файлами. Поиск проверяет содержимое вложенных папок по SHA-256. Существующие файлы останутся на месте.",
                        "Select the folder containing moved files. Search checks subfolders by SHA-256. Existing files are kept intact.");
                    AutomationProperties.SetName(Folder,D("Где искать","Search folder"));
                    Btn("Back").Click+=delegate{view.Close();};
                    Btn("Choose").Click+=delegate{
                        using(var chooser=new System.Windows.Forms.FolderBrowserDialog{Description=D("Где искать ресурсы","Search for resources in"),ShowNewFolderButton=false}){
                            if(chooser.ShowDialog()==System.Windows.Forms.DialogResult.OK)Folder.Text=chooser.SelectedPath;
                        }
                    };
                    Btn("Search").Click+=async delegate{if(stop!=null)stop.Cancel();else await Run("relink-search");};
                    Btn("Apply").Click+=async delegate{await Run("relink-apply");};
                    Btn("Undo").Click+=async delegate{await Run("undo");};
                    Folder.TextChanged+=delegate{Clear();Update();};
                    Rows.SelectionChanged+=delegate{Details(Rows.SelectedItem as Match);};
                    view.Closing+=delegate(object s,System.ComponentModel.CancelEventArgs e){if(busy){e.Cancel=true;if(stop!=null)stop.Cancel();}};
                    Clear();Update();
                }
                void Details(Match row){
                    Control<TextBox>("Detail").Text=row==null?"":row.path+Environment.NewLine+row.Owners+(row.Selected?"   ←   "+row.Pick:"");
                }
                void Clear(){
                    matches=null;ticket=null;Rows.ItemsSource=null;Details(null);
                    Text("Summary").Text=D("Отсутствующие ресурсы проекта","Missing project resources");
                    Text("Status").Text=D("Для поиска укажите папку.","Choose a folder to search.");
                }
                void Update(){
                    Btn("Search").Content=stop!=null?D("Остановить","Stop"):D("Найти","Search");
                    Btn("Search").IsEnabled=stop!=null || (!busy && !String.IsNullOrWhiteSpace(Folder.Text));
                    Btn("Choose").IsEnabled=Folder.IsEnabled=Rows.IsEnabled=Btn("Back").IsEnabled=Btn("Undo").IsEnabled=!busy;
                    Btn("Apply").IsEnabled=false;
                    if(busy || matches==null || ticket==null)return;
                    int pending=matches.Count(r=>r.Pending), ready=matches.Count(r=>r.Selected);
                    Text("Status").Text=pending>0?D("Выберите файл или пропустите строку. Требуют выбора · ","Select a file or skip the row. Choices needed · ")+pending:
                        D("К восстановлению · ","Ready to restore · ")+ready;
                    Btn("Apply").IsEnabled=pending==0 && ready>0;
                }
                void Display(Data result){
                    var rows=result.relink.ToList();
                    foreach(var path in result.conflicts)
                        rows.Add(new Match{path=path,sha=Path.GetFileNameWithoutExtension(path),options=new string[0],documents=new[]{D("Файл отличается","Content differs")}});
                    foreach(var row in rows){
                        bool conflict=result.conflicts.Contains(row.path);
                        var skip=D("Пропустить","Skip");
                        var choices=row.options.Length==0?new[]{conflict?D("Существующий файл сохранён","Kept existing file"):D("Совпадений нет","No matches")}:
                            row.options.Length==1?new[]{skip}:new[]{D("Выберите совпадение…","Choose a match…"),skip};
                        row.Choices=choices.Concat(row.options).ToArray();
                        row.Pick=row.options.Length==1?row.options[0]:row.Choices[0];
                        row.changed=chosen=>{Rows.SelectedItem=chosen;Details(chosen);Update();};
                    }
                    matches=rows.ToArray();ticket=result.ticket;Rows.ItemsSource=matches;
                    if(matches.Length>0)Rows.SelectedIndex=0;
                    Text("Summary").Text=D("Ресурсов · ","Resources · ")+result.resources+
                        D("    Отсутствует · ","    Missing · ")+result.relink.Length+
                        D("    Конфликтов · ","    Conflicts · ")+result.conflicts.Length+
                        D("    Сверено файлов · ","    Files checked · ")+result.scanned+
                        D("    Пропущено · ","    Skipped · ")+result.skipped;
                }
                async Task Run(string cmd){
                    if(busy)return;
                    bool search=cmd=="relink-search";
                    if(search){Clear();stop=new CancellationTokenSource();}
                    var token=search?stop.Token:CancellationToken.None;
                    busy=true;Update();
                    Text("Status").Text=search?D("Ищу совпадения…","Searching…"):D("Проверяю файлы…","Checking files…");
                    try{
                        var req=new{cmd=cmd,key=hub.current.key,revision=hub.current.revision,cursor=hub.current.cursor,
                            directory=Folder.Text.Trim(),ticket=ticket,
                            picks=cmd=="relink-apply"?matches.Where(r=>r.Selected).ToDictionary(r=>r.path,r=>r.Pick):null};
                        var editor=hub.owner;
                        var reply=await Task.Run(()=>editor.json.Deserialize<Data>(editor.Backend("workspace",null,
                            token:token,input:editor.json.Serialize(req),progress:message=>{if(stop!=null)Text("Status").Text=message;})));
                        if(search)Display(reply);
                        else{
                            hub.current=reply;modified=true;Clear();
                            Btn("Undo").Visibility=cmd=="undo"?Visibility.Collapsed:Visibility.Visible;
                            Text("Status").Text=cmd=="undo"?D("Восстановление отменено.","Restoration undone."):
                                D("Восстановлено · ","Restored · ")+reply.recovered+D("    Исходные файлы сохранены.","    Source files retained.");
                        }
                    }catch(OperationCanceledException){Clear();Text("Status").Text=D("Поиск остановлен.","Search stopped.");}
                    catch(Exception ex){Clear();Text("Status").Text=ex.GetBaseException().Message;}
                    finally{if(stop!=null){stop.Dispose();stop=null;}busy=false;Update();}
                }
                public bool Show(){view.ShowDialog();return modified;}
            }
        }
    }
}

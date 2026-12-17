using System;
using System.Collections.Generic;
using System.Linq;
using System.Reflection;
using System.IO;
using System.Threading.Tasks;
using System.Windows;
using System.Windows.Controls;
using System.Windows.Automation;
using System.Windows.Markup;

namespace Svs.ModManager {
    internal sealed partial class GameEditor {
        private sealed class QuestAudit {
            public class Entry {
                public int id,count;
                public string title,source,status,code,reason;
                public bool custom,repeat;
                public int[] path,requires;
                public string[] conditions;
                public string Header {get{return "#"+id+"  ·  "+title;}}
                public string Status {get{return status;}}
                public bool Issue {get{return code!="ok" && code!="repeat";}}
            }
            public class Result {
                public int total,errors,warnings,repeats;
                public Entry[] entries;
            }
            readonly Window w;
            readonly GameEditor owner;
            readonly string key;
            readonly bool canOpen;
            readonly ListBox rows;
            readonly ComboBox filter;
            readonly TextBox search;
            Dictionary<int,Entry> index;
            Result result;
            bool pending;
            T E<T>(string name) where T:FrameworkElement {return (T)w.FindName("Audit"+name);}
            TextBlock L(string name){return E<TextBlock>(name);}
            Button B(string name){return E<Button>(name);}
            string D(string ru,string en){return EditorText.English?en:ru;}
            Entry Selected {get{return rows.SelectedItem as Entry;}}
            public QuestAudit(GameEditor editor,Window parent,string project,int focus){
                owner=editor;key=project;
                canOpen=key==(EditorRuntime.Active==null?"":Path.GetFileName(EditorRuntime.Active));
                using(var stream=Assembly.GetExecutingAssembly().GetManifestResourceStream("QuestAudit.xaml"))
                    w=(Window)XamlReader.Load(stream);
                w.Owner=parent;EditorText.Apply(w);
                w.MaxWidth=SystemParameters.WorkArea.Width;w.MaxHeight=SystemParameters.WorkArea.Height;
                rows=E<ListBox>("Rows");filter=E<ComboBox>("Filter");search=E<TextBox>("Search");
                w.Title=L("Title").Text=D("Цепочки квестов","Quest chains");
                B("Back").Content=D("← Назад","← Back");
                B("Refresh").Content=D("Проверить заново","Check again");
                B("Open").Content=D("Открыть запись","Open record");
                L("Limit").Text=D("Проверяются сохранённые условия первого запуска. Скрипты, доступность карт и состояние конкретного сохранения требуют отдельной проверки.",
                    "Checks saved first-run requirements. Scripts, map access and the state of a specific save need separate verification.");
                if(!canOpen)L("Limit").Text+=D(" Для перехода к записи вернитесь в редактор после смены проекта."," Return to the editor after switching projects to open records.");
                filter.ItemsSource=new[]{D("Все записи","All records"),D("Ошибки и предупреждения","Errors and warnings"),
                    D("Обязательные циклы","Mandatory cycles"),D("Недостижимые ветки","Unreachable branches"),
                    D("Условия и ссылки","Conditions and references"),D("Повторяемые","Repeatable"),D("Свои квесты","Custom quests")};
                filter.SelectedIndex=0;
                search.ToolTip=D("Имя или ID","Name or ID");
                AutomationProperties.SetName(search,(string)search.ToolTip);
                AutomationProperties.SetName(filter,D("Показать","Show"));
                search.TextChanged+=delegate{Filter(0);};
                filter.SelectionChanged+=delegate{Filter(0);};
                rows.SelectionChanged+=delegate{Present();};
                B("Refresh").Click+=async delegate{await Refresh(Selected==null?0:Selected.id);};
                B("Open").Click+=delegate{Open(Selected);};
                w.Loaded+=async delegate{await Refresh(focus);};
            }
            public void Show(){w.ShowDialog();}
            async Task Refresh(int target){
                if(pending)return;
                pending=true;
                rows.ItemsSource=null;
                result=null;
                Present();
                B("Refresh").IsEnabled=false;
                L("Summary").Text=D("Проверяю условия…","Checking conditions…");
                try{
                    string request=owner.json.Serialize(new{cmd="quest-audit",key=key});
                    var response=await Task.Run(()=>owner.json.Deserialize<Result>(owner.Backend("workspace",null,input:request)));
                    if(!w.IsVisible)return;
                    index=response.entries.ToDictionary(e=>e.id);
                    result=response;
                    Filter(target);
                }catch(Exception e){L("Summary").Text=e.GetBaseException().Message;}
                finally{pending=false;B("Refresh").IsEnabled=true;}
            }
            void Filter(int target){
                if(result==null)return;
                string q=search.Text.Trim().TrimStart('#');
                int mode=filter.SelectedIndex;
                var list=result.entries.Where(e=>(mode==0 || mode==1 && e.Issue || mode==2 && e.code=="cycle" ||
                    mode==3 && e.code=="blocked" || mode==4 && e.Issue && e.code!="cycle" && e.code!="blocked" ||
                    mode==5 && e.repeat || mode==6 && e.custom) &&
                    e.Header.IndexOf(q,StringComparison.CurrentCultureIgnoreCase)>=0).ToArray();
                rows.ItemsSource=list;
                rows.SelectedItem=list.FirstOrDefault(e=>e.id==target || e.id.ToString()==q)??list.FirstOrDefault();
                if(Selected!=null)rows.ScrollIntoView(Selected);
                L("Summary").Text=D("Записи · ","Records · ")+list.Length+" / "+result.total+
                    D("     Ошибки и заблокированные ветки · ","     Errors and blocked branches · ")+result.errors+
                    D("     Предупреждения · ","     Warnings · ")+result.warnings+D("     Повторяемые · ","     Repeatable · ")+result.repeats;
                Present();
            }
            void Present(){
                var entry=Selected;
                var links=E<StackPanel>("Links");
                links.Children.Clear();
                B("Open").IsEnabled=canOpen && entry!=null;
                foreach(string name in new[]{"Name","Source","Status","Reason","PathLabel","LinksLabel"})L(name).Text="";
                E<TextBox>("Path").Clear();
                if(entry==null)return;
                L("Name").Text=entry.Header;
                L("Source").Text=entry.source;
                L("Status").Text=entry.status+(entry.repeat?"  ·  possible_count_ = "+entry.count:"");
                string rules=String.Join(Environment.NewLine,entry.conditions);
                var reason=entry.reason;
                if(String.IsNullOrEmpty(reason) || entry.conditions.Contains(reason))reason=rules;
                else if(rules!="" && rules!=reason)reason+="\n"+rules;
                L("Reason").Text=String.IsNullOrEmpty(reason)?D("Нет обязательных предыдущих квестов.","No mandatory earlier quests."):reason;
                L("PathLabel").Text=D("Путь к условию","Path to condition");
                E<TextBox>("Path").Text=String.Join(" → ",entry.path.Select(n=>"#"+n));
                var ids=entry.path.Skip(1).Concat(entry.requires).Where(n=>n!=entry.id).Distinct().ToArray();
                if(ids.Length!=0)L("LinksLabel").Text=D("Связанные записи","Related records");
                foreach(var n in ids){
                    Entry other;
                    if(!index.TryGetValue(n,out other)){
                        links.Children.Add(new TextBlock{Text="#"+n+D(" · запись отсутствует"," · missing record")});
                        continue;
                    }
                    var button=new Button{Content=new TextBlock{Text=other.Header+"  ·  "+other.status,TextWrapping=TextWrapping.Wrap},
                        HorizontalContentAlignment=HorizontalAlignment.Left,Padding=new Thickness(7,4,7,4),Margin=new Thickness(0,0,0,5)};
                    AutomationProperties.SetAutomationId(button,"AuditLink"+n);
                    button.Click+=delegate{search.Clear();filter.SelectedIndex=0;Filter(other.id);};
                    links.Children.Add(button);
                }
            }
            async void Open(Entry entry){
                if(entry==null || !canOpen || pending)return;
                try{
                    if(entry.custom){
                        var panel=new RecordWindow(w,request=>Task.Run(()=>owner.json.Deserialize<RecordWindow.Page>(
                            owner.Backend("records",null,input:owner.json.Serialize(request)))));
                        panel.ShowStory(entry.id);
                    }else owner.ShowSceneRecord(w,owner.linkedRecords["quest/"+entry.id]);
                    await Refresh(entry.id);
                }catch(Exception e){L("Summary").Text=e.GetBaseException().Message;}
            }
        }
    }
}

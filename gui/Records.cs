#pragma warning disable 0649
using System;
using System.IO;
using System.Linq;
using System.Collections.Generic;
using System.Reflection;
using System.Threading.Tasks;
using System.Windows;
using System.Windows.Automation;
using System.Windows.Controls;
using System.Windows.Markup;
using System.Windows.Input;

namespace Svs.ModManager {
    internal sealed partial class GameEditor {
        private void OpenRecords(CatalogRecord origin){
            if(busy || catalog==null)return;
            var panel=new RecordWindow(window,request=>Task.Run(()=>json.Deserialize<RecordWindow.Page>(
                Backend("records",null,input:json.Serialize(request)))));
            panel.Show(origin);
        }
    }
    internal sealed partial class RecordWindow {
        public class Option {public string value,label;public override string ToString(){return label;}}
        public class Field {public string key,label;public int? minimum,maximum;public Option[] options;}
        public class Row {
            public int id;public string title,group;public bool changed;
            public string Name {get{return title;}}
            public string Code {get{return (changed?"• ":"")+"#"+id;}}
            public override string ToString(){return Code+" · "+Name;}
        }
        public class Detail {
            public int id,prototype,next;
            public string title,group,source;
            public Dictionary<string,string> original,values;
            public Field[] fields;
        }
        public class Page {
            public string revision,path,picture,profile,summary,approval,separator;
            public int columns,rowsRead;
            public TableChange[] diffs;
            public int? next;
            public bool registry;
            public int total;
            public Row[] rows;
            public Option[] kinds;
            public Detail detail;
        }
        private readonly Window w;
        private readonly Func<object,Task<Page>> backend;
        private Page page;
        private Detail shown;
        private string kind,idProfile;
        private Autosave draft;
        private string DraftKey {get{return "record-"+kind+"-"+shown.id;}}
        public class Pending {
            public string revision,newId;
            public Dictionary<string,string> values;
        }
        private void Recover(){
            try{
                var copy=Autosave.Json().Deserialize<Pending>(File.ReadAllText(Autosave.FileFor(DraftKey)));
                if(copy.revision!=page.revision || !copy.values.Keys.OrderBy(x=>x).SequenceEqual(shown.values.Keys.OrderBy(x=>x)))
                    throw new IOException(T("Исходные данные изменились. Черновик оставлен в .drafts.","Source changed. Draft retained under .drafts."));
                Display(shown,copy.values);
                creating=copy.newId!=null; NewId.Text=copy.newId??"";
                Changed();Tools();if(creating && page.registry)Registry("ids",true);
            }catch(Exception e){L("Status").Text=e.Message;}
        }
        private bool creating,updating,working,dirty;
        private Dictionary<string,Func<string>> inputs=new Dictionary<string,Func<string>>();
        private T E<T>(string name) where T:DependencyObject{return (T)w.FindName(name);}
        private TextBlock L(string name){return E<TextBlock>("Record"+name);}
        private Button B(string name){return E<Button>("Record"+name);}
        private ComboBox K {get{return E<ComboBox>("RecordKind");}}
        private ComboBox G {get{return E<ComboBox>("RecordGroup");}}
        private TextBox Q {get{return E<TextBox>("RecordQuery");}}
        private TextBox NewId {get{return E<TextBox>("RecordNewId");}}
        private ListBox Rows {get{return E<ListBox>("RecordRows");}}
        private CheckBox Changes {get{return E<CheckBox>("RecordChanges");}}
        private static string T(string ru,string en){return EditorText.English?en:ru;}
        public RecordWindow(Window owner,Func<object,Task<Page>> backend){
            this.backend=backend;
            using(var src=Assembly.GetExecutingAssembly().GetManifestResourceStream("RecordWindow.xaml"))w=(Window)XamlReader.Load(src);
            w.Owner=owner;EditorText.Apply(w);w.MaxWidth=SystemParameters.WorkArea.Width;w.MaxHeight=SystemParameters.WorkArea.Height;
            w.Title=L("Title").Text=T("Редактор записей","Record editor");
            B("Back").Content=T("← Назад","← Back");
            draft=new Autosave(w,msg=>L("Status").Text=msg);
            B("Recover").Content=T("Вернуть черновик","Recover draft");
            B("Recover").Click+=delegate{Recover();};
            NewId.TextChanged+=delegate{if(creating)Changed();};
            EditActions.Attach(w,B("Save"),L("Status"));
            B("Save").Content=T("Сохранить","Save");
            B("Table").Click+=delegate{OpenTable();};
            B("Table").ToolTip=T("Массовая правка таблиц","Bulk table editing");
            B("Clone").Content=T("Создать копию","Create copy");
            B("Related").Content=T("Цена товара","Item price");
            B("Reset").Content=T("Сбросить запись","Reset record");
            B("Cancel").Content=T("Отменить ввод","Cancel editing");
            B("Find").Content=T("Найти","Find");
            B("Export").Content=T("Экспорт таблиц","Export tables");
            Changes.Content=T("С изменениями","Modified");
            E<TextBlock>("NewIdLabel").Text=T("Новый ID    ","New ID    ");
            Q.ToolTip=T("Поиск по названию или ID · Enter","Search by name or ID · Enter");
            w.Closing+=delegate(object sender,System.ComponentModel.CancelEventArgs e){e.Cancel=working||!Discard();};
            B("Clone").Click+=delegate{
                creating=true;NewId.Text=shown.next.ToString();Tools();NewId.Focus();NewId.SelectAll();
                if(page.registry)Registry("ids");
            };
            B("Suggest").Content=T("Подобрать","Suggest");
            B("Reserve").Content=T("Занять ID","Reserve ID");
            B("Release").Content=T("Освободить","Release");
            B("Release").ToolTip=T("Только свои неиспользуемые ID. Отмена ввода сохраняет резерв.","Only your unused IDs. Cancelling edits keeps reservations.");
            B("Suggest").Click+=delegate{Registry("ids");};
            B("Reserve").Click+=delegate{Registry("reserve");};
            B("Release").Click+=delegate{Registry("release");};
            B("Related").Click+=delegate{if(Discard())Load("list","item",Int32.Parse(inputs["item"]()));};
            B("Cancel").Click+=delegate{draft.Clear(DraftKey);Display(shown);};
            B("FieldsMod").Content=T("Параметры .svsmod","Fields .svsmod");
            B("FieldsMod").ToolTip=T("Цены и лимит предметов, сила, пробитие, число попаданий и AP навыков. Импортируйте оба пакета из папки в «Моды».","Prices, stock, skill power, break, hit count and AP. Import both packages from this folder in Mods.");
            B("FieldsMod").Click+=delegate{Load("fields",kind,null);};
            B("Export").Click+=delegate{Load("export",kind,null);};
            B("Reset").Click+=delegate{
                if(MessageBox.Show(w,T("Удалить сохранённые правки этой записи? Созданная копия будет удалена из проекта.",
                    "Remove saved changes to this record? A created copy will be removed from the project."),w.Title,
                    MessageBoxButton.YesNo,MessageBoxImage.Question)==MessageBoxResult.Yes)Load("reset",kind,shown.id);
            };
            B("Save").Click+=delegate{
                int id=shown.id;
                if(creating && !Int32.TryParse(NewId.Text,out id)){L("Status").Text=T("Проверьте ID.","Check ID.");return;}
                Load("save",kind,id);
            };
            K.SelectionChanged+=delegate{
                if(updating || K.SelectedIndex<0)return;
                K.IsDropDownOpen=false;
                if(Discard())Load("list",((Option)K.SelectedItem).value,null);
                else SyncKind();
            };
            G.SelectionChanged+=delegate{if(!updating)Filter();};
            Changes.Click+=delegate{Filter();};
            B("Find").Click+=delegate{Find();};
            Q.TextChanged+=delegate{if(!updating)Filter();};
            Q.KeyDown+=(s,e)=>{if(e.Key==Key.Enter){e.Handled=true;Find();}};
            Rows.SelectionChanged+=delegate{
                var row=Rows.SelectedItem as Row;
                if(!updating && row!=null && (shown==null || row.id!=shown.id)){
                    if(Discard())Load("detail",kind,row.id);else Filter();
                }
            };
        }
        private bool Discard(){
            return !(dirty||creating) || MessageBox.Show(w,T("Отменить несохранённый ввод?","Discard unsaved input?"),w.Title,
                MessageBoxButton.YesNo,MessageBoxImage.Question)==MessageBoxResult.Yes;
        }
        private void SyncKind(){
            updating=true;
            if(K.ItemsSource==null)K.ItemsSource=page.kinds;
            K.SelectedItem=K.Items.Cast<Option>().First(v=>v.value==kind);updating=false;
        }
        private void Find(){
            if(Rows.Items.Count==0)return;
            var exact=Rows.Items.Cast<Row>().FirstOrDefault(r=>r.id.ToString()==Q.Text.Trim().TrimStart('#'));
            Rows.SelectedItem=exact??Rows.Items[0];
            Rows.ScrollIntoView(Rows.SelectedItem);
        }
        private void Filter(){
            if(page==null)return;
            updating=true;
            var q=Q.Text.Trim().TrimStart('#');
            var list=page.rows.Where(r=>(Changes.IsChecked!=true||r.changed) && (G.SelectedIndex<=0 || r.group==(string)G.SelectedItem)
                && (r.id.ToString().Contains(q)||r.title.IndexOf(q,StringComparison.CurrentCultureIgnoreCase)>=0)).ToArray();
            Rows.ItemsSource=list;
            Rows.SelectedItem=list.FirstOrDefault(r=>shown!=null && shown.id==r.id);
            if(Rows.SelectedItem!=null)Rows.ScrollIntoView(Rows.SelectedItem);
            L("Count").Text=list.Length+" / "+page.rows.Length;
            updating=false;
        }
        private async void Load(string cmd,string type,int? id){
            if(working)return;
            try{
                EditActions.Feedback(L("Status"),false);working=true;w.IsEnabled=false;L("Status").Text=T("Открываю таблицы…","Opening tables…");
                var values=cmd=="save"?inputs.ToDictionary(p=>p.Key,p=>p.Value()):null;
                var result=await backend(new{cmd=cmd,kind=type,id=id,revision=page==null?null:page.revision,
                    prototype=shown==null?0:shown.prototype,values=values,create=creating,profile=creating?idProfile:null});
                E<TextBox>("RecordPath").Text=result.path;
                if(cmd=="fields"){L("Status").Text=T("В разделе «Моды» импортируйте оба пакета из папки. Параметров ","Import both packages from this folder in Mods. Fields ")+result.total;return;}
                if(cmd=="export"){L("Status").Text=T("Экспорт проверен · ","Verified export · ")+result.total;return;}
                if(cmd=="save" || cmd=="reset")draft.Clear(DraftKey);
                else draft.Flush();
                if(result.rows!=null){
                    bool reset=type!=kind || cmd=="list" || creating;
                    string group=reset?null:G.SelectedItem as string;
                    kind=type;page=result;SyncKind();updating=true;
                    if(reset){Q.Clear();Changes.IsChecked=false;}
                    G.ItemsSource=new[]{T("Все категории","All categories")}.Concat(page.rows.Select(r=>r.group).Distinct()).ToArray();
                    G.SelectedItem=group;if(G.SelectedIndex<0)G.SelectedIndex=0;
                    updating=false;
                }
                Display(result.detail);Filter();
                L("Status").Text=(cmd=="save"?T("Сохранено","Saved"):cmd=="reset"?T("Сброшено","Reset"):T("Записи открыты","Records open"))+
                    T(" · изменений "," · modified ")+page.total;
                if(tableMessage!=null){L("Status").Text=tableMessage;tableMessage=null;}
            }catch(Exception e){
                if(page!=null){SyncKind();Filter();}
                EditActions.Feedback(L("Status"),true);L("Status").Text=e.GetBaseException().Message;
            }finally{working=false;w.IsEnabled=true;}
        }
        private async void Registry(string cmd,bool keep=false){
            if(working || !creating || !page.registry)return;
            int value=0;
            if(cmd!="ids" && !Int32.TryParse(NewId.Text,out value)){L("Status").Text=T("Проверьте ID.","Check ID.");return;}
            try{
                working=true;w.IsEnabled=false;
                L("Status").Text=T("Проверяю ID…","Checking IDs…");
                var reply=await backend(new{cmd=cmd,kind=kind,revision=page.revision,
                    id=cmd=="ids"?(int?)null:value,profile=cmd=="ids"?null:idProfile});
                idProfile=reply.profile;
                E<TextBox>("RecordRegister").Text=reply.summary;
                if(!keep)NewId.Text=reply.next.HasValue?reply.next.ToString():"";
                L("Status").Text=cmd=="reserve"?T("ID занят проектом. Отмена ввода сохраняет резерв.","ID reserved for this project. Cancelling edits keeps the reservation."):
                    cmd=="release"?T("Резерв снят.","Reservation released."):
                    T("ID закрепится при сохранении. Можно занять его заранее.","Saving claims the ID. You can also reserve it now.");
            }catch(Exception e){L("Status").Text=e.GetBaseException().Message;}
            finally{working=false;w.IsEnabled=true;NewId.Focus();NewId.SelectAll();}
        }
        private void Tools(){
            bool active=shown!=null;
            B("Table").IsEnabled=page!=null && !dirty && !creating;
            B("Clone").Content=kind=="story"?T("Создать квест","Create quest"):T("Создать копию","Create copy");
            B("Clone").Visibility=active && shown.next!=0 && !creating?Visibility.Visible:Visibility.Collapsed;
            E<FrameworkElement>("NewRow").Visibility=creating?Visibility.Visible:Visibility.Collapsed;
            E<FrameworkElement>("IdActions").Visibility=page!=null&&page.registry?Visibility.Visible:Visibility.Collapsed;
            E<TextBox>("RecordRegister").Visibility=E<FrameworkElement>("IdActions").Visibility;
            if(!creating){idProfile=null;E<TextBox>("RecordRegister").Clear();}
            B("Reset").Visibility=active && !creating && page.rows.Any(r=>r.id==shown.id && r.changed)?Visibility.Visible:Visibility.Collapsed;
            B("Recover").Visibility=active && !dirty && !creating && File.Exists(Autosave.FileFor(DraftKey))?Visibility.Visible:Visibility.Collapsed;
            B("Cancel").Visibility=dirty||creating?Visibility.Visible:Visibility.Collapsed;
            B("Related").Visibility=active && kind=="shop"?Visibility.Visible:Visibility.Collapsed;
            B("Save").IsEnabled=active && (kind!="story" || creating || shown.id!=41010);
            B("FieldsMod").IsEnabled=B("Export").IsEnabled=page.total>0 && !dirty && !creating;
        }
        private void Changed(){
            if(!dirty){dirty=true;Tools();}
            draft.Schedule(DraftKey,Autosave.Json().Serialize(new Pending{
                revision=page.revision,newId=creating?NewId.Text:null,values=inputs.ToDictionary(p=>p.Key,p=>p.Value())}));
        }
        private void Display(Detail d,Dictionary<string,string> restored=null){
            shown=d;dirty=creating=false;inputs.Clear();
            var fields=E<StackPanel>("RecordFields");fields.Children.Clear();
            E<ScrollViewer>("RecordScroll").ScrollToHome();Tools();
            L("Name").Text=d==null?T("Выберите запись","Select a record"):d.title+"  #"+d.id;
            L("Source").Text=d==null?"":d.group+" · "+d.source+(d.id==d.prototype?"":T(" · прототип #"," · prototype #")+d.prototype);
            L("Hint").Text=T("Экспорт создаёт отдельную папку. Исходные файлы игры сохраняются.","Export writes to a separate folder. Original game files stay intact.");
            if(d==null)return;
            if(kind=="story")L("Hint").Text=T("Задайте заголовок и откройте постановку. Для линейной сцены оставьте оба ответа пустыми.","Enter a title and open the storyboard. Leave both answers blank for a linear scene.");
            if(kind=="ai")L("Hint").Text=T("Первая цифра — ветка ИИ. Сумма весов в группе должна сохраниться.","Leading number identifies the AI branch. Keep each group’s total weight unchanged.");
            foreach(var f in d.fields){
                string key=f.key,value=(restored??d.values)[key];
                var row=new DockPanel{Margin=new Thickness(0,0,6,6)};
                var title=new TextBlock{Text=f.label,TextWrapping=TextWrapping.Wrap,Width=160,VerticalAlignment=VerticalAlignment.Center};
                row.Children.Add(title);
                Control input;
                if(key=="script"){
                    var stage=new Button{Content=T("Открыть постановку…","Open storyboard…")};
                    stage.Click+=async delegate{
                        var result=await Story(value);
                        if(result!=null && result!=value){value=result;Changed();}
                    };
                    inputs[key]=()=>value;input=stage;
                }else if(f.options!=null && f.options.Length>0){
                    var combo=new ComboBox{ItemsSource=f.options,MaxDropDownHeight=330,Height=32,IsTextSearchEnabled=true};
                    combo.SelectedItem=f.options.FirstOrDefault(v=>v.value==value);
                    combo.SelectionChanged+=delegate{Changed();};
                    inputs[key]=()=>combo.SelectedItem==null?"":((Option)combo.SelectedItem).value;input=combo;
                }else{
                    bool multi=key=="description";
                    var text=new TextBox{Text=value,Padding=new Thickness(5,3,5,3),MinHeight=30,
                        Height=multi?72:Double.NaN,TextWrapping=multi?TextWrapping.Wrap:TextWrapping.NoWrap,
                        VerticalScrollBarVisibility=multi?ScrollBarVisibility.Auto:ScrollBarVisibility.Disabled,AcceptsReturn=multi};
                    text.TextChanged+=delegate{Changed();};
                    inputs[key]=()=>text.Text;input=text;
                }
                input.ToolTip=T("Исходное значение · ","Original value · ")+d.original[key]+(f.minimum.HasValue?"   ["+f.minimum+"…"+f.maximum+"]":"");
                AutomationProperties.SetAutomationId(input,"Data_"+key);
                AutomationProperties.SetName(input,f.label);
                row.Children.Add(input);fields.Children.Add(row);
            }
        }
        internal void ShowStory(int id){
            w.Loaded+=delegate{Load("list","story",id);};
            w.ShowDialog();
        }
        internal void Show(CatalogRecord origin){
            string first=origin==null?"item":origin.kind=="enemy"?"ai":origin.quest!=null?"reward":origin.skill!=null?"skill":"item";
            int? id=origin!=null && (origin.item!=null || first!="item")?(int?)origin.id:null;
            w.Loaded+=delegate{Load("list",first,id);};
            w.ShowDialog();
        }
    }
}

#pragma warning disable 0649
using System;
using System.IO;
using System.Linq;
using System.Reflection;
using System.Threading.Tasks;
using System.Windows;
using System.Windows.Automation;
using System.Windows.Controls;
using System.Windows.Markup;
using Microsoft.Win32;

namespace Svs.ModManager {
    internal sealed partial class RecordWindow {
        public class TableChange {
            public int line,number;
            public string title,label,field,before,after;
            public string Row {get{return (EditorText.English?"L":"Стр. ")+line;}}
            public string Code {get{return "#"+number;}}
            public string Name {get{return title;}}
            public string Label {get{return label;}}
            public string Key {get{return field;}}
            static string Short(string value){return value.Length==0?"∅":value.Replace("\r","").Replace("\n"," ↵ ");}
            public string Old {get{return Short(before);}}
            public string New {get{return Short(after);}}
        }

        void OpenTable(){
            if(page==null || dirty || creating || working)return;
            var ids=Rows.Items.Cast<Row>().Where(r=>kind!="story" || r.id!=41010).Select(r=>r.id).ToArray();
            var dialog=new TablePanel(this,ids);
            if(dialog.Show())Load("list",kind,dialog.First);
        }

        sealed class TablePanel {
            readonly RecordWindow owner;
            readonly Window view;
            readonly int[] ids;
            readonly string[] codes={"comma","semicolon","tab"};
            string approval;
            bool waiting;
            public int? First;
            TNode Get<TNode>(string name) where TNode:DependencyObject{return (TNode)view.FindName("Table"+name);}
            Button Btn(string name){return Get<Button>(name);}
            TextBlock Text(string name){return Get<TextBlock>(name);}
            TextBox FileBox {get{return Get<TextBox>("Path");}}
            ComboBox Format {get{return Get<ComboBox>("Format");}}
            ListBox Diff {get{return Get<ListBox>("Diff");}}
            public TablePanel(RecordWindow owner,int[] ids){
                this.owner=owner;this.ids=ids;
                using(var src=Assembly.GetExecutingAssembly().GetManifestResourceStream("TableExchange.xaml"))view=(Window)XamlReader.Load(src);
                view.Owner=owner.w;
                EditorText.Apply(view);
                view.MaxWidth=SystemParameters.WorkArea.Width;view.MaxHeight=SystemParameters.WorkArea.Height;
                view.Title=Text("Title").Text="CSV / TSV   ·   "+owner.K.SelectedItem;
                Text("Scope").Text=T("На выгрузку · ","Rows to export · ")+ids.Length;
                Btn("Back").Content=T("← Назад","← Back");
                Btn("Choose").Content=T("Открыть…","Open…");
                Btn("Write").Content=T("Выгрузить выборку","Export selection");
                Btn("Preview").Content=T("Сравнить","Compare");
                Btn("Apply").Content=T("Применить изменения","Apply changes");
                Format.ItemsSource=new[]{T("CSV · запятая","CSV · comma"),T("CSV · точка с запятой","CSV · semicolon"),T("TSV · табуляция","TSV · tab")};
                Format.SelectedIndex=0;
                AutomationProperties.SetName(Format,T("Формат выгрузки","Export format"));
                AutomationProperties.SetName(FileBox,T("Путь к таблице","Table path"));
                Text("Original").Text=T("Сейчас в проекте","In project");
                Text("Change").Text=T("После импорта","After import");
                Text("Help").Text=T("Для импорта оставьте kind, id и нужные поля. Подпись _title служит для сверки. Разделитель определяется при чтении.",
                    "Keep kind, id and the fields to change. The _title column is read-only. Import detects the delimiter.");
                Btn("Write").IsEnabled=ids.Length>0;
                Btn("Choose").Click+=delegate{
                    var pick=new OpenFileDialog{Filter="CSV / TSV|*.csv;*.tsv",Multiselect=false,CheckFileExists=true};
                    if(pick.ShowDialog(view)==true)FileBox.Text=pick.FileName;
                };
                FileBox.TextChanged+=delegate{Clear();};
                Format.SelectionChanged+=delegate{Clear();};
                Diff.SelectionChanged+=delegate{
                    var row=Diff.SelectedItem as TableChange;
                    Get<TextBox>("Before").Text=row==null?"":row.before;
                    Get<TextBox>("After").Text=row==null?"":row.after;
                    Get<TextBox>("Before").ScrollToHome();Get<TextBox>("After").ScrollToHome();
                };
                Btn("Back").Click+=delegate{view.Close();};
                Btn("Preview").Click+=async delegate{await Request("table-preview");};
                Btn("Apply").Click+=async delegate{await Request("table-apply");};
                Btn("Write").Click+=async delegate{
                    var extension=Format.SelectedIndex==2?".tsv":".csv";
                    if(String.IsNullOrWhiteSpace(FileBox.Text) || File.Exists(FileBox.Text)){
                        var save=new SaveFileDialog{DefaultExt=extension,AddExtension=true,OverwritePrompt=false,
                            Filter=extension.Substring(1).ToUpperInvariant()+"|*"+extension,FileName=owner.kind+extension};
                        if(save.ShowDialog(view)!=true)return;
                        FileBox.Text=save.FileName;
                    }
                    await Request("table-write");
                };
                view.Closing+=delegate(object sender,System.ComponentModel.CancelEventArgs e){e.Cancel=waiting;};
                Clear();
            }
            void Clear(){
                approval=null;Btn("Apply").IsEnabled=false;Diff.ItemsSource=null;
                Btn("Preview").IsEnabled=!String.IsNullOrWhiteSpace(FileBox.Text);
                Text("Summary").Text=T("Сравнение по полям","Field comparison");
                Text("Status").Text=T("Выгрузите выборку в новый файл или откройте готовую таблицу UTF-8. Сравнение не меняет проект.",
                    "Export to a new file or open a UTF-8 table. Comparing leaves the project unchanged.");
            }
            async Task Request(string cmd){
                if(waiting)return;
                bool applied=false;
                try{
                    waiting=true;view.IsEnabled=false;
                    var token=approval;
                    Clear();
                    Text("Status").Text=T("Проверяю строки…","Checking rows…");
                    var reply=await owner.backend(new{cmd=cmd,kind=owner.kind,revision=owner.page.revision,
                        tablePath=FileBox.Text.Trim(),selection=cmd=="table-write"?ids:null,
                        separator=codes[Format.SelectedIndex],approval=token});
                    if(cmd=="table-write"){
                        Text("Status").Text=T("Выгружено записей · ","Exported records · ")+reply.total+
                            T("    Полей · ","    Fields · ")+reply.columns+"    UTF-8";
                    }else if(cmd=="table-preview"){
                        approval=reply.approval;
                        Diff.ItemsSource=reply.diffs;
                        if(Diff.Items.Count>0){
                            Diff.SelectedIndex=0;First=reply.diffs[0].number;
                        }
                        Text("Summary").Text=T("Строк · ","Rows · ")+reply.rowsRead+T("    Изменено записей · ","    Changed records · ")+reply.total+
                            T("    Правок · ","    Edits · ")+reply.diffs.Length+"    "+Format.Items[Array.IndexOf(codes,reply.separator)];
                        Btn("Apply").IsEnabled=!String.IsNullOrEmpty(approval);
                        Text("Status").Text=!String.IsNullOrEmpty(approval)?
                            T("Проверьте значения. Все строки будут сохранены вместе.","Review values. All rows will be saved together."):
                            T("Отличий нет.","No differences.");
                    }else{
                        applied=true;
                        owner.tableMessage=T("Импортировано записей · ","Imported records · ")+reply.total+
                            T("    Правок · ","    Edits · ")+reply.columns;
                    }
                }catch(Exception e){Text("Status").Text=e.GetBaseException().Message;}
                finally{waiting=false;view.IsEnabled=true;}
                if(applied)view.DialogResult=true;
            }
            public bool Show(){return view.ShowDialog()==true;}
        }
        string tableMessage;
    }
}

using System;
using System.IO;
using System.Linq;
using System.Threading.Tasks;
using System.Windows;
using System.Windows.Automation;
using System.Windows.Controls;
using System.Windows.Data;

namespace Svs.ModManager {
    internal sealed partial class ModsPage {
        sealed class PortableRelease {
            public string id {get;set;}
            public string version {get;set;}
            public string sha256 {get;set;}
            public bool enabled {get;set;}
            public int? order {get;set;}
            public int? slot {get;set;}
        }

        sealed class ListMatch {
            public PortableRelease required {get;set;}
            public string status {get;set;}
            public string[] versions {get;set;}
            public string local_hash {get;set;}
            public string local_version {get;set;}
            public bool local_enabled {get;set;}
            public int? local_order {get;set;}
            public int? local_slot {get;set;}
            public bool matches {get;set;}
            public string Id {get{return required.id;}}
            static string Release(string version,bool enabled,int? order,int? slot){
                if(version==null)return M("Нет в профиле","Not in profile");
                return version+"  ·  "+(enabled?"#"+order:M("Отключён","Disabled"))+
                    (slot.HasValue?M("  ·  Место ","  ·  Slot ")+slot:"");
            }
            public string Wanted {get{return Release(required.version,required.enabled,required.order,required.slot);}}
            public string Local {get{return Release(local_version,local_enabled,local_order,local_slot);}}
            public string Availability {
                get{
                    switch(status){
                        case "found":return matches?M("Совпадает","Matches"):M("Есть в библиотеке","In library");
                        case "damaged":return M("Повреждён пакет","Damaged package");
                        case "other":return M("Другая версия","Other version");
                        case "mismatch":return M("Не совпадает SHA-256 или ID","SHA-256 or ID mismatch");
                        default:return M("Нет в библиотеке","Missing from library");
                    }
                }
            }
        }

        sealed class ModListResult {
            public ListMatch[] rows {get;set;}
            public string[] extra {get;set;}
            public string checksum {get;set;}
            public long bytes {get;set;}
            public int count {get;set;}
            public int found {get;set;}
            public int needed {get;set;}
            public int matched {get;set;}
            public bool equal {get;set;}
        }

        void ShowModList(Window owner,string profile,string[] names,string selectedName){
            const string filter="Planeptune Studio|*.svslist.json";
            var pane=new DockPanel{Margin=new Thickness(18)};
            var dialog=new Window{Owner=owner,Content=pane,Title=M("Обмен списками модов","Share mod lists"),
                Width=Math.Min(1020,SystemParameters.WorkArea.Width),Height=Math.Min(675,SystemParameters.WorkArea.Height),
                MinWidth=680,MinHeight=515,WindowStartupLocation=WindowStartupLocation.CenterOwner};
            AutomationProperties.SetAutomationId(dialog,"ModListWindow");
            dialog.SetResourceReference(Control.BackgroundProperty,"MenuPaper");
            dialog.SetResourceReference(Control.ForegroundProperty,"Ink");
            var header=new StackPanel();
            var footer=new StackPanel();
            DockPanel.SetDock(header,Dock.Top);DockPanel.SetDock(footer,Dock.Bottom);
            pane.Children.Add(header);pane.Children.Add(footer);
            Func<string,string,Button> button=(id,label)=>{
                var b=new Button{Content=label,Padding=new Thickness(11,5,11,5),Margin=new Thickness(6,0,0,0)};
                b.SetResourceReference(FrameworkElement.StyleProperty,"MenuButton");
                AutomationProperties.SetAutomationId(b,"List"+id);
                return b;
            };
            header.Children.Add(new TextBlock{Text=M("Сверка с профилем · ","Compare with profile · ")+profile,
                FontSize=21,FontWeight=FontWeights.SemiBold,TextTrimming=TextTrimming.CharacterEllipsis});
            header.Children.Add(new TextBlock{TextWrapping=TextWrapping.Wrap,Margin=new Thickness(0,4,0,12),
                Text=M("В список входят ID, версии, SHA-256, порядок и состояние модов. Ресурсы, настройки и личные пути остаются на вашем ПК. Сверка не меняет профиль.",
                       "The list includes IDs, versions, SHA-256, load order and enabled states. Assets, settings and personal paths stay on your PC. Checking a list does not change the profile.")});
            var source=new ComboBox{ItemsSource=names,SelectedItem=selectedName,MaxDropDownHeight=280};
            AutomationProperties.SetAutomationId(source,"ListSource");
            AutomationProperties.SetName(source,M("Снимок","Snapshot"));
            var export=button("Export",M("Сохранить список…","Save list…"));
            var from=new DockPanel{Margin=new Thickness(0,0,0,8)};
            DockPanel.SetDock(export,Dock.Right);from.Children.Add(export);
            from.Children.Add(new TextBlock{Text=M("Снимок","Snapshot"),VerticalAlignment=VerticalAlignment.Center,Margin=new Thickness(0,0,10,0)});
            source.IsEnabled=export.IsEnabled=names.Length!=0;
            from.Children.Add(source);header.Children.Add(from);
            var path=new TextBox{VerticalContentAlignment=VerticalAlignment.Center,Padding=new Thickness(6,3,6,3)};
            AutomationProperties.SetAutomationId(path,"ListPath");
            AutomationProperties.SetName(path,M("Файл .svslist.json","List file .svslist.json"));
            var choose=button("Browse",M("Открыть…","Open…"));
            var check=button("Check",M("Сверить","Check list"));check.IsEnabled=false;
            var input=new DockPanel();
            DockPanel.SetDock(check,Dock.Right);DockPanel.SetDock(choose,Dock.Right);
            input.Children.Add(check);input.Children.Add(choose);input.Children.Add(path);header.Children.Add(input);
            var summary=new TextBlock{TextWrapping=TextWrapping.Wrap,VerticalAlignment=VerticalAlignment.Center,FontWeight=FontWeights.SemiBold};
            AutomationProperties.SetAutomationId(summary,"ListSummary");
            var missing=new CheckBox{Content=M("Только недостающие","Only missing"),VerticalAlignment=VerticalAlignment.Center,Margin=new Thickness(10,0,0,0)};
            AutomationProperties.SetAutomationId(missing,"ListMissing");
            var head=new DockPanel{Margin=new Thickness(0,12,0,10)};
            DockPanel.SetDock(missing,Dock.Right);head.Children.Add(missing);head.Children.Add(summary);header.Children.Add(head);
            var details=new TextBox{IsReadOnly=true,TextWrapping=TextWrapping.Wrap,Height=94,Padding=new Thickness(6),
                VerticalScrollBarVisibility=ScrollBarVisibility.Auto,Margin=new Thickness(0,9,0,8)};
            AutomationProperties.SetAutomationId(details,"ListDetails");
            footer.Children.Add(details);
            var back=button("Back",M("Назад","Back"));back.IsCancel=true;back.Margin=new Thickness(0,0,10,0);
            var status=new TextBlock{TextWrapping=TextWrapping.Wrap,VerticalAlignment=VerticalAlignment.Center,MaxHeight=66};
            AutomationProperties.SetAutomationId(status,"ListStatus");
            var commands=new DockPanel();commands.Children.Add(back);commands.Children.Add(status);footer.Children.Add(commands);
            var grid=new DataGrid{AutoGenerateColumns=false,IsReadOnly=true,CanUserAddRows=false,SelectionMode=DataGridSelectionMode.Single,
                HeadersVisibility=DataGridHeadersVisibility.Column,GridLinesVisibility=DataGridGridLinesVisibility.Horizontal,EnableRowVirtualization=true};
            AutomationProperties.SetAutomationId(grid,"ListRows");pane.Children.Add(grid);
            Action<string,string,double> column=(id,caption,width)=>{
                var style=new Style(typeof(TextBlock));
                style.Setters.Add(new Setter(TextBlock.TextWrappingProperty,TextWrapping.Wrap));
                style.Setters.Add(new Setter(FrameworkElement.MarginProperty,new Thickness(6,6,5,6)));
                grid.Columns.Add(new DataGridTextColumn{Header=caption,Binding=new Binding(id),ElementStyle=style,
                    Width=new DataGridLength(width,DataGridLengthUnitType.Star)});
            };
            column("Id","ID",1.14);column("Wanted",M("В списке","Requested"),1);
            column("Availability",M("Сверка по SHA-256","SHA-256 check"),1);column("Local",M("В профиле","In profile"),1);
            bool running=false;
            ModListResult review=null;
            Action describe=()=>{
                var row=grid.SelectedItem as ListMatch;
                details.Text=row==null?"":row.Id+"   ·   "+row.Availability+"\n"+
                    M("В списке     ","Requested     ")+row.required.sha256+"\n"+
                    M("В профиле   ","In profile       ")+(row.local_hash??"—")+"\n"+
                    M("Версии в библиотеке   ","Library versions   ")+(row.versions.Length==0?"—":String.Join(", ",row.versions));
                if(review!=null && review.extra.Length>0)details.Text+="\n"+M("Только в профиле   ","Only in profile   ")+String.Join(", ",review.extra);
            };
            Action draw=()=>{
                if(review==null)return;
                grid.ItemsSource=review.rows.Where(r=>missing.IsChecked!=true || r.status!="found").ToArray();
                if(grid.Items.Count>0)grid.SelectedIndex=0;
                describe();
            };
            Action reset=()=>{
                review=null;grid.ItemsSource=null;details.Clear();missing.IsChecked=false;missing.IsEnabled=false;
                summary.Text=names.Length==0?M("Откройте список. Для экспорта сначала создайте снимок.","Open a list. Create a snapshot first to export."):
                    M("Выберите снимок для сохранения или откройте готовый список.","Select a snapshot to save or open an existing list.");
                status.Text=M("Формат файла   ·   .svslist.json","File type   ·   .svslist.json");
                check.IsEnabled=!String.IsNullOrWhiteSpace(path.Text);
            };
            grid.SelectionChanged+=delegate{describe();};missing.Click+=delegate{draw();};
            path.TextChanged+=delegate{reset();path.ToolTip=path.Text;};
            source.SelectionChanged+=delegate{reset();};
            Func<bool,Task> run=async save=>{
                if(running)return;
                reset();running=true;pane.IsEnabled=false;summary.Text=L("LibraryWorking");
                string saved="";
                try{
                    string file=path.Text.Trim().Trim('"');
                    if(save){
                        var receipt=await ModLibrary.Request<ModListResult>(paths.Cli,store,"mod-list",profile,"export",(string)source.SelectedItem,"--output",file);
                        saved=M("Список сохранён · ","List saved · ")+ModDisplay.Size(receipt.bytes)+"    ";
                    }
                    review=await ModLibrary.Request<ModListResult>(paths.Cli,store,"mod-list",profile,"check",file);
                    summary.Text=M("Найдено ","Found ")+review.found+" / "+review.count+
                        M("    ·    Не хватает ","    ·    Missing ")+review.needed+
                        M("    ·    Совпадает с профилем ","    ·    Matching profile ")+review.matched+
                        M("    ·    Только в профиле ","    ·    Only in profile ")+review.extra.Length;
                    missing.IsEnabled=review.needed!=0;
                    status.Text=saved+(review.equal?M("Состав и порядок совпадают.","Mods and order match."):
                        review.needed==0?M("Все версии доступны. Состав или порядок отличается.","All versions are available. Profile membership or order differs."):
                        M("Выберите строку, чтобы сверить версию и SHA-256.","Select a row to compare versions and SHA-256."));
                    draw();
                }catch(Exception e){
                    reset();status.Text=saved+e.GetBaseException().Message;
                }finally{status.ToolTip=status.Text;pane.IsEnabled=true;running=false;}
            };
            choose.Click+=async delegate{
                var picker=new Microsoft.Win32.OpenFileDialog{Filter=filter};
                if(picker.ShowDialog(dialog)==true){path.Text=picker.FileName;await run(false);}
            };
            check.Click+=async delegate{await run(false);};
            export.Click+=async delegate{
                if(String.IsNullOrWhiteSpace(path.Text) || File.Exists(path.Text.Trim().Trim('"'))){
                    var picker=new Microsoft.Win32.SaveFileDialog{Filter=filter,DefaultExt=".svslist.json",FileName="mods.svslist.json",OverwritePrompt=false};
                    if(picker.ShowDialog(dialog)!=true)return;
                    path.Text=picker.FileName;
                }
                await run(true);
            };
            dialog.Closing+=delegate(object s,System.ComponentModel.CancelEventArgs e){if(running)e.Cancel=true;};
            reset();dialog.ShowDialog();
        }
    }
}

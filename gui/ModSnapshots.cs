using System;
using System.Collections.Generic;
using System.Linq;
using System.Windows;
using System.Windows.Controls;
using System.Windows.Data;
using System.Windows.Automation;
using System.Threading.Tasks;

namespace Svs.ModManager {
    internal sealed partial class ModsPage {
        sealed class PinnedRelease {
            public string version {get;set;}
            public string sha256 {get;set;}
            public bool enabled {get;set;}
            public Dictionary<string,string> settings {get;set;}
        }
        sealed class ProfileState {
            public Dictionary<string,PinnedRelease> releases {get;set;}
            public string[] slots {get;set;}
            public string[] order {get;set;}
            public Dictionary<string,string> choices {get;set;}
            public Dictionary<string,int?> parameters {get;set;}
            public Dictionary<string,Dictionary<string,object>> options {get;set;}
            public int unresolved {get;set;}

            internal Dictionary<string,string> Lines(){
                var result=new Dictionary<string,string>(StringComparer.Ordinal);
                result[M("Нерешённые конфликты","Unresolved conflicts")]=unresolved.ToString();
                result[M("Порядок","Priority")]=slots==null?M("Автоматически","Automatic"):M("Вручную","Manual");
                foreach(var pair in releases){
                    var id=pair.Key;
                    var release=pair.Value;
                    int slot=slots==null?-1:Array.IndexOf(slots,id);
                    string prefix=release.enabled?"#"+(1+Array.IndexOf(order,id)):M("Отключён","Disabled");
                    result[id]=prefix+"   ·   "+release.version+(slot<0?"":M("   ·   Место ","   ·   Slot ")+(slot+1));
                    result[id+"   ·   SHA-256"]=release.sha256;
                    if(options!=null && options.ContainsKey(release.sha256))
                        foreach(var entry in options[release.sha256])
                            result[id+"   ·   "+entry.Key]=entry.Value.ToString();
                    foreach(var setting in release.settings)
                        result[id+"   ·   "+setting.Key]=setting.Value;
                }
                foreach(var field in parameters)
                    result[M("Параметр   ·   ","Parameter   ·   ")+field.Key]=field.Value.HasValue?field.Value.ToString():M("Нет решения","Unresolved");
                foreach(var choice in choices){
                    var match=releases.FirstOrDefault(r=>r.Value.sha256==choice.Value);
                    result[M("Выбор   ·   ","Choice   ·   ")+choice.Key]=(match.Key??"")+"   "+choice.Value;
                }
                return result;
            }
        }
        sealed class HistoryResult {
            public string[] names {get;set;}
            public string restore {get;set;}
            public string delete {get;set;}
            public ProfileState before {get;set;}
            public ProfileState after {get;set;}
            public bool equal {get;set;}
            public long bytes {get;set;}
        }
        sealed class Difference {
            public string Key {get;set;}
            public string Left {get;set;}
            public string Right {get;set;}
        }
        void InitSnapshots(){
            UI<Button>("Snapshots").Content=M("Снимки…","Snapshots…");
            On("Snapshots",delegate{
                if(!busy && data!=null)ShowSnapshots(data.profile);
            });
        }
        void ShowSnapshots(string profile){
            var pane=new DockPanel{Margin=new Thickness(18)};
            var title=M("Снимки профиля","Profile snapshots");
            var dialog=new Window{Owner=window,Content=pane,Title=title+" · "+profile,
                Width=Math.Min(970,SystemParameters.WorkArea.Width),Height=Math.Min(665,SystemParameters.WorkArea.Height),
                MinWidth=660,MinHeight=450,WindowStartupLocation=WindowStartupLocation.CenterOwner};
            dialog.SetResourceReference(Control.BackgroundProperty,"MenuPaper");
            dialog.SetResourceReference(Control.ForegroundProperty,"Ink");
            var header=new StackPanel();
            var footer=new StackPanel();
            DockPanel.SetDock(header,Dock.Top);DockPanel.SetDock(footer,Dock.Bottom);
            pane.Children.Add(header);pane.Children.Add(footer);
            var heading=new TextBlock{Text=profile,FontSize=21,FontWeight=FontWeights.SemiBold,TextTrimming=TextTrimming.CharacterEllipsis};
            var top=new DockPanel();
            header.Children.Add(top);
            header.Children.Add(new TextBlock{TextWrapping=TextWrapping.Wrap,Margin=new Thickness(0,4,0,10),
                Text=M("Снимок сохраняет версии, порядок, отключённые моды, параметры и решения конфликтов. Пакеты остаются в библиотеке до удаления снимка.",
                       "Snapshots keep versions, order, disabled mods, parameters and conflict choices. Referenced packages are protected from cleanup.")});
            Func<string,string,Button> button=(id,label)=>{
                var b=new Button{Content=label,Margin=new Thickness(6,0,0,0),Padding=new Thickness(12,5,12,5)};
                b.SetResourceReference(FrameworkElement.StyleProperty,"MenuButton");
                AutomationProperties.SetAutomationId(b,"Snap"+id);return b;
            };
            var save=button("Save",M("Сохранить текущий профиль","Save current profile"));
            var exchange=button("Exchange",M("Обмен списками…","Share mod lists…"));
            DockPanel.SetDock(exchange,Dock.Right);
            top.Children.Add(exchange);top.Children.Add(heading);
            var name=new TextBox{MaxLength=80,VerticalContentAlignment=VerticalAlignment.Center,Padding=new Thickness(6,3,6,3)};
            AutomationProperties.SetAutomationId(name,"SnapName");
            AutomationProperties.SetName(name,M("Имя снимка","Snapshot name"));
            var make=new DockPanel{Margin=new Thickness(0,0,0,12)};
            DockPanel.SetDock(save,Dock.Right);make.Children.Add(save);
            make.Children.Add(new TextBlock{Text=M("Имя снимка","Snapshot name"),Margin=new Thickness(0,0,8,0),VerticalAlignment=VerticalAlignment.Center});
            make.Children.Add(name);header.Children.Add(make);
            var left=new ComboBox{MinWidth=135,MaxDropDownHeight=280};
            var right=new ComboBox{MinWidth=135,MaxDropDownHeight=280};
            AutomationProperties.SetAutomationId(left,"SnapLeft");AutomationProperties.SetAutomationId(right,"SnapRight");
            var compare=button("Compare",M("Сравнить","Compare"));
            var selectors=new DockPanel();
            DockPanel.SetDock(compare,Dock.Right);selectors.Children.Add(compare);
            var pair=new System.Windows.Controls.Primitives.UniformGrid{Columns=2};
            left.Margin=new Thickness(0,0,6,0);
            pair.Children.Add(left);pair.Children.Add(right);selectors.Children.Add(pair);header.Children.Add(selectors);
            var all=new CheckBox{Content=M("Показать и совпадающие строки","Include unchanged rows"),Margin=new Thickness(0,10,0,10)};
            AutomationProperties.SetAutomationId(all,"SnapAll");header.Children.Add(all);
            var status=new TextBlock{TextWrapping=TextWrapping.Wrap,Margin=new Thickness(0,10,0,10),MaxHeight=70};
            AutomationProperties.SetAutomationId(status,"SnapStatus");footer.Children.Add(status);
            var commands=new DockPanel();
            var back=button("Back",M("Назад","Back"));back.IsCancel=true;back.HorizontalAlignment=HorizontalAlignment.Left;
            var restore=button("Restore",M("Восстановить профиль","Restore profile"));
            var remove=button("Delete",M("Удалить снимок","Delete snapshot"));
            DockPanel.SetDock(restore,Dock.Right);DockPanel.SetDock(remove,Dock.Right);
            commands.Children.Add(restore);commands.Children.Add(remove);commands.Children.Add(back);footer.Children.Add(commands);
            var grid=new DataGrid{AutoGenerateColumns=false,IsReadOnly=true,CanUserAddRows=false,CanUserReorderColumns=false,
                HeadersVisibility=DataGridHeadersVisibility.Column,GridLinesVisibility=DataGridGridLinesVisibility.Horizontal,
                SelectionUnit=DataGridSelectionUnit.Cell,EnableRowVirtualization=true};
            AutomationProperties.SetAutomationId(grid,"SnapRows");pane.Children.Add(grid);
            foreach(string k in new[]{"Key","Left","Right"}){
                var style=new Style(typeof(TextBlock));
                style.Setters.Add(new Setter(TextBlock.TextWrappingProperty,TextWrapping.Wrap));
                style.Setters.Add(new Setter(FrameworkElement.MarginProperty,new Thickness(6,5,6,5)));
                grid.Columns.Add(new DataGridTextColumn{Binding=new Binding(k),ElementStyle=style,
                    Width=new DataGridLength(k=="Key"?1.2:1,DataGridLengthUnitType.Star)});
            }
            grid.Columns[0].Header=M("Мод или параметр","Mod or parameter");
            string current=M("Текущий профиль","Current profile");
            bool running=false,changed=false;
            HistoryResult review=null;
            Action reset=()=>{
                review=null;restore.IsEnabled=remove.IsEnabled=false;grid.ItemsSource=null;
                grid.Columns[1].Header=left.SelectedItem;grid.Columns[2].Header=right.SelectedItem;
                compare.IsEnabled=left.SelectedIndex>=0 && right.SelectedIndex>=0;
                status.Text=compare.IsEnabled?M("Нажмите «Сравнить», чтобы проверить изменения.","Select Compare to review changes."):
                    M("Введите имя и сохраните первый снимок.","Enter a name to save your first snapshot.");
            };
            Action draw=()=>{
                if(review==null)return;
                var a=review.before.Lines();var b=review.after.Lines();
                var lines=a.Keys.Union(b.Keys,StringComparer.Ordinal).Select(k=>new Difference{
                    Key=k,Left=a.ContainsKey(k)?a[k]:"—",Right=b.ContainsKey(k)?b[k]:"—"}).ToList();
                int count=lines.Count(r=>r.Left!=r.Right);
                grid.ItemsSource=lines.Where(r=>all.IsChecked==true || review.equal || r.Left!=r.Right).ToList();
                status.Text=(review.equal?M("Состав совпадает.","Profiles match."):M("Изменено строк · ","Changed rows · ")+count)+
                    (left.SelectedIndex!=0?M("   Для восстановления выберите слева текущий профиль.","   To restore, select the current profile on the left."):
                    M("   Восстановление изменит только профиль в библиотеке.","   Restoring changes only the library profile."));
            };
            Func<string[],Task<HistoryResult>> run=async args=>{
                running=true;pane.IsEnabled=false;status.Text=L("LibraryWorking");
                try{return await ModLibrary.Request<HistoryResult>(paths.Cli,store,"snapshot",profile,args);}
                catch(Exception e){reset();status.Text=e.GetBaseException().Message;return null;}
                finally{pane.IsEnabled=true;running=false;}
            };
            Func<string,Task> refresh=async selectedName=>{
                reset();
                var result=await run(new[]{"list"});if(result==null)return;
                left.ItemsSource=new[]{current}.Concat(result.names).ToArray();left.SelectedIndex=0;
                right.ItemsSource=result.names;
                if(selectedName!=null)right.SelectedItem=selectedName;
                if(right.SelectedIndex<0 && result.names.Length>0)right.SelectedIndex=result.names.Length-1;
                name.Text=DateTime.Now.ToString("yyyy-MM-dd HH.mm.ss");
                reset();
            };
            left.SelectionChanged+=delegate{reset();};right.SelectionChanged+=delegate{reset();};
            exchange.Click+=delegate{
                ShowModList(dialog,profile,right.Items.Cast<string>().ToArray(),right.SelectedItem as string);
            };
            all.Click+=delegate{draw();};
            name.TextChanged+=delegate{save.IsEnabled=!String.IsNullOrWhiteSpace(name.Text);};
            save.Click+=async delegate{
                string key=name.Text.Trim();
                var saved=await run(new[]{"save",key});if(saved==null)return;
                await refresh(key);
                status.Text=M("Снимок сохранён · ","Snapshot saved · ")+key+"   ·   "+ModDisplay.Size(saved.bytes);
            };
            compare.Click+=async delegate{
                reset();
                string key=(string)right.SelectedItem;
                review=await run(left.SelectedIndex==0?new[]{"diff",key}:new[]{"diff",(string)left.SelectedItem,key});
                if(review==null)return;
                restore.IsEnabled=!review.equal && review.restore!=null;
                remove.IsEnabled=review.delete!=null;draw();
            };
            restore.Click+=async delegate{
                if(review==null || review.restore==null)return;
                string key=(string)right.SelectedItem;
                if(MessageBox.Show(dialog,M("Заменить текущий состав профиля снимком «","Replace the current profile with “")+key+
                    M("»? Несохранённые изменения профиля будут потеряны. Игра и сохранения останутся без изменений.",
                      "”? Unsaved profile changes will be lost. Game files and saves will stay unchanged."),
                    title,MessageBoxButton.YesNo,MessageBoxImage.Question,MessageBoxResult.No)!=MessageBoxResult.Yes)return;
                if(await run(new[]{"restore",key,"--expect",review.restore})==null)return;
                changed=true;reset();
                status.Text=M("Профиль восстановлен · ","Profile restored · ")+key;
            };
            remove.Click+=async delegate{
                string key=(string)right.SelectedItem;
                if(review==null || review.delete==null || MessageBox.Show(dialog,
                    M("Удалить только снимок «","Delete snapshot “")+key+M("»?","”?"),title,
                    MessageBoxButton.YesNo,MessageBoxImage.Question,MessageBoxResult.No)!=MessageBoxResult.Yes)return;
                if(await run(new[]{"delete",key,"--expect",review.delete})!=null)await refresh(null);
            };
            dialog.Closing+=delegate(object s,System.ComponentModel.CancelEventArgs e){if(running)e.Cancel=true;};
            dialog.Loaded+=async delegate{await refresh(null);};
            dialog.ShowDialog();
            if(changed)LoadAfterCollection();
        }
    }
}

using System;
using System.IO;
using System.Linq;
using System.Globalization;
using System.Windows;
using System.Windows.Controls;
using System.Windows.Data;
using System.Windows.Input;
using System.Threading.Tasks;
using System.Windows.Automation;
using Microsoft.Win32;

namespace Svs.ModManager {
    internal sealed partial class ScriptEditor {
        LuaProfile localProfile=new LuaProfile();
        string profileId,profileEvent;
        Window profileWindow;
        Action profileChanged;
        void TrackProfile(long micros,long bytes){
            localProfile.Add(String.IsNullOrWhiteSpace(profileId)?"local.preview":profileId,profileEvent,micros,bytes);
            if(profileChanged!=null)profileChanged();
        }
        static void ProfileColumn(DataGrid grid,string property,string title,double width,string format=null){
            grid.Columns.Add(new DataGridTextColumn{Header=title,Binding=new Binding(property){StringFormat=format},
                SortMemberPath=property,MinWidth=width<0?120:width,Width=width<0?
                new DataGridLength(-width,DataGridLengthUnitType.Star):new DataGridLength(width)});
        }
        void ShowProfile(){
            if(profileWindow!=null){profileWindow.Activate();return;}
            var win=new Window{Owner=window,Title=L("Профилировщик Lua","Lua profiler"),Width=Math.Min(1100,SystemParameters.WorkArea.Width),
                Height=Math.Min(590,SystemParameters.WorkArea.Height),MinWidth=680,MinHeight=370,WindowStartupLocation=WindowStartupLocation.CenterOwner,
                ShowInTaskbar=false};
            profileWindow=win;
            win.SetResourceReference(Window.BackgroundProperty,"MenuPaper");
            win.SetResourceReference(Window.ForegroundProperty,"Ink");
            var pane=new DockPanel{Margin=new Thickness(16)};
            pane.SetResourceReference(Panel.BackgroundProperty,"MenuPaper");
            pane.Language=System.Windows.Markup.XmlLanguage.GetLanguage(L("ru-RU","en-US"));
            win.Content=pane;
            var tools=new WrapPanel{Margin=new Thickness(0,0,0,10)};
            DockPanel.SetDock(tools,Dock.Top);pane.Children.Add(tools);
            Func<string,string,Button> button=delegate(string key,string caption){
                var b=new Button{Content=caption,Name=key,Padding=new Thickness(11,5,11,5),Margin=new Thickness(0,0,6,5)};
                AutomationProperties.SetAutomationId(b,key);
                tools.Children.Add(b);return b;
            };
            var back=button("ProfileBack",L("← Назад","← Back"));
            var local=button("ProfileLocal",L("Локальные вызовы","Local calls"));
            var load=button("ProfileOpen",L("Открыть журнал…","Open log…"));
            var reload=button("ProfileReload",L("Обновить","Refresh"));
            var reset=button("ProfileReset",L("Очистить замеры","Clear samples"));
            var search=new TextBox{Width=195,MinHeight=30,Margin=new Thickness(0,0,0,5),VerticalContentAlignment=VerticalAlignment.Center};
            var label=new TextBlock{Text=L("Мод или событие","Mod or event"),VerticalAlignment=VerticalAlignment.Center,Margin=new Thickness(8,0,8,5)};
            AutomationProperties.SetName(search,label.Text);AutomationProperties.SetAutomationId(search,"ProfileFilter");
            tools.Children.Add(label);tools.Children.Add(search);
            var status=new TextBlock{FontSize=14,FontWeight=FontWeights.SemiBold,TextWrapping=TextWrapping.Wrap,Margin=new Thickness(0,0,0,4)};
            DockPanel.SetDock(status,Dock.Top);pane.Children.Add(status);
            var summary=new TextBlock{TextWrapping=TextWrapping.Wrap,Margin=new Thickness(0,0,0,12)};
            DockPanel.SetDock(summary,Dock.Top);pane.Children.Add(summary);
            var notes=new TextBlock{TextWrapping=TextWrapping.Wrap,Margin=new Thickness(0,10,0,0),
                Text=L("Время включает подготовку Lua и вызов обработчика. Память измерена в конце вызова. Максимум — наибольшая из этих выборок. Учитываются успешные вызовы.",
                "Time includes Lua setup and handler execution. Memory is measured at the end of each call. Max is the largest of those samples. Only successful calls are counted.")};
            notes.SetResourceReference(TextBlock.ForegroundProperty,"Muted");
            DockPanel.SetDock(notes,Dock.Bottom);pane.Children.Add(notes);
            var table=new DataGrid{AutoGenerateColumns=false,IsReadOnly=true,CanUserAddRows=false,CanUserDeleteRows=false,
                HeadersVisibility=DataGridHeadersVisibility.Column,GridLinesVisibility=DataGridGridLinesVisibility.Horizontal,
                EnableRowVirtualization=true,RowHeight=31,ColumnHeaderHeight=34,CanUserSortColumns=true,
                ClipboardCopyMode=DataGridClipboardCopyMode.IncludeHeader};
            AutomationProperties.SetAutomationId(table,"ProfileTable");
            pane.Children.Add(table);
            ProfileColumn(table,"Mod",L("Мод","Mod"),-1.6);
            ProfileColumn(table,"Event",L("Событие","Event"),-1.2);
            ProfileColumn(table,"Calls",L("Вызовы","Calls"),86);
            ProfileColumn(table,"Average",L("Среднее, мкс","Mean, µs"),112,"N1");
            ProfileColumn(table,"Max",L("Макс., мкс","Max, µs"),96,"N0");
            ProfileColumn(table,"TotalMs",L("Сумма, мс","Total, ms"),96,"N3");
            ProfileColumn(table,"MeanKiB",L("Среднее, КиБ","Mean, KiB"),115,"N1");
            ProfileColumn(table,"MaxKiB",L("Макс., КиБ","Max, KiB"),105,"N1");
            string file=null;
            LuaProfile imported=null;
            Action refresh=delegate{
                var stats=imported??localProfile;
                var rows=stats.Rows(search.Text.Trim());table.ItemsSource=rows;
                status.Text=(file==null?L("Редактор · текущий сеанс","Editor · current session"):Path.GetFileName(file))+
                    L("    Вызовов  ","    Calls  ")+rows.Sum(r=>r.Calls)+L("    Групп  ","    Groups  ")+rows.Length+
                    (stats.Skipped>0?L("    Пропущено  ","    Skipped  ")+stats.Skipped:"");
                status.ToolTip=file;
                reset.IsEnabled=file==null;
                reload.IsEnabled=file!=null;
                if(rows.Length==0){
                    summary.Text=search.Text.Trim().Length!=0?L("Совпадений нет","No matches"):
                        file==null?L("Запустите скрипт локально или откройте BepInEx.log либо LogOutput.log.","Run a local script or open BepInEx.log or LogOutput.log."):
                        L("В журнале нет завершённых вызовов Lua.","No completed Lua calls in this log.");
                    return;
                }
                var slow=rows[0];var total=rows.OrderByDescending(r=>r.Time).First();
                var culture=CultureInfo.GetCultureInfo(L("ru-RU","en-US"));
                summary.Text=L("Самый медленный вызов в среднем   ","Slowest mean   ")+slow.Mod+" · "+slow.Event+"  "+slow.Average.ToString("N1",culture)+L(" мкс"," µs")+
                    L("      Больше всего времени   ","      Most time   ")+total.Mod+" · "+total.Event+"  "+total.TotalMs.ToString("N3",culture)+L(" мс"," ms");
            };
            int request=0;
            Func<string,Task> open=async delegate(string path){
                int current=++request;
                status.Text=L("Чтение журнала…","Reading log…");
                try{
                    var data=await Task.Run(()=>LuaProfile.Read(path));
                    if(current!=request)return;
                    file=path;imported=data;refresh();
                }catch(Exception e){if(current==request){refresh();summary.Text=e.Message;}}
            };
            back.Click+=delegate{win.Close();};
            win.PreviewKeyDown+=delegate(object sender,KeyEventArgs e){if(e.Key==Key.Escape){e.Handled=true;win.Close();}};
            local.Click+=delegate{request++;file=null;imported=null;refresh();};
            reset.Click+=delegate{localProfile=new LuaProfile();refresh();};
            search.TextChanged+=delegate{refresh();};
            reload.Click+=async delegate{if(file!=null)await open(file);};
            load.Click+=async delegate{
                var picker=new OpenFileDialog{Filter=L("Журналы Lua","Lua logs")+"|*.log;*.txt|"+L("Все файлы","All files")+"|*.*"};
                if(picker.ShowDialog(win)==true)await open(picker.FileName);
            };
            win.AllowDrop=true;
            win.Drop+=async delegate(object sender,DragEventArgs e){
                var files=e.Data.GetData(DataFormats.FileDrop) as string[];
                if(files!=null && files.Length==1 && File.Exists(files[0])){
                    e.Handled=true;
                    await open(files[0]);
                }
            };
            profileChanged=delegate{if(imported==null)refresh();};
            win.Closed+=delegate{request++;profileWindow=null;profileChanged=null;};
            refresh();win.Show();
        }
    }
}

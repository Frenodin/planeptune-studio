using System;
using System.IO;
using System.Linq;
using System.Windows;
using System.Windows.Automation;
using System.Windows.Controls;

namespace Svs.ModManager {
    internal sealed partial class ModLibrary {
        sealed class RollbackFile {
            public string sha256 {get;set;}
            public long size {get;set;}
        }
        sealed class RollbackChange {
            public string path {get;set;}
            public string kind {get;set;}
            public RollbackFile installed {get;set;}
            public RollbackFile current {get;set;}
            public RollbackFile before {get;set;}
        }
        sealed class RollbackReview {
            public string token {get;set;}
            public string archive {get;set;}
            public RollbackChange[] changes {get;set;}
        }

        static string RollbackText(string ru,string en){return EditorText.English?en:ru;}
        static string DescribeVersion(RollbackFile f) {
            return f==null ? RollbackText("файла нет","absent") :
                f.size.ToString("N0")+RollbackText(" байт"," bytes")+"    ·    "+f.sha256;
        }

        string ChooseRollback(RollbackReview report,string profile) {
            Func<string,string,string> tr=RollbackText;
            var panel=new DockPanel{Margin=new Thickness(18)};
            var dialog=new Window {
                Owner=window,Content=panel,WindowStartupLocation=WindowStartupLocation.CenterOwner,
                Width=Math.Min(990,SystemParameters.WorkArea.Width),Height=Math.Min(690,SystemParameters.WorkArea.Height),
                MinWidth=680,MinHeight=450,Title=tr("Проверка отката","Rollback review")+" · "+profile
            };
            AutomationProperties.SetAutomationId(dialog,"RollbackReview");
            dialog.SetResourceReference(Control.BackgroundProperty,"MenuPaper");
            dialog.SetResourceReference(Control.ForegroundProperty,"Ink");
            var header=new StackPanel();
            DockPanel.SetDock(header,Dock.Top);panel.Children.Add(header);
            header.Children.Add(new TextBlock{Text=tr("Изменения после установки","Changes since installation")+"  ·  "+report.changes.Length,
                FontSize=21,FontWeight=FontWeights.SemiBold});
            header.Children.Add(new TextBlock{Text=tr(
                "Выберите действие для каждого файла. Если оставить текущую версию, она останется на стенде после отката. Остальные файлы профиля будут сняты по обычным правилам.",
                "Choose what to do with each file. Kept versions stay on the test client after rollback. Other profile files follow normal rollback rules."),
                TextWrapping=TextWrapping.Wrap,Margin=new Thickness(0,6,0,12)});
            var footer=new StackPanel{Margin=new Thickness(0,8,0,0)};
            DockPanel.SetDock(footer,Dock.Bottom);panel.Children.Add(footer);
            footer.Children.Add(new TextBlock{Text=tr("Копии сохранены рядом с отчётом. Имя каждой копии — SHA-256 с расширением .bin.",
                "Copies are next to the report. Each filename is its SHA-256 followed by .bin."),TextWrapping=TextWrapping.Wrap});
            string archive=report.archive;
            if(archive.StartsWith(@"\\?\UNC\"))archive=@"\\"+archive.Substring(8);
            else if(archive.StartsWith(@"\\?\"))archive=archive.Substring(4);
            var file=new TextBox{IsReadOnly=true,Text=archive,ToolTip=archive,Padding=new Thickness(6,3,6,3),Margin=new Thickness(0,5,0,12)};
            AutomationProperties.SetAutomationId(file,"RollbackArchive");
            var actions=new DockPanel();
            Func<string,string,Button> button=(id,text)=>{
                var b=new Button{Content=text,Padding=new Thickness(12,5,12,5)};
                b.SetResourceReference(FrameworkElement.StyleProperty,"MenuButton");
                AutomationProperties.SetAutomationId(b,"Rollback"+id);
                return b;
            };
            var pathRow=new DockPanel{Margin=new Thickness(0,5,0,12)};
            file.Margin=new Thickness(0,0,7,0);
            var open=button("Open",tr("Открыть папку","Open folder"));
            DockPanel.SetDock(open,Dock.Right);
            pathRow.Children.Add(open);pathRow.Children.Add(file);
            footer.Children.Add(pathRow);footer.Children.Add(actions);
            open.Click+=delegate{
                try {
                    if(!File.Exists(archive))throw new IOException(tr("Отчёт не найден.","Report is missing."));
                    System.Diagnostics.Process.Start("explorer.exe","/select,"+StatusScreen.Argument(archive));
                } catch(Exception error){MessageBox.Show(dialog,error.Message,dialog.Title,MessageBoxButton.OK,MessageBoxImage.Warning);}
            };
            var cancel=button("Cancel",tr("Отмена","Cancel"));
            cancel.IsCancel=true;cancel.IsDefault=true;
            var apply=button("Apply",tr("Выполнить откат","Roll back"));
            apply.IsEnabled=false;
            var summary=new TextBlock{VerticalAlignment=VerticalAlignment.Center,HorizontalAlignment=HorizontalAlignment.Center,TextWrapping=TextWrapping.Wrap};
            DockPanel.SetDock(cancel,Dock.Left);DockPanel.SetDock(apply,Dock.Right);
            actions.Children.Add(cancel);actions.Children.Add(apply);actions.Children.Add(summary);
            var rows=new StackPanel();
            panel.Children.Add(new ScrollViewer{Content=rows,VerticalScrollBarVisibility=ScrollBarVisibility.Auto,HorizontalScrollBarVisibility=ScrollBarVisibility.Disabled});
            char[] choices=new char[report.changes.Length];
            Action update=()=>{
                int n=choices.Count(c=>c!=0);
                apply.IsEnabled=n==choices.Length;
                summary.Text=tr("Выбрано ","Reviewed ")+n+" / "+choices.Length+tr("    ·    Оставить ","    ·    Keep ")+choices.Count(c=>c=='K');
            };
            for(int i=0;i<report.changes.Length;i++){
                int index=i;
                var row=report.changes[i];
                var body=new StackPanel();
                var frame=new Border{Child=body,Padding=new Thickness(12),Margin=new Thickness(0,0,8,9),BorderThickness=new Thickness(1),CornerRadius=new CornerRadius(5)};
                frame.SetResourceReference(Border.BorderBrushProperty,"Line");
                rows.Children.Add(frame);
                var strip=new DockPanel();
                body.Children.Add(strip);
                var action=new ComboBox{Width=240,VerticalAlignment=VerticalAlignment.Center,Margin=new Thickness(10,0,0,0)};
                AutomationProperties.SetAutomationId(action,"RollbackChoice"+i);
                AutomationProperties.SetName(action,row.path);
                action.Items.Add(tr("Выберите действие…","Choose action…"));
                action.Items.Add(row.current==null?tr("Оставить удалённым","Keep deleted"):tr("Оставить текущий файл","Keep current file"));
                action.Items.Add(row.before==null?tr("Убрать со стенда","Remove from test client"):tr("Вернуть исходный файл","Restore original file"));
                action.SelectedIndex=0;
                action.SelectionChanged+=delegate{choices[index]=action.SelectedIndex==1?'K':action.SelectedIndex==2?'R':'\0';update();};
                DockPanel.SetDock(action,Dock.Right);strip.Children.Add(action);
                string kind=row.kind=="changed"?tr("Изменён","Modified"):row.kind=="added"?tr("Добавлен","Added"):
                    row.kind=="missing"?tr("Удалён","Deleted"):tr("Заменён при том же SHA-256","Replaced with identical content");
                strip.Children.Add(new TextBlock{Text=kind+"  ·  "+row.path,FontWeight=FontWeights.SemiBold,
                    TextWrapping=TextWrapping.Wrap,VerticalAlignment=VerticalAlignment.Center});
                string versions=tr("После установки","Installed")+"    "+DescribeVersion(row.installed)+"\n"+
                    tr("Сейчас","Current")+"    "+DescribeVersion(row.current)+"\n"+
                    tr("До установки","Before installation")+"    "+DescribeVersion(row.before);
                var details=new TextBox{IsReadOnly=true,Text=versions,TextWrapping=TextWrapping.Wrap,IsTabStop=false,
                    Background=System.Windows.Media.Brushes.Transparent,BorderThickness=new Thickness(0),Margin=new Thickness(0,6,0,0)};
                details.SetResourceReference(Control.ForegroundProperty,"Ink");
                AutomationProperties.SetAutomationId(details,"RollbackDetails"+i);
                body.Children.Add(details);
            }
            update();
            apply.Click+=delegate{if(choices.All(c=>c=='R'||c=='K'))dialog.DialogResult=true;};
            return dialog.ShowDialog()==true ? report.token+":"+new string(choices) : null;
        }
    }
}

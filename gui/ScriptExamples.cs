using System;
using System.IO;
using System.Linq;
using System.Windows;
using System.Windows.Controls;
using System.Windows.Automation;
using System.Windows.Media;
using Dict=System.Collections.Generic.Dictionary<string,object>;

namespace Svs.ModManager {
    internal sealed partial class ScriptEditor {
        sealed class Lesson {
            public int index {get;set;}
            public int kind {get;set;}
            public int level {get;set;}
            public string[] title {get;set;}
            public string[] topic {get;set;}
            public string[] environment {get;set;}
            public string[] result {get;set;}
            public string code {get;set;}
            public string file {get;set;}
            public string @event {get;set;}
            public string want {get;set;}
            public override string ToString(){return index.ToString("00")+"    "+title[EditorText.English?1:0];}
        }
        sealed class LessonBook {public string version {get;set;} public Lesson[] rows {get;set;}}

        void ExampleLibrary(Window parent){
            LessonBook book;
            try{
                using(var reader=new StreamReader(typeof(ScriptEditor).Assembly.GetManifestResourceStream("LuaExamples.json")))
                    book=json.Deserialize<LessonBook>(reader.ReadToEnd());
                if(book.version!=guideVersion || book.rows.Length!=50)throw new InvalidDataException("Lua SDK");
            }catch(Exception e){MessageBox.Show(parent,e.Message);return;}
            int lang=EditorText.English?1:0;
            var win=new Window{Owner=parent,Title=L("Примеры","Examples")+" · Lua "+book.version,
                Width=Math.Min(1010,SystemParameters.WorkArea.Width),Height=Math.Min(680,SystemParameters.WorkArea.Height),
                MinHeight=460,MinWidth=720,WindowStartupLocation=WindowStartupLocation.CenterOwner,ShowInTaskbar=false};
            win.SetResourceReference(Window.BackgroundProperty,"MenuPaper");
            win.SetResourceReference(Window.ForegroundProperty,"Ink");
            var root=new DockPanel{Margin=new Thickness(16)};
            win.Content=root;
            var controls=new WrapPanel();
            DockPanel.SetDock(controls,Dock.Top);root.Children.Add(controls);
            var levels=new[]{L("Начальный","Beginner"),L("Средний","Intermediate"),L("Продвинутый","Advanced")};
            Func<string,string[],int,ComboBox> filter=(name,labels,size)=>{
                var c=new ComboBox{Width=size,MinHeight=32,Margin=new Thickness(0,0,8,8),
                    ItemsSource=new[]{name}.Concat(labels).ToArray(),SelectedIndex=0};
                AutomationProperties.SetName(c,name);controls.Children.Add(c);return c;
            };
            var topic=filter(L("Все задачи","All tasks"),book.rows.Select(r=>r.topic[lang]).Distinct().ToArray(),205);
            var level=filter(L("Все уровни","All levels"),levels,154);
            var kind=filter(L("Все среды","All environments"),book.rows.Select(r=>r.environment[lang]).Distinct().ToArray(),164);
            var query=new TextBox{Width=188,MinHeight=32,Margin=new Thickness(0,0,8,8),VerticalContentAlignment=VerticalAlignment.Center};
            query.ToolTip=L("Название, номер или команда","Title, number or call");
            AutomationProperties.SetName(query,query.ToolTip.ToString());
            var search=new Grid();
            var prompt=new TextBlock{Text=L("Поиск по коду или имени","Search code or title"),
                Margin=new Thickness(9,0,10,8),VerticalAlignment=VerticalAlignment.Center,IsHitTestVisible=false};
            prompt.SetResourceReference(TextBlock.ForegroundProperty,"Muted");
            search.Children.Add(query);search.Children.Add(prompt);controls.Children.Add(search);
            query.TextChanged+=delegate{prompt.Visibility=query.Text.Length==0?Visibility.Visible:Visibility.Collapsed;};
            var count=new TextBlock{VerticalAlignment=VerticalAlignment.Center,Margin=new Thickness(5,0,0,8)};
            controls.Children.Add(count);
            var bottom=new DockPanel{Margin=new Thickness(0,12,0,0)};
            DockPanel.SetDock(bottom,Dock.Bottom);root.Children.Add(bottom);
            var back=new Button{Content=L("Назад","Back"),IsCancel=true,Padding=new Thickness(12,5,12,5)};
            var open=new Button{Name="LessonCopy",Padding=new Thickness(12,5,12,5),Margin=new Thickness(10,0,0,0)};
            var path=new TextBox{IsReadOnly=true,VerticalContentAlignment=VerticalAlignment.Center,
                Margin=new Thickness(10,0,0,0),BorderThickness=new Thickness(0)};
            AutomationProperties.SetName(path,L("Путь к копии","Copy path"));
            DockPanel.SetDock(back,Dock.Left);bottom.Children.Add(back);
            DockPanel.SetDock(open,Dock.Right);bottom.Children.Add(open);bottom.Children.Add(path);
            var list=new ListBox{Width=286,FontSize=14,Margin=new Thickness(0,0,16,0)};
            AutomationProperties.SetName(list,L("Примеры","Examples"));
            DockPanel.SetDock(list,Dock.Left);root.Children.Add(list);
            var detail=new DockPanel();root.Children.Add(detail);
            var header=new TextBlock{FontWeight=FontWeights.SemiBold,FontSize=18,TextWrapping=TextWrapping.Wrap};
            DockPanel.SetDock(header,Dock.Top);detail.Children.Add(header);
            var instructions=new TextBlock{TextWrapping=TextWrapping.Wrap,FontSize=14,LineHeight=21};
            var scroll=new ScrollViewer{Content=instructions,VerticalScrollBarVisibility=ScrollBarVisibility.Auto,
                Margin=new Thickness(0,10,0,12)};
            detail.SizeChanged+=delegate{scroll.MaxHeight=detail.ActualHeight*.49;};
            DockPanel.SetDock(scroll,Dock.Top);detail.Children.Add(scroll);
            var source=new TextBox{IsReadOnly=true,FontFamily=new FontFamily("Consolas"),FontSize=14,
                VerticalScrollBarVisibility=ScrollBarVisibility.Auto,HorizontalScrollBarVisibility=ScrollBarVisibility.Disabled,
                TextWrapping=TextWrapping.Wrap,VerticalContentAlignment=VerticalAlignment.Top,Padding=new Thickness(10)};
            AutomationProperties.SetName(source,L("Код примера","Example source"));detail.Children.Add(source);
            var steps=new[]{
                L("Откройте копию, выберите событие и нажмите F5. Журнал показывает команды. Эффекты в игре требуют отдельной проверки.",
                  "Open a copy, select the event and press F5. The log shows commands. Verify in-game effects separately."),
                L("Создайте копию. В пустой схеме логики боя выберите «Импорт…», откройте JSON и нажмите «Проверить».",
                  "Create a copy. In an empty battle graph choose Import, open the JSON and click Simulate."),
                L("Создайте копию с planeptune.py. В её папке выполните python lesson.py один раз. Импортируйте JSON в пустую схему и нажмите «Проверить».",
                  "Create a copy with planeptune.py. Run python lesson.py once in its folder. Import the JSON into an empty graph and click Simulate."),
                L("Скопируйте JSON по пути из «Расширений каталога». Откройте окно заново и выберите фильтр.",
                  "Copy the JSON to the folder shown in Catalog extensions. Reopen that window and choose the filter.")};
            list.SelectionChanged+=delegate{
                var row=list.SelectedItem as Lesson;
                open.IsEnabled=row!=null;
                path.Text="";open.Content=L("Создать копию","Create copy");
                if(row==null){header.Text=L("Ничего не найдено","No matches");instructions.Text=source.Text="";return;}
                header.Text=row.title[lang];
                string reset=row.kind==0?L("«Сброс» очищает локальные данные F5.","Reset clears local F5 data."):
                    row.kind==3?L("Уберите добавленный фильтр и снова откройте окно.","Remove the added filter and reopen the window."):
                    L("Закройте схему без применения. Оставьте исходный проект без изменений.","Close the graph without applying changes.");
                string file=row.file;
                if(row.kind==0){open.Content=L("Открыть копию","Open copy");file+="   ·   "+row.@event;}
                if(row.kind==2)file+=" + planeptune.py";
                instructions.Text=row.environment[lang]+"   ·   "+levels[row.level]+"   ·   "+file+"\n"+
                    steps[row.kind]+"\n"+L("Результат · ","Result · ")+row.result[lang]+"\n"+L("Сброс · ","Reset · ")+reset;
                scroll.ScrollToTop();source.Text=row.code;source.ScrollToHome();
            };
            Action update=delegate{
                var term=query.Text.Trim();
                var rows=book.rows.Where(r=>(topic.SelectedIndex==0 || r.topic[lang]==(string)topic.SelectedItem) &&
                    (level.SelectedIndex==0 || r.level==level.SelectedIndex-1) &&
                    (kind.SelectedIndex==0 || r.environment[lang]==(string)kind.SelectedItem) &&
                    (r+" "+r.code+" "+r.@event+" "+r.result[lang]).IndexOf(term,StringComparison.OrdinalIgnoreCase)>=0).ToArray();
                list.ItemsSource=rows;count.Text=rows.Length+" / "+book.rows.Length;
                if(rows.Length>0)list.SelectedIndex=0;
            };
            foreach(var combo in new[]{topic,level,kind})combo.SelectionChanged+=delegate{update();};
            query.TextChanged+=delegate{update();};
            Lesson chosen=null;
            open.Click+=delegate{
                var row=list.SelectedItem as Lesson;
                if(row==null)return;
                if(row.kind==0){chosen=row;win.Close();return;}
                try{
                    string dir=Path.Combine(EditorRuntime.Projects,"Examples",row.index+"-"+Guid.NewGuid().ToString("N"));
                    Directory.CreateDirectory(dir);
                    if(row.kind==2)File.Copy(Path.Combine(AppDomain.CurrentDomain.BaseDirectory,"SDK/Scenarios/planeptune.py"),Path.Combine(dir,"planeptune.py"));
                    string file=Path.Combine(dir,row.file);
                    File.WriteAllText(file,row.code,Utf);path.Text=file;path.ToolTip=file;path.Focus();path.SelectAll();
                }catch(Exception e){path.Text=e.Message;path.ToolTip=e.Message;}
            };
            update();win.ShowDialog();
            if(chosen==null || closed)return;
            parent.Close();
            if(!MayLeave())return;
            string stem="local.lesson"+chosen.index.ToString("00"),key=stem;
            for(int i=2;Directory.Exists(Path.Combine(Root,key)) || File.Exists(Path.Combine(Root,key));i++)key=stem+".copy"+i;
            tab.IsSelected=true;
            SetDocument(null,key,chosen.code,new Dict());
            events.SelectedItem=chosen.@event;savedId=null;PathLabel();
            Log(chosen.title[lang]+" · "+chosen.@event+" · F5");
            Log(chosen.result[lang]);
            if(chosen.index>=39 && key!=stem)Log(L("ID копии изменён. Сверьте адреса отправителя и получателя.",
                "Copy ID changed. Check sender and recipient IDs."));
            code.Focus();
        }
    }
}

using System;
using System.IO;
using System.Linq;
using System.Reflection;
using System.Collections.Generic;
using System.Web.Script.Serialization;
using System.Windows;
using System.Windows.Automation;
using System.Windows.Controls;
using System.Windows.Markup;
using System.Windows.Media;

namespace Svs.ModManager {
    internal sealed partial class FirstSteps {
        internal sealed class Step {
            internal string Key, Caption, Task, Hint;
            internal Step(string key,string caption,string task,string hint){Key=key;Caption=caption;Task=task;Hint=hint;}
        }
        internal sealed class Unit {
            internal string Id,Title,Summary;
            internal string[] Diagram;
            internal Step[] Steps;
            internal Unit(string id,string title,string summary,string[] diagram,params Step[] steps){
                Id=id;Title=title;Summary=summary;Diagram=diagram;Steps=steps;
            }
        }
        internal static string T(string ru,string en){return EditorText.English?en:ru;}
        static IEnumerable<Unit> Lessons(){
            yield return new Unit("tabs",T("Поиск и вкладки","Search and tabs"),
                T("Найдите Слайну и Нептун. Оставьте обе карточки открытыми и вернитесь к первой без повторного поиска.",
                  "Find Dogoo and Neptune. Keep both records open and return to the first one without repeating the search."),
                new[]{"#110",T("+ Вкладка","+ Tab"),"#1", "#110"},
                new Step("enemy",T("Найти противника","Find an enemy"),
                    T("В каталоге выберите «Противники» и введите #110.","Choose Enemies in the catalog and type #110."),
                    T("В узком окне откройте «Каталог». Смените категорию под строкой поиска. У Слайну 288 HP.",
                      "On narrow screens open Catalog. Change the category below the search field. Dogoo has 288 HP.")),
                new Step("pin",T("Закрепить Слайну","Pin Dogoo"),
                    T("На карточке #110 нажмите «+ Вкладка».","On record #110 press + Tab."),
                    T("Кнопка находится над карточкой. Также можно нажать ","Look above the record or press ")+Hotkeys.Name("pin")+"."),
                new Step("hero",T("Открыть вторую карточку","Open another record"),
                    T("Смените категорию на «Герои» и найдите Нептун по #1.","Switch to Heroes and find Neptune using #1."),
                    T("Замените #110 в поиске на #1. Первая вкладка останется на месте.",
                      "Replace #110 with #1 in the search box. The first tab stays open.")),
                new Step("return",T("Вернуться по вкладке","Return using the tab"),
                    T("Закрепите Нептун кнопкой «+ Вкладка» и нажмите на вкладку Слайну #110.",
                      "Pin Neptune with + Tab and select the Dogoo #110 tab."),
                    T("Над карточкой должны остаться обе вкладки. Между вкладками можно переключаться с помощью ",
                      "Keep both tabs open above the record. To switch between them press ")+Hotkeys.Name("next")+"."));
            yield return new Unit("story",T("От квеста к реплике","From quest to dialogue"),
                T("Откройте связанную сцену, сравните две языковые версии и найдите первую реплику Рам. Менять текст не нужно.",
                  "Open a linked scene, compare two languages and locate Ram’s first line. No text edits are needed."),
                new[]{"#1230","#10230","RU / EN",T("Рам · #13","Ram · #13")},
                new Step("quest",T("Найти сюжетный квест","Find the story quest"),
                    T("Выберите «Квесты» и введите #1230 в поиске.","Choose Quests and enter #1230 in search."),
                    T("Нужна запись главы 01. Номер связанной сцены появится в её карточке.",
                      "Look for the Chapter 01 record. The linked scene number appears in its details.")),
                new Step("scene",T("Проверить связь со сценой","Check the scene link"),
                    T("Нажмите «Открыть сцену» в карточке квеста. В сцене #10230 появится следующее задание.",
                      "Click Open scene on the quest record. The next task will appear in scene #10230."),
                    T("Кнопка появится под условиями квеста. Если нужно, прокрутите карточку вниз.",
                      "Scroll down to the button below the quest conditions.")),
                new Step("line",T("Сопоставить строки RU и EN","Match the RU and EN lines"),
                    T("В сцене #10230 откройте список реплик. В «Вёрстка RU/EN» дважды нажмите на строку Рам #13 и закройте сцену.",
                      "In scene #10230, open Layout RU/EN and double-click Ram’s row #13 and close the scene."),
                    T("В списке должны быть видны все строки. Двойной щелчок откроет нужную реплику сразу в редакторе диалогов.",
                      "Show all lines. Double-clicking a row takes you to the matching dialogue entry.")));
            yield return new Unit("project",T("Первый мод Нептун","Neptune’s first mod"),
                T("Найдите Нептун, измените силу в учебной копии и соберите два пакета. Подключите их в отдельном профиле и проверьте откат.",
                  "Find Neptune, adjust strength in a training copy and build two packages. Enable them in an isolated profile and verify rollback."),
                new[]{T("Нептун","Neptune"),"#1","STR +5",".svsmod"},
                new Step("name",T("Найти по имени","Search by name"),
                    T("В категории «Герои» введите полное имя Нептун и откройте её карточку.","In Heroes, type Neptune and select her record."),
                    T("У Нептун игровой номер 1. Не путайте её с Непгир.","Neptune has ID 1. Nepgear is a different record.")),
                new Step("id",T("Проверить номер","Verify the ID"),
                    T("Вместо имени введите #1 в категории «Герои».","Replace the name with #1 in Heroes."),
                    T("Поиск по ID должен вернуть ту же карточку Нептун.","Searching by ID should return the same Neptune record.")),
                new Step("practice",T("Собрать и откатить мод","Build and roll back a mod"),
                    T("Нажмите «Учебная копия» и пройдите восемь действий в отдельном окне.","Press Training copy and complete the eight tasks in the new window."),
                    T("Шаги сохраняются. Повтор урока создаёт новую папку. Прошлые копии остаются на диске.",
                      "Steps are saved. Repeating the lesson creates a separate folder and keeps previous copies.")));
            foreach(var lab in Labs())yield return lab;
        }

        public sealed class Progress {
            public string Active {get;set;}
            public string Attempt {get;set;}
            public Dictionary<string,string> Cursor {get;set;}
            public List<string> Passed {get;set;}
            public Progress(){Cursor=new Dictionary<string,string>();Passed=new List<string>();}
        }
        readonly string file=Path.Combine(Path.GetDirectoryName(EditorText.Preference),"first-steps-v1.json");
        readonly Unit[] lessons=Lessons().ToArray();
        readonly JavaScriptSerializer json=new JavaScriptSerializer();
        Progress progress;
        string original;
        internal Unit Lesson {get;private set;}
        internal int Index {get;private set;}
        internal string Attempt {get{return progress.Attempt;}}
        internal Step Current {get{return Lesson.Steps[Index];}}
        internal bool Complete {get{return Lesson.Steps.All(s=>Done(Lesson,s));}}
        string Key(Unit unit,Step step){return unit.Id+"/"+step.Key;}
        bool Done(Unit unit,Step step){return progress.Passed.Contains(Key(unit,step));}
        internal bool Done(string key){return progress.Passed.Contains(Lesson.Id+"/"+key);}
        int Cursor(Unit unit){
            string key;
            return !progress.Cursor.TryGetValue(unit.Id,out key)?0:Math.Max(0,Array.FindIndex(unit.Steps,s=>s.Key==key));
        }
        void Read(){
            original=File.Exists(file)?File.ReadAllText(file):null;
            progress=original==null?new Progress():json.Deserialize<Progress>(original);
            if(progress==null || progress.Cursor==null || progress.Passed==null)
                throw new InvalidDataException(T("Не удалось прочитать прогресс курса.","Could not read course progress.")+" "+file);
        }
        void Save(){
            Directory.CreateDirectory(Path.GetDirectoryName(file));
            string temp=file+"."+Guid.NewGuid().ToString("N")+".tmp";
            string next=json.Serialize(progress);
            try{
                File.WriteAllText(temp,next);
                using(var guard=new System.Threading.Mutex(false,@"Local\PlaneptuneStudio.FirstSteps.v1")){
                    bool held=false;
                    try{
                        try{held=guard.WaitOne(250);}catch(System.Threading.AbandonedMutexException){held=true;}
                        if(!held)throw new IOException(T("Прогресс сохраняется в другом окне. Повторите проверку.","Another window is saving progress. Try again."));
                        for(int attempt=0;;attempt++){
                            if(original!=(File.Exists(file)?File.ReadAllText(file):null))
                                throw new IOException(T("Прогресс изменился в другом окне. Откройте курс заново.","Progress changed in another window. Reopen the course."));
                            try{
                                if(original==null)File.Move(temp,file);else File.Replace(temp,file,null);
                                original=next;
                                break;
                            }catch(IOException){
                                if(attempt>=3)throw;
                                System.Threading.Thread.Sleep(20<<attempt);
                            }
                        }
                    }finally{if(held)guard.ReleaseMutex();}
                }
            }finally{if(File.Exists(temp))File.Delete(temp);}
        }
        internal void Move(int delta,bool pass){
            var before=json.Serialize(progress);
            int old=Index;
            try{
                if(pass && !Done(Lesson,Current))progress.Passed.Add(Key(Lesson,Current));
                int next=Index+delta;
                if(next>=Lesson.Steps.Length){
                    next=Array.FindIndex(Lesson.Steps,s=>!Done(Lesson,s));
                    if(next<0)next=Index;
                }
                Index=Math.Max(0,next);
                progress.Cursor[Lesson.Id]=Current.Key;
                Save();
            }catch{Index=old;progress=json.Deserialize<Progress>(before);throw;}
        }
        static TextBlock Label(string text,double size,bool bold=false){
            var value=new TextBlock{Text=text,TextWrapping=TextWrapping.Wrap,FontSize=size,
                FontWeight=bold?FontWeights.SemiBold:FontWeights.Normal};
            value.SetResourceReference(TextBlock.ForegroundProperty,bold?"Ink":"Muted");
            return value;
        }
        static void Diagram(StackPanel panel,Unit unit,int active){
            panel.Children.Clear();
            int i=0;
            foreach(string text in unit.Diagram){
                if(i!=0)panel.Children.Add(new TextBlock{Text=" → ",FontSize=18,VerticalAlignment=VerticalAlignment.Center,Opacity=.65});
                var card=new StackPanel();
                var icon=new System.Windows.Shapes.Path{Width=24,Height=20,Stretch=Stretch.Uniform,StrokeThickness=1.6,
                    HorizontalAlignment=HorizontalAlignment.Center,Margin=new Thickness(0,1,0,6),
                    Data=Geometry.Parse((unit.Steps.Last().Key=="lab"?LabIcons(unit.Id):unit.Id=="project"?new[]{
                    "M16,16 L22,22 M18,10 A8,8 0 1 1 2,10 A8,8 0 1 1 18,10",
                    "M9,1 L5,23 M19,1 L15,23 M1,8 H23 M1,16 H23",
                    "M1,22 H23 M3,19 V12 H7 V19 Z M10,19 V7 H14 V19 Z M17,19 V2 H21 V19 Z",
                    "M2,6 L12,1 22,6 22,18 12,23 2,18 Z M2,6 L12,11 22,6 M12,11 V23"}:unit.Id=="tabs"?new[]{
                    "M16,16 L22,22 M18,10 A8,8 0 1 1 2,10 A8,8 0 1 1 18,10",
                    "M1,6 H10 L12,9 H23 V22 H1 Z M8,15 H16 M12,11 V19",
                    "M16,6 A4,4 0 1 1 8,6 A4,4 0 1 1 16,6 M3,22 C3,10 21,10 21,22 Z",
                    "M9,2 L1,10 9,18 M2,10 H15 Q22,10 22,18 V22"}:new[]{
                    "M4,1 H15 L21,7 V23 H4 Z M8,11 H17 M8,16 H17",
                    "M1,4 H23 V20 H1 Z M9,8 L16,12 9,16 Z",
                    "M1,2 H10 V20 H1 Z M14,2 H23 V20 H14 Z M3,7 H8 M16,7 H21",
                    "M1,2 H23 V17 H11 L5,22 V17 H1 Z M5,8 H19 M5,12 H16"})[i])};
                icon.SetResourceReference(System.Windows.Shapes.Path.StrokeProperty,i==active?"Accent":"Muted");
                card.Children.Add(icon);
                card.Children.Add(Label(text,14,true));
                var tile=new Border{Child=card,CornerRadius=new CornerRadius(7),Padding=new Thickness(10,8,10,7)};
                if(i==active)tile.SetResourceReference(Border.BackgroundProperty,"MenuPortraitField");
                panel.Children.Add(tile);i++;
            }
        }

        Window center;
        TControl UI<TControl>(string key) where TControl:FrameworkElement {return (TControl)center.FindName("Course"+key);}
        static string Title {get{return T("Первые шаги","First steps");}}
        void Detail(){
            var unit=lessons[UI<ListBox>("Lessons").SelectedIndex];
            int i=Cursor(unit);
            bool complete=unit.Steps.All(s=>Done(unit,s));
            UI<TextBlock>("Heading").Text=unit.Title;
            UI<TextBlock>("Summary").Text=unit.Summary;
            Diagram(UI<StackPanel>("Diagram"),unit,complete?-1:(unit.Id=="story" && i==2?3:i));
            var outline=UI<StackPanel>("Outline");
            outline.Children.Clear();
            for(int j=0;j<unit.Steps.Length;j++){
                var step=unit.Steps[j];
                var row=new DockPanel{Margin=new Thickness(0,6,0,6)};
                var number=Label(Done(unit,step)?"✓":(j+1).ToString(),15,true);
                number.Width=30;
                number.SetResourceReference(TextBlock.ForegroundProperty,Done(unit,step)||i==j?"Accent":"Muted");
                row.Children.Add(number);
                var fields=new StackPanel();
                fields.Children.Add(Label(step.Caption,15,true));
                if(!complete && i==j){
                    var description=Label(step.Task,14);
                    description.Margin=new Thickness(0,3,0,0);
                    fields.Children.Add(description);
                }
                row.Children.Add(fields);
                outline.Children.Add(row);
            }
            UI<TextBlock>("Hint").Text=complete?T("Все шаги проверены. Урок можно повторить.","Every step passed. You can repeat this lesson."):
                T("Подсказка · ","Hint · ")+unit.Steps[i].Hint;
            bool started=progress.Cursor.ContainsKey(unit.Id);
            UI<Button>("Start").Content=complete?T("Повторить","Repeat"):started?T("Продолжить","Continue"):T("Начать урок","Start lesson");
            UI<Button>("Restart").Visibility=started && !complete?Visibility.Visible:Visibility.Collapsed;
            bool available=unit.Id!="costume" || donorReady;
            UI<Button>("Start").IsEnabled=UI<Button>("Restart").IsEnabled=available;
            if(!available)UI<TextBlock>("Hint").Text=T(
                "Укажите папку Re;Birth2 в настройках менеджера и снова откройте курс. Остальные уроки доступны.",
                "Set the Re;Birth2 folder in manager settings and reopen the course. Other lessons are available.");
            UI<ScrollViewer>("Scroll").ScrollToHome();
        }
        void Start(bool restart){
            Lesson=lessons[UI<ListBox>("Lessons").SelectedIndex];
            try{
                var old=json.Serialize(progress);
                try {
                    restart=restart || Complete;
                    if(restart)progress.Passed.RemoveAll(k=>k.StartsWith(Lesson.Id+"/",StringComparison.Ordinal));
                    Index=restart?0:Cursor(Lesson);
                    if(Lesson.Id=="project" && (restart || String.IsNullOrEmpty(progress.Attempt)))
                        progress.Attempt=Guid.NewGuid().ToString("N");
                    progress.Active=Lesson.Id;
                    progress.Cursor[Lesson.Id]=Current.Key;
                    Save();
                }catch{progress=json.Deserialize<Progress>(old);throw;}
                center.DialogResult=true;
            }catch(Exception e){UI<TextBlock>("Status").Text=e.GetBaseException().Message;}
        }
        bool donorReady;
        internal static FirstSteps Choose(Window owner,ManagerPreferences settings){
            var session=new FirstSteps();
            try{
                session.Read();
                try{CrossGame.Validate(settings.Get("Rb2")??"",1);session.donorReady=true;}
                catch(Exception){session.donorReady=false;}
                return session.Show(owner)?session:null;
            }catch(Exception ex){
                MessageBox.Show(owner,ex.GetBaseException().Message,Title,MessageBoxButton.OK,MessageBoxImage.Warning);
                return null;
            }
        }
        bool Show(Window owner){
            using(var stream=Assembly.GetExecutingAssembly().GetManifestResourceStream("FirstSteps.xaml"))
                center=(Window)XamlReader.Load(stream);
            center.Owner=owner;center.Title="Planeptune Studio 0.1 Beta.2 · "+Title;
            UI<TextBlock>("Title").Text=Title;
            UI<Button>("Back").Content=T("← Назад","← Back");
            UI<Button>("Restart").Content=T("Сначала","Restart");
            UI<Button>("Start").Click+=delegate{Start(false);};
            UI<Button>("Restart").Click+=delegate{Start(true);};
            UI<TextBlock>("Status").Text=T("Прогресс сохраняется на этом компьютере. Игра не запускается.",
                "Progress is saved on this computer. The game stays closed.");
            int count=lessons.Sum(u=>u.Steps.Count(s=>Done(u,s)));
            UI<TextBlock>("Count").Text=T("Проверено шагов · ","Steps checked · ")+count+" / "+lessons.Sum(u=>u.Steps.Length);
            var list=UI<ListBox>("Lessons");
            AutomationProperties.SetName(list,T("Уроки","Lessons"));
            foreach(var unit in lessons){
                int completed=unit.Steps.Count(s=>Done(unit,s));
                var tile=new StackPanel();
                var label=Label(T("УРОК ","LESSON ")+(list.Items.Count+1).ToString("00")+"    ·    "+completed+" / "+unit.Steps.Length,12);
                label.Margin=new Thickness(0,0,0,5);
                tile.Children.Add(label);
                tile.Children.Add(Label(unit.Title,15,true));
                if(unit.Id=="costume" && !donorReady)tile.Children.Add(Label(T("Нужна Re;Birth2","Requires Re;Birth2"),13));
                var item=new ListBoxItem{Content=tile};
                AutomationProperties.SetName(item,unit.Title);
                list.Items.Add(item);
            }
            list.SelectionChanged+=delegate{if(list.SelectedIndex>=0)Detail();};
            list.SelectedIndex=Math.Max(0,Array.FindIndex(lessons,u=>u.Id==progress.Active));
            center.Loaded+=delegate{list.ScrollIntoView(list.SelectedItem);};
            try{return center.ShowDialog()==true;}
            finally{center=null;}
        }
    }
}

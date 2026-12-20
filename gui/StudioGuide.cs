using System;
using System.Collections.Generic;
using System.Linq;
using System.Windows;
using System.Windows.Controls;
using System.Windows.Input;

namespace Svs.ModManager {
    internal static class StudioGuide {
        internal static void Attach(Window owner,Action start,Action firstMod=null){
            owner.PreviewKeyDown+=delegate(object sender,KeyEventArgs e){
                if(e.Key!=Key.F1 || Keyboard.Modifiers!=ModifierKeys.None)return;
                var reference=owner.FindName("ScriptGuide") as Button;
                if(reference!=null && reference.IsVisible && reference.IsEnabled)return;
                e.Handled=true;
                if(!e.IsRepeat && !((ContentControl)owner.FindName("SettingsHost")).IsVisible)Show(owner,start,firstMod);
            };
        }
        internal static void Show(Window owner,Action start,Action firstMod=null){
            bool en=EditorText.English;
            var topics=new Dictionary<string,string>();
            Action<string,string,string,string> add=(ru,description,english,text)=>topics.Add(en?english:ru,en?text:description);
            add("С чего начать","В менеджере откройте «Настройки» и проверьте пути. Для проверки модов укажите общий стенд. Выберите «Редактор игры», дождитесь числа записей и нажмите F1. В «Первые шаги» можно пройти упражнения или продолжить сохранённый урок.",
                "Getting started","Open Settings and check folders. Select a shared test client for mod tests. Open Game editor, wait for the catalog count and press F1. Select First steps to start a lesson or resume where you stopped.");
            add("Профили и моды","Откройте «Моды», выберите профиль, включите нужные пакеты и задайте порядок стрелками. Проверьте конфликты перед применением. Сравните план с ожидаемыми изменениями. Для пробы выберите стенд. Откат относится к применению на этом же стенде.",
                "Profiles and mods","Open Mods, choose a profile, enable packages and adjust their order with the arrows. Check conflicts and inspect the plan. Choose the shared client for tests. Rollback applies to that client.");
            add("Карточки и поиск","Для точного поиска введите # и номер. Уточните тип записи, если номер встречается у нескольких объектов. Нажмите ☆ для избранного. Вкладки запоминают фильтр и позицию. В «Сравнить» выберите две модели, поверните их общим ползунком или включите текстуры.",
                "Records and search","Enter # and a number to search by ID. Choose the category if IDs overlap. Use ☆ to bookmark. Tabs keep the filter and scroll position. Compare two models with shared rotation or inspect textures.");
            add("Игровые ресурсы","«Ресурсы» показывает пути моделей и таблиц. Кнопка с глобусом ищет по другим играм. Пути задаются в настройках. В списке результатов выберите запись и нажмите «Перейти». Для запуска импорта используйте «Импорт из других игр».",
                "Game assets","Resources shows model and table paths. The globe searches across games configured in Settings. Choose a result and press Open. Use Import from other games to start an import.");
            add("Карты и 3D","В «Объекты карты» выберите локацию и откройте детальный режим. ПКМ вращает камеру, колесо меняет масштаб, F наводит на выбранную запись. Нажмите «+ Создать» и перетащите прототип на поверхность. Стрелка ↗ отделяет панель. В участках .svsworld доступна палитра «Ресурсы для 3D».",
                "Maps and 3D","In Map objects, select a location and open the detailed scene. Right-drag to rotate, scroll to zoom, F to focus. Use + New and drag a prototype to a surface. ↗ detaches a panel. Use 3D resources in .svsworld sections.");
            add("Встречи","Выберите противника и создайте копию. Задайте ИИ, атаки и точку. Сложность и награды рассчитываются при экспорте из базовых значений. Для проверки появления достаточно одной Слайну #110. Запуск боя меняет состояние стенда, сохранение проекта не требует боя.",
                "Encounters","Create a copy of an enemy. Choose AI, attacks and position. Difficulty and reward rates apply to base values during export. One #110 enemy is enough to check spawning. Battle tests use the shared client. Saving a project needs no battle.");
            add("Схема логики","«Встреча» → «Свои механики» → «Схема логики». Соедините выход с входом более позднего правила. Порог задаётся в процентах максимума HP. Проверьте симуляцию и нажмите «Применить». Пример Python находится в SDK/Scenarios. Для обмена используйте .svslogic.json.",
                "Logic graph","Encounter → Custom mechanics → Logic graph. Connect an output to a later rule. The threshold is a percentage of maximum HP. Simulate, then apply. SDK/Scenarios contains a Python example. Exchange data via .svslogic.json.");
            add("Если возникла ошибка","Проверьте выбранную папку игры и версию клиента. Если отсутствует EditorRuntime, восстановите комплект редактора целиком. При ошибке изменения проекта на диске сохраните копию своих правок и заново откройте актуальную версию. Не перезаписывайте чужие изменения.",
                "Troubleshooting","Check the game folder and client version. If EditorRuntime is missing, restore the complete editor distribution. If another window changed the project, keep a separate copy of your edits before reopening the latest version.");
            var keys=en?new[]{"Search","Search games","Open project","Save","Pin","Close tab","Next tab","Compare","Resources","Collections"}:
                new[]{"Поиск","Поиск по играм","Открыть проект","Сохранить","Оставить вкладку","Закрыть вкладку","Следующая вкладка","Сравнение","Ресурсы","Коллекции"};
            topics.Add(en?"Your shortcuts":"Ваши клавиши",String.Join("\n",Hotkeys.Defaults.Keys.Select((k,i)=>Hotkeys.Name(k)+"    "+keys[i])));
            var root=new DockPanel{Margin=new Thickness(14)};
            var w=new Window{Owner=owner,Title=en?"Planeptune Studio 0.1 Beta.2 · Help":"Planeptune Studio 0.1 Beta.2 · Справка",Content=root,WindowStartupLocation=WindowStartupLocation.CenterOwner,
                Width=800,Height=480,MinWidth=520,MinHeight=340};
            var buttons=new WrapPanel{Margin=new Thickness(0,10,0,0)};
            DockPanel.SetDock(buttons,Dock.Bottom);root.Children.Add(buttons);
            Action next=null;
            if(start!=null){
                var begin=new Button{Content=en?"First steps":"Первые шаги",Style=(Style)owner.FindResource("Primary"),Margin=new Thickness(0,0,6,0)};
                System.Windows.Automation.AutomationProperties.SetAutomationId(begin,"OpenCourse");
                begin.Click+=delegate{next=start;w.DialogResult=true;};buttons.Children.Add(begin);
            }
            if(firstMod!=null){
                var button=new Button{Content=en?"Build your first mod":"Собрать первый мод",Style=(Style)owner.FindResource("Primary"),Margin=new Thickness(0,0,6,0)};
                System.Windows.Automation.AutomationProperties.SetAutomationId(button,"RepeatFirstMod");
                button.Click+=delegate{next=firstMod;w.DialogResult=true;};
                buttons.Children.Add(button);
            }
            var report=new Button{Content=en?"Report a problem…":"Отчёт об ошибке…",Margin=new Thickness(0,0,6,0)};
            System.Windows.Automation.AutomationProperties.SetAutomationId(report,"OpenIssueReport");
            report.Click+=delegate{IssueReport.Show(w,owner.FindName("OpenRecords")!=null);};
            buttons.Children.Add(report);
            buttons.Children.Add(new Button{IsCancel=true,Content=en?"Back":"Назад"});
            var query=new TextBox{Margin=new Thickness(0,0,0,9),ToolTip=en?"Search help":"Поиск по справке"};
            DockPanel.SetDock(query,Dock.Top);root.Children.Add(query);
            var contents=new ListBox{Width=205,Margin=new Thickness(0,0,10,0)};
            root.Children.Add(contents);
            var body=new TextBlock{FontSize=16,LineHeight=25,TextWrapping=TextWrapping.Wrap};
            var paper=new Border{Style=(Style)owner.FindResource("Panel"),Child=new ScrollViewer{Content=body,VerticalScrollBarVisibility=ScrollBarVisibility.Auto}};
            root.Children.Add(paper);
            contents.SelectionChanged+=delegate{body.Text=contents.SelectedIndex<0?(en?"No topics found":"Нет совпадений"):topics[(string)contents.SelectedItem];};
            Action filter=delegate{
                contents.ItemsSource=topics.Where(p=>(p.Key+" "+p.Value).IndexOf(query.Text.Trim(),StringComparison.CurrentCultureIgnoreCase)>=0).Select(p=>p.Key).ToArray();
                contents.SelectedIndex=0;
            };
            query.TextChanged+=delegate{filter();};filter();
            if(w.ShowDialog()==true && next!=null)next();
        }
    }
    internal sealed partial class GameEditor {
        FirstSteps course, pendingCourse;
        bool visitedScene, visitedLine, switchedToEnemy;
        void InitGuide(){
            StudioGuide.Attach(window,BeginLesson);
            StudioMonitor.Attach(window);
            ActionButton("Guide",delegate{StudioGuide.Show(window,BeginLesson);}).ToolTip=EditorText.English?"Help":"Справка";
            ActionButton("LessonList",delegate{BeginLesson();}).Content=CL("Все уроки","All lessons");
            ActionButton("LessonEnd",delegate{EndLesson();}).ToolTip=CL("Закрыть и продолжить позже","Close and resume later");
            ActionButton("LessonPrevious",delegate{AdvanceLesson(-1,false);}).Content=CL("← Назад","← Back");
            ActionButton("LessonGo",delegate{FocusLesson(true);}).Content=CL("Перейти","Go to");
            ActionButton("LessonHint",delegate{LessonFeedback(course.Current.Hint);}).Content=CL("Подсказка","Hint");
            ActionButton("LessonSkip",delegate{AdvanceLesson(1,false);}).Content=CL("Пропустить","Skip");
            ActionButton("LessonCheck",delegate{CheckLesson();});
        }
        void EndLesson(){
            course=null;
            Element<Border>("Lesson").Visibility=Visibility.Collapsed;
        }
        void BeginLesson(){
            if(busy || catalog==null){Message(CL("Дождитесь загрузки каталога.","Wait for the catalog to load."),null);return;}
            var selected=FirstSteps.Choose(window,preferences);
            if(selected!=null)StartLesson(selected);
        }
        void RestorePage(string kind,int id,bool pinned){
            var row=catalog.records.FirstOrDefault(r=>r.kind==kind && r.id==id);
            if(row==null)return;
            catalogFilter.SelectedItem=catalogFilter.Items.OfType<ComboBoxItem>().FirstOrDefault(c=>(string)c.Tag==kind);
            search.Text="#"+id;
            Filter();
            if(heroes.Items.Contains(row))heroes.SelectedItem=row;
            if(pinned && !recordPages.Any(p=>p.Matches(row)))PinRecord();
        }
        void StartLesson(FirstSteps selected){
            ClosePicker();
            course=selected;
            string key=course.Current.Key;
            if(key=="practice" && course.Done("id"))RestorePage("hero",1,false);
            if(key=="pin" && course.Done("enemy"))RestorePage("enemy",110,false);
            if(key=="hero" || key=="return"){
                if(course.Done("pin"))RestorePage("enemy",110,true);
                if(key=="return" && course.Done("hero"))RestorePage("hero",1,false);
            }
            if((key=="scene" || key=="line") && course.Done("quest"))RestorePage("quest",1230,false);
            Element<Border>("Lesson").Visibility=Visibility.Visible;
            RenderLesson();
            FocusLesson(false);
        }
        void LessonFeedback(string text){
            var message=Element<TextBlock>("LessonFeedback");
            message.Text=text;
            message.Visibility=Shown(!String.IsNullOrEmpty(text));
        }
        void RenderLesson(){
            visitedScene=visitedLine=switchedToEnemy=practiceVerified=false;
            Element<Button>("LessonGo").Content=course.Current.Key=="lab"?CL("Открыть практикум","Open lab"):course.Current.Key=="practice"?CL("Учебная копия","Training copy"):CL("Перейти","Go to");
            bool complete=course.Complete;
            Element<TextBlock>("LessonTitle").Text=course.Lesson.Title+"   ·   "+(complete?CL("Пройдено","Completed"):
                (course.Index+1)+" / "+course.Lesson.Steps.Length+"   ·   "+course.Current.Caption);
            Element<TextBlock>("LessonText").Text=complete?
                CL("Все шаги проверены. Выберите следующий урок или закройте обучение.","All steps verified. Choose another lesson or close the walkthrough."):course.Current.Task;
            Element<Button>("LessonPrevious").IsEnabled=course.Index>0;
            foreach(string name in new[]{"LessonPrevious","LessonHint","LessonGo","LessonSkip"})
                Element<Button>(name).Visibility=Shown(!complete);
            Element<Button>("LessonCheck").Content=complete?CL("Завершить","Finish"):CL("Проверить","Check");
            LessonFeedback("");
        }
        void FocusLesson(bool jump){
            if(course==null || busy || catalog==null)return;
            cardTab.IsSelected=true;
            switch(course.Current.Key){
                case "lab":
                    if(jump)OpenLab();else Element<Button>("LessonGo").Focus();
                    break;
                case "practice":
                    if(jump)OpenPractice();
                    else Element<Button>("LessonGo").Focus();
                    break;
                case "pin":case "return":
                    OpenSelection();
                    var pin=Element<Button>("PinRecord");pin.BringIntoView();pin.Focus();
                    break;
                case "scene":case "line":
                    var row=heroes.SelectedItem as CatalogRecord;
                    if(row==null || row.kind!="quest" || row.id!=1230){FocusSearch();break;}
                    OpenSelection();
                    var open=Element<Button>("OpenQuestScene");
                    open.BringIntoView();open.Focus();
                    if(jump && open.IsEnabled)open.RaiseEvent(new RoutedEventArgs(Button.ClickEvent,open));
                    break;
                default:FocusSearch();break;
            }
        }
        void AdvanceLesson(int delta,bool pass){
            if(course==null || busy)return;
            int old=course.Index;
            try{course.Move(delta,pass);}
            catch(Exception e){LessonFeedback(e.GetBaseException().Message);return;}
            RenderLesson();
            if(!course.Complete && course.Index<=old && delta>0)
                LessonFeedback(CL("Остались непроверенные шаги. Вернитесь к заданию или выберите другой урок.",
                                  "Some steps are still unchecked. Finish this task or choose another lesson."));
        }
        void CheckLesson(){
            if(course==null || busy)return;
            if(course.Complete){EndLesson();return;}
            var row=heroes.SelectedItem as CatalogRecord;
            var filter=catalogFilter.SelectedItem as ComboBoxItem;
            string query=search.Text.Trim().TrimStart('#');
            Func<string,int,bool> match=(kind,id)=>row!=null && row.kind==kind && row.id==id;
            Func<string,int,bool> found=(kind,id)=>match(kind,id) && filter!=null && (string)filter.Tag==kind && query==id.ToString();
            bool ok=false;
            switch(course.Current.Key){
                case "name":ok=match("hero",1) && filter!=null && (string)filter.Tag=="hero" &&
                    String.Equals(search.Text.Trim(),row.Name,StringComparison.CurrentCultureIgnoreCase);break;
                case "id":ok=found("hero",1);break;
                case "lab":case "practice":ok=practiceVerified;break;
                case "enemy":ok=found("enemy",110);break;
                case "pin":ok=match("enemy",110) && currentPage!=null && currentPage.Matches(row);break;
                case "hero":ok=found("hero",1);break;
                case "return":ok=switchedToEnemy && match("enemy",110) && currentPage!=null &&
                    recordPages.Any(p=>p.Record.kind=="hero" && p.Record.id==1);break;
                case "quest":ok=found("quest",1230);break;
                case "scene":ok=visitedScene;break;
                case "line":ok=visitedLine;break;
            }
            if(ok)AdvanceLesson(1,true);
            else LessonFeedback(CL("Пока не выполнено. ","Not yet. ")+course.Current.Hint);
        }
    }
}

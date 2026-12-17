using System;
using System.Collections.Generic;
using System.Linq;
using System.Threading;
using System.Threading.Tasks;
using System.Reflection;
using System.Windows;
using System.Windows.Controls;
using System.Windows.Markup;
using System.Windows.Automation;

namespace Svs.ModManager {
    internal sealed partial class FirstSteps {
        static string[] LabIcons(string id){
            return new[]{
                "M16,16 L22,22 M18,10 A8,8 0 1 1 2,10 A8,8 0 1 1 18,10",
                id=="place"?"M2,6 L12,1 22,6 22,18 12,23 2,18 Z M2,6 L12,11 22,6 M12,11 V23":
                id=="lua"?"M7,6 L1,12 7,18 M17,6 L23,12 17,18 M14,3 L10,21":
                id=="pause"?"M7,1 V23 M17,1 V23":"M1,6 H10 L12,9 H23 V22 H1 Z",
                "M2,11 L9,19 22,3"
            };
        }
        static IEnumerable<Unit> Labs(){
            string launch=T("Нажмите «Открыть практикум». ","Press Open lab. ");
            yield return new Unit("place",T("Слайну в 3D","Dogoo in 3D"),
                T("Сдвиньте Слайну #110 из центра круга на доступный участок пола в Виртуальном лесу. Рабочая встреча не изменится.",
                  "Move Dogoo #110 from the center to the floor inside the circle in Virtua Forest. Your encounter stays unchanged."),
                new[]{"#110","3D",T("Точка","Position")},
                new Step("enemy",T("Выбрать Слайну","Select Dogoo"),T("Выберите «Противники» и введите #110.","Choose Enemies and type #110."),T("Нужна Слайну первого уровня.","Look for level 1 Dogoo.")),
                new Step("lab",T("Поставить на карту","Place on map"),launch+T("Щёлкните по полу внутри круга в стороне от центра и подтвердите точку.","Click the floor off center inside the circle and confirm the point."),
                   T("Дождитесь модели. Кнопка сброса вернёт Слайну в центр.","Wait for the model. Reset returns Dogoo to the center.")));
            yield return new Unit("pause",T("Пауза перед репликой","A pause before dialogue"),
                T("Откройте исходную сцену #10230 в учебном окне. Проверьте сдвиг реплики и сохранность остальных строк.",
                  "Work on a copy of scene #10230. Check the line shift while preserving all other lines."),
                new[]{"#10230",T("Пауза","Pause"),T("Рам","Ram")},
                new Step("lab",T("Вставить команду","Insert a command"),launch+T("Выберите первую реплику Рам в сцене #10230 и добавьте паузу в полсекунды.",
                    "Select Ram’s first line in scene #10230 and add a half-second pause."),
                    T("Найдите Рам, выберите строку 13 и нажмите «Добавить паузу».","Search for Ram, select line 13 and press Add pause.")));
            yield return new Unit("costume",T("Облик из Re;Birth2","A Re;Birth2 outfit"),
                T("Сравните два облика Нептун по папке текстур. Игра читается с диска, копии ресурсов не создаются.",
                  "Compare Neptune’s two looks by texture folder. The source game is read directly without copying assets."),
                new[]{"Re;Birth2","#1930","002"},
                new Step("lab",T("Найти костюм","Find the outfit"),launch+T("Найдите Monochrome Dress Нептун #1 и выберите вариант с текстурами 002.",
                    "Find Neptune #1’s Monochrome Dress and select texture set 002."),
                    T("Ищите по номеру #1930. У #1929 такая же модель, но другие текстуры.","Search for #1930. #1929 uses the same mesh with different textures.")));
            yield return new Unit("lua",T("Первый обработчик Lua","Your first Lua handler"),
                T("Подключите обработчик входа на карту и проверьте его на двух событиях в локальном режиме.",
                  "Connect a map entry handler and test it on two local events."),
                new[]{"field.enter","Lua",T("Журнал","Log")},
                new Step("lab",T("Подключить событие","Connect an event"),launch+T("Замените TODO на field.enter. Выведите номер карты в журнал через svs.log(tostring(e.map)).",
                    "Replace TODO with field.enter. Log the map ID with svs.log(tostring(e.map))."),
                    T("Уберите два дефиса перед svs.log и проверьте обе карты.","Remove the two dashes before svs.log and check both maps.")));
        }
    }

    internal sealed partial class ScenePlacement {
        bool training;
        string trainingAsset;
        internal void Train(string asset){
            training=true;trainingAsset=asset;
            window.Tag=this;
            window.Title=FirstSteps.T("Практикум · Слайну #110","Lab · Dogoo #110");
            Element<FrameworkElement>("SceneObjectMode").Visibility=Visibility.Collapsed;
            Element<FrameworkElement>("FacingPanel").Visibility=Visibility.Collapsed;
            apply.Content=FirstSteps.T("Проверить точку","Check position");
            var reset=Element<Button>("SceneLabReset");
            reset.Visibility=Visibility.Visible; reset.Content=FirstSteps.T("Сбросить","Reset");
            reset.Click+=delegate{
                if(floors.Count==0)return;
                members[0].x=members[0].z=0;
                UpdateDraftPoint(0);RefreshActorViews();DrawSpawns();
                status.Text=FirstSteps.T("Выберите точку в стороне от центра.","Choose a point away from the center.");
            };
        }
    }

    internal sealed partial class GameEditor {
        void OpenLab(){
            try{
                var id=course.Lesson.Id;
                if(id=="place"){
                    if(!course.Done("enemy")){
                        LessonFeedback(CL("Сначала проверьте поиск Слайну.","Complete the Dogoo search first."));return;
                    }
                    var actor=catalog.records.Single(r=>r.kind=="enemy" && r.id==110);
                    var member=new EncounterEnemy{sourceKind="enemy",sourceId=110,id=110,name=actor.Name,prototype=110,
                        level=1,stats=new Dictionary<string,int>(actor.stats),reward=new Dictionary<string,int>(),attacks=new int[0]};
                    var target=catalog.scenario.locations.First(e=>e.map==102001 && e.battle==1011 && e.locator==1);
                    var context=ObjectContext();
                    context.ProjectObjects=delegate{return new MapObjectInfo[0];};
                    using(var scene=new ScenePlacement(window,target,new List<EncounterEnemy>{member},0,
                        (map,token)=>Surface("scene",map,token),context)){
                        scene.Train(actor.prefab.asset);
                        practiceVerified=scene.Edit();
                    }
                }else{
                    if(id=="costume")CrossGame.Validate(preferences.Get("Rb2")??"",1);
                    practiceVerified=new CourseLab(this,id).Show();
                }
                if(practiceVerified)CheckLesson();
                else LessonFeedback(CL("Черновик сброшен. Практикум можно открыть снова.","Draft discarded. Open the lab to try again."));
            }catch(Exception e){LessonFeedback(e.GetBaseException().Message);}
        }
        sealed class CourseLab {
            public sealed class Row {
                public int id {get;set;}
                public string label {get;set;}
                public string detail {get;set;}
                public bool target {get;set;}
            }
            public sealed class Reply {
                public Row[] rows {get;set;}
                public string delimiter {get;set;}
                public bool ok {get;set;}
                public int start {get;set;}
                public int end {get;set;}
                public bool handled {get;set;}
                public string[] logs {get;set;}
                public string error {get;set;}
            }
            readonly Window dialog;
            readonly GameEditor editor;
            readonly string id;
            readonly CancellationTokenSource stop=new CancellationTokenSource();
            readonly TextBox search,code,detail;
            readonly ListBox rows;
            readonly Button insert,check,reset;
            Reply data;
            Row anchor;
            string pause;
            bool closed,passed;
            T UI<T>(string name) where T:FrameworkElement{return (T)dialog.FindName("Lab"+name);}
            void Status(string text){UI<TextBlock>("Status").Text=text;}
            internal CourseLab(GameEditor parent,string lab){
                editor=parent;id=lab;
                using(var stream=Assembly.GetExecutingAssembly().GetManifestResourceStream("CourseLab.xaml"))
                    dialog=(Window)XamlReader.Load(stream);
                dialog.Owner=editor.window;
                dialog.Title=UI<TextBlock>("Title").Text=editor.course.Lesson.Title;
                UI<TextBlock>("Task").Text=editor.course.Current.Task.Substring(editor.course.Current.Task.IndexOf(". ",StringComparison.Ordinal)+2);
                UI<Button>("Back").Content=CL("← Назад","← Back");
                reset=UI<Button>("Reset");check=UI<Button>("Check");insert=UI<Button>("Insert");
                reset.Content=CL("Сбросить","Reset");
                insert.Content=CL("Добавить паузу · 0,5 с","Add pause · 0.5 s");
                rows=UI<ListBox>("Rows");search=UI<TextBox>("Search");code=UI<TextBox>("Code");detail=UI<TextBox>("Detail");
                var find=UI<TextBlock>("Find");
                find.Text=CL("Поиск","Search");
                AutomationProperties.SetName(search,find.Text);
                AutomationProperties.SetName(rows,dialog.Title);
                AutomationProperties.SetName(detail,id=="pause"?CL("Команды","Commands"):CL("Модель и текстуры","Mesh and textures"));
                if(id=="lua"){
                    UI<Grid>("Browser").Visibility=Visibility.Collapsed;
                    code.Visibility=Visibility.Visible;
                }
                if(id!="pause"){insert.IsEnabled=false;insert.Visibility=Visibility.Collapsed;}
                search.TextChanged+=delegate{Filter();};
                rows.SelectionChanged+=delegate{Render();};
                insert.Click+=delegate{
                    anchor=(Row)rows.SelectedItem;
                    var d=data.delimiter;
                    pause="eWAIT_TIME"+d+"0.5"+d+"\neRUN"+d;
                    Render();Status(anchor.label+"   ·   +0.5 s");
                };
                reset.Click+=delegate{Reset();};
                check.Click+=async delegate{if(passed)dialog.DialogResult=true;else await Run(false);};
                dialog.Loaded+=async delegate{await Run(true);};
                dialog.Closed+=delegate{closed=true;stop.Cancel();};
            }
            internal bool Show(){
                using(stop)return dialog.ShowDialog()==true && passed;
            }
            void Render(){
                var row=rows.SelectedItem as Row;
                insert.IsEnabled=row!=null && row!=anchor;
                detail.Text=row==null?"":row.detail+(row==anchor?"\n"+pause:"");
                detail.ScrollToEnd();
            }
            void Filter(){
                if(data==null)return;
                string q=search.Text.Trim();
                rows.ItemsSource=data.rows.Where(r=>(r.label+" "+r.detail).IndexOf(q,StringComparison.OrdinalIgnoreCase)>=0).ToArray();
                rows.SelectedIndex=-1;Render();
            }
            void Reset(){
                passed=false;anchor=null;pause=null;
                check.Content=CL("Проверить","Check");
                UI<Grid>("Content").IsEnabled=true;
                search.Clear();Filter();
                code.Text="svs.on(\"TODO\", function(e)\r\n    -- svs.log(tostring(e.map))\r\nend)";
                if(id=="lua")code.Focus();else search.Focus();
                Status(editor.course.Current.Hint);
            }
            async Task<Reply> Read(object request){
                var payload=editor.json.Serialize(request);
                var token=stop.Token;
                string result=await Task.Run(()=>editor.Backend("course-lab",null,token:token,input:payload),token);
                return editor.json.Deserialize<Reply>(result);
            }
            async Task<string> Lua(){
                string source=code.Text;
                var token=stop.Token;
                using(var worker=new Svs.LuaHost.Worker(AppDomain.CurrentDomain.BaseDirectory)){
                    foreach(int map in new[]{102001,108001}){
                        var request=new{protocol=1,mode="run",source=source,@event="field.enter",data=new{map=map},
                            state=new Dictionary<string,object>(),world=new{map=new{current=new{id=map}}}};
                        var result=editor.json.Deserialize<Reply>(await worker.Ask(editor.json.Serialize(request),token));
                        if(!result.ok)return result.error??"Lua";
                        if(!result.handled)return CL("Нет обработчика для field.enter.","No handler for field.enter.");
                        if(result.logs==null || !result.logs.SequenceEqual(new[]{map.ToString()}))
                            return CL("Ожидается одна запись в журнале · ","Expected one log entry · ")+map;
                    }
                }
                return null;
            }
            async Task Run(bool load){
                check.IsEnabled=reset.IsEnabled=UI<Grid>("Content").IsEnabled=false;
                Status(CL("Проверка…","Checking…"));
                try{
                    if(load){
                        if(id!="lua")data=await Read(new{lab=id,root=editor.preferences.Get("Rb2"),english=EditorText.English});
                        if(!closed)Reset();
                        return;
                    }
                    string message;
                    if(id=="lua"){
                        string error=await Lua();
                        if(error!=null){Status(error);return;}
                        message="field.enter    ·    102001    ✓    108001    ✓";
                    }else if(id=="pause"){
                        if(anchor==null){Status(editor.course.Current.Hint);return;}
                        var r=await Read(new{lab=id,english=EditorText.English,anchor=anchor.id,pause=pause});
                        if(!r.ok){Status(CL("Выбрана другая реплика. ","Wrong line. ")+editor.course.Current.Hint);return;}
                        message=CL("Рам · строка ","Ram · line ")+r.start+" → "+r.end+CL("   ·   Все реплики сохранены.","   ·   All dialogue preserved.");
                    }else{
                        var row=rows.SelectedItem as Row;
                        if(row==null || !row.target){Status(CL("Нужен другой вариант. ","Choose a different outfit. ")+editor.course.Current.Hint);return;}
                        message=row.label+"    ·    002";
                    }
                    if(closed)return;
                    passed=true;
                    check.Content=CL("Завершить","Finish");Status("✓   "+message);
                }catch(Exception e){if(!closed)Status(e.GetBaseException().Message);}
                finally{
                    if(!closed){
                        reset.IsEnabled=check.IsEnabled=id=="lua" || data!=null;
                        UI<Grid>("Content").IsEnabled=check.IsEnabled && !passed;
                    }
                }
            }
        }
    }
}

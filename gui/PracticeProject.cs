using System;
using System.IO;
using System.Diagnostics;
using System.Reflection;
using System.Threading.Tasks;
using System.Windows;
using System.Windows.Controls;
using System.Windows.Markup;

namespace Svs.ModManager {
    internal sealed partial class GameEditor {
        private bool practiceVerified;

        void OpenPractice(){
            if(!course.Done("name") || !course.Done("id")){
                LessonFeedback(CL("Сначала проверьте поиск по имени и по номеру.","Check both the name and ID searches first."));return;
            }
            var row=heroes.SelectedItem as CatalogRecord;
            if(row==null || row.kind!="hero" || row.id!=1){
                RestorePage("hero",1,false);
                row=heroes.SelectedItem as CatalogRecord;
            }
            if(row==null || row.kind!="hero" || row.id!=1 || catalog.build!="11797782"){
                LessonFeedback(CL("Нужна запись Нептун #1 из сборки 11797782.","Neptune #1 from build 11797782 is required."));return;
            }
            var practice=new PracticeProject(this,row,course.Attempt);
            if(practice.Show()){
                practiceVerified=true;
                CheckLesson();
            }else LessonFeedback(CL("Для продолжения нажмите «Учебная копия».","Press Training copy to resume."));
        }

        sealed class PracticeProject {
            public sealed class Report {
                public int completed,original,value,active;
                public string folder,profile,nextAction;
                public string[] files;
            }
            readonly Window view;
            readonly GameEditor editor;
            readonly string attempt;
            readonly string[] actions={
                CL("Изменить STR","Edit STR"),CL("Сравнить","Compare"),CL("Отменить","Undo"),CL("Повторить","Redo"),
                CL("Сохранить проект","Save project"),CL("Экспорт .svsmod","Export .svsmod"),
                CL("Подключить","Enable"),CL("Откатить","Roll back"),CL("Завершить","Finish")
            };
            readonly string[] tasks={
                CL("Увеличьте силу Нептун на 5","Raise Neptune’s strength by 5"),
                CL("Сравните копию с оригиналом","Compare your copy to the original"),
                CL("Отмените изменение","Undo the edit"),
                CL("Верните правку","Redo the edit"),
                CL("Сохраните копию в учебной папке","Save the copy in the training folder"),
                CL("Соберите мод и его зависимость","Build the mod and its dependency"),
                CL("Подключите мод в профиле First steps","Enable the mod in the First steps profile"),
                CL("Верните профиль к исходному составу","Restore the original profile"),
                CL("Откат проверен","Rollback verified")
            };
            readonly string[] hints={
                CL("Введите 22 в поле справа. Меняется только учебная копия характеристики.","Enter 22 on the right. Only the training copy changes."),
                CL("Проверьте, как изменилась сила (STR). Остальные параметры должны совпадать.","Check the difference in strength (STR). All other stats should match."),
                CL("После отмены обе колонки покажут 17. Правка сохранится в истории.","Undo returns both columns to 17. The edit stays in the history."),
                CL("В истории осталась правка +5. Восстановите её перед сохранением.","The +5 edit is still in the history. Restore it before saving."),
                CL("Neptune.svsfield.json содержит номер записи, поле и оба значения. Рабочий проект останется прежним.",
                   "Neptune.svsfield.json stores the record ID, field and both values. Your regular project stays intact."),
                CL("Для изменения одного параметра понадобятся два пакета. Один содержит правку, второй добавляет поддержку таких правок в игре.",
                   "Two packages are needed. One contains the edit, the other supplies the module that applies field changes in the game."),
                CL("Менеджер проверит оба пакета и итоговое значение STR в отдельной библиотеке. Файлы игры останутся прежними.",
                   "The manager checks both packages and the resulting STR in an isolated library. Game files stay untouched."),
                CL("Отключите оба пакета и проверьте, что профиль снова пуст. Файлы экспорта сохранятся.",
                   "Remove both packages from this profile and check that it is empty again. Exported files remain available."),
                CL("В учебном профиле нет активных пакетов. В папке урока остались проект, экспорт и история.",
                   "There are no active packages in the training profile. The lesson folder holds the project, exports and history.")
            };
            Report state;
            bool waiting;
            T UI<T>(string name) where T:FrameworkElement {return (T)view.FindName("Practice"+name);}
            Button Next {get{return UI<Button>("Next");}}
            TextBox Value {get{return UI<TextBox>("Value");}}
            TextBlock Label(string name){return UI<TextBlock>(name);}
            public PracticeProject(GameEditor editor,CatalogRecord hero,string attempt){
                this.editor=editor;this.attempt=attempt;
                using(var stream=Assembly.GetExecutingAssembly().GetManifestResourceStream("PracticeProject.xaml"))
                    view=(Window)XamlReader.Load(stream);
                view.Owner=editor.window;view.Title=Label("Title").Text=CL("Учебный проект","Training project");
                Label("Name").Text=hero.Description;
                UI<Image>("Hero").Source=hero.Image;
                Label("BaseLabel").Text=CL("Оригинал · STR","Original · STR");
                Label("CopyLabel").Text=CL("Учебная копия · STR","Training copy · STR");
                UI<Button>("Back").Content=CL("← Назад","← Back");
                var folder=UI<Button>("Folder");
                folder.Content=CL("Папка урока","Lesson folder");
                folder.Click+=delegate{
                    try{Process.Start(new ProcessStartInfo(state.folder){UseShellExecute=true});}
                    catch(Exception ex){Label("Status").Text=ex.GetBaseException().Message;}
                };
                view.Closing+=delegate(object s,System.ComponentModel.CancelEventArgs e){if(waiting)e.Cancel=true;};
                Next.Click+=async delegate{
                    if(state!=null && state.completed==8){view.DialogResult=true;return;}
                    await Run();
                };
                view.Loaded+=async delegate{await Run();};
            }
            internal bool Show(){return view.ShowDialog()==true;}
            async Task Run(){
                if(waiting)return;
                int value=0;
                if(state!=null && state.completed==0 && !Int32.TryParse(Value.Text.Trim(),out value)){
                    Status(CL("Введите целое число.","Enter a whole number."),true);
                    Value.Focus();Value.SelectAll();return;
                }
                waiting=true;Next.IsEnabled=UI<Button>("Back").IsEnabled=false;Value.IsReadOnly=true;
                Status(CL("Проверка…","Checking…"),false);
                try{
                    string payload=editor.json.Serialize(new{attempt=attempt,action=state==null?"read":state.nextAction,value=value});
                    string output=await Task.Run(()=>editor.Backend("course-project",null,input:payload));
                    state=editor.json.Deserialize<Report>(output);
                    Render();
                }catch(Exception e){
                    Status(e.GetBaseException().Message,true);
                    if(state==null)Next.Content=CL("Повторить","Retry");
                }finally{
                    Next.IsEnabled=UI<Button>("Back").IsEnabled=true;
                    Value.IsReadOnly=state==null || state.completed!=0;
                    waiting=false;
                    if(!Value.IsReadOnly){Value.Focus();Value.SelectAll();}
                }
            }
            void Status(string text,bool error){
                var label=Label("Status");
                label.Text=text;
                label.SetResourceReference(TextBlock.ForegroundProperty,error?"ErrorInk":"Muted");
            }
            void Render(){
                int n=state.completed;
                var list=UI<StackPanel>("List");
                list.Children.Clear();
                for(int i=0;i<8;i++){
                    var row=new TextBlock{Text=(i<n?"✓":(i+1).ToString())+"   "+actions[i],TextWrapping=TextWrapping.Wrap,
                        FontWeight=i==n?FontWeights.SemiBold:FontWeights.Normal};
                    row.SetResourceReference(TextBlock.ForegroundProperty,i==n?"Accent":i<n?"Ink":"Muted");
                    var line=new Border{Child=row,Padding=new Thickness(9,8,7,8),CornerRadius=new CornerRadius(6)};
                    if(i==n)line.SetResourceReference(Border.BackgroundProperty,"MenuPortraitField");
                    list.Children.Add(line);
                }
                Label("Count").Text=CL("Выполнено · ","Completed · ")+n+" / 8";
                Label("Task").Text=tasks[n];Label("Hint").Text=hints[n];
                Next.Content=actions[n];
                Label("Base").Text=state.original.ToString();Value.Text=state.value.ToString();
                Label("Diff").Text=n<2?"":state.value==state.original?CL("Значения совпадают","Values match"):
                    CL("Одно изменение · STR +","One change · STR +")+(state.value-state.original);
                Label("Profile").Text=n>=6?CL("Учебный профиль · ","Training profile · ")+state.profile+
                    CL("    Активно · ","    Active · ")+state.active:"";
                Label("Files").Text=n<5?"":"Neptune.svsfield.json\n"+String.Join("\n",state.files);
                UI<Button>("Folder").Visibility=n<5?Visibility.Collapsed:Visibility.Visible;
                Status(n==7?CL("В профиле проверено STR 22.","Profile verified at STR 22."):
                    n==8?CL("Состав профиля восстановлен.","Profile restored."):
                    CL("Урок можно продолжить после закрытия окна.","You can close the window and resume later."),false);
            }
        }
    }
}

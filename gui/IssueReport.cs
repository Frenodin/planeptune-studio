using System;
using System.IO;
using System.Net;
using System.Reflection;
using System.Text;
using System.Text.RegularExpressions;
using System.Threading;
using System.Threading.Tasks;
using System.Windows;
using System.Windows.Controls;
using System.Windows.Markup;

namespace Svs.ModManager {
    internal sealed partial class IssueReport {
        internal enum Area { Manager, Profiles, Catalog, Import, Preview, Project, Export, Scripts, Battle }
        enum Problem { Other, Missing, Access, Invalid, Timeout, IO, Freeze, Visual, Crash }
        // Report suggestions and the local event log never retain free-form error details.
        static Tuple<Area,Problem> recent;
        internal static void Record(Area area,Exception failure) {
            if(failure.GetBaseException() is OperationCanceledException)return;
            var kind=Classify(failure);
            Add("screen."+area.ToString(),kind.ToString());
            recent=Tuple.Create(area,kind);
        }
        static Problem Classify(Exception failure){
            var e=failure.GetBaseException();
            return e is FileNotFoundException || e is DirectoryNotFoundException ? Problem.Missing :
                e is UnauthorizedAccessException ? Problem.Access :
                e is FormatException || e is InvalidDataException ? Problem.Invalid :
                e is TimeoutException ? Problem.Timeout : e is IOException ? Problem.IO : Problem.Other;
        }

        readonly Window window;
        readonly ComboBox area,problem;
        readonly TextBox preview;
        readonly bool en;
        bool sending=false,closed;
        T UI<T>(string name) where T:FrameworkElement {return (T)window.FindName(name);}
        string L(string ru,string english){return en?english:ru;}
        void Text(string name,string text){UI<TextBlock>(name).Text=text;}
        internal static void Show(Window owner,bool editor){
            var form=new IssueReport(owner,editor);
            form.window.ShowDialog();
        }
        IssueReport(Window owner,bool editor){
            en=EditorText.English;
            using(var s=Assembly.GetExecutingAssembly().GetManifestResourceStream("IssueReport.xaml"))
                window=(Window)XamlReader.Load(s);
            window.Owner=owner;
            window.Title=L("Отчёт об ошибке","Report a problem");
            var work=SystemParameters.WorkArea;
            window.MinWidth=Math.Min(window.MinWidth,work.Width);
            window.MinHeight=Math.Min(window.MinHeight,work.Height);
            window.MaxWidth=work.Width;
            window.MaxHeight=work.Height;
            EditorText.Brand(window);
            area=UI<ComboBox>("Area");problem=UI<ComboBox>("Problem");
            preview=UI<TextBox>("Preview");
            var last=recent;
            Text("Heading",window.Title);
            Text("Intro",(last==null?L("Выберите раздел и тип ошибки. ","Choose an area and problem. "):
                L("Проверьте подсказку по последней ошибке этого сеанса. ","Check the suggestion from the last recorded issue in this session. "))+
                L("В отчёте нет путей, имён, файлов, текста исключений и журналов. Код сборки одинаков для всех копий этого файла.",
                  "No paths, names, files, exception text or logs. The build code is shared by all copies of this executable."));
            UI<Label>("AreaLabel").Content=L("Раздел","Area");
            UI<Label>("ProblemLabel").Content=L("Проблема","Problem");
            UI<Label>("PreviewLabel").Content=L("Весь текст отчёта","Full report");
            area.ItemsSource=en?new[]{"Manager","Profiles","Catalog","Import","3D preview","Project","Export","Scripts","Battle test"}:
                new[]{"Менеджер","Профили","Каталог","Импорт","Просмотр 3D","Проект","Экспорт","Скрипты","Проверка боя"};
            problem.ItemsSource=en?new[]{"Other","Missing file","Access denied","Invalid data","Timeout","Read or write","Freeze","Display","Crash"}:
                new[]{"Другое","Файл не найден","Нет доступа","Неверные данные","Нет ответа","Чтение или запись","Зависание","Отображение","Сбой программы"};
            area.SelectedIndex=(int)(last==null?(editor?Area.Project:Area.Manager):last.Item1);
            problem.SelectedIndex=(int)(last==null?Problem.Other:last.Item2);
            UI<Button>("LocalBundle").Content=L("Локальный ZIP…","Local ZIP…");
            UI<Button>("LocalBundle").Click+=LocalBundle;
            var copy=UI<Button>("Copy");
            copy.Content=L("Копировать","Copy");
            copy.Click+=delegate{
                try{Clipboard.SetText(preview.Text);Text("Status",L("Текст скопирован.","Report copied."));}
                catch(Exception){Text("Status",L("Буфер обмена занят.","Clipboard is busy."));}
            };
            UI<Button>("Cancel").Content=L("Закрыть","Close");
            area.SelectionChanged+=delegate{Refresh();};
            problem.SelectionChanged+=delegate{Refresh();};
            window.Closed+=delegate{closed=true;};
            Refresh();
        }

        string Payload(){
            return "{\r\n  \"schema\": \"planeptune.issue.v1\",\r\n  \"studioBuild\": \""+
                typeof(IssueReport).Module.ModuleVersionId.ToString("D")+"\",\r\n  \"language\": \""+L("ru","en")+
                "\",\r\n  \"area\": \""+((Area)area.SelectedIndex).ToString()+
                "\",\r\n  \"problem\": \""+((Problem)problem.SelectedIndex).ToString()+"\"\r\n}";
        }
        void Refresh(){
            preview.Text=Payload();
            Text("Status",L("Отчёт остаётся на компьютере.","This report stays on your computer."));
        }
    }
}

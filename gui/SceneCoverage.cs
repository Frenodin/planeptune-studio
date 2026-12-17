using System;
using System.Collections.Generic;
using System.Linq;
using System.Windows;
using System.Windows.Controls;

namespace Svs.ModManager {
    // One trace per run. Indices always refer to the merged, saved script.
    internal sealed class SceneCoverage {
        internal sealed class Row {
            public int Number {get;set;}
            public string Command {get;set;}
            public string Body {get;set;}
            public int Visits {get;set;}
            public int Outcome {get;set;}
            public string Reason {get;set;}
            public string Result {get{return Caption(Outcome);}}
            public string Report {get{return String.IsNullOrEmpty(Reason)?Body:Reason;}}
        }
        public Row[] Rows=new Row[0];
        public bool Finished;
        bool inProgress;
        public string Error;
        public Row Current;
        static string T(string ru,string en){return EditorText.English?en:ru;}
        public static string Caption(int n){
            switch(n){
                case 1:return T("Исполнено","Executed");
                case 2:return T("Пропущено","Skipped");
                case 3:return T("Не поддержано","Unsupported");
                case 4:return T("Ошибка","Error");
                default:return T("Все команды","All commands");
            }
        }
        public void Start(string[][] lines,char delimiter){
            Rows=lines.Select((line,i)=>new Row{Number=i+1,Command=line[0],Body=String.Join(delimiter.ToString(),line),Outcome=2})
                .Where(r=>!String.IsNullOrWhiteSpace(r.Command) && r.Command!="command").ToArray();
            byLine=Rows.ToDictionary(r=>r.Number);
            inProgress=false;
        }
        Dictionary<int,Row> byLine;
        public void Visit(int index){
            inProgress=byLine.TryGetValue(index+1,out Current);
            if(!inProgress)return;
            Current.Visits++;
            if(Current.Outcome<3){Current.Outcome=1;Current.Reason=null;}
        }
        public void Done(){inProgress=false;}
        public void Omit(string reason){if(Current!=null && Current.Outcome<3){Current.Outcome=2;Current.Reason=reason;}}
        public void Unsupported(string reason){if(Current!=null){Current.Outcome=3;Current.Reason=reason;}}
        public void Fail(string reason){
            Error=reason;
            if(Current!=null){Current.Outcome=4;Current.Reason=reason;}
        }
        public void Close(){
            if(!Finished && inProgress && Current.Outcome==1)Omit(T("Просмотр прерван во время команды.","Playback interrupted during this command."));
            foreach(var r in Rows.Where(r=>r.Visits==0))
                r.Reason=Finished?T("Не посещена на выбранном пути.","Outside the selected route."):
                    T("Не достигнута до остановки.","Not reached before playback stopped.");
        }
        public string Summary(){
            string head=!Finished?T("Неполная симуляция · остановлена","Partial simulation · stopped"):
                Rows.Any(r=>r.Outcome>=3 || r.Outcome==2 && r.Visits>0)?T("Неполная симуляция","Partial simulation"):
                T("Выбранный путь завершён","Selected route complete");
            return head+"   ·   "+String.Join("   ·   ",Enumerable.Range(1,4).Select(k=>Caption(k)+" "+Rows.Count(r=>r.Outcome==k)))+
                (Error==null?"":"\n"+Error);
        }
    }

    internal sealed partial class ScenePlayer {
        internal readonly SceneCoverage trace=new SceneCoverage();
        void Unsupported(string name){
            skipped.Add(name);
            trace.Unsupported(name=="eCHARA_SET_EXPR"?L("Просмотр не воспроизводит смену выражения лица.","Facial expressions are not simulated."):
                trace.Current!=null && trace.Current.Command==name?L("У команды нет обработчика в просмотре.","No simulation handler for this command."):name);
        }
    }

    internal sealed partial class GameEditor {
        private sealed partial class DialogueWindow {
            SceneCoverage lastRun;
            ListBox TraceList {get{return UI<ListBox>("CoverageRows");}}
            SceneCoverage.Row TracePick {get{return TraceList.SelectedItem as SceneCoverage.Row;}}
            static string CT(string ru,string en){return EditorText.English?en:ru;}
            void WireCoverage(){
                UI<TabItem>("CoveragePage").Header=CT("Покрытие команд","Command coverage");
                var filter=UI<ComboBox>("CoverageFilter");
                filter.ItemsSource=Enumerable.Range(0,5).Select(SceneCoverage.Caption).ToArray();
                filter.SelectedIndex=0;
                filter.SelectionChanged+=delegate{ShowTrace();};
                UI<Button>("CoverageJump").Content=CT("К строке","Go to line");
                UI<Button>("CoverageEdit").Content=CT("К редактированию","Go to editor");
                UI<Button>("CoverageJump").Click+=delegate{JumpTrace(false);};
                UI<Button>("CoverageEdit").Click+=delegate{JumpTrace(true);};
                TraceList.MouseDoubleClick+=delegate{JumpTrace(false);};
                TraceList.SelectionChanged+=delegate{TraceDetails();};
                UI<TabControl>("ScenePages").SelectionChanged+=delegate{
                    if(UI<TabItem>("CoveragePage").IsSelected)TraceDetails();
                };
                UI<TextBlock>("CoverageHint").Text=CT("Последний просмотр сохранённой сцены. Строки с числом посещений 0 не были достигнуты. Двойной щелчок открывает строку сценария.",
                    "Last preview of the saved scene. Zero visits means the row was never reached. Double-click to open the script line.");
            }
            void ShowTrace(){
                int filter=UI<ComboBox>("CoverageFilter").SelectedIndex;
                UI<TextBlock>("CoverageSummary").Text=lastRun==null?
                    CT("Запустите «Смотреть сохранённую», затем вернитесь к отчёту.","Use Play saved, then return to this report."):lastRun.Summary();
                TraceList.ItemsSource=lastRun==null?null:lastRun.Rows.Where(r=>filter==0 || r.Outcome==filter).ToArray();
                if(TraceList.Items.Count!=0)TraceList.SelectedIndex=0;
                TraceDetails();
            }
            DraftBlock TraceBlock(int line){
                return blocks.FirstOrDefault(b=>line<b.Saved.ScriptLine && b.Saved.Text.Length>0 &&
                    line>=b.Saved.ScriptLine-b.Saved.Text.Split('\n').Length);
            }
            void TraceDetails(){
                var r=TracePick;
                var block=r==null?null:TraceBlock(r.Number);
                UI<Button>("CoverageJump").IsEnabled=r!=null;
                UI<Button>("CoverageEdit").IsEnabled=r!=null && (lines.Any(l=>l.Saved.ScriptLine==r.Number) ||
                    block!=null && block.Text==block.Saved.Text);
                UI<TextBox>("CoverageDetail").Text=r==null?"":r.Body+(r.Reason==null?"":"\n"+r.Reason)+
                    (block!=null && block.Text!=block.Saved.Text?CT("\nБлок изменён. Сохраните и повторите просмотр.","\nBlock edited. Save and replay."):"");
            }
            void JumpTrace(bool edit){
                var row=TracePick;if(row==null)return;
                var tabs=UI<TabControl>("ScenePages");
                int line=row.Number-1;
                var target=UI<TextBox>("SceneScript");
                var tab=UI<TabItem>("SceneScriptTab");
                if(edit){
                    var speech=lines.FirstOrDefault(l=>l.Saved.ScriptLine==row.Number);
                    if(speech!=null){
                        tabs.SelectedItem=UI<TabItem>("SceneDialogueTab");list.SelectedItem=speech;list.ScrollIntoView(speech);
                        text.Focus();return;
                    }
                    var block=TraceBlock(row.Number);
                    if(block==null || block.Text!=block.Saved.Text)return;
                    commandTarget.SelectedItem=block;target=commandText;tab=UI<TabItem>("SceneCommandsTab");
                    line=row.Number-block.Saved.ScriptLine+block.Saved.Text.Split('\n').Length;
                }
                tabs.SelectedItem=tab;
                target.UpdateLayout();target.Focus();
                if(line<0 || line>=target.LineCount)return;
                int start=target.GetCharacterIndexFromLineIndex(line);
                int length=target.GetLineText(line).TrimEnd('\r','\n').Length;
                target.Select(start,length);target.ScrollToLine(line);
            }
        }
    }
}

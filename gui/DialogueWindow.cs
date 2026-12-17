using System;
using System.ComponentModel;
using System.Diagnostics;
using System.Globalization;
using System.IO;
using System.Linq;
using System.Reflection;
using System.Threading.Tasks;
using System.Windows;
using System.Windows.Automation;
using System.Windows.Controls;
using System.Windows.Input;
using System.Windows.Markup;
using System.Windows.Media;

namespace Svs.ModManager
{
    internal sealed partial class GameEditor
    {
        private sealed partial class DialogueWindow
        {
            private sealed class DraftLine : INotifyPropertyChanged
            {
                public readonly QuestDialogueLine Saved;
                public string Speaker {get {return Saved.Speaker;}}
                public string Text {get; private set;}
                public bool Dirty {get {return Text!=Saved.Text;}}
                public event PropertyChangedEventHandler PropertyChanged;
                public DraftLine(QuestDialogueLine line) {Saved=line; Text=line.Text;}
                public void SetText(string value)
                {
                    if (Text==value) return;
                    Text=value;
                    if (PropertyChanged!=null) PropertyChanged(this,new PropertyChangedEventArgs("Text"));
                }
            }

            private sealed class ExportResult
            {
                public string Path {get;set;}
                public string[] Bundles {get;set;}
            }
            private readonly GameEditor editor;
            private readonly Window view;
            private readonly int questId;
            private readonly ListBox list;
            private readonly TextBox text;
            private QuestSceneData scene;
            private DraftLine[] lines=new DraftLine[0];
            private bool busy, selecting;
            private Autosave draft;
            private string KeyName {get{return "scene-"+scene.id;}}
            public class Recovery{public string source;public string[] lines,blocks;}
            private void Backup(){
                if(!Dirty){draft.Clear(KeyName);return;}
                draft.Schedule(KeyName,Autosave.Json().Serialize(new Recovery{
                    source=scene.script,lines=lines.Select(x=>x.Text).ToArray(),blocks=blocks.Select(x=>x.Text).ToArray()}));
            }
            private void Recover(){
                try{
                    var d=Autosave.Json().Deserialize<Recovery>(System.IO.File.ReadAllText(Autosave.FileFor(KeyName)));
                    if(d.source!=scene.script || d.lines.Length!=lines.Length || d.blocks.Length!=blocks.Length)
                        throw new System.IO.IOException(EditorText.English?"Scene has changed.":"Сцена изменилась.");
                    for(int i=0;i<lines.Length;i++)lines[i].SetText(d.lines[i]);
                    for(int i=0;i<blocks.Length;i++)blocks[i].Text=d.blocks[i];
                    list.SelectedItem=lines.FirstOrDefault(x=>x.Dirty)??Selected;
                    ShowLine();
                    var pick=blocks.FirstOrDefault(x=>x.Dirty)??SelectedBlock;
                    commandTarget.SelectedItem=null;commandTarget.SelectedItem=pick;
                    SetState();
                }catch(Exception e){SetState(e.Message,true);}
            }
            private string exportDirectory;

            private T UI<T>(string name) where T:FrameworkElement {return CardPart<T>(view,name);}
            private DraftLine Selected {get {return list.SelectedItem as DraftLine;}}
            private bool Dirty {get {return lines.Any(line=>line.Dirty) || blocks.Any(block=>block.Dirty);}}

            public DialogueWindow(GameEditor editor,Window owner,CatalogRecord quest,QuestSceneData data)
            {
                this.editor=editor; questId=quest.id;
                using (var stream=Assembly.GetExecutingAssembly().GetManifestResourceStream("QuestScene.xaml"))
                    view=(Window)XamlReader.Load(stream);
                view.Owner=owner;
                view.Resources.MergedDictionaries.Add(editor.window.Resources);
                EditorText.Apply(view);
                view.MaxWidth=SystemParameters.WorkArea.Width;
                view.MaxHeight=SystemParameters.WorkArea.Height;
                view.Title=EditorText.T("Сцена")+" #"+data.id;
                UI<TextBlock>("QuestSceneTitle").Text=view.Title;
                UI<TextBlock>("SceneQuestName").Text=quest.Name+"  "+quest.Number;
                UI<TextBox>("SceneSourcePath").Text=data.source.asset+"    ·    PathID "+data.source.pathID+"\n"+
                    Path.GetFullPath(Path.Combine(editor.game,data.source.bundle));
                UI<Button>("PlayStory").Content=EditorText.English?"▶ Play saved":"▶ Смотреть сохранённую";
                UI<Button>("PlayStory").Click+=delegate{
                    Silence();
                    var saved=scene;
                    lastRun=editor.PlayStory(view,saved.id,null,()=>saved);
                    UI<ComboBox>("CoverageFilter").SelectedIndex=0;
                    ShowTrace();
                    UI<TabControl>("ScenePages").SelectedItem=UI<TabItem>("CoveragePage");
                };
                UI<Button>("LocateSceneSource").Click+=delegate {editor.LocateSourceFile(view,data.source);};
                UI<Button>("CopySceneId").Click+=delegate {editor.CopyValue(data.id.ToString(CultureInfo.InvariantCulture));};
                UI<Button>("SceneBack").Click+=delegate {view.Close();};
                list=UI<ListBox>("SceneLines"); text=UI<TextBox>("DialogueText");
                var tree=UI<TreeView>("SpeakerTree");
                tree.SelectedItemChanged+=delegate {
                    var item=tree.SelectedItem as TreeViewItem;
                    var line=item==null?null:item.Tag as DraftLine;
                    if(line!=null && line!=Selected){list.SelectedItem=line;list.ScrollIntoView(line);}
                };
                var workspace=UI<Grid>("DialogueWorkspace");
                GridLength speakerWidth=workspace.ColumnDefinitions[0].Width;
                bool compact=false;
                workspace.SizeChanged+=delegate {
                    bool next=workspace.ActualWidth<655;
                    if(!compact && !next){workspace.ColumnDefinitions[0].MaxWidth=workspace.ActualWidth-415;return;}
                    if(compact==next)return;
                    compact=next;
                    var column=workspace.ColumnDefinitions[0];
                    if(compact)speakerWidth=column.Width;
                    column.MinWidth=compact?0:125;
                    column.MaxWidth=compact?0:Math.Max(180,workspace.ActualWidth-415);
                    column.Width=compact?new GridLength(0):speakerWidth;
                    workspace.ColumnDefinitions[1].Width=new GridLength(compact?0:10);
                    UI<DockPanel>("SpeakerBrowser").Visibility=UI<GridSplitter>("SpeakerDivider").Visibility=compact?Visibility.Collapsed:Visibility.Visible;
                };
                EditActions.Attach(view,UI<Button>("SaveDialogue"),UI<TextBlock>("DialogueState"),false);
                UI<Button>("UndoLine").Click+=delegate {if(Selected!=null)text.Text=Selected.Saved.Text;};
                list.SelectionChanged+=delegate {ShowLine();};
                text.TextChanged+=delegate {
                    if (selecting || Selected==null) return;
                    Selected.SetText(text.Text.Replace("\r\n","\n").Replace('\r','\n'));
                    SetState();Backup();
                };
                UI<Button>("RestoreDialogueLine").Click+=delegate {if (Selected!=null) text.Text=Selected.Saved.Original;};
                draft=new Autosave(view,msg=>SetState(msg,true));
                UI<Button>("RecoverDialogue").Content=EditorText.English?"Recover draft":"Вернуть черновик";
                UI<Button>("RecoverDialogue").Click+=delegate{Recover();};
                WireVoice();
                WireCommands();WireCoverage();WireLayoutReview();
                UI<Button>("SaveDialogue").Click+=async delegate {await Write(false);};
                UI<Button>("ExportDialogue").Click+=async delegate {await Write(true);};
                UI<Button>("DialogueFolder").Click+=delegate {
                    if (Directory.Exists(exportDirectory)) Process.Start(new ProcessStartInfo(exportDirectory){UseShellExecute=true});
                };
                view.PreviewKeyDown+=async delegate(object sender,KeyEventArgs e) {
                    if (Hotkeys.Is(e,"save")) {e.Handled=true; await Write(false);}
                    else if (e.Key==Key.Escape || (e.SystemKey==Key.Left && Keyboard.Modifiers==ModifierKeys.Alt)) {e.Handled=true; view.Close();}
                };
                view.Closing+=delegate(object sender,CancelEventArgs e) {
                    e.Cancel=busy || (Dirty && MessageBox.Show(view,EditorText.T("Закрыть сцену без сохранения правок?"),view.Title,
                        MessageBoxButton.YesNo,MessageBoxImage.Question,MessageBoxResult.No)!=MessageBoxResult.Yes);
                };
                Populate(data,0);
                UI<TabControl>("ScenePages").SelectedIndex=lines.Length!=0 ? 0 : (blocks.Length!=0 ? 1 : 2);
                SetState();
            }

            public void Show() {
                if(editor.course!=null && editor.course.Lesson.Id=="story" && questId==1230 && scene.id==10230){
                    view.ContentRendered+=delegate{
                        var step=editor.course.Current.Key;
                        if(step!="scene" && step!="line")return;
                        if(step=="scene"){
                            editor.visitedScene=true;
                            editor.CheckLesson();
                        }
                        if(editor.course.Current.Key=="line"){
                            var hint=UI<TextBlock>("CourseSceneHint");
                            hint.Text=CT("Первые шаги · Откройте «Вёрстка RU/EN» и дважды нажмите на строку Рам #13.",
                                         "First steps · Open Layout RU/EN and double-click Ram’s row #13.");
                            hint.Visibility=Visibility.Visible;
                        }
                    };
                }
                view.ShowDialog();
            }

            private void Populate(QuestSceneData data,int selectedRow)
            {
                var previousBlock=SelectedBlock;
                if(scene==null || scene.script!=data.script)lastRun=null;
                scene=data;
                if(UI<TabItem>("LayoutPage").IsSelected)ScheduleLayoutReview();
                lines=data.lines.Select(line=>new DraftLine(line)).ToArray();
                UI<TextBox>("SceneScript").Text=data.script;
                UI<TabItem>("SceneDialogueTab").Header=EditorText.T("Реплики")+" · "+lines.Length;
                UI<TabItem>("SceneDialogueTab").IsEnabled=lines.Length>0;
                var tree=UI<TreeView>("SpeakerTree");
                tree.Items.Clear();
                foreach(var group in lines.GroupBy(line=>line.Speaker)) {
                    var root=new TreeViewItem{Header=group.Key+"  ·  "+group.Count()};
                    foreach(var line in group)root.Items.Add(new TreeViewItem{
                        Header="#"+line.Saved.ScriptLine,Tag=line,ToolTip=line.Saved.Text});
                    tree.Items.Add(root);
                }
                list.ItemsSource=lines;
                list.SelectedItem=lines.FirstOrDefault(line=>line.Saved.Line==selectedRow) ?? lines.FirstOrDefault();
                if (Selected!=null) list.ScrollIntoView(Selected);
                PopulateBlocks(data,previousBlock==null ? selectedRow : previousBlock.Saved.Anchor);
                ShowTrace();
            }

            private void ShowLine()
            {
                var line=Selected;
                selecting=true;
                try {
                    text.Text=line==null ? "" : line.Text;
                    UI<TextBlock>("DialogueLineLabel").Text=line==null ? "" : line.Speaker+"    ·    "+EditorText.T("Строка сцены")+" "+line.Saved.ScriptLine;
                    var voice=UI<TextBlock>("DialogueVoice");
                    voice.Text=line==null ? "" : EditorText.T("ID озвучки")+" "+line.Saved.Voice;
                    voice.Visibility=Shown(line!=null && !String.IsNullOrEmpty(line.Saved.Voice) && line.Saved.Voice!="0");
                    ChangeVoice(line!=null && voice.Visibility==Visibility.Visible);
                    UI<Button>("RestoreDialogueLine").ToolTip=line==null ? null : line.Saved.Original;
                } finally {selecting=false;}
                Buttons();
            }

            private void Buttons()
            {
                UI<Button>("RecoverDialogue").Visibility=Shown(!busy && !Dirty && System.IO.File.Exists(Autosave.FileFor(KeyName)));
                UI<Button>("SaveDialogue").IsEnabled=!busy && Dirty;
                UI<Button>("ExportDialogue").IsEnabled=!busy && !Dirty && scene.total>0;
                UI<Button>("UndoLine").IsEnabled=!busy && Selected!=null && Selected.Dirty;
                UI<Button>("PlayStory").IsEnabled=!busy;
                UI<Button>("RestoreDialogueLine").IsEnabled=!busy && Selected!=null && Selected.Text!=Selected.Saved.Original;
                UI<Button>("SceneBack").IsEnabled=!busy;
                UI<TabControl>("ScenePages").IsEnabled=!busy;
                CommandButtons();
            }

            private void SetState(string message=null,bool error=false,string path=null)
            {
                var state=UI<TextBlock>("DialogueState");
                state.Text=message ?? (Dirty ? EditorText.T("Есть изменения") : EditorText.T("Правки сцены в проекте")+" · "+scene.total);
                EditActions.Feedback(state,error);
                state.ToolTip=path ?? scene.projectPath;
                AutomationProperties.SetHelpText(state,(string)state.ToolTip);
                AutomationProperties.SetItemStatus(state,error ? EditorText.T("Ошибка") : "");
                Buttons();
            }

            private async Task Write(bool export)
            {
                if (busy || (export ? Dirty || scene.total==0 : !Dirty)) return;
                busy=true;
                SetState(EditorText.T(export ? "Экспорт сцен…" : "Сохранение сцены…"));
                string message=null, path=null;
                bool failed=false;
                try {
                    if (export) {
                        var result=await Task.Run(()=>editor.json.Deserialize<ExportResult>(editor.Backend("dialogue-export",null)));
                        exportDirectory=result.Path;
                        UI<Button>("DialogueFolder").Visibility=Visibility.Visible;
                        message=EditorText.T("Экспортировано контейнеров")+" · "+result.Bundles.Length;
                        path=result.Path;
                    } else {
                        var changes=lines.Where(line=>line.Dirty).ToDictionary(line=>line.Saved.Line.ToString(CultureInfo.InvariantCulture),
                            line=>new {expected=line.Saved.Text,text=line.Text});
                        var commands=blocks.Where(block=>block.Dirty).ToDictionary(block=>block.Saved.Anchor.ToString(CultureInfo.InvariantCulture),
                            block=>new {expected=block.Saved.Text,text=block.Text});
                        string request=editor.json.Serialize(new {asset=scene.source.asset,sha256=scene.source.sha256,changes=changes,commands=commands});
                        int selected=Selected==null ? 0 : Selected.Saved.Line;
                        var saved=await Task.Run(()=>editor.json.Deserialize<QuestSceneData>(
                            editor.Backend("dialogue-save",null,input:request,questId:questId)));
                        draft.Clear(KeyName);
                        Populate(saved,selected);
                        exportDirectory=null;
                        UI<Button>("DialogueFolder").Visibility=Visibility.Collapsed;
                        message=EditorText.T("Изменения сохранены");
                    }
                } catch (Exception ex) {message=ex.GetBaseException().Message; failed=true;}
                finally {busy=false; SetState(message,failed,path);}
            }
        }
    }
}

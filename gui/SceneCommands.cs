using System;
using System.Globalization;
using System.Linq;
using System.Windows;
using System.Windows.Controls;

namespace Svs.ModManager
{
    internal sealed partial class GameEditor
    {
        private sealed partial class DialogueWindow
        {
            private sealed class DraftBlock
            {
                public SceneCommandBlock Saved;
                public string Text;
                public string Label {get;set;}
                public bool Dirty {get {return Text!=Saved.Text;}}
            }

            private DraftBlock[] blocks=new DraftBlock[0];
            private ComboBox commandTarget;
            private TextBox commandText;
            private bool loadingBlock;
            private DraftBlock SelectedBlock {get {return commandTarget.SelectedItem as DraftBlock;}}

            private void WireCommands()
            {
                commandTarget=UI<ComboBox>("CommandTarget");
                commandText=UI<TextBox>("CommandText");
                commandTarget.SelectionChanged+=delegate {
                    loadingBlock=true;
                    try {
                        commandText.Text=SelectedBlock==null ? "" : SelectedBlock.Text;
                        commandText.CaretIndex=commandText.Text.Length;
                        commandText.ScrollToEnd();
                    } finally {loadingBlock=false;}
                    CommandButtons();
                };
                commandText.TextChanged+=delegate {
                    if (loadingBlock || SelectedBlock==null) return;
                    SelectedBlock.Text=commandText.Text.Replace("\r\n","\n").Replace('\r','\n').TrimEnd('\n');
                    SetState();Backup();
                };
                UI<Button>("OpenLineCommands").Click+=delegate {
                    if (Selected==null) return;
                    commandTarget.SelectedItem=blocks.FirstOrDefault(b=>b.Saved.Anchor==Selected.Saved.Line);
                    UI<TabControl>("ScenePages").SelectedItem=UI<TabItem>("SceneCommandsTab");
                };
                UI<Button>("RestoreCommands").Click+=delegate {
                    if (SelectedBlock!=null) commandText.Text=SelectedBlock.Saved.Original;
                };
                UI<TextBox>("PauseSeconds").Text=EditorText.English ? "0.5" : "0,5";
                UI<Button>("InsertPause").Click+=delegate {InsertPause();};
            }

            private void PopulateBlocks(QuestSceneData data,int anchor)
            {
                var speech=data.lines.ToDictionary(line=>line.Line);
                blocks=data.blocks.Select(block=>{
                    QuestDialogueLine line;
                    string label;
                    if (speech.TryGetValue(block.Anchor,out line)) {
                        string snippet=line.Text.Replace('\n',' ');
                        if (snippet.Length>80) snippet=snippet.Substring(0,79)+"…";
                        label=line.Speaker+" · "+snippet;
                    } else label=block.Target=="eEND" ? EditorText.T("Конец сцены") : block.Target;
                    return new DraftBlock {Saved=block,Text=block.Text,Label=block.ScriptLine+"   "+label};
                }).ToArray();
                commandTarget.ItemsSource=blocks;
                commandTarget.SelectedItem=blocks.FirstOrDefault(b=>b.Saved.Anchor==anchor) ?? blocks.FirstOrDefault();
                UI<TabItem>("SceneCommandsTab").IsEnabled=blocks.Length!=0;
                UI<TextBlock>("CommandSyntax").Text=EditorText.T(data.delimiter==";"
                    ? "По одной команде в строке. Параметры разделяются точкой с запятой."
                    : "По одной команде в строке. Параметры разделяются запятыми.");
                CommandButtons();
            }

            private void CommandButtons()
            {
                var block=SelectedBlock;
                UI<Button>("OpenLineCommands").Visibility=Shown(Selected!=null && blocks.Any(b=>b.Saved.Anchor==Selected.Saved.Line));
                UI<Button>("InsertPause").IsEnabled=!busy && block!=null;
                UI<Button>("RestoreCommands").IsEnabled=!busy && block!=null && block.Text!=block.Saved.Original;
            }

            private void InsertPause()
            {
                var block=SelectedBlock;
                if (block==null) return;
                var field=UI<TextBox>("PauseSeconds");
                float seconds;
                if (!Single.TryParse(field.Text.Trim().Replace(',','.'),NumberStyles.Float,CultureInfo.InvariantCulture,out seconds)
                        || Single.IsNaN(seconds) || Single.IsInfinity(seconds) || seconds<0) {
                    SetState(EditorText.T("Введите длительность паузы в секундах."),true);
                    field.Focus();
                    field.SelectAll();
                    return;
                }
                string delimiter=scene.delimiter;
                string wait="eWAIT_TIME"+delimiter+seconds.ToString("R",CultureInfo.InvariantCulture)+delimiter;
                string addition=wait+"\r\neRUN"+delimiter;
                commandText.Text=(block.Text.Length==0 ? "" : block.Text+"\n")+addition;
                commandText.CaretIndex=commandText.Text.Length;
                commandText.ScrollToEnd();
            }
        }
    }
}

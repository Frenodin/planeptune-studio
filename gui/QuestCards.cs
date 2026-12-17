using System;
using System.Collections.Generic;
using System.IO;
using System.Threading;
using System.Threading.Tasks;
using System.Windows;
using System.Windows.Controls;

namespace Svs.ModManager
{
    public sealed class QuestText { public string start, finish, reward; }

    public sealed class QuestDetails
    {
        private static readonly string[] Categories={"Сюжетный квест","Побочный квест","Сюжетная зарисовка","Побочная зарисовка","Поручение"};
        public int category, nameId, sceneId;
        public bool sceneRu, sceneEn;
        public QuestText ru, en;
        public string data, conditionError;
        public string CategoryName {get {return EditorText.T(Categories[category]);}}
        public QuestText Summary {get {return EditorText.English ? en : ru;}}
        public bool HasScene {get {return EditorText.English ? sceneEn : sceneRu;}}
    }

    public sealed class QuestDialogueLine
    {
        public int Line {get;set;}
        public int ScriptLine {get;set;}
        public string Speaker {get;set;}
        public string Text {get;set;}
        public string Original {get;set;}
        public string Voice {get;set;}
    }

    public sealed class SceneAward { public string kind; public int id, count, line; }
    public sealed class SceneCommandBlock
    {
        public int Anchor {get;set;}
        public int ScriptLine {get;set;}
        public string Target {get;set;}
        public string Text {get;set;}
        public string Original {get;set;}
    }

    public sealed class QuestSceneData
    {
        public int id, total;
        public GameAsset source;
        public QuestDialogueLine[] lines;
        public SceneCommandBlock[] blocks;
        public SceneAward[] awards;
        public string script, projectPath, delimiter;
    }

    internal sealed partial class GameEditor
    {
        private sealed class QuestPreview
        {
            public CatalogRecord record;
            public CancellationTokenSource pending;
            public QuestSceneData scene;
        }

        private void WireQuestScene(Window view)
        {
            var edit=CardPart<Expander>(view,"QuestConditionEdit");
            edit.Tag=new QuestConditionPanel(this,view,edit);
            var chains=CardPart<Button>(view,"OpenQuestAudit");
            chains.Content=EditorText.English?"Check quest chains…":"Проверить цепочки квестов…";
            chains.Click+=delegate{
                var row=chains.Tag as CatalogRecord;
                if(row!=null)new QuestAudit(this,view,EditorRuntime.Active==null?"":Path.GetFileName(EditorRuntime.Active),row.id).Show();
            };
            CardPart<Button>(view,"OpenQuestScene").Click+=async delegate {
                var preview=CardPart<FrameworkElement>(view,"QuestPanel").Tag as QuestPreview;
                if (preview==null) return;
                if (preview.scene==null) await LoadQuestScene(view,preview);
                else {
                    new DialogueWindow(this,view,preview.record,preview.scene).Show();
                    await LoadQuestScene(view,preview);
                }
            };
            view.Closed+=delegate {CancelQuestScene(view);};
        }

        private static void CancelQuestScene(Window view)
        {
            var panel=CardPart<FrameworkElement>(view,"QuestPanel");
            var preview=panel.Tag as QuestPreview;
            if (preview!=null && preview.pending!=null) preview.pending.Cancel();
            panel.Tag=null;
        }

        private async void FillQuest(Window view,CatalogRecord row)
        {
            var quest=row.quest;
            CardPart<Button>(view,"OpenQuestAudit").Tag=row;
            CardPart<FrameworkElement>(view,"CardStatsPanel").Visibility=Visibility.Collapsed;
            var facts=new List<object> {Metric(EditorText.T("Игровой ID"),row.id,"id_"),
                Metric(EditorText.T("Исходный файл"),Path.GetFileName(row.source.asset),row.source.asset)};
            if (quest.sceneId!=0) facts.Add(Metric(EditorText.T("Сцена"),"#"+quest.sceneId,"event_.event_id_"));
            CardPart<ItemsControl>(view,"IdentityFacts").ItemsSource=facts;
            CardPart<TextBlock>(view,"QuestStart").Text=quest.Summary.start;
            CardPart<TextBlock>(view,"QuestFinish").Text=quest.Summary.finish;
            CardPart<TextBox>(view,"RawItemData").Text=quest.data;
            var status=CardPart<TextBlock>(view,"QuestSceneStatus");
            var rewards=CardPart<TextBlock>(view,"QuestRewards");
            var button=CardPart<Button>(view,"OpenQuestScene");
            button.Visibility=Shown(quest.HasScene);
            if (!quest.HasScene) {
                status.Text=quest.sceneId==0 ? EditorText.T("Сцена не назначена.") :
                    EditorText.T("Файл сцены отсутствует в этой сборке.")+"  #"+quest.sceneId;
                rewards.Text=String.IsNullOrEmpty(quest.Summary.reward) ? EditorText.T("В записи квеста награда не указана.") : quest.Summary.reward;
                return;
            }
            var preview=new QuestPreview {record=row};
            CardPart<FrameworkElement>(view,"QuestPanel").Tag=preview;
            await LoadQuestScene(view,preview);
        }

        private async Task LoadQuestScene(Window view,QuestPreview preview)
        {
            var button=CardPart<Button>(view,"OpenQuestScene");
            var status=CardPart<TextBlock>(view,"QuestSceneStatus");
            var rewards=CardPart<TextBlock>(view,"QuestRewards");
            var quest=preview.record.quest;
            var cancel=new CancellationTokenSource();
            preview.scene=null;
            preview.pending=cancel;
            button.IsEnabled=false;
            button.Content=EditorText.T("Открыть сцену");
            status.Text=EditorText.T("Читаем файл сцены…")+"  #"+quest.sceneId;
            rewards.Text=quest.Summary.reward;
            if (String.IsNullOrEmpty(rewards.Text)) rewards.Text=EditorText.T("Читаем награды сцены…");
            try {
                await Task.Delay(150,cancel.Token);
                var scene=await Task.Run(delegate {
                    return json.Deserialize<QuestSceneData>(Backend("quest-scene",null,token:cancel.Token,questId:preview.record.id));
                },cancel.Token);
                cancel.Token.ThrowIfCancellationRequested();
                if (scene.id!=quest.sceneId) throw new InvalidDataException(EditorText.T("Неверная ссылка на сцену."));
                preview.scene=scene;
                status.Text=Path.GetFileName(scene.source.asset)+"    ·    "+EditorText.T("Реплики")+" "+scene.lines.Length;
                rewards.Text=QuestRewards(quest,scene);
                button.IsEnabled=true;
            } catch (OperationCanceledException) {
            } catch (Exception ex) {
                if (!cancel.IsCancellationRequested) {
                    status.Text=ex.GetBaseException().Message;
                    rewards.Text=(quest.Summary.reward+"\n"+EditorText.T("Не удалось прочитать награды сцены.")).TrimStart();
                    button.Content=EditorText.T("Повторить чтение");
                    button.IsEnabled=true;
                }
            } finally {preview.pending=null; cancel.Dispose();}
        }

        private string QuestRewards(QuestDetails quest,QuestSceneData scene)
        {
            var lines=new List<string>();
            if (!String.IsNullOrEmpty(quest.Summary.reward)) lines.Add(quest.Summary.reward);
            foreach (var award in scene.awards) {
                CatalogRecord item;
                string label=award.kind=="bgm" ? EditorText.T("Музыка в галерее") :
                    linkedRecords.TryGetValue("DbItem/"+award.id,out item) ? item.Name : EditorText.T("Предмет");
                string quantity=award.kind=="item" ? " × "+award.count : "";
                lines.Add(label+" #"+award.id+quantity+"    ·    "+EditorText.T("Строка сцены")+" "+award.line);
            }
            return lines.Count==0 ? EditorText.T("Награда не указана.") : String.Join("\n",lines);
        }

    }
}

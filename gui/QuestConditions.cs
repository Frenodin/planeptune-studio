using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.Globalization;
using System.IO;
using System.Linq;
using System.Threading.Tasks;
using System.Windows;
using System.Windows.Automation;
using System.Windows.Controls;
using System.Windows.Input;
using System.Windows.Media;

namespace Svs.ModManager
{
    public sealed class QuestConditionField
    {
        public string key, ru, en;
        public string[] optionsRu, optionsEn;
        public long original, value;
        public string Label {get {return EditorText.English ? en : ru;}}
    }

    public sealed class QuestConditionGroup
    {
        public string key, ru, en;
        public QuestConditionField[] fields;
        public override string ToString() {return EditorText.English ? en : ru;}
    }

    public sealed class QuestConditionData
    {
        public string path;
        public int total;
        public QuestDetails detail;
        public QuestConditionGroup[] groups;
    }

    internal sealed partial class GameEditor
    {
        private static QuestConditionPanel QuestConditions(Window view)
        {
            return (QuestConditionPanel)CardPart<Expander>(view,"QuestConditionEdit").Tag;
        }

        private sealed class QuestConditionPanel
        {
            private sealed class Draft
            {
                public QuestConditionData Data;
                public string Section;
                public readonly Dictionary<string,string> Values=new Dictionary<string,string>();
                public Draft(QuestConditionData data)
                {
                    Data=data;
                    foreach (var group in data.groups) foreach (var f in group.fields)
                        Values[f.key]=f.value.ToString(CultureInfo.InvariantCulture);
                }
                public bool Different(QuestConditionField f,long saved)
                {
                    long number;
                    return !Parse(Values[f.key],out number) || number!=saved;
                }
                public bool Dirty {get {return Data.groups.Any(g=>g.fields.Any(f=>Different(f,f.value)));}}
            }

            private readonly GameEditor editor;
            private readonly Window view;
            private readonly Expander panel;
            private readonly ComboBox sections;
            private readonly Dictionary<int,Draft> drafts=new Dictionary<int,Draft>();
            private CatalogRecord record;
            private Draft draft;
            private bool reading, writing, hasError;
            private int generation;
            private string folder;
            private QuestConditionGroup Group {get {return sections.SelectedItem as QuestConditionGroup;}}
            private T UI<T>(string name) where T:FrameworkElement {return CardPart<T>(view,name);}
            private static bool Parse(string text,out long value)
            {
                return Int64.TryParse(text.Trim().TrimStart('#'),NumberStyles.Integer,CultureInfo.InvariantCulture,out value);
            }

            public QuestConditionPanel(GameEditor editor,Window view,Expander panel)
            {
                this.editor=editor; this.view=view; this.panel=panel;
                sections=UI<ComboBox>("QuestConditionGroup");
                sections.SelectionChanged+=delegate {ShowFields();};
                panel.Expanded+=async delegate {if (draft==null || !draft.Dirty) await Load(); else Bind(draft);};
                UI<Button>("SaveQuestConditions").Click+=async delegate {await Write(false);};
                UI<Button>("ExportQuestConditions").Click+=async delegate {await Write(true);};
                UI<Button>("ResetQuestCondition").Click+=delegate {
                    if (Group==null) return;
                    foreach (var f in Group.fields) draft.Values[f.key]=f.original.ToString(CultureInfo.InvariantCulture);
                    ShowFields(); State();
                };
                UI<Button>("ReloadQuestConditions").Click+=async delegate {
                    if (draft!=null && draft.Dirty && !Discard()) return;
                    await Load();
                };
                UI<Button>("QuestExportFolder").Click+=delegate {
                    if (Directory.Exists(folder)) Process.Start(new ProcessStartInfo(folder){UseShellExecute=true});
                };
                view.PreviewKeyDown+=async delegate(object sender,KeyEventArgs e) {
                    if (Hotkeys.Is(e,"save") && panel.IsExpanded && panel.IsKeyboardFocusWithin) {
                        e.Handled=true; await Write(false);
                    }
                };
                view.Closing+=delegate(object sender,System.ComponentModel.CancelEventArgs e) {
                    if (writing || (drafts.Values.Any(d=>d.Dirty) && !Discard())) e.Cancel=true;
                };
                view.Closed+=delegate {generation++; record=null;};
            }

            private bool Discard()
            {
                return MessageBox.Show(view,EditorText.T("Отменить несохранённые правки условий квестов?"),view.Title,
                    MessageBoxButton.YesNo,MessageBoxImage.Question,MessageBoxResult.No)==MessageBoxResult.Yes;
            }

            public void Select(CatalogRecord target)
            {
                if (record==target) {
                    if (draft!=null && panel.IsExpanded) {Bind(draft); State();}
                    return;
                }
                if (record!=null && draft!=null && !draft.Dirty) drafts.Remove(record.id);
                generation++;
                reading=false; folder=null; record=target; draft=null;
                panel.IsExpanded=false;
                sections.ItemsSource=null;
                if (record!=null) {
                    drafts.TryGetValue(record.id,out draft);
                    string error=record.quest.conditionError ?? editor.catalog.questProjectError;
                    if (draft!=null || error!=null) panel.IsExpanded=true;
                    State(error,error!=null);
                }
            }

            private async Task Load()
            {
                if (record==null) return;
                var target=record;
                int version=++generation;
                reading=true; State(EditorText.T("Читаем условия квеста…"));
                try {
                    var data=await Task.Run(()=>editor.json.Deserialize<QuestConditionData>(editor.Backend("quest-get",null,questId:target.id)));
                    if (version!=generation) return;
                    draft=drafts[target.id]=new Draft(data);
                    RefreshCard(target,data);
                    Bind(draft); State();
                } catch (Exception ex) {if (version==generation) State(ex.GetBaseException().Message,true);}
                finally {if (version==generation) {reading=false; Buttons();}}
            }

            private void RefreshCard(CatalogRecord target,QuestConditionData data)
            {
                bool changed=target.quest.data!=data.detail.data || target.quest.conditionError!=null;
                target.quest=data.detail;
                if (!changed) return;
                if (record==target) {CancelQuestScene(view); editor.FillQuest(view,target);}
                if (view!=editor.window && editor.heroes.SelectedItem==target) {
                    CancelQuestScene(editor.window); editor.FillQuest(editor.window,target);
                    var parent=QuestConditions(editor.window);
                    if (parent.record==target && parent.draft!=null && !parent.draft.Dirty) {
                        parent.generation++; parent.reading=false; parent.folder=null;
                        var updated=new Draft(data){Section=parent.draft.Section};
                        parent.draft=parent.drafts[target.id]=updated;
                        parent.Bind(updated); parent.State();
                    }
                }
            }

            private void Bind(Draft data)
            {
                string key=data.Section;
                sections.ItemsSource=null;
                sections.ItemsSource=data.Data.groups;
                sections.SelectedItem=data.Data.groups.FirstOrDefault(g=>g.key==key) ?? data.Data.groups[0];
            }

            private long ValueAt(QuestConditionGroup group,int index)
            {
                long value;
                return Parse(draft.Values[group.fields[index].key],out value) ? value : -1;
            }

            private string FieldLabel(QuestConditionGroup group,int index)
            {
                long kind=ValueAt(group,0);
                if (group.key=="trigger") {
                    if (index==1) {
                        if (new long[]{1,2,3,9,11}.Contains(kind)) return EditorText.T("ID карты");
                        if (kind==4 || kind==5 || kind==6) return EditorText.T("Игровой ID противника");
                        if (kind==7) return EditorText.T("ID квеста");
                        if (kind==8) return EditorText.T("Очки арены");
                    } else if (index==2) {
                        if (kind==1) return EditorText.T("Номер точки");
                        if (kind==2) return EditorText.T("Номер входа");
                        if (kind==3) return EditorText.T("Номер выхода");
                        if (kind==5) return EditorText.T("Порог урона, %");
                        if (kind==6) return EditorText.T("Маска исхода боя");
                    }
                } else if (group.key=="goal" && index==1 && kind!=3)
                    return EditorText.T(kind==1 ? "Игровой ID противника" : "ID предмета");
                else if (group.fields[0].key.EndsWith(".type_") && index==2) {
                    if (kind>=3 && kind<=5) return EditorText.T("ID квеста");
                    if (kind==13 || kind==14) return EditorText.T("ID поручения");
                    if (kind==9) return EditorText.T("ID предмета");
                }
                return group.fields[index].Label;
            }

            private void ShowFields()
            {
                var content=UI<WrapPanel>("QuestConditionFields");
                content.Children.Clear();
                var group=Group;
                if (group==null || draft==null) {Reference(); Buttons(); return;}
                draft.Section=group.key;
                long kind=ValueAt(group,0);
                for (int i=0;i<group.fields.Length;i++) {
                    if (i>0 && ((group.fields[0].key.EndsWith(".type_") && kind==0) || (group.key=="goal" && kind==3)))
                        continue;
                    if (group.key=="trigger" && i>0 && (kind==0 || kind==10 || (i==2 && (kind==4 || kind==7 || kind==9 || kind==11))))
                        continue;
                    var field=group.fields[i];
                    string label=FieldLabel(group,i);
                    var slot=new StackPanel {Margin=new Thickness(0,0,9,5)};
                    var caption=new Label {Content=label,Padding=new Thickness(0,0,0,3)};
                    Control input;
                    if (field.optionsRu.Length!=0) {
                        var box=new ComboBox {ItemsSource=EditorText.English ? field.optionsEn : field.optionsRu,
                            SelectedIndex=(int)ValueAt(group,i),MinWidth=field.optionsRu.Length>7 ? 170 : 96,MinHeight=34};
                        box.SelectionChanged+=delegate {
                            if (box.SelectedIndex<0) return;
                            draft.Values[field.key]=box.SelectedIndex.ToString(CultureInfo.InvariantCulture);
                            ShowFields(); State();
                        };
                        input=box;
                    } else {
                        var box=new TextBox {Text=draft.Values[field.key],MinWidth=108};
                        box.TextChanged+=delegate {draft.Values[field.key]=box.Text; Reference(); State();};
                        input=box;
                    }
                    input.ToolTip=field.key; caption.Target=input;
                    AutomationProperties.SetAutomationId(input,"QuestField."+field.key);
                    AutomationProperties.SetName(input,label);
                    slot.Children.Add(caption); slot.Children.Add(input); content.Children.Add(slot);
                }
                Reference(); Buttons();
            }

            private void Reference()
            {
                var hint=UI<TextBlock>("QuestConditionRef");
                var group=Group;
                string text="";
                if (group!=null && draft!=null) {
                    long kind=ValueAt(group,0);
                    string prefix=null; int idx=0;
                    if (group.fields[0].key.EndsWith(".type_")) {
                        if ((kind>=3 && kind<=5) || kind==13 || kind==14) {prefix="quest/"; idx=2;}
                        else if (kind==9) {prefix="DbItem/"; idx=2;}
                    } else if (group.key=="trigger" && kind==7) {prefix="quest/"; idx=1;}
                    else if (group.key=="trigger" && (kind==4 || kind==5 || kind==6)) {prefix="enemy/"; idx=1;}
                    else if (group.key=="goal" && kind!=3) {prefix=kind==1 ? "enemy/" : "DbItem/"; idx=1;}
                    if (prefix!=null) {
                        CatalogRecord linked;
                        if (editor.linkedRecords.TryGetValue(prefix+ValueAt(group,idx),out linked))
                            text=linked.Name+"  "+linked.Number;
                    }
                }
                hint.Text=text; hint.Visibility=Shown(text.Length>0);
            }

            private void Buttons()
            {
                bool ready=draft!=null && !writing && !reading;
                sections.IsEnabled=UI<Panel>("QuestConditionFields").IsEnabled=ready;
                UI<Button>("SaveQuestConditions").IsEnabled=ready && draft.Dirty;
                UI<Button>("ResetQuestCondition").IsEnabled=ready && Group!=null && Group.fields.Any(f=>draft.Different(f,f.original));
                UI<Button>("ExportQuestConditions").IsEnabled=ready && !drafts.Values.Any(d=>d.Dirty) && draft.Data.total>0;
                UI<Button>("ReloadQuestConditions").IsEnabled=record!=null && !writing && !reading;
                UI<Button>("ReloadQuestConditions").Visibility=Shown(hasError || (draft!=null && draft.Dirty));
                UI<Button>("QuestExportFolder").Visibility=Shown(folder!=null);
            }

            private void State(string message=null,bool error=false,string path=null)
            {
                var status=UI<TextBlock>("QuestConditionState");
                hasError=error;
                var pending=drafts.Where(pair=>pair.Value.Dirty).Select(pair=>"#"+pair.Key).ToArray();
                status.Text=message ?? (pending.Length>0 ? EditorText.T("Есть изменения")+" · "+String.Join(", ",pending)
                    : draft==null ? "" : EditorText.T("Изменено квестов в проекте")+" · "+draft.Data.total);
                status.Foreground=error ? Brushes.Firebrick : Brushes.DimGray;
                status.ToolTip=path ?? (draft==null ? "" : draft.Data.path);
                AutomationProperties.SetHelpText(status,(string)status.ToolTip);
                AutomationProperties.SetItemStatus(status,error ? EditorText.T("Ошибка") : "");
                Buttons();
            }

            private sealed class ExportResult
            {
                public string Path {get;set;}
                public string[] Bundles {get;set;}
            }

            private async Task Write(bool export)
            {
                if (draft==null || reading || writing || (export ? drafts.Values.Any(d=>d.Dirty) || draft.Data.total==0 : !draft.Dirty)) return;
                var target=record;
                var active=draft;
                writing=true;
                State(EditorText.T(export ? "Экспорт квестов…" : "Сохранение условий…"));
                try {
                    if (export) {
                        var result=await Task.Run(()=>editor.json.Deserialize<ExportResult>(editor.Backend("quest-export",null)));
                        if (record==target) {folder=result.Path; State(EditorText.T("Экспортировано контейнеров")+" · "+result.Bundles.Length,false,folder);}
                    } else {
                        var changes=new Dictionary<string,object>();
                        foreach (var g in active.Data.groups.Where(g=>g.fields.Any(f=>active.Different(f,f.value)))) {
                            var values=new Dictionary<string,long>();
                            foreach (var f in g.fields) {
                                long value;
                                if (!Parse(active.Values[f.key],out value))
                                    throw new InvalidDataException(EditorText.T("Введите целое число")+" · "+g+" · "+f.Label);
                                values[f.key]=value;
                            }
                            changes[g.key]=new {expected=g.fields.ToDictionary(f=>f.key,f=>f.value),values=values};
                        }
                        var s=target.source;
                        string request=editor.json.Serialize(new {source=new {s.asset,s.pathID,s.sha256},changes=changes});
                        var data=await Task.Run(()=>editor.json.Deserialize<QuestConditionData>(
                            editor.Backend("quest-save",null,input:request,questId:target.id)));
                        var saved=new Draft(data){Section=active.Section};
                        drafts[target.id]=saved;
                        RefreshCard(target,data);
                        if (record==target) {
                            generation++; reading=false;
                            folder=null; draft=saved; Bind(saved); State(EditorText.T("Изменения сохранены"));
                        }
                    }
                } catch (Exception ex) {if (record==target) State(ex.GetBaseException().Message,true);}
                finally {writing=false; Buttons();}
            }
        }
    }
}

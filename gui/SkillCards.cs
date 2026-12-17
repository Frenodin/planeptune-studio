using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.Globalization;
using System.IO;
using System.Linq;
using System.Reflection;
using System.Threading.Tasks;
using System.Windows;
using System.Windows.Automation;
using System.Windows.Controls;
using System.Windows.Controls.Primitives;
using System.Windows.Input;
using System.Windows.Markup;
using System.Windows.Media;

namespace Svs.ModManager
{
    public sealed class SkillChoice
    {
        public int id, power, duration, interval;
        public string ru, en;
        public string Label {get {return EditorText.English ? en : ru;}}
        public override string ToString() {return Label;}
    }

    public sealed class SkillField
    {
        public string key, ru, en, choices;
        public string Label {get {return EditorText.English ? en : ru;}}
    }

    public sealed class SkillUnlock {public int id, hero, level;}

    public sealed class SkillDetails
    {
        public int type, nameId, descriptionId, direction, hddDirection;
        public string description, descriptionEn, action, vfx, icon;
        public SkillUnlock[] unlocks, nativeUnlocks;
        public bool assignable;
        public Dictionary<string,double> values, edits;
        public double Value(string key) {double v; return edits.TryGetValue(key,out v) ? v : values[key];}
    }

    public sealed class SkillResult
    {
        public string path, bundle;
        public int total;
        public bool adapter;
        public Dictionary<string,double> edits;
        public Dictionary<string,int> assignments;
        public SkillUnlock[] unlocks;
    }

    internal sealed partial class GameEditor
    {
        private static string StatusSlot(int i) {return "unusual_id_["+i+"]";}
        private SkillChoice SkillOption(string group,double id) {return catalog.skillChoices[group].First(c=>c.id==id);}
        private static string TSkill(string text) {return EditorText.T(text);}

        private void FillLearnedSkills(Window view,CatalogRecord hero)
        {
            var links=from r in catalog.records where r.skill!=null
                      from u in r.skill.unlocks where u.hero==hero.id orderby u.level,r.id
                      select new CardLink {Card=r,Title=r.Name+"  "+r.Number,Detail=SkillOption("type",r.skill.type).Label+
                          "   ·   "+TSkill("Уровень")+" "+u.level,Field="DbUnlock #"+u.id,AutomationId="HeroSkill/"+r.id};
            CardPart<ItemsControl>(view,"LearnedSkills").ItemsSource=links.ToList();
        }

        private void FillSkill(Window view,CatalogRecord row)
        {
            var s=row.skill;
            CardPart<Button>(view,"EditSkill").Tag=row;
            var assign=CardPart<Button>(view,"AssignSkill");
            assign.Tag=row; assign.Visibility=Shown(s.assignable);
            var trial=CardPart<Button>(view,"TestAssignedSkill");
            trial.Tag=row; trial.Visibility=Shown(s.assignable);
            CardPart<ItemsControl>(view,"IdentityFacts").ItemsSource=new[] {
                Metric(TSkill("Игровой ID"),row.id,"DbSkill"),Metric(TSkill("Тип"),SkillOption("type",s.type).Label,"skill_type_"),
                Metric(TSkill("Ранг"),SkillOption("skill_rank_",s.Value("skill_rank_")).Label,"skill_rank_")};
            CardPart<TextBlock>(view,"SkillDescription").Text=EditorText.English ? s.descriptionEn : s.description;
            CardPart<TextBlock>(view,"SkillEffectSummary").Text=String.Join("   ·   ",
                new[]{"skill_effect_","skill_effect_target_","skill_effect_range_","attack_type_","attribute_type_"}
                    .Select(k=>SkillOption(k,s.Value(k)).Label));
            var states=Enumerable.Range(0,10).Select(i=>s.Value(StatusSlot(i))).Where(id=>id>0).Select(id=> {
                var c=SkillOption("status",id);
                return c.Label+"  #"+c.id+"   ·   "+TSkill("Сила")+" "+c.power+"   ·   "+TSkill("Длительность")+" "+c.duration+
                    (c.interval==0 ? "" : "   ·   "+TSkill("Интервал")+" "+c.interval);
            });
            CardPart<TextBlock>(view,"SkillStates").Text=String.Join("\n",states);
            CardPart<TextBlock>(view,"SkillStates").Visibility=Shown(CardPart<TextBlock>(view,"SkillStates").Text.Length>0);
            CardPart<TextBlock>(view,"SkillUnlocks").Text=String.Join("\n",s.unlocks.Select(u=>
                linkedRecords["hero/"+u.hero].Name+"  #"+u.hero+"   ·   "+TSkill("Уровень изучения")+" "+u.level+"   ·   DbUnlock #"+u.id));
            CardPart<TextBlock>(view,"SkillUnlocks").Visibility=Shown(s.unlocks.Length>0);
            var action=new List<string>();
            if (!String.IsNullOrEmpty(s.action)) action.Add(TSkill("Действие")+" · "+s.action);
            if (!String.IsNullOrEmpty(s.vfx)) action.Add(TSkill("Эффект на цели")+" · "+s.vfx);
            if (s.direction!=0 || s.hddDirection!=0) action.Add(TSkill("Постановка")+" · "+TSkill("Обычная форма")+" #"+s.direction+" / HDD #"+s.hddDirection);
            if (catalog.skillProjectError!=null) action.Add(catalog.skillProjectError);
            CardPart<TextBlock>(view,"SkillMotion").Text=String.Join("\n",action);
            CardPart<FrameworkElement>(view,"CardStatsPanel").Visibility=Visibility.Visible;
            CardPart<TextBlock>(view,"StatsTitle").Text=TSkill("Параметры навыка");
            CardPart<ItemsControl>(view,"HeroStats").ItemsSource=catalog.skillFields.Take(4).Select(f=>Metric(f.Label,s.Value(f.key),f.key)).ToArray();
        }

        private void EditSkill(Window owner,CatalogRecord row,bool learning=false)
        {
            if (row==null || row.skill==null) return;
            new SkillDialog(this,owner,row,learning).Show();
            FillRecord(owner,row);
            var active=heroes.SelectedItem as CatalogRecord;
            if (owner!=window && active!=null && (active==row || active.kind=="hero")) DisplayRecord(active);
        }

        private sealed class SkillDialog
        {
            private readonly GameEditor editor;
            private readonly CatalogRecord row;
            private readonly Window view;
            private readonly Dictionary<string,Control> inputs=new Dictionary<string,Control>();
            private readonly Dictionary<string,string> labels=new Dictionary<string,string>();
            private readonly Dictionary<string,CheckBox> learners=new Dictionary<string,CheckBox>();
            private readonly Dictionary<string,TextBox> levels=new Dictionary<string,TextBox>();
            private Dictionary<string,int> savedAssignments=new Dictionary<string,int>(), draftAssignments=new Dictionary<string,int>();
            private Dictionary<string,double> draft;
            private bool busy, ready, filling, valid;
            private int total;
            private string exportDirectory;

            private T UI<T>(string name) where T:FrameworkElement {return CardPart<T>(view,name);}
            private static string Number(double n) {return n.ToString("R",CultureInfo.InvariantCulture);}
            private bool Dirty {get {return ready && (!valid || draft.Count!=row.skill.edits.Count ||
                draft.Any(p=>!row.skill.edits.ContainsKey(p.Key) || row.skill.edits[p.Key]!=p.Value) ||
                draftAssignments.Count!=savedAssignments.Count || draftAssignments.Except(savedAssignments).Any());}}

            public SkillDialog(GameEditor editor,Window owner,CatalogRecord row,bool learning)
            {
                this.editor=editor; this.row=row;
                using (var stream=Assembly.GetExecutingAssembly().GetManifestResourceStream("SkillWindow.xaml"))
                    view=(Window)XamlReader.Load(stream);
                view.Resources.MergedDictionaries.Add(editor.window.Resources);
                EditorText.Apply(view); view.Owner=owner;
                view.MaxWidth=SystemParameters.WorkArea.Width; view.MaxHeight=SystemParameters.WorkArea.Height;
                view.Title=TSkill("Параметры навыка")+" · "+row.Name;
                UI<TextBlock>("SkillTitle").Text=row.Name;
                UI<TextBlock>("SkillIdentity").Text="DbSkill "+row.Number+"   ·   "+editor.SkillOption("type",row.skill.type).Label+"   ·   "+row.skill.action;
                foreach (var f in editor.catalog.skillFields) AddField(UI<UniformGrid>("SkillInputs"),f.key,f.Label,f.choices);
                for (int i=0;i<10;i++) AddField(UI<UniformGrid>("SkillStateInputs"),StatusSlot(i),TSkill("Слот")+" "+(i+1),"status");
                UI<TabItem>("SkillLearningTab").Visibility=Shown(row.skill.assignable);
                if (row.skill.assignable) {
                    foreach (var hero in editor.catalog.records.Where(r=>r.kind=="hero").OrderBy(r=>r.id)) AddLearner(hero);
                    if (learning) UI<TabItem>("SkillLearningTab").IsSelected=true;
                }
                UI<Button>("SkillBack").Click+=delegate {view.Close();};
                EditActions.Attach(view,UI<Button>("SkillSave"),UI<TextBlock>("SkillState"),false);
                UI<Button>("SkillRevert").Click+=delegate {Populate(row.skill.edits,row.skill.unlocks);};
                UI<Button>("SkillSave").Click+=async delegate {await Run("skill-save");};
                UI<Button>("SkillExport").Click+=async delegate {await Run("skill-export");};
                UI<Button>("SkillReset").Click+=delegate {Populate(new Dictionary<string,double>(),row.skill.nativeUnlocks);};
                UI<Button>("SkillFolder").Click+=delegate {
                    if (Directory.Exists(exportDirectory)) Process.Start(new ProcessStartInfo(exportDirectory){UseShellExecute=true});
                };
                view.PreviewKeyDown+=async delegate(object sender,KeyEventArgs e) {
                    if (e.Key==Key.Escape && !(Keyboard.FocusedElement is ComboBox && ((ComboBox)Keyboard.FocusedElement).IsDropDownOpen)) {e.Handled=true;view.Close();}
                    else if (Hotkeys.Is(e,"save") && UI<Button>("SkillSave").IsEnabled) {e.Handled=true;await Run("skill-save");}
                };
                view.Closing+=delegate(object sender,System.ComponentModel.CancelEventArgs e) {
                    if (busy) e.Cancel=true;
                    else if (Dirty && MessageBox.Show(view,TSkill("Закрыть текущие изменения без сохранения?"),view.Title,
                        MessageBoxButton.YesNo,MessageBoxImage.Question,MessageBoxResult.No)!=MessageBoxResult.Yes) e.Cancel=true;
                };
                view.Loaded+=async delegate {await Run("skill-get");};
            }

            public void Show() {view.ShowDialog();}

            private void AddField(Panel host,string key,string title,string choices)
            {
                var cell=new StackPanel {Margin=new Thickness(7,3,7,8)};
                var label=new Label {Content=title,Padding=new Thickness(0,0,0,2)};
                var native=row.skill.values[key];
                Control input;
                string original;
                if (choices==null) {
                    var box=new TextBox {Padding=new Thickness(6,3,6,3)};
                    box.TextChanged+=delegate {if (!filling && ready) Changed();};
                    input=box; original=Number(native);
                } else {
                    var box=new ComboBox {ItemsSource=editor.catalog.skillChoices[choices],VerticalContentAlignment=VerticalAlignment.Center};
                    box.SelectionChanged+=delegate {if (!filling && ready) Changed();};
                    input=box; original=editor.SkillOption(choices,native).Label;
                }
                label.Target=input; input.MinHeight=28;
                input.ToolTip=key+"   ·   "+TSkill("В игре")+" · "+original;
                AutomationProperties.SetAutomationId(input,"SkillValue/"+key); AutomationProperties.SetName(input,title);
                cell.Children.Add(label); cell.Children.Add(input); host.Children.Add(cell);
                inputs.Add(key,input); labels.Add(key,title);
            }

            private void AddLearner(CatalogRecord hero)
            {
                var grid=UI<Grid>("SkillLearningRows");
                int index=grid.RowDefinitions.Count;
                grid.RowDefinitions.Add(new RowDefinition {Height=GridLength.Auto});
                string key=hero.id.ToString(CultureInfo.InvariantCulture), title=hero.Name+"   "+hero.Number;
                var stripe=new Border {BorderBrush=Brushes.Gainsboro,BorderThickness=new Thickness(0,0,0,1)};
                Grid.SetRow(stripe,index); Grid.SetColumnSpan(stripe,2); grid.Children.Add(stripe);
                var check=new CheckBox {Content=title,VerticalContentAlignment=VerticalAlignment.Center,VerticalAlignment=VerticalAlignment.Center,
                    Margin=new Thickness(6,4,8,4)};
                var level=new TextBox {HorizontalContentAlignment=HorizontalAlignment.Center,MinHeight=27,MaxWidth=85,
                    VerticalContentAlignment=VerticalAlignment.Center,Margin=new Thickness(6,4,6,4),ToolTip=title+" · 1–"+editor.catalog.heroLevelCaps[key]};
                AutomationProperties.SetAutomationId(check,"LearnHero/"+key);
                AutomationProperties.SetAutomationId(level,"LearnLevel/"+key);
                AutomationProperties.SetName(level,title+" · "+TSkill("Уровень изучения"));
                Grid.SetRow(check,index); Grid.SetRow(level,index); Grid.SetColumn(level,1);
                grid.Children.Add(check); grid.Children.Add(level);
                learners.Add(key,check); levels.Add(key,level);
                RoutedEventHandler toggle=delegate {
                    level.IsEnabled=check.IsChecked==true;
                    if (filling || !ready) return;
                    if (level.IsEnabled) level.Text=(string)level.Tag;
                    else {level.Tag=level.Text; level.Text="";}
                    Changed();
                };
                check.Checked+=toggle; check.Unchecked+=toggle;
                level.TextChanged+=delegate {if (ready && !filling) Changed();};
            }

            private void Populate(Dictionary<string,double> values,SkillUnlock[] grants)
            {
                filling=true;
                try {
                    foreach (var p in inputs) {
                        double v;
                        if (!values.TryGetValue(p.Key,out v)) v=row.skill.values[p.Key];
                        var box=p.Value as ComboBox;
                        if (box==null) ((TextBox)p.Value).Text=Number(v);
                        else box.SelectedItem=box.Items.Cast<SkillChoice>().First(c=>c.id==v);
                    }
                    foreach (var p in learners) {
                        var hero=editor.linkedRecords["hero/"+p.Key];
                        var grant=grants.FirstOrDefault(u=>u.hero==hero.id);
                        var level=levels[p.Key];
                        level.Tag=Number(grant==null ? Math.Max(1,hero.level) : grant.level);
                        level.Text=grant==null ? "" : (string)level.Tag;
                        p.Value.IsChecked=grant!=null;
                        level.IsEnabled=grant!=null;
                    }
                } finally {filling=false;}
                Changed();
            }

            private static bool ReadNumber(string key,string text,out double v)
            {
                if (key=="scope_") {
                    float f;
                    bool ok=Single.TryParse(text.Replace(',','.'),NumberStyles.Float,CultureInfo.InvariantCulture,out f) &&
                        f>=0 && !Single.IsNaN(f) && !Single.IsInfinity(f);
                    v=f; return ok;
                }
                long n;
                bool parsed=Int64.TryParse(text,NumberStyles.Integer,CultureInfo.InvariantCulture,out n);
                bool signed=key=="attribute_power_" || key=="combo_feature_power_";
                v=n; return parsed && (signed ? n>=Int32.MinValue && n<=Int32.MaxValue :
                    n>=(key=="hit_count_" ? 1 : 0) && n<=UInt32.MaxValue);
            }

            private void Changed()
            {
                string invalid=null;
                draft=new Dictionary<string,double>();
                foreach (var p in inputs) {
                    var box=p.Value as ComboBox; double value;
                    if (box==null) {
                        if (!ReadNumber(p.Key,((TextBox)p.Value).Text,out value)) {
                            p.Value.BorderBrush=Brushes.Firebrick; invalid=invalid ?? labels[p.Key]; continue;
                        }
                        p.Value.ClearValue(Control.BorderBrushProperty);
                    } else value=((SkillChoice)box.SelectedItem).id;
                    if (value!=row.skill.values[p.Key]) draft.Add(p.Key,value);
                }
                draftAssignments=new Dictionary<string,int>();
                foreach (var p in learners) {
                    var level=levels[p.Key];
                    int value=0;
                    if (p.Value.IsChecked==true && (!Int32.TryParse(level.Text,NumberStyles.None,CultureInfo.InvariantCulture,out value) ||
                        value<1 || value>editor.catalog.heroLevelCaps[p.Key])) {
                        level.BorderBrush=Brushes.Firebrick;
                        invalid=invalid ?? p.Value.Content+" · 1–"+editor.catalog.heroLevelCaps[p.Key];
                        continue;
                    }
                    level.ClearValue(Control.BorderBrushProperty);
                    var native=row.skill.nativeUnlocks.FirstOrDefault(u=>u.hero==editor.linkedRecords["hero/"+p.Key].id);
                    if (value!=(native==null ? 0 : native.level)) draftAssignments.Add(p.Key,value);
                }
                valid=invalid==null;
                State(valid ? (Dirty ? TSkill("Есть изменения") : TSkill("Сохранено навыков")+" · "+total) :
                    TSkill("Проверьте значение")+" · "+invalid,!valid);
            }

            private void State(string message,bool error=false)
            {
                var state=UI<TextBlock>("SkillState");
                state.Text=message; EditActions.Feedback(state,error);
                AutomationProperties.SetItemStatus(state,error ? TSkill("Ошибка") : "");
                UI<TabControl>("SkillTabs").IsEnabled=!busy && ready;
                UI<Button>("SkillRevert").IsEnabled=!busy && Dirty;
                UI<Button>("SkillSave").IsEnabled=!busy && valid && Dirty;
                UI<Button>("SkillExport").IsEnabled=!busy && ready && !Dirty && total>0;
                UI<Button>("SkillReset").IsEnabled=!busy && ready && (!valid || draft.Count>0 || draftAssignments.Count>0);
                UI<Button>("SkillBack").IsEnabled=!busy;
            }

            private async Task Run(string verb)
            {
                if (busy) return;
                busy=true;
                State(TSkill("Чтение игровых таблиц…"));
                string message; bool failed=false;
                try {
                    string request=verb=="skill-save" ? editor.json.Serialize(new {expected=row.skill.edits,edits=draft,
                        expectedAssignments=savedAssignments,assignments=draftAssignments}) : null;
                    var data=await Task.Run(()=>editor.json.Deserialize<SkillResult>(editor.Backend(verb,null,skillId:row.id,input:request)));
                    total=data.total;
                    if (verb=="skill-export") {
                        exportDirectory=data.path;
                        UI<Button>("SkillFolder").Visibility=Visibility.Visible;
                        message=TSkill("Экспорт готов")+" · "+Path.GetFileName(data.bundle);
                        if (data.adapter) message+=" + StudioSkillAssignments";
                    } else {
                        row.skill.edits=data.edits; row.skill.unlocks=data.unlocks; savedAssignments=data.assignments; ready=true;
                        Populate(data.edits,data.unlocks);
                        message=TSkill("Сохранено навыков")+" · "+total;
                    }
                    UI<TextBlock>("SkillState").ToolTip=data.path;
                } catch (Exception ex) {message=ex.GetBaseException().Message; failed=true;}
                finally {busy=false;}
                State(message,failed);
            }
        }
    }
}

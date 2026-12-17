using System;
using System.Collections.Generic;
using System.Globalization;
using System.Linq;
using Planeptune.Rules;
using System.Windows;
using System.Windows.Automation;
using System.Windows.Controls;
using System.Windows.Controls.Primitives;

namespace Svs.ModManager
{
    internal sealed partial class GameEditor
    {
        private readonly Dictionary<string, TextBox> statBoxes = new Dictionary<string, TextBox>();
        private readonly Dictionary<string, TextBox> rewardBoxes = new Dictionary<string, TextBox>();
        private static readonly string[] StatKeys = { "level", "ap_base", "ap_max", "str", "vit", "int", "men", "agi", "tec", "spd", "luk" };
        private static readonly string[] RewardKeys = { "exp", "money", "discCoins", "item" };
        private static readonly string[] StatLabels = { "Уровень", "Базовый AP", "Максимум AP", "STR", "VIT", "INT", "MEN", "AGI", "TEC", "SPD", "LUK" };
        private static readonly string[] RewardLabels = { "Опыт", "Кредиты", "Дисковые монеты", "ID предмета" };
        private bool SameSource(CatalogRecord row)
        {
            return project != null && row != null && row.kind == Member.sourceKind && row.id == Member.sourceId;
        }

        private CatalogRecord Record(string kind, int number)
        {
            return catalog.records.First(r => r.kind == kind && r.id == number);
        }

        private void InitializeEnemyFields()
        {
            Element<ComboBox>("PartyLimit").SelectionChanged+=delegate{
                int limit=Element<ComboBox>("PartyLimit").SelectedIndex;
                if(filling || limit<0 || project==null || project.partyLimit==limit)return;
                project.partyLimit=limit;
                FieldsChanged();
            };
            SetupDifficulty();SetupEconomy();SetupMechanics();SetupStatuses();SetupDamage();
            PhaseLabels();
            Element<Button>("AddPhase").Click+=delegate{
                int prev=100;
                if(phaseRows.Count>0 && (!Int32.TryParse(phaseRows.Last()[0].Text,out prev) || prev<2))return;
                AddPhase(new BossPhase{hp=prev/2,attack=125,defense=100});
                FieldsChanged();
            };
            AddFields("StatFields", "Stat", StatKeys, StatLabels, statBoxes);
            AddFields("RewardFields", "Reward", RewardKeys, RewardLabels, rewardBoxes);
            Element<ComboBox>("AiProfile").SelectionChanged += delegate {
                if (filling || project == null) return;
                SetAttacks(null);
                FieldsChanged();
            };
            ActionButton("MoreIds", delegate { ShowRelatedIds(); });
            ActionButton("EncounterIds", delegate { ShowEncounterIds(); });
        }

        private void AddFields(string panelName, string prefix, string[] keys, string[] labels, Dictionary<string, TextBox> boxes)
        {
            var container = Element<Panel>(panelName);
            for (int i = 0; i < keys.Length; i++) {
                var box = new TextBox { MinWidth = 40 };
                string key = keys[i];
                var label = new Label { Target = box };
                EditorText.Bind(label, ContentControl.ContentProperty, labels[i]);
                AutomationProperties.SetAutomationId(box, prefix + Char.ToUpperInvariant(key[0]) + key.Substring(1));
                AutomationProperties.SetLabeledBy(box, label);
                var cell = new StackPanel { Margin = new Thickness(0, 0, 7, 5) };
                cell.Children.Add(label);
                cell.Children.Add(box);
                container.Children.Add(cell);
                boxes.Add(key, box);
                box.TextChanged += delegate { FieldsChanged(); };
            }
        }

        private void StartCopy(bool append)
        {
            var row = heroes.SelectedItem as CatalogRecord;
            if (row == null || catalog.scenario == null || row.aiProfiles == null || row.aiProfiles.Length == 0) return;
            if (append) {
                if (project == null || !valid || project.enemies.Count >= location.slots.Length) return;
                CommitMember();
            } else if (dirty && !Discard()) return;
            var template = catalog.scenario.draft;
            var value = NewEnemy(row);
            if (!append) {
                if (location.custom != null) { value.x = 0; value.z = 0; }
                Edit(new EncounterProject { format = location.custom == null ? template.format : 4, custom = location.custom, build = template.build, map = location.map,
                    battle = location.battle, locator = location.locator, enemies = new List<EncounterEnemy> { value } }, null, null);
                return;
            }
            int free = FreeCloneId();
            if (free == 0) { Message(EditorText.T("Нет свободного ID для копии."), null, true); return; }
            value.id = free;
            var suggested = new[] { new Point(3, 4), new Point(-3, 4), new Point(3, -4), new Point(-3, -4),
                new Point(0, 6), new Point(0, -6), new Point(6, 0) };
            double spacing = Math.Min(1,location.radius / 8);
            Point point = suggested.Select(p => new Point(p.X*spacing,p.Y*spacing)).First(p => project.enemies.All(e => e.x != p.X || e.z != p.Y) &&
                location.stockRows.All(r => r["position_x_"] != p.X || r["position_z_"] != p.Y));
            value.x = point.X;
            value.z = point.Y;
            project.enemies.Add(value);
            memberIndex = project.enemies.Count - 1;
            ClearEvidence();
            DisplayMember();
            if (drawerOpen) SetDrawer(false);
            SelectPlacement();
            Message(EditorText.T("Добавлен противник") + " · " + value.name, null);
        }

        private int FreeCloneId()
        {
            var used=new HashSet<int>(catalog.scenario.occupiedIds.Concat(projectEncounters.SelectMany(g=>g.enemies).Select(e=>e.id)));
            int start=catalog.scenario.draft.enemies[0].id;
            return Enumerable.Range(start,65536-start).Concat(Enumerable.Range(1,start-1)).FirstOrDefault(n=>!used.Contains(n));
        }

        private EncounterEnemy NewEnemy(CatalogRecord row)
        {
            if (row==null || row.aiProfiles==null || row.aiProfiles.Length==0) return null;
            var value=catalog.scenario.draft.enemies[0].Copy();
            value.sourceKind=row.kind; value.sourceId=row.id;
            value.prototype=row.kind=="enemy" && row.aiProfiles.Contains(row.id)?row.id:row.aiProfiles[0];
            value.attacks=(int[])catalog.scenario.profiles.First(p=>p.id==value.prototype).attacks.Clone();
            value.level=row.level; value.stats=new Dictionary<string,int>(row.stats);
            value.reward=RewardKeys.ToDictionary(k=>k,k=>row.reward!=null && row.reward.ContainsKey(k)?row.reward[k]:0);
            value.name=row.Name+EditorText.T(" · двойник");
            return value;
        }

        readonly List<TextBox[]> phaseRows=new List<TextBox[]>();
        readonly TextBox[] factors=new TextBox[6];
        private void SetupDamage(){
            var active=Element<CheckBox>("DamageActive");
            var fields=Element<Panel>("DamageFields");
            for(int i=0;i<6;i++){
                var cell=new StackPanel{Margin=new Thickness(0,0,5,4)};
                var input=factors[i]=new TextBox{MaxLength=8};
                cell.Children.Add(new Label{Target=input});
                cell.Children.Add(input);fields.Children.Add(cell);
                input.TextChanged+=delegate{FieldsChanged();};
            }
            active.Checked+=delegate{fields.IsEnabled=true;FieldsChanged();};
            active.Unchecked+=delegate{fields.IsEnabled=false;FieldsChanged();};
        }
        private void FillDamage(DamageFormula rule){
            Element<CheckBox>("DamageActive").IsChecked=rule!=null;
            Element<Panel>("DamageFields").IsEnabled=rule!=null;
            Element<Expander>("DamagePanel").IsExpanded=rule!=null;
            var p=rule??new DamageFormula();
            int i=0;
            foreach(int x in new[]{p.outgoing,p.incoming,p.attack,p.defense,p.minimum,p.maximum})factors[i++].Text=x.ToString();
        }
        private string ReadDamage(EncounterEnemy target){
            bool en=EditorText.English;
            var preview=Element<TextBlock>("DamagePreview");
            preview.Text="";
            if(Element<CheckBox>("DamageActive").IsChecked!=true){target.damage=null;return null;}
            var f=new DamageFormula();
            if(!Int32.TryParse(factors[0].Text,out f.outgoing) || !Int32.TryParse(factors[1].Text,out f.incoming) ||
               !Int32.TryParse(factors[2].Text,out f.attack) || !Int32.TryParse(factors[3].Text,out f.defense) ||
               !Int32.TryParse(factors[4].Text,out f.minimum) || !Int32.TryParse(factors[5].Text,out f.maximum) || !f.Valid())
               return en?"Damage values 0–500%, limits 1–99999999.":"Коэффициенты урона 0–500%, пределы от 1 до 99999999.";
            target.damage=f;
            preview.Text=(en?"Example with 100 base damage. Outgoing × % + STR/INT × % = ":"Пример при базовом уроне 100. Исходящий × % + STR/INT × % = ")+
                DamageFormula.Compute(100,target.stats["str"],0,f,null)+" / "+DamageFormula.Compute(100,target.stats["int"],0,f,null)+
                (en?". Incoming × % − VIT/MEN × % = ":". Входящий × % − VIT/MEN × % = ")+
                DamageFormula.Compute(100,0,target.stats["vit"],null,f)+" / "+DamageFormula.Compute(100,0,target.stats["men"],null,f);
            return null;
        }
        private void PhaseLabels(){
            var party=Element<ComboBox>("PartyLimit");
            bool wasFilling=filling;filling=true;
            try{
                Element<Label>("PartyLimitLabel").Content=EditorText.English?"Active party":"Активный отряд";
                party.ItemsSource=EditorText.English?new[]{"As in game","Leader only","Up to two","Up to three"}:
                    new[]{"Как в игре","Только лидер","До двух","До трёх"};
                party.SelectedIndex=project==null?0:project.partyLimit;
            }finally{filling=wasFilling;}
            DifficultyLabels();EconomyLabels();MechanicLabels();StatusLabels();
            bool en=EditorText.English;
            Element<Expander>("DamagePanel").Header=en?"Damage and defense":"Урон и защита";
            Element<CheckBox>("DamageActive").Content=en?"Use custom formula":"Применить свою формулу";
            var names=en?new[]{"Dealt %","Taken %","+ STR/INT %","− VIT/MEN %","Minimum","Maximum"}:new[]{"Исходящий %","Входящий %","+ STR/INT %","− VIT/MEN %","Минимум","Максимум"};
            for(int i=0;i<6;i++)((Label)((StackPanel)factors[i].Parent).Children[0]).Content=names[i];
            Element<Expander>("BossPanel").Header=en?"Boss phases":"Фазы босса";
            Element<Button>("AddPhase").Content=en?"+ Add phase":"+ Добавить фазу";
            Element<TextBlock>("BossHint").Text=en?"Up to seven descending HP thresholds. Attack (STR, INT) and defense (VIT, MEN) use initial stats. Healing does not undo a phase. Choose an enabled attack ID or −1 for the original set. Delay 0–10000 ms, size 25–300%.":"До семи порогов HP по убыванию. Атака (STR, INT) и защита (VIT, MEN) считаются от начальных значений. Лечение не сбрасывает фазу. Укажите ID отмеченной атаки или −1 для исходного набора. Пауза 0–10000 мс, размер 25–300%.";
            var titles=Element<Panel>("PhaseTitles");titles.Children.Clear();
            foreach(var text in new[]{"HP ≤ %",en?"Attack %":"Атака %",en?"Defense %":"Защита %"})
                titles.Children.Add(new TextBlock{Text=text});
        }
        private void AddPhase(BossPhase data){
            if(phaseRows.Count>=7)return;
            var grid=new UniformGrid{Columns=4,Margin=new Thickness(0,2,0,2)};
            var values=new[]{data.hp,data.attack,data.defense,data.move,data.delay,data.size}.Select(v=>new TextBox{Text=v.ToString(),MaxLength=6,Margin=new Thickness(0,0,4,0)}).ToArray();
            foreach(var input in values)input.TextChanged+=delegate{FieldsChanged();};
            foreach(var input in values.Take(3))grid.Children.Add(input);
            var remove=new Button{Content="×",ToolTip=EditorText.English?"Remove phase":"Удалить фазу"};
            grid.Children.Add(remove);
            var captions=EditorText.English?new[]{"Attack ID","Delay, ms","Size %"}:new[]{"ID атаки","Пауза, мс","Размер %"};
            for(int i=0;i<3;i++){
                var cell=new StackPanel{Margin=new Thickness(0,0,0,8)};
                cell.Children.Add(new TextBlock{Text=captions[i],TextWrapping=TextWrapping.Wrap});
                cell.Children.Add(values[i+3]);grid.Children.Add(cell);
            }
            var host=Element<Panel>("PhaseRows");
            host.Children.Add(grid);phaseRows.Add(values);
            Element<Button>("AddPhase").IsEnabled=phaseRows.Count<7;
            remove.Click+=delegate{phaseRows.Remove(values);host.Children.Remove(grid);Element<Button>("AddPhase").IsEnabled=true;FieldsChanged();};
        }
        private string ReadPhases(EncounterEnemy target){
            int prev=100;
            var result=new List<BossPhase>();
            foreach(var fields in phaseRows){
                var p=new BossPhase();
                if(!Int32.TryParse(fields[0].Text,out p.hp) || !Int32.TryParse(fields[1].Text,out p.attack) ||
                    !Int32.TryParse(fields[2].Text,out p.defense) || p.hp>=prev || p.hp<1 || p.attack<1 || p.attack>500 || p.defense<1 || p.defense>500)
                    return EditorText.English?"Descending HP 99–1%, attack and defense 1–500%.":"Пороги HP по убыванию от 99 до 1%, атака и защита от 1 до 500%.";
                if(!Int32.TryParse(fields[3].Text,out p.move) || (p.move!=-1 && !target.attacks.Contains(p.move)) ||
                   !Int32.TryParse(fields[4].Text,out p.delay) || p.delay<0 || p.delay>10000 ||
                   !Int32.TryParse(fields[5].Text,out p.size) || p.size<25 || p.size>300)
                    return EditorText.English?"Use an enabled attack ID or -1, 0–10000 ms and 25–300%.":"Нужны ID отмеченной атаки или -1, пауза 0–10000 мс и размер 25–300%.";
                result.Add(p);prev=p.hp;
            }
            target.phases=result.Count==0?null:result.ToArray();
            return null;
        }
        private void FillParameters(EncounterEnemy value)
        {
            Element<ComboBox>("PartyLimit").SelectedIndex=project==null?0:project.partyLimit;
            OpenDifficulty();OpenEconomy();ShowMechanics(value.rules);OpenStatuses(value.effects);FillDamage(value.damage);
            Element<Panel>("PhaseRows").Children.Clear();phaseRows.Clear();
            Element<Button>("AddPhase").IsEnabled=true;
            if(value.phases!=null)foreach(var p in value.phases)AddPhase(p);
            Element<Expander>("BossPanel").IsExpanded=phaseRows.Count>0;
            foreach (var field in statBoxes)
                field.Value.Text = (field.Key == "level" ? value.level : value.stats[field.Key]).ToString(CultureInfo.InvariantCulture);
            foreach (var field in rewardBoxes)
                field.Value.Text = value.reward[field.Key].ToString(CultureInfo.InvariantCulture);
            SetProfiles(value.prototype);
            SetAttacks(value.attacks);
        }

        private void SetProfiles(int selected)
        {
            var source = Record(Member.sourceKind, Member.sourceId);
            Element<TextBlock>("SourceCaption").Text = EditorText.T("Источник") + " · " + source.Description;
            var combo = Element<ComboBox>("AiProfile");
            combo.ItemsSource = source.aiProfiles.Select(n => new { Id = n, Label = Record("enemy", n).Description }).ToList();
            combo.SelectedValue = selected;
        }

        private int[] SelectedAttacks()
        {
            return Element<Panel>("AttackChoices").Children.OfType<CheckBox>().Where(c => c.IsChecked == true).Select(c => (int)c.Tag).ToArray();
        }

        private void SetAttacks(int[] selected)
        {
            var panel = Element<Panel>("AttackChoices");
            panel.Children.Clear();
            var number = Element<ComboBox>("AiProfile").SelectedValue;
            if (!(number is int)) return;
            var scenario = catalog.scenario;
            var profile = scenario.profiles.First(p => p.id == (int)number);
            var source = Record(Member.sourceKind, Member.sourceId);
            var specific = EditorText.English ? source.attackLabelsEn : source.attackLabelsRu;
            var generic = EditorText.English ? scenario.attackLabelsEn : scenario.attackLabelsRu;
            foreach (var attack in profile.attacks) {
                string key = attack.ToString(CultureInfo.InvariantCulture), native, label;
                scenario.attackNames.TryGetValue(key, out native);
                if ((specific == null || !specific.TryGetValue(key, out label)) && (generic == null || !generic.TryGetValue(key, out label)))
                    label = EditorText.T("Атака");
                var box = new CheckBox { Content = label + "  #" + key, ToolTip = native, Tag = attack, Margin = new Thickness(0, 3, 14, 3),
                    IsChecked = selected == null || selected.Contains(attack) };
                AutomationProperties.SetAutomationId(box, "Attack" + attack);
                box.Checked += delegate { FieldsChanged(); };
                box.Unchecked += delegate { FieldsChanged(); };
                panel.Children.Add(box);
            }
        }

        private void FieldsChanged()
        {
            if (filling || project == null) return;
            ClearEvidence();
            ValidateFields();
        }

        private bool ReadParameters(EncounterEnemy target)
        {
            var profile = Element<ComboBox>("AiProfile").SelectedValue;
            int[] attacks = SelectedAttacks();
            bool usable = profile is int && attacks.Length > 0;
            FieldErrors("AttackError", usable ? null : EditorText.T("Выберите профиль ИИ и хотя бы одну атаку."));
            if (usable) {
                if (!new HashSet<int>(target.attacks).SetEquals(attacks)) target.attacks = attacks;
                target.prototype = (int)profile;
            }
            string firstError = null;
            foreach (var field in statBoxes.Concat(rewardBoxes)) {
                string key = field.Key;
                int value;
                int minimum = key == "level" ? 1 : 0;
                string error = null;
                if (!Int32.TryParse(field.Value.Text, NumberStyles.Integer, CultureInfo.InvariantCulture, out value) || value < minimum)
                    error = EditorText.T("Введите целое число от") + " " + minimum + " " + EditorText.T("до") + " 2147483647.";
                else if (key == "item" && value != 0 && !catalog.scenario.itemIds.Contains(value))
                    error = EditorText.T("Введите ID предмета из игры или 0 для пустой награды.");
                Mark(field.Value, error);
                if (error != null) {
                    if (firstError == null) firstError = ((Label)AutomationProperties.GetLabeledBy(field.Value)).Content + " · " + error;
                    continue;
                }
                bool reward = rewardBoxes.ContainsKey(key);
                if (key == "level") target.level = value;
                else (reward ? target.reward : target.stats)[key] = value;
            }
            int apBase, apMax;
            if (firstError == null && Int32.TryParse(statBoxes["ap_base"].Text, out apBase) &&
                Int32.TryParse(statBoxes["ap_max"].Text, out apMax) && apBase > apMax) {
                firstError = EditorText.T("Базовый AP не может превышать максимум AP.");
                Mark(statBoxes["ap_max"], firstError);
            }
            if(firstError==null)firstError=ReadMechanics(target)??ReadDamage(target)??ReadPhases(target)??ReadStatuses(target);
            FieldErrors("ParameterError", firstError);
            return usable && firstError == null;
        }

        private void Back()
        {
            if (busy) return;
            if (Element<FrameworkElement>("ProjectPicker").IsVisible) { ClosePicker(); return; }
            if (drawerOpen) { SetDrawer(false); return; }
            var tabs = Element<TabControl>("WorkspaceTabs");
            while (pages.Count > 0) {
                var previous = pages.Pop();
                if (!previous.IsEnabled || tabs.SelectedItem == previous) continue;
                goingBack = true;
                try { tabs.SelectedItem = previous; previous.Focus(); }
                finally { goingBack = false; }
                return;
            }
            window.Close();
        }

        private void CopyIds(bool list)
        {
            var source=searchRows==null?heroes:Element<ListBox>("SearchRows");
            var rows = list ? source.Items.Cast<CatalogRecord>() : source.SelectedItems.Cast<CatalogRecord>();
            string values = String.Join(Environment.NewLine, rows.Select(r => r.id.ToString(CultureInfo.InvariantCulture)));
            if (values.Length > 0) CopyValue(values);
        }

        private void CopyValue(string value)
        {
            try { Clipboard.SetText(value); Message(EditorText.T("ID скопирован в буфер обмена."), null); }
            catch (System.Runtime.InteropServices.ExternalException ex) { Message(ex.Message, null, true); }
        }

        private void ShowRelatedIds()
        {
            var row = heroes.SelectedItem as CatalogRecord;
            if (row == null) return;
            OpenRecordIds(Element<Button>("MoreIds"),row);
        }

        private void OpenRecordIds(Button anchor,CatalogRecord row)
        {
            var menu = new ContextMenu { PlacementTarget=anchor, Placement=PlacementMode.Bottom };
            AddId(menu, EditorText.T("Игровой ID"), row.id);
            if (row.IsActor || row.prefab!=null) AddId(menu, EditorText.T("Модель"), row.model);
            if (row.quest!=null) {
                if (row.quest.nameId!=0) AddId(menu,EditorText.T("ID названия"),row.quest.nameId);
                if (row.quest.sceneId!=0) AddId(menu,EditorText.T("Сцена"),row.quest.sceneId);
            }
            if (row.skill!=null) {
                if (row.skill.nameId!=0) AddId(menu,EditorText.T("ID названия"),row.skill.nameId);
                if (row.skill.descriptionId!=0) AddId(menu,EditorText.T("ID описания"),row.skill.descriptionId);
                foreach (var u in row.skill.unlocks) AddId(menu,"DbUnlock",u.id);
                foreach (var effect in Enumerable.Range(0,10).Select(i=>row.skill.Value(StatusSlot(i))).Where(v=>v>0).Distinct())
                    AddId(menu,"DbUnusual · "+SkillOption("status",effect).Label,effect);
                if (row.skill.direction>0) AddId(menu,"base_direction_no_",row.skill.direction);
                if (row.skill.hddDirection>0) AddId(menu,"trans_direction_no_",row.skill.hddDirection);
            }
            if (row.item!=null) {
                if (row.item.nameId!=0) AddId(menu,EditorText.T("ID названия"),row.item.nameId);
                if (row.item.descriptionId!=0) AddId(menu,EditorText.T("ID описания"),row.item.descriptionId);
            }
            AddId(menu, EditorText.T("Оружие"), row.weapon);
            AddId(menu, EditorText.T("Костюм"), row.costume);
            AddId(menu, EditorText.T("Броня"), row.armor);
            AddId(menu, "PathID · " + row.source.asset, row.source.pathID);
            foreach (var asset in new[] { row.prefab }.Concat(row.prefabVariants ?? new GameAsset[0]).Where(a => a != null).GroupBy(a => a.asset).Select(g => g.First()))
                AddId(menu, "PathID · " + asset.asset, asset.pathID);
            menu.IsOpen = true;
        }

        private ContextMenu IdMenu(string anchor)
        {
            return new ContextMenu { PlacementTarget = Element<Button>(anchor), Placement = PlacementMode.Bottom };
        }

        private void AddId(ContextMenu menu, string label, object value)
        {
            if (value == null) return;
            string number = Convert.ToString(value, CultureInfo.InvariantCulture);
            var option = new MenuItem { Header = label + "   " + number };
            option.Click += delegate { CopyValue(number); };
            menu.Items.Add(option);
        }

        private void ShowEncounterIds()
        {
            if (project == null) return;
            var menu = IdMenu("EncounterIds");
            if (project.enemies.Count > 1) {
                var all = new MenuItem { Header = EditorText.T("Скопировать ID всех копий") };
                all.Click += delegate {
                    CopyValue(String.Join(Environment.NewLine, project.enemies.Select(e => e == Member ? id.Text : e.id.ToString())));
                };
                menu.Items.Add(all);
            }
            AddId(menu, EditorText.T("Источник"), Member.sourceId);
            AddId(menu, EditorText.T("Копия"), id.Text);
            AddId(menu, EditorText.T("Совместимый ИИ"), Element<ComboBox>("AiProfile").SelectedValue);
            AddId(menu, EditorText.T("Карта"), project.map);
            AddId(menu, EditorText.T("Бой "), project.battle);
            AddId(menu, EditorText.T("Локатор"), project.locator);
            foreach (var attack in Element<Panel>("AttackChoices").Children.OfType<CheckBox>())
                AddId(menu, EditorText.T("Атака"), attack.Tag);
            AddId(menu, EditorText.T("ID предмета"), rewardBoxes["item"].Text);
            menu.IsOpen = true;
        }

        private async void SwitchLanguage()
        {
            if(scripts!=null)scripts.Labels();
            if (busy) return;
            if (catalog == null || catalog.scenario == null) {
                await LoadCatalog();
                return;
            }
            Filter();
            DisplayRecord(heroes.SelectedItem as CatalogRecord);
            Element<TextBlock>("BuildLabel").Text = EditorText.T("Сборка Steam ") + catalog.build;
            AssetLabels();
            RefreshRecordTabs();
            if(catalogPane!=null)catalogPane.Update();
            PhaseLabels();
            if (location != null) PresentEncounter(location);
            if (project != null) {
                var selected = Element<ComboBox>("AiProfile").SelectedValue;
                var attacks = SelectedAttacks();
                filling = true;
                try { SetProfiles((int)selected); SetAttacks(attacks); }
                finally { filling = false; }
                DrawOtherMembers();
                ValidateFields();
                if (lastBattle != null) PresentBattle(lastBattle);
                else ClearEvidence();
            }
            RefreshActions();
            if (lastBattle != null) Message(BattleStatus(lastBattle), lastBattle.report);
            else Message(EditorText.T("Каталог открыт · ") + catalog.records.Length + EditorText.T(" записей."), projectPath);
        }
    }
}

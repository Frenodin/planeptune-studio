using System;
using System.Collections.Generic;
using System.ComponentModel;
using System.Diagnostics;
using System.Globalization;
using System.IO;
using System.Linq;
using System.Reflection;
using System.Text;
using System.Threading;
using System.Threading.Tasks;
using System.Web.Script.Serialization;
using System.Windows;
using System.Windows.Automation;
using System.Windows.Controls;
using System.Windows.Input;
using System.Windows.Markup;
using System.Windows.Media;
using System.Windows.Media.Imaging;

namespace Svs.ModManager
{
    public sealed class EncounterProject
    {
        public int format, map, battle, locator, partyLimit;
        public Difficulty difficulty;
        public Economy economy;
        public string build;
        public List<EncounterEnemy> enemies;
        public EncounterArea custom;
    }

    public sealed class EncounterDocument
    {
        public int format;
        public List<EncounterProject> encounters;
    }

    public sealed class EncounterArea
    {
        public Dictionary<string,double> center;
        public double radius;
        public StoryCondition condition;
    }

    public sealed class StoryCondition
    {
        public string state;
        public int questId;
    }

    public sealed class StoryEvent
    {
        public int questId, sceneId;
        public string name, en;
        public string Label { get { return "#" + questId + "   " +
            ((EditorText.English ? en : name) ?? "").Trim() + "   ·   " + EditorText.T("Сцена") + " #" + sceneId; } }
        public override string ToString() { return Label; }
    }

    public sealed class EncounterEffect {
        public string name;
        public int hp,template,power,time,interval;
        public EncounterEffect Copy(){return (EncounterEffect)MemberwiseClone();}
        public bool Same(EncounterEffect v){return v!=null && name==v.name && hp==v.hp && template==v.template && power==v.power && time==v.time && interval==v.interval;}
    }
    public sealed class BossPhase {
        public int hp,attack,defense,move=-1,delay=300,size=100;
        public BossPhase Copy(){return (BossPhase)MemberwiseClone();}
        public bool Same(BossPhase b){return b!=null && hp==b.hp && attack==b.attack && defense==b.defense && move==b.move && delay==b.delay && size==b.size;}
    }

    public sealed class EncounterEnemy
    {
        public int sourceId, prototype, id, level;
        public string name, sourceKind;
        public Dictionary<string, int> stats, reward;
        public int[] attacks;
        public double x, z;
        public Planeptune.Rules.DamageFormula damage;
        public Planeptune.Rules.BattleRule[] rules;
        public EncounterEffect[] effects;
        public BossPhase[] phases;
        public int? yaw;

        public EncounterEnemy Copy()
        {
            var other = (EncounterEnemy)MemberwiseClone();
            other.stats = new Dictionary<string, int>(stats);
            other.reward = new Dictionary<string, int>(reward);
            if(damage!=null)other.damage=damage.Copy();
            if(rules!=null)other.rules=rules.Select(x=>x.Copy()).ToArray();
            if(effects!=null)other.effects=effects.Select(x=>x.Copy()).ToArray();
            if(phases!=null)other.phases=phases.Select(x=>x.Copy()).ToArray();
            other.attacks = (int[])attacks.Clone();
            return other;
        }

        public bool SameAs(EncounterEnemy other)
        {
            return ReferenceEquals(this, other) || (sourceKind == other.sourceKind && sourceId == other.sourceId &&
                prototype == other.prototype && id == other.id && level == other.level && name == other.name &&
                (damage==null?other.damage==null:damage.Same(other.damage)) &&
                (rules??new Planeptune.Rules.BattleRule[0]).Length==(other.rules??new Planeptune.Rules.BattleRule[0]).Length &&
                (rules==null || rules.Select((v,i)=>v.Same(other.rules[i])).All(b=>b)) &&
                (effects??new EncounterEffect[0]).Length==(other.effects??new EncounterEffect[0]).Length &&
                (effects==null || effects.Select((v,i)=>v.Same(other.effects[i])).All(b=>b)) &&
                (phases??new BossPhase[0]).Length==(other.phases??new BossPhase[0]).Length &&
                (phases==null || phases.Select((v,i)=>v.Same(other.phases[i])).All(b=>b)) &&
                x == other.x && z == other.z && yaw == other.yaw && SameValues(stats, other.stats) && SameValues(reward, other.reward) &&
                new HashSet<int>(attacks).SetEquals(other.attacks));
        }

        private static bool SameValues(Dictionary<string, int> first, Dictionary<string, int> second)
        {
            return first.Count == second.Count && first.All(pair => {
                int value;
                return second.TryGetValue(pair.Key, out value) && pair.Value == value;
            });
        }
    }

    public sealed class GameAsset
    {
        public string asset, bundle, pathID, sha256;
        public string role;
        public int? modelId;
        [System.Web.Script.Serialization.ScriptIgnore]
        public string PreviewCaption { get; set; }
        public string VariantName { get { return PreviewCaption ?? (role==null ? asset : EditorText.T(
            role=="normal" ? "Обычная форма" : role=="next" ? (asset.StartsWith("@player/")?"NEXT":"NEXT Purple") : role=="hdd" ? "HDD" : role=="costume" ? "Костюм" : "Аксессуар")
            + " · " + Path.GetFileNameWithoutExtension(asset)); } }
        public override string ToString() { return VariantName; }
    }

    public sealed class CatalogRecord
    {
        public string kind, name, jp, en, modelKey, motion, portrait, menuPortraitKey;
        public int id, model, color, level, actions, rowIndex;
        public double scalePercent;
        public int? weapon, costume, armor;
        public Dictionary<string, int> stats;
        public string[] aliases;
        // Only used by the catalog, built on its worker thread and excluded from project JSON.
        internal string[] searchKeys;
        public Dictionary<string, string> attackLabelsRu, attackLabelsEn;
        public int[] aiProfiles;
        public Dictionary<string, int> reward;
        public GameAsset source, prefab;
        public GameAsset[] prefabVariants;
        public ItemDetails item;
        public SkillDetails skill;
        public QuestDetails quest;
        public ItemReference[] drops;

        public string Name { get { return EditorText.English ? en : name; } }
        public string Number { get { return "#" + id; } }
        public string PreviewModel { get { return kind=="weapon" ? modelKey : null; } }
        public bool IsActor { get { return kind=="hero" || kind=="enemy"; } }
        public bool IsQuest { get { return quest!=null; } }
        public string Category { get { return quest!=null ? quest.CategoryName : skill!=null ? (kind=="exe" ? "EXE Drive" : EditorText.T("Навык")) :
            item==null ? EditorText.T(kind=="hero" ? "Герой" : "Противник") : item.CategoryName; } }
        public string Description { get { return Name + " · " + Category + " " + Number; } }
        public BitmapImage Image { get; set; }
    }

    public sealed class GameCatalog
    {
        public string build;
        public CatalogRecord[] records;
        public Dictionary<string,string> itemIcons;
        public Dictionary<string,string> skillIcons;
        public Dictionary<string,SkillChoice[]> skillChoices;
        public Dictionary<string,int> heroLevelCaps;
        public SkillField[] skillFields;
        public string skillProjectError, questProjectError;
        public GameAsset itemAtlas;
        public Dictionary<string,NativeRecord> referenceRows;
        public Dictionary<string,GameAsset> referenceSources;
        public EncounterScenario scenario;
        public string scenarioError,compatibility;
    }

    public class EncounterLocation
    {
        public string name, en, locatorName;
        public int map, battle, locator, slot;
        public double radius;
        public int[] slots;
        public Dictionary<string, double> stock, center;
        public Dictionary<string, double>[] stockRows;
        public GameAsset encounter;
        public EncounterArea custom;
        public string MapLabel { get { return (EditorText.English ? en : name) + "   #" + map; } }
        public string MapName { get { return EditorText.English?en:name; } }
        public string MapNumber { get { return "#"+map; } }
        public override string ToString() { return MapLabel; }
    }

    public sealed class EncounterScenario : EncounterLocation
    {
        public string motion;
        public int id, actions, prototype;
        public int[] occupiedIds;
        public EncounterLocation[] locations;
        public EncounterLocation[] maps;
        public StoryEvent[] storyEvents;
        public EncounterProject draft;
        public AiProfile[] profiles;
        public Dictionary<string, string> attackNames;
        public Dictionary<string, string> attackLabelsRu, attackLabelsEn;
        public int[] itemIds;
    }
    public sealed class AiProfile
    {
        public int id;
        public int[] attacks;
    }
    public sealed class EditorResult
    {
        public string path, report, mode;
        public BattleEvidence mod, control;
    }
    public sealed class BattleEvidence
    {
        public string screenshot;
        public ConditionEvidence condition;
        public bool solo;
        public string[] enemies;
        public Dictionary<string, string> hit;
        public EnemyEvidence[] copies;
    }
    public sealed class ConditionEvidence
    {
        public int questId, count;
        public bool available;
    }
    public sealed class EnemyEvidence
    {
        public int id;
        public string name;
        public double x, z;
        public Dictionary<string, string> hit;
    }

    internal sealed partial class GameEditor
    {
        private readonly Window window;
        private readonly string game, bin, script, python;
        private readonly bool standReady;
        private string StandHint {
            get { return EditorText.English
                ? "Battle tests require a prepared shared client in Settings, the SDK and a test save. Reopen the editor after setup."
                : "Для боя нужны общий стенд в настройках, SDK и тестовое сохранение. После настройки откройте редактор заново."; }
        }
        private static bool CanTestBattle(string root, string shared) {
            var experiments = Path.Combine(root,"Эксперименты","11797782");
            bool previous=File.Exists(Path.Combine(experiments,"Первое существо SDK","20261202T180404327Z","Sources","stock-slot.json"));
            string fallback = Path.Combine(experiments,"Редактор Нептун","client");
            if (String.IsNullOrEmpty(shared)) shared = fallback;
            if(!previous && !File.Exists(Path.Combine(shared,".studio-fixture","Sources","stock-slot.json")))return false;
            bool seed = !Directory.Exists(shared) && String.Equals(Path.GetFullPath(shared),fallback,StringComparison.OrdinalIgnoreCase);
            var folder = seed ? Path.Combine(experiments,"client") : shared;
            var marker = Path.Combine(folder,seed ? ".svs-audit-clone" : ".svs-editor-client");
            try {
                return File.Exists(Path.Combine(folder,"neptunia-sisters-vs-sisters.exe")) &&
                    File.Exists(marker) && File.ReadAllText(marker).Trim()=="11797782";
            } catch (IOException) { return false; }
              catch (UnauthorizedAccessException) { return false; }
        }
        private readonly ManagerPreferences preferences;
        private string projects { get { return EditorRuntime.Active??preferences.Get("Projects"); } }
        private readonly JavaScriptSerializer json = new JavaScriptSerializer { MaxJsonLength = 16 * 1024 * 1024 };
        private readonly TextBox search, name, id, hp, localX, localZ;
        private readonly TextBlock status;
        private readonly Button create, newEnemy, open, save, export, test, folderButton;
        private readonly TabItem cardTab, placementTab, battleTab;
        private readonly ListBox heroes;
        private readonly FrameworkElement placement;
        private GameCatalog catalog;
        private Dictionary<string,CatalogRecord> linkedRecords;
        private readonly ComboBox catalogFilter;
        private EncounterProject project;
        private int memberIndex;
        private readonly List<EncounterProject> projectEncounters = new List<EncounterProject>();
        private bool collectionProject, refreshingEncounters;
        private string savedDocument,openingEncounter;
        private EncounterEnemy pendingMember;
        private EncounterEnemy Member { get { return project.enemies[memberIndex]; } }
        private Autosave encounterDraft;
        private string recoveryKey;
        private string projectPath, lastContents, resultFolder;
        private bool busy, dirty, filling, valid, drawerOpen;
        private readonly Stack<TabItem> pages = new Stack<TabItem>();
        private bool goingBack;
        private EditorResult lastBattle;
        private EncounterLocation location;
        private bool updatingLocations;
        private const double MapCenter = 108;
        private double PixelsPerMeter { get { return 96 / location.radius; } }

        private static Visibility Shown(bool value) { return value ? Visibility.Visible : Visibility.Collapsed; }

        private T Element<T>(string key) where T : FrameworkElement { return (T)window.FindName(key); }
        private Button ActionButton(string key, RoutedEventHandler handler)
        {
            var button = Element<Button>(key);
            button.Click += handler;
            return button;
        }

        public static void Show(Window owner, Locations paths, FirstSteps course=null)
        {
            try
            {
                GameEditor editor;
                do{
                    editor=new GameEditor(owner,paths);
                    editor.pendingCourse=course;course=null;
                    editor.window.ShowDialog();
                }while(editor.reopen);
            }
            catch (Exception ex)
            {
                MessageBox.Show(owner, ex.GetBaseException().Message, EditorText.T("Редактор игры"), MessageBoxButton.OK, MessageBoxImage.Error);
            }
        }

        private readonly Stopwatch openingClock=Stopwatch.StartNew();
        private GameEditor(Window owner, Locations paths)
        {
            bin = AppDomain.CurrentDomain.BaseDirectory;
            string root = null;
            foreach (var start in new[] { bin, paths.Stand })
            {
                if (start == null) continue;
                for (var dir = new DirectoryInfo(start); dir != null; dir = dir.Parent)
                    if (File.Exists(EditorRuntime.ToolScript(dir.FullName, "editor.py")))
                    { root = dir.FullName; break; }
                if (root != null) break;
            }
            if (root == null) throw new DirectoryNotFoundException(EditorText.T("Откройте редактор из рабочего проекта «Моддинг SVS»."));
            script = EditorRuntime.ToolScript(root, "editor.py");
            game = paths.Preferences.Get("Game") ?? paths.Stand;
            if(String.IsNullOrEmpty(game))
                throw new DirectoryNotFoundException(EditorText.English?"Select the Steam installation under Settings.":"Укажите папку установленной игры во вкладке «Настройки».");
            preferences = paths.Preferences;
            preferences.EnsureWorkspace(root);
            standReady=CanTestBattle(root, paths.SharedStand);
            EditorRuntime.Bind(preferences.Get("Projects"),script);
            var assembly = Assembly.GetExecutingAssembly();
            python = EditorRuntime.Python;
            using (var stream = assembly.GetManifestResourceStream("EditorWindow.xaml"))
                window = (Window)XamlReader.Load(stream);
            EditorText.Apply(window);
            encounterDraft=new Autosave(window,msg=>Message(msg,null,true));
            BindCardLayout(window);
            window.Owner = owner;
            window.MaxHeight = SystemParameters.WorkArea.Height;
            window.MaxWidth = SystemParameters.WorkArea.Width;
            status = Element<TextBlock>("EditorStatus");
            search = Element<TextBox>("Search");
            heroes = Element<ListBox>("Heroes");
            catalogFilter = Element<ComboBox>("CatalogFilter");
            cardTab = Element<TabItem>("CardTab");
            placementTab = Element<TabItem>("PlacementTab");
            battleTab = Element<TabItem>("BattleTab");
            placement = Element<FrameworkElement>("Placement");
            name = Element<TextBox>("EnemyName");
            id = Element<TextBox>("EnemyId");
            hp = Element<TextBox>("EnemyHp");
            localX = Element<TextBox>("LocalX");
            localZ = Element<TextBox>("LocalZ");
            create = ActionButton("CloneEnemy", delegate {
                if (SameSource(heroes.SelectedItem as CatalogRecord)) SelectPlacement();
                else StartCopy(false);
            });
            newEnemy = ActionButton("NewEnemy", delegate { StartCopy(false); });
            ActionButton("AddToEncounter", delegate { StartCopy(true); });
            ActionButton("AddFromCatalog", delegate { FocusSearch(); });
            ActionButton("RemoveMember", delegate { RemoveMember(); });
            Element<ComboBox>("EnemyRoster").SelectionChanged += delegate {
                int index = Element<ComboBox>("EnemyRoster").SelectedIndex;
                if (!filling && project != null && index >= 0 && index != memberIndex) SwitchMember(index);
            };
            ActionButton("EditorBack", delegate { Back(); });
            ActionButton("OpenCrossGame", delegate { if (!busy) new CrossGame(window, paths.Cli, preferences, python, Path.GetDirectoryName(script), ImportRebirth, game, catalog==null?null:catalog.records, Bridge()).Show(); });
            ActionButton("OpenMedia",delegate { if(!busy)new MediaBrowser(this).Show(); }).Content=EditorText.English?"Music, sound and video":"Музыка, звуки и видео";
            ActionButton("OpenStudio",delegate {Studio(null);}).Content=EditorText.English?"Mod project":"Проект мода";
            ActionButton("OpenRecords",delegate { OpenRecords(heroes.SelectedItem as CatalogRecord); }).Content=EditorText.English?"Record editor":"Редактор записей";
            ActionButton("OpenModLibrary", delegate {
                new ModLibrary(window, paths.Cli, preferences.Get("Library"), preferences.Get("Export"),
                    paths.SharedStand ?? preferences.Get("Shared")).Show();
            });
            new SettingsPage(window, paths, SwitchLanguage);
            ActionButton("CopyRecordId", delegate { CopyIds(false); });
            WireCardLinks(window, delegate(CatalogRecord target) { ShowSceneRecord(window,target); });
            ActionButton("CopyVisibleIds", delegate { CopyIds(true); });
            Element<ListBox>("SearchRows").SelectionChanged+=delegate{ShowSearchPreview();};
            ActionButton("CopyPreviewId",delegate{
                var row=Element<ListBox>("SearchRows").SelectedItem as CatalogRecord;
                if(row!=null)CopyValue(row.id.ToString(CultureInfo.InvariantCulture));
            }).Content=EditorText.English?"Copy ID":"Копировать ID";
            ActionButton("CancelIndex",delegate{CancelIndex();}).Content=EditorText.English?"Cancel indexing":"Отменить индексацию";
            open = ActionButton("OpenProject", delegate { ShowProjects(); });
            ActionButton("LoadSelected", async delegate { await OpenProject(); });
            ActionButton("ClosePicker", delegate { ClosePicker(); });
            ActionButton("BrowseProject", async delegate {
                try {
                    var dialog = new Microsoft.Win32.OpenFileDialog {
                        Title = EditorText.T("Открыть проект редактора"), DefaultExt = ".json",
                        Filter = EditorText.T("Проект редактора (*.svsproject.json)|*.svsproject.json|Файл JSON (*.json)|*.json"),
                        InitialDirectory = Path.GetFullPath(projectPath != null ? Path.GetDirectoryName(projectPath) :
                            Directory.Exists(projects) ? projects : Path.GetDirectoryName(script))
                    };
                    if (dialog.ShowDialog(window) == true) {
                        Element<ComboBox>("ProjectFile").Text = dialog.FileName;
                        await OpenProject();
                    }
                } catch (Exception ex) { Message(ex.GetBaseException().Message, null, true); }
            });
            Element<ComboBox>("ProjectFile").KeyDown += async delegate(object sender, KeyEventArgs e) {
                if (e.Key == Key.Enter && !Element<ComboBox>("ProjectFile").IsDropDownOpen) { e.Handled = true; await OpenProject(); }
            };
            save = ActionButton("SaveProject", async delegate { await SaveOrRun("save"); });
            EditActions.Attach(window,save,status,false);
            Element<Button>("EncounterRevert").Click+=delegate {
                string baseline=savedDocument??openingEncounter;
                if(busy || baseline==null)return;
                var restored=json.Deserialize<EncounterDocument>(baseline);
                var groups=restored.format==5?restored.encounters:null;
                var one=groups==null?json.Deserialize<EncounterProject>(baseline):groups[0];
                encounterDraft.Clear(recoveryKey);
                Edit(one,projectPath,lastContents,groups);
            };
            export = ActionButton("ExportEnemy", async delegate { await SaveOrRun("build"); });
            test = ActionButton("TestBattle", async delegate { await SaveOrRun("battle"); });
            InitializeLocationControls();
            InitLoadPanel();
            ActionButton("TestFullBattle", async delegate { await SaveOrRun("battle-full"); });
            folderButton = ActionButton("ResultFolder", delegate {
                if (Directory.Exists(resultFolder)) Process.Start(new ProcessStartInfo(resultFolder) { UseShellExecute = true });
            });
            ActionButton("CompactCatalog", delegate { SetDrawer(!drawerOpen); });
            ActionButton("CatalogScrim", delegate { SetDrawer(false); });
            ActionButton("ClearSearch", delegate { search.Clear(); search.Focus(); });
            ActionButton("HeroWizard",delegate {HeroWizard(window,heroes.SelectedItem as CatalogRecord);});
            ActionButton("ShowModel", delegate {
                var record = heroes.SelectedItem as CatalogRecord;
                if (record != null && record.prefab != null)
                    ModelPreview.Show(window, python, Path.Combine(Path.GetDirectoryName(script), "model_preview.py"), game, record, catalog.records);
            });
            ActionButton("LocateSource", delegate {
                var row = heroes.SelectedItem as CatalogRecord;
                if (row != null) LocateRecordSource(window,row);
            });
            ActionButton("EmptyAction", async delegate {
                if (catalog == null) await LoadCatalog();
                else { catalogFilter.SelectedIndex = 0; search.Clear(); FocusSearch(); }
            });
            search.TextChanged += delegate { Filter(); cardTab.IsSelected = true; };
            catalogFilter.SelectionChanged += delegate { Filter(); cardTab.IsSelected = true; };
            ActionButton("ToggleNavigation", delegate { SetNavigation(!navigationOpen); });
            ActionButton("NavCatalog", delegate {
                if (catalogPane!=null && catalogPane.Floating) { FocusSearch(); return; }
                if (Compact) SetDrawer(!drawerOpen);
                else { catalogHidden=!catalogHidden; UpdateLayout(); if(!catalogHidden)search.Focus(); }
            });
            window.PreviewMouseDown+=delegate {
                if (navigationOpen && !Element<Border>("Navigation").IsMouseOver) SetNavigation(false);
            };
            Element<Border>("Navigation").AddHandler(Button.ClickEvent,new RoutedEventHandler(delegate(object source,RoutedEventArgs args){
                if(navigationOpen && args.OriginalSource!=Element<Button>("ToggleNavigation")) SetNavigation(false);
            }));
            ActionButton("SearchGames",delegate{
                if(busy || catalog==null)return;
                var find=new CrossGame(window,paths.Cli,preferences,python,Path.GetDirectoryName(script),ImportRebirth,game,catalog.records,Bridge());
                var hit=find.SearchEverywhere(window,catalog.records,search.Text);
                if(hit==null)return;
                if(hit.record==null)find.GoToHit(hit);
                else{
                    if(!heroes.Items.Contains(hit.record)){catalogFilter.SelectedIndex=0;search.Clear();}
                    heroes.SelectedItem=hit.record;heroes.ScrollIntoView(hit.record);OpenSelection();PinRecord();
                }
            });
            InitAssets();
            ActionButton("CompareRecords",delegate{
                if(busy || catalog==null)return;
                var first=heroes.SelectedItem as CatalogRecord;
                var second=recordPages.Select(v=>v.Record).FirstOrDefault(v=>v!=first && v.prefab!=null);
                var choices=catalog.records.Where(r=>r.IsActor || r.prefab!=null || r.stats!=null).ToArray();
                if(choices.Length>0)new CompareView(window,python,Path.Combine(Path.GetDirectoryName(script),"model_preview.py"),game,choices,first,second).ShowDialog();
            });
            ActionButton("OpenExtensions",delegate{ if(!busy && catalog!=null) ShowExtensions(); }).Content=EditorText.English?"Catalog extensions":"Расширения каталога";
            InitGuide();
            InitCollections();
            InitRecordTabs();
            RowActions.Bind(heroes,new[]{"PinRecord","FavoriteRecord","OpenCollections","CompareRecords","ShowModel","CopyRecordId","LocateSource","CloneEnemy","AddToEncounter"}.Select(Element<Button>).ToArray());
            heroes.SelectionChanged += delegate { DisplayRecord(heroes.SelectedItem as CatalogRecord); };
            search.KeyDown += delegate(object sender, KeyEventArgs e) {
                if (e.Key == Key.Enter && heroes.SelectedIndex >= 0) { e.Handled = true; OpenSelection(); }
            };
            heroes.MouseLeftButtonUp += delegate(object sender, MouseButtonEventArgs e) {
                if (ItemsControl.ContainerFromElement(heroes, e.OriginalSource as DependencyObject) != null) OpenSelection();
            };
            heroes.KeyDown += delegate(object sender, KeyEventArgs e) {
                if (e.Key == Key.Enter && heroes.SelectedIndex >= 0) { e.Handled = true; OpenSelection(); }
                if (e.Key == Key.C && Keyboard.Modifiers == ModifierKeys.Control) { e.Handled = true; CopyIds(false); }
            };
            var tabs = Element<TabControl>("WorkspaceTabs");
            InitializeScripts();
            tabs.SelectionChanged += delegate(object sender, SelectionChangedEventArgs e) {
                if (e.OriginalSource != tabs) return;
                if (!goingBack && e.RemovedItems.Count == 1) pages.Push((TabItem)e.RemovedItems[0]);
                RefreshActions();
            };
            InitializeEnemyFields();
            foreach (var box in new[] { name, id, hp, localX, localZ })
                box.TextChanged += delegate {
                    if (filling || project == null) return;
                    FieldsChanged();
                };
            var arena = Element<Canvas>("Arena");
            var mapControl = Element<UserControl>("MapControl");
            arena.MouseLeftButtonDown += delegate(object sender, MouseButtonEventArgs e) {
                Point point = e.GetPosition(arena);
                SetPoint((point.X - MapCenter) / PixelsPerMeter, (MapCenter - point.Y) / PixelsPerMeter);
                mapControl.Focus();
            };
            mapControl.KeyDown += delegate(object sender, KeyEventArgs e) {
                double x, z;
                if (!Coordinate(localX, out x) || !Coordinate(localZ, out z)) return;
                switch (e.Key) {
                    case Key.Left:  x -= 0.5; break;
                    case Key.Right: x += 0.5; break;
                    case Key.Up:    z += 0.5; break;
                    case Key.Down:  z -= 0.5; break;
                    default: return;
                }
                e.Handled = true;
                SetPoint(x, z);
            };
            catalogPane=new DockPane(window,Element<Border>("Rail"),()=>EditorText.English?"Catalog":"Каталог",
                delegate{railRight=!railRight;},UpdateLayout);
            window.SizeChanged += delegate { UpdateLayout(); };
            window.PreviewKeyDown += OnShortcut;
            RegisterProjectShortcuts();
            window.Closing += delegate(object sender, CancelEventArgs e) {
                if (busy) { e.Cancel = true; return; }
                if (!scripts.MayLeave()) { e.Cancel = true; return; }
                if (dirty && !Discard()) e.Cancel = true;
            };
            window.Loaded += async delegate {
                if (Compact) cardTab.Focus();
                else search.Focus();
                await LoadCatalog();
            };
        }

        DockPane catalogPane;
        bool railRight, catalogHidden, navigationOpen;
        void SetNavigation(bool expanded)
        {
            navigationOpen=expanded;
            var scroll=Element<ScrollViewer>("NavigationScroll");
            scroll.Tag=expanded?"labels":"icons";
            scroll.VerticalScrollBarVisibility=expanded?ScrollBarVisibility.Auto:ScrollBarVisibility.Hidden;
            Element<Border>("Navigation").Width=expanded?244:52;
            var toggle=Element<Button>("ToggleNavigation");
            toggle.Content=expanded?(EditorText.English?"Collapse navigation":"Свернуть навигацию"):
                (EditorText.English?"Expand navigation":"Развернуть навигацию");
            toggle.Tag=expanded?"\uE76B":"\uE700";
        }
        private bool Compact { get { return window.ActualWidth < 860; } }

        private void UpdateLayout()
        {
            var rail = Element<FrameworkElement>("Rail");
            var toggle = Element<Button>("CompactCatalog");
            bool focusToggle = Compact && !drawerOpen && rail.IsKeyboardFocusWithin;
            bool focusPage = !Compact && toggle.IsKeyboardFocusWithin;
            bool floating=catalogPane!=null && catalogPane.Floating;
            var columns=Element<Grid>("Workspace").ColumnDefinitions;
            columns[railRight?1:0].Width = new GridLength(Compact || floating || catalogHidden ? 0 : rail.Width);
            columns[railRight?0:1].Width=new GridLength(1,GridUnitType.Star);
            Grid.SetColumn(Element<Grid>("WorkspaceBody"),railRight?0:1);
            if(!floating)rail.HorizontalAlignment=railRight?HorizontalAlignment.Right:HorizontalAlignment.Left;
            if(floating)drawerOpen=false;
            if(catalogPane!=null)catalogPane.Update();
            if (!Compact) drawerOpen = false;
            rail.Visibility = Shown(floating || (!Compact && !catalogHidden) || drawerOpen);
            var nav=Element<Button>("NavCatalog");
            nav.SetResourceReference(Control.BackgroundProperty, rail.Visibility==Visibility.Visible?"MenuPortraitField":"MenuHeader");
            nav.SetResourceReference(Control.ForegroundProperty, rail.Visibility==Visibility.Visible?"Accent":"Ink");
            KeyboardNavigation.SetTabNavigation(rail, drawerOpen ? KeyboardNavigationMode.Cycle : KeyboardNavigationMode.Continue);
            Element<FrameworkElement>("CatalogScrim").Visibility = Shown(Compact && drawerOpen);
            toggle.Visibility = Shown(Compact && !floating);
            Element<FrameworkElement>("BrandMark").Visibility = Shown(!Compact);
            Element<FrameworkElement>("EditorBrand").Visibility = Shown(window.ActualWidth >= 960);
            Element<FrameworkElement>("EditorShortcuts").Visibility = Shown(!Compact);
            Element<FrameworkElement>("ProjectButtonLabel").Visibility = Shown(window.ActualWidth >= 685);
            Element<FrameworkElement>("ProjectIndicator").MaxWidth = Math.Min(190, Math.Max(110, window.ActualWidth - (Compact ? 510 : 720)));
            if (focusToggle) toggle.Focus();
            if (focusPage) ((TabItem)Element<TabControl>("WorkspaceTabs").SelectedItem).Focus();
        }

        private void SetDrawer(bool show)
        {
            drawerOpen = Compact && show;
            UpdateLayout();
            if (drawerOpen) search.Focus();
            else if (Compact) Element<Button>("CompactCatalog").Focus();
        }

        private void FocusSearch()
        {
            cardTab.IsSelected = true;
            if (Compact) SetDrawer(true);
            else if (catalogHidden) { catalogHidden=false; UpdateLayout(); }
            Window.GetWindow(search).Activate();
            search.Focus();
            search.SelectAll();
        }

        private void OpenSelection()
        {
            RememberSelection();
            cardTab.IsSelected = true;
            if (drawerOpen) SetDrawer(false);
            cardTab.Focus();
        }

        private async void OnShortcut(object sender, KeyEventArgs e)
        {
            if (Element<ContentControl>("SettingsHost").IsVisible) return;
            if (scripts != null && scripts.Handle(e)) return;
            if (e.Key==Key.Escape && navigationOpen) {
                SetNavigation(false);Element<Button>("ToggleNavigation").Focus();e.Handled=true;return;
            }
            if (e.SystemKey == Key.Left && Keyboard.Modifiers == ModifierKeys.Alt) { e.Handled = true; Back(); return; }
            string command=Hotkeys.Match(e.Key,Keyboard.Modifiers);
            if(command!=null && !busy){
                string button=command=="global"?"SearchGames":command=="compare"?"CompareRecords":command=="resources"?"BrowseAssets":command=="collections"?"OpenCollections":null;
                if(button!=null){
                    var action=Element<Button>(button);e.Handled=true;
                    if(!e.IsRepeat && action.IsEnabled)action.RaiseEvent(new RoutedEventArgs(Button.ClickEvent,action));
                    return;
                }
                if(cardTab.IsSelected && (command=="pin" || command=="close" || command=="next")){
                    e.Handled=true;
                    if(!e.IsRepeat)RecordKeys(command=="pin"?Key.T:command=="close"?Key.W:Key.Tab);
                    return;
                }
                if(command=="search"){e.Handled=true;FocusSearch();return;}
                if(command=="open" && open.IsEnabled){e.Handled=true;ShowProjects();return;}
                if(command=="save" && project!=null){
                    e.Handled=true;
                    if(valid)await SaveOrRun("save");else SelectPlacement();
                    return;
                }
            }
            if (Keyboard.Modifiers==ModifierKeys.Control && (e.Key==Key.Z || e.Key==Key.Y) && EditorRuntime.Active!=null && !(Keyboard.FocusedElement is TextBox)){
                e.Handled=true;Studio(e.Key==Key.Z?"undo":"redo");return;
            }
            if (e.Key == Key.Escape) {
                var files = Element<ComboBox>("ProjectFile");
                if (files.IsDropDownOpen) return;
                if (drawerOpen) { e.Handled = true; SetDrawer(false); }
                else if (Element<FrameworkElement>("ProjectPicker").IsVisible && !busy) { e.Handled = true; ClosePicker(); }
                else if (search.IsKeyboardFocused && search.Text.Length != 0) { e.Handled = true; search.Clear(); }
            }
        }

        private bool Discard()
        {
            return MessageBox.Show(window, EditorText.T("Закрыть текущие изменения без сохранения?"), EditorText.T("Проект противника"),
                MessageBoxButton.YesNo, MessageBoxImage.Question, MessageBoxResult.No) == MessageBoxResult.Yes;
        }

        private string Backend(string verb, string path, EncounterLocation scene = null, CancellationToken token = default(CancellationToken),
                               int? skillId=null, string input=null, Action<string> progress=null, int? questId=null)
        {
            try{
                var output=ExecuteBackend(verb,path,scene,token,skillId,input,progress,questId);
                IssueReport.Event(true,verb,null);return output;
            }catch(Exception e){IssueReport.Event(true,verb,e);throw;}
        }
        private string ExecuteBackend(string verb,string path,EncounterLocation scene,CancellationToken token,
                                      int? skillId,string input,Action<string> progress,int? questId)
        {
            token.ThrowIfCancellationRequested();
            var args = new StringBuilder(verb)
                .Append(" --game ").Append(StatusScreen.Argument(game)).Append(" --bin ").Append(StatusScreen.Argument(bin));
            if (path != null) args.Append(verb.StartsWith("detail",StringComparison.Ordinal) ? " --output " : " --project ").Append(StatusScreen.Argument(path));
            if (skillId.HasValue) args.Append(" --skill ").Append(skillId.Value.ToString(CultureInfo.InvariantCulture));
            if (questId.HasValue) args.Append(" --quest ").Append(questId.Value.ToString(CultureInfo.InvariantCulture));
            if (scene != null) args.Append(" --map ").Append(scene.map).Append(" --encounter ").Append(scene.battle);
            if (verb=="map-export" && input!=null) args.Append(" --check-snapshot");
            if (scene != null && scene.custom != null && verb == "scene") {
                args.Append(" --locator ").Append(scene.locator).Append(" --center");
                foreach (string axis in new[] {"x","y","z"}) args.Append(' ').Append(scene.center[axis].ToString("R",CultureInfo.InvariantCulture));
                args.Append(" --radius ").Append(scene.radius.ToString("R",CultureInfo.InvariantCulture));
            }
            var start = EditorRuntime.Command(python, script, args.ToString(), input != null);
            if(verb=="course-project")
                start.EnvironmentVariables["SVS_STUDIO_COURSE"]=Path.Combine(Path.GetDirectoryName(EditorText.Preference),"FirstSteps");
            if(verb=="catalog" && indexSession!=null)start.EnvironmentVariables["SVS_CATALOG_SESSION"]=indexSession;
            using (var child = new Process { StartInfo = start })
            {
                var errors = new StringBuilder();
                child.ErrorDataReceived += delegate(object sender, DataReceivedEventArgs e) {
                    if (e.Data == null) return;
                    const string prefix = "SVS_PROGRESS ";
                    if (e.Data.StartsWith(prefix, StringComparison.Ordinal))
                        window.Dispatcher.BeginInvoke(new Action(delegate {
                            string value=e.Data.Substring(prefix.Length);
                            if (progress!=null) progress(value); else Message(value,null);
                        }));
                    else errors.AppendLine(e.Data);
                };
                child.Start();
                using (token.Register(delegate {
                    try { if (!child.HasExited) child.Kill(); }
                    catch (InvalidOperationException) { }
                    catch (Win32Exception) { }
                })) {
                    child.BeginErrorReadLine();
                    var output = child.StandardOutput.ReadToEndAsync();
                    if (input!=null) {
                        byte[] bytes=Encoding.UTF8.GetBytes(input);
                        using (var stream=child.StandardInput.BaseStream) stream.Write(bytes,0,bytes.Length);
                    }
                    child.WaitForExit();
                    token.ThrowIfCancellationRequested();
                    string message = errors.ToString().Trim();
                    if (child.ExitCode == 130 && verb=="catalog") throw new OperationCanceledException(message);
                    if (child.ExitCode != 0) throw new InvalidDataException(message.Length > 0 ? message : EditorText.T("Ошибка редактора ") + child.ExitCode);
                    return output.GetAwaiter().GetResult();
                }
            }
        }

        private void Working(bool value)
        {
            busy = value;
            Element<Button>("OpenCrossGame").IsEnabled = !value;
            Element<Button>("OpenSettings").IsEnabled = Element<Button>("EditorBack").IsEnabled = !value;
            open.IsEnabled = !value && catalog != null && catalog.scenario != null;
            placement.IsEnabled = !value;
            Element<FrameworkElement>("ProjectPicker").IsEnabled = !value;
            Element<FrameworkElement>("BusyBar").Visibility = Shown(value);
            RefreshActions();
        }

        private void RefreshActions()
        {
            var record = heroes.SelectedItem as CatalogRecord;
            Element<Button>("OpenRecords").IsEnabled=!busy && catalog!=null;
            Element<Button>("BrowseMapObjects").IsEnabled=!busy && catalog!=null && catalog.scenario!=null && catalog.scenario.maps.Length>0;
            if (cardTab.IsSelected) RefreshProjectUses(record);
            bool selected = catalog != null && catalog.scenario != null && record != null && record.aiProfiles != null && record.aiProfiles.Length > 0;
            bool editing = project != null && placementTab.IsSelected;
            Element<Button>("CustomFromCatalog").IsEnabled = !busy && catalog != null && catalog.scenario != null;
            Element<Button>("CustomFromCatalog").Visibility = Shown(cardTab.IsSelected && (record==null || record.IsActor));
            Element<Button>("CustomPlacement").IsEnabled = !busy && project != null && pendingMember != null;
            create.Visibility = Shown(cardTab.IsSelected && selected);
            newEnemy.Visibility = Shown(cardTab.IsSelected && selected && SameSource(record));
            create.Content = SameSource(record) ? EditorText.T("К противнику") :
                project == null ? EditorText.T("Создать противника") : EditorText.T("Новый проект");
            create.Style = (Style)window.FindResource(project == null ? (object)"Primary" : typeof(Button));
            create.IsEnabled = newEnemy.IsEnabled = !busy;
            var append = Element<Button>("AddToEncounter");
            append.Visibility = Shown(cardTab.IsSelected && selected && project != null);
            bool hasRoom = project != null && project.enemies.Count < location.slots.Length;
            append.IsEnabled = Element<Button>("AddFromCatalog").IsEnabled = !busy && valid && hasRoom;
            string addHint = project == null ? null : !hasRoom ? EditorText.T("Все слоты встречи заняты.") :
                !valid ? EditorText.T("Сначала исправьте отмеченные поля противника") : null;
            append.ToolTip = Element<Button>("AddFromCatalog").ToolTip = addHint;
            Element<Button>("RemoveMember").IsEnabled = !busy && project != null && project.enemies.Count > 1;
            Element<Button>("AddEncounter").IsEnabled = !busy && valid && project != null;
            Element<Button>("RemoveEncounter").IsEnabled = !busy && projectEncounters.Count>1;
            Element<ComboBox>("ProjectEncounters").IsEnabled = !busy && valid && projectEncounters.Count>1;
            Element<ComboBox>("EnemyRoster").IsEnabled = !busy && valid && project != null && project.enemies.Count > 1;
            var revert=Element<Button>("EncounterRevert");
            revert.IsEnabled=!busy && dirty && (savedDocument!=null || openingEncounter!=null);
            revert.Visibility = save.Visibility = export.Visibility = Shown(editing);
            test.Visibility = Shown(editing || (project != null && battleTab.IsSelected));
            save.IsEnabled = export.IsEnabled = !busy && valid;
            test.IsEnabled = standReady && save.IsEnabled;
            if (!standReady) {
                var hint = Element<TextBlock>("StandHint");
                hint.Text=StandHint;
                hint.Visibility=test.Visibility;
                foreach(var button in new[]{test,Element<Button>("TestFullBattle")}) {
                    button.ToolTip=StandHint;
                    ToolTipService.SetShowOnDisabled(button,true);
                }
            }
            Element<Button>("OpenScene").IsEnabled = !busy && project != null && pendingMember != null;
            Element<Button>("LoadRun").IsEnabled=!busy && standReady;
            Element<Button>("LoadHistory").IsEnabled=!busy;
            Element<ComboBox>("LoadGroup").IsEnabled=!busy;
            Element<TextBlock>("LoadOrdinaryHint").Visibility=Shown(project==null);
            Element<FrameworkElement>("BattleIntro").Visibility=Shown(project!=null && lastBattle==null);
            Element<Button>("TestFullBattle").Visibility = Shown(project!=null && location != null && location.battle == 1021);
            Element<Button>("TestFullBattle").IsEnabled = test.IsEnabled;
            Element<FrameworkElement>("ActionBar").Visibility = Shown(create.Visibility == Visibility.Visible || test.Visibility == Visibility.Visible);
            Element<FrameworkElement>("ProjectIndicator").Visibility = Shown(project != null);
            if (project == null) return;
            Element<TextBlock>("ProjectTitle").Text = collectionProject ? EditorText.T("Встречи проекта")+" · "+projectEncounters.Count :
                project.enemies.Count > 1 ? EditorText.T("Встреча") + " #" + project.battle :
                String.IsNullOrWhiteSpace(name.Text) ? EditorText.T("Проект противника") : name.Text.Trim();
            Element<TextBlock>("ProjectState").Text = projectPath == null ? EditorText.T("Не сохранён") : dirty ? EditorText.T("Есть изменения") : EditorText.T("Сохранён");
            Element<FrameworkElement>("ProjectIndicator").ToolTip = projectPath;
        }

        private void Message(string text, string file, bool error = false)
        {
            status.Text = text;
            status.Foreground = (Brush)window.FindResource(error ? "ErrorInk" : "Ink");
            status.ToolTip = file ?? text;
            AutomationProperties.SetHelpText(status, file ?? text);
            AutomationProperties.SetItemStatus(status, error ? EditorText.T("Ошибка") : "");
            resultFolder = file == null ? null : Path.GetDirectoryName(file);
            folderButton.ToolTip = resultFolder;
            folderButton.Visibility = Shown(resultFolder != null);
        }

        private static object Metric(string label, object value, string hint)
        {
            return new { Label = label, Value = value, Hint = hint, Icon = StudioTheme.Stat(label) };
        }

        private string indexSession, indexPrefix;
        private CatalogRecord[] searchRows;
        private bool cancelRequested;

        private void CancelIndex()
        {
            if(indexPrefix==null || cancelRequested)return;
            try{
                Directory.CreateDirectory(Path.GetDirectoryName(indexPrefix));
                File.WriteAllText(indexPrefix+".cancel","");
                cancelRequested=true;
                Element<Button>("CancelIndex").IsEnabled=false;
                Message(EditorText.English?"Cancelling indexing…":"Отмена индексации…",null);
            }catch(Exception ex){Message(ex.Message,null,true);}
        }

        private void ShowSearchPreview()
        {
            var row=Element<ListBox>("SearchRows").SelectedItem as CatalogRecord;
            Element<FrameworkElement>("SearchPreview").Visibility=Shown(row!=null);
            if(row==null)return;
            var group=catalogFilter.Items.OfType<ComboBoxItem>().FirstOrDefault(c=>(string)c.Tag==row.kind);
            Element<TextBlock>("PreviewName").Text=row.Name;
            Element<TextBlock>("PreviewType").Text=(group==null?row.kind:group.Content.ToString())+"   ·   "+row.Number;
        }

        private void ClearSearchPreview()
        {
            if(searchRows==null)return;
            searchRows=null;
            var list=Element<ListBox>("SearchRows");
            list.ItemsSource=null;
            list.Visibility=Visibility.Collapsed;
            heroes.Visibility=Visibility.Visible;
            Element<TextBlock>("CatalogCount").Text="";
            Element<Button>("CopyVisibleIds").IsEnabled=false;
            Element<FrameworkElement>("ListEmpty").Visibility=Visibility.Collapsed;
            Element<FrameworkElement>("SearchPreview").Visibility=Visibility.Collapsed;
        }

        private Dictionary<string,BitmapSource> ReadCardArt()
        {
            var images=new Dictionary<string,BitmapSource>(StringComparer.Ordinal);
            try {
                var decoder=new JavaScriptSerializer {MaxJsonLength=2*1024*1024};
                var icons=decoder.Deserialize<Dictionary<string,string>>(Backend("card-art",null));
                foreach(var icon in icons)
                    using(var stream=new MemoryStream(Convert.FromBase64String(icon.Value)))
                        images.Add(icon.Key,Picture(stream));
            } catch(Exception ex) {
                IssueReport.Event(true,"card-art",ex);
                images.Clear();
            }
            return images;
        }

        private async Task LoadCatalog()
        {
            if (busy) return;
            Working(true);
            long opening=openingClock.IsRunning?openingClock.ElapsedMilliseconds:0;
            openingClock.Stop();
            long backendMs=0,decodeMs=0,imagesMs=0,searchMs=-1;
            var timing=Stopwatch.StartNew();
            Element<Button>("EmptyAction").Visibility = Visibility.Collapsed;
            Element<TextBlock>("EmptyHeading").Text = EditorText.T("Открываем каталог…");
            Element<TextBlock>("EmptyHint").Text = EditorText.T("Читаем игровые таблицы.");
            Message(EditorText.T("Чтение игровых таблиц…"), null);
            var preparation=new System.Windows.Threading.DispatcherTimer{Interval=TimeSpan.FromMilliseconds(250)};
            cancelRequested=false;
            if(catalog==null && File.Exists(Path.Combine(bin,"Planeptune.portable"))){
                string folder=Path.Combine(Environment.GetEnvironmentVariable("SVS_STUDIO_INSTALL_DATA")??ManagerPreferences.DataRoot(bin),"Cache","11797782");
                string progress=Path.Combine(folder,"preparing.txt");
                indexSession=Guid.NewGuid().ToString("N");
                indexPrefix=Path.Combine(folder,"search-"+indexSession);
                string session=indexSession, preview=indexPrefix+".json";
                bool reading=false,previewFailed=false;
                preparation.Tick+=async delegate{
                    if(indexSession!=session || cancelRequested || reading)return;
                    try{
                        if(File.Exists(progress)){
                            var cancel=Element<Button>("CancelIndex");
                            cancel.IsEnabled=true;
                            cancel.Visibility=Visibility.Visible;
                            using(var file=new FileStream(progress,FileMode.Open,FileAccess.Read,FileShare.ReadWrite|FileShare.Delete))
                            using(var input=new StreamReader(file)){
                                var description=input.ReadToEnd();
                                if(description.Length!=0)Message((EditorText.English?"Indexing · ":"Индексация · ")+description,null);
                            }
                        }else Element<Button>("CancelIndex").Visibility=Visibility.Collapsed;
                        if(previewFailed || searchRows!=null || !File.Exists(preview))return;
                        reading=true;
                        var rows=await Task.Run(delegate{
                            var items=new JavaScriptSerializer().Deserialize<CatalogRecord[]>(File.ReadAllText(preview));
                            if(items==null || items.Any(r=>r==null || String.IsNullOrEmpty(r.kind)))
                                throw new ArgumentException("Invalid search records");
                            foreach(var item in items)IndexNames(item);
                            return items;
                        });
                        if(indexSession!=session || cancelRequested || catalog!=null)return;
                        searchRows=rows;
                        Element<TextBlock>("EmptyHeading").Text=EditorText.English?"Search is ready":"Поиск доступен";
                        Element<TextBlock>("EmptyHint").Text=EditorText.English?"Cards will open when indexing finishes.":"Карточки откроются после индексации.";
                        heroes.Visibility=Visibility.Collapsed;
                        Element<ListBox>("SearchRows").Visibility=Visibility.Visible;
                        Filter();
                        searchMs=opening+timing.ElapsedMilliseconds;
                    }catch(IOException){}catch(UnauthorizedAccessException){}
                    catch(Exception){
                        previewFailed=true;
                        if(indexSession==session && !cancelRequested && catalog==null){
                            ClearSearchPreview();
                            Element<TextBlock>("EmptyHint").Text=EditorText.English?"Early search unavailable. Building the full catalog.":"Ранний поиск недоступен. Подготовка полного каталога продолжается.";
                        }
                    }
                    finally{reading=false;}
                };
                preparation.Start();
            }
            try
            {
                var artwork=StudioTheme.HasCardArt ? null : Task.Run(()=>ReadCardArt());
                var loaded = await Task.Run(delegate {
                    var raw=Backend("catalog",null);
                    backendMs=timing.ElapsedMilliseconds;
                    var data=json.Deserialize<GameCatalog>(raw);
                    decodeMs=timing.ElapsedMilliseconds-backendMs;
                    var icons=new Dictionary<string,BitmapImage>();
                    foreach (var icon in data.itemIcons) using (var stream=new MemoryStream(Convert.FromBase64String(icon.Value)))
                        icons.Add(icon.Key,Picture(stream));
                    foreach (var row in data.records.Where(r=>r.item!=null && String.IsNullOrEmpty(r.portrait))) {
                        BitmapImage icon;
                        if (icons.TryGetValue(row.item.icon,out icon)) row.Image=icon;
                    }
                    var skillIcons=new Dictionary<string,BitmapImage>();
                    foreach (var icon in data.skillIcons) using (var stream=new MemoryStream(Convert.FromBase64String(icon.Value)))
                        skillIcons.Add(icon.Key,Picture(stream));
                    foreach (var row in data.records.Where(r=>r.skill!=null)) {
                        BitmapImage icon;
                        if (skillIcons.TryGetValue(row.skill.icon,out icon)) row.Image=icon;
                    }
                    foreach (var row in data.records.Where(r => !String.IsNullOrEmpty(r.portrait)))
                        using (var input = new MemoryStream(Convert.FromBase64String(row.portrait)))
                            row.Image = Picture(input);
                    foreach (var row in data.records) IndexNames(row);
                    return data;
                });
                if(artwork!=null)StudioTheme.SetCardArt(await artwork);
                imagesMs=timing.ElapsedMilliseconds-backendMs-decodeMs;
                var previewSelection=Element<ListBox>("SearchRows").SelectedItem as CatalogRecord;
                ClearSearchPreview();
                catalog = loaded;
                linkedRecords=catalog.records.ToDictionary(r=>(r.item==null ? r.kind : "DbItem")+"/"+r.id);
                Element<TextBlock>("BuildLabel").Text = EditorText.T("Сборка Steam ") + catalog.build;
                Filter();
                if(previewSelection!=null){
                    var match=heroes.Items.OfType<CatalogRecord>().FirstOrDefault(r=>r.kind==previewSelection.kind && r.id==previewSelection.id);
                    if(match!=null){heroes.SelectedItem=match;heroes.ScrollIntoView(match);}
                }
                if(searchMs<0)searchMs=opening+timing.ElapsedMilliseconds;
                var encounter = catalog.scenario;
                if (encounter == null) {
                    Message(EditorText.T("Каталог открыт. Сценарий боя недоступен. ") + catalog.scenarioError, null, true);
                    return;
                }
                PresentEncounter(encounter.locations.Single(e => e.battle == encounter.battle));
                if(!String.IsNullOrEmpty(catalog.compatibility)){
                    Message(EditorText.T("Каталог открыт · ") + catalog.records.Length + " · "+catalog.compatibility+(EditorText.English?" · Mod project / Diagnostics":" · Проект мода / Диагностика"),null);
                    status.Foreground=Brushes.DarkOrange;
                    AutomationProperties.SetItemStatus(status,EditorText.English?"Warning":"Предупреждение");
                }
                else Message(EditorText.T("Каталог открыт · ") + catalog.records.Length + EditorText.T(" записей."), null);
            }
            catch (Exception ex) {
                string error = ex.GetBaseException().Message;
                cancelRequested=cancelRequested && ex.GetBaseException() is OperationCanceledException;
                IssueReport.Record(IssueReport.Area.Catalog,ex);
                ClearSearchPreview();
                if (catalog == null) {
                    Element<TextBlock>("EmptyHeading").Text = cancelRequested ? (EditorText.English?"Indexing cancelled":"Индексация отменена") : EditorText.T("Не удалось открыть каталог");
                    Element<TextBlock>("EmptyHint").Text = error;
                    var action = Element<Button>("EmptyAction");
                    action.Content = EditorText.T("Повторить загрузку");
                    action.Visibility = Visibility.Visible;
                } else {
                    catalog.scenario = null;
                    error = EditorText.T("Каталог открыт. Сценарий боя недоступен. ") + error;
                }
                Message(error, null, !cancelRequested);
            }
            finally {
                preparation.Stop();
                indexSession=null;
                Element<Button>("CancelIndex").Visibility=Visibility.Collapsed;
                if(indexPrefix!=null){
                    foreach(var suffix in new[]{".json",".tmp",".cancel"}){
                        try{File.Delete(indexPrefix+suffix);}catch(IOException){}catch(UnauthorizedAccessException){}
                    }
                    indexPrefix=null;
                }
                Working(false);
                if(catalog!=null && pendingCourse!=null && window.IsVisible){
                    var next=pendingCourse;pendingCourse=null;StartLesson(next);
                }
                if(searchMs>=0 && catalog!=null)
                    StudioTiming.Record(opening,backendMs,decodeMs,imagesMs,timing.ElapsedMilliseconds-backendMs-decodeMs-imagesMs,catalog.records.Length,searchMs);
            }
        }

        private void PresentEncounter(EncounterLocation encounter)
        {
            location = encounter;
            UpdateLocationControls();
            Element<Button>("CustomPlacement").Content=EditorText.T(encounter.custom==null ? "Своя встреча в 3D" : "Переместить центр в 3D");
            Element<TextBlock>("EncounterTitle").Text = EditorText.T("Локатор") + " #" + encounter.locator + "   ·   R " + F(encounter.radius) + EditorText.T(" м");
            Element<TextBlock>("EncounterTitle").ToolTip = encounter.locatorName + (encounter.encounter == null ? "" : "\n" + encounter.encounter.asset);
            Element<TextBlock>("StockLegend").Text = String.Join(", ", encounter.stockRows.Select(r => {
                var stock = catalog.records.FirstOrDefault(c => c.kind == "enemy" && c.id == r["enemy_id_"]);
                return stock == null ? "#" + r["enemy_id_"] : stock.Name + " " + stock.Number;
            }));
            Element<TextBlock>("ArenaLegend").ToolTip = EditorText.T("Центр (X, Y, Z)   ") + F(encounter.center["x"]) + " / " + F(encounter.center["y"]) + " / " + F(encounter.center["z"]);
            Element<FrameworkElement>("StockDot").Visibility = Shown(encounter.stock != null);
            Element<FrameworkElement>("StockLegendRow").Visibility = Shown(encounter.stock != null);
            if (encounter.stock != null) PutDot("StockDot", encounter.stock["position_x_"], encounter.stock["position_z_"]);
        }

        private void DisplayRecord(CatalogRecord row)
        {
            UpdateRecordTabs(row);
            Element<FrameworkElement>("Card").Visibility = Shown(row != null);
            Element<FrameworkElement>("CatalogEmpty").Visibility = Shown(row == null);
            RefreshActions();
            if (row == null) { CancelQuestScene(window); QuestConditions(window).Select(null); return; }

            FillRecord(window,row);
        }

        private static T CardPart<T>(Window view,string key) where T:FrameworkElement { return (T)view.FindName(key); }

        private static void BindCardLayout(Window view)
        {
            CardPart<Grid>(view,"CardOverview").SizeChanged += delegate(object sender, SizeChangedEventArgs e) {
                if (e.WidthChanged) ArrangeCard(view);
            };
        }

        private static void ArrangeCard(Window view)
        {
            var grid = CardPart<Grid>(view,"CardOverview");
            var tools = CardPart<StackPanel>(view,"OverviewTools");
            bool stats = CardPart<Border>(view,"CardStatsPanel").Visibility == Visibility.Visible;
            bool hasTools = CardPart<Border>(view,"ModelPanel").Visibility == Visibility.Visible ||
                            CardPart<Border>(view,"ActorEquipment").Visibility == Visibility.Visible;
            bool wide = grid.ActualWidth >= 730 && stats && hasTools;
            grid.Visibility = Shown(stats || hasTools);
            grid.ColumnDefinitions[1].Width = wide ? new GridLength(.83, GridUnitType.Star) : new GridLength(0);
            Grid.SetRow(tools, wide ? 0 : 1);
            Grid.SetColumn(tools, wide ? 1 : 0);
            tools.Margin = new Thickness(wide ? 8 : 0, !wide && stats && hasTools ? 7 : 0, 0, 0);
        }

        private void FillRecord(Window view,CatalogRecord row)
        {
            CardPart<Image>(view,"Portrait").Source = (row.kind == "hero" ? StudioTheme.Hero(row.menuPortraitKey) : null) ?? row.Image;
            CardPart<Image>(view,"Portrait").ToolTip = row.PreviewModel;
            CancelQuestScene(view);
            QuestConditions(view).Select(row.quest==null ? null : row);
            CardPart<FrameworkElement>(view,"ModelGlyph").Visibility = Shown(row.Image == null && row.skill==null && row.quest==null);
            CardPart<FrameworkElement>(view,"QuestGlyph").Visibility = Shown(row.quest!=null);
            var skillGlyph=CardPart<TextBlock>(view,"SkillGlyph");
            skillGlyph.Visibility=Shown(row.Image==null && row.skill!=null);
            skillGlyph.Text=row.kind=="exe" ? "EXE" : "✦";
            CardPart<TextBlock>(view,"HeroName").Text = row.Name;
            CardPart<TextBlock>(view,"HeroIdentity").Text = String.Join("    ·    ", new[] { row.Category, row.jp, EditorText.English ? row.name : row.en }.Where(label => !String.IsNullOrEmpty(label)).Distinct());
            bool item=row.item!=null, skill=row.skill!=null, actor=row.IsActor, quest=row.quest!=null;
            CardPart<FrameworkElement>(view,"ItemDetailsPanel").Visibility=Shown(item);
            CardPart<FrameworkElement>(view,"RawItemSection").Visibility=Shown(item || quest);
            CardPart<FrameworkElement>(view,"ItemUsesPanel").Visibility=Shown(item);
            CardPart<FrameworkElement>(view,"ActorEquipment").Visibility=Shown(actor);
            CardPart<FrameworkElement>(view,"ActorSkills").Visibility=Shown(row.kind=="hero");
            CardPart<FrameworkElement>(view,"SkillPanel").Visibility=Shown(skill);
            CardPart<FrameworkElement>(view,"QuestPanel").Visibility=Shown(quest);
            CardPart<FrameworkElement>(view,"ModelPanel").Visibility=Shown(item || actor);
            CardPart<FrameworkElement>(view,"EnemyLoot").Visibility=Shown(row.drops!=null && row.drops.Length>0);
            CardPart<FrameworkElement>(view,"UsagePanel").Visibility=Shown(actor && view==window);
            if (item) FillItem(view,row);
            else if (skill) FillSkill(view,row);
            else if (quest) FillQuest(view,row);
            else {FillActor(view,row); if (row.kind=="hero") FillLearnedSkills(view,row);}
            CardPart<Button>(view,"HeroWizard").Visibility=Shown(row.kind=="hero");
            var preview=CardPart<Button>(view,"ShowModel");
            preview.Visibility=Shown(!item || row.prefab!=null);
            preview.IsEnabled=row.prefab!=null;
            string sourceFile = Path.GetFullPath(Path.Combine(game, row.source.bundle));
            var sources = new List<string> {
                EditorText.T("Игровая запись  #") + row.id + "    ·    datas_[" + row.rowIndex + "]",
                row.source.asset + "    ·    PathID " + row.source.pathID, sourceFile };
            if (item) {
                sources.Add("\n"+row.item.icon+"    ·    "+catalog.itemAtlas.asset+"    ·    PathID "+catalog.itemAtlas.pathID);
                sources.Add(Path.GetFullPath(Path.Combine(game,catalog.itemAtlas.bundle)));
            }
            foreach (var mesh in new[] {row.prefab}.Concat(row.prefabVariants ?? new GameAsset[0]).Where(a=>a!=null).GroupBy(a=>a.asset).Select(g=>g.First())) {
                sources.Add(EditorText.T("\nМодель    ") + mesh.asset + "    ·    PathID " + mesh.pathID);
                sources.Add(Path.GetFullPath(Path.Combine(game,mesh.bundle)));
            }
            CardPart<TextBox>(view,"HeroSource").Text = String.Join("\n", sources);
            CardPart<Button>(view,"LocateSource").ToolTip = sourceFile;
            ArrangeCard(view);
            CardPart<ScrollViewer>(view,"Card").ScrollToTop();
        }

        private void FillActor(Window view,CatalogRecord row)
        {
            CardPart<FrameworkElement>(view,"CardStatsPanel").Visibility=Visibility.Visible;
            CardPart<TextBlock>(view,"StatsTitle").Text=EditorText.T("Базовые параметры");
            CardPart<ItemsControl>(view,"IdentityFacts").ItemsSource = new[] {
                Metric(EditorText.T("Игровой ID"), row.id, EditorText.T("Номер записи")), Metric(EditorText.T("Уровень"), row.level, EditorText.T("Базовый уровень записи")),
                Metric(EditorText.T("Модель"), row.model, row.modelKey) };
            var s = row.stats;
            CardPart<ItemsControl>(view,"HeroStats").ItemsSource = new[] {
                Metric("HP", s["hp"], EditorText.T("Очки здоровья")), Metric("AP", s["ap_base"] + "–" + s["ap_max"], EditorText.T("Базовые и максимальные очки действий")),
                Metric("STR", s["str"], EditorText.T("Сила")), Metric("VIT", s["vit"], EditorText.T("Живучесть")), Metric("INT", s["int"], EditorText.T("Интеллект")),
                Metric("MEN", s["men"], EditorText.T("Дух")), Metric("AGI", s["agi"], EditorText.T("Ловкость")), Metric("TEC", s["tec"], EditorText.T("Техника")),
                Metric("SPD", s["spd"], EditorText.T("Скорость")), Metric("LUK", s["luk"], EditorText.T("Удача")) };
            FillEquipment(view,row);
            CardPart<TextBlock>(view,"ModelHeading").Text=EditorText.T("Игровая модель");
            CardPart<TextBlock>(view,"ModelKey").Text = row.modelKey + EditorText.T("    ·    Движения ") + row.motion;
        }

        private void ShowSceneRecord(Window owner,CatalogRecord row)
        {
            Window view;
            using (var stream=Assembly.GetExecutingAssembly().GetManifestResourceStream("EditorWindow.xaml"))
                view=(Window)XamlReader.Load(stream);
            EditorText.Apply(view);
            BindCardLayout(view);
            view.Owner=owner;
            view.Width=Math.Min(740,SystemParameters.WorkArea.Width); view.Height=Math.Min(700,SystemParameters.WorkArea.Height);
            var trail=new Stack<Action>();
            var card=CardPart<ScrollViewer>(view,"Card");
            Action<CatalogRecord> present=delegate(CatalogRecord target) {
                row=target;
                view.Title=EditorText.T(row.quest!=null ? "Карточка квеста" : row.skill!=null ? "Карточка навыка" : row.item==null ? "Карточка персонажа" : "Карточка предмета")+" · "+row.Name;
                FillRecord(view,row);
            };
            WireCardLinks(view,delegate(CatalogRecord target) {
                var previous=row;
                string query=CardPart<TextBox>(view,"ItemUseQuery").Text;
                double offset=card.VerticalOffset;
                trail.Push(delegate {
                    present(previous);
                    if (previous.item!=null) CardPart<TextBox>(view,"ItemUseQuery").Text=query;
                    card.UpdateLayout();
                    card.ScrollToVerticalOffset(offset);
                });
                present(target);
            });
            present(row);
            CardPart<Button>(view,"CopyRecordId").Click+=delegate { CopyValue(row.id.ToString(CultureInfo.InvariantCulture)); };
            var ids=CardPart<Button>(view,"MoreIds");
            ids.Click+=delegate { OpenRecordIds(ids,row); };
            CardPart<Button>(view,"HeroWizard").Click+=delegate {HeroWizard(view,row);};
            CardPart<Button>(view,"ShowModel").Click+=delegate {
                ModelPreview.Show(view,python,Path.Combine(Path.GetDirectoryName(script),"model_preview.py"),game,row,catalog.records);
            };
            CardPart<Button>(view,"LocateSource").Click+=delegate { LocateRecordSource(view,row); };
            ((Panel)card.Parent).Children.Remove(card);
            card.Visibility=Visibility.Visible;
            var layout=new DockPanel();
            var back=new Button { Content=EditorText.T("← Назад"),Margin=new Thickness(16,8,16,2),HorizontalAlignment=HorizontalAlignment.Left };
            AutomationProperties.SetAutomationId(back,"SceneRecordBack");
            Action goBack=delegate { if (trail.Count==0) view.Close(); else trail.Pop()(); };
            back.Click+=delegate { goBack(); };
            view.PreviewKeyDown+=delegate(object sender,KeyEventArgs e) {
                if (e.Key==Key.Escape || (e.SystemKey==Key.Left && Keyboard.Modifiers==ModifierKeys.Alt)) { e.Handled=true; goBack(); }
            };
            DockPanel.SetDock(back,Dock.Top); layout.Children.Add(back); layout.Children.Add(card);
            view.Content=layout; view.ShowDialog();
        }

        private void LocateRecordSource(Window owner,CatalogRecord row)
        {
            LocateSourceFile(owner,row.source);
        }

        private void LocateSourceFile(Window owner,GameAsset source)
        {
            string path=Path.GetFullPath(Path.Combine(game,source.bundle));
            try {
                if (!File.Exists(path)) throw new FileNotFoundException(EditorText.T("Файл таблицы отсутствует в выбранной игре."),path);
                Process.Start(new ProcessStartInfo("explorer.exe","/select,"+StatusScreen.Argument(path)){UseShellExecute=false});
            } catch (Exception ex) {
                if (owner==window) Message(ex.GetBaseException().Message,null,true);
                else MessageBox.Show(owner,ex.GetBaseException().Message,EditorText.T("Источник"));
            }
        }

        private static string SearchName(string input)
        {
            return input.Normalize(NormalizationForm.FormKC).ToLowerInvariant().Replace('ё', 'е');
        }

        private static void IndexNames(CatalogRecord row)
        {
            row.searchKeys = (row.aliases ?? new string[0]).Where(a => !String.IsNullOrEmpty(a))
                .Select(SearchName).Distinct(StringComparer.Ordinal).ToArray();
        }

        private static bool MatchesName(CatalogRecord row, string query, bool exact)
        {
            if (row.searchKeys == null) IndexNames(row);
            foreach (string key in row.searchKeys)
                if (exact ? key == query : key.Contains(query)) return true;
            return false;
        }

        private void Filter()
        {
            if(restoringRecord)return;
            string query = SearchName(search.Text.Trim());
            Element<FrameworkElement>("SearchHint").Visibility = Shown(search.Text.Length == 0);
            Element<FrameworkElement>("ClearSearch").Visibility = Shown(search.Text.Length != 0);
            if (catalog == null && searchRows==null) return;
            var list=catalog==null?Element<ListBox>("SearchRows"):heroes;
            var previous = list.SelectedItem as CatalogRecord;
            IEnumerable<CatalogRecord> results = catalog==null?searchRows:catalog.records;
            var group=catalogFilter.SelectedItem as ComboBoxItem;
            string kind=group==null ? null : group.Tag as string;
            if (kind!=null) results=results.Where(row=>row.kind==kind);
            if (query.Length != 0) {
                int numericId;
                string digits = query.StartsWith("#", StringComparison.Ordinal) ? query.Substring(1) : query;
                if (Int32.TryParse(digits, NumberStyles.None, CultureInfo.InvariantCulture, out numericId))
                    results = results.Where(row => row.id == numericId);
                else
                    results = results.Where(row => MatchesName(row, query, false));
            }
            var found = results.ToList();
            Element<Button>("CopyVisibleIds").IsEnabled = found.Count > 0;
            list.ItemsSource = found;
            var exact = query.Length == 0 ? null : found.FirstOrDefault(row => MatchesName(row, query, true));
            var selected = previous != null && found.Contains(previous) ? previous : null;
            if (exact != null && (selected == null || !MatchesName(selected, query, true))) selected = exact;
            list.SelectedItem = selected ?? found.FirstOrDefault();
            if (list.SelectedItem != null) list.ScrollIntoView(list.SelectedItem);
            Element<TextBlock>("CatalogCount").Text = found.Count.ToString()+(catalog==null?" / "+searchRows.Length:"");
            Element<FrameworkElement>("ListEmpty").Visibility = Shown(found.Count == 0);
            if(catalog==null)return;
            if (found.Count == 0) {
                Element<FrameworkElement>("Card").Visibility = Visibility.Collapsed;
                Element<FrameworkElement>("CatalogEmpty").Visibility = Visibility.Visible;
                Element<TextBlock>("EmptyHeading").Text = EditorText.T("Записи не найдены");
                Element<TextBlock>("EmptyHint").Text = EditorText.T("Попробуйте другое имя, игровой ID или группу каталога.");
                var action = Element<Button>("EmptyAction");
                action.Content = EditorText.T("Сбросить поиск");
                action.Visibility = Visibility.Visible;
            }
        }

        private static string F(double value) { return value.ToString("0.##", CultureInfo.InvariantCulture); }
        private static BitmapImage Picture(Stream input)
        {
            var pic = new BitmapImage();
            pic.BeginInit(); pic.CacheOption = BitmapCacheOption.OnLoad; pic.StreamSource = input; pic.EndInit();
            pic.Freeze();
            return pic;
        }
        private bool Coordinate(TextBox box, out double value)
        {
            return Double.TryParse(box.Text.Trim().Replace(',', '.'), NumberStyles.Float, CultureInfo.InvariantCulture, out value)
                && !Double.IsNaN(value) && Math.Abs(value) <= location.radius;
        }
        private void PutDot(string key, double x, double z)
        {
            var dot = Element<FrameworkElement>(key);
            Canvas.SetLeft(dot, MapCenter + x * PixelsPerMeter - dot.Width / 2);
            Canvas.SetTop(dot, MapCenter - z * PixelsPerMeter - dot.Height / 2);
        }

        private void SetPoint(double x, double z)
        {
            if (x*x + z*z > location.radius*location.radius + .00001) return;
            localX.Text = F(Math.Round(x, 1));
            localZ.Text = F(Math.Round(z, 1));
        }

        private static void Mark(TextBox box, string error)
        {
            box.Tag = error == null ? null : "error";
            AutomationProperties.SetHelpText(box, error ?? "");
        }

        private void FieldErrors(string key, params string[] errors)
        {
            var label = Element<TextBlock>(key);
            label.Text = String.Join(" ", errors.Where(error => error != null));
            label.Visibility = Shown(label.Text.Length != 0);
        }

        private void ValidateFields()
        {
            int enemyId, health;
            double x, z;
            string title = name.Text.Trim();
            string nameError = title.Length == 0 ? EditorText.T("Введите имя противника.") :
                title.Any(c => c < 32 || "|<>".Contains(c)) ? EditorText.T("Уберите разметку и управляющие знаки из имени.") : null;
            string idError = !Int32.TryParse(id.Text, out enemyId) || enemyId < 1 || enemyId > 65535 ? EditorText.T("Введите ID от 1 до 65535.") :
                Array.IndexOf(catalog.scenario.occupiedIds, enemyId) >= 0 || projectEncounters.SelectMany(g=>g.enemies).Any(e => e != Member && e.id == enemyId)
                ? EditorText.T("Игровой ID ") + enemyId + EditorText.T(" уже занят. Выберите другой.") : null;
            string hpError = !Int32.TryParse(hp.Text, out health) || health < 1 ? EditorText.T("Введите HP от 1 до 2147483647.") : null;
            string xError = Coordinate(localX, out x) ? null : EditorText.T("Координата X вне арены.");
            string zError = Coordinate(localZ, out z) ? null : EditorText.T("Координата Z вне арены.");
            if (xError == null && zError == null && x*x + z*z > location.radius*location.radius + .00001)
                zError = EditorText.T("Точка за пределами радиуса встречи.");
            Mark(name, nameError); Mark(id, idError); Mark(hp, hpError); Mark(localX, xError); Mark(localZ, zError);
            FieldErrors("EnemyError", nameError, idError, hpError);
            FieldErrors("CoordinateError", xError, zError);
            bool located = xError == null && zError == null;
            Element<FrameworkElement>("EnemyDot").Visibility = Shown(located);
            if (located) PutDot("EnemyDot", x, z);
            UpdateRosterLabels(title, id.Text);
            Element<TextBlock>("BattlePlan").Text = EditorText.T("Бой ") + project.battle + " · " +
                String.Join(", ", project.enemies.Select(e => e == Member ? title : e.name));
            var edited = Member.Copy();
            bool parametersValid = ReadParameters(edited);
            edited.name = title;
            edited.id = enemyId;
            edited.stats["hp"] = health;
            parametersValid=ReadEconomy(edited) && parametersValid;
            parametersValid=ReadDifficulty(edited) && parametersValid;
            valid = nameError == null && idError == null && hpError == null && located && parametersValid;
            if (located) { edited.x = x; edited.z = z; }
            pendingMember = nameError == null && idError == null && hpError == null && parametersValid ? edited : null;
            dirty = !valid || savedDocument == null || SerializeDocument(edited) != savedDocument;
            if(recoveryKey!=null && !filling){
                if(valid && dirty)encounterDraft.Schedule(recoveryKey,SerializeDocument(edited));
                else if(!dirty)encounterDraft.Clear(recoveryKey);
            }
            battleTab.ToolTip = valid ? null : EditorText.T("Сначала исправьте отмеченные поля противника");
            RefreshActions();
        }

        private void ClearEvidence()
        {
            lastBattle = null;
            Element<FrameworkElement>("BattleEvidence").Visibility = Visibility.Collapsed;
            Element<Image>("BattleFrame").Source = null;
            Element<FrameworkElement>("BattleIntro").Visibility = Visibility.Visible;
            Element<TextBlock>("BattleHeading").Text = EditorText.T("Проверка на стенде");
            test.Content = EditorText.T("Проверить появление");
        }

        private void SelectPlacement()
        {
            placementTab.IsSelected = true;
            name.Focus();
        }

        private void Edit(EncounterProject value, string path, string contents, List<EncounterProject> groups=null)
        {
            encounterDraft.Flush();
            recoveryKey="encounter-"+Guid.NewGuid().ToString("N").Substring(0,12)+".svsproject";
            project = value;
            collectionProject = groups!=null;
            projectEncounters.Clear();
            projectEncounters.AddRange(groups??new List<EncounterProject>{value});
            projectPath = path;
            lastContents = contents;
            openingEncounter=SerializeDocument(null);
            savedDocument = path==null ? null : openingEncounter;
            placementTab.IsEnabled = true;
            placementTab.ToolTip = null;
            ActivateEncounter(value);
            Message(path == null ? EditorText.T("Выберите точку появления копии.") : EditorText.T("Открыт проект ") + Path.GetFileName(path), path);
        }

        private void ClosePicker()
        {
            Element<FrameworkElement>("ProjectPicker").Visibility = Visibility.Collapsed;
            open.Focus();
        }

        private void ShowProjects()
        {
            EndLesson();
            var panel = Element<FrameworkElement>("ProjectPicker");
            if (panel.Visibility == Visibility.Visible) { ClosePicker(); return; }
            if (drawerOpen) SetDrawer(false);
            try
            {
                var options = Directory.Exists(projects)
                    ? Directory.GetFiles(projects, "*.svsproject.json").OrderByDescending(File.GetLastWriteTimeUtc).ToList()
                    : new List<string>();
                if(!FixRequirement.Required && Directory.Exists(Path.GetDirectoryName(script)))
                    options.AddRange(Directory.GetFiles(Path.GetDirectoryName(script), "*.svsproject.json").OrderBy(p=>p));
                if(Directory.Exists(Autosave.Folder))
                    options.InsertRange(0,Directory.GetFiles(Autosave.Folder,"encounter-*.svsproject.json").OrderByDescending(File.GetLastWriteTimeUtc));
                var box = Element<ComboBox>("ProjectFile");
                box.ItemsSource = options.Select(p => new FileInfo(p)).ToList();
                box.Text = projectPath ?? options.FirstOrDefault() ?? "";
                panel.Visibility = Visibility.Visible;
                box.Focus();
            }
            catch (Exception ex) { Message(ex.GetBaseException().Message, null, true); }
        }
        private async Task OpenProject()
        {
            if (busy || (dirty && !Discard())) return;
            Working(true);
            Message(EditorText.T("Открываем проект…"), null);
            try
            {
                string text = Element<ComboBox>("ProjectFile").Text.Trim();
                if(text.Length==0) throw new IOException(EditorText.English ? "Select a project file." : "Выберите файл проекта.");
                string path = Path.GetFullPath(text);
                string contents = File.ReadAllText(path);
                string checkedData = await Task.Run(() => Backend("validate", path));
                if (File.ReadAllText(path) != contents) throw new IOException(EditorText.T("Проект изменился во время открытия."));
                var header = json.Deserialize<EncounterDocument>(checkedData);
                var groups = header.format==5 ? header.encounters : null;
                var loaded = groups==null ? json.Deserialize<EncounterProject>(checkedData) : groups[0];
                var source = Record(loaded.enemies[0].sourceKind, loaded.enemies[0].sourceId);
                if (!heroes.Items.Contains(source)) {
                    catalogFilter.SelectedIndex = 0;
                    search.Clear();
                }
                heroes.SelectedItem = source;
                heroes.ScrollIntoView(source);
                cardTab.IsSelected = true;
                bool recovery=String.Equals(Path.GetDirectoryName(path),Path.GetFullPath(Autosave.Folder),StringComparison.OrdinalIgnoreCase);
                bool incoming=EditorRuntime.Active!=null && !String.Equals(Path.GetDirectoryName(path),EditorRuntime.Active,StringComparison.OrdinalIgnoreCase);
                Edit(loaded,recovery||incoming?null:path,recovery||incoming?null:contents,groups);
                if(recovery){
                    encounterDraft.Clear(recoveryKey);
                    recoveryKey=Path.GetFileNameWithoutExtension(path);
                    Message(EditorText.English?"Draft recovered. Save as a new project.":"Черновик восстановлен. Сохраните как новый проект.",path);
                }
                Element<FrameworkElement>("ProjectPicker").Visibility = Visibility.Collapsed;
            }
            catch (Exception ex) { IssueReport.Record(IssueReport.Area.Project,ex); Message(ex.GetBaseException().Message, null, true); }
            finally { Working(false); }
        }

        private async Task SaveOrRun(string verb)
        {
            if (busy || project == null || !valid) return;
            bool battle = verb == "battle" || verb == "battle-full";
            Working(true);
            try
            {
                CommitMember();
                Directory.CreateDirectory(projects);
                string stem = collectionProject ? "Encounters" : project.enemies.Count == 1 ? "Enemy-" + Member.id : "Encounter-" + project.battle;
                string path = projectPath ?? Path.Combine(projects, stem + "-" + Guid.NewGuid().ToString("N").Substring(0, 8) + ".svsproject.json");
                string saved = SerializeDocument(null);
                string tmp = Path.Combine(Path.GetDirectoryName(path), "." + Guid.NewGuid().ToString("N") + ".tmp");
                try
                {
                    File.WriteAllText(tmp, saved, new UTF8Encoding(false));
                    Message(EditorText.T("Проверка состава и точек появления…"), null);
                    await Task.Run(() => Backend("validate", tmp));
                    if (projectPath == null) File.Move(tmp, path);
                    else
                    {
                        if (File.ReadAllText(path) != lastContents) throw new IOException(EditorText.T("Проект изменён на диске. Откройте его заново."));
                        File.Replace(tmp, path, null);
                    }
                }
                finally { File.Delete(tmp); }
                dirty = false; projectPath = path; lastContents = saved;
                savedDocument = saved;
                if(recoveryKey!=null)encounterDraft.Clear(recoveryKey);
                EditorRuntime.Checkpoint();
                RefreshActions();
                if (verb == "save") { Message(EditorText.T("Проект сохранён."), path); return; }
                if (battle) {
                    ClearEvidence();
                    Element<TextBlock>("BattleHeading").Text = EditorText.T("Идёт проверка на стенде");
                    battleTab.IsSelected = true;
                }
                Message(battle ? EditorText.T("Подготовка тестовой встречи…") : EditorText.T("Сборка пакета…"), null);
                string result = await Task.Run(() => Backend(verb, path, battle ? location : null));
                var response = json.Deserialize<EditorResult>(result);
                string file = battle ? response.report : response.path;
                if (battle)
                {
                    var image=Element<Image>("BattleFrame");
                    bool hasFrame=!String.IsNullOrEmpty(response.mod.screenshot);
                    image.Visibility=Shown(hasFrame);
                    if (hasFrame)
                        using (var frame = File.OpenRead(response.mod.screenshot)) image.Source = Picture(frame);
                    PresentBattle(response);
                    battleTab.IsSelected = true;
                }
                Message(battle ? BattleStatus(response) : EditorText.T("Пакет собран и проверен."), file);
            }
            catch (Exception ex) {
                IssueReport.Record(battle?IssueReport.Area.Battle:verb=="save"?IssueReport.Area.Project:IssueReport.Area.Export,ex);
                if (battle) Element<TextBlock>("BattleHeading").Text = EditorText.T("Проверка прервана");
                Message(ex.GetBaseException().Message, null, true);
            }
            finally { Working(false); }
        }

        private static string BattleStatus(EditorResult response)
        {
            if (response.mode=="condition") return EditorText.T(response.mod.condition.available ?
                "Условие выполнено. Противники появились." : "Условие скрыло встречу. Пакет снят.");
            return EditorText.T(response.mode == "placement" ? "Появление проверено. Пакет снят." : "Оба боя пройдены, откат проверен.");
        }

        private void PresentBattle(EditorResult response)
        {
            lastBattle = response;
            bool placementOnly = response.mode != "full";
            var gate=response.mod.condition;
            Element<TextBlock>("BattleSummary").Text = String.Join(Environment.NewLine, response.mod.copies.Select(copy =>
                placementOnly ? copy.name + " (#" + copy.id + ") · X " + copy.x + " · Z " + copy.z :
                copy.name + " (" + copy.id + EditorText.T(") · навык ") + copy.hit["skill"] +
                EditorText.T(" · HP цели #") + copy.hit["victim"] + "   " + copy.hit["hp0"] + " → " + copy.hit["hp1"]));
            Element<TextBlock>("BattleSummary").Visibility=Shown(response.mod.copies.Length!=0);
            var summary=Element<TextBlock>("ControlSummary");
            if (gate!=null) {
                var story=catalog.scenario.storyEvents.First(e=>e.questId==gate.questId);
                summary.Text=story.Label+" · "+EditorText.T(gate.count>0 ? "Завершено" : "Ещё не завершено")+
                    Environment.NewLine+EditorText.T(gate.available ? "Условие выполнено. Противники появились." : "В точке встречи нет маркера. Бой не начался.");
            } else if (placementOnly) summary.Text=EditorText.T(response.mod.solo ? "Слайну появилась в выбранной точке." :
                project.custom!=null ? "Все участники своей встречи появились в заданных точках." :
                "Участники появились вместе со Слайну #110. Точки появления совпали с проектом.");
            else summary.Text=EditorText.T("Победа в обоих боях. После отката во встрече остался противник #")+
                String.Join(", #",response.control.enemies)+".";
            Element<FrameworkElement>("BattleIntro").Visibility = Visibility.Collapsed;
            Element<FrameworkElement>("BattleEvidence").Visibility = Visibility.Visible;
            test.Content = EditorText.T("Проверить появление");
        }
    }
}

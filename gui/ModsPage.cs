using System;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using System.Reflection;
using System.Threading.Tasks;
using System.Windows;
using System.Windows.Automation;
using System.Windows.Controls;
using System.Windows.Controls.Primitives;
using System.Windows.Data;
using System.Windows.Input;
using System.Windows.Markup;
using System.Windows.Media;

namespace Svs.ModManager
{
    internal sealed partial class ModsPage
    {
        public class Requirement {
            public string id { get; set; }
            public string version { get; set; }
            public override string ToString() { return id + " " + version; }
        }
        public class Row : ModEntry {
            internal CardInfo card;
            public string sha256 { get; set; }
            public string state { get; set; }
            public long bytes { get; set; }
            public long unique_bytes { get; set; }
            public bool active { get; set; }
            public bool disabled { get; set; }
            public Requirement[] dependencies { get; set; }
            public Requirement[] conflicts { get; set; }
            public string[] paths { get; set; }
            public string ToggleId { get { return "Enable." + id + "." + version; } }
            public string Membership { get; set; }
            public string Rank { get; set; }
            public string StateLabel { get; set; }
            public string Size { get { return ModDisplay.Size(bytes); } }
            public override string ToString() { return id; }
        }
        public class Module {
            public string path { get; set; }
            public string owner { get; set; }
            public string Rank { get; set; }
            public string Name { get; set; }
            public string State { get; set; }
        }
        public class PlannedFile {
            public string path { get; set; }
            public string action { get; set; }
        }
        public class Step {
            public string id { get; set; }
            public PlannedFile[] files { get; set; }
        }
        public class Plan { public Step[] steps { get; set; } }
        public class Offer {
            public string owner { get; set; }
            public string version { get; set; }
            public string sha { get; set; }
            public string path { get; set; }
            public int value { get; set; }
            public string file_hash { get; set; }
            public long size { get; set; }
            public string ShortValue {get{return file_hash==null?value.ToString():file_hash.Substring(0,12);}}
        }
        public class Field {
            public string key { get; set; }
            public string token { get; set; }
            public string ru { get; set; }
            public string en { get; set; }
            public string field { get; set; }
            public int record { get; set; }
            public int original { get; set; }
            public int? effective { get; set; }
            public string selected { get; set; }
            public bool conflict { get; set; }
            public Offer[] offers { get; set; }
            public bool FileConflict {get{return offers[0].file_hash!=null;}}
        }
        public class MergedRecord {
            public string table { get; set; }
            public int record { get; set; }
            public string ru { get; set; }
            public string en { get; set; }
            public Dictionary<string,int> original { get; set; }
            public Dictionary<string,int?> effective { get; set; }
            public Dictionary<string,string> sources { get; set; }
            public string Key { get { return table + "/" + record; } }
            public string Title { get { return (EditorText.English ? en : ru) + "  #" + record + "   ·   " + table; } }
        }
        public class StatRow {
            public string Key { get; set; }
            public string Detail { get; set; }
            public string Stat { get; set; }
            public string Owner { get; set; }
            public int Original { get; set; }
            public int? Effective { get; set; }
            public bool Changed { get { return Effective != Original; } }
            public string Description { get { return Stat + " " + Original + " → " + Effective + " " + Owner; } }
        }
        public class Audit {
            public int archives { get; set; }
            public int profiles { get; set; }
            public string build { get; set; }
            public int sdk { get; set; }
        }
        public class Snapshot {
            public LookSlot[] looks {get;set;}
            public MergedRecord[] merged_records { get; set; }
            public Field[] fields { get; set; }
            public Field[] file_conflicts { get; set; }
            public Field[] Issues {get{return (fields??new Field[0]).Concat(file_conflicts??new Field[0])
                .Where(f=>f.conflict).OrderBy(f=>f.selected!=null).ThenBy(f=>f.FileConflict).ToArray();}}
            public int unresolved { get; set; }
            public string profile { get; set; }
            public string[] profiles { get; set; }
            public string[] order { get; set; }
            public Row[] packages { get; set; }
            public Module[] modules { get; set; }
            public string error { get; set; }
            public string conflict { get; set; }
            public Plan preview { get; set; }
        }

        private readonly Locations paths;
        private readonly Window window;
        private readonly FrameworkElement page, body;
        private readonly ContentControl host;
        private readonly DataGrid grid, plugins;
        private readonly ComboBox profiles, target, filter, source;
        private readonly TextBox search;
        private Snapshot data;
        private List<Module> session;
        private string sessionInfo;
        private bool busy;
        private Row drag;
        private Point origin;
        private string store { get { return paths.Preferences.Get("Library"); } }
        private string folder { get { return target.SelectedIndex == 1 ? paths.Game : paths.SharedStand; } }
        private Row selected { get { return grid.SelectedItem as Row; } }
        private T UI<T>(string key) where T : FrameworkElement { return (T)page.FindName("Mods" + key); }
        private string L(string key, params object[] args) {
            return String.Format((string)window.FindResource("Text." + key), args);
        }
        private string Title(string id) { return ModEntry.Name(page,id); }
        private void On(string key, RoutedEventHandler action) { UI<Button>(key).Click += action; }
        public ModsPage(Window owner, Locations locations) {
            window = owner; paths = locations;
            body = (FrameworkElement)owner.FindName("PageBody");
            host = (ContentControl)owner.FindName("ModsHost");
            using (var stream = Assembly.GetExecutingAssembly().GetManifestResourceStream("ModsPage.xaml"))
                page = (FrameworkElement)XamlReader.Load(stream);
            host.Content = page;
            grid = UI<DataGrid>("Rows"); plugins = UI<DataGrid>("Plugins");
            profiles = UI<ComboBox>("Profiles"); target = UI<ComboBox>("Target");
            source = UI<ComboBox>("Source"); filter = UI<ComboBox>("Filter"); search = UI<TextBox>("Search");
            ((Button)owner.FindName("OpenMods")).Click += async delegate {
                body.Visibility = Visibility.Hidden;
                host.Visibility = Visibility.Visible;
                Columns();
                await Load("list");
            };
            On("Review",delegate { UI<TabItem>("PlanTab").IsSelected=true; });
            On("Issues",delegate { UI<TabItem>("FieldsTab").IsSelected=true; });
            UI<ComboBox>("Versions").SelectionChanged+=delegate { VersionHint(); };
            On("UseVersion",async delegate {
                var choice=UI<ComboBox>("Versions").SelectedItem as Row;
                if (busy || selected==null || choice==null || choice.active || choice.id!=selected.id) return;
                await Toggle(choice,false);
                if (data!=null) Filter(choice.sha256);
            });
            InitCard();
            InitCollection();
            InitSnapshots();
            InitModSettings();
            InitSaves();
            UI<Button>("Audit").Content=M("Проверить библиотеку","Audit library");
            On("Audit",async delegate{
                if(busy)return;
                busy=true;page.IsEnabled=false;Status("busy",L("LibraryWorking"));
                try {
                    var r=await ModLibrary.Request<Audit>(paths.Cli,store,"audit",null);
                    Status("audit",M("Проверено пакетов · ","Packages checked · ")+r.archives+M("   Профилей · ","   Profiles · ")+r.profiles+"   SvS "+r.build+" · SDK "+r.sdk);
                }catch(Exception ex){
                    Status("error",M("Ошибка проверки библиотеки","Library audit failed"));
                    var report=new TextBox{Text=ex.Message,IsReadOnly=true,TextWrapping=TextWrapping.Wrap,VerticalScrollBarVisibility=ScrollBarVisibility.Auto,Margin=new Thickness(10)};
                    new Window{Owner=window,Title=M("Проверка библиотеки","Library audit"),Width=720,Height=450,Content=report,WindowStartupLocation=WindowStartupLocation.CenterOwner}.ShowDialog();
                }finally{busy=false;page.IsEnabled=true;}
            });
            UI<TabItem>("GraphTab").Header=M("Схема","Graph");
            On("Back", delegate { Close(); });
            On("Library", Library);
            On("Actions", Library);
            On("Refresh", async delegate { await Load("list"); });
            On("Verify", async delegate { await Load("verify"); });
            foreach(string key in new[]{"Picture","ResetPicture"})On(key,delegate {
                try {
                    if(ModEntry.Choose(window,store,selected,key=="ResetPicture")){
                        ModEntry.Pictures(store,data.packages);
                        grid.Items.Refresh();
                    }
                } catch(Exception ex){Status("error",ex.Message);}
            });
            On("Number", delegate { if(selected!=null && selected.Number!="—") try {Clipboard.SetText(selected.Number);}catch(Exception ex){Status("error",ex.Message);} });
            On("Copy", delegate { if (selected != null) try { Clipboard.SetText(selected.id); } catch (Exception ex) { Status("error", ex.Message); } });
            On("Remove", async delegate { if (selected != null) await Toggle(selected, true); });
            On("Up", async delegate { await Nudge(-1); });
            On("Down", async delegate { await Nudge(1); });
            On("Sort", delegate { ResetSort(); });
            RowActions.Bind(grid,UI<Button>("Card"),UI<Button>("Up"),UI<Button>("Down"),UI<Button>("Number"),UI<Button>("Copy"),UI<Button>("Picture"),UI<Button>("Verify"),UI<Button>("Remove"));
            grid.SelectionChanged += delegate { Details(); };
            UI<ComboBox>("MergedRecord").SelectionChanged += delegate { DrawMerged(); };
            grid.AddHandler(ToggleButton.CheckedEvent, new RoutedEventHandler(CheckChanged));
            grid.AddHandler(ToggleButton.UncheckedEvent, new RoutedEventHandler(CheckChanged));
            grid.PreviewMouseLeftButtonDown += delegate(object sender, MouseButtonEventArgs e) {
                origin = e.GetPosition(grid);
                var item = ItemsControl.ContainerFromElement(grid, e.OriginalSource as DependencyObject) as DataGridRow;
                drag = item == null ? null : item.Item as Row;
            };
            grid.PreviewMouseLeftButtonUp += delegate { drag = null; };
            grid.MouseMove += delegate(object sender, MouseEventArgs e) {
                if (busy || drag == null || !drag.active || e.LeftButton != MouseButtonState.Pressed ||
                    Math.Abs(e.GetPosition(grid).Y - origin.Y) <= SystemParameters.MinimumVerticalDragDistance) return;
                var row = drag; drag = null;
                DragDrop.DoDragDrop(grid, new DataObject(typeof(Row), row), DragDropEffects.Move);
            };
            grid.Drop += async delegate(object sender, DragEventArgs e) {
                var item = ItemsControl.ContainerFromElement(grid, e.OriginalSource as DependencyObject) as DataGridRow;
                if (item != null && e.Data.GetDataPresent(typeof(Row))) {
                    e.Handled = true;
                    await Move((Row)e.Data.GetData(typeof(Row)), item.Item as Row);
                }
            };
            profiles.SelectionChanged += async delegate {
                var name = profiles.SelectedItem as string;
                if (!busy && name != null && data != null && data.profile != name) await Load("select", name);
            };
            target.SelectionChanged += async delegate { if (!busy && host.IsVisible) await Load("list"); };
            source.SelectionChanged += delegate { if (!busy) Modules(); };
            filter.SelectionChanged += delegate { if (!busy) Filter(); };
            search.TextChanged += delegate { if (!busy) Filter(); };
            UI<TabControl>("Tabs").SelectionChanged += delegate(object sender, SelectionChangedEventArgs e) {
                if (e.OriginalSource != sender) return;
                int tab = ((TabControl)sender).SelectedIndex;
                filter.IsEnabled = tab == 0;
                search.IsEnabled = tab < 2;
            };
            window.PreviewKeyDown += delegate(object sender, KeyEventArgs e) {
                if (!host.IsVisible || target.IsDropDownOpen || profiles.IsDropDownOpen || UI<ComboBox>("Labels").IsDropDownOpen || filter.IsDropDownOpen || source.IsDropDownOpen || UI<ComboBox>("MergedRecord").IsDropDownOpen) return;
                if (e.Key == Key.Escape || (e.SystemKey == Key.Left && Keyboard.Modifiers == ModifierKeys.Alt)) {
                    e.Handled = true; Close();
                }
                if (Hotkeys.Is(e,"search") && search.IsEnabled) {
                    e.Handled = true; search.Focus(); search.SelectAll();
                }
            };
            window.Closing += delegate(object sender, System.ComponentModel.CancelEventArgs e) { if (busy) e.Cancel = true; };
        }

        private void Close() {
            if (busy) return;
            host.Visibility = Visibility.Collapsed; body.Visibility = Visibility.Visible;
            ((Button)window.FindName("OpenMods")).Focus();
        }
        private async void Library(object sender, RoutedEventArgs e) {
            if (busy) return;
            new ModLibrary(window, paths.Cli, store, paths.Preferences.Get("Export"), paths.SharedStand,
                sender == UI<Button>("Actions")).Show();
            await Load("list");
        }
        private void Column(DataGrid table, string key, string property, double width, double min, string sort = null) {
            table.Columns.Add(new DataGridTextColumn {
                Header = key == null ? "ID" : L(key), Binding = new Binding(property), SortMemberPath = sort ?? property,
                ElementStyle = (Style)page.FindResource("Cell"), MinWidth = min,
                Width = width < 0 ? new DataGridLength(-width,DataGridLengthUnitType.Star) : new DataGridLength(width)
            });
        }
        private void Columns() {
            while (grid.Columns.Count > 1) grid.Columns.RemoveAt(1);
            grid.Columns[0].Header = "✓";
            Column(grid, "ModsIndex", "Rank", 74, 58);
            grid.Columns[1].Header = new TextBlock { Text = L("ModsIndex"), ToolTip = L("ModsHeader") + " · " + L("ModsDrag") };
            grid.Columns.Add(new DataGridTemplateColumn{Width=46,CanUserSort=false,CellTemplate=(DataTemplate)page.FindResource("ModThumbnail")});
            Column(grid, "ModsName", "Title", -1.15, 135);
            Column(grid, "LibraryId", "Number", 108, 94);
            Column(grid, "LibraryVersion", "version", 89, 78);
            Column(grid, "ModsSize", "Size", 110, 82, "bytes");
            Column(grid, "ModTrust", "ProfileTrustLabel", 149, 115);
            Column(grid, "ModsState", "StateLabel", -1, 120);
            plugins.Columns.Clear();
            Column(plugins, "ModsIndex", "Rank", 80, 60);
            Column(plugins, "ModsModule", "Name", -1.3, 190);
            Column(plugins, "ModsOwner", "owner", -1, 145);
            Column(plugins, "ModsState", "State", 150, 100);
            var stats = UI<DataGrid>("MergedRows");
            stats.Columns.Clear();
            Column(stats, "ModsMergeStat", "Stat", -1, 180);
            Column(stats, "NativeMaterialValue", "Original", 120, 90);
            Column(stats, "LibraryIn", "Effective", 150, 100);
            Column(stats, "ModsMergeFrom", "Owner", -1.4, 215);
        }
        private void Status(string code, string text) {
            var status = UI<TextBlock>("Status");
            status.Text = text; status.ToolTip = text;
            status.Foreground = (Brush)page.FindResource(code == "error" ? "ErrorInk" : "Muted");
            AutomationProperties.SetItemStatus(status, code);
        }
        private async Task Load(string action, string name = null, params string[] args) {
            if (busy) return;
            busy = true;
            target.IsDropDownOpen = profiles.IsDropDownOpen = false;
            page.IsEnabled = false;
            Status("busy", L("LibraryWorking"));
            string id = selected == null ? null : selected.sha256;
            try {
                if (action != "list")
                    await ModLibrary.Request<LibraryResult>(paths.Cli, store, action, name ?? data.profile, args);
                var extra = String.IsNullOrEmpty(folder) ? new string[0] : new[] {"--target",folder};
                data = await ModLibrary.Request<Snapshot>(paths.Cli, store, "list", null, extra);
                profiles.ItemsSource = data.profiles; profiles.SelectedItem = data.profile;
                target.ToolTip = folder;
                if (String.IsNullOrEmpty(folder)) data.error = L("ModsNoTarget");
                ModEntry.Identify(store,data.packages);
                ModEntry.Pictures(store,data.packages);
                foreach (var row in data.packages) {
                    row.Title = Title(row.id);
                    row.card=ReadCard(store,row.id);
                    row.CardAuthor=row.card.author;
                    row.Rank = row.active ? Array.IndexOf(data.order, row.id).ToString("D2") : "—";
                    row.StateLabel = row.state == "absent" ? L("ModsMissing") : L("Mods" + Char.ToUpperInvariant(row.state[0]) + row.state.Substring(1));
                    row.Membership = L(row.active ? "LibraryIn" : row.disabled ? "ModsDisabled" : "LibraryOut");
                }
                UI<TextBlock>("Count").Text = L("ModsCount", data.order.Length, data.packages.Length);
                session = null;
                RefreshLabels();Filter(id); Preview(); FieldConflicts(); RefreshMerged(); DrawGraph(); ShowLooks();
                if (action == "move") ResetSort();
                if (data.error.Length > 0) Status("error", data.error);
                else if (data.unresolved != 0) Status(action, L("ModsFieldPending", data.unresolved));
                else if (action == "resolve-field") Status(action, L("ModsFieldSaved"));
                else Status(action, action == "verify" ? L("LibraryVerified", data.order.Length) :
                    L(action == "list" || action == "select" ? "ModsReady" : "ModsSaved"));
            } catch (Exception ex) {
                if (action == "list") {
                    data = null; grid.ItemsSource = null; plugins.ItemsSource = null;
                    UI<TreeView>("Preview").Items.Clear();
                    UI<StackPanel>("FieldRows").Children.Clear();
                    UI<StackPanel>("LooksRows").Children.Clear();
                    UI<TabItem>("LooksTab").Visibility=Visibility.Collapsed;
                    UI<Canvas>("Graph").Children.Clear();
                    UI<TextBlock>("FieldsInfo").Text = "";
                    RefreshMerged();
                    UI<TextBlock>("Count").Text = "";
                    UI<TextBlock>("PlanInfo").Text = "";
                    UI<TextBlock>("Impact").Text = "";
                    UI<Button>("Review").IsEnabled=UI<Button>("Issues").IsEnabled=false;
                    UI<Button>("Actions").IsEnabled = false;
                } else if (data != null) profiles.SelectedItem = data.profile;
                Status("error", ex.GetBaseException().Message);
            } finally { busy = false; page.IsEnabled = true; }
        }
        private void Filter(string keep = null) {
            if (data == null) return;
            if (keep == null && selected != null) keep = selected.sha256;
            var query = search.Text.Trim();
            var items = data.packages.Where(r => (r.Number + " " + r.id + " " + r.Title+" "+r.SignerName+" "+r.TrustLabel+" "+r.card.Search).IndexOf(query, StringComparison.OrdinalIgnoreCase) >= 0);
            var labels=UI<ComboBox>("Labels");
            if(labels.SelectedIndex>0)items=items.Where(r=>r.card.Labels.Contains((string)labels.SelectedItem,StringComparer.OrdinalIgnoreCase));
            switch (filter.SelectedIndex) {
                case 1: items = items.Where(r => r.active); break;
                case 2: items = items.Where(r => r.disabled); break;
                case 3: items = items.Where(r => r.state == "installed"); break;
                case 4: items = items.Where(r => !r.active && !r.disabled); break;
            }
            var ordered = items.OrderBy(r => r.active ? Array.IndexOf(data.order, r.id) : r.disabled ? Int32.MaxValue-1 : Int32.MaxValue)
                .ThenBy(r => r.id).ThenBy(r => r.version).ToArray();
            grid.ItemsSource = ordered;
            grid.SelectedItem = ordered.FirstOrDefault(r => r.sha256 == keep) ?? ordered.FirstOrDefault();
            UI<TextBlock>("Empty").Text = ordered.Length != 0 ? "" : L(data.packages.Length == 0 ? "LibraryEmpty" : "RoomEmpty");
            UI<Button>("Verify").IsEnabled = data.order.Length > 0;
            Details(); Modules();
        }
        private void ResetSort() {
            grid.Items.SortDescriptions.Clear();
            foreach (var column in grid.Columns) column.SortDirection = null;
            if (selected != null) grid.ScrollIntoView(selected);
        }
        private IEnumerable<Row> Dependents(Row row) {
            return data.packages.Where(p => p.dependencies.Any(d => d.id == row.id));
        }
        private void Details() {
            var row = selected;
            var details = UI<Grid>("Details");
            details.Visibility = row == null ? Visibility.Hidden : Visibility.Visible;
            int n = row == null || !row.active ? -1 : Array.IndexOf(data.order,row.id);
            UI<Button>("Up").IsEnabled = n > 0;
            UI<Button>("Down").IsEnabled = n >= 0 && n+1 < data.order.Length;
            UI<Button>("Card").IsEnabled=row!=null;
            UI<Button>("Options").IsEnabled=row!=null && (row.active || row.disabled) && row.paths!=null &&
                row.paths.Contains("BepInEx/plugins/StudioSettings/"+row.id+".svssettings.json");
            UI<Button>("Remove").IsEnabled = row != null && (row.active || row.disabled);
            if (row == null) return;
            var versions=UI<ComboBox>("Versions");
            versions.ItemsSource=data.packages.Where(p=>p.id==row.id).OrderByDescending(p=>p.active).ThenBy(p=>p.version).ToArray();
            versions.SelectedItem=row;
            VersionHint();
            UI<TextBlock>("Title").Text = row.Title;
            UI<TextBlock>("Signature").Text=row.SignatureDetails;
            UI<TextBlock>("Title").ToolTip=row.card.description;
            UI<TextBlock>("Info").Text = row.id + "  ·  " + row.version + "\n" + row.Membership + "\n" +
                L("ModsUnique") + "  ·  " + ModDisplay.Size(row.unique_bytes);
            var conflicts = row.conflicts.Select(d => d.ToString()).Concat(data.packages
                .Where(r => r.active && r.conflicts.Any(c => c.id == row.id)).Select(r => r.id)).ToList();
            if (data.conflict.Length > 0 && (data.conflict.Contains(row.id) || row.paths.Any(p => data.conflict.Contains(p))))
                conflicts.Add(data.conflict);
            UI<TextBlock>("Relations").Text = L("ModsDeps") + "\n" +
                String.Join("\n",row.dependencies.Select(d => d.ToString()).DefaultIfEmpty("—")) +
                "\n\n" + L("ModsUsers") + "\n" + String.Join(", ", Dependents(row).Select(r => r.Title).Distinct().DefaultIfEmpty("—")) +
                "\n\n" + L("ModsConflicts") + "  ·  " + String.Join(", ",conflicts.DefaultIfEmpty("—"));
            UI<ListBox>("Files").ItemsSource = row.paths;
        }
        private void VersionHint() {
            var choice=UI<ComboBox>("Versions").SelectedItem as Row;
            var button=UI<Button>("UseVersion");
            button.Content=M("В профиль","Use version");
            button.IsEnabled=choice!=null && !choice.active;
            UI<TextBlock>("VersionHint").Text=choice==null?"":choice.Membership+"  ·  "+choice.TrustLabel;
            button.ToolTip=choice==null?null:choice.SignatureDetails;
        }
        private async void CheckChanged(object sender, RoutedEventArgs e) {
            var box = e.OriginalSource as CheckBox;
            if (box == null || busy || !box.IsLoaded) return;
            var row = box.DataContext as Row;
            if (row == null || row.active == box.IsChecked) return;
            grid.SelectedItem = row;
            box.SetCurrentValue(ToggleButton.IsCheckedProperty, (bool?)row.active);
            // Complete the checkbox's routed event before opening a modal publisher review.
            var snapshot=data;
            await System.Windows.Threading.Dispatcher.Yield(System.Windows.Threading.DispatcherPriority.Background);
            if (!busy && host.IsVisible && snapshot==data) await Toggle(row, false);
        }
        private async Task Toggle(Row row, bool remove) {
            if(remove || row.active){
                string action=remove?"remove":"disable", profile=data.profile;
                var args=ReviewRemoval(window,paths.Cli,store,profile,action,row.sha256);
                if(args!=null)await Load(action,profile,args);
                return;
            }
            var targetProfile=data.profile;
            string[] reviewed=null;
            page.IsEnabled=false;busy=true;
            try{
                reviewed=await ModDependencies.Add(window,paths.Cli,store,targetProfile,row.sha256,data.packages);
                if(reviewed==null)Status("cancel",M("Профиль не изменён.","Profile unchanged."));
            }catch(Exception ex){Status("error",ex.GetBaseException().Message);}
            finally{busy=false;page.IsEnabled=true;}
            if(reviewed!=null)await Load("add",targetProfile,reviewed);
        }
        private async Task Nudge(int offset) {
            if (selected == null || !selected.active) return;
            var index = Array.IndexOf(data.order, selected.id) + offset;
            if (index >= 0 && index < data.order.Length)
                await Move(selected, data.packages.Single(r => r.active && r.id == data.order[index]));
        }
        private async Task Move(Row row, Row other) {
            if (row == null || other == null || !other.active || !row.active || row == other || busy) return;
            var order = data.order.ToList();
            int destination = order.IndexOf(other.id);
            order.Remove(row.id);
            order.Insert(destination,row.id);
            foreach (var r in data.packages.Where(p => p.active)) {
                foreach (var dep in r.dependencies) {
                    if (order.IndexOf(dep.id) > order.IndexOf(r.id)) {
                        Status("error",L("ModsBad",Title(dep.id),String.Join(" → ",data.order.Select(Title))));
                        return;
                    }
                }
            }
            grid.SelectedItem = row;
            await Load("move", null, row.sha256, other.sha256);
        }
        private void Modules() {
            if (data == null) return;
            var info = UI<TextBlock>("PluginInfo");
            var list = new List<Module>();
            plugins.Columns[1].Header = L(source.SelectedIndex == 1 ? "ModsLoadEvent" : "ModsModule");
            plugins.Columns[3].Header = L(source.SelectedIndex == 1 ? "Source" : "ModsState");
            if (source.SelectedIndex == 1) {
                if (session == null) ReadLog();
                list = session;
                info.Text = sessionInfo;
            } else {
                foreach (var file in data.modules.OrderBy(f => {
                    int index = Array.IndexOf(data.order, f.owner);
                    return index < 0 ? Int32.MaxValue : index;
                })) {
                    int n = Array.IndexOf(data.order,file.owner);
                    list.Add(new Module { Rank=n < 0 ? "—" : n.ToString("D2"), Name=Path.GetFileName(file.path),
                        path=file.path, owner=file.owner ?? L("ModsManual"),
                        State=L(file.path.EndsWith(".disabled",StringComparison.OrdinalIgnoreCase) ? "ModsDisabled" : "ModsInstalled") });
                }
                info.Text = L("ModsDiskTip") + "\n" + folder;
            }
            plugins.ItemsSource = list.Where(m => (m.Name + " " + m.owner + " " + Title(m.owner)).IndexOf(search.Text.Trim(),StringComparison.OrdinalIgnoreCase) >= 0).ToArray();
        }
        private void ReadLog() {
            session = new List<Module>();
            // BepInEx prints a display name and version, not an archive ID.
            var names = new Dictionary<string,string> {
                { "local.svs.extender", "SVS Extender" }, { "local.svs.heroes", "SVS Hero Adapter" },
                { "local.svs.studio.lua", "Planeptune Lua" }
            };
            try {
                string log = Path.Combine(folder,"BepInEx","LogOutput.log");
                using (var stream = new FileStream(log,FileMode.Open,FileAccess.Read,FileShare.ReadWrite | FileShare.Delete))
                using (var reader = new StreamReader(stream)) {
                    string line;
                    while ((line = reader.ReadLine()) != null) {
                        if (!line.StartsWith("[") || !line.Contains("BepInEx] Loading [")) continue;
                        var value = line.Substring(line.IndexOf("Loading [",StringComparison.Ordinal) + 9).TrimEnd(']');
                        var match = data.packages.FirstOrDefault(r => names.ContainsKey(r.id) &&
                            names[r.id] + " " + r.version == value && (r.state == "installed" || r.state == "disabled") &&
                            data.modules.Any(m => m.owner == r.id));
                        session.Add(new Module { Rank=session.Count.ToString("D2"), Name=value,
                            owner=match == null ? L("ModsManual") : match.id, State="BepInEx" });
                    }
                }
                sessionInfo = session.Count > 0 ? L("ModsLogTip") + "\n" + File.GetLastWriteTime(log).ToString("g") + "  ·  " + log : L("ModsLogEmpty");
            } catch (Exception ex) { sessionInfo = L("ModsLogEmpty") + " " + ex.Message; }
        }
        private void RefreshMerged() {
            var picker = UI<ComboBox>("MergedRecord");
            var keep = picker.SelectedValue;
            picker.ItemsSource = data == null ? null : data.merged_records;
            picker.Visibility = picker.Items.Count == 0 ? Visibility.Collapsed : Visibility.Visible;
            picker.SelectedValue = keep;
            if (picker.SelectedIndex < 0 && picker.Items.Count > 0) picker.SelectedIndex = 0;
            DrawMerged();
        }
        private static string FieldTitle(string key,string fallback){
            string[] keys={"money_buy_","money_sell_","stock_max_","skill_power_","break_power_","hit_count_","cost_"};
            int i=Array.IndexOf(keys,key);
            return i<0?fallback:(EditorText.English?new[]{"Buy price","Sell price","Stock limit","Skill power","Break power","Hit count","AP cost"}:
                new[]{"Цена покупки","Цена продажи","Лимит запаса","Сила навыка","Пробитие","Число попаданий","Стоимость AP"})[i];
        }
        private void DrawMerged() {
            var row = UI<ComboBox>("MergedRecord").SelectedItem as MergedRecord;
            var stats = UI<DataGrid>("MergedRows");
            var summary = UI<TextBlock>("MergedSummary");
            stats.Visibility = row == null ? Visibility.Collapsed : Visibility.Visible;
            if (row == null || data == null) {
                stats.ItemsSource = null;
                summary.Text = L("ModsMergeEmpty");
                return;
            }
            string[] names = L("ModsMergeLabels").Split('|');
            string[] order = { "str", "hp", "vit", "int", "men", "agi", "tec", "spd", "luk", "ap_base", "ap_max" };
            var labels = order.Select((name,i) => new { name, i }).ToDictionary(x => "param_." + x.name + "_", x => x.i);
            var edits = data.fields.Where(f => f.key.StartsWith(row.Key + "/", StringComparison.Ordinal))
                                   .ToDictionary(f => f.field);
            var rows = new List<StatRow>();
            foreach (var pair in row.original.OrderBy(p => labels.ContainsKey(p.Key) ? labels[p.Key] : Int32.MaxValue)) {
                var key = pair.Key;
                var result = row.effective[key];
                string path;
                var source = row.sources.TryGetValue(key, out path) ? edits[key].offers.First(o => o.path == path) : null;
                rows.Add(new StatRow {
                    Key = row.Key + "/" + key, Detail = key + (source == null ? "" : Environment.NewLine + path),
                    Stat = labels.ContainsKey(key) ? names[labels[key]] : FieldTitle(key,key), Original = pair.Value, Effective = result,
                    Owner = source != null ? Title(source.owner) + "  ·  " + source.version :
                            result.HasValue ? "—" : L("ModsMergePending")
                });
            }
            stats.ItemsSource = rows.OrderByDescending(r => r.Changed).ToArray();
            int pending = rows.Count(r => !r.Effective.HasValue);
            int unchanged = rows.Count(r => !r.Changed);
            int mods = edits.Values.SelectMany(f => f.offers).Select(o => o.owner).Distinct().Count();
            summary.Text = L("ModsMergeSummary", mods, rows.Count - pending - unchanged, rows.Count, unchanged)
                         + (pending == 0 ? "" : "    ·    " + L("ModsFieldPending", pending));
        }
        public sealed class LookSlot {
            public int hero {get;set;}
            public string token {get;set;}
            public string selected {get;set;}
            public LookOffer[] offers {get;set;}
        }
        public sealed class LookOffer {
            public string ru {get;set;}
            public string en {get;set;}
            public string version {get;set;}
            public string sha {get;set;}
            public string owner {get;set;}
            public string id {get;set;}
        }
        private void ShowLooks(){
            var tab=UI<TabItem>("LooksTab");
            var panel=UI<StackPanel>("LooksRows");
            panel.Children.Clear();
            tab.Header=M("Облики HDD","HDD looks");
            if(data.looks==null || data.looks.Length==0){
                if(tab.IsSelected)UI<TabControl>("Tabs").SelectedIndex=0;
                tab.Visibility=Visibility.Collapsed;return;
            }
            tab.Visibility=Visibility.Visible;
            panel.Children.Add(new TextBlock{Text=M("Выбор сохранится в профиле. После обновления пакета выберите облик заново.",
                "Selections belong to the profile. Choose the look again after updating its package."),TextWrapping=TextWrapping.Wrap,Margin=new Thickness(0,5,0,10)});
            string[] names=EditorText.English?new[]{"","Neptune","Noire","Blanc","Vert","Nepgear","Uni","Rom","Ram"}:
                new[]{"","Нептун","Ноар","Блан","Верт","Непгир","Юни","Ром","Рам"};
            foreach(var slot in data.looks){
                var heading=(slot.hero>=1 && slot.hero<names.Length?names[slot.hero]:"HDD")+"  #"+slot.hero;
                panel.Children.Add(new TextBlock{Text=heading,FontSize=17,FontWeight=FontWeights.SemiBold,Margin=new Thickness(0,7,0,5)});
                var row=new WrapPanel();
                panel.Children.Add(row);
                foreach(var option in new LookOffer[]{null}.Concat(slot.offers)){
                    var selected=option==null?slot.selected==null:option.sha==slot.selected;
                    string name=option==null?M("Штатный вид","Original"):(EditorText.English?option.en:option.ru)+"  ·  "+option.version;
                    var pick=new Button{Content=new TextBlock{Text=(selected?"✓  ":"")+name,TextWrapping=TextWrapping.Wrap},
                        Margin=new Thickness(0,0,8,7),MaxWidth=340,IsEnabled=!selected,
                        ToolTip=option==null?heading:option.owner+"\n"+option.id+"\nSHA-256 · "+option.sha};
                    AutomationProperties.SetAutomationId(pick,"Look."+slot.hero+"."+(option==null?"reset":option.id));
                    if(selected)pick.Style=(Style)page.FindResource("Primary");
                    pick.Click+=async delegate{await Load("resolve-field",data.profile,slot.token,option==null?"reset":option.sha);};
                    row.Children.Add(pick);
                }
            }
        }
        private void FieldConflicts() {
            var panel = UI<StackPanel>("FieldRows");
            panel.Children.Clear();
            var conflicts = data.Issues;
            UI<TabItem>("FieldsTab").Header = L("ModsConflicts") + (data.unresolved == 0 ? "" : " (" + data.unresolved + ")");
            UI<TextBlock>("FieldsInfo").Text = conflicts.Length == 0 ? L("ModsFieldNone") : L("ModsFieldHelp");
            foreach (var f in conflicts) {
                var box = new StackPanel { Margin = new Thickness(12,9,12,12) };
                panel.Children.Add(new Border { Tag=f.key,Background = (Brush)page.FindResource("MenuPaper"), BorderThickness = new Thickness(1),
                    BorderBrush = (Brush)page.FindResource("Line"), Margin = new Thickness(0,0,6,9), Child = box });
                bool file=f.FileConflict;
                var stat = file?"SHA-256":f.field.Substring(f.field.LastIndexOf('.')+1).TrimEnd('_').ToUpperInvariant();
                box.Children.Add(new TextBlock { Text = file?M("Файл целиком","Whole file")+"   ·   "+System.IO.Path.GetFileName(f.offers[0].path):
                    (EditorText.English ? f.en : f.ru) + "  #" + f.record + "   ·   " + FieldTitle(f.field,stat),
                    FontWeight = FontWeights.SemiBold, FontSize = 18, TextWrapping = TextWrapping.Wrap });
                box.Children.Add(new TextBlock { Text = file?f.offers[0].path+"    ·    "+M("Выберите один файл. Содержимое не объединяется.","Choose one file. Contents cannot be merged."):
                    f.key + "    ·    " + L("ModsFieldBase", f.original),
                    Foreground = (Brush)page.FindResource("Muted"), TextWrapping = TextWrapping.Wrap, Margin = new Thickness(0,3,0,8) });
                var choices = new WrapPanel();
                box.Children.Add(choices);
                foreach (var offer in f.offers) {
                    bool chosen = f.selected == offer.sha;
                    var pick = new Button { Content = new TextBlock { Text = (chosen ? "✓  " : "") + stat + "  " + offer.ShortValue +
                        (file?"   ·   "+ModDisplay.Size(offer.size)+"\n":"     ") + Title(offer.owner) + "  ·  " + offer.version, TextWrapping = TextWrapping.Wrap },
                        MaxWidth = 340, Margin=new Thickness(0,0,6,4),
                        ToolTip = offer.owner + "\n" + offer.path+(file?"\nSHA-256  "+offer.file_hash:""), IsEnabled = !chosen };
                    AutomationProperties.SetAutomationId(pick, "Field." + f.key + "." + offer.owner);
                    if (chosen) pick.Style = (Style)page.FindResource("Primary");
                    pick.Click += async delegate { await Load("resolve-field", data.profile, f.token, offer.sha); };
                    choices.Children.Add(pick);
                }
                var summary = new TextBlock { Text = f.selected==null?L("ModsFieldMissing"):
                    file?L("ModsFieldResult",Title(f.offers.First(o=>o.sha==f.selected).owner)):L("ModsFieldResult", f.effective.Value),
                    Margin = new Thickness(0,8,12,5), FontWeight = FontWeights.SemiBold };
                AutomationProperties.SetAutomationId(summary, "Effective." + f.key);
                var footer = new WrapPanel { Margin = new Thickness(0,5,0,0) };
                box.Children.Add(footer);
                footer.Children.Add(summary);
                if (f.selected!=null) {
                    var reset = new Button { Content = L("ModsFieldReset") };
                    AutomationProperties.SetAutomationId(reset, "Reset." + f.key);
                    reset.Click += async delegate { await Load("resolve-field", data.profile, f.token, "reset"); };
                    footer.Children.Add(reset);
                }
            }
        }
        private void Preview() {
            var tree = UI<TreeView>("Preview");
            tree.Items.Clear();
            bool blocked=data.unresolved!=0 || !String.IsNullOrEmpty(data.error) || !String.IsNullOrEmpty(data.conflict);
            UI<Button>("Review").Content=L("ModsPlan")+" · "+data.order.Length;
            UI<Button>("Review").IsEnabled=true;
            UI<Button>("Issues").Content=L("ModsConflicts")+" · "+data.unresolved;
            UI<Button>("Issues").IsEnabled=true;
            UI<Button>("Actions").IsEnabled = !blocked && data.preview!=null && data.order.Length>0 && target.SelectedIndex == 0 && !String.IsNullOrEmpty(folder);
            var active=data.packages.Where(p=>p.active).ToDictionary(p=>p.id);
            var impact=UI<TextBlock>("Impact");
            impact.Text=data.profile+"   ·   "+M("Активно","Enabled")+" "+active.Count+"   ·   "+
                M("Без подписи","Unsigned")+" "+active.Values.Count(p=>p.signature==null);
            if(data.preview!=null){
                var files=data.preview.steps.SelectMany(step=>step.files).ToArray();
                impact.Text+="   ·   "+L("ModsNewFiles")+" "+files.Count(f=>f.action=="create")+"   ·   "+L("ModsExisting")+" "+files.Count(f=>f.action=="present");
            }
            if(blocked) impact.Text+="\n"+(data.unresolved!=0?L("ModsFieldPending",data.unresolved):!String.IsNullOrEmpty(data.conflict)?data.conflict:data.error);
            impact.SetResourceReference(TextBlock.ForegroundProperty,blocked?"ErrorInk":"Ink");
            impact.ToolTip=folder;
            var info = UI<TextBlock>("PlanInfo");
            info.Text = target.SelectedIndex == 0 ? L("ModsPlanTip") : L("ModsReadOnly");
            if (data.preview == null) {
                info.Text += "\n" + (data.error.Length > 0 ? data.error : data.conflict.Length > 0 ? data.conflict : L("ModsPlanEmpty"));
                return;
            }
            foreach (var step in data.preview.steps) {
                Row package;
                active.TryGetValue(step.id,out package);
                string origin=package==null?"":"   ·   "+package.version+"   ·   "+package.TrustLabel+"\n"+
                    EditorText.T("Автор в карточке")+" · "+(String.IsNullOrWhiteSpace(package.CardAuthor)?"—":package.CardAuthor)+"   ·   "+EditorText.T("Подписал")+" · "+package.SignerName;
                var item = new TreeViewItem {
                    ToolTip=package==null?null:package.SignatureDetails,
                    Header = tree.Items.Count.ToString("D2") + "   " + Title(step.id) + "   ·   " + step.id + origin +
                        "     " + L("ModsNewFiles") + "  " + step.files.Count(f => f.action == "create") +
                        "     " + L("ModsExisting") + "  " + step.files.Count(f => f.action == "present"),
                    Padding = new Thickness(6,7,6,7)
                };
                foreach (var f in step.files) item.Items.Add((f.action == "create" ? "+   " : "✓   ") + f.path);
                tree.Items.Add(item);
            }
        }
    }
}

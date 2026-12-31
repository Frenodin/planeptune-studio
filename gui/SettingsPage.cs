using System;
using System.Collections.Generic;
using System.Globalization;
using System.IO;
using System.Linq;
using System.Reflection;
using System.Threading.Tasks;
using System.Web.Script.Serialization;
using System.Windows;
using System.Windows.Automation;
using System.Windows.Controls;
using System.Windows.Input;
using System.Windows.Markup;
using System.Windows.Media;

namespace Svs.ModManager
{
    internal sealed class ManagerPreferences
    {
        private readonly Dictionary<string,string> defaults = new Dictionary<string,string>();
        private readonly Dictionary<string,string> arguments;
        private Dictionary<string,string> saved = new Dictionary<string,string>();
        private readonly string file = Path.Combine(Path.GetDirectoryName(EditorText.Preference), "manager-settings.json");
        private string original;
        public bool ReadError { get; private set; }

        public ManagerPreferences(Dictionary<string,string> options, string workspace, string game, bool portable)
        {
            arguments = options;
            defaults["Game"] = game;
            defaults["Media"] = DetectMedia();
            if (workspace != null) SetWorkspace(workspace, portable);
            Read();
            Hotkeys.Load(this);
            if (!ReadError && saved.ContainsKey("language")) EditorText.SetLanguage(saved["language"] == "en");
        }

        // Use one complete local pair. A partial installation must never mix
        // an encoder from one release with a probe from another.
        internal static string DetectMedia()
        {
            string bundled = Path.Combine(AppDomain.CurrentDomain.BaseDirectory,"EditorRuntime","Media");
            foreach (string entry in new[]{bundled}.Concat((Environment.GetEnvironmentVariable("PATH") ?? "").Split(';'))) {
                string dir = entry.Trim().Trim('"');
                if (!LocalFolder(dir)) continue;
                try {
                    dir = Path.GetFullPath(dir);
                    if (File.Exists(Path.Combine(dir,"ffmpeg.exe")) && File.Exists(Path.Combine(dir,"ffprobe.exe")))
                        return dir;
                }
                catch (IOException) { }
                catch (ArgumentException) { }
                catch (NotSupportedException) { }
            }
            return null;
        }

        internal static bool LocalFolder(string path)
        {
            return path.Length>=3 && Char.IsLetter(path[0]) && path[1]==':' && (path[2]=='\\' || path[2]=='/');
        }

        public void Read()
        {
            ReadError = false;
            saved = new Dictionary<string,string>();
            try {
                original = File.Exists(file) ? File.ReadAllText(file) : null;
                if (original == null) return;
                var values = new JavaScriptSerializer().Deserialize<Dictionary<string,string>>(original);
                if (values == null || values["format"] != "1" || !new[] {"en","ru"}.Contains(values["language"]))
                    throw new InvalidDataException();
                saved = values;
            }
            catch (Exception) { ReadError = true; }
        }

        public void EnsureWorkspace(string root)
        {
            // Developer builds may only discover the tools folder when the editor opens.
            if (!defaults.ContainsKey("Projects")) SetWorkspace(root);
        }

        private void SetWorkspace(string root, bool portable = false)
        {
            foreach (var item in portable ? WorkspacePaths(root) : LegacyWorkspacePaths(root)) defaults[item.Key] = item.Value;
        }

        // Installed copies share UserData between versions. A standalone ZIP
        // keeps UserData next to its executable. Never move an old workspace.
        internal static string DataRoot(string root)
        {
            return File.Exists(Path.Combine(root,"Planeptune.portable")) ? Path.Combine(root,"UserData") : root;
        }

        internal static Dictionary<string,string> WorkspacePaths(string root)
        {
            var paths = LegacyWorkspacePaths(root);
            string workspace = Path.Combine(DataRoot(root), "Workspace");
            foreach (string key in paths.Keys.ToArray()) {
                string folder = Path.Combine(workspace, key);
                if (key == "Stand" || key == "Shared") folder = Path.Combine(folder, "client");
                if (Directory.Exists(folder) || !Directory.Exists(paths[key])) paths[key] = folder;
            }
            return paths;
        }

        private static Dictionary<string,string> LegacyWorkspacePaths(string root)
        {
            var defaults = new Dictionary<string,string>();
            string experiments = Path.Combine(root, "Эксперименты", "11797782");
            defaults["Stand"] = Path.Combine(experiments, "client");
            defaults["Profiles"] = Path.Combine(experiments, "Порядок загрузки Двух сигналов", "profiles");
            defaults["Shared"] = Path.Combine(experiments, "Редактор Нептун", "client");
            defaults["Library"] = Path.Combine(root, "Библиотека модов", "11797782");
            defaults["Projects"] = Path.Combine(experiments, "Редактор Нептун", "Проекты");
            defaults["Export"] = Path.Combine(root, "Экспорт модов");
            return defaults;
        }

        private static readonly string[] installedKeys = {"Projects","Library","Export","Shared"};
        private static string DescribeFolder(string dir)
        {
            if (!Directory.Exists(dir)) return EditorText.English ? "Empty" : "Пусто";
            var entries = Directory.EnumerateFileSystemEntries(dir).Take(5).Select(Path.GetFileName);
            string marker = Path.Combine(dir,"Studio","active.txt");
            string library = Path.Combine(dir,"library.json");
            var info = String.Join(", ", entries);
            if (File.Exists(marker) && new FileInfo(marker).Length <= 64)
                info += " · ID " + File.ReadAllText(marker).Trim();
            if (File.Exists(library)) {
                using (var stream = File.OpenRead(library))
                using (var hash = System.Security.Cryptography.SHA256.Create())
                    info += " · SHA256 " + BitConverter.ToString(hash.ComputeHash(stream),0,8).Replace("-","");
            }
            return info.Length == 0 ? (EditorText.English ? "Empty" : "Пусто") : info;
        }

        // Old releases reset their defaults when opening the editor. Persist the resolved
        // installed paths for rollback too. Never pin a portable or command-line path.
        internal bool PrepareInstalled(string data, Func<string,MessageBoxResult> choose)
        {
            if (String.IsNullOrEmpty(data) || ReadError || !defaults.ContainsKey("Projects")) return true;
            var parent = Directory.GetParent(Path.GetFullPath(data));
            if (parent == null || !File.Exists(Path.Combine(parent.FullName,"active-version.txt"))) return true;
            var changes = new Dictionary<string,string>();
            bool en = EditorText.English;
            var legacy = LegacyWorkspacePaths(data);
            foreach (var key in installedKeys) {
                if (Argument(key) != null) continue;
                string shared = Default(key);
                if (Custom(key) != null) {
                    // Older installers pinned defaults even for folders never created.
                    if (String.Equals(Custom(key), legacy[key], StringComparison.OrdinalIgnoreCase) &&
                        !Directory.Exists(legacy[key]) && !File.Exists(legacy[key])) changes[key] = shared;
                    continue;
                }
                foreach (string version in Directory.EnumerateDirectories(parent.FullName,"v-*").OrderByDescending(Directory.GetLastWriteTimeUtc)) {
                    if (!System.Text.RegularExpressions.Regex.IsMatch(Path.GetFileName(version),@"^v-[a-f0-9]{16}$") ||
                        !File.Exists(Path.Combine(version,"Planeptune.portable"))) continue;
                    string alternate = WorkspacePaths(version)[key];
                    if (!Directory.Exists(alternate) || !Directory.EnumerateFileSystemEntries(alternate).Any()) continue;
                    var answer = choose((en ? "Data found in a version folder. Use this folder?" :
                        "В папке версии найдены данные. Использовать эту папку?") +
                        "\n\n" + alternate + "\n" + DescribeFolder(alternate) +
                        (en ? "\n\nShared folder\n" : "\n\nОбщая папка\n") + shared + "\n" + DescribeFolder(shared) +
                        (en ? "\n\nYes selects the version folder. No skips it. Cancel exits without saving. Files stay in place." :
                        "\n\n«Да» выбирает папку версии, «Нет» пропускает её. «Отмена» закроет программу без сохранения. Файлы останутся на месте."));
                    if (answer == MessageBoxResult.Cancel) return false;
                    if (answer == MessageBoxResult.Yes) { changes[key] = alternate; break; }
                }
                if (!changes.ContainsKey(key)) changes[key] = shared;
            }
            if (changes.Count > 0) Task.Run(() => Save(en,changes,null)).GetAwaiter().GetResult();
            return true;
        }

        public string Default(string key)
        {
            string path;
            return defaults.TryGetValue(key, out path) ? path : null;
        }

        public string Argument(string key)
        {
            string option = key == "Shared" ? "--stand" : "--" + key.ToLowerInvariant();
            return arguments.ContainsKey(option) ? option : null;
        }

        public string Get(string key)
        {
            string option = Argument(key);
            if (option != null) return arguments[option];
            return saved.ContainsKey(key) ? saved[key] : Default(key);
        }

        public string Custom(string key)
        {
            return saved.ContainsKey(key) ? saved[key] : null;
        }

        private static void Publish(string path, string value)
        {
            string temp = path + "." + Guid.NewGuid().ToString("N") + ".tmp";
            try {
                File.WriteAllText(temp, value);
                if (File.Exists(path)) File.Replace(temp, path, null);
                else File.Move(temp, path);
            }
            finally { File.Delete(temp); }
        }

        private async Task<FileStream> AcquireSettingsLock()
        {
            for (int attempt=0;;attempt++) {
                try { return new FileStream(file + ".lock", FileMode.OpenOrCreate, FileAccess.Write, FileShare.None); }
                catch (IOException ex) {
                    if ((ex.HResult & 65535)!=32 || attempt>=10) throw;
                }
                await Task.Delay(60);
            }
        }

        public async Task Save(bool english, Dictionary<string,string> changes, Action saveProfile)
        {
            var next = new Dictionary<string,string>(saved);
            foreach (var item in changes) {
                if (item.Value == null) next.Remove(item.Key);
                else next[item.Key] = item.Value;
            }
            if (!String.IsNullOrEmpty(Environment.GetEnvironmentVariable("SVS_STUDIO_INSTALL_DATA")))
                foreach (string key in installedKeys)
                    if (Default(key) != null && !next.ContainsKey(key) && Argument(key) == null)
                        next[key] = Default(key);
            next["format"] = "1";
            next["language"] = english ? "en" : "ru";
            var data = new JavaScriptSerializer().Serialize(next);
            Directory.CreateDirectory(Path.GetDirectoryName(file));
            using (var guard = await AcquireSettingsLock()) {
                if ((File.Exists(file) ? File.ReadAllText(file) : null) != original)
                    throw new IOException(EditorText.T("Настройки изменились в другом окне. Откройте вкладку заново."));
                if (saveProfile != null) await Task.Run(saveProfile);
                if (original != data) Publish(file, data);
                original = data;
                saved = next;
                ReadError = false;
                EditorText.SetLanguage(english);
                // Old builds still read the standalone language preference.
                try { Publish(EditorText.Preference, next["language"]); }
                catch (IOException) { }
                catch (UnauthorizedAccessException) { }
            }
        }
    }

    internal sealed partial class SettingsPage
    {
        private sealed class ProfileLimits
        {
            public string profile { get; set; }
            public int @base { get; set; }
            public Dictionary<string,int> values { get; set; }
        }

        private readonly Window window;
        private readonly Locations paths;
        private readonly ManagerPreferences preferences;
        private readonly Action languageChanged;
        private readonly ContentControl host;
        private readonly FrameworkElement body, page;
        private readonly TabControl tabs;
        private readonly ComboBox language, profile;
        private readonly TextBox fps;
        private readonly Dictionary<string,int[]> graphics = new Dictionary<string,int[]> {
            {"GraphicsScale", new[] {0,50,59,67,77,85,100}},
            {"GraphicsShadow", new[] {0,40,60,100,150,200}},
            {"GraphicsMinScale", new[] {50,59,67,77,85,100}},
            {"GraphicsMinShadow", new[] {40,60,100,150,200}},
            {"GraphicsMsaa", new[] {0,1,2,4,8}},
            {"GraphicsAA", new[] {0,1,2}},
            {"GraphicsFps", new[] {0,30,45,60,75,90,120,144,165,240}}
        };
        private readonly CheckBox fsr;
        private readonly ComboBox preset, graphicsMode;
        private readonly Dictionary<string,string> graphicsDraft = new Dictionary<string,string>();
        private string modePrefix = "";
        private readonly Slider sharpness;
        private bool updatingGraphics;
        // Scale, distance, MSAA, post AA, FSR, RCAS. Leave the user's FPS choice intact.
        private static readonly string[] PresetKeys = {"GraphicsScale","GraphicsShadow","GraphicsMsaa","GraphicsAA"};
        private static readonly int[][] Presets = {
            new[] {0,0,0,0,0,0},
            new[] {100,60,1,2,0,0},
            new[] {77,100,2,2,1,35},
            new[] {67,60,1,2,1,50},
            new[] {59,40,1,2,1,35}
        };
        private readonly Dictionary<string,TextBox> fields = new Dictionary<string,TextBox>();
        private readonly Dictionary<string,TextBlock> notes = new Dictionary<string,TextBlock>();
        private ProfileLimits limits;
        private bool saving, reset, loading;
        private int generation;

        private T UI<T>(string name) where T : FrameworkElement { return (T)page.FindName(name); }
        private string Label(string key) { return (string)window.FindResource("Text." + key); }

        public SettingsPage(Window owner, Locations locations, Action onLanguageChanged)
        {
            window = owner;
            paths = locations;
            preferences = paths.Preferences;
            languageChanged = onLanguageChanged;
            host = (ContentControl)owner.FindName("SettingsHost");
            body = (FrameworkElement)owner.FindName("PageBody");
            using (var stream = Assembly.GetExecutingAssembly().GetManifestResourceStream("SettingsPage.xaml"))
                page = (FrameworkElement)XamlReader.Load(stream);
            host.Content = page;
            language = UI<ComboBox>("SettingsLanguage");
            tabs = UI<TabControl>("SettingsTabs");
            var find=UI<TextBox>("FindPreference");
            find.TextChanged+=delegate{ ShowMatches(); };
            UI<Button>("ClearPreference").Click+=delegate { find.Clear();find.Focus(); };
            find.PreviewKeyDown+=delegate(object sender,KeyEventArgs e){
                if(e.Key!=Key.Enter && e.Key!=Key.Down)return;
                var first=UI<StackPanel>("PreferenceResults").Children.OfType<Button>().FirstOrDefault();
                if(first==null)return;
                e.Handled=true;
                if(e.Key==Key.Down)first.Focus();
                else first.RaiseEvent(new RoutedEventArgs(Button.ClickEvent,first));
            };
            host.PreviewMouseDown+=delegate{
                if(find.Text.Length!=0 && !find.IsMouseOver && !UI<Border>("PreferenceMatches").IsMouseOver && !UI<Button>("ClearPreference").IsMouseOver) find.Clear();
            };
            profile = UI<ComboBox>("FpsProfile");
            fps = UI<TextBox>("FpsValue");
            fsr = UI<CheckBox>("GraphicsFsr");
            preset = UI<ComboBox>("GraphicsPreset");
            graphicsMode = UI<ComboBox>("GraphicsMode");
            graphicsMode.SelectionChanged += delegate {
                if (updatingGraphics || graphicsMode.SelectedIndex < 0) return;
                StoreGraphics();
                modePrefix = graphicsMode.SelectedIndex == 1 ? "Battle" : "";
                LoadGraphics(false);
            };
            sharpness = UI<Slider>("GraphicsRcas");
            preset.SelectionChanged += delegate {
                if (updatingGraphics || preset.SelectedIndex < 0 || preset.SelectedIndex >= Presets.Length) return;
                var values = Presets[preset.SelectedIndex];
                updatingGraphics = true;
                try {
                    for (int i = 0; i < PresetKeys.Length; i++) {
                        var key = PresetKeys[i];
                        UI<ComboBox>(key).SelectedIndex = Array.IndexOf(graphics[key], values[i]);
                    }
                    fsr.IsChecked = values[4] == 1;
                    sharpness.Value = values[5];
                } finally { updatingGraphics = false; }
                MatchPreset();
            };
            var scale = UI<ComboBox>("GraphicsScale");
            scale.SelectionChanged += delegate {
                if (!CanUpscale()) fsr.IsChecked = false;
            };
            fsr.Checked += delegate {
                if (!CanUpscale()) scale.SelectedIndex = Array.IndexOf(graphics["GraphicsScale"], 77);
                MatchPreset();
            };
            fsr.Unchecked += delegate { MatchPreset(); };
            sharpness.ValueChanged += delegate { MatchPreset(); };
            foreach (string key in PresetKeys)
                UI<ComboBox>(key).SelectionChanged += delegate { MatchPreset(); };
            var adaptive = UI<CheckBox>("GraphicsDynamic");
            adaptive.Checked += delegate {
                if (updatingGraphics) return;
                if (GraphicsValue("GraphicsFps") == 0)
                    UI<ComboBox>("GraphicsFps").SelectedIndex = Array.IndexOf(graphics["GraphicsFps"], 60);
                ClampMinimums();
            };
            UI<ComboBox>("GraphicsFps").SelectionChanged += delegate {
                if (!updatingGraphics && GraphicsValue("GraphicsFps") == 0) adaptive.IsChecked = false;
            };
            foreach (string key in new[] {"GraphicsMinScale", "GraphicsMinShadow"})
                UI<ComboBox>(key).SelectionChanged += delegate { ClampMinimums(); };
            SetupMonitor();
            UI<Button>("GraphicsPackage").Click += delegate {
                try {
                    var file = Path.Combine(AppDomain.CurrentDomain.BaseDirectory, "local.svs.graphics-1.5.0.svsmod");
                    if (!File.Exists(file)) throw new FileNotFoundException(file);
                    new ModLibrary(window, paths.Cli, preferences.Get("Library"), preferences.Get("Export"),
                        paths.SharedStand, false, file).Show();
                    GraphicsStatus();
                } catch (Exception ex) { Error(ex.GetBaseException().Message); }
            };
            ((Button)owner.FindName("OpenSettings")).Click += delegate { Open(); };
            UI<Button>("EditFix").Click += delegate { OpenFixOptions(); };
            UI<Button>("SettingsCancel").Click += delegate { Close(); };
            UI<Button>("SettingsBack").Click += delegate { Close(); };
            UI<Button>("SettingsReset").Click += delegate {
                if (tabs.SelectedIndex == 4) { LoadBindings(true); return; }
                if (tabs.SelectedIndex == 3) { LoadMonitor(true); return; }
                if (tabs.SelectedIndex == 2) { LoadGraphics(true); return; }
                if (tabs.SelectedIndex == 1) {
                    if (limits != null) fps.Text = limits.@base.ToString();
                    return;
                }
                reset = true;
                language.SelectedIndex = 0;
                UI<ComboBox>("SettingsTheme").SelectedIndex=0;
                foreach (var entry in fields)
                    if (entry.Value.IsEnabled) {
                        entry.Value.Text = preferences.Default(entry.Key) ?? "";
                        Source(entry.Key);
                    }
                Error(null);
            };
            UI<Button>("SettingsApply").Click += async delegate { await Apply(); };
            UI<Button>("FpsRetry").Click += async delegate { await ReadLimits(); };
            tabs.SelectionChanged += async delegate(object sender, SelectionChangedEventArgs e) {
                if (e.OriginalSource == tabs && tabs.SelectedIndex == 3) RefreshReports();
                if (e.OriginalSource == tabs && tabs.SelectedIndex == 1 && limits == null && !loading)
                    await ReadLimits();
            };
            profile.SelectionChanged += delegate {
                if (profile.SelectedItem != null && limits != null)
                    fps.Text = limits.values[(string)profile.SelectedItem].ToString();
            };
            fps.TextChanged += delegate {
                UI<TextBlock>("FpsError").Text = "";
                profile.IsEnabled = limits != null && !FpsEdited();
            };
            owner.PreviewKeyDown += delegate(object sender, KeyEventArgs e) {
                if (!host.IsVisible || (installationList != null && installationList.IsDropDownOpen) || profile.IsDropDownOpen || language.IsDropDownOpen || preset.IsDropDownOpen || graphicsMode.IsDropDownOpen || sessions.IsDropDownOpen || tuneMode.IsDropDownOpen || tuneTarget.IsDropDownOpen ||
                    graphics.Keys.Any(key => UI<ComboBox>(key).IsDropDownOpen)) return;
                if(e.Key==Key.F && Keyboard.Modifiers==ModifierKeys.Control && !keyInputs.Values.Any(v=>v.IsKeyboardFocused)){
                    find.Focus();find.SelectAll();e.Handled=true;return;
                }
                if(e.Key==Key.Escape && find.Text.Length!=0){find.Clear();find.Focus();e.Handled=true;return;}
                if (e.Key == Key.Escape || (e.SystemKey == Key.Left && Keyboard.Modifiers == ModifierKeys.Alt)) {
                    e.Handled = true;
                    Close();
                }
            };
            owner.Closing += delegate(object sender, System.ComponentModel.CancelEventArgs e) {
                if (saving) e.Cancel = true;
            };
        }

        private int GraphicsValue(string key) {
            int index = UI<ComboBox>(key).SelectedIndex;
            return index < 0 ? 0 : graphics[key][index];
        }

        private bool CanUpscale() {
            int scale = GraphicsValue("GraphicsScale");
            return scale > 0 && scale < 100;
        }

        private string GraphicsOption(string key, int value) {
            if (value == 0) return Label("GfxDefault");
            switch (key) {
                case "GraphicsMinShadow": case "GraphicsShadow": return String.Format(Label("GfxMeters"), value);
                case "GraphicsMinScale": case "GraphicsScale": return value + " %";
                case "GraphicsFps": return value + " FPS";
                case "GraphicsMsaa": return value == 1 ? Label("GfxOff") : value + "×";
                default: return value == 1 ? Label("GfxOff") : "SMAA";
            }
        }

        private void ClampMinimums() {
            if (updatingGraphics || UI<CheckBox>("GraphicsDynamic").IsChecked != true) return;
            foreach (string suffix in new[] {"Scale", "Shadow"}) {
                int limit = GraphicsValue("Graphics" + suffix);
                string key = "GraphicsMin" + suffix;
                if (limit > 0 && GraphicsValue(key) > limit)
                    UI<ComboBox>(key).SelectedIndex = Array.IndexOf(graphics[key], limit);
            }
        }

        private void MatchPreset() {
            if (updatingGraphics) return;
            ClampMinimums();
            bool enabled = fsr.IsChecked == true;
            var values = PresetKeys.Select(GraphicsValue).Concat(new[] {enabled ? 1 : 0, enabled ? (int)sharpness.Value : 0});
            int match = Array.FindIndex(Presets, row => row.SequenceEqual(values));
            updatingGraphics = true;
            try { preset.SelectedIndex = match < 0 ? Presets.Length : match; }
            finally { updatingGraphics = false; }
        }

        private void GraphicsStatus() {
            var stand = paths.SharedStand;
            var file = String.IsNullOrEmpty(stand) ? null :
                Path.Combine(stand, "BepInEx", "plugins", "StudioGraphics", "StudioGraphics.dll");
            string status = "GfxMissing";
            if (File.Exists(file)) {
                try {
                    var version = AssemblyName.GetAssemblyName(file).Version;
                    status = version >= new Version(1,5) ? "GfxInstalled" : "GfxUpdate";
                } catch (IOException) { status = "GfxUpdate"; }
                  catch (BadImageFormatException) { status = "GfxUpdate"; }
                  catch (UnauthorizedAccessException) { status = "GfxUpdate"; }
            }
            UI<TextBlock>("GraphicsStatus").Text = UI<TextBlock>("MonitorStatus").Text = Label(status);
        }

        private void StoreGraphics() {
            bool dynamicOn = UI<CheckBox>("GraphicsDynamic").IsChecked == true && GraphicsValue("GraphicsFps") > 0;
            graphicsDraft[modePrefix + "GraphicsDynamic"] = dynamicOn ? "1" : null;
            foreach (string key in graphics.Keys) {
                int value = !dynamicOn && key.StartsWith("GraphicsMin", StringComparison.Ordinal) ? 0 : GraphicsValue(key);
                graphicsDraft[modePrefix + key] = value == 0 ? null : value.ToString(CultureInfo.InvariantCulture);
            }
            graphicsDraft[modePrefix + "GraphicsFsr"] = CanUpscale() && fsr.IsChecked == true ? "1" : null;
            graphicsDraft[modePrefix + "GraphicsRcas"] = graphicsDraft[modePrefix + "GraphicsFsr"] != null && sharpness.Value > 0 ?
                ((int)sharpness.Value).ToString(CultureInfo.InvariantCulture) : null;
        }

        private string GraphicsOptionValue(string key) {
            string value;
            return graphicsDraft.TryGetValue(modePrefix + key, out value) ? value : preferences.Custom(modePrefix + key);
        }

        private void LoadGraphics(bool defaults) {
            updatingGraphics = true;
            preset.ItemsSource = new[] {"GfxDefault","GfxNative","GfxQuality","GfxBalance","GfxFast","GfxCustom"}.Select(Label).ToArray();
            foreach (var pair in graphics) {
                var box = UI<ComboBox>(pair.Key);
                box.ItemsSource = pair.Value.Select(value => GraphicsOption(pair.Key, value)).ToArray();
                int current;
                Int32.TryParse(GraphicsOptionValue(pair.Key), out current);
                int index = defaults ? -1 : Array.IndexOf(pair.Value, current);
                box.SelectedIndex = index >= 0 ? index : (pair.Key == "GraphicsMinScale" ? 1 : 0);
            }
            UI<CheckBox>("GraphicsDynamic").IsChecked = !defaults && GraphicsValue("GraphicsFps") > 0 &&
                GraphicsOptionValue("GraphicsDynamic") == "1";
            fsr.IsChecked = !defaults && CanUpscale() && GraphicsOptionValue("GraphicsFsr") == "1";
            int amount;
            sharpness.Value = !defaults && Int32.TryParse(GraphicsOptionValue("GraphicsRcas"), out amount) &&
                amount >= 0 && amount <= 100 ? amount : 0;
            updatingGraphics = false;
            MatchPreset();
            GraphicsStatus();
        }

        private void Open()
        {
            var find=UI<TextBox>("FindPreference");
            find.Clear();
            string prompt=EditorText.English?"Search settings":"Поиск настроек";
            AutomationProperties.SetName(find,prompt);
            UI<TextBlock>("FindPreferenceHint").Text=prompt+"  ·  Ctrl+F";
            generation++;
            loading = reset = false;
            limits = null;
            tabs.SelectedIndex = 0;
            preferences.Read();
            LoadBindings(false);
            LoadMonitor(false);
            graphicsDraft.Clear();
            modePrefix = "";
            updatingGraphics = true;
            graphicsMode.ItemsSource = new[] {Label("GfxField"), Label("GfxBattle")};
            graphicsMode.SelectedIndex = 0;
            LoadGraphics(false);
            UI<ComboBox>("SettingsTheme").SelectedIndex=preferences.Get("theme")=="dark"?1:0;
            string prior = preferences.Custom("language");
            language.SelectedIndex = (prior == null ? EditorText.English : prior == "en") ? 1 : 0;
            Error(preferences.ReadError ? Label("SettingsReadError") : null);
            fields.Clear();
            notes.Clear();
            UI<StackPanel>("SettingsPaths").Children.Clear();
            foreach (string key in new[] {"Game", "Shared", "Stand", "Profiles", "Library", "Projects", "Export", "Media", "Rb1", "Rb2", "Rb3", "Rb4", "Rb5", "Rb6", "Rb7", "Rb8", "Rb9", "Rb10", "Rb11", "Rb12", "Rb13", "Rb14", "Rb15", "Rb16", "Rb17", "Rb18", "Rb19", "Rb20", "Rb21", "Rb22"})
                AddPath(key, Label(key == "Stand" ? "ProfileStand" : "Path" + key));
            InstallationPicker();
            UI<TextBlock>("CliPath").Text = "CLI · " + Label(preferences.Argument("Cli") == null ? "PathAutomatic" : "PathArgument") + " · " + paths.Cli;
            UI<TextBlock>("FpsStand").Text = paths.Stand;
            body.Visibility = Visibility.Hidden;
            host.Visibility = Visibility.Visible;
            language.Focus();
        }

        private void Close()
        {
            if (saving) return;
            generation++;
            host.Visibility = Visibility.Collapsed;
            body.Visibility = Visibility.Visible;
            ((Button)window.FindName("OpenSettings")).Focus();
        }

        private void Error(string text)
        {
            var error = UI<TextBlock>("SettingsError");
            error.Text = text;
            error.Visibility = String.IsNullOrEmpty(text) ? Visibility.Collapsed : Visibility.Visible;
        }

        private static Dictionary<string,object> RunSetup(string source,string target,string save){
            string script=null;
            for(var p=new DirectoryInfo(AppDomain.CurrentDomain.BaseDirectory);p!=null;p=p.Parent){
                var path=EditorRuntime.ToolScript(p.FullName,"stand_setup.py");
                if(File.Exists(path)){script=path;break;}
            }
            if(script==null)throw new FileNotFoundException("stand_setup.py");
            var args=StatusScreen.Argument(source)+" "+StatusScreen.Argument(target);
            if(save!=null)args+=" "+StatusScreen.Argument(save);
            using(var child=System.Diagnostics.Process.Start(EditorRuntime.Command(EditorRuntime.Python,script,args))){
                var result=child.StandardOutput.ReadToEndAsync();
                var error=child.StandardError.ReadToEnd();child.WaitForExit();
                if(child.ExitCode!=0)throw new IOException(error.Trim());
                return new JavaScriptSerializer().Deserialize<Dictionary<string,object>>(result.GetAwaiter().GetResult());
            }
        }
        private async void PrepareShared(){
            if(saving)return;
            bool en=EditorText.English;
            string source=fields["Game"].Text.Trim(),target=fields["Shared"].Text.Trim();
            var note=notes["Shared"];
            saving=true;page.IsEnabled=false;Error(null);
            try{
                note.Text=en?"Checking files…":"Проверяем файлы…";
                var result=await Task.Run(()=>RunSetup(source,target,null));
                if(!(bool)result["reused"]){
                    var open=new Microsoft.Win32.OpenFileDialog{Title=en?"Choose a free exploration save to copy":"Выберите для копирования сохранение в свободном перемещении",
                        Filter="SAVELIST · SAVE*.sav|SAVE*.sav",InitialDirectory=Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.UserProfile),"AppData","LocalLow","Compile Heart","Neptunia Sisters VS Sisters")};
                    if(open.ShowDialog(window)!=true){Source("Shared");return;}
                    string file=open.FileName;
                    string amount=(Convert.ToDouble(result["bytes"])/1073741824).ToString("0.00")+" GiB";
                    var msg=(en?"Create one isolated test client and copy the selected save, system save and local autosave?":"Создать один изолированный стенд и скопировать выбранный слот, системное и автоматическое сохранения?")+"\n\n"+file+"\n→ "+target+"\n"+amount;
                    if(MessageBox.Show(window,msg,"Planeptune Studio",MessageBoxButton.OKCancel,MessageBoxImage.Question)!=MessageBoxResult.OK){Source("Shared");return;}
                    note.Text=(en?"Preparing… ":"Подготовка… ")+amount;
                    result=await Task.Run(()=>RunSetup(source,target,file));
                }
                if(!(bool)result["ready"]){note.Text=en?"No test save. Choose a new empty directory.":"Нет слота. Выберите новую пустую папку.";return;}
                note.Text=(bool)result["reused"]?(en?"Existing client verified.":"Существующий клиент проверен."):(en?"Ready. Apply settings and reopen the editor.":"Готово. Примените настройки и заново откройте редактор.");
            }catch(Exception e){note.Text="";Error(e.GetBaseException().Message);}
            finally{page.IsEnabled=true;saving=false;}
        }

        static IEnumerable<FrameworkElement> SettingNodes(DependencyObject node) {
            foreach(var child in LogicalTreeHelper.GetChildren(node).OfType<FrameworkElement>()){
                yield return child;
                if(child is ItemsControl || child is TextBox || child is Button)continue;
                foreach(var sub in SettingNodes(child))yield return sub;
            }
        }
        void ShowMatches() {
            string query=UI<TextBox>("FindPreference").Text.Trim();
            var results=UI<StackPanel>("PreferenceResults");
            results.Children.Clear();
            bool show=query.Length>0;
            UI<Border>("PreferenceMatches").Visibility=UI<Button>("ClearPreference").Visibility=show?Visibility.Visible:Visibility.Collapsed;
            UI<TextBlock>("FindPreferenceHint").Visibility=show?Visibility.Collapsed:Visibility.Visible;
            if(!show)return;
            var terms=query.Split(new[]{' '},StringSplitOptions.RemoveEmptyEntries);
            var visited=new HashSet<FrameworkElement>();
            foreach(TabItem tab in tabs.Items){
                foreach(var node in SettingNodes((DependencyObject)tab.Content)){
                    var label=node as Label;
                    var field=label!=null?label.Target as FrameworkElement:node;
                    if(field==null || !(field is ComboBox || field is CheckBox || field is TextBox || field is Slider))continue;
                    string caption=label!=null?Convert.ToString(label.Content):AutomationProperties.GetName(field);
                    if(String.IsNullOrEmpty(caption) && field is CheckBox)caption=Convert.ToString(((CheckBox)field).Content);
                    string id=AutomationProperties.GetAutomationId(field);
                    if(String.IsNullOrEmpty(id))id=field.Name;
                    string title=tab.Header+"   ›   "+caption;
                    if(String.IsNullOrEmpty(caption) || terms.Any(t=>(title+" "+id).IndexOf(t,StringComparison.OrdinalIgnoreCase)<0) || !visited.Add(field))continue;
                    var hit=new Button{Content=title,HorizontalContentAlignment=HorizontalAlignment.Left,Margin=new Thickness(0,1,0,1),BorderThickness=new Thickness(0)};
                    AutomationProperties.SetAutomationId(hit,"Find."+id);
                    hit.Click+=delegate{
                        UI<TextBox>("FindPreference").Clear();
                        tabs.SelectedItem=tab;
                        page.Dispatcher.BeginInvoke(new Action(delegate{field.BringIntoView();field.Focus();}),System.Windows.Threading.DispatcherPriority.Loaded);
                    };
                    results.Children.Add(hit);
                }
            }
            if(results.Children.Count==0)results.Children.Add(new TextBlock{Text=Label("NoMatches"),Margin=new Thickness(9)});
            ((ScrollViewer)results.Parent).ScrollToTop();
        }

        private void AddPath(string key, string caption)
        {
            bool en=EditorText.English;
            string section=key=="Game"?(en?"Game and test clients":"Игра и тестовые стенды"):
                key=="Profiles"?(en?"Mod manager and projects":"Менеджер и проекты"):
                key=="Media"?(en?"Audio and video":"Звук и видео"):
                key=="Rb1"?(en?"Import from other games":"Импорт из других игр"):null;
            if(section!=null){
                var titleBlock=new TextBlock{Text=section,Margin=new Thickness(0,14,0,4),FontWeight=FontWeights.SemiBold,FontSize=15};
                titleBlock.SetResourceReference(TextBlock.ForegroundProperty,"Accent");
                UI<StackPanel>("SettingsPaths").Children.Add(titleBlock);
            }
            string argument = preferences.Argument(key);
            var row = new StackPanel { Margin = new Thickness(0,6,0,1) };
            var title = new DockPanel();
            var note = new TextBlock { FontSize = 12, Margin = new Thickness(10,0,0,0),
                TextWrapping = TextWrapping.Wrap, HorizontalAlignment = HorizontalAlignment.Right };
            notes.Add(key, note);
            title.Children.Add(new TextBlock { Text = caption, FontWeight = FontWeights.SemiBold });
            title.Children.Add(note);
            row.Children.Add(title);
            var line = new DockPanel { Margin = new Thickness(0,3,0,0) };
            var field = new TextBox { Text = preferences.Get(key) ?? "", IsEnabled = argument == null };
            fields.Add(key, field);
            if(key=="Library" && argument==null)AddPathButton(line,"TransferLibrary",en?"Transfer…":"Перенести…",
                en?"Transfer library and verify files":"Перенос библиотеки с проверкой файлов",TransferLibrary);
            if(key=="Shared")AddPathButton(line,"PrepareShared",EditorText.English?"Prepare…":"Подготовить…",
                EditorText.English?"Prepare or verify the shared test client":"Подготовить или проверить общий стенд",PrepareShared);
            AutomationProperties.SetAutomationId(field, "Path" + key);
            AutomationProperties.SetName(field, caption);
            if (argument == null) {
                AddPathButton(line, "Default" + key, "↺", Label("PathReset"), delegate {
                    field.Text = preferences.Default(key) ?? "";
                });
                AddPathButton(line, "Check" + key, "✓", Label("CheckFolder"), delegate {
                    string value;
                    if (Validate(key, out value, true)) note.Text = Label("PathValid");
                });
                AddPathButton(line, "Browse" + key, Label("Browse"), caption, delegate {
                    using (var chooser = new System.Windows.Forms.FolderBrowserDialog { Description = caption, SelectedPath = field.Text }) {
                        if (chooser.ShowDialog() == System.Windows.Forms.DialogResult.OK) field.Text = chooser.SelectedPath;
                    }
                });
            }
            line.Children.Add(field);
            row.Children.Add(line);
            UI<StackPanel>("SettingsPaths").Children.Add(row);
            field.TextChanged += delegate { Source(key); };
            Source(key);
        }

        private void AddPathButton(DockPanel line, string id, string content, string hint, Action action)
        {
            var button = new Button { Content = content, ToolTip = hint, Margin = new Thickness(5,0,0,0),
                Padding = new Thickness(9,3,9,3), MinWidth = 34, FontFamily = new FontFamily("Segoe UI, Segoe UI Symbol") };
            AutomationProperties.SetAutomationId(button, id);
            AutomationProperties.SetName(button, hint);
            button.Click += delegate { action(); };
            DockPanel.SetDock(button, Dock.Right);
            line.Children.Add(button);
        }

        private void Source(string key)
        {
            var field = fields[key];
            string option = preferences.Argument(key);
            var note = notes[key];
            field.ToolTip = field.Text;
            note.Foreground = (Brush)page.FindResource("Muted");
            note.Text = option == null ? Label(IsAutomatic(key) ? "PathAutomatic" : "PathManual") :
                Label("PathArgument") + " · " + option;
            if(key=="Media" && String.IsNullOrWhiteSpace(field.Text)) note.Text = Label("MediaOptional");
        }

        private bool IsAutomatic(string key)
        {
            return String.Equals(fields[key].Text.Trim(), preferences.Default(key) ?? "", StringComparison.OrdinalIgnoreCase);
        }

        private bool Validate(string key, out string value, bool explicitCheck = false)
        {
            var field = fields[key];
            value = null;
            Source(key);
            if (!explicitCheck && IsAutomatic(key)) return true;
            string path = field.Text.Trim();
            // An optional missing tool must not prevent unrelated preferences from being saved.
            if(key=="Media" && !explicitCheck && (path=="" || path==preferences.Custom(key))) {
                value=path==""?null:path;
                return true;
            }
            try {
                if(key=="Media" && !ManagerPreferences.LocalFolder(path))
                    throw new InvalidDataException(Label("MediaLocal"));
                if (!(path.StartsWith(@"\\") || (path.Length >= 3 && path[1] == ':' && (path[2] == '\\' || path[2] == '/'))) ||
                    !Directory.Exists(path)) throw new InvalidDataException(Label("PathInvalid"));
                path = Path.GetFullPath(path);
                string required = null;
                switch (key) {
                    case "Rb1": case "Rb2": case "Rb3": case "Rb4": case "Rb5": case "Rb6": case "Rb7": case "Rb8": case "Rb9": case "Rb10": case "Rb11": case "Rb12": case "Rb13": case "Rb14": case "Rb15": case "Rb16": case "Rb17": case "Rb18": case "Rb19": case "Rb20": case "Rb21": case "Rb22":
                        CrossGame.Validate(path, Int32.Parse(key.Substring(2)) - 1);
                        break;
                    case "Game":
                        required = "neptunia-sisters-vs-sisters.exe";
                        if(FixRequirement.Required){
                            string version,reason=FixRequirement.Inspect(path,EditorText.English,out version);
                            if(reason!=null)throw new InvalidDataException(reason);
                        }
                        break;
                    case "Stand": required = ".svs-test-stand"; break;
                    case "Shared": required = ".svs-editor-client"; break;
                    case "Media":
                        required = File.Exists(Path.Combine(path,"ffmpeg.exe")) ? "ffprobe.exe" : "ffmpeg.exe";
                        break;
                    case "Profiles": required = "profiles.json"; break;
                    case "Library":
                        if (!File.Exists(Path.Combine(path, "library.json")) && Directory.EnumerateFileSystemEntries(path).Any())
                            throw new InvalidDataException(Label("PathInvalidLibrary"));
                        break;
                }
                if (required != null && !File.Exists(Path.Combine(path, required)))
                    throw new InvalidDataException(String.Format(Label("PathMissing"), required));
                if ((key == "Shared" || key == "Stand") &&
                    (!File.Exists(Path.Combine(path, ".svs-audit-clone")) ||
                     !File.Exists(Path.Combine(path, ".svs-test-stand")) ||
                     File.ReadAllText(Path.Combine(path, ".svs-audit-clone")).Trim() != "11797782"))
                    throw new InvalidDataException(Label("PathWrongStand"));
                if (key == "Shared" && File.ReadAllText(Path.Combine(path, required)).Trim() != "11797782")
                    throw new InvalidDataException(Label("PathWrongStand"));
                if (key == "Profiles") {
                    var catalog = new JavaScriptSerializer().Deserialize<ProfileCatalog>(File.ReadAllText(Path.Combine(path, required)));
                    if (catalog == null || catalog.format != 1 || catalog.profiles == null)
                        throw new InvalidDataException(Label("PathInvalidProfile"));
                }
                value = path;
                return true;
            }
            catch (Exception ex) {
                tabs.SelectedIndex = 0;
                notes[key].Text = ex.Message;
                notes[key].Foreground = (Brush)page.FindResource("ErrorInk");
                field.Focus();
                field.BringIntoView();
                return false;
            }
        }
        private bool FpsEdited()
        {
            return limits != null && profile.SelectedItem != null &&
                fps.Text.Trim() != limits.values[(string)profile.SelectedItem].ToString();
        }

        private async Task ReadLimits()
        {
            int request = generation;
            loading = true;
            profile.ItemsSource = null;
            fps.Text = "";
            fps.IsEnabled = profile.IsEnabled = false;
            UI<TextBlock>("FpsActive").Text = "";
            var info = UI<TextBlock>("FpsStatus");
            info.Text = Label("ReadProfiles");
            var retry = UI<Button>("FpsRetry");
            retry.Visibility = Visibility.Collapsed;
            try {
                if (paths.Stand == null || paths.Profiles == null) throw new DirectoryNotFoundException();
                string json = await Task.Run(() => StatusScreen.Execute(paths, "config-get", " --key FramePacing.LimitFps --all"));
                if (request != generation) return;
                var loaded = new JavaScriptSerializer().Deserialize<ProfileLimits>(json);
                if (loaded == null || loaded.values == null || !loaded.values.ContainsKey(loaded.profile))
                    throw new InvalidDataException();
                limits = loaded;
                UI<TextBlock>("FpsActive").Text = Label("LauncherActive") + " · " + limits.profile;
                profile.ItemsSource = limits.values.Keys.ToArray();
                profile.SelectedItem = limits.profile;
                fps.IsEnabled = profile.IsEnabled = true;
                info.Text = String.Format(Label("FpsBase"), limits.@base);
            }
            catch (Exception ex) {
                if (request != generation) return;
                info.Text = Label("FpsUnavailable") + " " + ex.GetBaseException().Message;
                retry.Visibility = Visibility.Visible;
            }
            finally { if (request == generation) loading = false; }
        }

        private async Task Apply()
        {
            if (saving) return;
            if (preferences.ReadError && !reset) { Error(Label("SettingsReadError")); return; }
            Error(null);
            var changes = new Dictionary<string,string>();
            if(!ReadBindings(changes))return;
            if(canEditInstallations) changes["installations"]=new JavaScriptSerializer().Serialize(installations);
            foreach (var key in MonitorKeys) changes[key] = UI<CheckBox>(key).IsChecked == true ? "1" : null;
            StoreGraphics();
            foreach (var pair in graphicsDraft) changes[pair.Key] = pair.Value;
            foreach (var field in fields) {
                if (preferences.Argument(field.Key) != null) continue;
                string path;
                if (!Validate(field.Key, out path)) return;
                changes[field.Key] = path;
            }
            int limit = 0;
            bool edited = FpsEdited();
            if (edited && (!Int32.TryParse(fps.Text.Trim(), NumberStyles.None, CultureInfo.InvariantCulture, out limit) || limit > 1000)) {
                tabs.SelectedIndex = 1;
                UI<TextBlock>("FpsError").Text = Label("FpsInvalid");
                fps.Focus();
                return;
            }
            bool night=UI<ComboBox>("SettingsTheme").SelectedIndex==1;
            changes["theme"]=night?"dark":"light";
            bool english = language.SelectedIndex == 1;
            bool translate = english != EditorText.English;
            saving = true;
            page.IsEnabled = false;
            try {
                Action saveProfile = null;
                if (edited) {
                    var name = (string)profile.SelectedItem;
                    string args = " --key FramePacing.LimitFps --name " + StatusScreen.Argument(name) + " --value " + limit;
                    saveProfile = delegate { StatusScreen.Execute(paths, "config-set", args); };
                }
                await preferences.Save(english, changes, saveProfile);
                StudioTheme.ApplyMode(night);
                Hotkeys.Load(preferences);
            }
            catch (Exception ex) {
                Error(ex.GetBaseException().Message);
                return;
            }
            finally {
                saving = false;
                page.IsEnabled = true;
            }
            Close();
            if (translate || window.FindName("RecordTabs")!=null) {
                EditorText.Apply(window);
                if (languageChanged != null) languageChanged();
            }
            var launcher = window.Owner ?? window;
            var refresh = launcher.FindName("RefreshButton") as Button;
            if ((edited || translate) && refresh != null && refresh.IsEnabled)
                refresh.RaiseEvent(new RoutedEventArgs(Button.ClickEvent));
        }
    }
}

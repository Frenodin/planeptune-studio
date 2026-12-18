using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.Globalization;
using System.IO;
using System.Reflection;
using System.Security.Cryptography;
using System.Text;
using System.Threading;
using System.Threading.Tasks;
using System.Web.Script.Serialization;
using System.Windows;
using System.Windows.Controls;
using System.Windows.Markup;

namespace Svs.ModManager
{
    public sealed class PackageRow
    {
        public string Id { get; set; }
        public string Version { get; set; }
        public int FileCount { get; set; }
    }

    // Field names match the JSON contract of svs-mod-manager status.
    public sealed class CliStatus
    {
        public string profile { get; set; }
        public string catalog_sha256 { get; set; }
        public CliPackage[] active_packages { get; set; }
    }

    public sealed class CliPreview
    {
        public string source { get; set; }
        public string target { get; set; }
        public string catalog_sha256 { get; set; }
        public string token { get; set; }
        public bool? applicable { get; set; }
        public CliConflict[] conflicts { get; set; }
        public CliDependencyIssue[] dependency_issues { get; set; }
        public CliChange[] changes { get; set; }
    }

    public sealed class CliDependencyIssue
    {
        public string kind { get; set; }
        public string package_id { get; set; }
        public string package_version { get; set; }
        public string dependency_id { get; set; }
        public string required { get; set; }
        public string found { get; set; }
    }

    public sealed class DependencyRow
    {
        public string Reason { get; private set; }
        public string Package { get; private set; }
        public string Id { get; private set; }
        public string Required { get; private set; }
        public string Found { get; private set; }

        public DependencyRow(CliDependencyIssue issue)
        {
            if (issue == null || String.IsNullOrWhiteSpace(issue.package_id) || String.IsNullOrWhiteSpace(issue.package_version) ||
                String.IsNullOrWhiteSpace(issue.dependency_id) || String.IsNullOrWhiteSpace(issue.required))
                throw new InvalidDataException(EditorText.T("В описании зависимости не указан пакет или требуемая версия."));
            if (issue.kind == "missing" && issue.found == null) Reason = EditorText.T("Зависимость отсутствует");
            else if (issue.kind == "incompatible" && !String.IsNullOrWhiteSpace(issue.found)) Reason = EditorText.T("Несовместимая версия");
            else throw new InvalidDataException(EditorText.T("Неизвестная причина отказа для зависимости ") + issue.dependency_id + ".");
            Package = issue.package_id + " " + issue.package_version;
            Id = issue.dependency_id;
            Required = issue.required;
            Found = issue.found ?? EditorText.T("Отсутствует");
        }
    }

    public sealed class CliConflict
    {
        public string kind { get; set; }
        public string path { get; set; }
        public ConflictPackage[] packages { get; set; }
    }

    public sealed class ConflictPackage
    {
        public string id { get; set; }
        public string version { get; set; }
    }

    public sealed class ConflictRow
    {
        public string Path { get; private set; }
        public List<string> Packages { get; private set; }

        public ConflictRow(CliConflict conflict)
        {
            if (conflict == null || conflict.kind != "file_path" || String.IsNullOrWhiteSpace(conflict.path) ||
                conflict.packages == null || conflict.packages.Length < 2)
                throw new InvalidDataException(EditorText.T("В описании конфликта отсутствуют путь или пакеты."));
            Path = conflict.path;
            Packages = new List<string>();
            foreach (var owner in conflict.packages)
            {
                if (owner == null || String.IsNullOrWhiteSpace(owner.id) || String.IsNullOrWhiteSpace(owner.version))
                    throw new InvalidDataException(EditorText.T("Для файла ") + Path + EditorText.T(" не указан пакет или его версия."));
                Packages.Add(owner.id + " " + owner.version);
            }
        }
    }

    public sealed class CliChange
    {
        public string action { get; set; }
        public string path { get; set; }
        public string before_sha256 { get; set; }
        public string after_sha256 { get; set; }
    }

    public sealed class PlanRow
    {
        public string Action { get; private set; }
        public string Path { get; private set; }
        public string Details { get; private set; }
        public string HashPair { get; private set; }

        public PlanRow(CliChange change)
        {
            if (change == null || String.IsNullOrWhiteSpace(change.path))
                throw new InvalidDataException(EditorText.T("Пустой путь в плане изменений."));
            string before = change.before_sha256, after = change.after_sha256;
            if (change.action == "add" && before == null && ValidHash(after)) Action = EditorText.T("Добавить");
            else if (change.action == "remove" && ValidHash(before) && after == null) Action = EditorText.T("Удалить");
            else if (change.action == "replace" && ValidHash(before) && ValidHash(after) &&
                     !String.Equals(before, after, StringComparison.OrdinalIgnoreCase)) Action = EditorText.T("Заменить");
            else throw new InvalidDataException(EditorText.T("Некорректное изменение в плане CLI: ") + change.path);
            Path = change.path;
            HashPair = (before ?? "-") + "|" + (after ?? "-");
            Details = Path + EditorText.T("\nSHA-256 до: ") + (before ?? EditorText.T("файл отсутствует")) +
                EditorText.T("\nSHA-256 после: ") + (after ?? EditorText.T("файл отсутствует"));
        }

        private static bool ValidHash(string hash)
        {
            if (hash == null || hash.Length != 64) return false;
            foreach (char c in hash) if (!Uri.IsHexDigit(c)) return false;
            return true;
        }
    }

    public sealed class ProfileCatalog
    {
        public int format { get; set; }
        public ProfileDefinition[] profiles { get; set; }
    }

    public sealed class ProfileDefinition
    {
        public string name { get; set; }
    }

    public sealed class CliPackage
    {
        public string id { get; set; }
        public string version { get; set; }
        public object[] files { get; set; }
    }

    internal sealed class Locations
    {
        public readonly string Cli;
        public readonly string Stand;
        public readonly string Profiles;
        public readonly ManagerPreferences Preferences;
        public readonly string SharedStand;
        public readonly string Game;

        public Locations(string[] args)
        {
            var options = new Dictionary<string, string>(StringComparer.Ordinal);
            for (int i = 0; i < args.Length; i += 2)
            {
                string key = args[i];
                if ((key != "--stand" && key != "--profiles" && key != "--cli" && key != "--game" && key != "--library") ||
                    i + 1 == args.Length || String.IsNullOrWhiteSpace(args[i + 1]) ||
                    args[i + 1].StartsWith("--", StringComparison.Ordinal) || options.ContainsKey(key))
                    throw new ArgumentException(EditorText.T("Параметры --stand, --profiles, --cli, --game и --library принимают пути."));
                options.Add(key, Path.GetFullPath(args[i + 1]));
            }
            string dir = AppDomain.CurrentDomain.BaseDirectory;
            Cli = options.ContainsKey("--cli") ? options["--cli"] : Path.Combine(dir, "svs-mod-manager.exe");
            bool portable=File.Exists(Path.Combine(dir,"Planeptune.portable"));
            string workspace = portable ? (Environment.GetEnvironmentVariable("SVS_STUDIO_INSTALL_DATA") ?? dir) : null;
            for (var parent = new DirectoryInfo(dir); !portable && parent != null; parent = parent.Parent)
            {
                string candidate = Path.Combine(parent.FullName, "Эксперименты", "11797782");
                if (Directory.Exists(candidate)) { workspace = parent.FullName; break; }
            }
            var steam = options.ContainsKey("--stand") || options.ContainsKey("--profiles") ? null : FindSteamGame();
            Preferences = new ManagerPreferences(options, workspace, steam, portable);
            Game = Preferences.Get("Game");
            Stand = Preferences.Get("Stand");
            if(portable && !File.Exists(Path.Combine(Stand,".svs-test-stand")))Stand=null;
            Profiles = Preferences.Get("Profiles");
            SharedStand = Preferences.Get("Shared");
        }

        private static string FindSteamGame()
        {
            const string app = @"\Microsoft\Windows\CurrentVersion\Uninstall\Steam App 1932160";
            foreach (string branch in new[] { @"HKEY_LOCAL_MACHINE\SOFTWARE", @"HKEY_LOCAL_MACHINE\SOFTWARE\WOW6432Node" }) {
                var location = Microsoft.Win32.Registry.GetValue(branch + app, "InstallLocation", null) as string;
                if (!String.IsNullOrWhiteSpace(location) && Directory.Exists(location)) return location;
            }
            return null;
        }
    }

    internal sealed class StatusScreen
    {
        private readonly Locations paths;
        private readonly TextBlock profile, count, message, planSummary;
        private readonly ItemsControl packages, planList, conflictList, dependencyList;
        private readonly ComboBox selector;
        private readonly Button refresh, apply;
        private readonly SemaphoreSlim cliGate = new SemaphoreSlim(1);
        private string activeProfile, catalogHash;
        private CliPreview displayedPlan;
        private long previewRevision;
        private bool busy, switching, closed;

        public StatusScreen(Window window, Locations paths)
        {
            this.paths = paths;
            profile = (TextBlock)window.FindName("ProfileValue");
            count = (TextBlock)window.FindName("CountValue");
            packages = (ItemsControl)window.FindName("PackageList");
            planSummary = (TextBlock)window.FindName("PlanSummary");
            planList = (ItemsControl)window.FindName("PlanList");
            conflictList = (ItemsControl)window.FindName("ConflictList");
            dependencyList = (ItemsControl)window.FindName("DependencyList");
            refresh = (Button)window.FindName("RefreshButton");
            message = (TextBlock)window.FindName("StatusMessage");
            selector = (ComboBox)window.FindName("ProfileSelector");
            apply = (Button)window.FindName("ApplyProfileButton");
            UpdateButtons();
            window.Loaded += async delegate { await UpdateAsync(null); };
            window.Closing += delegate(object sender, System.ComponentModel.CancelEventArgs e) {
                if (switching) e.Cancel = true;
            };
            window.Closed += delegate { closed = true; };
            refresh.Click += async delegate { await UpdateAsync(null); };
            selector.SelectionChanged += async delegate { if (!busy) await PreviewAsync(); };
            apply.Click += async delegate { await UpdateAsync(displayedPlan); };
        }

        private void UpdateButtons()
        {
            refresh.IsEnabled = !busy;
            selector.IsEnabled = !busy && selector.HasItems;
            string candidate = selector.SelectedItem as string;
            apply.IsEnabled = !busy && displayedPlan != null && displayedPlan.target == candidate;
        }

        // ProcessStartInfo on .NET Framework accepts one Windows command line.
        internal static string Argument(string value)
        {
            var result = new StringBuilder("\"");
            int slashes = 0;
            foreach (char c in value)
            {
                if (c == '\\') { slashes++; continue; }
                result.Append('\\', c == '"' ? slashes * 2 + 1 : slashes);
                result.Append(c);
                slashes = 0;
            }
            return result.Append('\\', slashes * 2).Append('"').ToString();
        }

        private string RunCli(string verb, string target, string token)
        {
            string extra = target == null ? "" : " --name " + Argument(target);
            if (token != null) extra += " --expect-preview " + Argument(token);
            return Execute(paths, verb, extra);
        }

        internal static string Execute(Locations paths, string verb, string extra)
        {
            string command = verb + " --stand " + Argument(paths.Stand) + " --profiles " + Argument(paths.Profiles) + extra;
            var start = new ProcessStartInfo {
                FileName = paths.Cli, Arguments = command,
                UseShellExecute = false, CreateNoWindow = true,
                RedirectStandardOutput = true, RedirectStandardError = true,
                StandardOutputEncoding = Encoding.UTF8, StandardErrorEncoding = Encoding.UTF8
            };
            using (var child = Process.Start(start))
            {
                var output = child.StandardOutput.ReadToEndAsync();
                var error = child.StandardError.ReadToEndAsync();
                if (verb != "switch" && !child.WaitForExit(60000))
                    throw new TimeoutException(EditorText.T("Менеджер не ответил на запрос ") + verb + EditorText.T(" за 60 секунд."));
                child.WaitForExit();
                string stderr = error.GetAwaiter().GetResult().Trim();
                string stdout = output.GetAwaiter().GetResult();
                if (child.ExitCode != 0)
                {
                    if (verb == "status" && stderr == "no selected profile: use switch") return null;
                    throw new InvalidDataException(stderr.Length == 0 ? EditorText.T("Код выхода CLI ") + child.ExitCode : stderr);
                }
                return stdout;
            }
        }

        private CliStatus ReadStatus()
        {
            string data = RunCli("status", null, null);
            if (data == null) return null;
            var status = new JavaScriptSerializer { MaxJsonLength = Int32.MaxValue }.Deserialize<CliStatus>(data);
            if (status == null || String.IsNullOrWhiteSpace(status.profile) || status.active_packages == null)
                throw new InvalidDataException(EditorText.T("В ответе CLI отсутствуют профиль или список активных пакетов."));
            return status;
        }

        private List<string> ReadNames(CliStatus state, out string catalogDigest)
        {
            byte[] data = File.ReadAllBytes(Path.Combine(paths.Profiles, "profiles.json"));
            using (var hash = SHA256.Create())
                catalogDigest = BitConverter.ToString(hash.ComputeHash(data)).Replace("-", "");
            if (state != null && !String.Equals(catalogDigest, state.catalog_sha256, StringComparison.OrdinalIgnoreCase))
                throw new InvalidDataException(EditorText.T("Каталог профилей изменился во время чтения. Нажмите «Обновить»."));
            var catalog = new JavaScriptSerializer { MaxJsonLength = Int32.MaxValue }
                .Deserialize<ProfileCatalog>(Encoding.UTF8.GetString(data));
            if (catalog == null || catalog.format != 1 || catalog.profiles == null)
                throw new InvalidDataException(EditorText.T("Неизвестный формат каталога профилей."));
            var names = new List<string>();
            foreach (var item in catalog.profiles)
            {
                if (item == null || String.IsNullOrWhiteSpace(item.name) || names.Contains(item.name))
                    throw new InvalidDataException(EditorText.T("Каталог содержит пустое или повторное имя профиля."));
                names.Add(item.name);
            }
            if (state != null && !names.Contains(state.profile))
                throw new InvalidDataException(EditorText.T("Активный профиль отсутствует в каталоге."));
            return names;
        }

        private void ClearPreview(string instruction)
        {
            displayedPlan = null;
            planList.ItemsSource = null;
            conflictList.ItemsSource = null;
            dependencyList.ItemsSource = null;
            planSummary.Text = instruction;
            UpdateButtons();
        }

        private async Task PreviewAsync()
        {
            long revision = ++previewRevision;
            string target = selector.SelectedItem as string;
            ClearPreview(EditorText.T("Выберите другой профиль, чтобы увидеть изменения файлов."));
            if (target == null || target == activeProfile || closed) return;
            planSummary.Text = EditorText.T("Расчёт изменений для профиля «") + target + "»…";
            await cliGate.WaitAsync();
            try
            {
                if (closed || revision != previewRevision) return;
                string data = await Task.Run(() => RunCli("preview", target, null));
                if (closed || revision != previewRevision) return;
                var plan = new JavaScriptSerializer { MaxJsonLength = Int32.MaxValue }.Deserialize<CliPreview>(data);
                if (plan == null || plan.target != target || plan.source != activeProfile ||
                    !String.Equals(plan.catalog_sha256, catalogHash, StringComparison.OrdinalIgnoreCase) ||
                    plan.applicable == null || plan.conflicts == null || plan.dependency_issues == null || plan.changes == null)
                    throw new InvalidDataException(EditorText.T("План не соответствует текущим профилям. Нажмите «Обновить»."));
                if (plan.applicable == false)
                {
                    if (plan.token != null || plan.changes.Length != 0)
                        throw new InvalidDataException(EditorText.T("CLI вернул противоречивый план смены профиля."));
                    var conflicts = new List<ConflictRow>();
                    foreach (var conflict in plan.conflicts) conflicts.Add(new ConflictRow(conflict));
                    var issues = new List<DependencyRow>();
                    foreach (var issue in plan.dependency_issues) issues.Add(new DependencyRow(issue));
                    conflictList.ItemsSource = conflicts;
                    dependencyList.ItemsSource = issues;
                    planSummary.Text = EditorText.T("Профиль «") + target + EditorText.T("» нельзя применить.");
                    if (conflicts.Count > 0) planSummary.Text += EditorText.T(" Несколько пакетов занимают один путь.");
                    else if (issues.Count == 0) planSummary.Text += EditorText.T(" Для профиля нет утверждённого плана.");
                    return;
                }
                if (String.IsNullOrWhiteSpace(plan.token) || plan.conflicts.Length != 0 || plan.dependency_issues.Length != 0)
                    throw new InvalidDataException(EditorText.T("CLI не подтвердил возможность применения плана."));
                var rows = new List<PlanRow>();
                foreach (var change in plan.changes) rows.Add(new PlanRow(change));
                planList.ItemsSource = rows;
                planSummary.Text = (plan.source ?? EditorText.T("Без профиля")) + " → " + target + EditorText.T(" · Файлов: ") + rows.Count;
                displayedPlan = plan;
                UpdateButtons();
            }
            catch (Exception ex)
            {
                if (!closed && revision == previewRevision)
                    ClearPreview(EditorText.T("Не удалось получить план. ") + ex.Message);
            }
            finally { cliGate.Release(); }
        }

        private async Task UpdateAsync(CliPreview plan)
        {
            if (busy || closed || (plan != null && (plan != displayedPlan || plan.target != selector.SelectedItem as string))) return;
            if(plan!=null && plan.changes!=null) {
                var files=new List<string>();
                foreach(var change in plan.changes)
                    if(change.action!="remove" && System.Text.RegularExpressions.Regex.IsMatch(change.path,
                        @"\.(dll|exe|sys|asi|com|bat|cmd|ps1|psm1|scr|msi|ocx|pyd|jar|vbs|vbe|js|jse|wsf|hta|lnk|py|pyc|lua|cs|csx|wasm|sh)$",
                        System.Text.RegularExpressions.RegexOptions.IgnoreCase|System.Text.RegularExpressions.RegexOptions.CultureInvariant))
                        files.Add(change.path);
                if(!ModEntry.ConfirmCode(Window.GetWindow(selector),new[]{new ModEntry{id=plan.target,code_paths=files.ToArray()}},true))return;
            }
            string target = plan == null ? null : plan.target;
            busy = true;
            switching = plan != null;
            ++previewRevision;
            if (switching) UpdateButtons();
            else ClearPreview(EditorText.T("Чтение состояния стенда…"));
            packages.Tag = false;
            message.Text = switching ? EditorText.T("Переключение на ") + target + "…" : EditorText.T("Чтение состояния стенда…");
            string switchError = null;
            await cliGate.WaitAsync();
            try
            {
                if (switching)
                {
                    try { await Task.Run(() => RunCli("switch", target, plan.token)); }
                    catch (Exception ex) { switchError = EditorText.T("Не удалось переключить профиль. ") + ex.Message; }
                }
                // Re-read even on failure: the CLI may have recovered or rolled back a transaction.
                var state = await Task.Run(() => ReadStatus());
                string digest = null;
                var names = await Task.Run(() => ReadNames(state, out digest));
                if (closed) return;
                catalogHash = digest;
                activeProfile = state == null ? null : state.profile;
                selector.ItemsSource = names;
                selector.SelectedItem = activeProfile;
                var rows = new List<PackageRow>();
                var seen = new HashSet<string>(StringComparer.Ordinal);
                foreach (var p in state == null ? new CliPackage[0] : state.active_packages)
                {
                    if (p == null || String.IsNullOrWhiteSpace(p.id) || String.IsNullOrWhiteSpace(p.version) ||
                        p.files == null || !seen.Add(p.id))
                        throw new InvalidDataException(EditorText.T("В списке CLI обнаружена неполная или повторная запись пакета."));
                    rows.Add(new PackageRow { Id = p.id, Version = p.version, FileCount = p.files.Length });
                }
                profile.Text = activeProfile ?? EditorText.T("Не выбран");
                count.Text = state == null ? "—" : rows.Count.ToString(CultureInfo.CurrentCulture);
                packages.ItemsSource = rows;
                packages.Tag = state != null;
                ClearPreview(activeProfile == null ? EditorText.T("Выберите профиль, чтобы увидеть изменения файлов.") :
                    EditorText.T("Выберите другой профиль, чтобы увидеть изменения файлов."));
                if (switching && activeProfile != target && switchError == null)
                    switchError = EditorText.T("CLI не подтвердил выбор профиля «") + target + "».";
                message.Text = switchError ?? (state == null ? EditorText.T("Выберите профиль и нажмите «Применить».") :
                    EditorText.T("Обновлено в ") + DateTime.Now.ToString("HH:mm:ss"));
                message.ToolTip = switchError ?? paths.Stand;
            }
            catch (Exception ex)
            {
                if (closed) return;
                IssueReport.Record(IssueReport.Area.Profiles,ex);
                activeProfile = null;
                catalogHash = null;
                ClearPreview(EditorText.T("Для расчёта плана обновите состояние стенда."));
                selector.ItemsSource = null;
                packages.Tag = false;
                packages.ItemsSource = null;
                count.Text = "—";
                profile.Text = "—";
                message.Text = (switchError == null ? "" : switchError + " ") + EditorText.T("Не удалось прочитать состояние. ") + ex.Message;
                message.ToolTip = message.Text;
            }
            finally
            {
                cliGate.Release();
                busy = false;
                switching = false;
                if (!closed) UpdateButtons();
            }
        }
    }

    internal static class Program
    {
        internal static void EnableLongPaths()
        {
            AppContext.SetSwitch("Switch.System.IO.UseLegacyPathHandling",false);
            AppContext.SetSwitch("Switch.System.IO.BlockLongPaths",false);
        }

        [STAThread]
        private static int Main(string[] args)
        {
            AppContext.SetSwitch("Switch.System.Windows.DoNotScaleForDpiChanges",false);
            EnableLongPaths();
            var launch=Stopwatch.StartNew();
            try
            {
                string dir=AppDomain.CurrentDomain.BaseDirectory;
                string data=null;
                if(File.Exists(Path.Combine(dir,"Planeptune.portable"))){
                    data=Environment.GetEnvironmentVariable("SVS_STUDIO_INSTALL_DATA");
                    var version=new DirectoryInfo(dir);
                    if(String.IsNullOrEmpty(data) && version.Parent!=null &&
                       System.Text.RegularExpressions.Regex.IsMatch(version.Name,@"^v-[a-f0-9]{16}$") &&
                       File.Exists(Path.Combine(version.Parent.FullName,"active-version.txt"))){
                        data=Path.Combine(version.Parent.FullName,"UserData");
                        Environment.SetEnvironmentVariable("SVS_STUDIO_INSTALL_DATA",data);
                    }
                    if(String.IsNullOrEmpty(Environment.GetEnvironmentVariable("SVS_EDITOR_LANGUAGE_FILE")))
                        Environment.SetEnvironmentVariable("SVS_EDITOR_LANGUAGE_FILE",Path.Combine(data??Path.Combine(dir,"UserData"),"editor-language.txt"));
                }
                var paths = new Locations(args);
                if(!paths.Preferences.PrepareInstalled(data, message=>MessageBox.Show(message,"Planeptune Studio",
                    MessageBoxButton.YesNoCancel,MessageBoxImage.Question,MessageBoxResult.Cancel)))return 0;
                if(data!=null) paths=new Locations(args);
                var app = new Application{ShutdownMode=ShutdownMode.OnExplicitShutdown};
                StudioTheme.Install(app);
                StudioTheme.ApplyMode(paths.Preferences.Get("theme")=="dark");
                EditorRuntime.Configure(paths);
                if(FirstMod.Needed(paths)){
                    if(!FirstMod.Show(null,paths))return 0;
                    paths=new Locations(args);
                    EditorRuntime.Configure(paths);
                }
                if(FixRequirement.Required){
                    string ver;
                    string reason=FixRequirement.Inspect(paths.Game,EditorText.English,out ver);
                    if(reason!=null){
                        bool en=EditorText.English;
                        if(MessageBox.Show(reason+"\n"+(paths.Game??"")+"\n\n"+FixRequirement.Guide(en)+"\n"+FixRequirement.Release+
                            (en?"\nRestart Studio Setup to change the game folder.\n\nOpen the GitHub release page?":
                            "\nДля смены папки игры откройте установщик Studio повторно.\n\nОткрыть страницу релиза на GitHub?"),
                            "Planeptune Studio · SVS Fix",MessageBoxButton.YesNo,MessageBoxImage.Warning)==MessageBoxResult.Yes){
                            try{System.Diagnostics.Process.Start(new System.Diagnostics.ProcessStartInfo(FixRequirement.Release){UseShellExecute=true});}
                            catch(Exception){MessageBox.Show(FixRequirement.Release,"SVS Fix · Frenodin");}
                        }
                        return 2;
                    }
                }
                using (var stream = Assembly.GetExecutingAssembly().GetManifestResourceStream("MainWindow.xaml"))
                {
                    var window = (Window)XamlReader.Load(stream);
                    app.MainWindow=window;
                    app.ShutdownMode=ShutdownMode.OnLastWindowClose;
                    EditorText.Apply(window);
                    Action firstMod=delegate{FirstMod.Show(window,paths);};
                    Action course=delegate{
                        var selection=FirstSteps.Choose(window,paths.Preferences);
                        if(selection!=null){GameEditor.Show(window,paths,selection);EditorText.Apply(window);}
                    };
                    ((Button)window.FindName("FirstStepsButton")).Click+=delegate{course();};
                    StudioGuide.Attach(window,course,FixRequirement.Required?firstMod:null);
                    StudioMonitor.Attach(window);
                    ModLibrary.AttachRecovery(window, paths);
                    new SettingsPage(window, paths, null);
                    new ModsPage(window, paths);
                    var editorButton = (Button)window.FindName("GameEditorButton");
                    editorButton.Click += delegate {
                        GameEditor.Show(window, paths);
                        EditorText.Apply(window);
                    };
                    if (paths.Stand != null) new StatusScreen(window, paths);
                    else {
                        ((FrameworkElement)window.FindName("ProfileContent")).Visibility = Visibility.Collapsed;
                        if(FixRequirement.Required){
                            window.Width=775;window.Height=490;
                            string version;
                            FixRequirement.Inspect(paths.Game,EditorText.English,out version);
                            ((TextBlock)window.FindName("StarterFix")).Text="SvS Fix  "+version;
                            ((FrameworkElement)window.FindName("Starter")).Visibility=Visibility.Visible;
                            ((Button)window.FindName("StarterLesson")).Click+=delegate{firstMod();};
                            foreach(var key in new[]{"StarterScripts","StarterModules","StarterGuide"}){
                                string action=key;
                                ((Button)window.FindName(key)).Click+=delegate{
                                    try{
                                        var folder=Path.Combine(dir,"SDK",action=="StarterModules"?"Runtime":"Lua");
                                        if(action=="StarterGuide"){
                                            string guide=Path.Combine(folder,"README.md");
                                            if(EditorText.English || !File.Exists(guide))guide=Path.Combine(folder,"README.en.md");
                                            Process.Start(new ProcessStartInfo(Path.Combine(Environment.SystemDirectory,"notepad.exe"),StatusScreen.Argument(guide)){UseShellExecute=false});
                                        }
                                        else Process.Start(new ProcessStartInfo(folder){UseShellExecute=true});
                                    }catch(Exception e){MessageBox.Show(window,e.Message,"Planeptune Studio");}
                                };
                            }
                        }
                        ((FrameworkElement)window.FindName("StatusMessage")).Visibility = Visibility.Collapsed;
                    }
                    window.ContentRendered+=delegate{if(launch.IsRunning){launch.Stop();StudioTiming.Manager=launch.ElapsedMilliseconds;}};
                    return app.Run(window);
                }
            }
            catch (Exception ex)
            {
                MessageBox.Show(ex.GetBaseException().Message, "Planeptune Studio", MessageBoxButton.OK, MessageBoxImage.Error);
                return 1;
            }
        }
    }
}

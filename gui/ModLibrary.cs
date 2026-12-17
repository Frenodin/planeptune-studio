using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.IO;
using System.Linq;
using System.Reflection;
using System.Text;
using System.Threading.Tasks;
using System.Web.Script.Serialization;
using System.Windows;
using System.Windows.Automation;
using System.Windows.Controls;
using System.Windows.Input;
using System.Windows.Markup;
using Microsoft.Win32;

namespace Svs.ModManager
{
    public sealed class LibraryPackage : ModEntry
    {
        public string sha256 { get; set; }
        public int files { get; set; }
        public string[] paths { get; set; }
        public bool active { get; set; }
        public bool disabled { get; set; }
        public string Membership { get { return EditorText.T(active ? "В профиле" : disabled ? "Отключён" : "В библиотеке"); } }
        public string AccessibleName { get { return id + " " + version + " · " + Membership; } }
    }
    internal sealed class LibraryResult
    {
        public string settings_revision {get;set;}
        public DiskSpace space {get;set;}
        public string SpaceText {get{return space==null?"":Environment.NewLine+space.Describe();}}
        public DeltaInfo update { get; set; }
        public string profile { get; set; }
        public string token { get; set; }
        public string approval { get; set; }
        public string[] profiles { get; set; }
        public string[] exports { get; set; }
        public LibraryPackage[] packages { get; set; }
        public int active_count { get; set; }
        public int unresolved { get; set; }
        public string[] carried_fields { get; set; }
        public string CarryHint { get {return carried_fields==null || carried_fields.Length==0?"":(EditorText.English?"    ·    Field choices kept — ":"    ·    Перенесено решений по полям — ")+carried_fields.Length;} }
        public Dictionary<string,string> choices { get; set; }
        public int new_objects { get; set; }
        public long payload_bytes { get; set; }
        public long added_bytes { get; set; }
        public LibraryJournal journal { get; set; }
        public string[] releases { get; set; }
        public string[] transactions { get; set; }
        public int library_count { get; set; }
        public int cache_count { get; set; }
        public long library_bytes { get; set; }
        public long cache_bytes { get; set; }
        public long total_bytes { get; set; }
        public long history_bytes { get; set; }
        public long total_history_bytes { get; set; }
        public long shared_backup_bytes { get; set; }
        public long shared_backup_objects { get; set; }
        public bool same_library { get; set; }
        public bool changed { get; set; }
        public bool restored { get; set; }
    }
    internal sealed class LibraryJournal
    {
        public string state { get; set; }
        public string transaction { get; set; }
        public LibrarySelection selection { get; set; }
        public int created_files { get; set; }
    }
    internal sealed class LibrarySelection
    {
        public string profile { get; set; }
        public string settings_revision {get;set;}
        public Dictionary<string,string> packages { get; set; }
        public Dictionary<string,string> choices { get; set; }
    }
    internal sealed partial class ModLibrary
    {
        private readonly Window window;
        private readonly string cli, store, exportParent, stand;
        private readonly ComboBox profiles;
        private readonly ListView packages;
        private readonly TextBox paths, output, name;
        private LibraryResult current, deployment;
        private LibraryResult reviewedImport,reviewedFile;
        private string dependencyPlan;
        private string cleanupToken, token, fileToken, lastExport;
        private bool busy;

        private T UI<T>(string id) where T : FrameworkElement { return (T)window.FindName(id); }
        private string Label(string key, params object[] args) {
            return String.Format((string)window.FindResource("Text.Library" + key), args);
        }
        private void On(string id, RoutedEventHandler action) { UI<Button>(id).Click += action; }
        private string DefaultOutput(string parent) { return Path.Combine(parent, "Profile-" + DateTime.Now.ToString("yyyyMMdd-HHmmss-fff")); }
        public void Show() { window.ShowDialog(); }

        public ModLibrary(Window owner, string cliPath, string libraryPath, string exportDirectory, string editorStand, bool focusStand = false, string initialPackage = null)
        {
            cli = cliPath; store = libraryPath; exportParent = exportDirectory; stand = editorStand;
            using (var stream = Assembly.GetExecutingAssembly().GetManifestResourceStream("ModLibrary.xaml"))
                window = (Window)XamlReader.Load(stream);
            EditorText.Apply(window);
            window.Owner = owner;
            window.MaxWidth = SystemParameters.WorkArea.Width;
            window.MaxHeight = SystemParameters.WorkArea.Height;
            profiles = UI<ComboBox>("LibraryProfiles");
            packages = UI<ListView>("LibraryPackages");
            packages.SizeChanged += delegate(object sender, SizeChangedEventArgs e) {
                if (!e.WidthChanged) return;
                var columns = ((GridView)packages.View).Columns;
                double occupied = SystemParameters.VerticalScrollBarWidth + 4;
                for (int i=0; i<columns.Count; i++) if (i!=2)
                    occupied += Double.IsNaN(columns[i].Width) ? columns[i].ActualWidth : columns[i].Width;
                columns[2].Width = Math.Max(126, Math.Floor(e.NewSize.Width - occupied));
            };
            paths = UI<TextBox>("LibraryPaths");
            name = UI<TextBox>("LibraryName");
            output = UI<TextBox>("LibraryOutput");
            output.Text = DefaultOutput(exportParent);
            SetupDelta();
            foreach(string key in new[]{"LibraryPicture","LibraryResetPicture"}) On(key,delegate {
                try {
                    if(ModEntry.Choose(window,store,packages.SelectedItem as LibraryPackage,key=="LibraryResetPicture")){
                        ModEntry.Pictures(store,current.packages);
                        packages.Items.Refresh();
                    }
                } catch(Exception ex){ShowState("error",ex.Message);}
            });
            foreach(string key in new[]{"LibraryCopy","LibraryNumber"}) On(key,delegate {
                var entry=packages.SelectedItem as LibraryPackage;
                if(entry!=null)try { Clipboard.SetText(key=="LibraryNumber"?entry.Number:entry.id); }
                catch(Exception ex){ ShowState("error",ex.Message); }
            });
            On("LibraryBack", delegate { window.Close(); });
            On("LibraryNew", delegate {
                var form = UI<WrapPanel>("LibraryNewForm");
                form.Visibility = form.IsVisible ? Visibility.Collapsed : Visibility.Visible;
                if (form.IsVisible) name.Focus();
            });
            On("LibraryCreate", async delegate { await Perform("create", name.Text.Trim()); });
            profiles.SelectionChanged += async delegate {
                var selected = profiles.SelectedItem as string;
                if (!busy && current != null && selected != null && selected != current.profile)
                    await Perform("select", selected);
            };
            UI<Button>("LibraryQueue").Content=EditorText.English?"Import queue…":"Очередь импорта…";
            On("LibraryQueue",async delegate{
                if(busy || current==null)return;
                ResetPreview();CloseFileForm();ResetCleanup();
                busy=true;
                try{new ImportQueue(this,current).Show();}
                catch(Exception e){ShowState("error",e.GetBaseException().Message);}
                finally{busy=false;}
                await Perform("status",current.profile);
            });
            UI<Button>("LibraryTrust").Content=EditorText.English?"Trust…":"Доверие…";
            On("LibraryTrust",ReviewTrust);
            UI<Button>("LibraryDiagnose").Content=EditorText.English?"Find a conflict…":"Найти конфликт…";
            On("LibraryDiagnose",async delegate{
                if(busy || current==null)return;
                ResetPreview();CloseFileForm();ResetCleanup();
                busy=true;
                try{new Diagnosis(this,await Read("status",current.profile,new string[0])).Show();}
                catch(Exception e){ShowState("error",e.GetBaseException().Message);}
                finally{busy=false;}
                await Perform("status",current.profile);
            });
            On("LibraryBrowse", async delegate {
                var dialog = new OpenFileDialog { Filter = "Planeptune Studio (*.svsmod, *.svsdelta, profile.svschoices.json)|*.svsmod;*.svsdelta;profile.svschoices.json", Multiselect = true };
                if (dialog.ShowDialog(window) == true) {
                    paths.Text = String.Join(Environment.NewLine, dialog.FileNames);
                    await Perform("preview", null, InputPaths());
                }
            });
            On("LibraryPreview", async delegate { await Perform("preview", null, InputPaths()); });
            On("LibraryImport", async delegate {
                await Perform("import", null, new[] { "--expect", token }.Concat(InputPaths()).ToArray());
            });
            On("LibraryAdd", async delegate { await ChangePackage("add"); });
            On("LibraryEditFile", delegate {
                CloseDelta();
                var form = UI<StackPanel>("LibraryFileForm");
                if (form.Visibility == Visibility.Visible) { CloseFileForm(); return; }
                var row = (LibraryPackage)packages.SelectedItem;
                var entries = UI<ComboBox>("LibraryFilePath");
                entries.ItemsSource = row.paths;
                entries.SelectedIndex = row.paths.Length == 1 ? 0 : -1;
                var prefix = row.version.Substring(0, row.version.LastIndexOf('.') + 1);
                ulong next = UInt64.Parse(row.version.Substring(prefix.Length));
                string candidate = "";
                while (next < UInt64.MaxValue) {
                    var release = prefix + (++next).ToString();
                    if (!current.packages.Any(p => p.id == row.id && p.version == release)) { candidate = release; break; }
                }
                UI<TextBox>("LibraryVersion").Text = candidate;
                form.Visibility = Visibility.Visible;
                entries.Focus();
                form.UpdateLayout();
                form.BringIntoView();
            });
            On("LibraryFileBrowse", delegate {
                var dialog = new OpenFileDialog();
                if (dialog.ShowDialog(window) == true) UI<TextBox>("LibraryReplacement").Text = dialog.FileName;
            });
            On("LibraryFilePreview", async delegate { await UpdateFile(false); });
            On("LibraryFilePublish", async delegate { await UpdateFile(true); });
            UI<ComboBox>("LibraryFilePath").SelectionChanged += delegate { ResetFilePreview(); };
            UI<TextBox>("LibraryVersion").TextChanged += delegate { ResetFilePreview(); };
            UI<TextBox>("LibraryReplacement").TextChanged += delegate { ResetFilePreview(); };
            On("LibraryRemove", async delegate { await ChangePackage("remove"); });
            On("LibraryVerify", async delegate { await Perform("verify", null); });
            RoutedEventHandler invalidate = delegate { ResetCleanup(); Buttons(); };
            foreach (var key in cleanScopes) {
                var choice = UI<CheckBox>("LibraryClean" + key);
                choice.Checked += invalidate;
                choice.Unchecked += invalidate;
            }
            On("LibraryCleanPreview", async delegate { await Perform("cleanup-preview", null, CleanupArgs()); });
            On("LibraryCleanApply", async delegate {
                if (cleanupToken != null) await Perform("cleanup", null, CleanupArgs().Concat(new[]{"--expect", cleanupToken}).ToArray());
            });
            UI<Button>("LibrarySpaceCheck").Content=EditorText.English?"Check disk space":"Рассчитать место";
            On("LibrarySpaceCheck",async delegate{await Perform("apply-preview",current.profile);});
            On("LibraryStandRefresh", async delegate { await Perform("stand-status", null); });
            On("LibraryStandApply", async delegate { await Perform("apply", null); });
            On("LibraryStandRollback", async delegate {
                var journal = deployment.journal;
                await Perform("rollback", journal.selection.profile, "--expect", journal.transaction);
            });
            On("LibraryChooseFolder", delegate {
                using (var chooser = new System.Windows.Forms.FolderBrowserDialog { Description = Label("ChooseFolder") }) {
                    if (chooser.ShowDialog(new WindowHandle(window)) == System.Windows.Forms.DialogResult.OK)
                        output.Text = DefaultOutput(chooser.SelectedPath);
                }
            });
            On("LibraryExport", async delegate { await Perform("export", null, "--output", output.Text.Trim()); });
            On("LibraryShowFolder", delegate {
                if (Directory.Exists(lastExport))
                    Process.Start(new ProcessStartInfo("explorer.exe", StatusScreen.Argument(lastExport)) { UseShellExecute = false });
            });
            paths.TextChanged += delegate { ResetPreview(); Buttons(); };
            packages.SelectionChanged += delegate { CloseDelta(); CloseFileForm(); Buttons(); };
            name.TextChanged += delegate { Buttons(); };
            output.TextChanged += delegate { Buttons(); };
            window.ContentRendered += async delegate {
                await Perform("status", null);
                if (initialPackage != null) {
                    paths.Text = initialPackage;
                    await Perform("preview", null, InputPaths());
                }
                if (focusStand) UI<Button>("LibraryStandApply").BringIntoView();
            };
            window.Closing += delegate(object sender, System.ComponentModel.CancelEventArgs e) { e.Cancel = busy; };
            window.PreviewKeyDown += delegate(object sender, KeyEventArgs e) {
                if (e.Key == Key.Escape && !busy) { e.Handled = true; window.Close(); }
            };
            Buttons();
        }
        private sealed class WindowHandle : System.Windows.Forms.IWin32Window {
            public IntPtr Handle { get; private set; }
            public WindowHandle(Window window) { Handle = new System.Windows.Interop.WindowInteropHelper(window).Handle; }
        }
        private string[] InputPaths() {
            return paths.Text.Split(new[] { '\r', '\n' }, StringSplitOptions.RemoveEmptyEntries)
                .Select(p => p.Trim().Trim('"')).Where(p => p.Length != 0).ToArray();
        }
        private static readonly string[] cleanScopes = { "Cache", "Orphans", "History", "Unused" };
        private string[] CleanupArgs() {
            return cleanScopes.Where(k => UI<CheckBox>("LibraryClean" + k).IsChecked == true)
                .Select(k => k.ToLowerInvariant()).ToArray();
        }
        private void ResetCleanup() {
            cleanupToken = null;
            UI<Button>("LibraryCleanApply").Visibility = Visibility.Collapsed;
            UI<TextBox>("LibraryCleanList").Visibility = Visibility.Collapsed;
        }
        private void CleanupReport(string action, LibraryResult result) {
            var box = UI<TextBox>("LibraryCleanList");
            var total = Label(action == "cleanup" ? "CleanDone" : "CleanTotal", ModDisplay.Size(result.total_bytes));
            var lines = new List<string> {
                total, Label("CleanRow", Label("CleanStore"), result.library_count, ModDisplay.Size(result.library_bytes)),
                Label("CleanRow", Label("CleanCache"), result.cache_count, ModDisplay.Size(result.cache_bytes)),
                Label("CleanRow", Label("CleanHistory"), result.transactions.Length, ModDisplay.Size(result.history_bytes))
            };
            lines.AddRange(result.releases);
            lines.AddRange(result.transactions);
            box.Text = String.Join(Environment.NewLine, lines);
            box.Visibility = Visibility.Visible;
            box.ScrollToHome();
            if (action == "cleanup-preview" && result.total_bytes > 0) {
                cleanupToken = result.token;
                UI<Button>("LibraryCleanApply").Visibility = Visibility.Visible;
            }
            ShowState(action, total);
            UI<Button>("LibraryCleanPreview").BringIntoView();
        }
        private void Buttons() {
            var row = packages.SelectedItem as LibraryPackage;
            bool ready = current != null && !busy;
            UI<Button>("LibraryCleanPreview").IsEnabled = ready && CleanupArgs().Length > 0;
            UI<Button>("LibraryCreate").IsEnabled = !busy && name.Text.Trim().Length != 0;
            UI<Button>("LibraryPreview").IsEnabled = ready && InputPaths().Length != 0;
            UI<Button>("LibraryQueue").IsEnabled=ready;
            UI<Button>("LibraryImport").IsEnabled = ready && token != null;
            UI<Button>("LibraryPicture").IsEnabled = UI<Button>("LibraryResetPicture").IsEnabled = ready && row != null;
            UI<Button>("LibraryNumber").IsEnabled = ready && row != null && row.Number!="—";
            UI<Button>("LibraryCopy").IsEnabled = ready && row != null;
            UI<Button>("LibraryAdd").IsEnabled = ready && row != null && !row.active;
            UI<Button>("LibraryAdd").Content = Label(ready && row != null && !row.active &&
                current.packages.Any(p => p.active && p.id == row.id) ? "SwitchRelease" : "Add");
            bool editable = ready && row != null && row.active && row.paths != null && row.paths.Length > 0;
            UI<Button>("LibraryEditFile").IsEnabled = editable;
            UI<Button>("LibraryDelta").IsEnabled = ready && row!=null;
            UI<Button>("LibraryDeltaBuild").IsEnabled=ready && row!=null && DeltaFrom.SelectedItem!=null && !String.IsNullOrWhiteSpace(DeltaOutput.Text);
            UI<Button>("LibraryFilePreview").IsEnabled = editable && UI<ComboBox>("LibraryFilePath").SelectedIndex >= 0 &&
                UI<TextBox>("LibraryVersion").Text.Trim().Length != 0 && UI<TextBox>("LibraryReplacement").Text.Trim().Length != 0;
            UI<Button>("LibraryFilePublish").IsEnabled = editable && fileToken != null;
            UI<Button>("LibraryRemove").IsEnabled = ready && row != null && (row.active || row.disabled);
            UI<Button>("LibraryVerify").IsEnabled = ready && current.active_count != 0 && current.unresolved == 0;
            var journal = deployment == null ? null : deployment.journal;
            UI<Button>("LibraryTrust").IsEnabled=ready && row!=null;
            var restricted=ready?current.packages.FirstOrDefault(x=>x.active && x.policy!=null && x.policy.Restricted):null;
            string reason=restricted==null?null:restricted.id+" · "+restricted.policy.Label+(EditorText.English?" · Open Trust":" · Откройте «Доверие»");
            UI<Button>("LibraryStandApply").ToolTip=UI<Button>("LibraryDiagnose").ToolTip=reason;
            UI<Button>("LibraryDiagnose").IsEnabled=restricted==null && ready && current.active_count>0 && journal!=null &&
                (journal.state=="idle" || journal.state=="rolled_back");
            bool owns = journal != null && journal.selection != null && deployment.same_library;
            bool same = ready && owns && journal.selection.profile == current.profile &&
                journal.selection.settings_revision == current.settings_revision &&
                (journal.selection.choices ?? new Dictionary<string,string>()).OrderBy(p => p.Key)
                    .SequenceEqual((current.choices ?? new Dictionary<string,string>()).OrderBy(p => p.Key)) &&
                journal.selection.packages.Count == current.active_count && current.packages.Where(p => p.active)
                .All(p => journal.selection.packages.ContainsKey(p.id) && journal.selection.packages[p.id] == p.sha256);
            UI<Button>("LibraryStandApply").IsEnabled = restricted==null && ready && current.unresolved == 0 && current.active_count > 0 && journal != null &&
                (journal.state == "idle" || journal.state == "rolled_back" || (journal.state == "applied" && same));
            UI<Button>("LibrarySpaceCheck").IsEnabled=UI<Button>("LibraryStandApply").IsEnabled;
            if(standShort)UI<Button>("LibraryStandApply").IsEnabled=false;
            UI<Button>("LibraryStandRollback").IsEnabled = !busy && owns && (journal.state == "applied" || journal.state == "interrupted");
            UI<Button>("LibraryExport").IsEnabled = ready && current.unresolved == 0 && current.active_count != 0 && !String.IsNullOrWhiteSpace(output.Text)
                && !String.Equals(output.Text.Trim(), lastExport, StringComparison.OrdinalIgnoreCase);
        }
        private async Task ChangePackage(string action) {
            var row = packages.SelectedItem as LibraryPackage;
            if(row==null)return;
            if(action=="remove"){
                var args=ModsPage.ReviewRemoval(window,cli,store,current.profile,action,row.sha256);
                if(args!=null)await Perform(action,current.profile,args);
            }else await Perform(action,null,row.sha256);
        }
        private void ResetFilePreview() {
            reviewedFile=null;
            fileToken = null;
            UI<TextBlock>("LibraryFileEstimate").Text = "";
            Buttons();
        }
        private void CloseFileForm() {
            UI<StackPanel>("LibraryFileForm").Visibility = Visibility.Collapsed;
            UI<TextBox>("LibraryReplacement").Clear();
            ResetFilePreview();
        }
        private async Task UpdateFile(bool publish) {
            var row = packages.SelectedItem as LibraryPackage;
            if (row == null || !row.active || (publish && fileToken == null)) return;
            var args = new List<string> { row.sha256, UI<TextBox>("LibraryVersion").Text.Trim(),
                (string)UI<ComboBox>("LibraryFilePath").SelectedItem,
                UI<TextBox>("LibraryReplacement").Text.Trim().Trim('"') };
            if (publish) { args.Add("--expect"); args.Add(fileToken); }
            await Perform(publish ? "update-file" : "preview-file", null, args.ToArray());
        }
        private void ResetPreview() {
            reviewedImport=null;
            dependencyPlan=null;
            token = null;
            UI<TextBlock>("LibraryEstimate").Visibility = Visibility.Collapsed;
        }
        private void ShowState(string action, string message) {
            var status = UI<TextBlock>("LibraryStatus");
            status.Text = message;
            AutomationProperties.SetItemStatus(status, action);
        }
        private void StandInfo(LibraryResult value) {
            ResetStandSpace();
            deployment = value;
            var journal = value.journal;
            string message;
            if (journal.state == "idle") message = Label("StandIdle");
            else if (journal.state == "rolled_back") message = Label("StandRestored", ModDisplay.Size(value.history_bytes));
            else if (!value.same_library || journal.selection == null) message = Label("StandForeign");
            else if (journal.state == "interrupted") message = Label("StandInterrupted", journal.selection.profile);
            else message = Label("StandActive", journal.selection.profile, journal.created_files, ModDisplay.Size(value.history_bytes));
            if (value.shared_backup_objects > 0)
                message += Environment.NewLine + Label("StandStorage", ModDisplay.Size(value.total_history_bytes), value.shared_backup_objects, ModDisplay.Size(value.shared_backup_bytes));
            UI<TextBlock>("LibraryStandInfo").Text = message;
            UI<TextBlock>("LibraryStandInfo").ToolTip = stand;
        }
        private async Task RefreshStand() {
            try { StandInfo(await Read("stand-status", null, new[] {"--stand", stand})); }
            catch (Exception e) {
                deployment = null;
                UI<TextBlock>("LibraryStandInfo").Text = Label("StandUnavailable") + " " + e.GetBaseException().Message;
            }
        }
        private Task<LibraryResult> Read(string action, string profile, string[] arguments) {
            return Request<LibraryResult>(cli, store, action, profile, arguments);
        }
        internal static void AttachRecovery(Window owner, Locations paths) {
            string stand = paths.SharedStand;
            if (String.IsNullOrEmpty(stand) || !Directory.Exists(stand.TrimEnd('\\','/') + ".library-history")) return;
            var body = (FrameworkElement)owner.FindName("PageBody");
            var panel = (Border)owner.FindName("RecoveryPanel");
            var message = (TextBlock)owner.FindName("RecoveryMessage");
            var retry = (Button)owner.FindName("RecoveryRetry");
            RoutedEventHandler check = async delegate {
                body.IsEnabled = false;
                panel.Visibility = Visibility.Visible;
                retry.Visibility = Visibility.Collapsed;
                message.Text = (string)owner.FindResource("Text.RecoveryCheck");
                AutomationProperties.SetItemStatus(message, "checking");
                try {
                    var result = await Request<LibraryResult>(paths.Cli, paths.Preferences.Get("Library"),
                        "recover", null, "--stand", stand);
                    if (!result.changed) {
                        message.Text = "";
                        panel.Visibility = Visibility.Collapsed;
                    } else {
                        message.Text = result.restored ?
                            String.Format((string)owner.FindResource("Text.RecoveryDone"), result.journal.selection.profile) :
                            (string)owner.FindResource("Text.RecoveryDraft");
                    }
                    AutomationProperties.SetItemStatus(message, result.restored ? "restored" : result.changed ? "cleaned" : "ready");
                } catch (Exception ex) {
                    message.Text = String.Format((string)owner.FindResource("Text.RecoveryError"), ex.GetBaseException().Message);
                    AutomationProperties.SetItemStatus(message, "error");
                    retry.Visibility = Visibility.Visible;
                } finally {
                    body.IsEnabled = true;
                }
            };
            owner.Loaded += check;
            retry.Click += check;
        }
        internal static Task<T> Request<T>(string cli, string store, string action, string profile, params string[] arguments) {
            return RequestWithStop<T>(cli,store,action,profile,System.Threading.CancellationToken.None,arguments);
        }
        internal static async Task<T> RequestWithStop<T>(string cli,string store,string action,string profile,System.Threading.CancellationToken stop,params string[] arguments) {
            try{
                var value=await ExecuteRequest<T>(cli,store,action,profile,stop,arguments).ConfigureAwait(false);
                IssueReport.Event(false,action,null);
                return value;
            }catch(Exception e){IssueReport.Event(false,action,e);throw;}
        }
        static async Task<T> ExecuteRequest<T>(string cli,string store,string action,string profile,System.Threading.CancellationToken stop,string[] arguments) {
            stop.ThrowIfCancellationRequested();
            var args = new List<string> { "library", action, "--library", store };
            if (profile != null) { args.Add("--profile"); args.Add(profile); }
            if(stop.CanBeCanceled)args.Add("--cancel-stdin");
            args.AddRange(arguments);
            var info = new ProcessStartInfo(cli, String.Join(" ", args.Select(StatusScreen.Argument))) {
                UseShellExecute = false, CreateNoWindow = true, RedirectStandardOutput = true, RedirectStandardError = true,
                StandardOutputEncoding = Encoding.UTF8, StandardErrorEncoding = Encoding.UTF8
            };
            info.RedirectStandardInput=stop.CanBeCanceled;
            using (var process = Process.Start(info))
            using (stop.Register(delegate{
                try{process.StandardInput.Close();}catch(IOException){}catch(InvalidOperationException){}
            })) {
                var stdout = process.StandardOutput.ReadToEndAsync();
                var stderr = process.StandardError.ReadToEndAsync();
                await Task.WhenAll(stdout, stderr).ConfigureAwait(false);
                process.WaitForExit();
                if(process.ExitCode!=0)stop.ThrowIfCancellationRequested();
                if (process.ExitCode != 0) throw new InvalidDataException(stderr.Result.Trim());
                return new JavaScriptSerializer { MaxJsonLength = Int32.MaxValue }.Deserialize<T>(stdout.Result);
            }
        }
        private void Display(LibraryResult value) {
            ResetStandSpace();
            var row = packages.SelectedItem as LibraryPackage;
            var differentProfile = current == null || current.profile != value.profile;
            current = value;
            profiles.ItemsSource = value.profiles;
            profiles.SelectedItem = value.profile;
            value.added_bytes+=ModEntry.Identify(store,value.packages);
            ModEntry.Pictures(store,value.packages);
            foreach(var entry in value.packages){
                entry.Title=ModEntry.Name(window,entry.id);
                entry.CardAuthor=ModsPage.ReadCard(store,entry.id).author;
            }
            packages.ItemsSource = value.packages;
            if (row != null) packages.SelectedItem = value.packages.FirstOrDefault(p => p.sha256 == row.sha256);
            UI<TextBlock>("LibraryCount").Text = Label("Count", value.active_count);
            UI<TextBlock>("LibraryEmpty").Visibility = value.packages.Length == 0 ? Visibility.Visible : Visibility.Collapsed;
            if (differentProfile) {
                lastExport = null;
                UI<Button>("LibraryShowFolder").Visibility = Visibility.Collapsed;
                UI<WrapPanel>("LibraryNewForm").Visibility = Visibility.Collapsed;
                name.Clear();
            }
        }
        private async Task Perform(string action, string profile, params string[] arguments) {
            if (busy) return;
            busy = true;
            UI<StackPanel>("LibraryBody").IsEnabled = false;
            UI<Button>("LibraryBack").IsEnabled = false;
            ShowState("busy", Label("Working"));
            try {
                ResetCleanup();
                if(action=="delta"){
                    var summary=UI<TextBlock>("LibraryDeltaResult");
                    summary.Text="";summary.ToolTip=null;
                    var result=await Read(action,null,arguments);
                    DescribeDelta(summary,result.update);
                    summary.BringIntoView();
                    ShowState(action,Label("DeltaReady",result.exports.Single()));
                    return;
                }
                if(action=="apply-preview"){
                    await PreviewSpace(profile,current.approval);
                    ShowState(action,EditorText.English?"Enough disk space. The manager checks again before installation.":"Места достаточно. Перед установкой менеджер проверит его ещё раз.");
                    return;
                }
                if(action=="add"){
                    arguments=await ModDependencies.Add(window,cli,store,current.profile,arguments[0],current.packages);
                    if(arguments==null){
                        ShowState("cancel",EditorText.English?"Profile unchanged.":"Профиль не изменён.");return;
                    }
                }
                if(action=="apply" || action=="import" || action=="update-file"){
                    if(action=="import" && dependencyPlan!=null)arguments=arguments.Concat(new[]{"--solution",dependencyPlan}).ToArray();
                    LibraryResult review=action=="apply"?await Read("status",profile??current.profile,new string[0]):
                        action=="import"?reviewedImport:action=="update-file"?reviewedFile:current;
                    if(review==null || review.packages==null)throw new InvalidDataException(Label("Failed"));
                    if(action=="apply")await PreviewSpace(review.profile,review.approval);
                    var changed=review.packages.Where(r=>
                        r.active && (action=="apply" || !current.packages.Any(p=>p.active && p.sha256==r.sha256)));
                    if(!ModEntry.ConfirmCode(window,changed,action=="apply")){
                        ShowState("cancel",EditorText.English?"Cancelled":"Отменено");return;
                    }
                    if(action=="apply"){
                        if(String.IsNullOrEmpty(review.approval))throw new InvalidDataException(Label("Failed"));
                        arguments=new[]{"--expect",review.approval};
                    }
                }
                if (action == "cleanup-preview" || action == "cleanup") {
                    if (action == "cleanup") ResetPreview();
                    var report = await Read(action, null, arguments.Concat(new[] {"--stand", stand}).ToArray());
                    if (action == "cleanup") {
                        Display(await Read("status", current.profile, new string[0]));
                        await RefreshStand();
                    }
                    CleanupReport(action, report);
                    return;
                }
                if (action == "stand-status" || action == "apply" || action == "rollback") {
                    if (action == "stand-status") {
                        await RefreshStand();
                        ShowState(action, UI<TextBlock>("LibraryStandInfo").Text);
                    } else {
                        LibraryResult result = null;
                        Exception failure = null;
                        if(action=="rollback"){
                            var review=await Request<RollbackReview>(cli,store,"rollback-preview",profile,
                                arguments.Concat(new[]{"--stand",stand}).ToArray());
                            if(review.changes.Length!=0){
                                string answer=ChooseRollback(review,profile);
                                if(answer==null){
                                    ShowState("cancel",RollbackText("Откат отменён. Обе версии сохранены.","Rollback cancelled. Both versions were saved."));
                                    return;
                                }
                                arguments=arguments.Concat(new[]{"--decision",answer}).ToArray();
                            }
                        }
                        try { result = await Read(action, profile ?? current.profile, arguments.Concat(new[] {"--stand",stand}).ToArray()); }
                        catch (Exception error) { failure = error; }
                        if (failure != null) { await RefreshStand(); throw failure; }
                        StandInfo(result);
                        ShowState(action, action == "apply" && !result.changed ? Label("StandUnchanged") : UI<TextBlock>("LibraryStandInfo").Text);
                    }
                    return;
                }
                var selectedProfile=profile ?? (current == null ? null : current.profile);
                if(action=="preview")ResetPreview();
                LibraryResult value=null;
                try{
                    value=await Read(action,selectedProfile,arguments);
                }catch(InvalidDataException){
                    if(action!="preview" || arguments.Length==0 ||
                        arguments.Any(x=>!x.EndsWith(".svsmod",StringComparison.OrdinalIgnoreCase)))throw;
                }
                if(value==null){
                    dependencyPlan=await ModDependencies.Preview(window,cli,store,selectedProfile,arguments);
                    if(dependencyPlan==null){
                        ShowState("cancel",EditorText.English?"Profile unchanged.":"Профиль не изменён.");return;
                    }
                    value=await Read(action,selectedProfile,arguments.Concat(new[]{"--solution",dependencyPlan}).ToArray());
                }
                if(action=="preview-file" || action=="preview")value.added_bytes+=ModEntry.Identify(store,value.packages,true);
                if (action == "preview-file") {
                    ResetPreview();
                    reviewedFile=value;
                    fileToken = value.space.ok?value.token:null;
                    var row = (LibraryPackage)packages.SelectedItem;
                    UI<TextBlock>("LibraryFileEstimate").Text = Label("FileEstimate", row.version, arguments[1],
                        value.new_objects, ModDisplay.Size(value.payload_bytes), ModDisplay.Size(value.added_bytes))+value.CarryHint+value.SpaceText;
                    UI<TextBlock>("LibraryFileEstimate").ToolTip=value.space.Describe(true);
                    var form = UI<StackPanel>("LibraryFileForm");
                    form.UpdateLayout();
                    form.BringIntoView();
                    ShowState(action, value.space.ok?Label("FileReady"):value.space.Shortage);
                } else if (action == "preview") {
                    ResetFilePreview();
                    reviewedImport=value;
                    token = value.space.ok?value.token:null;
                    var estimate = UI<TextBlock>("LibraryEstimate");
                    estimate.Text = Label("Estimate", value.active_count, value.new_objects, ModDisplay.Size(value.payload_bytes), ModDisplay.Size(value.added_bytes))+value.CarryHint+value.SpaceText;
                    estimate.ToolTip=value.space.Describe(true);
                    if(value.update!=null){
                        string growth=estimate.Text;
                        DescribeDelta(estimate,value.update);
                        estimate.Text+="\n"+growth;
                    }
                    AutomationProperties.SetItemStatus(estimate,String.Join("|",value.active_count,value.new_objects,value.payload_bytes,value.added_bytes));
                    estimate.Visibility = Visibility.Visible;
                    ShowState(action, value.space.ok?Label("Previewed"):value.space.Shortage);
                } else {
                    ResetPreview();
                    Display(value);
                    if (action == "status") await RefreshStand();
                    switch (action) {
                        case "create": ShowState(action, Label("Created")); break;
                        case "update-file":
                            var updated = value.packages.First(p => p.sha256 == arguments[0]);
                            packages.SelectedItem = value.packages.First(p => p.id == updated.id && p.active);
                            packages.ScrollIntoView(packages.SelectedItem);
                            ShowState(action, Label("FileDone", ModDisplay.Size(value.added_bytes))); break;
                        case "import": ShowState(action, Label("Imported", ModDisplay.Size(value.added_bytes))); break;
                        case "add": ShowState(action, Label("Added")); break;
                        case "remove": ShowState(action, Label("Removed")); break;
                        case "verify": ShowState(action, Label("Verified", value.active_count)); break;
                        case "export":
                            lastExport = Path.GetDirectoryName(value.exports[0]);
                            UI<Button>("LibraryShowFolder").Visibility = Visibility.Visible;
                            UI<Button>("LibraryShowFolder").ToolTip = lastExport;
                            output.Text = lastExport;
                            ShowState(action, Label("Exported", value.exports.Length)); break;
                        default: ShowState(action, Label("Ready")); break;
                    }
                }
                if (value.unresolved > 0)
                    ShowState(action, String.Format((string)window.FindResource("Text.ModsFieldPending"), value.unresolved));
            } catch (Exception e) {
                ResetPreview();
                ResetFilePreview();
                if (current != null) profiles.SelectedItem = current.profile;
                ShowState("error", Label("Failed") + " " + e.GetBaseException().Message);
            } finally {
                busy = false;
                UI<StackPanel>("LibraryBody").IsEnabled = true;
                UI<Button>("LibraryBack").IsEnabled = true;
                Buttons();
            }
        }
    }
}

using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.Globalization;
using System.IO;
using System.Linq;
using System.Threading.Tasks;
using System.Windows;
using System.Windows.Controls;
using System.Windows.Data;

namespace Svs.ModManager
{
    internal sealed partial class SettingsPage
    {
        private static readonly string[] MonitorKeys = {"MonitorOverlay","MonitorRecord"};
        private static readonly string[] Phases = {"field","battle","menu","transition"};
        private static readonly string[] PhaseLabels = {"PerfField","GfxBattle","PerfMenu","PerfOther"};
        private readonly string reports = Path.Combine(Path.GetDirectoryName(EditorText.Preference), "Performance");
        private ComboBox sessions, tuneMode, tuneTarget;
        private PhaseTotals[] measured;
        private GraphicsTuning.Choice suggestion;
        private void UpdateSuggestion()
        {
            suggestion=null;
            UI<Button>("TuneUse").IsEnabled=false;
            var reason=UI<TextBlock>("TuneReason");
            var facts=UI<TextBlock>("TuneFacts");
            var plan=UI<TextBlock>("TunePlan");
            facts.Text=plan.Text="";
            reason.Text=Label("TuneStart");
            if(measured==null || tuneMode.SelectedIndex<0 || tuneTarget.SelectedIndex<0)return;
            var source=measured[tuneMode.SelectedIndex].Tuning;
            var pick=source.Pick(GraphicsTuning.Targets[tuneTarget.SelectedIndex]);
            if(!pick.Ready){
                reason.Text=String.Format(Label(pick.Reason),source.Seconds);
                return;
            }
            reason.Text=String.Format(Label(pick.Reason),source.Cap);
            if(source.Hertz>0 && source.Hertz<pick.Target)
                reason.Text+=" "+String.Format(Label("TuneHz"),source.Hertz);
            if(source.Sync>0)reason.Text+=" "+Label("TuneVsync");
            facts.Text=String.Format(Label("TuneFacts"),source.Width,source.Height,source.Seconds,source.Fps,
                Percent(source.Gpu),Percent(source.Main),1100.0/pick.Target,pick.Slow);
            plan.Text=String.Format(Label("TunePlan"),pick.Target,pick.Scale,pick.Shadow,
                GraphicsOption("GraphicsMsaa",pick.Msaa),pick.AA==2 ? "SMAA" : "SMAA "+Label("GfxOff"),
                pick.Fsr==0 ? Label("GfxOff") : "EASU · RCAS "+pick.Sharp+"%");
            suggestion=pick;
            UI<Button>("TuneUse").IsEnabled=true;
        }

        private static string Percent(double value) { return value<0 ? "—" : value.ToString("0.#")+"%"; }

        private void PreviewSuggestion()
        {
            if(suggestion==null)return;
            var p=suggestion;
            graphicsMode.SelectedIndex=tuneMode.SelectedIndex;
            int[] values={p.Scale,p.Shadow,p.Msaa,p.AA};
            updatingGraphics=true;
            try {
                for(int i=0;i<values.Length;i++){
                    var key=PresetKeys[i];
                    UI<ComboBox>(key).SelectedIndex=Array.IndexOf(graphics[key],values[i]);
                }
                UI<ComboBox>("GraphicsFps").SelectedIndex=Array.IndexOf(graphics["GraphicsFps"],p.Target);
                fsr.IsChecked=p.Fsr==1;
                sharpness.Value=p.Sharp;
            } finally { updatingGraphics=false; }
            MatchPreset();
            tabs.SelectedIndex=2;
            graphicsMode.Focus();
            graphicsMode.BringIntoView();
        }
        private DataGrid summary;
        private int reportRequest;

        private void SetupMonitor()
        {
            tuneMode=UI<ComboBox>("TuneMode");
            tuneTarget=UI<ComboBox>("TuneTarget");
            tuneMode.SelectionChanged+=delegate { UpdateSuggestion(); };
            tuneTarget.SelectionChanged+=delegate { UpdateSuggestion(); };
            UI<Button>("TuneUse").Click+=delegate { PreviewSuggestion(); };
            sessions = UI<ComboBox>("MonitorSessions");
            summary = UI<DataGrid>("MonitorSummary");
            sessions.SelectionChanged += async delegate { await ReadReport(); };
            UI<Button>("MonitorPackage").Click += delegate {
                UI<Button>("GraphicsPackage").RaiseEvent(new RoutedEventArgs(Button.ClickEvent));
            };
            UI<Button>("MonitorRefresh").Click += delegate { RefreshReports(); };
            UI<Button>("MonitorFolder").Click += delegate {
                try {
                    Directory.CreateDirectory(reports);
                    Process.Start(new ProcessStartInfo {FileName=reports, UseShellExecute=true});
                } catch (Exception ex) { Error(ex.Message); }
            };
        }

        private void LoadMonitor(bool defaults)
        {
            measured=null;
            tuneMode.ItemsSource=new[]{Label("PerfField"),Label("GfxBattle")};
            tuneMode.SelectedIndex=0;
            tuneTarget.ItemsSource=GraphicsTuning.Targets.Select(n=>n+" FPS").ToArray();
            tuneTarget.SelectedIndex=0;
            if(defaults)RefreshReports();
            foreach (var key in MonitorKeys)
                UI<CheckBox>(key).IsChecked = !defaults && preferences.Custom(key) == "1";
        }

        private void RefreshReports()
        {
            reportRequest++;
            measured=null;UpdateSuggestion();
            string prior = sessions.SelectedItem as string;
            UI<TextBlock>("MonitorInfo").Text=Label("PerfWait");
            summary.Visibility = Visibility.Collapsed;
            summary.Columns.Clear();
            string[] headings = {Label("PerfPhase"), Label("PerfDuration"), "FPS", Label("PerfFrame"),
                Label("PerfWorst"), "CPU %", "GPU %", "RAM", "VRAM"};
            for (int i=0;i<headings.Length;i++)
                summary.Columns.Add(new DataGridTextColumn {
                    Header=headings[i], Binding=new Binding("["+i+"]"),
                    MinWidth=i==0 ? 104 : 66, Width=new DataGridLength(i==0 ? 1.6 : 1, DataGridLengthUnitType.Star)
                });
            try {
                string[] files = Directory.Exists(reports) ? Directory.GetFiles(reports,"SVS-*.csv")
                    .Select(x=>Path.GetFileName(x)).OrderByDescending(x=>x,StringComparer.Ordinal).ToArray() : new string[0];
                sessions.SelectedIndex=-1;
                sessions.ItemsSource=files;
                sessions.IsEnabled=files.Length!=0;
                if(files.Length==0){
                    UI<TextBlock>("MonitorInfo").Text=Label("PerfEmpty");
                    UI<TextBlock>("MonitorFile").Text=reports;
                    return;
                }
                sessions.SelectedIndex=Math.Max(0,Array.IndexOf(files,prior));
            } catch (Exception ex) { UI<TextBlock>("MonitorInfo").Text=ex.Message; }
        }

        private sealed class PhaseTotals
        {
            public readonly GraphicsTuning Tuning=new GraphicsTuning();
            public long Frames;
            public int Count;
            public double Seconds, Worst, Cpu, Gpu, CpuTime, GpuTime, Ram=-1, Vram=-1;

            private static double Metric(string text)
            {
                if (text=="") return -1;
                double n;
                if (!Double.TryParse(text, NumberStyles.AllowDecimalPoint, CultureInfo.InvariantCulture, out n) ||
                    n<0 || Double.IsNaN(n) || Double.IsInfinity(n)) throw new InvalidDataException();
                return n;
            }

            public void Add(string[] row)
            {
                double duration=Metric(row[2]), worst=Metric(row[6]), cpu=Metric(row[7]), gpu=Metric(row[8]);
                int frames;
                if(duration<=0 || worst<0 || !Int32.TryParse(row[3], NumberStyles.None, CultureInfo.InvariantCulture,out frames)
                    || frames<1 || cpu>100 || gpu>100) throw new InvalidDataException();
                Seconds+=duration;
                Frames+=frames;
                Count++;
                Worst=Math.Max(Worst,worst);
                if(cpu>=0){Cpu+=cpu*duration;CpuTime+=duration;}
                if(gpu>=0){Gpu+=gpu*duration;GpuTime+=duration;}
                Ram=Math.Max(Ram,Metric(row[9]));
                Vram=Math.Max(Vram,Metric(row[10]));
            }
            private static string Format(double value,string format)
            {
                return value<0 ? "—" : value.ToString(format, CultureInfo.CurrentCulture);
            }
            public string[] Row(string label)
            {
                return new[] {label,Format(Seconds,"0.0"),Format(Frames/Seconds,"0.0"),Format(1000*Seconds/Frames,"0.00"),
                    Format(Worst,"0.00"),Format(CpuTime>0 ? Cpu/CpuTime : -1,"0.0"),Format(GpuTime>0 ? Gpu/GpuTime : -1,"0.0"),
                    Format(Ram,"0"),Format(Vram,"0")};
            }
        }

        private static PhaseTotals[] ReadTotals(string file)
        {
            var results = Phases.Select(x=>new PhaseTotals()).ToArray();
            using (var stream = new FileStream(file,FileMode.Open,FileAccess.Read,FileShare.ReadWrite|FileShare.Delete))
            using (var input = new StreamReader(stream)) {
                const string legacy="elapsed_s,phase,duration_s,frames,fps,frame_ms,worst_ms,cpu_pct,gpu_3d_pct,ram_mib,vram_mib";
                string header=input.ReadLine();
                bool adaptive=header==legacy+","+GraphicsTuning.Columns+",dynamic_target";
                bool modern=adaptive || header==legacy+","+GraphicsTuning.Columns;
                if(!modern && header!=legacy)throw new InvalidDataException();
                foreach(var phase in results)phase.Tuning.Modern=modern;
                int columns=adaptive ? 29 : modern ? 28 : 11;
                string line;
                while((line=input.ReadLine())!=null) {
                    var row=line.Split(',');
                    if(row.Length!=columns && input.EndOfStream) break; // writer may still be flushing
                    int i=row.Length==columns ? Array.IndexOf(Phases,row[1]) : -1;
                    if(i<0) throw new InvalidDataException();
                    results[i].Add(row);
                    if(modern && i<2)results[i].Tuning.Add(row);
                }
            }
            return results;
        }

        private async Task ReadReport()
        {
            int id=++reportRequest;
            measured=null;UpdateSuggestion();
            int open=generation;
            string name=sessions.SelectedItem as string;
            summary.Visibility=Visibility.Collapsed;
            if(name==null)return;
            var text=UI<TextBlock>("MonitorInfo");
            var file=Path.Combine(reports,name);
            UI<TextBlock>("MonitorFile").Text=file;
            text.Text=Label("PerfWait");
            try {
                var totals=await Task.Run(()=>ReadTotals(file));
                if(id!=reportRequest || open!=generation)return;
                var rows=new List<string[]>();
                for(int i=0;i<totals.Length;i++)
                    if(totals[i].Count>0)rows.Add(totals[i].Row(Label(PhaseLabels[i])));
                if(rows.Count==0)return;
                measured=totals;UpdateSuggestion();
                summary.ItemsSource=rows;
                summary.Visibility=Visibility.Visible;
                text.Text=String.Format(Label("PerfCount"),totals.Sum(x=>x.Count),totals.Sum(x=>x.Frames));
            } catch(Exception ex) {
                if(id==reportRequest && open==generation)
                    text.Text=Label("PerfInvalid")+" "+ex.GetBaseException().Message;
            }
        }
    }
}

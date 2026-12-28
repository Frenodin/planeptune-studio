using System;
using System.Collections.Generic;
using System.ComponentModel;
using System.Diagnostics;
using System.IO;
using System.Linq;
using System.Text;
using System.Threading;
using System.Threading.Tasks;
using System.Web.Script.Serialization;
using System.Windows;
using System.Windows.Automation;
using System.Windows.Controls;
using System.Windows.Input;
using System.Windows.Media;
using System.Windows.Media.Imaging;
using System.Windows.Threading;

namespace Svs.ModManager {
    internal sealed partial class CrossGame {
        static bool IsSpine(Row row) {
            return row!=null && row.Name!=null && (row.Name.EndsWith(".skel",StringComparison.OrdinalIgnoreCase)
                || (row.Name.StartsWith("effects/",StringComparison.Ordinal) && row.Name.EndsWith(".json",StringComparison.Ordinal)));
        }

        static bool IsSpriteAnimation(Row row,int game) {
            if(row==null || String.IsNullOrEmpty(row.Name))return false;
            string path=KeyPath(row);
            return (game>=1 && game<=3 || game==5 || game==11 || game>=15 && game<=17) &&
                path.EndsWith(".ssa",StringComparison.Ordinal) || game==3 && path.EndsWith(".ssa.bak",StringComparison.Ordinal);
        }

        static bool IsSpriteLayout(Row row,int game) {
            return row!=null && !String.IsNullOrEmpty(row.Name) && (game>=1 && game<=3 ||
                game==5 || game==11 || game>=14 && game<=17) && KeyPath(row).EndsWith(".ma",StringComparison.Ordinal);
        }

        void ShowSprite(Row row,Window host,int first=-1) {
            int game=title.SelectedIndex+1;
            bool layout=IsSpriteLayout(row,game);
            if(!layout && !IsSpriteAnimation(row,game))return;
            try {
                string script=Path.Combine(Path.GetDirectoryName(gmrScript),"donor_sprite_playback.py");
                var args=new[]{SourcePath(game),cli,game.ToString(),row.Archive,row.Name,row.Index};
                var start=EditorRuntime.Command(pythonExe,script,String.Join(" ",args.Select(StatusScreen.Argument)),true);
                using(var dialog=new SpineWindow(host,row,start,false,layout?"MA":"SSA",first))dialog.Show();
            } catch(Exception error) {
                MessageBox.Show(host,error.Message,layout?L("Слои MA","MA layers"):L("Анимация SSA","SSA animation"),MessageBoxButton.OK,MessageBoxImage.Warning);
            }
        }

        static bool IsMotionPortrait(Row row,int game) {
            if(row==null || String.IsNullOrEmpty(row.Name))return false;
            if(game==8)return System.Text.RegularExpressions.Regex.IsMatch(row.Name,
                @"^adv/[^/]+/[^/]+\.cat/9#(?:[2-9]|\d{2,})$");
            if(game!=1 && game!=2 && game!=3 && game!=5 && game!=11 && game!=16 && game!=17)return false;
            return row.Name.Split('#')[0].EndsWith(".amb",StringComparison.OrdinalIgnoreCase);
        }

        void ShowMotionPortrait(Row row) {
            int game=title.SelectedIndex+1;
            if(!IsMotionPortrait(row,game))return;
            try {
                string script=Path.Combine(Path.GetDirectoryName(gmrScript),"donor_portrait_playback.py");
                var args=new[]{SourcePath(game),cli,game.ToString(),row.Archive,row.Name,row.Index};
                var start=EditorRuntime.Command(pythonExe,script,String.Join(" ",args.Select(StatusScreen.Argument)),true);
                using(var dialog=new SpineWindow(w,row,start,true))dialog.Show();
            } catch(Exception error) {
                MessageBox.Show(w,error.Message,L("Движение портрета","Portrait motion"),MessageBoxButton.OK,MessageBoxImage.Warning);
            }
        }

        void ShowSpine(Row row) {
            if(!IsSpine(row) || title.SelectedIndex!=19)return;
            try {
                string script=Path.Combine(Path.GetDirectoryName(gmrScript),"super_rpg_playback.py");
                var args=new[]{SourcePath(20),row.Archive,row.Name,row.Index};
                var start=EditorRuntime.Command(pythonExe,script,String.Join(" ",args.Select(StatusScreen.Argument)),true);
                using(var dialog=new SpineWindow(w,row,start))dialog.Show();
            } catch(Exception error) {
                MessageBox.Show(w,error.Message,L("Анимация Spine","Spine animation"),MessageBoxButton.OK,MessageBoxImage.Warning);
            }
        }

        sealed class SpineBatch {
            public string clip {get;set;}
            public string skin {get;set;}
            public string[] clips {get;set;}
            public string[] skins {get;set;}
            public string[] frames {get;set;}
            public int fps {get;set;}
            public int total {get;set;}
            public int start {get;set;}
            public int pages {get;set;}
            public int bones {get;set;}
            public int vertices {get;set;}
            public int quads {get;set;}
            public int[] missing {get;set;}
            public bool partial {get;set;}
            public string error {get;set;}
            internal BitmapImage[] pictures;
        }

        // A single, read-only worker owns the selected rig. Changing the clip
        // invalidates its outstanding short batch, without re-reading the bundle.
        sealed class SpineWindow:IDisposable {
            readonly ProcessStartInfo start;
            readonly bool portrait;
            readonly bool sprite,layout;
            int initialFrame;
            readonly Window dialog;
            readonly ComboBox variants=new ComboBox(), rate=new ComboBox();
            readonly ListBox motions=new ListBox();
            readonly TextBox query=new TextBox();
            readonly Image image=new Image{Stretch=Stretch.Uniform};
            readonly Slider seek=new Slider{Minimum=0,Maximum=0,TickFrequency=1,IsSnapToTickEnabled=true,
                IsMoveToPointEnabled=true,IsEnabled=false,VerticalAlignment=VerticalAlignment.Center};
            readonly TextBlock status=new TextBlock{TextWrapping=TextWrapping.Wrap};
            readonly TextBlock timing=new TextBlock{VerticalAlignment=VerticalAlignment.Center};
            readonly TextBlock header=new TextBlock{FontSize=17,FontWeight=FontWeights.SemiBold,
                VerticalAlignment=VerticalAlignment.Center,TextTrimming=TextTrimming.CharacterEllipsis};
            readonly Button previous=ButtonFor("◀","SpinePrevious",L("Предыдущий кадр","Previous frame")),
                next=ButtonFor("▶","SpineNext",L("Следующий кадр","Next frame")),
                toggle=ButtonFor("","SpinePlay",L("Воспроизведение или пауза","Play or pause"));
            readonly Stopwatch clock=new Stopwatch();
            readonly DispatcherTimer timer=new DispatcherTimer(DispatcherPriority.Render){Interval=TimeSpan.FromMilliseconds(15)};
            readonly Dictionary<int,BitmapImage> pictures=new Dictionary<int,BitmapImage>();
            readonly CancellationTokenSource lifetime=new CancellationTokenSource();
            readonly double[] steps={.25,.5,.75,1,1.5,2};
            readonly JavaScriptSerializer json=new JavaScriptSerializer{MaxJsonLength=16*1024*1024};
            Process process;
            Task<string> errors;
            string[] labels=new string[0];
            string clip,skin,details;
            bool updating,playing=true,closed,reading,failed;
            int frame,total,fps,version;
            double offset;

            static void Identify(DependencyObject item,string key,string text) {
                AutomationProperties.SetAutomationId(item,key);
                AutomationProperties.SetName(item,text);
            }
            static Button ButtonFor(string caption,string key,string tooltip) {
                var button=new Button{Content=caption,ToolTip=tooltip,Margin=new Thickness(0,0,6,0),
                    Padding=new Thickness(10,4,10,4),MinHeight=30};
                button.SetResourceReference(FrameworkElement.StyleProperty,"MenuButton");
                Identify(button,key,tooltip);
                return button;
            }
            static void DockTo(DockPanel panel,UIElement child,Dock side) {
                DockPanel.SetDock(child,side);
                panel.Children.Add(child);
            }
            static TextBlock LabelFor(string text) {
                return new TextBlock{Text=text,FontWeight=FontWeights.SemiBold,Margin=new Thickness(0,0,0,6)};
            }

            internal SpineWindow(Window owner,Row row,ProcessStartInfo info,bool isPortrait=false,string format=null,int first=-1) {
                start=info;
                portrait=isPortrait;
                sprite=format=="SSA";layout=format=="MA";initialFrame=first;
                string name=Path.GetFileNameWithoutExtension(row.Name);
                string headingText=sprite?L("Анимация SSA","SSA animation"):layout?L("Слои MA","MA layers"):
                    portrait?L("Движение портрета","Portrait motion"):L("Анимация Spine","Spine animation");
                dialog=new Window{Owner=owner,Title=headingText+" · "+name,
                    Width=900,Height=670,MinWidth=650,MinHeight=420,MaxWidth=SystemParameters.WorkArea.Width,
                    MaxHeight=SystemParameters.WorkArea.Height,WindowStartupLocation=WindowStartupLocation.CenterOwner,
                    FontFamily=new FontFamily("Segoe UI"),FontSize=14,UseLayoutRounding=true};
                dialog.SetResourceReference(Control.BackgroundProperty,"MenuBackdrop");
                dialog.SetResourceReference(Control.ForegroundProperty,"Ink");
                Identify(dialog,"ImportSpineWindow",dialog.Title);
                var panel=new DockPanel{Margin=new Thickness(14)};
                var heading=new DockPanel{Margin=new Thickness(0,0,0,14)};
                var back=ButtonFor(L("← Назад","← Back"),"SpineBack",L("Вернуться к импорту","Return to import"));
                back.IsCancel=true;
                DockTo(heading,back,Dock.Left);
                header.Text=name;
                header.ToolTip=row.Name+"\n"+row.Archive;
                heading.Children.Add(header);
                DockTo(panel,heading,Dock.Top);
                var sidebar=new DockPanel{Width=242,Margin=new Thickness(0,0,14,0)};
                string variantTitle=sprite?L("Вариант атласа","Atlas candidate"):layout?L("Вид","View"):L("Вариант","Skin");
                string listTitle=sprite?L("Части","Parts"):layout?L("Слои и сетки","Layers and meshes"):L("Движения","Motions");
                DockTo(sidebar,LabelFor(variantTitle),Dock.Top);
                variants.Margin=new Thickness(0,0,0,14);
                variants.Height=30;
                variants.IsEnabled=false;
                Identify(variants,"SpineSkin",variantTitle);
                DockTo(sidebar,variants,Dock.Top);
                DockTo(sidebar,LabelFor(listTitle),Dock.Top);
                query.Height=30;
                query.Margin=new Thickness(0,0,0,6);
                query.VerticalContentAlignment=VerticalAlignment.Center;
                query.ToolTip=sprite || layout?L("Поиск по названию","Find by name"):L("Поиск по названию движения","Find a motion by name");
                Identify(query,"SpineQuery",(string)query.ToolTip);
                DockTo(sidebar,query,Dock.Top);
                Identify(motions,"SpineMotions",listTitle);
                sidebar.Children.Add(motions);
                DockTo(panel,sidebar,Dock.Left);
                var main=new DockPanel();
                var footer=new DockPanel{Margin=new Thickness(0,10,0,0)};
                toggle.MinWidth=84;
                previous.IsEnabled=toggle.IsEnabled=next.IsEnabled=false;
                DockTo(footer,previous,Dock.Left);
                DockTo(footer,toggle,Dock.Left);
                DockTo(footer,next,Dock.Left);
                rate.ItemsSource=steps.Select(x=>x.ToString("0.##")+"×").ToArray();
                rate.SelectedIndex=3;
                rate.Width=74;
                rate.Height=30;
                Identify(rate,"SpineRate",L("Скорость","Speed"));
                DockTo(footer,rate,Dock.Right);
                timing.HorizontalAlignment=HorizontalAlignment.Center;
                AutomationProperties.SetAutomationId(timing,"SpineFrame");
                footer.Children.Add(timing);
                DockTo(main,footer,Dock.Bottom);
                seek.Margin=new Thickness(0,8,0,0);
                Identify(seek,"SpineSeek",L("Номер кадра","Frame number"));
                DockTo(main,seek,Dock.Bottom);
                if(layout)footer.Visibility=seek.Visibility=Visibility.Collapsed;
                status.Margin=new Thickness(0,8,0,0);
                status.Text=sprite || layout?L("Чтение частей и изображений…","Reading parts and images…"):
                    portrait?L("Чтение слоёв и сеток портрета…","Reading portrait layers and meshes…"):
                    L("Чтение скелета и атласов…","Reading skeleton and atlases…");
                AutomationProperties.SetAutomationId(status,"SpineStatus");
                DockTo(main,status,Dock.Bottom);
                var surface=new Border{CornerRadius=new CornerRadius(7),Padding=new Thickness(6),Child=image};
                surface.SetResourceReference(Border.BackgroundProperty,"MenuHeader");
                RenderOptions.SetBitmapScalingMode(image,BitmapScalingMode.HighQuality);
                Identify(image,"SpineImage",name);
                main.Children.Add(surface);
                panel.Children.Add(main);
                dialog.Content=panel;
                dialog.Loaded+=delegate{UpdateButton();Pump();};
                dialog.Closed+=delegate{Dispose();};
                timer.Tick+=delegate{Tick();};
                toggle.Click+=delegate{Play(!playing);};
                previous.Click+=delegate{SeekTo(frame-1);};
                next.Click+=delegate{SeekTo(frame+1);};
                rate.SelectionChanged+=delegate{ResetClock();};
                variants.SelectionChanged+=delegate{if(!updating)SelectClip(clip,variants.SelectedItem as string);};
                motions.SelectionChanged+=delegate{if(!updating)SelectClip(motions.SelectedItem as string,skin);};
                query.TextChanged+=delegate{Filter();};
                seek.ValueChanged+=delegate{if(!updating)SeekTo((int)Math.Round(seek.Value));};
                dialog.PreviewKeyDown+=delegate(object sender,KeyEventArgs e) {
                    if(query.IsKeyboardFocusWithin || variants.IsDropDownOpen || rate.IsDropDownOpen)return;
                    if(e.Key==Key.Space){Play(!playing);e.Handled=true;}
                    if(e.Key==Key.Left || e.Key==Key.Right){SeekTo(frame+(e.Key==Key.Left?-1:1));e.Handled=true;}
                };
            }

            internal void Show(){dialog.ShowDialog();}

            void Filter() {
                updating=true;
                string text=query.Text.Trim();
                motions.ItemsSource=labels.Where(k=>k.IndexOf(text,StringComparison.OrdinalIgnoreCase)>=0).ToArray();
                if(motions.Items.Contains(clip)){motions.SelectedItem=clip;motions.ScrollIntoView(clip);}
                updating=false;
            }
            void SelectClip(string nextClip,string nextSkin) {
                if(closed || String.IsNullOrEmpty(nextClip) || nextSkin==null || (!failed && clip==nextClip && skin==nextSkin))return;
                clip=nextClip;skin=nextSkin;version++;
                frame=total=0;failed=false;playing=true;
                pictures.Clear();image.Source=null;
                timer.Stop();clock.Reset();
                status.Text=L("Подготовка кадров…","Preparing frames…");
                timing.Text="";
                seek.IsEnabled=previous.IsEnabled=toggle.IsEnabled=next.IsEnabled=false;
                UpdateButton();Pump();
            }
            void UpdateButton(){toggle.Content=playing?L("Пауза","Pause"):L("Пуск","Play");}
            void Play(bool enabled) {
                if(total>1 && !failed) {
                    playing=enabled;
                    UpdateButton();
                    ResetClock();
                    if(playing){timer.Start();Pump();}else timer.Stop();
                }
            }
            void SeekTo(int index) {
                if(!seek.IsEnabled || total<1)return;
                Play(false);
                frame=Math.Max(0,Math.Min(total-1,index));
                Present();Pump();
            }
            void ResetClock() {
                offset=0;
                clock.Restart();
            }
            void Tick() {
                if(!playing || total<2 || failed || closed)return;
                double amount=clock.Elapsed.TotalSeconds*fps*steps[Math.Max(0,rate.SelectedIndex)]+offset;
                int advance=(int)amount;
                if(advance==0)return;
                clock.Restart();
                offset=amount-advance;
                int target=(frame+Math.Min(advance,4))%total;
                if(!pictures.ContainsKey(target))target=(frame+1)%total;
                if(pictures.ContainsKey(target)){frame=target;Present();}
                Pump();
            }
            void Present() {
                BitmapImage pic;
                bool ready=pictures.TryGetValue(frame,out pic);
                if(ready)image.Source=pic;
                status.Text=ready?details:L("Подготовка кадра…","Preparing frame…");
                updating=true;
                seek.Maximum=Math.Max(0,total-1);
                seek.Value=frame;
                updating=false;
                timing.Text=(frame+1)+" / "+total+"  ·  "+((double)frame/fps).ToString("0.00")+L(" с"," s");
            }
            int Needed() {
                if(!pictures.ContainsKey(frame))return frame;
                if(!playing)return -1;
                // Keep up to two seconds ready, including the loop boundary.
                for(int i=1;i<Math.Min(total,2*fps);i++){
                    int key=(frame+i)%total;
                    if(!pictures.ContainsKey(key))return key;
                }
                return -1;
            }

            async Task<SpineBatch> Read(int first,int count) {
                var request=new{clip=clip,skin=skin,start=first,count=count};
                var data=Encoding.UTF8.GetBytes(json.Serialize(request)+"\n");
                var stream=process.StandardInput.BaseStream;
                await stream.WriteAsync(data,0,data.Length).ConfigureAwait(false);
                await stream.FlushAsync().ConfigureAwait(false);
                var task=process.StandardOutput.ReadLineAsync();
                using(var timeout=CancellationTokenSource.CreateLinkedTokenSource(lifetime.Token)){
                    if(await Task.WhenAny(task,Task.Delay(30000,timeout.Token)).ConfigureAwait(false)!=task) {
                        timeout.Token.ThrowIfCancellationRequested();
                        throw new TimeoutException(L("Время чтения анимации истекло","Animation read timed out"));
                    }
                    timeout.Cancel();
                }
                var answer=await task.ConfigureAwait(false);
                if(answer==null)throw new IOException((await errors.ConfigureAwait(false)).Trim().Split('\n').Last());
                return await Task.Run(()=>{
                    var batch=json.Deserialize<SpineBatch>(answer);
                    if(batch.error!=null)throw new InvalidDataException(batch.error);
                    if(batch.frames==null || batch.frames.Length<1 || batch.frames.Length>count || batch.start!=first ||
                       batch.total<first+batch.frames.Length || batch.fps<1 || batch.fps>120 || batch.clips==null || batch.skins==null)
                        throw new InvalidDataException(sprite?"SSA · frames":layout?"MA · layers":portrait?"MotionPortrait · frames":"Spine · frames");
                    batch.pictures=batch.frames.Select(raw=>{
                        using(var bytes=new MemoryStream(Convert.FromBase64String(raw))){
                            var pic=new BitmapImage();
                            pic.BeginInit();pic.CacheOption=BitmapCacheOption.OnLoad;pic.StreamSource=bytes;pic.EndInit();
                            pic.Freeze();
                            return pic;
                        }
                    }).ToArray();
                    return batch;
                }).ConfigureAwait(false);
            }
            async void Pump() {
                if(closed || reading || failed)return;
                reading=true;
                try {
                    if(process==null){process=Process.Start(start);errors=process.StandardError.ReadToEndAsync();}
                    while(!closed) {
                        int first=Needed();
                        if(first<0)return;
                        int ticket=version;
                        SpineBatch batch;
                        try {
                            batch=await Read(first,total==0 || !playing?1:Math.Min(6,total-first));
                        } catch(InvalidDataException) {
                            if(!closed && ticket!=version)continue;
                            throw;
                        }
                        if(closed)return;
                        if(ticket!=version)continue;
                        if(total==0) {
                            clip=batch.clip;skin=batch.skin;total=batch.total;fps=batch.fps;
                            if(labels.Length==0) {
                                labels=batch.clips;
                                updating=true;
                                variants.ItemsSource=batch.skins;variants.SelectedItem=skin;
                                variants.IsEnabled=batch.skins.Length>1;
                                updating=false;
                                Filter();
                            }
                            header.Text=Path.GetFileNameWithoutExtension(((string)header.ToolTip).Split('\n')[0])+"   ·   "+clip;
                            string count=portrait?L("Каналов деформации ","Deformation controls "):L("Костей ","Bones ");
                            details=count+batch.bones+"   ·   "+(portrait?L("Слоёв ","Layers "):L("Атласов ","Atlas pages "))+batch.pages+
                                "   ·   "+L("Движений ","Motions ")+labels.Length+"   ·   "+fps+" fps";
                            if(portrait)details+=batch.partial?
                                L("   ·   Часть каналов не совпала с сеткой","   ·   Some controls have no matching mesh"):
                                L("   ·   Сетки и прозрачность слоёв","   ·   Meshes and layer opacity");
                            if(layout)details=L("Сеток ","Meshes ")+batch.bones+"   ·   "+L("Вершин ","Vertices ")+batch.vertices+
                                "   ·   "+L("Граней ","Faces ")+batch.quads+"   ·   "+L("Страниц ","Pages ")+batch.pages+
                                (batch.partial?L("   ·   Есть отсутствующие страницы","   ·   Some pages are missing"):"");
                            if(sprite){
                                details=L("Частей ","Parts ")+batch.bones+"   ·   "+L("Страниц ","Pages ")+batch.pages+"   ·   "+fps+" fps";
                                if(batch.missing!=null && batch.missing.Length>0)
                                    details+=L("   ·   Отсутствуют PCID ","   ·   Missing PCID ")+String.Join(", ",batch.missing);
                                else if(batch.partial)details+=L("   ·   Часть областей выходит за атлас","   ·   Some regions extend beyond the atlas");
                                if(initialFrame>=0){frame=Math.Min(total-1,initialFrame);initialFrame=-1;playing=false;}
                            }
                            seek.IsEnabled=previous.IsEnabled=next.IsEnabled=toggle.IsEnabled=total>1;
                            if(total<2)playing=false;
                            UpdateButton();
                        }
                        for(int i=0;i<batch.pictures.Length;i++)pictures[batch.start+i]=batch.pictures[i];
                        if(pictures.Count>144)
                            foreach(int i in pictures.Keys.Where(k=>(k-frame+total)%total>72 && (frame-k+total)%total>36).ToArray())
                                pictures.Remove(i);
                        Present();
                        if(playing && !timer.IsEnabled && (pictures.Count>=Math.Min(total,7))) {
                            ResetClock();timer.Start();
                        }
                    }
                } catch(Exception error) {
                    if(!closed) {
                        failed=true;timer.Stop();status.Text=error.Message;
                        seek.IsEnabled=previous.IsEnabled=next.IsEnabled=toggle.IsEnabled=false;
                        if(!(error is InvalidDataException))StopWorker();
                    }
                } finally {reading=false;}
            }
            void StopWorker() {
                if(process==null)return;
                try{if(!process.HasExited)process.Kill();}catch(InvalidOperationException){}catch(Win32Exception){}
                process.Dispose();process=null;
            }
            public void Dispose() {
                if(closed)return;
                closed=true;timer.Stop();lifetime.Cancel();
                StopWorker();
                pictures.Clear();image.Source=null;
                lifetime.Dispose();
            }
        }
    }
}

using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.IO;
using System.Linq;
using System.Threading;
using System.Threading.Tasks;
using System.Windows;
using System.Windows.Automation;
using System.Windows.Controls;
using System.Windows.Input;
using System.Windows.Media;
using System.Windows.Media.Media3D;
using System.Windows.Threading;
using Row = Svs.ModManager.DetailScene.Row;
using Locator = Svs.ModManager.DetailScene.Locator;
using Zone = Svs.ModManager.DetailScene.Zone;

namespace Svs.ModManager
{
    internal sealed partial class ScenePlacement
    {
        private SceneGpu gpu;
        private string gpuError;
        private bool UseGpu {get {return Element<CheckBox>("DetailGpu").IsChecked==true;}}
        private void PrepareGpu() {
            if(gpu!=null || gpuError!=null || !UseGpu)return;
            try {
                gpu=new SceneGpu();
                gpu.Open(window,Element<Image>("GpuMap"),Visual("Geometry"),browser==null?null:browser.Devices);
                UseViewport(new Viewport3D {Camera=presentation.Camera});
            } catch(Exception ex){FallbackGpu(ex);}
        }
        private void FallbackGpu(Exception ex) {
            gpuError=ex.GetType().Name+" "+ex.HResult.ToString("X");
            StopGpu(false);
            var toggle=Element<CheckBox>("DetailGpu");
            toggle.ToolTip=D("Не удалось включить DX11. Используется обычный просмотр. ",
                "DX11 unavailable. Using standard preview. ")+gpuError;
            toggle.IsChecked=false;
        }
        // A separate, never attached viewport can be measured off-screen.
        // Removing the original viewport suspends WPF layout on that element.
        private void ResizePicking() {
            if(viewport==presentation)return;
            var size=presentation.RenderSize;
            viewport.Measure(size);
            viewport.Arrange(new Rect(size));
        }
        private void UseViewport(Viewport3D next) {
            if(viewport==next)return;
            while(viewport.Children.Count!=0) {
                var child=viewport.Children[0];
                viewport.Children.RemoveAt(0);
                next.Children.Add(child);
            }
            viewport=next;
            ResizePicking();
        }
        private void StopGpu(bool reusable=true) {
            UseViewport(presentation);
            if(gpu!=null){gpu.Release(reusable && browser!=null?browser.Devices:null);gpu=null;}
        }
        private void PaintGpu(bool rebuild) {
            if(!detailed || detail==null || !UseGpu || gpuError!=null)return;
            if(rebuild)PrepareGpu();
            if(gpu==null || (!rebuild && frameNumber==0))return;
            try {
                if(rebuild) {
                    gpu.MapEffects=Element<CheckBox>("DetailEffects").IsChecked==true;
                    gpu.ShadowStrength=gpu.MapEffects?.65:0;
                }
                gpu.Render(viewport,rebuild,sceneLighting);
            }
            catch(Exception ex){FallbackGpu(ex);}
        }
        private bool detailed, changingLayers, updatingRows;
        private DetailScene detail;
        private Row detailPick;
        private ListView table;
        private readonly Dictionary<string,Row> detailEntries=new Dictionary<string,Row>();
        private readonly Dictionary<DependencyObject,Row> targets=new Dictionary<DependencyObject,Row>();
        private readonly Dictionary<string,CheckBox> layers=new Dictionary<string,CheckBox>();
        private readonly Dictionary<string,Model3DGroup> prefabCache=new Dictionary<string,Model3DGroup>();
        private readonly Dictionary<string,string> prefabFailed=new Dictionary<string,string>();
        private readonly Dictionary<string,ModelVisual3D> prefabViews=new Dictionary<string,ModelVisual3D>();
        private readonly HashSet<string> shown=new HashSet<string>();
        private CancellationTokenSource building, drawing;
        private DispatcherTimer detailTimer,searchTimer;
        private Stopwatch firstFrame;
        private int frameNumber;
        private string layerFilter;
        private static string D(string ru,string en) {return EditorText.English?en:ru;}
        private Button Btn(string id) {return Element<Button>("Detail"+id);}
        private TextBlock Txt(string id) {return Element<TextBlock>("Detail"+id);}
        private ModelVisual3D Visual(string id) {return Element<ModelVisual3D>("Detail"+id);}
        private string LayerName(string key) {
            switch(key) {
                case "environment":return D("Окружение","Environment");
                case "node":return D("Узлы сцены","Scene hierarchy");
                case "collision":return D("Коллизии","Collisions");
                case "trigger":return D("Триггеры","Triggers");
                case "script":return D("Скрипты IL2CPP","IL2CPP scripts");
                case "skit_event":return D("События","Events");
                case "treasure":return D("Сундуки и предметы","Chests and items");
                case "npc":return "NPC";
                case "npc_walker":return D("Прохожие","Pedestrians");
                case "field":return D("Враги и варианты","Enemies and variants");
                case "battle":return D("Встречи","Encounters");
                case "project":return D("Изменения проекта","Project changes");
                case "enemy":return D("Точки появления","Spawn points");
                case "in":return D("Переходы","Transitions");
                default:return window.TryFindResource("Text.Locator."+key) as string ?? key;
            }
        }
        private string LayerOf(MapObjectInfo o) {
            switch(o.kind) {
                case "locator":return o.subtype;
                case "copy":return "project";
                case "stock":return "battle";
                case "resident":return "npc";
                default:return o.kind;
            }
        }
        private bool DetailVisible(MapObjectInfo o) {
            return !detailed || detail==null || (!IsRemoved(o.key) && (o.parent==null || !IsRemoved(o.parent)) && (studying ? StudyMember(o) : shown.Contains(LayerOf(o))));
        }
        private bool DetailHasModel(string key) {return prefabViews.ContainsKey(key);}
        private DockPane layerPane,inspectorPane;
        private void InitDetail() {
            InitComponents();
            StudioMonitor.Attach(window,()=>gpu);
            Action swap=delegate{
                var a=Element<Border>("DetailLeft");var b=Element<Border>("DetailRight");
                int first=Grid.GetColumn(a);Grid.SetColumn(a,Grid.GetColumn(b));Grid.SetColumn(b,first);
            };
            layerPane=new DockPane(window,Element<Border>("DetailLeft"),()=>D("Слои и объекты","Layers and objects"),swap,FitDetail);
            inspectorPane=new DockPane(window,Element<Border>("DetailRight"),()=>D("Свойства","Properties"),swap,FitDetail);
            table=Element<ListView>("DetailRows");
            Btn("Toggle").Visibility=Visibility.Visible;
            Btn("Toggle").Content=D("Детальная сцена","Detailed scene");
            Txt("CameraCaption").Text=D("Обзор","View");
            Txt("ObjectCaption").Text=D("Правка","Edit");
            AutomationProperties.SetName(Element<GridSplitter>("LayerDivider"),D("Высота списка слоёв","Layers height"));
            AutomationProperties.SetName(Element<WrapPanel>("DetailNavigation"),D("Навигация камеры","Camera controls"));
            AutomationProperties.SetName(Element<WrapPanel>("DetailTools"),D("Правка объектов","Object tools"));
            Btn("Top").Content=D("Сверху","Top");
            Btn("Focus").Content=D("В фокус · F","Focus · F");
            Btn("All").Content=D("Все","All");
            Btn("Solo").Content=D("Изолировать","Isolate");
            Txt("LayersTitle").Text=D("Слои","Layers");
            Btn("Toggle").Click+=delegate {SwitchDetail(!detailed);};
            Btn("Top").Click+=delegate {pitch=89.95;yaw=0;Camera();};
            Btn("Focus").Click+=delegate {FocusDetail();};
            Btn("Find").Click+=delegate {FindDetail();};
            Btn("Copy").Click+=delegate {
                if(detailPick!=null) try { Clipboard.SetText(detailPick.Id);status.Text=T("ID скопирован в буфер обмена."); }
                catch(Exception e) {status.Text=e.Message;}
            };
            Btn("All").Click+=delegate {SetLayers(null);};
            Btn("Solo").Click+=delegate {var layer=layerFilter??(detailPick==null?null:detailPick.Layer);if(layer!=null) SetLayers(layer);};
            var tree=Element<TreeView>("DetailLayers");
            tree.SelectedItemChanged+=delegate {
                if(changingLayers) return;
                var node=tree.SelectedItem as TreeViewItem;
                layerFilter=node==null?null:node.Tag as string;FilterDetail();
            };
            table.SelectionChanged+=delegate {if(!updatingRows && table.SelectedItem!=null) Describe((Row)table.SelectedItem);};
            table.MouseDoubleClick+=delegate {FocusDetail();};
            table.KeyDown+=delegate(object s,KeyEventArgs e){if(e.Key==Key.Enter) FocusDetail();};
            detailTimer=new DispatcherTimer {Interval=TimeSpan.FromMilliseconds(65)};
            detailTimer.Tick+=delegate { detailTimer.Stop(); RenderDetail(); };
            searchTimer=new DispatcherTimer {Interval=TimeSpan.FromMilliseconds(100)};
            searchTimer.Tick+=delegate {searchTimer.Stop(); FilterDetail();};
            var query=Element<TextBox>("DetailQuery");
            query.ToolTip=D("Имя, ID, тип или компонент","Name, ID, type or component");
            Txt("Hint").Text=(string)query.ToolTip;
            query.TextChanged+=delegate { Txt("Hint").Visibility=query.Text.Length==0?Visibility.Visible:Visibility.Collapsed; };
            query.TextChanged+=delegate {searchTimer.Stop();searchTimer.Start();};
            query.KeyDown+=delegate(object s,KeyEventArgs e){if(e.Key==Key.Enter){FindDetail();e.Handled=true;}};
            var dx=Element<CheckBox>("DetailGpu");
            dx.IsChecked=Environment.GetEnvironmentVariable("SVS_SCENE_WPF")!="1";
            dx.ToolTip=D("Объединить повторяющиеся модели на видеокарте. Снимите флажок для обычного просмотра WPF.",
                "Draw repeated models together on the GPU. Uncheck for the standard WPF preview.");
            dx.Checked+=delegate {gpuError=null;QueueDetail();};
            dx.Unchecked+=delegate {StopGpu();QueueDetail();};
            var effects=Element<CheckBox>("DetailEffects");
            effects.Content=D("Тени и отражения","Shadows and reflections");
            effects.ToolTip=D("Тени от направленного света и отражение на плоской воде. Только для просмотра.",
                "Directional shadows and a reflection on flat water. Preview only.");
            effects.Checked+=delegate {QueueDetail();};
            effects.Unchecked+=delegate {QueueDetail();};
            var wide=Element<CheckBox>("DetailWide");
            wide.Content=D("Угол обзора SvS","SvS field of view");
            wide.ToolTip=D("Как у камеры свободного перемещения в SvS. Сохраняет положение камеры.",
                "Use the SvS field camera angle without changing the camera position.");
            RoutedEventHandler changeFov=delegate {
                if(!detailed)return;
                var camera=Element<PerspectiveCamera>("SceneCamera");
                double distance=camera.LookDirection.Length;
                UpdateFieldAngle(camera);
                if(location!=null && distance>0)zoom=distance/CameraDistance();
                UpdateNavigation(camera);QueueDetail();
            };
            wide.Checked+=changeFov;wide.Unchecked+=changeFov;
            InitNavigation();
            InitCameraRoutes();
            InitEdits();
            InitTools();
            InitInstances();
            RowActions.Bind(table,Btn("Focus"),Btn("Copy"),Btn("Add"),Btn("Duplicate"),Btn("Delete"));
            InitPaneSwitch();
        }
        private enum MapPane { Layers, Map, Properties }
        private MapPane narrowPane;
        private bool expandedTools;
        private void InitPaneSwitch() {
            Element<RadioButton>("DetailPaneLayers").Content=D("Слои и объекты","Layers and objects");
            Element<RadioButton>("DetailPaneMap").Content=D("Только карта","Map only");
            var properties=Element<RadioButton>("DetailPaneProperties");
            properties.Content=D("Свойства","Properties");
            ToolTipService.SetShowOnDisabled(properties,true);
            foreach(MapPane pane in Enum.GetValues(typeof(MapPane))) {
                Element<RadioButton>("DetailPane"+pane).Click+=delegate {narrowPane=pane;FitDetail();};
            }
            Btn("FoldTools").Click+=delegate {expandedTools=!expandedTools;FitDetail();};
            Element<Grid>("SceneLayout").SizeChanged+=delegate { FitDetail(); };
        }
        private void FitDetail() {
            var tabs=Element<WrapPanel>("DetailPaneSwitch");
            var layout=Element<Grid>("SceneLayout");
            bool low=detailed && !readOnly && layout.ActualHeight<650;
            var tools=Element<ScrollViewer>("DetailToolScroll");
            tools.Visibility=low && !expandedTools?Visibility.Collapsed:Visibility.Visible;
            tools.MaxHeight=low?Math.Max(68,Math.Min(165,layout.ActualHeight-385)):double.PositiveInfinity;
            Btn("FoldTools").Visibility=low?Visibility.Visible:Visibility.Collapsed;
            Btn("FoldTools").Content=expandedTools?D("Скрыть инструменты ▴","Hide tools ▴"):D("Инструменты ▾","Tools ▾");
            foreach(string text in new[]{"SceneStatus","SceneControls"})
                Element<TextBlock>(text).TextWrapping=low?TextWrapping.NoWrap:TextWrapping.Wrap;
            if(!detailed || readOnly){tabs.Visibility=Visibility.Collapsed;return;}
            var left=Element<Border>("DetailLeft");
            var right=Element<Border>("DetailRight");
            double width=layout.ActualWidth;
            if(width<=0)width=window.ActualWidth;
            bool narrow=width<880;
            bool layersOut=layerPane!=null && layerPane.Floating;
            bool propertiesOut=inspectorPane!=null && inspectorPane.Floating;
            bool selected=detailPick!=null;
            var layers=Element<RadioButton>("DetailPaneLayers");
            var map=Element<RadioButton>("DetailPaneMap");
            var properties=Element<RadioButton>("DetailPaneProperties");
            bool switchable=narrow && !(layersOut && propertiesOut);
            tabs.Visibility=switchable || low?Visibility.Visible:Visibility.Collapsed;
            map.Visibility=switchable?Visibility.Visible:Visibility.Collapsed;
            layers.Visibility=switchable && !layersOut?Visibility.Visible:Visibility.Collapsed;
            properties.Visibility=switchable && !propertiesOut?Visibility.Visible:Visibility.Collapsed;
            properties.IsEnabled=selected;
            properties.ToolTip=selected?null:D("Выберите объект в списке или на карте.","Select an object in the list or on the map.");
            if(narrowPane==MapPane.Properties && !selected)narrowPane=MapPane.Layers;
            var current=narrowPane;
            if(current==MapPane.Layers && layersOut)current=selected && !propertiesOut?MapPane.Properties:MapPane.Map;
            if(current==MapPane.Properties && propertiesOut)current=layersOut?MapPane.Map:MapPane.Layers;
            layers.IsChecked=current==MapPane.Layers;
            properties.IsChecked=current==MapPane.Properties;
            map.IsChecked=current==MapPane.Map;
            if(!layersOut){
                left.Width=narrow?Math.Min(305,Math.Floor(width*.51)):Math.Min(305,width*.31);
                left.Visibility=!narrow || current==MapPane.Layers?Visibility.Visible:Visibility.Collapsed;
            }
            if(!propertiesOut){
                right.Width=narrow?Math.Min(268,Math.Floor(width*.51)):Math.Min(268,width*.28);
                right.Visibility=selected && (!narrow || current==MapPane.Properties)?Visibility.Visible:Visibility.Collapsed;
            }
        }
        private void SwitchDetail(bool on) {
            detailed=on;
            if(!on)FitDetail();
            UpdateFieldAngle(Element<PerspectiveCamera>("SceneCamera"));
            Btn("Toggle").Content=on?D("Быстрый обзор","Quick overview"):D("Детальная сцена","Detailed scene");
            foreach(string id in new[]{"DetailLeft","DetailBar","DetailNavigation","DetailTools"}) Element<FrameworkElement>(id).Visibility=on?Visibility.Visible:Visibility.Collapsed;
            if(readOnly)foreach(string id in new[]{"DetailLeft","DetailBar","DetailTools"})Element<FrameworkElement>(id).Visibility=Visibility.Collapsed;
            Element<Border>("SceneObjectPanel").Visibility=on?Visibility.Collapsed:Visibility.Visible;
            Element<TextBlock>("SceneControls").Text=on?D("ПКМ · поворот     СКМ · сдвиг     Колесо · масштаб     WASD · полёт     Q / E · высота     Shift · быстрее",
                "RMB · orbit     MMB · pan     Wheel · zoom     WASD · fly     Q / E · height     Shift · faster"):(string)window.FindResource("Text.SceneViewControls");
            if(on) {
                window.Width=Math.Min(window.MaxWidth,Math.Max(window.Width,1430));
                window.Height=Math.Min(window.MaxHeight,Math.Max(window.Height,870));
                StudioDisplays.Center(window);
                NavigationHint();FitDetail();BeginDetail();
            } else {
                ClearDetail();Btn("Toggle").IsEnabled=true;
                RefreshActorViews();zoom=1;focus=new Point3D();pitch=72;yaw=0;Camera();
                status.Text=T("Выберите объект в дереве или на карте.");
            }
        }
        // Test harness only. Sample displayed composition ticks separately from
        // time spent updating the camera and submitting its new view.
        private EventHandler orbitProbe;
        private void StopOrbitProbe() {
            if(orbitProbe!=null)CompositionTarget.Rendering-=orbitProbe;
            orbitProbe=null;
        }
        private void StartOrbitProbe(CancellationToken token,bool focused=false) {
            if(Environment.GetEnvironmentVariable("SVS_SCENE_TEST")!="1" ||
               Environment.GetEnvironmentVariable("SVS_ORBIT_BENCH")!="1")return;
            bool approach=Environment.GetEnvironmentVariable("SVS_ORBIT_APPROACH")=="1";
            if(approach!=focused)return;
            StopOrbitProbe();
            var toggle=Element<CheckBox>("DetailGpu");
            AutomationProperties.SetItemStatus(toggle,"running");
            var clock=Stopwatch.StartNew();
            double previous=0,startAngle=yaw;
            int samples=0;
            int total=approach?720:96;
            int startFrame=frameNumber;
            long firstMemory=-1;
            var intervals=new List<double>();
            var cost=new List<double>();
            var memory=new List<long>();
            TimeSpan last=TimeSpan.MinValue;
            orbitProbe=delegate(object sender,EventArgs args){
                if(token.IsCancellationRequested || !window.IsVisible){StopOrbitProbe();return;}
                var tick=((RenderingEventArgs)args).RenderingTime;
                if(last==tick || clock.ElapsedMilliseconds<800)return;
                last=tick;
                double now=clock.Elapsed.TotalMilliseconds;
                if(approach)memory.Add(gpu!=null?gpu.Memory:-1);
                if(samples==0 && gpu!=null)firstMemory=gpu.Memory;
                if(samples>0)intervals.Add(now-previous);
                previous=now;
                if(samples==total){
                    StopOrbitProbe();
                    if(approach)AutomationProperties.SetHelpText(toggle,
                        new System.Web.Script.Serialization.JavaScriptSerializer().Serialize(new {
                            map=detail.Data.map,intervals,memory,cost,viewportWidth=surface.ActualWidth,
                            viewportHeight=surface.ActualHeight,distance=zoom*CameraDistance(),geometryUpdates=frameNumber-startFrame
                        }));
                    intervals.Sort();cost.Sort();
                    int p95=(int)Math.Ceiling(.95*total)-1;
                    var info=String.Format(System.Globalization.CultureInfo.InvariantCulture,
                        "orbit:{0:F2}:{1:F2}:{2:F2}:{3:F2}",1000/intervals.Average(),intervals[p95],cost[p95],intervals.Last());
                    AutomationProperties.SetItemStatus(toggle,info+":"+firstMemory+":"+(gpu!=null?gpu.Memory:-1));
                    return;
                }
                samples++;
                yaw=samples==total?startAngle:startAngle+12*Math.Sin(2*Math.PI*samples/total);
                if(approach){
                    pitch=29;
                    zoom=(12-9.5*(1-Math.Cos(Math.PI*samples/total))*.5)/CameraDistance();
                }
                Camera();
                cost.Add(clock.Elapsed.TotalMilliseconds-now);
            };
            CompositionTarget.Rendering+=orbitProbe;
        }
        private void ClearDetail() {
            ResetComponents();
            StopOrbitProbe();
            if(browseMap)AutomationProperties.SetItemStatus(Element<CheckBox>("DetailGpu"),"");
            if(!browseMap)return;
            Btn("Toggle").IsEnabled=false;
            detailTimer.Stop(); searchTimer.Stop();
            if(gpu!=null && detailed && !stop.IsCancellationRequested)gpu.Clear();
            else StopGpu();
            gpuError=null;
            if(building!=null) building.Cancel();
            if(drawing!=null) drawing.Cancel();
            building=null;drawing=null;
            CloseCameraRoutes();
            ResetNavigation();
            ClearEdits();
            foreach(string key in new[]{"Geometry","Prefabs","Zones","Symbols"})Visual(key).Children.Clear();
            bool release=detail!=null;
            bool largeMap=release && detail.Data.count>=100000;
            if(release)detail.Dispose();
            detail=null; detailPick=null;zones=new Row[0];frameNumber=0;
            targets.Clear();prefabViews.Clear();prefabCache.Clear();prefabFailed.Clear();detailEntries.Clear();
            changingLayers=true;Element<TreeView>("DetailLayers").Items.Clear();changingLayers=false;
            layers.Clear();shown.Clear();layerFilter=null;table.ItemsSource=null;
            Element<TextBox>("DetailQuery").Clear();
            Txt("Count").Text="";
            AutomationProperties.SetItemStatus(Txt("Count"),"");
            Element<Border>("DetailRight").Visibility=Visibility.Collapsed;
            FitDetail();
            CloseEnvironment();ApplyEnvironment(null);
            Element<Border>("DetailSky").Background=new SolidColorBrush(Color.FromRgb(33,52,61));
            Element<ModelVisual3D>("SurfaceMesh").Transform=Transform3D.Identity;
            Element<ModelVisual3D>("ObjectHighlight").Content=null;
            AutomationProperties.SetItemStatus(status,"");
            if(release && !stop.IsCancellationRequested)
                window.Dispatcher.BeginInvoke(DispatcherPriority.Background,new Action(delegate {
                    if(largeMap){
                        // This transition already discards the old scene. Compact
                        // its large decode buffers before the next scene fills them.
                        System.Runtime.GCSettings.LargeObjectHeapCompactionMode=
                            System.Runtime.GCLargeObjectHeapCompactionMode.CompactOnce;
                        GC.Collect(2,GCCollectionMode.Forced,true,true);
                    }else GC.Collect(2,GCCollectionMode.Forced,false);
                }));
        }
        private async void BeginDetail() {
            var current=CancellationTokenSource.CreateLinkedTokenSource(stop.Token);building=current;
            var token=current.Token;
            var map=PickedMap;
            var center=location.center;
            string file=Path.Combine(Path.GetTempPath(),"svs-view-"+Guid.NewGuid().ToString("N")+".bin");
            firstFrame=Stopwatch.StartNew();
            status.Text=D("Индексируется сцена Unity…","Indexing Unity scene…");
            Txt("Count").Text="FinalizeScene.unity …";
            AutomationProperties.SetItemStatus(status,"loading:"+map.map);
            try {
                var indexing=Task.Run(()=>DetailScene.Open(file,objectContext.ReadDetail(map,file,token),center,token),token);
                // Overlap device creation with the background read/verification of scene data.
                PrepareGpu();
                var result=await indexing;
                if(token.IsCancellationRequested || result.Data.map!=map.map) {result.Dispose();return;}
                detail=result;
                SelectObject(null,false);
                IndexDetail();
                LoadEdits();
                OpenCameraRoutes();
                ApplyEnvironment(draftMap.environment);
                RefreshAreas();
                Element<ModelVisual3D>("SurfaceMesh").Transform=new ScaleTransform3D(0,0,0);
                RefreshActorViews();ResetDetailCamera();ReloadInstances();FocusArrival();
                var paths=detail.Data.locators.SelectMany(l=>l.models).Distinct().ToList();
                if(paths.Count>0) {
                    var loaded=new Dictionary<string,Model3DGroup>();
                    var failures=await Task.Run(()=> {
                        string packed=file+".prefabs";
                        try {
                            var json=objectContext.ReadPrefabs(map,packed,token);
                            var errors=new System.Web.Script.Serialization.JavaScriptSerializer().Deserialize<Dictionary<string,string>>(json);
                            var shared=new Dictionary<string,Material>();
                            foreach(var line in File.ReadLines(packed)) {
                                token.ThrowIfCancellationRequested();
                                int tab=line.IndexOf('\t');string asset=line.Substring(0,tab);
                                try { loaded[asset]=ModelPreview.ReadPacked(line.Substring(tab+1),token,shared); }
                                catch(Exception ex) {token.ThrowIfCancellationRequested();errors[asset]=ex.Message;}
                            }
                            return errors;
                        } finally {File.Delete(packed);}
                    },token);
                    token.ThrowIfCancellationRequested();
                    foreach(var pair in loaded)prefabCache.Add(pair.Key,pair.Value);
                    foreach(var pair in failures)prefabFailed.Add(pair.Key,pair.Value);
                    DrawPrefabs();QueueDetail();
                }
                if(detailPick!=null)Describe(detailPick);
                // The prefab reader temporarily holds both encoded and decoded
                // images. Request one background collection after publication.
                if(paths.Count>0)GC.Collect(2,GCCollectionMode.Forced,false);
                StartOrbitProbe(token);
                AutomationProperties.SetItemStatus(Txt("Count"),"prefabs:"+prefabCache.Count+"/"+paths.Count);
            } catch(OperationCanceledException) {
            } catch(Exception e) {
                if(!token.IsCancellationRequested)DetailError(e);
            } finally {
                if(building==current)building=null;
                current.Dispose();
                if(File.Exists(file)) try{File.Delete(file);}catch(IOException){}catch(UnauthorizedAccessException){}
            }
        }
        private void ResetDetailCamera() {
            if(detail==null)return;
            EndStudy();
            bool tower=detail.Data.map==108001;
            bool interior=detail.Data.map==101001 || tower;
            var start=(tower?detailEntries.Values.FirstOrDefault(r=>r.Title=="MapLocator_ENEMY_4"):null)
                ??detailEntries.Values.FirstOrDefault(r=>r.Layer==(interior?"enemy":"treasure"))??detailEntries.Values.FirstOrDefault();
            focus=start==null?new Point3D():start.Center;
            if(interior)focus.Y+=1;
            yaw=tower?180:18;pitch=tower?20:interior?9:32;
            zoom=(detail.Data.map==107001?115:tower?10:interior?6:52)/CameraDistance();
            Camera();
        }
        private void DetailError(Exception e) {
            status.Text=e.GetBaseException().Message;
            AutomationProperties.SetHelpText(status,e.ToString());
            AutomationProperties.SetItemStatus(status,"error");
        }
        private static Matrix3D Anchor(Locator l,Point3D pos) {
            var m=Matrix3D.Identity;
            m.Scale(new Vector3D(l.scale[0],l.scale[1],l.scale[2]));
            m.Rotate(new Quaternion(l.rot[0],l.rot[1],l.rot[2],l.rot[3]));
            m.Scale(new Vector3D(1,1,-1));m.Translate((Vector3D)pos);return m;
        }
        private void IndexDetail() {
            var locators=detail.Data.locators.ToDictionary(o=>o.key);
            var first=new List<Row>();
            foreach(var entry in objects.Values.Where(o=>o.kind!="geometry")) {
                Locator loc;locators.TryGetValue(entry.key,out loc);
                var point=ScenePoint(entry);
                var row=new Row {Title=loc==null?RowLabel(entry):entry.name, Id=entry.id,Layer=LayerOf(entry),Entry=entry,
                    Center=point,Locator=loc,World=loc==null?Matrix3D.Identity:Anchor(loc,point),Search=entry.key+" "+RowLabel(entry)};
                detailEntries.Add(entry.key,row);first.Add(row);
                if(loc==null)continue;
                row.Search+=" "+String.Join(" ",loc.quests)+" "+loc.table;
                if(loc.items!=null)row.Search+=" "+loc.treasure+" "+String.Join(" ",loc.items.Select(i=>i.id));
                foreach(var z in loc.zones) {
                    var p=row.World.Transform(new Point3D(z.center[0],z.center[1],z.center[2]));
                    first.Add(new Row {Id=row.Id,Title=loc.name+" · "+z.name,Layer=z.trigger?"trigger":"collision",
                        Center=p,Owner=row,Zone=z,Locator=loc,World=row.World,Search=row.Search});
                }
            }
            zones=first.Where(r=>r.Zone!=null).ToArray();
            detail.Rows.InsertRange(0,first);
            var tree=Element<TreeView>("DetailLayers");
            changingLayers=true;
            tree.Items.Add(new TreeViewItem {Header=D("Все экземпляры","All instances")+"   "+detail.Rows.Count,IsSelected=true});
            foreach(var group in detail.Rows.GroupBy(r=>r.Layer).OrderBy(g=>LayerName(g.Key))) {
                string layer=group.Key, text=LayerName(layer);
                var box=new CheckBox { Content=text+"   "+group.Count(),IsChecked=layer!="node" && layer!="script" && layer!="collision" && layer!="trigger" };
                AutomationProperties.SetAutomationId(box,"Layer."+layer);
                layers.Add(layer,box);
                if(box.IsChecked==true)shown.Add(layer);
                var node=new TreeViewItem {Header=box,Tag=layer,Padding=new Thickness(2,2,2,2)};
                RoutedEventHandler setLayer=delegate { if(changingLayers)return;
                    if(box.IsChecked==true)shown.Add(layer);else shown.Remove(layer);
                    node.IsSelected=true; UpdateLayers();
                };
                box.Checked+=setLayer;box.Unchecked+=setLayer;
                tree.Items.Add(node);
            }
            changingLayers=false;
            FilterDetail(); DrawZones();
        }
        private void SetLayers(string only) {
            if(detail==null)return;
            changingLayers=true;
            shown.Clear();
            foreach(var pair in layers) {
                bool on=only==null || only==pair.Key;
                pair.Value.IsChecked=on; if(on)shown.Add(pair.Key);
            }
            changingLayers=false;
            layerFilter=only;
            if(only==null)((TreeViewItem)Element<TreeView>("DetailLayers").Items[0]).IsSelected=true;
            FilterDetail();UpdateLayers();
        }
        private void UpdateLayers() {
            DrawPrefabs();DrawZones();RefreshActorViews();QueueDetail();
        }
        private void FilterDetail() {
            searchTimer.Stop();
            if(detail==null)return;
            var query=Element<TextBox>("DetailQuery").Text.Trim().TrimStart('#');
            var names=new HashSet<string>(layers.Keys.Where(k=>LayerName(k).IndexOf(query,StringComparison.OrdinalIgnoreCase)>=0 ||
                k.IndexOf(query,StringComparison.OrdinalIgnoreCase)>=0));
            int id;bool numeric=Int32.TryParse(query,out id);
            var rows=detail.Rows.FindAll(r=>!r.Hidden && (layerFilter==null || layerFilter==r.Layer) && (query.Length==0 ||
                r.MatchesId(query,id,numeric) || names.Contains(r.Layer) || (!numeric && r.Title.IndexOf(query,StringComparison.OrdinalIgnoreCase)>=0) ||
                (r.Search!=null && r.Search.IndexOf(query,StringComparison.OrdinalIgnoreCase)>=0) ||
                (numeric && id!=0 && (r.Mesh==id || r.Renderer==id || r.Script==id))));
            updatingRows=true;
            table.ItemsSource=rows;table.SelectedItem=detailPick;
            updatingRows=false;
            Txt("Count").Text=D("Экземпляры","Instances")+"   "+rows.Count+" / "+(detail.Rows.Count-hiddenInstances);
        }
        private void FindDetail() {
            if(detail==null)return;
            if(searchTimer.IsEnabled || table.ItemsSource==null)FilterDetail();
            if(table.Items.Count==0)return;
            table.SelectedIndex=(table.SelectedIndex+1)%table.Items.Count;
            table.ScrollIntoView(table.SelectedItem);FocusDetail();
        }
        private void Link(string id,string label,Action action) {
            var b=new Button { Content=new TextBlock {Text=label,TextWrapping=TextWrapping.Wrap}, Margin=new Thickness(0,3,0,1),
                HorizontalContentAlignment=HorizontalAlignment.Left,Padding=new Thickness(6,4,6,4)};
            AutomationProperties.SetAutomationId(b,id);
            b.Click+=delegate {action();};
            Element<StackPanel>("DetailLinks").Children.Add(b);
        }
        private static string Vec(IEnumerable<double> values) {return String.Join(" × ",values.Select(Number));}
        private void Describe(Row r) {
            if(detail==null || r==null || r.Hidden)return;
            if(detailPick!=r) {
                CancelInstance();
                CancelDrag();
                EndStudy();
                CloseEdit();
                Element<ScrollViewer>("DetailScroll").ScrollToTop();
            }
            detailPick=r;
            UpdateEditState(r);
            InspectComponents(r);
            ShowHierarchy(r);
            ShowChest(r);
            ShowGroups();
            ShowVolumes(r);
            ShowPhysics(r);
            ShowRoute(r);
            ShowLinkEdit(r);
            Btn("Study").IsEnabled=true;
            FitDetail();
            Element<StackPanel>("DetailLinks").Children.Clear();
            Txt("Name").Text=r.Title;
            Txt("Type").Text=LayerName(r.Layer)+"   #"+r.Id;
            var m=r.World;
            Point3D p=r.Entry!=null || r.Zone!=null || r.Mesh!=0?r.Center:m.Transform(new Point3D());
            string world="X "+Number(p.X+location.center["x"])+"   Y "+Number(p.Y+location.center["y"])+"   Z "+Number(location.center["z"]-p.Z);
            var info=new List<string>();var source=new List<string>();string fields="";
            Locator loc=r.Locator;
            if(loc!=null && loc.number>=0 && loc.number<1000000 && objectContext.LuaTarget!=null){
                int handle=checked((loc.locatorType+1)*1000000+loc.number);
                string ev=r.Zone!=null?"trigger.enter":loc.subtype=="npc"?"npc.interact":
                    new[]{"door","treasure","switch","warp"}.Contains(loc.subtype)?"object.interact":"field.enter";
                Link("DetailLua",D("Скрипт Lua для объекта","Object Lua script"),delegate{
                    objectContext.LuaTarget(window,detail.Data.map,handle,loc.name,ev);
                    var link=Element<StackPanel>("DetailLinks").Children.OfType<Button>().FirstOrDefault(b=>AutomationProperties.GetAutomationId(b)=="DetailLua");
                    if(link!=null)link.Content=D("Откроется после выхода из 3D","Opens after leaving 3D")+" · #"+handle;
                });
            }
            if(loc!=null && loc.subtype=="in" && loc.number>0 && r.Zone==null && objectContext.ImportPass!=null)
                Link("WorldReturn",D("Перейти на импортированную карту…","Open linked imported map…"),()=>{
                    var anchor=location;
                    objectContext.ImportPass(window,anchor.map,new MapObjectInfo{kind="locator",subtype="in",id=loc.number.ToString(),
                        x=p.X+anchor.center["x"],y=p.Y+anchor.center["y"],z=anchor.center["z"]-p.Z});
                });
            var entry=r.Entry;
            if(loc!=null) {
                world+="\n"+D("Исходные Q и S","Base Q and S")+"\nQ  "+Vec(loc.rot)+"\nS  "+Vec(loc.scale);
                fields=loc.fields;
                if(loc.table!=null && loc.subtype=="npc") info.Add(loc.table);
                source.AddRange(new[]{loc.asset,loc.bundle,"PathID "+loc.pathID,loc.table});
                source.AddRange(loc.models);
                if(loc.inferred)info.Add(D("Префаб подобран по типу локатора.","Prefab inferred from locator type."));
                foreach(var asset in loc.models) if(prefabFailed.ContainsKey(asset))info.Add(prefabFailed[asset]);
                if(loc.treasure!=0) {
                    info.Add("DbTreasure #"+loc.treasure);
                    var content=Contents(r);
                    foreach(var item in content.items) {
                        var record=objectContext.FindRecord("item",item.id);
                        info.Add("#"+item.id+" × "+item.count);
                        if(record!=null)Link("DetailItem"+item.id,record.Name+"  #"+item.id+" × "+item.count,()=>objectContext.ShowCard(window,record));
                    }
                    if(content.money!=0 || content.coins!=0)info.Add(D("Кредиты ","Credits ")+content.money+D(" · Монеты "," · Disc ")+content.coins);
                }
                foreach(int id in loc.quests) {
                    var quest=objectContext.FindRecord("quest",id);
                    if(quest==null){info.Add("Quest #"+id);continue;}
                    info.Add(quest.quest.Summary.start);
                    Link("DetailQuest"+id,quest.Name+"  #"+id+"  →  "+D("Сцена","Scene")+" #"+quest.quest.sceneId,
                        ()=>objectContext.ShowCard(window,quest));
                }
                foreach(var sourceZone in loc.zones.Where(item=>r.Zone==null || r.Zone==item))
                foreach(var zone in EffectiveZones(TargetOf(r),sourceZone)) {
                    var point=m.Transform(new Point3D(zone.center[0],zone.center[1],zone.center[2]));
                    var size=zone.shape==1?Vec(zone.size):"R "+Number(zone.radius)+"  H "+Number(zone.height);
                    info.Add((zone.passable?D("Проход открыт · ","Passable · "):"")+zone.name+"   "+size+"\nX "+Number(point.X+location.center["x"])+"   Y "+Number(point.Y+location.center["y"])+"   Z "+Number(location.center["z"]-point.Z));
                }
                if(loc.subtype=="in" || loc.subtype=="warp" || loc.subtype=="door")info.Add(PassageSummary(TargetOf(r)));
                if(loc.parts.Length!=0)info.Add(D("Частей модели","Model parts")+" · "+loc.parts.Length);
                if(loc.subtype=="rail")info.Add(D("Статичная расстановка вдоль маршрута.","Static preview along route."));
                if(loc.models.Length==0 && r.Zone==null)info.Add(Representation(r));
            } else if(entry!=null) {
                source.AddRange(new[]{entry.asset,entry.bundle,entry.pathID,entry.model});
                if(entry.yaw.HasValue)world+="\nYaw "+Number(entry.yaw.Value)+"°";
                var record=SourceRecord(entry);
                if(record!=null) {
                    Link("DetailActor"+record.id,record.Name+"  #"+record.id,()=>objectContext.ShowCard(window,record));
                    if(record.prefab!=null)source.Add(record.prefab.asset);
                }
            } else {
                source.Add(detail.Data.asset);source.Add(detail.Data.bundle);
                var original=r.Owner??r;
                if(r.Owner!=null) {
                    string more;detail.Data.fields.TryGetValue(r.Id,out more);
                    fields="m_GameObject = "+r.Owner.Id+"\nm_Script = "+r.Script+"\nm_Enabled = "+(more!=null && more.Contains("m_Enabled")?"0":"1")+"\n"+more;
                    info.Add(D("IL2CPP · сериализованные поля. Текст кода не входит в сцену.","IL2CPP · serialized fields. No source code in the scene."));
                }
                var x=new Vector3D(m.M11,m.M12,-m.M13);var y=new Vector3D(m.M21,m.M22,-m.M23);var z=new Vector3D(m.M31,m.M32,-m.M33);
                world+="\nS   "+Vec(new[]{x.Length,y.Length,z.Length});
                if(x.Length>0 && y.Length>0 && z.Length>0) {
                    x.Normalize();y.Normalize();z.Normalize();
                    world+="\nR   "+Vec(new[]{Math.Atan2(y.Z,z.Z)*180/Math.PI, Math.Asin(Math.Max(-1,Math.Min(1,-x.Z)))*180/Math.PI,Math.Atan2(x.Y,x.X)*180/Math.PI})+"°";
                }
                info.Add("GameObject #"+original.Id+"   ·   Parent #"+SceneParent(original,draftMap));
                DetailScene.Mesh mesh;
                if(detail.Meshes.TryGetValue(original.Mesh,out mesh)) {
                    info.Add(mesh.name+"  #"+mesh.id+"   ·   LOD "+original.Lod);
                    DetailScene.Paint paint;
                    if(detail.Materials.TryGetValue(original.Mat,out paint))info.Add(paint.name+"  #"+paint.id+"\n"+paint.texture);
                } else info.Add(D("Нет MeshFilter или отдельного меша. Точка трансформации.","No separate mesh or MeshFilter. Transform origin."));
                if(!original.Enabled)info.Add(D("Объект неактивен в сцене.","Inactive in the scene."));
            }
            if(entry!=null) foreach(var child in detailEntries.Values.Where(c=>!c.Hidden && c.Entry.parent==entry.key)) {
                var actor=SourceRecord(child.Entry);
                if(actor!=null)Link("DetailMember"+child.Entry.key,child.Title,()=>{SelectDetail(child);FocusDetail();});
            }
            Txt("World").Text=world;
            Txt("Info").Text=String.Join("\n",info);
            Element<TextBox>("DetailSource").Text=String.Join("\n",source.Where(s=>!String.IsNullOrEmpty(s)));
            var block=Element<TextBox>("DetailFields");block.Text=fields;block.Visibility=fields.Length>0?Visibility.Visible:Visibility.Collapsed;
            DrawZones();RefreshLabels();QueueDetail();
            SelectionTools();
            InstanceButtons();
        }
        private void SelectDetail(Row row) {
            if(!table.Items.Contains(row)) {
                layerFilter=null;
                ((TreeViewItem)Element<TreeView>("DetailLayers").Items[0]).IsSelected=true;
                Element<TextBox>("DetailQuery").Clear();FilterDetail();
            }
            table.SelectedItem=row;table.ScrollIntoView(row);
            if(Element<RadioButton>("DetailPaneProperties").IsVisible && !inspectorPane.Floating){narrowPane=MapPane.Properties;FitDetail();}
        }
        private async void FocusDetail() {
            var row=detailPick;if(row==null || detail==null)return;
            if(shown.Add(row.Layer)){
                changingLayers=true;layers[row.Layer].IsChecked=true;changingLayers=false;UpdateLayers();
            }
            var o=row.Entry;
            bool other=o!=null && !VisibleVariant(o);
            if(other)shownVariants[o.parent]=o.variant;
            focus=row.Center;
            double distance=Math.Max(5,Math.Min(240,row.Radius*3.1));
            if(row.Locator!=null)distance=12;
            if(row.Locator!=null && row.Layer=="npc") {
                distance=4.5;focus.Y+=.9;
                var front=row.World.Transform(new Vector3D(0,0,1));
                yaw=Math.Atan2(front.X,front.Z)*180/Math.PI;
            }
            if(row.Locator!=null && row.Layer=="skit_event")distance=32;
            if(row.Zone!=null)distance=Math.Max(8,EffectiveZones(row.Owner,row.Zone).First().size.Max()*.65);
            FrameSelection(row,ref distance);
            zoom=distance/CameraDistance();pitch=o==null?24:row.Layer=="npc"?9:row.Layer=="skit_event"?36:row.Layer=="enemy"?29:18;
            Camera();surface.Focus();
            if(other)await LoadActorModels();
            StartOrbitProbe(stop.Token,true);
        }
        private void ClearVisual(string key) {
            var root=Visual(key);
            foreach(ModelVisual3D v in root.Children)targets.Remove(v);
            root.Children.Clear();
        }
        private void AddVisual(string layer,Row row,Model3D model,Matrix3D matrix) {
            var view=new ModelVisual3D { Content=model,Transform=new MatrixTransform3D(matrix) };
            Visual(layer).Children.Add(view);targets[view]=row;
            if(layer=="Prefabs")prefabViews[row.Entry.key]=view;
        }
        private void DrawPrefabs() {
            ClearVisual("Prefabs");prefabViews.Clear();
            foreach(var r in detailEntries.Values.Where(r=>r.Locator!=null && DetailVisible(r.Entry))) {
                if(r.Locator.parts.Length!=0) {
                    foreach(var part in r.Locator.parts) {
                        Model3DGroup partModel;
                        if(!prefabCache.TryGetValue(part.path,out partModel))continue;
                        var local=Matrix3D.Identity;
                        local.Scale(new Vector3D(-part.scale[0],part.scale[1],part.scale[2]));
                        local.Rotate(new Quaternion(new Vector3D(0,0,1),part.rot[2]));
                        local.Rotate(new Quaternion(new Vector3D(1,0,0),part.rot[0]));
                        local.Rotate(new Quaternion(new Vector3D(0,1,0),part.rot[1]));
                        local.Translate(new Vector3D(part.pos[0],part.pos[1],part.pos[2]));
                        local.Append(r.World);
                        AddVisual("Prefabs",r,partModel,local);
                    }
                    continue;
                }
                foreach(string path in r.Locator.models) {
                    Model3DGroup model;
                    if(!prefabCache.TryGetValue(path,out model))continue;
                    var m=Matrix3D.Identity;m.Scale(new Vector3D(-1,1,1));m.Append(r.World);
                    AddVisual("Prefabs",r,model,m);
                }
            }
            DrawObjectMarkers();
        }
        private static Model3D Volume(Zone z,bool highlight) {
            var shape=new MeshGeometry3D();
            var points=shape.Positions;var indices=shape.TriangleIndices;
            if(z.shape==1) {
                for(int i=0;i<8;i++) points.Add(new Point3D(((i&1)-.5)*z.size[0],(((i>>1)&1)-.5)*z.size[1],(((i>>2)&1)-.5)*z.size[2]));
                foreach(int i in new[]{0,1,2,2,1,3,4,6,5,5,6,7,0,4,1,1,4,5,2,3,6,6,3,7,0,2,4,4,2,6,1,5,3,3,5,7})indices.Add(i);
            } else {
                double h=z.shape==2?Math.Max(0,z.height*.5-z.radius):0;
                for(int j=0;j<=13;j++) {
                    double theta=((j>6?j-1:j)/12.0-.5)*Math.PI;
                    for(int i=0;i<20;i++) {
                        double a=i*Math.PI/10,rr=z.radius*Math.Cos(theta);
                        double x=rr*Math.Cos(a),y=Math.Sin(theta)*z.radius+(j>6?h:-h),depth=rr*Math.Sin(a);
                        points.Add(z.direction==0?new Point3D(y,x,depth):z.direction==2?new Point3D(x,depth,y):new Point3D(x,y,depth));
                        if(j==0)continue;
                        int k=j*20+i,b=j*20+(i+1)%20;
                        foreach(var p in new[]{k,b,k-20,b,b-20,k-20})indices.Add(p);
                    }
                }
            }
            var brush=new SolidColorBrush(z.passable?Color.FromArgb(34,90,255,140):highlight?Color.FromArgb(76,0,222,255):z.trigger?Color.FromArgb(35,179,73,239):Color.FromArgb(36,55,159,233));
            var material=new DiffuseMaterial(brush);
            var shell=new GeometryModel3D(shape,material){BackMaterial=material};
            if(z.shape!=1)return shell;
            var group=new Model3DGroup();
            var edges=new MeshGeometry3D();
            double w=Math.Max(highlight?.05:.012,Math.Min(.095,z.size.Max()*.002));
            for(int i=0;i<8;i++)for(int axis=0;axis<3;axis++) {
                if((i&(1<<axis))!=0)continue;
                var a=points[i];var b=points[i|(1<<axis)];
                var u=axis==0?new Vector3D(0,w,0):new Vector3D(w,0,0);
                var v=axis==2?new Vector3D(0,w,0):new Vector3D(0,0,w);
                foreach(var side in new[]{u,v}) {
                    int k=edges.Positions.Count;
                    edges.Positions.Add(a-side); edges.Positions.Add(b-side); edges.Positions.Add(a+side); edges.Positions.Add(b+side);
                    foreach(var index in new[]{0,1,2,2,1,3})edges.TriangleIndices.Add(k+index);
                }
            }
            var ink=new EmissiveMaterial(z.passable?Brushes.LimeGreen:highlight?Brushes.Cyan:z.trigger?Brushes.Orchid:Brushes.DeepSkyBlue);
            group.Children.Add(new GeometryModel3D(edges,ink){BackMaterial=ink});
            group.Children.Add(shell);
            return group;
        }
        private void DrawZones() {
            ClearVisual("Zones");
            foreach(var r in zones) {
                if(r.Hidden)continue;
                bool selected=r==detailPick || r.Owner==detailPick;
                if(studying ? r!=detailPick : !shown.Contains(r.Layer) && !selected)continue;
                var choice=Volumes.SelectedItem as VolumeChoice;
                int index=0;
                foreach(var z in EffectiveZones(r.Owner,r.Zone)){
                bool active=selected && (choice==null || (choice.Source==r.Zone && choice.Index==index));
                index++;
                var m=ZoneWorld(r,z);
                AddVisual("Zones",r,Volume(z,active),m);
                }
            }
            var halo=new Model3DGroup();
            if(detailPick!=null && !studying) {
                var p=detailPick.Center;
                halo.Children.Add(Ring(p.X,-p.Z,Math.Max(.55,Math.Min(6,detailPick.Radius)),.12,Brushes.Gold,(x,z)=>p.Y+.08));
            }
            DrawRoute(halo);
            DrawPhysics(halo);
            Element<ModelVisual3D>("ObjectHighlight").Content=halo;
        }
        private Row[] zones=new Row[0];
        private void QueueDetail() {
            if(detail==null || !detailed)return;
            if(!detailTimer.IsEnabled)detailTimer.Start();
        }
        private void CountLayerViews() {
            if(detail==null)return;
            var views=new HashSet<Row>(targets.Values);
            foreach(var key in actorViews.Keys.Concat(markerKeys.Values)) {
                Row row;
                if(detailEntries.TryGetValue(key,out row))views.Add(row);
            }
            var totals=views.GroupBy(r=>r.Layer).ToDictionary(g=>g.Key,g=>g.Count());
            foreach(var p in layers) {
                int n;totals.TryGetValue(p.Key,out n);
                p.Value.ToolTip=D("В 3D с учётом меток и зон · ","In 3D including markers and volumes · ")+n;
                AutomationProperties.SetItemStatus(p.Value,n.ToString());
            }
            AutomationProperties.SetHelpText(Txt("Count"),String.Join(" ",layers.Keys.Select(k=>k+"="+(totals.ContainsKey(k)?totals[k]:0))));
        }
        private async void RenderDetail() {
            var scene=detail;
            if(scene==null || !detailed)return;
            if(toolDrag!=null)return;
            if(drawing!=null){detailTimer.Start();return;}
            var current=CancellationTokenSource.CreateLinkedTokenSource(stop.Token);drawing=current;
            var token=current.Token;
            var camera=Element<PerspectiveCamera>("SceneCamera");var eye=camera.Position;var look=camera.LookDirection;
            var aspect=Math.Max(.15,viewport.ActualWidth/Math.Max(1,viewport.ActualHeight));
            var mask=new HashSet<string>(shown);var selected=detailPick;
            var watch=Stopwatch.StartNew();
            try {
                bool solo=studying;
                double fov=camera.FieldOfView;
                var frame=await Task.Run(()=>scene.Frame(eye,look,aspect,mask,selected,solo,token,24,fov),token);
                if(token.IsCancellationRequested || scene!=detail || toolDrag!=null)return;
                if(solo!=studying || (solo && selected!=detailPick)){QueueDetail();return;}
                // Preserve visible instances while flying. Rebuilding every WPF visual on
                // every small camera move stalls input on high-density maps.
                var geometry=Visual("Geometry").Children;
                var keep=new HashSet<Row>(frame.Where(x=>x.Model!=null).Select(x=>x.Row));
                for(int index=geometry.Count-1;index>=0;index--) {
                    var view=geometry[index];
                    if(keep.Remove(targets[view]))continue;
                    targets.Remove(view);geometry.RemoveAt(index);
                }
                foreach(var item in frame) {
                    if(item.Model==null) {
                        if(Signs || solo)AddSymbol("Geometry",item.Row);
                    }
                    else if(keep.Contains(item.Row))AddVisual("Geometry",item.Row,item.Model,item.Row.World);
                }
                // Occlusion belongs to the depth buffer. A ray through the centre can
                // intersect a whole floor or wall when the orbit pivot lies behind it.
                if(Environment.GetEnvironmentVariable("SVS_SCENE_TEST")=="1")
                    AutomationProperties.SetHelpText(status,String.Join(" ",geometry.Cast<ModelVisual3D>().Select(view=>targets[view].Id)));
                PaintGpu(true);
                CountLayerViews();RefreshLabels();
                if(frameNumber==0)firstFrame.Stop();
                frameNumber++;
                var d=scene.Data;
                int visible=Visual("Geometry").Children.Cast<ModelVisual3D>().Count(v=>targets[v].Renderer!=0);
                status.Text=D("В кадре ","In view ")+visible+" / "+d.renderers+"   ·   "+d.count+" GameObject   ·   "+d.components+" MonoBehaviour   ·   "+
                    D("Первый кадр ","First frame ")+firstFrame.ElapsedMilliseconds+" ms   ·   "+watch.ElapsedMilliseconds+" ms"+
                    (gpu==null?"   ·   WPF "+gpuError:"   ·   DX11 "+gpu.Count+" → "+gpu.Calls+D(" вызовов"," draws")+D(" · отсечено "," · culled ")+gpu.Culled)+
                    (Environment.GetEnvironmentVariable("SVS_SCENE_TEST")=="1"?"   ·   candidates "+scene.Candidates+"  "+viewport.ActualWidth+"/"+surface.ActualWidth+(gpu==null?"":" texKiB "+gpu.TextureKiB+" saved "+gpu.SavedKiB):"");
                if(scene.PendingInstances>0) {
                    status.Text+=D("   ·   подгружается: ","   ·   streaming: ")+scene.PendingInstances;
                    QueueDetail();
                }
                AutomationProperties.SetItemStatus(status,(scene.PendingInstances>0?"streaming:":"ready:")+d.map+":"+frameNumber+":"+visible+":"+firstFrame.ElapsedMilliseconds+":"+watch.ElapsedMilliseconds);
            } catch(OperationCanceledException) {
            } catch(Exception e) {
                if(!token.IsCancellationRequested)DetailError(e);
            } finally {if(drawing==current)drawing=null;current.Dispose();}
        }
        private bool PickDetail(Point pt) {
            if(detail==null)return false;
            var tag=labels.Hit(pt);
            if(tag!=null && Keyboard.Modifiers!=ModifierKeys.Shift){PickForEdit(tag);return true;}
            Row row=null,zone=null;
            VisualTreeHelper.HitTest(viewport,null,result=>{
                var hit=result as RayMeshGeometry3DHitTestResult;
                if(hit==null)return HitTestResultBehavior.Continue;
                Row test;string key;
                if(targets.TryGetValue(hit.VisualHit,out test)) {
                    if(test.Zone!=null || test.Layer=="collision") {if(zone==null)zone=test;return HitTestResultBehavior.Continue;}
                    row=test;return HitTestResultBehavior.Stop;
                }
                if((instanceKeys.TryGetValue(hit.VisualHit,out key)||markerKeys.TryGetValue(hit.ModelHit,out key)) && detailEntries.TryGetValue(key,out test)) {
                    row=test;return HitTestResultBehavior.Stop;
                }
                return HitTestResultBehavior.Continue;
            },new PointHitTestParameters(pt));
            if(zone!=null && (row==null || Keyboard.Modifiers==ModifierKeys.Shift || layerFilter==zone.Layer))row=zone;
            if(row!=null) PickForEdit(row);
            return row!=null;
        }
    }
}

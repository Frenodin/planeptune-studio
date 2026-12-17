using System;
using System.Collections.Generic;
using System.Globalization;
using System.IO;
using System.Linq;
using System.Reflection;
using System.Threading;
using System.Threading.Tasks;
using System.Windows;
using System.Windows.Controls;
using System.Windows.Input;
using System.Windows.Markup;
using System.Windows.Media;
using System.Windows.Media.Imaging;
using System.Windows.Media.Media3D;

namespace Svs.ModManager
{
    public sealed class PlacementMeshData
    {
        public int map, battle, locator;
        public Dictionary<string,double> center;
        public double radius, extent;
        public PlacementMeshPart[] surfaces;
        public MapObjectInfo[] objects;
        public Dictionary<string,string> textures;
    }

    public sealed class PlacementMeshPart
    {
        public string kind, positions, indices, uv, texture;
        public MapObjectInfo owner;
    }

    internal sealed partial class ScenePlacement : IDisposable
    {
        // The native WPF window belongs to one editor. Its content, names and
        // callbacks belong to one visit only, including when a load is cancelled.
        internal sealed class MapWindow
        {
            private Window frame;
            internal SceneGpu.DeviceCache Devices {get; private set;}

            internal Window Mount(Window template, Window owner, INameScope names)
            {
                if (frame == null) {
                    frame = template;
                    frame.Owner = owner;
                    Devices = new SceneGpu.DeviceCache();
                    frame.Closed += delegate { Devices.Dispose(); frame = null; };
                } else {
                    if (frame.IsVisible || frame.Content != null) throw new InvalidOperationException("Map already open");
                    var content = template.Content;
                    template.Content = null;
                    NameScope.SetNameScope(template, null);
                    template.Close();
                    NameScope.SetNameScope(frame, names);
                    frame.Content = content;
                    if (frame.WindowState == WindowState.Minimized) frame.WindowState = WindowState.Normal;
                }
                return frame;
            }

            internal void Release(Window window)
            {
                if (window != frame) return;
                // Floating tool panes and the performance monitor belong to the old scene.
                foreach (Window child in window.OwnedWindows.Cast<Window>().ToArray()) child.Close();
                FocusManager.SetFocusedElement(window, null);
                window.Content = null;
                NameScope.SetNameScope(window, null);
            }
        }

        private readonly MapWindow browser;
        private readonly INameScope sceneNames;
        private readonly Grid sceneLayout;
        private Action unbind;
        private bool ended;

        private void OnWindowKeyDown(KeyEventHandler h) {
            window.PreviewKeyDown += h;
            unbind += () => window.PreviewKeyDown -= h;
        }
        private void OnWindowKeyUp(KeyEventHandler h) {
            window.PreviewKeyUp += h;
            unbind += () => window.PreviewKeyUp -= h;
        }
        private void OnWindowDeactivated(EventHandler h) {
            window.Deactivated += h;
            unbind += () => window.Deactivated -= h;
        }
        private void OnWindowSizeChanged(SizeChangedEventHandler h) {
            window.SizeChanged += h;
            unbind += () => window.SizeChanged -= h;
        }
        private void CloseView() {
            if (ended) return;
            if (browser == null) window.DialogResult = false;
            else window.Hide();
        }
        private void BrowserClosing(object sender, System.ComponentModel.CancelEventArgs e) {
            if (ended || !window.IsVisible || window.Dispatcher.HasShutdownStarted) return;
            // Hide cannot run inside WPF's Closing callback.
            e.Cancel = true;
            window.Dispatcher.BeginInvoke(new Action(CloseView));
        }
        private void EndVisit() {
            if (ended) return;
            ended = true;
            if (browser != null) window.Closing -= BrowserClosing;
            if (unbind != null) { unbind(); unbind = null; }
            try {
                stop.Cancel();
                ClearDetail();
            } finally {
                if (browser != null) browser.Release(window);
            }
        }

        private readonly Window window;
        private EncounterLocation location;
        private readonly bool overview;
        private readonly bool focusSpawn, readOnly, browseMap;
        public EncounterLocation PickedMap { get; private set; }
        public EncounterArea Area { get; private set; }
        private readonly EncounterLocation initial;
        private CancellationTokenSource request;
        private Point3D focus;
        private bool panning;
        private readonly List<EncounterEnemy> members;
        private readonly Func<EncounterLocation,CancellationToken, PlacementMeshData> readSurface;
        private readonly CancellationTokenSource stop = new CancellationTokenSource();
        private readonly List<MeshGeometry3D> floors = new List<MeshGeometry3D>();
        private readonly Dictionary<string, Model3DGroup> models = new Dictionary<string, Model3DGroup>();
        private readonly Model3DGroup walls = new Model3DGroup();
        private readonly ComboBox selector;
        private Viewport3D viewport;
        private readonly Viewport3D presentation;
        private readonly UserControl surface;
        private readonly TextBlock status;
        private readonly Button apply;
        private double yaw = 16, pitch = 53, zoom = 1;
        private Point drag;
        private bool orbiting;
        public int SelectedIndex { get { return selector.SelectedIndex; } }

        private T Element<T>(string name) where T : class { return (T)sceneNames.FindName(name); }
        private static string Number(double n) { return n.ToString("0.##", CultureInfo.InvariantCulture); }

        public ScenePlacement(Window owner, EncounterLocation location, List<EncounterEnemy> members, int selected,
            Func<EncounterLocation,CancellationToken, PlacementMeshData> readSurface,
            SceneObjectContext objectContext, EncounterLocation[] maps = null, bool focusSpawn = false, bool readOnly = false, bool browseOnly = false, MapWindow browser = null)
        {
            this.location = location; this.members = members; initial=location; overview=maps!=null;
            this.focusSpawn = focusSpawn; this.readOnly = readOnly;
            browseMap=browseOnly;
            this.objectContext=objectContext;
            this.readSurface = readSurface;
            Window template;
            using (var stream = Assembly.GetExecutingAssembly().GetManifestResourceStream("ScenePlacement.xaml"))
                template = (Window)XamlReader.Load(stream);
            sceneNames = NameScope.GetNameScope(template);
            sceneLayout = (Grid)template.Content;
            this.browser = browser;
            if (browser == null) { window = template; window.Owner = owner; }
            else window = browser.Mount(template, owner, sceneNames);
            EditorText.Apply(window);
            foreach (var type in new[]{typeof(Button),typeof(TextBox)}) {
                var style=owner.TryFindResource(type) as Style;
                if (style!=null) window.Resources[type]=style;
            }
            window.MaxWidth = SystemParameters.WorkArea.Width; window.MaxHeight = SystemParameters.WorkArea.Height;
            Element<TextBlock>("SceneLocation").Text = location.MapLabel;
            Element<TextBlock>("SceneEncounter").Text = EditorText.T("Встреча") + " #" + location.battle + "   ·   " +
                EditorText.T("Локатор") + " " + location.locator + "   ·   R " + Number(location.radius);
            selector = Element<ComboBox>("SceneMember");
            selector.ItemsSource = members.Select(e => e.name + "   #" + e.id).ToArray();
            selector.SelectedIndex = selected;
            selector.SelectionChanged += delegate {
                SyncFacing();
                if (floors.Count == 0) return;
                if (focusSpawn) FocusOnSpawn();
                DrawSpawns();
            };
            surface = Element<UserControl>("SceneSurface"); viewport = presentation = Element<Viewport3D>("SceneViewport");
            status = Element<TextBlock>("SceneStatus"); apply = Element<Button>("SceneApply");
            InitializeFacing();
            if (readOnly) {
                apply.Visibility=Visibility.Collapsed;
                surface.Cursor=Cursors.Arrow;
                Element<TextBlock>("SceneControls").SetResourceReference(TextBlock.TextProperty,"Text.SceneViewControls");
            }
            if (overview) {
                var picker=Element<ComboBox>("SceneMap");
                picker.Visibility=Visibility.Visible; picker.ItemsSource=maps;
                picker.SelectedItem=maps.FirstOrDefault(e=>e.map==initial.map) ?? maps[0]; PickedMap=(EncounterLocation)picker.SelectedItem;
                picker.SelectionChanged+=async delegate { PickedMap=(EncounterLocation)picker.SelectedItem; if(sceneLayout.IsLoaded && !ended) await Load(); };
                InitializeMapFinder(maps,picker);
                Element<TextBlock>("SceneLocation").Text=EditorText.T("Центр своей встречи");
                Element<TextBlock>("SceneEncounter").Visibility=Visibility.Collapsed;
                Element<FrameworkElement>("MemberBox").Visibility=Visibility.Collapsed;
                Element<FrameworkElement>("RadiusBox").Visibility=Visibility.Visible;
                Element<CheckBox>("SceneWalls").Visibility=Visibility.Collapsed;
                var slider=Element<Slider>("SceneRadius");
                slider.Value=initial.custom==null?12:initial.radius;
                slider.ValueChanged+=delegate { if(Area!=null) Area.radius=slider.Value; DrawCenter(); };
                apply.Content=EditorText.T("Выбрать центр"); window.Title=EditorText.T("Центр своей встречи");
                pitch=72; yaw=0;
            }
            Element<Button>("SceneBack").Click += delegate { if (!CloseMapFinder()) CloseView(); };
            apply.Click += delegate { window.DialogResult = true; };
            var toggle = Element<CheckBox>("SceneWalls");
            toggle.Checked += delegate { Element<ModelVisual3D>("WallsMesh").Content = walls; };
            toggle.Unchecked += delegate { Element<ModelVisual3D>("WallsMesh").Content = null; };
            surface.MouseRightButtonDown += delegate(object s, MouseButtonEventArgs e) {
                if(brushStroke!=null){AbortStroke();e.Handled=true;return;}
                if(toolDrag!=null){CancelDrag();e.Handled=true;return;}
                if(detailed)surface.Focus();
                drag = e.GetPosition(surface); orbiting = true; surface.CaptureMouse(); e.Handled = true;
            };
            surface.MouseRightButtonUp += delegate { if(orbiting){orbiting = false; surface.ReleaseMouseCapture();} };
            surface.MouseDown += delegate(object s,MouseButtonEventArgs e) {
                if(e.ChangedButton!=MouseButton.Middle || toolDrag!=null)return;
                if(detailed)surface.Focus();
                drag=e.GetPosition(surface); panning=true; surface.CaptureMouse(); e.Handled=true;
            };
            surface.MouseUp += delegate(object s,MouseButtonEventArgs e) {
                if(e.ChangedButton==MouseButton.Middle && panning) { panning=false; surface.ReleaseMouseCapture(); }
            };
            surface.LostMouseCapture += delegate { orbiting = panning = false; CancelDrag(); };
            surface.MouseMove += delegate(object s, MouseEventArgs e) {
                var p = e.GetPosition(surface);
                if(BrushMode && !orbiting && !panning){HoverBrush(p);e.Handled=true;return;}
                if(toolDrag!=null){DragTo(p);e.Handled=true;return;}
                if(detailed && toolMode!=0 && !orbiting && !panning)handles.Highlight(handles.Hit(p));
                if(detailed && detail!=null && (panning || orbiting)) { RotateOrPan(p);return; }
                if(panning) {
                    double factor=location.radius*2.7*zoom/Math.Max(1,viewport.ActualHeight), a=yaw*Math.PI/180;
                    double dx=(drag.X-p.X)*factor, dz=(drag.Y-p.Y)*factor;
                    focus.X+=dx*Math.Cos(a)+dz*Math.Sin(a); focus.Z+=-dx*Math.Sin(a)+dz*Math.Cos(a);
                    drag=p; Camera(); return;
                }
                if (!orbiting) return;
                yaw -= (p.X - drag.X) * .45; pitch = Math.Max(detailed ? -85 : 16, Math.Min(89.95, pitch + (p.Y - drag.Y) * .35));
                drag = p; Camera();
            };
            surface.MouseWheel += delegate(object s, MouseWheelEventArgs e) {
                if(brushStroke!=null){e.Handled=true;return;}
                if(toolDrag!=null){e.Handled=true;return;}
                if(detailed && detail!=null){ DetailWheel(e);return; }
                zoom = Math.Max(overview ? .003 : .18, Math.Min(2.4, zoom * Math.Pow(.88, e.Delta / 120.0))); Camera(); e.Handled = true;
            };
            surface.MouseLeftButtonDown += delegate(object s, MouseButtonEventArgs e) {
                surface.Focus();
                if (detailed) {
                    var p=e.GetPosition(surface);
                    if(!PlaceGate(p) && !PlaceWaypoint(p) && !PlaceInstance(p) && !BeginDrag(p) && PickDetail(p) && e.ClickCount==2)FocusDetail();
                }
                else if (inspecting) PickObject(e.GetPosition(surface));
                else if (!readOnly) Place(e.GetPosition(surface));
                e.Handled = true;
            };
            OnWindowKeyDown(delegate(object s, KeyEventArgs e) {
                if (routeStop != null) {
                    if (e.Key == Key.Escape) routeStop.Cancel();
                    e.Handled = true;
                    return;
                }
                if (e.Key == Key.Escape || (e.SystemKey == Key.Left && Keyboard.Modifiers == ModifierKeys.Alt)) {
                    if (!CancelAreaPanel() && !CancelWaypoint() && !CancelDrag() && !CancelInstance() && !CloseMapFinder() && !CancelEdit() && !EndStudy()) CloseView();
                    e.Handled = true;
                }
            });
            presentation.SizeChanged += delegate { ResizePicking(); Camera(); };
            InitializeObjectTree(browseOnly);
            sceneLayout.Loaded += async delegate { if (!ended) await Load(); };
            if (browser == null) window.Closed += delegate { EndVisit(); };
            else window.Closing += BrowserClosing;
        }

        public bool Edit() {
            try { return window.ShowDialog() == true; }
            finally { EndVisit(); }
        }
        public void Dispose() { EndVisit(); stop.Dispose(); }

        private async Task Load()
        {
            if (request!=null) request.Cancel();
            var current=CancellationTokenSource.CreateLinkedTokenSource(stop.Token); request=current;
            var token=current.Token;
            try {
                ClearDetail();
                ClearObjectTree();
                if(overview) {
                    floors.Clear(); Area=null; apply.IsEnabled=false; zoom=1; focus=new Point3D();
                    foreach(var id in new[]{"SurfaceMesh","ArenaGuides","SpawnObjects"}) Element<ModelVisual3D>(id).Content=null;
                    status.Text=EditorText.T("Загружается поверхность карты…");
                }
                var target=overview?PickedMap:location;
                var data = await Task.Run(() => readSurface(target,token), token);
                if (token.IsCancellationRequested) return;
                if (overview) location=new EncounterLocation { map=target.map, radius=data.radius, center=data.center };
                if (data.map != location.map || data.battle != location.battle || data.locator != location.locator)
                    throw new InvalidOperationException(EditorText.T("Данные сцены не совпали с выбранной встречей."));
                var floor = new Model3DGroup();
                var floorMaterial = GroundMaterial();
                var wallMaterial = new DiffuseMaterial(new SolidColorBrush(Color.FromArgb(60, 127, 163, 172)));
                var artMaterials = new Dictionary<string, Material>();
                foreach (var t in data.textures) {
                    using (var stream = new MemoryStream(Convert.FromBase64String(t.Value))) {
                        var bitmap = BitmapFrame.Create(stream, BitmapCreateOptions.PreservePixelFormat, BitmapCacheOption.OnLoad);
                        var brush = new ImageBrush(bitmap) { TileMode=TileMode.Tile, ViewportUnits=BrushMappingMode.Absolute, Viewport=new Rect(0,0,1,1) };
                        artMaterials.Add(t.Key,new DiffuseMaterial(brush));
                    }
                }
                foreach (var part in data.surfaces) {
                    var mesh = SurfaceMesh(part);
                    bool ground = part.kind == "floor";
                    Material material = part.kind == "art" ? artMaterials[part.texture] : ground ? floorMaterial : wallMaterial;
                    var model = new GeometryModel3D(mesh, material) { BackMaterial = material };
                    if (part.kind == "art") model.Transform = new TranslateTransform3D(0,.025,0);
                    (part.kind == "wall" ? walls : floor).Children.Add(model);
                    if (ground) floors.Add(mesh);
                    RegisterSurface(part.owner,model);
                }
                Element<ModelVisual3D>("SurfaceMesh").Content = floor;
                LoadObjectTree(data, target);
                if(overview) {
                    if(!browseMap && initial.custom!=null && initial.map==target.map)
                        Area=new EncounterArea{center=new Dictionary<string,double>(initial.center),radius=Element<Slider>("SceneRadius").Value};
                    Camera(); DrawCenter();
                    SetSceneStatus(EditorText.T("Щёлкните по полу, чтобы выбрать центр встречи."));
                    if (browseMap) {
                        Element<Button>("DetailToggle").IsEnabled=true;
                        if (Arrival>0 && !detailed) SwitchDetail(true);
                        else if (detailed) BeginDetail();
                    }
                    await LoadActorModels(); return;
                }
                if (Element<CheckBox>("SceneWalls").IsChecked == true) Element<ModelVisual3D>("WallsMesh").Content = walls;
                DrawGuides();
                if (focusSpawn) { zoom=.68; FocusOnSpawn(); } else Camera();
                DrawSpawns();
                SetSceneStatus(EditorText.T("Загрузка моделей…"));
                await LoadActorModels();
                if (token.IsCancellationRequested) return;
                DrawSpawns();
                SetSceneStatus(EditorText.T(readOnly ? "Просмотр точки. Для редактирования исправьте отмеченные поля противника." :
                    "Выберите противника и укажите точку внутри круга."));
            } catch (Exception ex) {
                if (!token.IsCancellationRequested) status.Text = (floors.Count == 0 ? "" : EditorText.T("Модель не загружена") + " · ") + ex.GetBaseException().Message;
            } finally { if(request==current) request=null; current.Dispose(); }
        }

        private static MeshGeometry3D SurfaceMesh(PlacementMeshPart part)
        {
            byte[] raw = Convert.FromBase64String(part.positions), faces = Convert.FromBase64String(part.indices);
            byte[] tex = part.uv == null ? null : Convert.FromBase64String(part.uv);
            var points = new Point3DCollection(raw.Length / 12);
            var uv = new PointCollection(raw.Length / 12);
            for (int i = 0; i < raw.Length; i += 12) {
                double x = BitConverter.ToSingle(raw, i), y = BitConverter.ToSingle(raw, i + 4), z = BitConverter.ToSingle(raw, i + 8);
                points.Add(new Point3D(x,y,-z));
                int j = i/12*8;
                uv.Add(tex == null ? new Point(x/2,z/2) : new Point(BitConverter.ToSingle(tex,j),BitConverter.ToSingle(tex,j+4)));
            }
            var indices = new int[faces.Length / 4]; Buffer.BlockCopy(faces, 0, indices, 0, faces.Length);
            var mesh = new MeshGeometry3D { Positions = points, TextureCoordinates = uv, TriangleIndices = new Int32Collection(indices) };
            mesh.Freeze(); return mesh;
        }

        private static DiffuseMaterial GroundMaterial()
        {
            var tile = new GeometryDrawing(new SolidColorBrush(Color.FromRgb(116, 154, 150)),
                new Pen(new SolidColorBrush(Color.FromRgb(89, 125, 125)), .022), new RectangleGeometry(new Rect(0,0,1,1)));
            var brush = new DrawingBrush(tile) { TileMode = TileMode.Tile, Viewport = new Rect(0,0,1,1), ViewportUnits = BrushMappingMode.Absolute };
            return new DiffuseMaterial(brush);
        }

        private double CameraDistance()
        {
            var camera = Element<PerspectiveCamera>("SceneCamera");
            double aspect = viewport.ActualWidth / Math.Max(1, viewport.ActualHeight);
            return location.radius*(overview?1.14*Math.Max(1,aspect)/Math.Tan(camera.FieldOfView*Math.PI/360)+.36:Math.Max(2.65,1.97*aspect));
        }

        private void UpdateFieldAngle(PerspectiveCamera camera) {
            double fov=48;
            if(detailed && Element<CheckBox>("DetailWide").IsChecked==true && viewport.ActualHeight>0 && viewport.ActualWidth>0) {
                // Unity stores vertical FOV. WPF uses horizontal degrees.
                double tangent=Math.Tan(60.05641*Math.PI/360)*viewport.ActualWidth/viewport.ActualHeight;
                fov=Math.Min(175,Math.Atan(tangent)*360/Math.PI);
            }
            if(Math.Abs(camera.FieldOfView-fov)>.00001)camera.FieldOfView=fov;
        }
        private void Camera()
        {
            var camera = Element<PerspectiveCamera>("SceneCamera");
            if(detailed)UpdateFieldAngle(camera);
            double a = yaw * Math.PI / 180, b = pitch * Math.PI / 180;
            double distance=CameraDistance()*zoom;
            var eye = new Point3D(Math.Sin(a)*Math.Cos(b)*distance, Math.Sin(b)*distance, Math.Cos(a)*Math.Cos(b)*distance);
            camera.FarPlaneDistance=Math.Max(500,distance+location.radius*5);
            camera.Position = focus+(Vector3D)eye; camera.LookDirection = focus-camera.Position;
            if (detailed) { UpdateNavigation(camera);QueueDetail(); return; }
            if (overview && inspecting && objects.Count>0 && Math.Abs(drawnMarkerSize-MarkerSize)>.025) DrawObjectMarkers();
        }

        private void FocusOnSpawn()
        {
            var spawn = members[SelectedIndex];
            focus = new Point3D(spawn.x, FloorAt(spawn.x, spawn.z) ?? 0, -spawn.z);
            Camera();
        }

        // The native encounter stores horizontal offsets. On overlapping floors use the level nearest its locator.
        private double? FloorAt(double x, double z, double nearY=0)
        {
            double? best = null;
            foreach (var mesh in floors) {
                var ix = mesh.TriangleIndices; var v = mesh.Positions;
                for (int i=0; i<ix.Count; i+=3) {
                    var a=v[ix[i]]; var b=v[ix[i+1]]; var c=v[ix[i+2]];
                    var ab=b-a; var ac=c-a;
                    double det=ab.X*ac.Z-ac.X*ab.Z;
                    if (Math.Abs(det)<.000001) continue;
                    double u=((x-a.X)*ac.Z-(-z-a.Z)*ac.X)/det, w=(ab.X*(-z-a.Z)-ab.Z*(x-a.X))/det;
                    if (u < -.00001 || w < -.00001 || u+w>1.00001) continue;
                    double y=a.Y+u*ab.Y+w*ac.Y;
                    if (!best.HasValue || Math.Abs(y-nearY)<Math.Abs(best.Value-nearY)) best=y;
                }
            }
            return best;
        }

        private void Place(Point point)
        {
            if (floors.Count == 0) return;
            Point3D? floorPoint = null;
            VisualTreeHelper.HitTest(viewport, null, result => {
                var hit = result as RayMeshGeometry3DHitTestResult;
                if (hit == null || !floors.Contains(hit.MeshHit)) return HitTestResultBehavior.Continue;
                if (overview) { floorPoint=hit.PointHit; return HitTestResultBehavior.Stop; }
                var h = FloorAt(hit.PointHit.X, -hit.PointHit.Z);
                if (!h.HasValue || Math.Abs(h.Value-hit.PointHit.Y)>.18) return HitTestResultBehavior.Continue;
                floorPoint = hit.PointHit; return HitTestResultBehavior.Stop;
            }, new PointHitTestParameters(point));
            if (!floorPoint.HasValue) { status.Text=EditorText.T("Выберите доступный пол на уровне встречи."); return; }
            if(overview) {
                var p=floorPoint.Value;
                Area=new EncounterArea { radius=Element<Slider>("SceneRadius").Value, center=new Dictionary<string,double> {
                    {"x",location.center["x"]+p.X}, {"y",location.center["y"]+p.Y}, {"z",location.center["z"]-p.Z} } };
                DrawCenter(); status.Text=EditorText.T("Точка выбрана."); return;
            }
            double x=Math.Round(floorPoint.Value.X,2), z=Math.Round(-floorPoint.Value.Z,2);
            if (x*x+z*z > location.radius*location.radius+.00001) { status.Text=EditorText.T("Точка за пределами радиуса встречи."); return; }
            if (!FloorAt(x,z).HasValue) { status.Text=EditorText.T("Выберите доступный пол на уровне встречи."); return; }
            members[SelectedIndex].x=x; members[SelectedIndex].z=z;
            UpdateDraftPoint(SelectedIndex);
            RefreshActorViews();
            DrawSpawns(); status.Text=EditorText.T("Точка выбрана.");
        }

        private static GeometryModel3D Ring(double x, double z, double radius, double width, Brush color, Func<double,double,double> height)
        {
            var mesh = new MeshGeometry3D();
            for (int i=0;i<=72;i++) {
                double angle=i*Math.PI/36, dx=Math.Cos(angle), dz=Math.Sin(angle);
                foreach(double r in new[]{radius-width,radius}) {
                    double px=x+dx*r, pz=z+dz*r;
                    mesh.Positions.Add(new Point3D(px,height(px,pz)+.065,-pz));
                }
                if(i==0)continue;
                int j=i*2;
                foreach(int index in new[]{j-2,j,j+1,j-2,j+1,j-1})mesh.TriangleIndices.Add(index);
            }
            var material=new EmissiveMaterial(color);
            return new GeometryModel3D(mesh,material){BackMaterial=material};
        }

        private void DrawGuides()
        {
            var group = new Model3DGroup();
            group.Children.Add(Ring(0,0,location.radius,.09,Brushes.Wheat,(x,z) => FloorAt(x,z) ?? 0));
            foreach (var stock in location.stockRows) {
                double x=stock["position_x_"], z=stock["position_z_"], ground=FloorAt(x,z)??0;
                group.Children.Add(Ring(x,z,.45,.16,Brushes.SlateGray,(px,pz)=>ground));
            }
            Element<ModelVisual3D>("ArenaGuides").Content=group;
        }

        private void DrawCenter()
        {
            double r=Element<Slider>("SceneRadius").Value;
            Element<Label>("RadiusLabel").Content=EditorText.T("Радиус арены")+"   "+Number(r)+EditorText.T(" м");
            Element<TextBlock>("SceneCoords").Text=Area==null?"":EditorText.T("Мировые координаты");
            var world=Element<TextBlock>("SceneWorld"); world.Text="";
            apply.IsEnabled=Area!=null;
            if(Area==null)return;
            var c=Area.center;
            double x=c["x"]-location.center["x"], y=c["y"]-location.center["y"], z=c["z"]-location.center["z"];
            var guides=new Model3DGroup();
            foreach(double size in new[]{r,.65})guides.Children.Add(Ring(x,z,size,Math.Min(.23,size*.35),Brushes.Gold,(px,pz)=>y));
            Element<ModelVisual3D>("ArenaGuides").Content=guides;
            world.Text="X "+Number(c["x"])+"   Y "+Number(c["y"])+"   Z "+Number(c["z"]);
        }

        private void DrawSpawns()
        {
            var group = new Model3DGroup();
            ringKeys.Clear();
            bool inside=true;
            for (int i=0;i<members.Count;i++) {
                var e=members[i]; double? floor=FloorAt(e.x,e.z); double y=floor??0;
                inside &= floor.HasValue && e.x*e.x+e.z*e.z<=location.radius*location.radius+.00001;
                string key=MapObjectInfo.CopyKey(location.battle,i);
                bool selectedRing=inspecting?selectedObject!=null && selectedObject.key==key:i==SelectedIndex;
                var ring=Ring(e.x,e.z,.65,.16,selectedRing?Brushes.Gold:Brushes.Turquoise,(px,pz)=>y);
                group.Children.Add(ring); ringKeys[ring]=key;
                if (e.yaw.HasValue && i==SelectedIndex && !inspecting) group.Children.Add(FacingArrow(e.x,y,-e.z,e.yaw.Value));
            }
            var selected=members[SelectedIndex]; double groundY=FloorAt(selected.x,selected.z)??0;
            Element<ModelVisual3D>("SpawnObjects").Content=group;
            if (inspecting) DrawObjectMarkers();
            Element<TextBlock>("SceneCoords").Text=EditorText.T("От центра встречи")+"   X "+Number(selected.x)+"   Z "+Number(selected.z);
            Element<TextBlock>("SceneWorld").Text=EditorText.T("Мировые координаты")+"   X "+Number(selected.x+location.center["x"])+"   Y "+
                Number(groundY+location.center["y"])+"   Z "+Number(selected.z+location.center["z"]);
            apply.IsEnabled=inside && (!training || (models.ContainsKey(trainingAsset) && actorViews.ContainsKey(MapObjectInfo.CopyKey(location.battle,0)) && (selected.x!=0 || selected.z!=0)));
        }
    }
}

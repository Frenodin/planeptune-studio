using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.IO;
using System.Linq;
using System.Reflection;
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
using System.Windows.Media.Media3D;
using System.Windows.Threading;

namespace Svs.ModManager
{
    internal sealed partial class ModelPreview
    {
        private sealed class TextureIssue {
            public string reason {get;set;}
            public string slot {get;set;}
            public string name {get;set;}
        }
        private sealed class SurfaceUse
        {
            public long id { get; set; }
            public string name { get; set; }
        }

        private sealed class SceneData
        {
            internal string cacheKey;
            public SurfaceUse[] sourcePlacements {get;set;}
            public string roofTexture {get;set;}
            public MeshData[] meshes { get; set; }
            public Dictionary<string, string> textures { get; set; }
            public AnimationSource animation { get; set; }
            public string[] equipment {get;set;}
            public string[] missingParts {get;set;}
            public bool inactivePreview {get;set;}
            public bool particleMeshes {get;set;}
            public string[] materialNotes {get;set;}
            public int missingDiffuse { get; set; }
            public int skippedTriangles { get; set; }
            public TextureIssue[] textureIssues {get;set;}
            public string animationError { get; set; }
            public ModelMaterial[] materials { get; set; }
            public Dictionary<string,string> maps { get; set; }
            public int savedMaterials { get; set; }
            public string project { get; set; }
            public string materialError { get; set; }
            public FittedOutfit outfit { get; set; }
        }

        private sealed class MeshData
        {
            public string node {get;set;}
            public string rig {get;set;}
            public string instances {get;set;}
            public string normals { get; set; }
            public string positions { get; set; }
            public string uv { get; set; }
            public PartData[] parts { get; set; }
        }

        private sealed class PartData
        {
            public int portraitLayer {get;set;}
            public TexturePreview.Map[] sourceMaps {get;set;}
            public string sourcePart {get;set;}
            public string blendParent {get;set;}
            public bool outline {get;set;}
            public string emission {get;set;}
            public string indices { get; set; }
            public string texture { get; set; }
            public string material { get; set; }
            public string materialNote { get; set; }
        }

        private readonly Window window;
        private readonly string python, script, game;
        private readonly ModelVisual3D model;
        private readonly PerspectiveCamera camera;
        private readonly Border surface;
        private readonly TextBlock status;
        private readonly Slider yaw, zoom;
        private readonly ComboBox variants;
        private readonly CatalogRecord record;
        private CancellationTokenSource pending;
        private Point origin;
        private double pitch = 8;
        private bool stageSurface;
        private bool portraitMode;

        public static void Show(Window owner, string python, string script, string game, CatalogRecord record, CatalogRecord[] catalog)
        {
            var preview = new ModelPreview(owner, python, script, game, record, catalog);
            preview.window.ShowDialog();
        }

        private readonly string sourceReader;
        internal static void ShowSource(Window owner,string python,string script,string game,CatalogRecord hero,string reader,string svs=null,CatalogRecord[] stock=null,WorldBridge bridge=null)
        {
            var preview=new ModelPreview(owner,python,script,game,hero,new CatalogRecord[0],reader);
            preview.bridge=bridge;
            if(hero.kind=="map" && game.Contains("|") && stock!=null)preview.EnableWorldEditing(svs,stock);
            preview.window.ShowDialog();
        }

        private ModelPreview(Window owner, string pythonPath, string scriptPath, string gamePath, CatalogRecord record, CatalogRecord[] catalog, string reader=null)
        {
            sourceReader=reader;
            python = pythonPath;
            this.record = record;
            script = scriptPath;
            game = gamePath;
            using (var stream = Assembly.GetExecutingAssembly().GetManifestResourceStream("ModelWindow.xaml"))
                window = (Window)XamlReader.Load(stream);
            window.Owner = owner;
            EditorText.Apply(window);
            bool world=record.prefab!=null && record.prefab.asset=="@world.glb";
            window.Title = (world?"":EditorText.T("Модель · ")) + record.Name;
            if(world){
                pitch=60;
                UI<Button>("CopyModelId").Content=EditorText.English?"Copy map ID":"Копировать ID карты";
            }
            if (sourceReader!=null) {
                window.Width=Math.Min(1250,SystemParameters.WorkArea.Width*.92);
                window.Height=Math.Min(900,SystemParameters.WorkArea.Height*.91);
            }
            window.MaxWidth = SystemParameters.WorkArea.Width;
            window.MaxHeight = SystemParameters.WorkArea.Height;
            model = (ModelVisual3D)window.FindName("CharacterModel");
            camera = (PerspectiveCamera)window.FindName("ModelCamera");
            surface = (Border)window.FindName("OrbitSurface");
            status = (TextBlock)window.FindName("ModelStatus");
            yaw = (Slider)window.FindName("ModelYaw");
            zoom = (Slider)window.FindName("ModelZoom");
            if(world){zoom.Maximum=12;zoom.Value=1.35;InitWorldGpu();}
            variants = (ComboBox)window.FindName("ModelVariant");
            StudioMonitor.Attach(window,()=>worldGpu);
            SetupBlender(world);
            SetupVersions(world);
            InitializeAnimation();
            InitializeMaterials();
            InitializeFitting(reader==null?catalog:null);
            if(reader!=null) {
                AutomationProperties.SetAutomationId(window,"RebirthPreview");
                UI<Button>("ShowMaterials").Visibility=Visibility.Collapsed;
            }
            ((TextBlock)window.FindName("ModelName")).Text = record.Name;
            var models = new[] { record.prefab }.Concat(record.prefabVariants ?? new GameAsset[0])
                .Where(asset => asset != null).GroupBy(asset=>new {asset.role,asset.asset}).Select(group=>group.First()).ToList();
            if(record.kind=="resource" && models.Count>1){
                UI<Label>("VariantLabel").Content=EditorText.English?"Show":"Показать";
                AutomationProperties.SetName(variants,EditorText.English?"Character or file":"Персонаж или файл");
            }
            variants.DisplayMemberPath="VariantName";
            variants.ItemsSource = models;
            variants.SelectedIndex = 0;
            if (record.kind=="hero" && models.Any(m=>m.role=="hdd")) {
                string form=EditorText.T("Форма персонажа");
                ((Label)window.FindName("VariantLabel")).Content=form;
                AutomationProperties.SetName(variants,form);
            }
            ((Border)window.FindName("VariantPanel")).Visibility = models.Count > 1 || record.kind=="hero" ? Visibility.Visible : Visibility.Collapsed;
            if (record.kind=="hero" && models.Count==1) {
                ((Label)window.FindName("VariantLabel")).Visibility=Visibility.Collapsed;
                variants.Visibility=Visibility.Collapsed;
            }
            variants.SelectionChanged += delegate(object sender, SelectionChangedEventArgs e) {
                if (!window.IsLoaded || restoringVariant) return;
                if (MayLeaveMaterials()) {
                    if (fitting) RefreshFitting(true);
                    LoadSelected();
                }
                else if (e.RemovedItems.Count==1) {
                    restoringVariant=true;
                    try {variants.SelectedItem=e.RemovedItems[0];} finally {restoringVariant=false;}
                }
            };
            window.Loaded += delegate { LoadSelected(); };
            var spin = (CheckBox)window.FindName("Spin");
            var timer = new DispatcherTimer { Interval = TimeSpan.FromMilliseconds(33) };
            var clock = new Stopwatch();
            timer.Tick += delegate {
                var elapsed = clock.Elapsed.TotalSeconds;
                clock.Restart();
                if (!surface.IsMouseCaptured) yaw.Value = (yaw.Value + 180 + Math.Min(elapsed, 0.1) * 32) % 360 - 180;
            };
            spin.Checked += delegate { clock.Restart(); timer.Start(); };
            spin.Unchecked += delegate { timer.Stop(); clock.Stop(); };
            ((Button)window.FindName("ModelBack")).Click += delegate { window.Close(); };
            ((Button)window.FindName("CopyModelId")).Click += delegate {
                var selected=variants.SelectedItem as GameAsset;
                if (selected==null) return;
                try { Clipboard.SetText(record.kind=="resource" ? selected.pathID : (displayedOutfit==null ? selected.modelId ?? record.model : displayedOutfit.model).ToString()); }
                catch (System.Runtime.InteropServices.ExternalException ex) { status.Text = ex.Message; }
            };
            window.PreviewKeyDown += delegate(object sender, KeyEventArgs e) {
                if (e.Key == Key.Escape || (e.SystemKey == Key.Left && Keyboard.Modifiers == ModifierKeys.Alt)) {
                    e.Handled = true;
                    if (materialPane.IsVisible || fitPane.IsVisible) SetInspector(null); else window.Close();
                }
            };
            window.Closing += delegate(object sender, System.ComponentModel.CancelEventArgs e) { if (!MayLeaveMaterials()) e.Cancel=true; };
            window.Closed += delegate { timer.Stop(); EndAnimation(); if (pending != null) pending.Cancel(); };
            surface.SizeChanged += delegate { Frame(); };
            yaw.ValueChanged += delegate { Frame(); };
            zoom.ValueChanged += delegate { Frame(); };
            ((Button)window.FindName("ResetView")).Click += delegate { spin.IsChecked = false; worldFocus=null; pitch = portraitMode?0:world?60:stageSurface?28:8; yaw.Value = portraitMode?0:15; zoom.Value = world?1.35:stageSurface?1.5:1; Frame(); };
            UI<Button>("SourceInspect").Click+=delegate{if(inspectSource!=null)inspectSource(null);};
            Point down=new Point();
            bool picking=false;
            surface.MouseLeftButtonDown += delegate(object sender, MouseButtonEventArgs e) {
                picking=inspectSource!=null;
                down=origin=e.GetPosition(surface);
                surface.CaptureMouse();
            };
            surface.MouseMove += delegate(object sender, MouseEventArgs e) {
                if (!surface.IsMouseCaptured) return;
                var next = e.GetPosition(surface);
                if(picking && (next-down).Length<4)return;
                picking=false;
                pitch = Math.Max(-85, Math.Min(85, pitch + (next.Y - origin.Y) * 0.4));
                double angle = (yaw.Value - (next.X - origin.X) * 0.6) % 360;
                yaw.Value = angle < -180 ? angle + 360 : angle > 180 ? angle - 360 : angle;
                origin = next;
                Frame();
            };
            surface.MouseLeftButtonUp += delegate(object sender, MouseButtonEventArgs e) {
                bool clicked=picking && surface.IsMouseCaptured && (e.GetPosition(surface)-down).Length<4;
                picking=false;surface.ReleaseMouseCapture();
                if(clicked)PickSourceMaterial(e.GetPosition(UI<Viewport3D>("ModelViewport")));
            };
            surface.MouseWheel += delegate(object sender, MouseWheelEventArgs e) {
                zoom.Value = Math.Max(zoom.Minimum, Math.Min(zoom.Maximum, zoom.Value * Math.Pow(1.12, e.Delta / 120.0)));
                e.Handled = true;
            };
        }

        private void BindSurfaceUses(SceneData scene, GameAsset file)
        {
            var uses=scene.sourcePlacements;
            if(uses==null || uses.Length<2 || variants.Items.Count!=1 || file==null ||
               !file.asset.StartsWith("@file/20/",StringComparison.Ordinal) ||
               !file.asset.EndsWith(".mesh",StringComparison.OrdinalIgnoreCase))return;
            stageSurface=true;
            pitch=28;
            zoom.Value=1.5;
            string label=EditorText.English?"Scene":"Сцена";
            var choices=uses.Select((use,index)=>new GameAsset{
                asset=file.asset+(index==0?"":"@use/"+use.id.ToString(System.Globalization.CultureInfo.InvariantCulture)),
                bundle=file.bundle,pathID=file.pathID,PreviewCaption=use.name+"  ·  #"+use.id
            }).ToArray();
            restoringVariant=true;
            try {
                variants.ItemsSource=choices;
                variants.SelectedIndex=0;
                UI<Label>("VariantLabel").Content=label;
                UI<Label>("VariantLabel").Margin=new Thickness(0,0,10,0);
                AutomationProperties.SetName(variants,label);
                UI<Border>("VariantPanel").Visibility=Visibility.Visible;
            } finally {restoringVariant=false;}
        }

        private async void LoadSelected()
        {
            ClearSourceParts();
            CloseLook();
            RememberFittingMotion();
            EndAnimation();
            ClearMaterials();
            if (pending != null) pending.Cancel();
            var request = new CancellationTokenSource();
            pending = request;
            exchangeScene=null;
            versionModel=null;
            UI<Button>("VersionTools").IsEnabled=false;
            if(worldGpu!=null)StopWorldGpu();
            model.Content = null;
            var ground = (ModelVisual3D)window.FindName("GroundModel");
            ground.Content = null;
            var selected=variants.SelectedItem as GameAsset;
            string asset=selected==null ? null : selected.asset;
            int[] outfit=FittingRequest();
            displayedOutfit=null;
            if (outfit!=null) RefreshFitting(false);
            if (selected!=null) ((TextBlock)window.FindName("ModelIdentity")).Text=record.Category+" #"+record.id+
                "    ·    "+EditorText.T("Модель")+" #"+(selected.modelId ?? record.model)+"    ·    "+
                Path.GetFileNameWithoutExtension(asset.Split('?')[0]);
            if(record.kind=="resource" && selected!=null){
                UI<TextBlock>("ModelIdentity").Text=selected.bundle+"   ·   #"+selected.pathID;
                if(asset.StartsWith("@motion/") || asset.StartsWith("@pose/"))UI<Button>("CopyModelId").Content=EditorText.English?"Copy clip ID":"Копировать ID клипа";
                UI<TextBlock>("ModelName").Text=asset.StartsWith("@player/")?asset.Split(new[]{'/'},5)[4].Split('?')[0]:record.Name;
            }
            if(asset=="@world.glb")UI<TextBlock>("ModelIdentity").Text=EditorText.English?"Static environment · GLB":"Статическое окружение · GLB";
            status.Text = EditorText.T("Чтение геометрии и текстур…");
            AutomationProperties.SetItemStatus(status, "");
            try
            {
                if (asset == null) throw new InvalidDataException(EditorText.T("Префаб модели не найден в индексе."));
                var preview = await Task.Run(() => {
                    var scene=ReadScene(python,script,game,asset,request.Token,null,record.item==null,true,outfit,sourceReader);
                    return new {Scene=scene, Model=CreateModel(scene,request.Token)};
                }, request.Token);
                if (request.IsCancellationRequested) return;
                if(sourceReader!=null)BindSurfaceUses(preview.Scene,selected);
                if(asset!="@world.glb")exchangeScene=preview.Scene;
                var displayed=BindMaterials(preview.Scene,preview.Model);
                displayedOutfit=preview.Scene.outfit;
                if (displayedOutfit!=null) {
                    asset=displayedOutfit.body;
                    UI<TextBlock>("ModelIdentity").Text=record.Category+" #"+record.id+"    ·    "+T("Модель")+" #"+
                        displayedOutfit.model+"    ·    "+Path.GetFileNameWithoutExtension(asset);
                    ShowFittedOutfit();
                }
                model.Content = displayed;
                if(exchangeScene!=null && displayed.Children.All(x=>x is GeometryModel3D)){
                    versionModel=displayed;
                    UI<Button>("VersionTools").IsEnabled=true;
                }
                viewBounds=preview.Model.Bounds;
                ground.Content = asset=="@world.glb" || preview.Scene.sourcePlacements!=null ? null : Platform(viewBounds);
                Frame();
                status.Text = EditorText.T("Модель загружена · ") + (asset=="@world.glb"?record.Name:
                    preview.Scene.sourcePlacements!=null?Path.GetFileName(record.Name):Path.GetFileName(asset.Split('?')[0]));
                if(preview.Scene.equipment!=null && preview.Scene.equipment.Length>0)
                    status.Text=(sourceReader==null?"":status.Text+"   ·   ")+(EditorText.English?"Outfit · ":"Комплект · ")+String.Join(" · ",preview.Scene.equipment);
                if(preview.Scene.inactivePreview)
                    status.Text+=EditorText.English?" · Includes inactive objects":" · Показаны выключенные объекты";
                if(preview.Scene.particleMeshes)
                    status.Text+=EditorText.English?" · Emitter meshes without simulation":" · Геометрия эмиттеров без симуляции частиц";
                if(preview.Scene.skippedTriangles>0)
                    status.Text+=(EditorText.English?" · Damaged triangles skipped · ":" · Пропущено повреждённых треугольников · ")+preview.Scene.skippedTriangles;
                if(preview.Scene.missingDiffuse>0)
                    status.Text+=(EditorText.English?" · Neutral materials without textures: ":" · Материалы без текстур показаны серым · ")+preview.Scene.missingDiffuse;
                status.ToolTip = record.kind=="resource"?record.Name:asset=="@world.glb"?game:asset;
                if(preview.Scene.materialNotes!=null){
                    var notes=preview.Scene.materialNotes.Select(SurfaceNote).Where(x=>x!=null).Distinct().ToArray();
                    if(notes.Length>0){
                        status.ToolTip=status.ToolTip+"\n"+String.Join("\n",notes);
                        if(preview.Scene.missingDiffuse==0)
                            status.Text+=EditorText.English?" · Material details":" · Пояснения к материалам";
                    }
                }
                if(preview.Scene.textureIssues!=null && preview.Scene.textureIssues.Length>0){
                    string[] lines=preview.Scene.textureIssues.Select(i=>TexturePreview.Describe(
                        i.reason+" · "+i.slot+" → "+i.name,EditorText.English)).ToArray();
                    status.ToolTip=status.ToolTip+"\n"+String.Join("\n",lines.Take(12));
                    if(preview.Scene.textureIssues[0].reason!="unassigned")status.Text+=" · "+lines[0];
                }
                if(preview.Scene.animation!=null && preview.Scene.animation.imported!=null)
                    status.Text=record.Name;
                if(sourceReader!=null && (asset.StartsWith("@player/") || asset.StartsWith("@file/") || asset.StartsWith("@item/")))
                    BindSourceParts(preview.Scene,displayed,ground);
                if ((sourceReader==null && record.item==null) || (preview.Scene.animation!=null && preview.Scene.animation.imported!=null)) OpenAnimation(preview.Scene,displayed);
            }
            catch (Exception ex)
            {
                if (request.IsCancellationRequested) return;
                status.Text = ex.GetBaseException().Message;
                if(asset!=null && (asset.StartsWith("@motion/") || asset.StartsWith("@pose/")))status.Text=MotionFailure(status.Text);
                status.ToolTip = status.Text;
                AutomationProperties.SetItemStatus(status, EditorText.T("Ошибка"));
                if (fitting) UI<TextBlock>("FitSummary").Text=status.Text;
            }
            finally
            {
                if (pending == request) pending = null;
                request.Dispose();
            }
        }

        internal static Model3DGroup ReadModel(string python, string script, string game, string asset, CancellationToken token,
            IEnumerable<RoomPart> mounts = null)
        {
            return CreateModel(ReadScene(python,script,game,asset,token,mounts,false),token);
        }

        private static SceneData ReadScene(string python,string script,string game,string asset,CancellationToken token,
            IEnumerable<RoomPart> mounts,bool animations,bool materials=false,int[] outfit=null,string reader=null)
        {
            string args = "--game " + StatusScreen.Argument(game) +
                " --asset " + StatusScreen.Argument(asset);
            if (animations) args+=" --animations";
            args+=materials ? " --materials" : " --saved-appearance";
            if (outfit!=null) args+=" --try-on "+String.Join(" ",outfit.Select(id=>id.ToString(System.Globalization.CultureInfo.InvariantCulture)));
            if (mounts != null) foreach (var part in mounts)
                args += " --mount " + StatusScreen.Argument(part.socket) + " " + StatusScreen.Argument(part.asset);
            if(reader!=null) args="--game "+StatusScreen.Argument(game)+" --asset "+StatusScreen.Argument(asset)+" --reader "+StatusScreen.Argument(reader);
            var info = EditorRuntime.Command(python, script, args);
            string payload;
            using (var process = Process.Start(info))
            using (token.Register(delegate {
                try { if (!process.HasExited) process.Kill(); }
                catch (InvalidOperationException) { }
                catch (System.ComponentModel.Win32Exception) { }
            }))
            {
                var output = process.StandardOutput.ReadToEndAsync();
                var errors = process.StandardError.ReadToEndAsync();
                process.WaitForExit();
                token.ThrowIfCancellationRequested();
                string error = errors.GetAwaiter().GetResult().Trim();
                if (process.ExitCode != 0) throw new InvalidDataException(error.Length == 0 ? EditorText.T("Не удалось прочитать модель.") : error);
                payload = output.GetAwaiter().GetResult();
            }
            var parser = new JavaScriptSerializer { MaxJsonLength = Int32.MaxValue };
            var scene=parser.Deserialize<SceneData>(payload);
            if(payload.Length<32000000)scene.cacheKey="model/"+PreviewCache.Hash(payload);
            return scene;
        }

        internal static Model3DGroup ReadPacked(string json,CancellationToken token, Dictionary<string,Material> shared) {
            token.ThrowIfCancellationRequested();
            string key="model/"+PreviewCache.Hash(json);
            var cached=PreviewCache.Get<Model3DGroup>(key);
            if(cached!=null)return cached;
            var scene=new JavaScriptSerializer {MaxJsonLength=Int32.MaxValue}.Deserialize<SceneData>(json);
            scene.cacheKey=key;
            return CreateModel(scene,token,shared);
        }

        private static Model3DGroup CreateModel(SceneData scene,CancellationToken token, Dictionary<string,Material> shared=null)
        {
            token.ThrowIfCancellationRequested();
            var reused=scene.cacheKey==null?null:PreviewCache.Get<Model3DGroup>(scene.cacheKey);
            if(reused!=null)return reused;
            long cost=4096;
            var materials = new Dictionary<string, Material>();
            materials.Add("", new DiffuseMaterial(Brushes.Gray));
            foreach (var texture in scene.textures) {
                token.ThrowIfCancellationRequested();
                var bytes=Convert.FromBase64String(texture.Value);
                string fingerprint;
                using(var digest=System.Security.Cryptography.SHA256.Create())
                    fingerprint="paint/"+Convert.ToBase64String(digest.ComputeHash(bytes));
                Material paint;
                if(shared==null || !shared.TryGetValue(fingerprint,out paint)) {
                    paint=PreviewCache.Get<Material>(fingerprint);
                    if(paint==null)using(var image=new MemoryStream(bytes)){
                        var bitmap=BitmapFrame.Create(image,BitmapCreateOptions.PreservePixelFormat,BitmapCacheOption.OnLoad);
                        var rgba=new FormatConvertedBitmap(bitmap,PixelFormats.Bgra32,null,0);
                        int stride=checked(rgba.PixelWidth*4);
                        var pixels=new byte[checked(stride*rgba.PixelHeight)];
                        rgba.CopyPixels(pixels,stride,0);
                        var source=BitmapSource.Create(rgba.PixelWidth,rgba.PixelHeight,96,96,PixelFormats.Bgra32,null,pixels,stride);
                        source.Freeze();
                        var brush=new ImageBrush(source){TileMode=TileMode.Tile,ViewportUnits=BrushMappingMode.Absolute,
                            Viewport=new Rect(0,0,1,1),Stretch=Stretch.Fill};
                        paint=new DiffuseMaterial(brush);paint.Freeze();
                        PreviewCache.Put(fingerprint,paint,1024L+pixels.Length);
                    }
                    if(shared!=null)shared[fingerprint]=paint;
                }
                var bitmapSource=(BitmapSource)((ImageBrush)((DiffuseMaterial)paint).Brush).ImageSource;
                cost+=1024L+4L*bitmapSource.PixelWidth*bitmapSource.PixelHeight;
                materials.Add(texture.Key,paint);
            }
            var group = new Model3DGroup();
            foreach (var mesh in scene.meshes) {
                token.ThrowIfCancellationRequested();
                var xyz = FloatArray(mesh.positions);
                var uv = FloatArray(mesh.uv);
                int count = xyz.Length / 3;
                cost+=count*72L+mesh.parts.Sum(p=>2048L+p.indices.Length)+(mesh.instances==null?0:mesh.instances.Length*8L);
                if (xyz.Length != count * 3 || uv.Length != count * 2)
                    throw new InvalidDataException(EditorText.T("Количество координат модели и UV не совпадает."));
                var positions = new Point3DCollection(count);
                var coordinates = new PointCollection(count);
                for (int i = 0; i < count; i++) {
                    positions.Add(new Point3D(xyz[i * 3], xyz[i * 3 + 1], xyz[i * 3 + 2]));
                    coordinates.Add(new Point(uv[i * 2], uv[i * 2 + 1]));
                }
                positions.Freeze();
                coordinates.Freeze();
                Vector3DCollection normals=null;
                if(mesh.normals!=null) {
                    var values=FloatArray(mesh.normals);
                    if(values.Length!=xyz.Length)throw new InvalidDataException("ISM2 normals");
                    normals=new Vector3DCollection(count);
                    for(int i=0;i<values.Length;i+=3)normals.Add(new Vector3D(values[i],values[i+1],values[i+2]));
                    normals.Freeze();
                }
                var batch=mesh.instances==null?group:new Model3DGroup();
                foreach (var part in mesh.parts) {
                    byte[] bytes = Convert.FromBase64String(part.indices);
                    if (bytes.Length % 12 != 0) throw new InvalidDataException(EditorText.T("Неверная таблица треугольников модели."));
                    var indices = new int[bytes.Length / 4];
                    Buffer.BlockCopy(bytes, 0, indices, 0, bytes.Length);
                    var geometry = new MeshGeometry3D { Positions = positions, TextureCoordinates = coordinates,
                        TriangleIndices = new Int32Collection(indices) };
                    if(normals!=null) geometry.Normals=normals;
                    Material material = materials[part.texture];
                    batch.Children.Add(new GeometryModel3D(geometry, material) { BackMaterial = part.outline || part.texture==scene.roofTexture?null:material });
                }
                if(mesh.instances!=null){
                    batch.Freeze();
                    var a=FloatArray(mesh.instances);
                    if(a.Length==0 || a.Length%16!=0)throw new InvalidDataException("World transforms");
                    for(int i=0;i<a.Length;i+=16){
                        token.ThrowIfCancellationRequested();
                        var matrix=new Matrix3D(a[i],a[i+4],a[i+8],0,a[i+1],a[i+5],a[i+9],0,
                            a[i+2],a[i+6],a[i+10],0,a[i+3],a[i+7],a[i+11],1);
                        var copy=new Model3DGroup{Transform=new MatrixTransform3D(matrix)};
                        copy.Children.Add(batch);group.Children.Add(copy);
                    }
                }
            }
            group.Freeze();
            if (group.Bounds.IsEmpty) throw new InvalidDataException(EditorText.T("В модели нет видимых поверхностей."));
            if(scene.cacheKey!=null)PreviewCache.Put(scene.cacheKey,group,cost);
            return group;
        }

        internal static Model3DGroup Platform(Rect3D bounds,double? nativeFloor=null)
        {
            double radius = Math.Max(Math.Sqrt(bounds.SizeX * bounds.SizeX + bounds.SizeZ * bounds.SizeZ) * 0.62, bounds.SizeY * 0.32);
            double cx = bounds.X + bounds.SizeX / 2, cz = bounds.Z + bounds.SizeZ / 2;
            double top = (nativeFloor ?? bounds.Y) - radius * 0.006;
            var disk = new MeshGeometry3D();
            var rim = new MeshGeometry3D();
            disk.Positions.Add(new Point3D(cx, top, cz));
            const int segments = 72;
            for (int i = 0; i <= segments; i++) {
                double angle = 2 * Math.PI * i / segments;
                var point = new Point3D(cx + radius * Math.Cos(angle), top, cz + radius * Math.Sin(angle));
                disk.Positions.Add(point);
                rim.Positions.Add(point);
                rim.Positions.Add(new Point3D(point.X, top - radius * 0.055, point.Z));
                if (i == 0) continue;
                foreach (int index in new[] { 0, i + 1, i }) disk.TriangleIndices.Add(index);
                int j = 2 * i;
                foreach (int index in new[] { j - 2, j, j - 1, j, j + 1, j - 1 }) rim.TriangleIndices.Add(index);
            }
            var group = new Model3DGroup();
            group.Children.Add(new GeometryModel3D(disk, new DiffuseMaterial(new SolidColorBrush(Color.FromRgb(203, 198, 211)))));
            var edge = new DiffuseMaterial(new SolidColorBrush(Color.FromRgb(140, 132, 152)));
            group.Children.Add(new GeometryModel3D(rim, edge) { BackMaterial = edge });
            group.Freeze();
            return group;
        }

        private static float[] FloatArray(string packed)
        {
            byte[] bytes = Convert.FromBase64String(packed);
            if (bytes.Length % 4 != 0) throw new InvalidDataException(EditorText.T("Неверный размер массива координат."));
            var values = new float[bytes.Length / 4];
            Buffer.BlockCopy(bytes, 0, values, 0, bytes.Length);
            return values;
        }

        private void Frame()
        {
            if (model.Content == null || surface.ActualWidth <= 0 || surface.ActualHeight <= 0) return;
            Rect3D bounds = viewBounds;
            var center = new Point3D(bounds.X + bounds.SizeX / 2, bounds.Y + bounds.SizeY / 2, bounds.Z + bounds.SizeZ / 2);
            double radius = Math.Max(0.001, new Vector3D(bounds.SizeX, bounds.SizeY, bounds.SizeZ).Length / 2);
            if(worldFocus.HasValue)center=worldFocus.Value;
            if(portrait && headRig!=null && lookLeft==null){
                center=HeadMatrix(lookPose).Transform(new Point3D(0,.1,0));
                radius=.28;
            }
            double radians = Math.PI / 180;
            double halfAngle = Math.Atan(Math.Tan(camera.FieldOfView * radians / 2) * Math.Min(1, surface.ActualHeight / surface.ActualWidth));
            double distance = radius * 1.05 / (Math.Sin(halfAngle) * zoom.Value);
            double tilt = pitch * radians, angle = yaw.Value * radians;
            if (lookLeft!=null) {
                double gap=Math.Max(bounds.SizeX*.54,bounds.SizeY*.29);
                var axis=new Vector3D(Math.Cos(angle),0,-Math.Sin(angle))*gap;
                lookLeft.OffsetX=-axis.X; lookLeft.OffsetZ=-axis.Z;
                lookRight.OffsetX=axis.X; lookRight.OffsetZ=axis.Z;
                distance*=Math.Max(1,(1+gap/radius)*Math.Min(1,surface.ActualHeight/surface.ActualWidth));
            }
            var offset = new Vector3D(Math.Sin(angle) * Math.Cos(tilt), Math.Sin(tilt), Math.Cos(angle) * Math.Cos(tilt)) * distance;
            camera.Position = center + offset;
            camera.LookDirection = -offset;
            camera.NearPlaneDistance = Math.Max(.001, Math.Min(radius * .005,distance * .005));
            camera.FarPlaneDistance = distance + radius * 3;
            RequestWorldFrame();
            if(climate!=null){staleMirror=true;if(!climateTimer.IsEnabled)SkyFrame();}
        }
    }
}

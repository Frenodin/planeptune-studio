using System;
using System.Collections.Generic;
using System.Globalization;
using System.IO;
using System.Linq;
using System.Reflection;
using System.Threading;
using System.Threading.Tasks;
using System.Windows;
using System.Windows.Automation;
using System.Windows.Controls;
using System.Windows.Input;
using System.Windows.Markup;
using System.Windows.Media;
using System.Windows.Media.Media3D;
using System.Web.Script.Serialization;

namespace Svs.ModManager
{
    public sealed class RoomPart { public string socket, asset; public int model, attachment; }
    public sealed class RoomStand
    {
        public string kind, name, en, jp, asset, source, socket;
        public int id, owner, defaultWeapon, level, hp, attachment;
        public double scale;
        public RoomPart[] parts, transformed;
        public string Title { get { return EditorText.English ? en : name; } }
        public string Choice { get { return Title+"  #"+id; } }
        public string Identity { get { return "#" + id + "  ·  " + Section(kind); } }
        internal static string Section(string kind)
        {
            switch (kind) {
                case "normal": return EditorText.T("Обычная форма");
                case "hdd": return "HDD";
                case "guest": return EditorText.T("Гости");
                case "weapon": return EditorText.T("Оружие");
                case "part": return EditorText.T("Детали HDD");
                default: return EditorText.T("Противники");
            }
        }
    }
    public sealed class RoomCatalog { public RoomStand[] stands; }

    internal sealed partial class GameEditor
    {
        private RoomCatalog exhibits;
        private async void ShowDeveloperRoom()
        {
            if (busy) return;
            Working(true);
            try {
                if (exhibits == null) exhibits = await Task.Run(() => json.Deserialize<RoomCatalog>(Backend("room",null)));
                var hall = new DeveloperRoom(window, exhibits.stands, (asset, parts, token) => ModelPreview.ReadModel(
                    python,Path.Combine(Path.GetDirectoryName(script),"model_preview.py"),game,asset,token,parts),
                    install=>Task.Run(()=>json.Deserialize<EditorResult>(Backend(install?"room-install":"room-package",null)).path));
                var actor = hall.Open();
                if (actor != null && catalog != null) {
                    if (drawerOpen) SetDrawer(false);
                    catalogFilter.SelectedIndex=0; search.Clear();
                    var row = Record(actor.kind == "enemy" ? "enemy" : "hero", actor.owner>0 ? actor.owner : actor.id);
                    heroes.SelectedItem=row; heroes.ScrollIntoView(row); OpenSelection();
                }
            } catch (Exception ex) { Message(ex.GetBaseException().Message,null,true); }
            finally { Working(false); }
        }
    }

    internal sealed class DeveloperRoom
    {
        private readonly Window window;
        private readonly RoomStand[] records;
        private readonly Func<string,IEnumerable<RoomPart>,CancellationToken,Model3DGroup> read;
        private readonly ListBox list;
        private readonly ComboBox section, weapon;
        private readonly CheckBox transformed;
        private readonly ModelVisual3D world;
        private readonly PerspectiveCamera camera;
        private readonly Border surface;
        private readonly TextBlock status;
        private readonly Dictionary<string,Model3DGroup> cache = new Dictionary<string,Model3DGroup>();
        private readonly Queue<string> cacheOrder = new Queue<string>();
        private CancellationTokenSource pending;
        private RoomStand chosen, pinned, openCard;
        private bool updating;
        private double angle, pitch, zoom;
        private Point drag;
        private Rect3D bounds;
        private string modelSource;
        private T E<T>(string name) where T:DependencyObject { return (T)window.FindName(name); }
        private static string T(string ru) { return EditorText.T(ru); }

        public DeveloperRoom(Window owner, RoomStand[] stands, Func<string,IEnumerable<RoomPart>,CancellationToken,Model3DGroup> loader,
            Func<bool,Task<string>> publish)
        {
            records=stands; read=loader;
            using (var stream=Assembly.GetExecutingAssembly().GetManifestResourceStream("DeveloperRoom.xaml"))
                window=(Window)XamlReader.Load(stream);
            window.Owner=owner; window.MaxWidth=SystemParameters.WorkArea.Width; window.MaxHeight=SystemParameters.WorkArea.Height;
            EditorText.Apply(window);
            section=E<ComboBox>("RoomSection"); list=E<ListBox>("RoomRecords"); weapon=E<ComboBox>("RoomWeapon");
            transformed=E<CheckBox>("RoomHddWeapon"); surface=E<Border>("RoomSurface");
            world=E<ModelVisual3D>("RoomGeometry"); camera=E<PerspectiveCamera>("RoomCamera"); status=E<TextBlock>("RoomStatus");
            section.ItemsSource=new[]{T("Богини"),T("Противники"),T("Оружие"),T("Гости"),T("Детали HDD")};
            section.SelectionChanged+=delegate { Filter(); };
            E<TextBox>("RoomSearch").TextChanged+=delegate { Filter(); };
            list.SelectionChanged+=delegate { if (!updating) Select(); };
            weapon.SelectionChanged+=delegate { if (!updating) Display(); };
            transformed.Checked+=delegate { if (!updating) Display(); };
            transformed.Unchecked+=delegate { if (!updating) Display(); };
            E<Button>("RoomBack").Click+=delegate { window.Close(); };
            RoutedEventHandler publishRoom=async (sender,args)=>{
                var button=E<Button>("ExportRoom"); var install=E<Button>("InstallRoom");
                button.IsEnabled=install.IsEnabled=false;
                try {
                    bool installNow=sender==install;
                    string path=await publish(installNow);
                    if (window.IsVisible) MessageBox.Show(window,(string)window.FindResource(installNow?
                        "Text.RoomInstalled":"Text.RoomExportDone")+"\n\n"+path,
                        T("Комната разработчика"),MessageBoxButton.OK,MessageBoxImage.Information);
                } catch (Exception ex) { status.Text=ex.GetBaseException().Message; }
                finally { button.IsEnabled=install.IsEnabled=true; }
            };
            E<Button>("ExportRoom").Click+=publishRoom; E<Button>("InstallRoom").Click+=publishRoom;
            E<Button>("RoomCard").Click+=delegate { openCard=chosen; window.Close(); };
            E<Button>("RoomCopy").Click+=delegate { if (chosen!=null) Copy(chosen.id.ToString()); };
            E<Button>("RoomSource").Click+=delegate { if (chosen!=null) Copy(chosen.source+"\n"+modelSource); };
            E<Button>("RoomPin").Click+=delegate { pinned=pinned==chosen ? null : chosen; Display(); };
            E<Button>("RoomReset").Click+=delegate { Reset(); };
            surface.SizeChanged+=delegate { Frame(); };
            surface.MouseLeftButtonDown+=delegate(object s,MouseButtonEventArgs e) { drag=e.GetPosition(surface); surface.CaptureMouse(); };
            surface.MouseLeftButtonUp+=delegate { surface.ReleaseMouseCapture(); };
            surface.MouseMove+=delegate(object s, MouseEventArgs e) {
                if (!surface.IsMouseCaptured) return;
                var next=e.GetPosition(surface); angle-=(next.X-drag.X)*.008; pitch=Math.Max(-1.35,Math.Min(1.45,pitch+(next.Y-drag.Y)*.007)); drag=next; Frame();
            };
            surface.MouseWheel+=delegate(object s,MouseWheelEventArgs e) { zoom=Math.Max(.3,Math.Min(4,zoom*Math.Pow(1.12,e.Delta/120.0))); Frame(); e.Handled=true; };
            window.PreviewKeyDown+=delegate(object s,KeyEventArgs e) {
                if (e.Key==Key.Escape || (e.SystemKey==Key.Left && Keyboard.Modifiers==ModifierKeys.Alt)) { e.Handled=true; window.Close(); }
                if (Hotkeys.Is(e,"search")) { E<TextBox>("RoomSearch").Focus(); e.Handled=true; }
            };
            window.Closed+=delegate { if (pending!=null) pending.Cancel(); };
            window.Loaded+=delegate { Reset(); section.SelectedIndex=0; };
        }

        public RoomStand Open() { window.ShowDialog(); return openCard; }
        private void Copy(string value)
        {
            try { Clipboard.SetText(value); status.Text=T("Скопировано в буфер обмена."); }
            catch (System.Runtime.InteropServices.ExternalException ex) { status.Text=ex.Message; }
        }
        private void Filter()
        {
            string query=E<TextBox>("RoomSearch").Text.Trim().TrimStart('#');
            string[] kinds=new[]{new[]{"normal","hdd"},new[]{"enemy"},new[]{"weapon"},new[]{"guest"},new[]{"part"}}[Math.Max(0,section.SelectedIndex)];
            int number;
            bool exact=Int32.TryParse(query,out number);
            var matches=records.Where(r=>kinds.Contains(r.kind) && (exact ? r.id==number : query.Length==0 ||
                new[]{r.name,r.en,r.jp,r.asset,RoomStand.Section(r.kind)}.Any(s=>s.IndexOf(query,StringComparison.OrdinalIgnoreCase)>=0))).ToList();
            updating=true; list.ItemsSource=matches; list.SelectedItem=matches.Contains(chosen)?chosen:matches.FirstOrDefault(); updating=false;
            E<TextBlock>("RoomCount").Text=T("Записей") + "  " + matches.Count;
            Select();
        }

        private void Select()
        {
            chosen=list.SelectedItem as RoomStand;
            bool character=chosen!=null && (chosen.kind=="normal" || chosen.kind=="hdd" || chosen.kind=="guest");
            updating=true;
            var weapons=character?records.Where(r=>r.kind=="weapon" && r.owner==chosen.id).ToArray():new RoomStand[0];
            var previous=weapon.SelectedItem as RoomStand;
            weapon.ItemsSource=weapons;
            weapon.SelectedItem=weapons.Contains(previous)?previous:weapons.FirstOrDefault(r=>r.id==chosen.defaultWeapon);
            weapon.Visibility=character?Visibility.Visible:Visibility.Collapsed;
            transformed.Visibility=chosen!=null && chosen.kind=="weapon" && records.Any(r=>r.kind=="hdd" && r.id==chosen.owner) ? Visibility.Visible:Visibility.Collapsed;
            if (transformed.Visibility!=Visibility.Visible) transformed.IsChecked=false;
            updating=false;
            Display();
        }

        private sealed class DisplayModel
        {
            public string asset, label;
            public double scale;
            public bool looseWeapon;
            public RoomPart[] mounts;
        }
        private List<DisplayModel> Models()
        {
            var models=new List<DisplayModel>();
            if (chosen.kind=="enemy") {
                if (pinned!=null && pinned!=chosen) AddActor(models,pinned,null);
                AddActor(models,chosen,null);
            } else if (chosen.kind=="part") {
                var hdd=records.Single(r=>r.kind=="hdd" && r.id==chosen.owner);
                AddActor(models,hdd,records.Single(r=>r.kind=="weapon" && r.id==hdd.defaultWeapon));
                AddActor(models,chosen,null);
            } else {
                var arms=chosen.kind=="weapon"?chosen:(RoomStand)weapon.SelectedItem;
                foreach (var actor in records.Where(r=>r.owner==arms.owner && (r.kind=="normal" || r.kind=="hdd" || r.kind=="guest")))
                    AddActor(models,actor,arms);
                bool hdd=chosen.kind=="hdd" || transformed.IsChecked==true;
                var part=(hdd ? arms.transformed:arms.parts)[0];
                models.Add(new DisplayModel {asset=part.asset, mounts=new RoomPart[0], scale=1, looseWeapon=true,
                    label=arms.Title+" #"+arms.id+(hdd?" · HDD":"")});
            }
            return models;
        }
        private static void AddActor(List<DisplayModel> models,RoomStand actor,RoomStand arms)
        {
            var fittings=actor.parts??new RoomPart[0];
            if (arms!=null) fittings=fittings.Concat(actor.kind=="hdd"?arms.transformed:arms.parts).ToArray();
            models.Add(new DisplayModel {asset=actor.asset,scale=actor.scale,label=actor.Title+" · "+actor.Identity,mounts=fittings});
        }

        private async void Display()
        {
            if (pending!=null) pending.Cancel();
            var request=new CancellationTokenSource(); pending=request;
            world.Content=null; bounds=Rect3D.Empty;
            E<TextBlock>("RoomTitle").Text=chosen==null?T("Нет совпадений"):chosen.Title;
            E<TextBlock>("RoomCaption").Text=E<TextBlock>("RoomDetails").Text="";
            foreach (string key in new[]{"RoomCopy","RoomCard","RoomSource"}) E<Button>(key).IsEnabled=chosen!=null;
            var pin=E<Button>("RoomPin"); pin.Visibility=chosen!=null && chosen.kind=="enemy"?Visibility.Visible:Visibility.Collapsed;
            pin.Content=T(pinned!=null && pinned==chosen ? "Снять со сравнения" : "Закрепить для сравнения");
            AutomationProperties.SetItemStatus(status,"");
            try {
                if (chosen==null) { status.Text=T("Нет совпадений"); return; }
                var exhibits=Models();
                modelSource=String.Join("\n",exhibits.SelectMany(x=>new[]{x.asset}.Concat(x.mounts.Select(m=>m.asset))).Distinct());
                E<TextBlock>("RoomCaption").Text=String.Join("     /     ",exhibits.Select(x=>x.label));
                E<TextBlock>("RoomDetails").Text=chosen.Identity+(chosen.level>0?"   ·   Lv "+chosen.level+"   ·   HP "+chosen.hp:"")+"   ·   "+Path.GetFileName(chosen.source)+(chosen.attachment>0?" #"+chosen.attachment:"");
                E<TextBlock>("RoomDetails").ToolTip=chosen.source+"\n"+modelSource;
                var models=new List<Model3DGroup>();
                foreach (var item in exhibits) {
                    status.Text=T("Загрузка модели")+"  "+(models.Count+1)+" / "+exhibits.Count;
                    string key=item.asset+"|"+String.Join("|",item.mounts.Select(m=>m.socket+"="+m.asset));
                    Model3DGroup model;
                    if (!cache.TryGetValue(key,out model)) {
                        model=await Task.Run(()=>read(item.asset,item.mounts,request.Token),request.Token);
                        request.Token.ThrowIfCancellationRequested();
                        cache[key]=model; cacheOrder.Enqueue(key);
                        if (cacheOrder.Count>9) cache.Remove(cacheOrder.Dequeue());
                    }
                    models.Add(model);
                }
                var gallery=new Model3DGroup(); double cursor=0;
                for (int i=0;i<models.Count;i++) {
                    var model=models[i];
                    if (exhibits[i].looseWeapon) {
                        var pose=new Transform3DGroup();
                        pose.Children.Add(new RotateTransform3D(new AxisAngleRotation3D(new Vector3D(1,0,0),-90)));
                        pose.Children.Add(new RotateTransform3D(new AxisAngleRotation3D(new Vector3D(0,0,1),-18)));
                        var display=new Model3DGroup {Transform=pose}; display.Children.Add(model); model=display;
                    }
                    var box=model.Bounds; double size=exhibits[i].scale;
                    var tf=new Transform3DGroup(); tf.Children.Add(new ScaleTransform3D(size,size,size));
                    tf.Children.Add(new TranslateTransform3D(cursor-box.X*size,-box.Y*size,-(box.Z+box.SizeZ/2)*size));
                    var placed=new Model3DGroup {Transform=tf}; placed.Children.Add(model); gallery.Children.Add(placed);
                    cursor+=box.SizeX*size+Math.Max(.55,box.SizeY*size*.18);
                }
                bounds=gallery.Bounds;
                var floor=new Model3DGroup(); double width=Math.Ceiling(Math.Max(2,bounds.SizeX*.65+1)), depth=Math.Ceiling(Math.Max(2,bounds.SizeZ*.7+1));
                double cx=bounds.X+bounds.SizeX/2;
                Tile(floor,cx-width,-depth,cx+width,depth,-.025,Color.FromRgb(206,202,214));
                double step=Math.Max(1,Math.Ceiling(Math.Max(width,depth)/42));
                for(double x=-width;x<=width;x+=step) Tile(floor,cx+x,-depth,cx+x+.012*step,depth,-.018,Color.FromRgb(155,149,164));
                for(double z=-depth;z<=depth;z+=step) Tile(floor,cx-width,z,cx+width,z+.012*step,-.018,Color.FromRgb(155,149,164));
                gallery.Children.Insert(0,floor); world.Content=gallery; Frame();
                status.Text=T("Сетка")+" "+step.ToString("0",CultureInfo.InvariantCulture)+T(" м")+"   ·   "+T("ЛКМ — вращение, колесо — масштаб");
                AutomationProperties.SetItemStatus(status,"ready:"+exhibits.Count+":"+chosen.kind+":"+chosen.id);
            } catch (OperationCanceledException) { }
            catch (Exception ex) { if (!request.IsCancellationRequested) { status.Text=ex.GetBaseException().Message; AutomationProperties.SetItemStatus(status,"error"); } }
            finally { if (pending==request) pending=null; request.Dispose(); }
        }
        private static void Tile(Model3DGroup floor,double x1,double z1,double x2,double z2,double y,Color color)
        {
            var mesh=new MeshGeometry3D {Positions=new Point3DCollection {new Point3D(x1,y,z1),new Point3D(x1,y,z2),new Point3D(x2,y,z2),new Point3D(x2,y,z1)},
                TriangleIndices=new Int32Collection {0,1,2,0,2,3}};
            floor.Children.Add(new GeometryModel3D(mesh,new DiffuseMaterial(new SolidColorBrush(color))));
        }
        private void Reset() { angle=.08; pitch=.19; zoom=1; Frame(); }
        private void Frame()
        {
            if (bounds.IsEmpty || surface.ActualWidth<=1 || surface.ActualHeight<=1) return;
            var center=new Point3D(bounds.X+bounds.SizeX/2,bounds.Y+bounds.SizeY*.49,bounds.Z+bounds.SizeZ/2);
            double radius=Math.Max(.15,new Vector3D(bounds.SizeX,bounds.SizeY,bounds.SizeZ).Length/2);
            var eye=new Vector3D(Math.Sin(angle)*Math.Cos(pitch),Math.Sin(pitch),Math.Cos(angle)*Math.Cos(pitch));
            var right=Vector3D.CrossProduct(new Vector3D(0,1,0),eye); right.Normalize();
            var up=Vector3D.CrossProduct(eye,right);
            double tanH=Math.Tan(camera.FieldOfView*Math.PI/360), tanV=tanH*surface.ActualHeight/surface.ActualWidth;
            double distance=radius*.12;
            for (int i=0;i<8;i++) {
                var rel=new Point3D(bounds.X+((i&1)==0?0:bounds.SizeX),bounds.Y+((i&2)==0?0:bounds.SizeY),
                    bounds.Z+((i&4)==0?0:bounds.SizeZ))-center;
                double frame=Math.Max(Math.Abs(Vector3D.DotProduct(rel,right))/tanH,Math.Abs(Vector3D.DotProduct(rel,up))/tanV);
                distance=Math.Max(distance,Vector3D.DotProduct(rel,eye)+frame*1.18);
            }
            distance/=zoom;
            var offset=eye*distance;
            camera.Position=center+offset; camera.LookDirection=-offset; camera.NearPlaneDistance=radius*.003; camera.FarPlaneDistance=distance+radius*8+5;
        }
    }
}

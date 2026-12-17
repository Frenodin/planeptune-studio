using System;
using System.Collections.Generic;
using System.Linq;
using System.Windows;
using System.Windows.Automation;
using System.Windows.Controls;
using System.Windows.Controls.Primitives;
using System.Windows.Input;
using System.Windows.Media;
using System.Windows.Media.Media3D;

namespace Svs.ModManager
{
    public sealed class MapObjectInfo
    {
        public string key, parent, kind, subtype, id, name, model, asset, bundle, pathID, sourceKind;
        public int sourceId, slot, variant;
        public double? yaw;
        public double x, y, z, radius;

        internal static string CopyKey(int battle,int index) { return "project/"+battle+"/"+index; }

        internal static IEnumerable<MapObjectInfo> Project(EncounterLocation area, IList<EncounterEnemy> roster, string file)
        {
            string key="project/"+area.battle;
            yield return new MapObjectInfo {key=key,kind="project",id=area.battle.ToString(),name=area.locatorName,
                x=area.center["x"],y=area.center["y"],z=area.center["z"],radius=area.radius,asset=file};
            for (int i=0;i<roster.Count;i++) {
                var enemy=roster[i];
                yield return new MapObjectInfo {key=CopyKey(area.battle,i),parent=key,kind="copy",slot=i,id=enemy.id.ToString(),
                    name=enemy.name,sourceKind=enemy.sourceKind,sourceId=enemy.sourceId,asset=file,yaw=enemy.yaw,
                    x=area.center["x"]+enemy.x,y=area.center["y"],z=area.center["z"]+enemy.z};
            }
        }
    }

    internal sealed class SceneObjectContext
    {
        public Func<int,IEnumerable<MapObjectInfo>> ProjectObjects;
        public string ProjectFile;
        public Action<Window,int,MapObjectInfo> ImportPass;
        public string MapProjects;
        public Action<Window,int,int,string,string> LuaTarget;
        public CatalogRecord[] MapEnemies,MapItems;
        public Func<EncounterLocation,string,string,System.Threading.CancellationToken,string> ExportMap;
        public Action<MapObjectInfo> EditEncounter;
        public Func<string,int,CatalogRecord> FindRecord;
        public Func<string,System.Threading.CancellationToken,Model3DGroup> ReadModel;
        public Func<EncounterLocation,string,System.Threading.CancellationToken,string> ReadDetail;
        public Func<EncounterLocation,string,System.Threading.CancellationToken,string> ReadComponents;
        public Func<EncounterLocation,string,System.Threading.CancellationToken,string> ReadPrefabs;
        public Action<Window,CatalogRecord> ShowCard;
    }

    internal sealed partial class ScenePlacement
    {
        private readonly SceneObjectContext objectContext;
        private readonly Dictionary<string,MapObjectInfo> objects=new Dictionary<string,MapObjectInfo>();
        private readonly Dictionary<string,TreeViewItem> treeItems=new Dictionary<string,TreeViewItem>();
        private readonly Dictionary<Model3D,MapObjectInfo> surfacesByModel=new Dictionary<Model3D,MapObjectInfo>();
        private readonly Dictionary<Model3D,string> markerKeys=new Dictionary<Model3D,string>(), ringKeys=new Dictionary<Model3D,string>();
        private readonly Dictionary<DependencyObject,string> instanceKeys=new Dictionary<DependencyObject,string>();
        private readonly Dictionary<string,Rect3D> surfaceBounds=new Dictionary<string,Rect3D>();
        private MapObjectInfo selectedObject;
        private bool inspecting, rebuilding, picking;
        private string placementStatus;
        private string lastHitKey;
        private Point lastHitPoint;

        private static string T(string text) { return EditorText.T(text); }

        private void InitializeObjectTree(bool browseOnly)
        {
            var mode=Element<ToggleButton>("SceneObjectMode");
            InitializeObjectSearch();
            InitializeVariants();
            mode.Checked+=delegate { SetObjectMode(true); };
            mode.Unchecked+=delegate { SetObjectMode(false); };
            Element<TextBox>("SceneObjectSearch").TextChanged+=delegate { if (!rebuilding) BuildTree(); };
            Element<TreeView>("SceneObjectTree").SelectedItemChanged+=async delegate(object sender,RoutedPropertyChangedEventArgs<object> e) {
                if (rebuilding) return;
                var item=e.NewValue as TreeViewItem;
                var entry=item==null?null:item.Tag as MapObjectInfo;
                bool switchSet=entry!=null && !VisibleVariant(entry);
                if (switchSet) {
                    shownVariants[entry.parent]=entry.variant; variantParent=null;
                    selectedObject=entry; BuildTree();
                }
                SelectObject(entry,!picking);
                if (switchSet) await LoadActorModels();
            };
            Element<Button>("SceneObjectCopy").Click+=delegate {
                if (selectedObject==null) return;
                try { Clipboard.SetText(selectedObject.id); status.Text=T("ID скопирован в буфер обмена."); }
                catch (System.Runtime.InteropServices.ExternalException ex) { status.Text=ex.Message; }
            };
            Element<Button>("SceneObjectCard").Click+=delegate {
                var record=SourceRecord(selectedObject);
                if (record!=null) objectContext.ShowCard(window,record);
            };
            Element<Button>("SceneResetView").Click+=delegate {
                if(detailed){ResetDetailCamera();return;}
                focus=new Point3D(); zoom=1; yaw=overview?0:16; pitch=overview?72:53; Camera();
            };
            if (browseOnly) {
                InitDetail();
                mode.Visibility=Visibility.Collapsed;
                window.Title=T("Объекты карты");
                Element<TextBlock>("SceneLocation").Text=window.Title;
                mode.IsChecked=true;
            }
        }

        private void SetObjectMode(bool active)
        {
            inspecting=active;
            Element<FrameworkElement>("SceneObjectPanel").Visibility=active?Visibility.Visible:Visibility.Collapsed;
            Element<FrameworkElement>("SceneResetView").Visibility=active?Visibility.Visible:Visibility.Collapsed;
            Element<FrameworkElement>("PlacementControls").Visibility=active?Visibility.Collapsed:Visibility.Visible;
            apply.Visibility=active||readOnly?Visibility.Collapsed:Visibility.Visible;
            surface.Cursor=active||readOnly?Cursors.Arrow:Cursors.Cross;
            Element<TextBlock>("SceneControls").SetResourceReference(TextBlock.TextProperty,active||readOnly?"Text.SceneViewControls":"Text.SceneControls");
            if (!overview && floors.Count>0) DrawSpawns();
            if (active) {
                placementStatus=status.Text;
                DrawObjectMarkers();
                if (objects.Count!=0) status.Text=T("Выберите объект в дереве или на карте.");
                if (selectedObject!=null) SelectObject(selectedObject,false);
            } else {
                Element<ModelVisual3D>("ObjectMarkers").Content=null;
                Element<ModelVisual3D>("ObjectHighlight").Content=null;
                if (placementStatus!=null) status.Text=placementStatus;
            }
        }

        private void SetSceneStatus(string normal)
        {
            placementStatus=normal;
            status.Text=inspecting?T("Выберите объект в дереве или на карте."):normal;
        }

        private void ClearObjectTree()
        {
            ClearActorViews();
            objects.Clear(); treeItems.Clear(); surfacesByModel.Clear(); surfaceBounds.Clear(); markerKeys.Clear();
            Element<TreeView>("SceneObjectTree").Items.Clear();
            Element<FrameworkElement>("SceneObjectEmpty").Visibility=Visibility.Collapsed;
            lastHitKey=null;
            Element<ModelVisual3D>("ObjectMarkers").Content=null;
            SelectObject(null,false);
        }

        private void RegisterSurface(MapObjectInfo entry,GeometryModel3D model)
        {
            if (entry==null) return;
            surfacesByModel.Add(model,entry);
            Rect3D bounds;
            if (surfaceBounds.TryGetValue(entry.key,out bounds)) bounds.Union(model.Bounds);
            else bounds=model.Bounds;
            surfaceBounds[entry.key]=bounds;
            objects[entry.key]=entry;
        }

        private void LoadObjectTree(PlacementMeshData data, EncounterLocation target)
        {
            foreach (var entry in data.objects??new MapObjectInfo[0]) objects.Add(entry.key,entry);
            foreach (var pair in surfaceBounds) {
                var entry=objects[pair.Key]; var bounds=pair.Value;
                entry.x=location.center["x"]+bounds.X+bounds.SizeX/2;
                entry.y=location.center["y"]+bounds.Y+bounds.SizeY/2;
                entry.z=location.center["z"]-bounds.Z-bounds.SizeZ/2;
            }
            var projectRows=objectContext.ProjectObjects(target.map).ToList();
            if (!overview) {
                string active="project/"+location.battle;
                var nearby=new HashSet<string>();
                foreach (var entry in projectRows) {
                    if (Math.Abs(entry.x-location.center["x"])>data.extent || Math.Abs(entry.z-location.center["z"])>data.extent) continue;
                    nearby.Add(entry.key);
                    if (entry.parent!=null) nearby.Add(entry.parent);
                }
                projectRows.RemoveAll(o=>!nearby.Contains(o.key) || (o.parent??o.key)==active);
                // The active encounter can have unapplied points or be new to the project.
                projectRows.AddRange(MapObjectInfo.Project(location,members,objectContext.ProjectFile));
            }
            foreach (var entry in projectRows) objects.Add(entry.key,entry);
            IndexVariants();
            foreach (var entry in objects.Values.Where(o=>o.sourceKind!=null)) {
                var p=ScenePoint(entry);
                entry.y=location.center["y"]+(FloorAt(p.X,-p.Z,p.Y)??p.Y);
            }
            BuildTree();
            if (inspecting) DrawObjectMarkers();
        }

        private void UpdateDraftPoint(int index)
        {
            MapObjectInfo entry;
            if (!objects.TryGetValue(MapObjectInfo.CopyKey(location.battle,index),out entry)) return;
            var enemy=members[index];
            entry.yaw=enemy.yaw;
            entry.x=location.center["x"]+enemy.x; entry.z=location.center["z"]+enemy.z;
            entry.y=location.center["y"]+(FloorAt(enemy.x,enemy.z)??0);
        }

        private CatalogRecord SourceRecord(MapObjectInfo entry)
        {
            return entry==null||entry.sourceKind==null ? null : objectContext.FindRecord(entry.sourceKind,entry.sourceId);
        }

        private static string KindLabel(string kind)
        {
            switch (kind) {
                case "project": return T("Встреча проекта");
                case "battle": return T("Встреча");
                case "copy": return T("Копия");
                case "stock": return T("Противник");
                case "field": return T("Противник");
                case "resident": return T("Персонаж на карте");
                case "geometry": return T("Геометрия");
                default: return T("Локатор");
            }
        }

        private string RowLabel(MapObjectInfo entry)
        {
            string title=entry.name;
            if (entry.kind=="locator") title=window.TryFindResource("Text.Locator."+entry.subtype) as string ?? title;
            if (entry.kind=="stock" || entry.kind=="field" || entry.kind=="resident") {
                var source=SourceRecord(entry);
                title=source==null?T("Противник"):source.Name;
            }
            if (entry.kind=="battle"||entry.kind=="project") title=T("Встреча");
            string label=title+"  #"+entry.id;
            if (entry.kind=="stock" || entry.kind=="field") label+="  ·  "+T("Слот")+" "+(entry.slot+1);
            if (entry.variant>0 && !VisibleVariant(entry)) label+="  ·  "+T("Вариант состава")+" "+entry.variant;
            return label;
        }

        private bool Matches(MapObjectInfo entry,string query)
        {
            long number;
            if (Int64.TryParse(query.StartsWith("#",StringComparison.Ordinal)?query.Substring(1):query,out number))
                return entry.id==number.ToString() || (entry.sourceKind!=null && entry.sourceId==number);
            var record=SourceRecord(entry);
            string value=String.Join(" ",new[]{RowLabel(entry),entry.name,entry.subtype,KindLabel(entry.kind),
                record==null?null:record.name+" "+record.en+" "+record.jp+" "+String.Join(" ",record.aliases??new string[0])});
            return value.IndexOf(query,StringComparison.OrdinalIgnoreCase)>=0;
        }

        private void BuildTree()
        {
            var tree=Element<TreeView>("SceneObjectTree");
            string query=Element<TextBox>("SceneObjectSearch").Text.Trim();
            var prior=selectedObject;
            var expanded=new HashSet<string>(treeItems.Where(p=>p.Value.IsExpanded).Select(p=>p.Key));
            rebuilding=true;
            try {
                tree.Items.Clear(); treeItems.Clear();
                var children=objects.Values.Where(o=>o.parent!=null && (VisibleVariant(o) || (query.Length>0 && Matches(o,query)))).ToLookup(o=>o.parent);
                foreach (var kind in new[]{"project","battle","locator","geometry"}) {
                    string category=kind=="project"?T("Встречи проекта"):kind=="battle"?T("Игровые встречи"):
                        kind=="locator"?T("Локаторы"):T("Геометрия");
                    var root=TreeItem("group/"+kind,category,null);
                    root.IsExpanded=kind=="project"||query.Length>0||expanded.Contains("group/"+kind);
                    foreach (var entry in objects.Values.Where(o=>o.kind==kind).OrderBy(o=>o.name,StringComparer.OrdinalIgnoreCase).ThenBy(o=>o.id)) {
                        bool match=query.Length==0||Matches(entry,query);
                        var rows=children[entry.key].Where(o=>match||Matches(o,query)).OrderBy(o=>o.slot).ToArray();
                        if (!match&&rows.Length==0) continue;
                        var item=TreeItem(entry.key,RowLabel(entry),entry);
                        foreach (var child in rows) item.Items.Add(TreeItem(child.key,RowLabel(child),child));
                        item.IsExpanded=(kind=="project"||query.Length>0||expanded.Contains(entry.key))&&rows.Length>0;
                        root.Items.Add(item);
                    }
                    if (root.Items.Count>0) tree.Items.Add(root);
                }
                TreeViewItem current;
                if (prior!=null && treeItems.TryGetValue(prior.key,out current)) Reveal(current);
                else SelectObject(null,false);
                Element<FrameworkElement>("SceneObjectEmpty").Visibility=tree.Items.Count==0?Visibility.Visible:Visibility.Collapsed;
                FitTreeLabels();
            } finally { rebuilding=false; }
        }

        private TreeViewItem TreeItem(string key,string label,MapObjectInfo entry)
        {
            var item=new TreeViewItem { Header=new TextBlock {Text=label,TextTrimming=TextTrimming.CharacterEllipsis},
                HorizontalContentAlignment=HorizontalAlignment.Stretch, Tag=entry, ToolTip=label };
            AutomationProperties.SetAutomationId(item,"MapObject/"+key);
            AutomationProperties.SetName(item,label);
            treeItems[key]=item;
            return item;
        }

        private static void Reveal(TreeViewItem item)
        {
            for (var parent=item.Parent as TreeViewItem;parent!=null;parent=parent.Parent as TreeViewItem) parent.IsExpanded=true;
            item.IsSelected=true; item.BringIntoView();
        }

        private Point3D ScenePoint(MapObjectInfo entry)
        {
            return new Point3D(entry.x-location.center["x"],entry.y-location.center["y"],location.center["z"]-entry.z);
        }

        private double drawnMarkerSize;
        private double MarkerSize { get { return overview ? Math.Max(.2,Math.Min(1.25,location.radius*.009*Math.Sqrt(Math.Min(1,zoom)))) : .42; } }

        private Point3D ObjectFocus(MapObjectInfo entry)
        {
            var p=ScenePoint(entry);
            ModelVisual3D actor;
            if (actorViews.TryGetValue(entry.key,out actor)) {
                var b=actor.Transform.TransformBounds(actor.Content.Bounds);
                return new Point3D(b.X+b.SizeX/2,b.Y+b.SizeY*.45,b.Z+b.SizeZ/2);
            }
            if (entry.kind!="geometry") p.Y+=MarkerSize;
            return p;
        }

        private static GeometryModel3D Diamond(Point3D p,double r,Brush brush)
        {
            var mesh=new MeshGeometry3D { Positions=new Point3DCollection(new[]{
                p,new Point3D(p.X,p.Y+2*r,p.Z),new Point3D(p.X+r,p.Y+r,p.Z),new Point3D(p.X,p.Y+r,p.Z+r),
                new Point3D(p.X-r,p.Y+r,p.Z),new Point3D(p.X,p.Y+r,p.Z-r)}),
                TriangleIndices=new Int32Collection(new[]{0,2,3,0,3,4,0,4,5,0,5,2,1,3,2,1,4,3,1,5,4,1,2,5}) };
            var material=new DiffuseMaterial(brush);
            return new GeometryModel3D(mesh,material){BackMaterial=material};
        }

        private void DrawObjectMarkers()
        {
            var group=new Model3DGroup(); markerKeys.Clear();
            if(detailed) {
                Element<ModelVisual3D>("ObjectMarkers").Content=null;
                DrawSymbols();
                return;
            }
            drawnMarkerSize=MarkerSize;
            foreach (var entry in objects.Values.Where(o=>o.kind!="geometry" && VisibleVariant(o) && DetailVisible(o))) {
                if (actorViews.ContainsKey(entry.key)) continue;
                var brush=entry.kind=="copy"?Brushes.MediumOrchid:entry.kind=="project"?Brushes.HotPink:
                    entry.kind=="stock"?Brushes.Orange:entry.kind=="battle"?Brushes.Gold:Brushes.Turquoise;
                var marker=Diamond(ScenePoint(entry),MarkerSize,brush);
                markerKeys.Add(marker,entry.key); group.Children.Add(marker);
            }
            Element<ModelVisual3D>("ObjectMarkers").Content=group;
        }

        private void SelectObject(MapObjectInfo entry,bool moveCamera)
        {
            selectedObject=entry;
            UpdateVariantChoice(entry);
            if (inspecting) foreach (var pair in ringKeys) {
                var material=(EmissiveMaterial)((GeometryModel3D)pair.Key).Material;
                material.Brush=entry!=null && entry.key==pair.Value?Brushes.Gold:Brushes.Turquoise;
            }
            var highlight=Element<ModelVisual3D>("ObjectHighlight");
            highlight.Content=null;
            Element<FrameworkElement>("SceneObjectDetails").Visibility=entry==null?Visibility.Collapsed:Visibility.Visible;
            if (entry==null) return;
            Element<TextBlock>("SceneObjectName").Text=RowLabel(entry);
            var record=SourceRecord(entry);
            Element<TextBlock>("SceneObjectIdentity").Text=String.Join(" · ",new[]{KindLabel(entry.kind),entry.kind=="locator"?entry.name:entry.subtype,
                record==null?null:T("Источник")+" #"+record.id,
                entry.yaw.HasValue?T("Поворот")+" "+Number(entry.yaw.Value)+"°":null,
                entry.radius>0?"R "+Number(entry.radius):null}.Where(s=>!String.IsNullOrEmpty(s)));
            Element<TextBlock>("SceneObjectWorld").Text=(entry.kind=="geometry"?T("Центр геометрии")+"  ":"")+"X "+Number(entry.x)+"   Y "+Number(entry.y)+"   Z "+Number(entry.z);
            Element<TextBox>("SceneObjectSource").Text=String.Join(Environment.NewLine,new[]{entry.asset,entry.bundle,
                entry.pathID==null?null:"PathID "+entry.pathID,entry.model,record!=null&&record.prefab!=null?record.prefab.asset:null}.Where(s=>!String.IsNullOrEmpty(s)));
            Element<Button>("SceneObjectCard").Visibility=record==null?Visibility.Collapsed:Visibility.Visible;
            if (moveCamera) {
                lastHitKey=null;
                status.Text=T("Выберите объект в дереве или на карте.");
                if (overview && actorViews.ContainsKey(entry.key)) FrameMapActor(entry);
                else if (entry.kind!="geometry") zoom=overview?Math.Min(zoom,Math.Max(.035,14/location.radius)):Math.Min(zoom,.65);
                else if (overview) zoom=1;
                focus=ObjectFocus(entry); Camera();
            }
            var p=ScenePoint(entry);
            double r=MarkerSize;
            var halo=new Model3DGroup();
            if (entry.kind=="geometry") {
                var tint=new DiffuseMaterial(new SolidColorBrush(Color.FromArgb(95,244,198,66)));
                foreach (var pair in surfacesByModel.Where(k=>k.Value.key==entry.key)) {
                    var part=(GeometryModel3D)pair.Key;
                    halo.Children.Add(new GeometryModel3D(part.Geometry,tint){BackMaterial=tint,Transform=new TranslateTransform3D(0,.045,0)});
                }
            } else {
                double radius=r*1.65;
                ModelVisual3D actor;
                if (actorViews.TryGetValue(entry.key,out actor)) {
                    var bounds=actor.Transform.TransformBounds(actor.Content.Bounds);
                    radius=Math.Max(.42,Math.Max(bounds.SizeX,bounds.SizeZ)/2+.20);
                    r=Math.Max(.24,Math.Min(.48,radius*.45));
                }
                halo.Children.Add(Ring(p.X,-p.Z,radius,r*.38,Brushes.Gold,(x,z)=>p.Y));
            }
            highlight.Content=halo;
        }

        private void PickObject(Point point)
        {
            string key=null, frontWall=null;
            var hits=new List<string>();
            VisualTreeHelper.HitTest(viewport,null,result=>{
                var hit=result as RayMeshGeometry3DHitTestResult;
                if (hit==null) return HitTestResultBehavior.Continue;
                MapObjectInfo owner; string actor;
                if (instanceKeys.TryGetValue(hit.VisualHit,out actor)||markerKeys.TryGetValue(hit.ModelHit,out actor)||
                    ringKeys.TryGetValue(hit.ModelHit,out actor)) {
                    if (!hits.Contains(actor)) hits.Add(actor);
                    return HitTestResultBehavior.Continue;
                }
                if (surfacesByModel.TryGetValue(hit.ModelHit,out owner)) {
                    // Camera colliders are translucent in the preview. A visible actor behind one still takes the click.
                    if (walls.Children.Contains(hit.ModelHit)) {
                        if (frontWall==null) frontWall=owner.key;
                        return HitTestResultBehavior.Continue;
                    }
                    key=frontWall??owner.key; return HitTestResultBehavior.Stop;
                }
                return HitTestResultBehavior.Continue;
            },new PointHitTestParameters(point));
            key=key??frontWall;
            if (hits.Count>0) {
                // In the overview markers on different heights can partly cover each other.
                // Among the shapes touched by the ray, prefer the center nearest the pointer.
                var projection=Element<ModelVisual3D>("ObjectMarkers").TransformToAncestor(viewport);
                key=hits.OrderBy(k=>{
                    Point screen;
                    return projection.TryTransform(ObjectFocus(objects[k]),out screen)?(screen-point).LengthSquared:Double.MaxValue;
                }).First();
            }
            if (key==null) return;
            status.Text=T("Выберите объект в дереве или на карте.");
            var hitEntry=objects[key];
            if (hitEntry.kind!="geometry") {
                // Multiple native battles and their locator can occupy the very same world point.
                var same=objects.Values.Where(o=>o.kind!="geometry" && VisibleVariant(o) && Math.Abs(o.x-hitEntry.x)<.001 &&
                    Math.Abs(o.y-hitEntry.y)<.001 && Math.Abs(o.z-hitEntry.z)<.001).OrderBy(o=>o.key,StringComparer.Ordinal).ToList();
                if (same.Count>1) {
                    int previous=(lastHitPoint-point).Length<=3?same.FindIndex(o=>o.key==lastHitKey):-1;
                    if (previous>=0) key=same[(previous+1)%same.Count].key;
                    else if (selectedObject!=null && same.Contains(selectedObject)) key=selectedObject.key;
                    status.Text=T("Здесь несколько объектов. Щёлкните ещё раз, чтобы выбрать следующий.");
                }
            }
            lastHitPoint=point; lastHitKey=key;
            picking=true;
            try {
                TreeViewItem item;
                if (!treeItems.TryGetValue(key,out item)) {
                    Element<TextBox>("SceneObjectSearch").Clear();
                    if (!treeItems.TryGetValue(key,out item)) return;
                }
                Reveal(item);
                SelectObject(objects[key],false);
            } finally { picking=false; }
        }
    }
}

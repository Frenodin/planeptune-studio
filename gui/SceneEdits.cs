using System;
using System.Collections.Generic;
using System.Globalization;
using System.IO;
using System.Linq;
using System.Text;
using System.Web.Script.Serialization;
using System.Windows;
using System.Windows.Controls;
using System.Windows.Media.Media3D;
using Row = Svs.ModManager.DetailScene.Row;

namespace Svs.ModManager
{
    internal sealed partial class ScenePlacement
    {
        // Map edits live outside the Unity archives and encounter projects. Use the
        // locator path (including variant and slot), never a shared character ID.
        public sealed class MapChange {
            public string name;
            public double x,y,z,angle,scale=1;
            public double tiltX,tiltZ,stretchX=1,stretchY=1,stretchZ=1;
            public double px,py,pz;
            public MapChange Copy(){return (MapChange)MemberwiseClone();}
            public bool Valid() {
                return new[]{x,y,z,px,py,pz}.All(v=>Math.Abs(v)<=200000) &&
                    Math.Abs(angle)<=360 && Math.Abs(tiltX)<=360 && Math.Abs(tiltZ)<=360 && scale>=.01 && scale<=100 &&
                    new[]{stretchX,stretchY,stretchZ}.All(s=>s>=.01 && s<=100 && s*scale>=.01 && s*scale<=100);
            }
        }
        public sealed class GroupTemplate {
            public string id,title;
            public string[] members;
            public MapChange[] starts;
            public Dictionary<string,string[]> overrides=new Dictionary<string,string[]>();
            public double x,y,z,angle,scale=1;
        }
        public sealed class MapDraft {
            public Dictionary<string,GroupTemplate> groupTemplates=new Dictionary<string,GroupTemplate>();
            public Dictionary<string,MapChange> groupOrigins=new Dictionary<string,MapChange>();
            public int format=1, map;
            public string build="11797782", source;
            public Dictionary<string,LinkEdit> links=new Dictionary<string,LinkEdit>();
            public Dictionary<string,RouteData> routes=new Dictionary<string,RouteData>();
            public Dictionary<string,bool> passable=new Dictionary<string,bool>();
            public Dictionary<string,int> hierarchy=new Dictionary<string,int>();
            public BrushArea[] noPaint=new BrushArea[0];
            public Dictionary<string,string[]> groups=new Dictionary<string,string[]>();
            public Lighting environment;
            public Dictionary<string,Planeptune.Maps.Region> regions=new Dictionary<string,Planeptune.Maps.Region>();
            public Dictionary<string,VolumeSet> volumes=new Dictionary<string,VolumeSet>();
            public Dictionary<string,ChestEdit> treasures=new Dictionary<string,ChestEdit>();
            public Dictionary<string,MapChange> changes=new Dictionary<string,MapChange>();
            public Dictionary<string,MapInstance> added=new Dictionary<string,MapInstance>();
            public Dictionary<string,string> removed=new Dictionary<string,string>();
            [ScriptIgnore] public int Count {get{return regions.Count+(environment==null?0:1)+removed.Keys.Union(added.Keys).Union(changes.Keys).Union(treasures.Keys).Union(volumes.Keys).Union(passable.Keys).Union(routes.Keys).Union(links.Keys).Union(hierarchy.Keys).Count();}}
        }
        private sealed class OriginalPose {
            public Matrix3D World;
            public Point3D Center;
            public double Radius;
        }
        private readonly Dictionary<Row,OriginalPose> originals=new Dictionary<Row,OriginalPose>();
        private readonly Dictionary<Row,Matrix3D> adjustments=new Dictionary<Row,Matrix3D>();
        private MapDraft draftMap;
        private string draftPath, draftText, draftError;
        private Row editTarget;
        private Border EditBox {get{return Element<Border>("DetailEditBox");}}
        private TextBox Input(string id){return Element<TextBox>("Detail"+id);}
        private static string EditKey(Row row) {
            if(row.Instance!=null)return row.Instance;
            if(row.Entry!=null)return row.Entry.key;
            return row.Group!=0?"lod/"+row.Group:"object/"+row.Id;
        }
        private static Row TargetOf(Row row) {return row.Owner??row;}
        private void InitEdits() {
            InitHierarchy();
            InitMapExport();
            InitChests();
            InitVolumes();
            InitAreas();
            InitEnvironment();
            InitGroups();
            InitPhysics();
            InitRoutes();
            InitLinks();
            Element<Expander>("DetailAxes").Header=D("Наклон и множители осей","Tilt and axis multipliers");
            foreach(var field in new[]{"X","Y","Z","Angle","Scale","TiltX","TiltZ","StretchX","StretchY","StretchZ"})
                Input(field).TextChanged+=delegate {Txt("EditError").Text="";};
            Btn("Save").Content=D("Сохранить","Save");
            Btn("Cancel").Content=D("Отмена","Cancel");
            Btn("Restore").Content=D("Вернуть исходное","Restore original");
            Txt("AngleLabel").Text=D("Поворот Y, °","Yaw, °");
            Txt("ScaleLabel").Text=D("Масштаб, ×","Scale, ×");
            Btn("Edit").Click+=delegate {if(CanTransform() && toolMode==0)SetTool(1);OpenEdit();};
            Btn("Cancel").Click+=delegate {CloseEdit();SetTool(0);};
            Btn("Save").Click+=delegate {SaveEdit(false);};
            Btn("Restore").Click+=delegate {SaveEdit(true);};
        }
        private void CloseEdit() {
            editTarget=null;
            EditBox.Visibility=Visibility.Collapsed;
            if(detailPick!=null && draftMap!=null)InstanceButtons();
            UpdateMapExport();
        }
        private bool CancelEdit() {
            if(editTarget==null && toolMode==0)return false;
            CloseEdit();SetTool(0);return true;
        }
        private void ClearEdits() {
            ClearHierarchy();
            CloseAreas();Visual("Areas").Content=null;
            ClearInstances();
            CloseEdit();
            originals.Clear();adjustments.Clear();
            draftMap=null;draftPath=draftText=draftError=null;
            ClearMapExport();
            ResetTools();
        }
        private void LoadEdits() {
            draftMap=new MapDraft {map=detail.Data.map,source=detail.Data.asset};
            try {
                draftPath=Path.Combine(objectContext.MapProjects,detail.Data.map+".svsmap.json");
                if(!File.Exists(draftPath))return;
                draftText=File.ReadAllText(draftPath,Encoding.UTF8);
                var stored=new JavaScriptSerializer().Deserialize<MapDraft>(draftText);
                if(stored==null || stored.map!=draftMap.map || stored.build!=draftMap.build ||
                    stored.source!=draftMap.source || stored.format!=1 || stored.changes==null ||
                    stored.changes.Values.Any(c=>c==null || !c.Valid()))
                    throw new InvalidDataException(D("Неверная версия или параметры карты.","Invalid map version or transform."));
                ValidateInstances(stored);
                ValidateHierarchy(stored);
                ValidateGroups(stored);
                ValidateLighting(stored.environment);
                ValidateAreas(stored);
                ValidateChests(stored);
                ValidateVolumes(stored);
                ValidateRoutes(stored);
                ValidateLinks(stored);
                draftMap=stored;
                SyncInstances();
                ApplyEdits();
            } catch(Exception ex) {
                draftError=D("Проект карты доступен только для чтения. ","Map project is read-only. ")+ex.Message;
                status.Text=draftError;
            } finally {UpdateMapExport();}
        }
        private void UpdateEditState(Row row) {
            var r=TargetOf(row);
            bool encounter=r.Layer=="project";
            Btn("Edit").Content=encounter?D("Расстановка","Placement"):D("Изменить","Edit");
            Btn("Edit").IsEnabled=encounter || draftError==null;
            MapChange saved;
            Txt("EditState").Text=encounter?D("Встреча проекта","Project encounter"):draftError??
                (draftMap.changes.TryGetValue(EditKey(r),out saved)?
                D("Проект карты","Map project")+" · "+Number(saved.angle)+"° · ×"+Number(saved.scale)+ExtraTransform(saved):"");
            Txt("EditState").ToolTip=draftPath;
        }
        private static string ValueText(double n){return n.ToString("0.######",CultureInfo.InvariantCulture);}
        private void OpenEdit() {
            CancelInstance();
            if(detailPick==null)return;
            var r=TargetOf(detailPick);
            if(r.Layer=="project") {
                CloseView();
                objectContext.EditEncounter(r.Entry);
                return;
            }
            editTarget=r;
            InstanceButtons();
            UpdateMapExport();
            EditBox.Visibility=Visibility.Visible;
            Element<ScrollViewer>("DetailScroll").ScrollToTop();
            Txt("EditTitle").Text=r!=detailPick?D("Владелец · ","Owner · ")+r.Title:
                r.Group!=0?D("Центр модели · все LOD","Model centre · all LODs"):
                r.Mesh!=0?D("Центр модели","Model centre"):D("Положение на карте","Map position");
            Txt("EditHint").Text=D("Поворот и масштаб относительно исходных. Сохраняется в проект карты, без изменения игры.",
                "Relative rotation and scale. Saved to the map project only.");
            Txt("EditError").Text="";
            var p=r.Center;
            Input("X").Text=ValueText(p.X+location.center["x"]);
            Input("Y").Text=ValueText(p.Y+location.center["y"]);
            Input("Z").Text=ValueText(location.center["z"]-p.Z);
            MapChange c;
            Btn("Restore").IsEnabled=draftMap.changes.TryGetValue(EditKey(r),out c);
            Input("Angle").Text=ValueText(c==null?0:c.angle);
            Input("Scale").Text=ValueText(c==null?1:c.scale);
            Input("TiltX").Text=ValueText(c==null?0:c.tiltX);
            Input("TiltZ").Text=ValueText(c==null?0:c.tiltZ);
            Input("StretchX").Text=ValueText(c==null?1:c.stretchX);
            Input("StretchY").Text=ValueText(c==null?1:c.stretchY);
            Input("StretchZ").Text=ValueText(c==null?1:c.stretchZ);
            Element<Expander>("DetailAxes").IsExpanded=ExtraTransform(c)!="";
            Input("X").Focus();Input("X").SelectAll();
        }
        private double ReadCoordinate(string id,double min,double max) {
            double n;
            if(!double.TryParse(Input(id).Text.Trim().Replace(',','.'),NumberStyles.Float,CultureInfo.InvariantCulture,out n)
                    || !(n>=min && n<=max)) {
                Input(id).Focus();Input(id).SelectAll();
                string title=id=="Scale"?D("Масштаб","Scale"):id=="Angle"?D("Поворот","Yaw"):id;
                throw new FormatException(title+" · "+ValueText(min)+" … "+ValueText(max));
            }
            return n;
        }
        private void SaveEdit(bool restore) {
            if(editTarget==null || draftError!=null)return;
            try {
                var r=editTarget;
                var key=EditKey(r);
                var next=NextDraft();
                if(restore)next.changes.Remove(key);
                else {
                    double x=ReadCoordinate("X",-100000,100000),y=ReadCoordinate("Y",-100000,100000),z=ReadCoordinate("Z",-100000,100000);
                    var c=ChangeFor(r);
                    c.angle=ReadCoordinate("Angle",-360,360);c.scale=ReadCoordinate("Scale",.01,100);
                    c.tiltX=ReadCoordinate("TiltX",-360,360);c.tiltZ=ReadCoordinate("TiltZ",-360,360);
                    c.stretchX=ReadCoordinate("StretchX",.01,100);
                    c.stretchY=ReadCoordinate("StretchY",.01,100);
                    c.stretchZ=ReadCoordinate("StretchZ",.01,100);
                    c.x+=Offset(x,r.Center.X+location.center["x"]);c.y+=Offset(y,r.Center.Y+location.center["y"]);
                    c.z+=Offset(z,location.center["z"]-r.Center.Z);
                    if(!c.Valid())throw new FormatException(D("Проверьте координаты и итоговый масштаб каждой оси (0,01–100).","Check coordinates and final scale on each axis (0.01–100)."));
                    next.changes[key]=c;
                }
                CommitDraft(next,true,true);
                SetTool(0);
                Txt("EditState").Text=(restore?D("Исходное восстановлено","Original restored"):D("Сохранено","Saved"))+
                    " · "+Path.GetFileName(draftPath);
            } catch(Exception ex) {Txt("EditError").Text=ex.GetBaseException().Message;}
        }
        private MapDraft NextDraft() {
            return new MapDraft {map=draftMap.map,source=draftMap.source,changes=new Dictionary<string,MapChange>(draftMap.changes),
                hierarchy=new Dictionary<string,int>(draftMap.hierarchy),
                noPaint=draftMap.noPaint,
                links=new Dictionary<string,LinkEdit>(draftMap.links),
                routes=new Dictionary<string,RouteData>(draftMap.routes),
                passable=new Dictionary<string,bool>(draftMap.passable),
                groups=new Dictionary<string,string[]>(draftMap.groups),
                groupTemplates=new Dictionary<string,GroupTemplate>(draftMap.groupTemplates),
                groupOrigins=new Dictionary<string,MapChange>(draftMap.groupOrigins),
                environment=draftMap.environment,
                regions=new Dictionary<string,Planeptune.Maps.Region>(draftMap.regions),
                volumes=new Dictionary<string,VolumeSet>(draftMap.volumes),
                treasures=new Dictionary<string,ChestEdit>(draftMap.treasures),
                added=new Dictionary<string,MapInstance>(draftMap.added),removed=new Dictionary<string,string>(draftMap.removed)};
        }
        private MapChange ChangeFor(Row r) {
            MapChange saved;
            if(draftMap.changes.TryGetValue(EditKey(r),out saved))return saved.Copy();
            var p=ParentPose(r).Transform(Original(r).Center);
            return new MapChange {name=r.Title,px=p.X+location.center["x"],py=p.Y+location.center["y"],pz=location.center["z"]-p.Z};
        }
        // A short-lived reader can hold either the lock file or the previous draft.
        // On every retry acquire the lock again and check for external edits.
        private void WriteMapDraft(string text) {
            Directory.CreateDirectory(Path.GetDirectoryName(draftPath));
            var temp=draftPath+"."+Guid.NewGuid().ToString("N")+".tmp";
            try {
                File.WriteAllText(temp,text,new UTF8Encoding(false));
                for(int attempt=0;;attempt++) {
                    try {
                        using(new FileStream(draftPath+".lock",FileMode.OpenOrCreate,FileAccess.Write,FileShare.None)) {
                            if((File.Exists(draftPath)?File.ReadAllText(draftPath,Encoding.UTF8):null)!=draftText)
                                throw new IOException(D("Карта изменена в другом окне. Откройте её заново.","Map changed in another window. Reopen it."));
                            if(draftText==null)File.Move(temp,draftPath);
                            else File.Replace(temp,draftPath,null);
                        }
                        return;
                    } catch(IOException ex) {
                        int code=ex.HResult & 65535;
                        if((code!=32 && code!=33) || attempt>=12 || !File.Exists(temp))throw;
                        System.Threading.Thread.Sleep(50);
                    }
                }
            } finally {if(File.Exists(temp))File.Delete(temp);}
        }
        private void CommitDraft(MapDraft next,bool remember,bool refocus,string pick=null) {
                bool structural=!next.added.Keys.SequenceEqual(draftMap.added.Keys) || !next.removed.Keys.SequenceEqual(draftMap.removed.Keys);
                if(structural)ValidateInstances(next);
                else ValidateBrush(next);
                ValidateHierarchy(next);
                ValidateGroups(next);
                ValidateLighting(next.environment);
                ValidateAreas(next);
                ValidateChests(next);
                ValidateVolumes(next);
                ValidateRoutes(next);
                ValidateLinks(next);
                if(next.changes.Values.Any(c=>!c.Valid()))throw new FormatException(D("Масштаб от 0,01 до 100. Проверьте координаты.","Scale must be 0.01 to 100. Check coordinates."));
                var text=new JavaScriptSerializer().Serialize(next);
                WriteMapDraft(text);
                EditorRuntime.Checkpoint();
                if(remember)RememberDraft();
                bool areasChanged=draftMap.regions.Count!=next.regions.Count || draftMap.regions.Any(p=>!next.regions.ContainsKey(p.Key) || next.regions[p.Key]!=p.Value);
                bool environmentChanged=draftMap.environment!=next.environment;
                draftMap=next;draftText=text;
                if(areasChanged)RefreshAreas();
                if(environmentChanged){ApplyEnvironment(next.environment);FillLighting();}
                ClearMapExport();
                if(drawing!=null)drawing.Cancel();
                var old=detailPick==null?focus:detailPick.Center;
                if(structural) {
                    if(pick==null)pick=next.added.Keys.Except(instanceRows.Keys).FirstOrDefault();
                    SyncInstances();
                    SelectInstance(pick);
                }
                ApplyEdits();
                foreach(ModelVisual3D view in Visual("Geometry").Children){
                    Row row=targets[view];
                    if(row.Mesh!=0 && originals.ContainsKey(row))view.Transform=new MatrixTransform3D(row.World);
                }
                if(!structural && (studying || (refocus && (focus-old).Length<2)))focus+=detailPick.Center-old;
                CloseEdit();UpdateLayers();Describe(detailPick);UpdateToolButtons();Camera();
                if(structural)ReloadInstances();
        }
        private static double Offset(double value,double origin) {
            return Math.Abs(value-origin)<.00000051?0:value-origin;
        }
        private OriginalPose Original(Row row) {
            OriginalPose pose;
            if(!originals.TryGetValue(row,out pose)) {
                pose=new OriginalPose {World=row.World,Center=row.Center,Radius=row.Radius};
                originals.Add(row,pose);
            }
            return pose;
        }
        private Matrix3D ParentPose(Row row) {
            Matrix3D parent;Row owner;
            if(row.Entry!=null && row.Entry.parent!=null && detailEntries.TryGetValue(row.Entry.parent,out owner)
                && adjustments.TryGetValue(owner,out parent))return parent;
            return Matrix3D.Identity;
        }
        private Matrix3D Adjustment(Row row,MapChange c) {
            var m=ParentPose(row);
            if(c!=null) {
                var pivot=row.Group!=0?new Point3D(c.px-location.center["x"],c.py-location.center["y"],location.center["z"]-c.pz):
                    m.Transform(Original(row).Center);
                m.ScaleAt(new Vector3D(c.scale*c.stretchX,c.scale*c.stretchY,c.scale*c.stretchZ),pivot);
                m.RotateAt(new Quaternion(new Vector3D(0,0,1),c.tiltZ),pivot);
                m.RotateAt(new Quaternion(new Vector3D(1,0,0),-c.tiltX),pivot);
                m.RotateAt(new Quaternion(new Vector3D(0,1,0),-c.angle),pivot);
                m.Translate(new Vector3D(c.x,c.y,-c.z));
            }
            return m;
        }
        private void MoveRow(Row row,MapChange c) {
            var m=Adjustment(row,c);
            if(c==null && m.IsIdentity)return;
            var source=Original(row);
            var world=source.World;world.Append(m);row.World=world;
            row.Center=m.Transform(source.Center);
            row.Radius=source.Radius*Math.Max(m.Transform(new Vector3D(1,0,0)).Length,
                Math.Max(m.Transform(new Vector3D(0,1,0)).Length,m.Transform(new Vector3D(0,0,1)).Length));
            adjustments[row]=m;
        }
        private void ApplyEdits() {
            detail.ChangeLayout(ApplyLayout);
        }
        private void ApplyLayout() {
            bool geometryChanged=originals.Keys.Any(r=>r.Entry==null) ||
                draftMap.changes.Keys.Any(k=>k.StartsWith("lod/") || k.StartsWith("object/"));
            foreach(var pair in originals) {
                pair.Key.World=pair.Value.World;pair.Key.Center=pair.Value.Center;pair.Key.Radius=pair.Value.Radius;
            }
            adjustments.Clear();
            foreach(var r in detailEntries.Values.OrderBy(r=>r.Entry.parent==null?0:1)) {
                MapChange c;
                draftMap.changes.TryGetValue(EditKey(r),out c);
                MoveRow(r,c);
            }
            foreach(var zone in zones) {
                var pos=EffectiveZones(zone.Owner,zone.Zone).First().center;
                zone.World=zone.Owner.World;
                zone.Center=zone.World.Transform(new Point3D(pos[0],pos[1],pos[2]));
            }
            if(!geometryChanged)return;
            var seen=new HashSet<string>();
            foreach(var row in detail.Rows) {
                if(row.Entry!=null || row.Owner!=null)continue;
                if(!draftMap.changes.ContainsKey(EditKey(row)) && !originals.ContainsKey(row))continue;
                var key=EditKey(row);
                if(!seen.Add(key))continue;
                MapChange c;draftMap.changes.TryGetValue(key,out c);
                detail.TransformRows(row,part=>MoveRow(part,c));
            }
            foreach(var row in detail.Rows.Where(r=>r.Layer=="script")) {
                row.Center=row.Owner.World.Transform(new Point3D());
            }
        }
        private void AppendEdit(MapObjectInfo entry,Transform3DGroup transform) {
            Row row;Matrix3D m;
            if(detailEntries.TryGetValue(entry.key,out row) && adjustments.TryGetValue(row,out m))
                transform.Children.Add(new MatrixTransform3D(m));
        }
        private void ApplySymbolEdit(Row row,ref Matrix3D matrix) {
            Matrix3D m;
            if(adjustments.TryGetValue(row,out m)) {
                matrix=Matrix3D.Identity;matrix.Translate((Vector3D)originals[row].Center);matrix.Append(m);
            }
        }
    }
}

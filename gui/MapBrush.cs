using System;
using System.Collections.Generic;
using System.Globalization;
using System.IO;
using System.Linq;
using System.Security.Cryptography;
using System.Text;
using System.Windows;
using System.Windows.Automation;
using System.Windows.Controls;
using System.Windows.Input;
using System.Windows.Media;
using System.Windows.Media.Media3D;
using Row = Svs.ModManager.DetailScene.Row;
using Zone = Svs.ModManager.DetailScene.Zone;

namespace Svs.ModManager {
    internal sealed partial class DetailScene {
        // A stroke sees original high-detail surfaces, including triangles just
        // outside the camera frustum. No textures or preview LOD state are read.
        internal ModelVisual3D BrushSurface(Point3D center,double reach){
            var geometry=new Dictionary<int,GeometryModel3D>();
            var result=new ModelVisual3D();
            var material=new DiffuseMaterial(Brushes.White);
            material.Freeze();
            lock(gate){
                foreach(var row in render){
                    if(row.Hidden || !row.Enabled || row.Instance!=null || row.Layer!="environment" ||
                        (row.Center-center).LengthSquared>(reach+row.Radius)*(reach+row.Radius))continue;
                    LodSet set;
                    if(row.Group!=0 && lodSets.TryGetValue(row.Group,out set) && set.Near!=row.Lod)continue;
                    Mesh mesh;
                    if(!Meshes.TryGetValue(row.Mesh,out mesh))continue;
                    GeometryModel3D model;
                    if(!geometry.TryGetValue(mesh.id,out model)){
                        var vertices=new float[5*mesh.count];
                        var indices=new int[mesh.indices.Sum()];
                        Buffer.BlockCopy(Read(mesh.offset,vertices.Length*4),0,vertices,0,vertices.Length*4);
                        Buffer.BlockCopy(Read(mesh.offset+vertices.Length*4,indices.Length*4),0,indices,0,indices.Length*4);
                        var positions=new Point3DCollection(mesh.count);
                        for(int i=0;i<vertices.Length;i+=5)positions.Add(new Point3D(vertices[i],vertices[i+1],vertices[i+2]));
                        var shape=new MeshGeometry3D {Positions=positions,TriangleIndices=new Int32Collection(indices)};
                        model=new GeometryModel3D(shape,material){BackMaterial=material};
                        model.Freeze();geometry.Add(mesh.id,model);
                    }
                    result.Children.Add(new ModelVisual3D {Content=model,Transform=new MatrixTransform3D(row.World)});
                }
            }
            return result;
        }
    }
    internal sealed partial class ScenePlacement {
        public sealed class BrushArea {
            public double x,y,z,radius;
        }
        private sealed class BrushVolume {
            public Zone Shape;
            public Matrix3D Inverse;
            public bool Contains(Point3D point){
                var p=Inverse.Transform(point);
                var z=Shape;
                if(z.shape==1)return Math.Abs(p.X)<=z.size[0]*.5 && Math.Abs(p.Y)<=z.size[1]*.5 && Math.Abs(p.Z)<=z.size[2]*.5;
                double h=z.shape==2?Math.Max(0,z.height*.5-z.radius):0;
                if(z.direction==0)p.X=Math.Max(0,Math.Abs(p.X)-h);
                else if(z.direction==2)p.Z=Math.Max(0,Math.Abs(p.Z)-h);
                else p.Y=Math.Max(0,Math.Abs(p.Y)-h);
                return ((Vector3D)p).LengthSquared<=z.radius*z.radius;
            }
        }
        private sealed class BrushPoint {
            public Point3D Foot;
            public double Turn,Scale;
        }
        private sealed class PaintStroke {
            public double Radius,Gap,Slope,Size,Height;
            public int Count,Seed,Steep,Blocked,Close,Misses,Stamps;
            public bool Exclude;
            public Row Source;
            public Point3D? Previous;
            public ModelVisual3D Ground;
            public Point3D GroundCenter;
            public uint State;
            public List<BrushPoint> Points=new List<BrushPoint>();
            public List<Point3D> Path=new List<Point3D>();
            public List<Point3D> Occupied=new List<Point3D>();
            public List<BrushVolume> Volumes=new List<BrushVolume>();
            public double Sample(){
                State=unchecked(1664525u*State+1013904223u);
                return State/4294967296.0;
            }
        }
        private PaintStroke brushStroke;
        private List<Point3D> previousPath;
        private Canvas BrushOverlay {get{return Element<Canvas>("DetailBrushPreview");}}
        private bool BrushMode {get{return MeshObject(placing) && Element<CheckBox>("DetailBrush").IsChecked==true;}}
        private void InitBrush(){
            var toggle=Element<CheckBox>("DetailBrush");
            toggle.Content=D("Кисть декораций","Decoration brush");
            Btn("BrushRepeat").Content=D("Повторить по тому же пути","Repeat along last path");
            Btn("BrushRepeat").Click+=delegate {
                if(BrushMode && previousPath!=null && brushStroke==null)BeginStroke(new Point(),true);
            };
            toggle.Click+=delegate {AbortStroke();BrushHint();};
            Element<CheckBox>("DetailBrushBlock").Content=D("Запретить участок","Exclude area");
            Element<CheckBox>("DetailBrushZones").Content=D("Обходить триггеры и преграды","Avoid triggers and barriers");
            Element<CheckBox>("DetailBrushBlock").Click+=delegate {BrushHint();};
            Btn("BrushClear").Content=D("Убрать запреты кисти","Clear excluded areas");
            Btn("BrushClear").Click+=delegate {
                if(!BrushMode || draftMap.noPaint.Length==0)return;
                try {
                    var next=NextDraft();next.noPaint=new BrushArea[0];
                    CommitDraft(next,true,false);BrushOverlay.Children.Clear();BrushHint();
                }catch(Exception e){Txt("PlaceHint").Text=e.Message;}
            };
            string[] names={"Radius","Gap","Slope","Count","Seed","Size"};
            string[] captions={D("Радиус, м","Radius, m"),D("Интервал, м","Spacing, m"),D("Уклон до, °","Slope limit, °"),
                D("Проб на круг","Samples"),D("Зерно","Seed"),D("Размер ±%","Scale ±%")};
            for(int i=0;i<names.Length;i++){
                Txt("Brush"+names[i]+"Label").Text=captions[i];
                AutomationProperties.SetName(Input("Brush"+names[i]),captions[i]);
            }
            surface.MouseLeftButtonUp+=delegate(object s,MouseButtonEventArgs e){
                if(brushStroke==null)return;
                HoverBrush(e.GetPosition(surface));FinishStroke();e.Handled=true;
            };
            surface.LostMouseCapture+=delegate {if(brushStroke!=null)AbortStroke();};
            surface.MouseLeave+=delegate {if(brushStroke==null && BrushMode)BrushOverlay.Children.Clear();};
            OnWindowDeactivated(delegate {if(brushStroke!=null)AbortStroke();});
        }
        private void BrushHint(){
            Element<StackPanel>("DetailBrushOptions").Visibility=BrushMode?Visibility.Visible:Visibility.Collapsed;
            if(BrushMode)Txt("PlaceHint").Text=Element<CheckBox>("DetailBrushBlock").IsChecked==true?
                D("Щёлкните для запрета участка. Красные круги сохраняются в проекте.","Click to exclude an area. Red circles are saved in the project."):
                D("ЛКМ · мазок до 128 копий. Esc · отменить. Ctrl+Z · убрать мазок.","Drag to paint up to 128 copies. Esc cancels. Ctrl+Z undoes a stroke.");
            else if(MeshObject(placing))Txt("PlaceHint").Text=D("Щёлкните по опоре для одной копии.","Click a surface to place one copy.");
        }
        private static void ValidateBrush(MapDraft map){
            if(map.noPaint==null || map.noPaint.Any(a=>a==null || !(a.radius>=.1 && a.radius<=50 &&
                Math.Abs(a.x)<=200000 && Math.Abs(a.y)<=200000 && Math.Abs(a.z)<=200000)))throw new InvalidDataException("noPaint");
        }
        private void AbortStroke(){
            bool active=brushStroke!=null;
            brushStroke=null;
            BrushOverlay.Children.Clear();
            if(active && surface.IsMouseCaptured)surface.ReleaseMouseCapture();
        }
        private int BrushInteger(string name,int min,int max){
            double value=ReadCoordinate(name,min,max);
            if(value!=Math.Truncate(value))throw new FormatException(D("Введите целое число.","Enter a whole number."));
            return (int)value;
        }
        private bool BeginStroke(Point mouse,bool repeat=false){
            try{
                var proto=Prototypes.SelectedItem as Prototype;
                if(proto==null || !MeshObject(proto.Mesh))throw new InvalidOperationException(D("Выберите модель.","Choose a model."));
                var source=Native(EditKey(proto.Mesh));
                var stroke=new PaintStroke {
                    Radius=ReadCoordinate("BrushRadius",.1,50),Gap=ReadCoordinate("BrushGap",.05,100),
                    Count=BrushInteger("BrushCount",1,64),Slope=ReadCoordinate("BrushSlope",0,89),
                    Seed=BrushInteger("BrushSeed",0,Int32.MaxValue),Size=ReadCoordinate("BrushSize",0,95)*.01,
                    Source=source,Exclude=Element<CheckBox>("DetailBrushBlock").IsChecked==true};
                stroke.State=(uint)stroke.Seed;
                var m=Original(source).World;
                var mesh=detail.Meshes[source.Mesh];
                var lo=mesh.lo;var hi=mesh.hi;
                stroke.Height=(Math.Abs(m.M12)*(hi[0]-lo[0])+Math.Abs(m.M22)*(hi[1]-lo[1])+Math.Abs(m.M32)*(hi[2]-lo[2]))*.5;
                foreach(var copy in instanceRows.Values)if(MeshObject(copy[0]) && !copy[0].Hidden)
                    stroke.Occupied.Add(PivotOf(copy[0]));
                foreach(var r in detail.Rows)if(MeshObject(r) && r.Instance==null && r.Enabled && !r.Hidden && r.Mesh==source.Mesh)
                    stroke.Occupied.Add(r.Center);
                if(Element<CheckBox>("DetailBrushZones").IsChecked==true)
                    foreach(var row in zones.Where(z=>!z.Hidden))foreach(var z in EffectiveZones(row.Owner,row.Zone)){
                        if(z.passable)continue;
                        var inv=ZoneWorld(row,z);
                        if(!inv.HasInverse)continue;
                        inv.Invert();
                        stroke.Volumes.Add(new BrushVolume {Inverse=inv,Shape=z});
                    }
                if(repeat){
                    stroke.Exclude=false;brushStroke=stroke;
                    foreach(var center in previousPath){stroke.Previous=center;Stamp(stroke,center);}
                    FinishStroke();return true;
                }
                if(!surface.CaptureMouse())throw new InvalidOperationException(D("Не удалось начать мазок.","Could not start stroke."));
                brushStroke=stroke;
                HoverBrush(mouse);
            }catch(Exception e){AbortStroke();Txt("PlaceHint").Text=e.Message;}
            return true;
        }
        private static Matrix3D ZoneWorld(Row row,Zone z){
            var m=Matrix3D.Identity;
            m.Rotate(new Quaternion(new Vector3D(0,0,1),z.rotation[2]));
            m.Rotate(new Quaternion(new Vector3D(1,0,0),z.rotation[0]));
            m.Rotate(new Quaternion(new Vector3D(0,1,0),z.rotation[1]));
            m.Translate(new Vector3D(z.center[0],z.center[1],z.center[2]));m.Append(row.World);
            return m;
        }
        private static double GroundDistance2(Point3D a,Point3D b){
            double x=a.X-b.X,z=a.Z-b.Z;return x*x+z*z;
        }
        private Point3D LocalBrushArea(BrushArea a){
            return new Point3D(a.x-location.center["x"],a.y-location.center["y"],location.center["z"]-a.z);
        }
        private bool BlockedAt(PaintStroke stroke,Point3D foot){
            foreach(var area in draftMap.noPaint){
                var center=LocalBrushArea(area);
                if(Math.Abs(center.Y-foot.Y)<=Math.Max(1,area.radius) && GroundDistance2(center,foot)<=area.radius*area.radius)return true;
            }
            return stroke.Volumes.Any(v=>v.Contains(foot) || v.Contains(foot+new Vector3D(0,.1,0)));
        }
        private bool BrushGround(Point3D sample,double range,out Point3D foot,out double slope){
            double dist=double.PositiveInfinity,cos=0;
            var top=sample+new Vector3D(0,range,0);
            VisualTreeHelper.HitTest(brushStroke.Ground,null,result=>{
                var hit=result as RayMeshGeometry3DHitTestResult;
                if(hit!=null && hit.DistanceToRayOrigin<dist && hit.DistanceToRayOrigin<=2*range){
                    var v=hit.MeshHit.Positions;var a=v[hit.VertexIndex1];
                    var mat=((ModelVisual3D)hit.VisualHit).Transform.Value;
                    var n=Vector3D.CrossProduct(mat.Transform(v[hit.VertexIndex2]-a),mat.Transform(v[hit.VertexIndex3]-a));
                    if(n.LengthSquared>1e-18){dist=hit.DistanceToRayOrigin;cos=Math.Min(1,Math.Abs(n.Y)/n.Length);}
                }
                return HitTestResultBehavior.Continue;
            },new RayHitTestParameters(top,new Vector3D(0,-1,0)));
            foot=new Point3D(sample.X,Math.Round(top.Y-dist,6),sample.Z);
            slope=Math.Acos(cos)*180/Math.PI;
            return !Double.IsInfinity(dist);
        }
        private void Stamp(PaintStroke stroke,Point3D center){
            if(stroke.Points.Count>=128 || stroke.Stamps>=64)return;
            stroke.Path.Add(center);
            if(stroke.Ground==null || (center-stroke.GroundCenter).Length>stroke.Radius){
                stroke.GroundCenter=center;
                stroke.Ground=detail.BrushSurface(center,stroke.Radius*2.5+1);
            }
            stroke.Stamps++;
            for(int i=0;i<stroke.Count && stroke.Points.Count<128;i++){
                double angle=stroke.Sample()*2*Math.PI;
                double r=stroke.Radius*Math.Sqrt(stroke.Sample());
                var sample=center+new Vector3D(Math.Cos(angle)*r,0,Math.Sin(angle)*r);
                double turn=stroke.Sample()*360,scale=1+(2*stroke.Sample()-1)*stroke.Size;
                Point3D p;double slope;
                if(!BrushGround(sample,Math.Max(1,Math.Min(6,stroke.Radius)),out p,out slope)){stroke.Misses++;continue;}
                if(slope>stroke.Slope+1e-6){stroke.Steep++;continue;}
                if(BlockedAt(stroke,p)){stroke.Blocked++;continue;}
                if(stroke.Occupied.Any(o=>GroundDistance2(o,p)<stroke.Gap*stroke.Gap)){stroke.Close++;continue;}
                stroke.Points.Add(new BrushPoint{Foot=p,Turn=turn,Scale=scale});
                stroke.Occupied.Add(p);
            }
        }
        private void HoverBrush(Point mouse){
            BrushOverlay.Children.Clear();
            if(!BrushMode || detail==null || draftMap==null)return;
            var center=SupportAt(mouse);
            var stroke=brushStroke;
            double radius;
            if(!Double.TryParse(Input("BrushRadius").Text.Replace(',','.'),NumberStyles.Float,CultureInfo.InvariantCulture,out radius) ||
                !(radius>=.1 && radius<=50))return;
            foreach(var area in draftMap.noPaint)BrushCircle(LocalBrushArea(area),area.radius,Brushes.OrangeRed);
            if(!center.HasValue)return;
            // Stabilise the stroke origin across subpixel changes in viewport layout.
            // The final height still comes from the triangle at the sample position.
            var p=center.Value;
            p.X=RoundStep(p.X+location.center["x"],.05)-location.center["x"];
            p.Z=location.center["z"]-RoundStep(location.center["z"]-p.Z,.05);
            p.Y=RoundStep(p.Y+location.center["y"],.05)-location.center["y"];
            bool exclude=Element<CheckBox>("DetailBrushBlock").IsChecked==true;
            BrushCircle(p,radius,exclude?Brushes.OrangeRed:Brushes.Aquamarine);
            if(stroke==null)return;
            if(stroke.Exclude){stroke.Previous=p;return;}
            if(!stroke.Previous.HasValue){
                Stamp(stroke,p);stroke.Previous=p;
            }else{
                var last=stroke.Previous.Value;
                var step=Math.Max(stroke.Gap,stroke.Radius*.6);
                double distance=Math.Sqrt(GroundDistance2(p,last));
                if(Math.Abs(p.Y-last.Y)>Math.Max(2,2*stroke.Radius)){stroke.Previous=p;Stamp(stroke,p);}
                else if(distance>=step) {
                    var direction=(p-last)/distance;
                    for(double d=step;d<=distance && stroke.Stamps<64 && stroke.Points.Count<128;d+=step){
                        stroke.Previous=last+direction*d;
                        Stamp(stroke,stroke.Previous.Value);
                    }
                }
            }
            foreach(var drop in stroke.Points)BrushCircle(drop.Foot,.06,Brushes.Gold);
            BrushStats(stroke);
        }
        private void BrushStats(PaintStroke stroke){
            Txt("PlaceHint").Text=D("Копий ","Copies ")+stroke.Points.Count+D(" · уклон "," · slope ")+stroke.Steep+
                D(" · запрет "," · blocked ")+stroke.Blocked+D(" · близко "," · near ")+stroke.Close+D(" · нет опоры "," · unsupported ")+stroke.Misses;
            AutomationProperties.SetItemStatus(Txt("PlaceHint"),String.Join("/",stroke.Points.Count,stroke.Steep,stroke.Blocked,stroke.Close,stroke.Misses,stroke.Stamps));
        }
        private void BrushCircle(Point3D center,double radius,Brush brush){
            var camera=Element<PerspectiveCamera>("SceneCamera");var f=camera.LookDirection;f.Normalize();
            var right=Vector3D.CrossProduct(f,new Vector3D(0,1,0));right.Normalize();
            var up=Vector3D.CrossProduct(right,f);
            var half=new Point(viewport.ActualWidth/2,viewport.ActualHeight/2);
            var line=new System.Windows.Shapes.Polyline {Stroke=brush,StrokeThickness=2};
            double lens=half.X/Math.Tan(camera.FieldOfView*Math.PI/360);
            int steps=radius<.1?6:36;
            for(int i=0;i<=steps;i++){
                double a=i*(Math.PI*2/steps);
                var v=center-camera.Position+new Vector3D(Math.Cos(a)*radius,.02,Math.Sin(a)*radius);
                double depth=Vector3D.DotProduct(v,f);
                if(depth<=camera.NearPlaneDistance)return;
                line.Points.Add(half+new Vector(Vector3D.DotProduct(v,right),-Vector3D.DotProduct(v,up))*(lens/depth));
            }
            BrushOverlay.Children.Add(line);
        }
        private static string BrushKey(HashAlgorithm hash,int map,string template,int seed,MapInstance item){
            string key=String.Format(CultureInfo.InvariantCulture,"{0}|{1}|{2}|{3:R}|{4:R}|{5:R}",map,template,seed,item.x,item.y,item.z);
            return "new/"+BitConverter.ToString(hash.ComputeHash(Encoding.UTF8.GetBytes(key)),0,16).Replace("-","").ToLowerInvariant();
        }
        private void FinishStroke(){
            var stroke=brushStroke;
            if(stroke==null)return;
            AbortStroke();
            if(!stroke.Previous.HasValue){Txt("PlaceHint").Text=D("Нужна опора на карте.","Choose a surface.");return;}
            try{
                var next=NextDraft();
                if(stroke.Exclude){
                    var p=stroke.Previous.Value;
                    var area=new BrushArea{x=p.X+location.center["x"],y=p.Y+location.center["y"],z=location.center["z"]-p.Z,radius=stroke.Radius};
                    next.noPaint=next.noPaint.Concat(new[]{area}).ToArray();
                    CommitDraft(next,true,false);
                    Element<CheckBox>("DetailBrushBlock").IsChecked=false;
                    BrushHint();BrushCircle(p,area.radius,Brushes.OrangeRed);
                    return;
                }
                previousPath=stroke.Path;Btn("BrushRepeat").IsEnabled=true;
                if(stroke.Points.Count==0){BrushStats(stroke);return;}
                var src=Original(stroke.Source).Center;
                var origin=new[]{src.X+location.center["x"],src.Y+location.center["y"],location.center["z"]-src.Z};
                using(var hash=SHA256.Create()){
                    foreach(var drop in stroke.Points){
                        var p=drop.Foot;
                        var item=new MapInstance{template=EditKey(stroke.Source),origin=origin,
                            x=p.X+location.center["x"],y=p.Y+location.center["y"]+stroke.Height*drop.Scale,z=location.center["z"]-p.Z};
                        string key=BrushKey(hash,next.map,item.template,stroke.Seed,item);
                        if(next.added.ContainsKey(key))key="new/"+Guid.NewGuid().ToString("N");
                        next.added.Add(key,item);
                        next.changes.Add(key,new MapChange {name=stroke.Source.Title,px=item.x,py=item.y,pz=item.z,
                            angle=drop.Turn,scale=drop.Scale});
                    }
                }
                CommitDraft(next,true,false,EditKey(placing));
                BrushStats(stroke);
            }catch(Exception e){Txt("PlaceHint").Text=e.GetBaseException().Message;}
        }
    }
}

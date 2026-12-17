using System;
using System.Collections.Generic;
using System.Linq;
using System.Windows;
using System.Windows.Controls;
using System.Windows.Media;
using System.Windows.Media.Media3D;
using System.Windows.Threading;

namespace Svs.ModManager {
    public sealed class WorldSky {
        public int time,weather;
        public double strength=.76,heading=308,height=58,power=1,fog;
        public bool shadows=true,reflection=true;
        public void Validate(){
            if(!(time>=0 && time<=2 && weather>=0 && weather<=2 && strength>=0 && strength<=1 && heading>=0 && heading<=360 &&
                height>=5 && height<=90 && power>=0 && power<=2 && fog>=0 && fog<=1))
                throw new System.IO.InvalidDataException("World sky");
        }
    }

    internal sealed partial class ModelPreview {
        private readonly ModelVisual3D shade=new ModelVisual3D(),waterMirror=new ModelVisual3D(),atmosphere=new ModelVisual3D();
        private readonly DispatcherTimer climateTimer=new DispatcherTimer{Interval=TimeSpan.FromMilliseconds(66)};
        private WorldSky climate;
        private WorldObjects climateWorld;
        private Dictionary<ModelVisual3D,int> climateObjects;
        private bool staleMirror;
        private Color hazeColor;
        private Vector3D sunlight;
        private static Color SkyColor(string s){return (Color)ColorConverter.ConvertFromString(s);}
        private static GeometryModel3D Flat(MeshGeometry3D mesh,Color color){
            var mat=new DiffuseMaterial(new SolidColorBrush(color));
            var obj=new GeometryModel3D(mesh,mat){BackMaterial=mat};obj.Freeze();return obj;
        }
        private static void Triangle(MeshGeometry3D mesh,Point3D a,Point3D b,Point3D c){
            int i=mesh.Positions.Count;
            mesh.Positions.Add(a);mesh.Positions.Add(b);mesh.Positions.Add(c);
            mesh.TriangleIndices.Add(i);mesh.TriangleIndices.Add(i+1);mesh.TriangleIndices.Add(i+2);
        }
        private static double Turn(Point a,Point b,Point c){return Vector.CrossProduct(b-a,c-a);}
        private static List<Point> Outline(IEnumerable<Point> points){
            var p=points.Distinct().OrderBy(v=>v.X).ThenBy(v=>v.Y).ToArray();
            if(p.Length<3)return new List<Point>();
            var hull=new List<Point>();
            foreach(var v in p){
                while(hull.Count>1 && Turn(hull[hull.Count-2],hull.Last(),v)<=0)hull.RemoveAt(hull.Count-1);
                hull.Add(v);
            }
            int bottom=hull.Count;
            for(int i=p.Length-2;i>=0;i--){
                while(hull.Count>bottom && Turn(hull[hull.Count-2],hull.Last(),p[i])<=0)hull.RemoveAt(hull.Count-1);
                hull.Add(p[i]);
            }
            hull.RemoveAt(hull.Count-1);return hull;
        }
        private static List<Point> Clip(List<Point> shape,Vector axis,double edge){
            var result=new List<Point>();
            if(shape.Count==0)return result;
            var a=shape.Last();double sa=axis*(Vector)a-edge;
            foreach(var b in shape){
                double sb=axis*(Vector)b-edge;
                if((sa>0)!=(sb>0))result.Add(a+(b-a)*(sa/(sa-sb)));
                if(sb<=0)result.Add(b);
                a=b;sa=sb;
            }
            return result;
        }
        private static IEnumerable<Point3D> Samples(Model3D obj,Matrix3D parent){
            var m=obj.Transform.Value*parent;
            var g=obj as Model3DGroup;
            if(g!=null){
                foreach(var child in g.Children)foreach(var v in Samples(child,m))yield return v;
                yield break;
            }
            var part=obj as GeometryModel3D;
            var geo=part==null?null:part.Geometry as MeshGeometry3D;
            if(geo==null)yield break;
            for(int i=0;i<geo.Positions.Count;i+=Math.Max(1,geo.Positions.Count/120))yield return m.Transform(geo.Positions[i]);
        }
        private static void Polygon(MeshGeometry3D mesh,List<Point> points,double y){
            if(points.Count<3)return;
            for(int i=2;i<points.Count;i++)Triangle(mesh,new Point3D(points[0].X,y,points[0].Y),
                new Point3D(points[i].X,y,points[i].Y),new Point3D(points[i-1].X,y,points[i-1].Y));
        }
        private void ProjectObjects(bool updateShadow){
            if(climate==null || climateObjects==null)return;
            var shadows=new MeshGeometry3D();var reflections=new MeshGeometry3D();
            var waters=climateWorld.entries.Where(o=>o.kind=="water" && camera.Position.Y>o.y).Take(16).ToArray();
            if(!climate.reflection)waters=new WorldObject[0];
            int budget=600;
            foreach(var pair in climateObjects){
                var obj=climateWorld.entries[pair.Value];
                if(obj.kind=="water" || obj.kind=="trigger" || obj.kind=="safe_area")continue;
                var visual=pair.Key;
                if(tester.HasValue && VisualTreeHelper.GetParent(visual)==null)continue;
                var matrix=visual.Transform.Value;
                var group=visual.Content as Model3DGroup;
                var parts=obj.patch==null?new[]{visual.Content}:group.Children.ToArray();
                for(int n=0;n<parts.Length && budget>0;n++,budget--){
                    double ground=obj.y+(obj.patch==null?0:obj.patch.points[n][1])+.015;
                    var points=Samples(parts[n],matrix).ToArray();
                    if(updateShadow && climate.shadows){
                        var wall=Outline(points.Select(p=>{
                            var projected=p+sunlight*(Math.Max(0,p.Y-ground)/-sunlight.Y);
                            return new Point(projected.X,projected.Z);
                        }));
                        Polygon(shadows,wall,ground);
                    }
                    foreach(var water in waters){
                        var eye=camera.Position;
                        double y=water.y;
                        var mirror=Outline(points.Where(p=>p.Y>y).Select(p=>{
                            var reflected=new Point3D(p.X,2*y-p.Y,p.Z);
                            var onWater=eye+(reflected-eye)*((eye.Y-y)/(eye.Y-reflected.Y));
                            return new Point(onWater.X-water.x,onWater.Z-water.z);
                        }));
                        double angle=water.yaw*Math.PI/180;
                        var u=new Vector(Math.Cos(angle),-Math.Sin(angle));var v=new Vector(-u.Y,u.X);
                        foreach(int sign in new[]{1,-1}){
                            mirror=Clip(mirror,u*sign,water.patch.width*water.scale*.5);
                            mirror=Clip(mirror,v*sign,water.patch.depth*water.scale*.5);
                        }
                        Polygon(reflections,mirror.Select(q=>q+new Vector(water.x,water.z)).ToList(),y+.008);
                    }
                }
            }
            if(updateShadow)shade.Content=climate.shadows && climate.power>0?Flat(shadows,Color.FromArgb((byte)(125*climate.strength),21,24,51)):null;
            waterMirror.Content=reflections.Positions.Count>0?Flat(reflections,Color.FromArgb(80,21,74,108)):null;
            staleMirror=false;
        }

        private void SkyFrame(){
            RequestWorldFrame();
            if(climate==null || model.Content==null || !window.IsVisible)return;
            if(staleMirror)ProjectObjects(false);
            if(climate.weather==0 && climate.fog==0){atmosphere.Content=null;return;}
            var group=new Model3DGroup();
            var eye=camera.Position;
            var dir=camera.LookDirection;
            double distance=dir.Length;
            dir.Normalize();
            var right=Vector3D.CrossProduct(dir,new Vector3D(0,1,0));right.Normalize();
            var up=Vector3D.CrossProduct(right,dir);
            double fov=Math.Tan(camera.FieldOfView*Math.PI/360);
            double aspect=surface.ActualHeight/Math.Max(1,surface.ActualWidth);
            if(climate.fog>0){
                for(int i=6;i>0;i--){
                    double z=distance*i/5.0;
                    var p=eye+dir*z;
                    var r=right*(z*fov*1.01);var u=up*(z*fov*aspect*1.01);
                    var fogMesh=new MeshGeometry3D();
                    Triangle(fogMesh,p-r-u,p+r-u,p+r+u);Triangle(fogMesh,p-r-u,p+r+u,p-r+u);
                    group.Children.Add(Flat(fogMesh,Color.FromArgb((byte)(climate.fog*62),hazeColor.R,hazeColor.G,hazeColor.B)));
                }
            }
            if(climate.weather!=0){
                var mesh=new MeshGeometry3D();
                double seconds=(DateTime.UtcNow.Ticks%TimeSpan.TicksPerHour)/(double)TimeSpan.TicksPerSecond;
                bool snow=climate.weather==2;
                for(int i=0;i<300;i++){
                    double speed=.7+(i*17%19)/20.0;
                    double z=distance*(.07+.8*(i*43%307)/307.0);
                    double a=(i*.618033+seconds*(snow?.035:.14))%1;
                    double b=(i*.2435+speed*seconds*(snow?.21:1.55))%1;
                    var p=eye+dir*z+right*((a*2-1)*fov*z)+up*((1-b*2)*fov*z*aspect);
                    var u=right*(fov*z*(snow?.004:.0014));
                    var v=snow?up*(fov*z*.004):(up-right*.08)*(fov*z*.052);
                    Triangle(mesh,p-u,p+u,p+v);
                    if(snow)Triangle(mesh,p+u,p-u,p-v);
                }
                group.Children.Add(Flat(mesh,snow?Color.FromArgb(230,255,255,255):Color.FromArgb(150,185,223,255)));
            }
            group.Freeze();atmosphere.Content=group;
        }
        private void UpdateSky(){
            climate=climateWorld.sky;
            if(climate==null)return;
            var preset=ScenePlacement.lightPresets[climate.time];
            hazeColor=SkyColor(preset.fog);
            surface.Background=new LinearGradientBrush(SkyColor(preset.sky),hazeColor,90);
            double a=climate.heading*Math.PI/180,b=climate.height*Math.PI/180;
            sunlight=new Vector3D(Math.Sin(a)*Math.Cos(b),-Math.Sin(b),-Math.Cos(a)*Math.Cos(b));
            var group=new Model3DGroup();
            group.Children.Add(new AmbientLight(SkyColor(preset.ambient)));
            var sun=SkyColor(preset.sun);
            double power=climate.power*(climate.weather==0?1:.62);
            var ambient=SkyColor(preset.ambient);
            worldLight=new[]{ambient.R/255f,ambient.G/255f,ambient.B/255f,0f,sun.R/255f,sun.G/255f,sun.B/255f,(float)power,
                (float)-sunlight.X,(float)-sunlight.Y,(float)-sunlight.Z,0f,0f,0f,0f,0f};
            group.Children.Add(new DirectionalLight(Color.FromRgb((byte)Math.Min(255,power*sun.R),
                (byte)Math.Min(255,power*sun.G),(byte)Math.Min(255,power*sun.B)),sunlight));
            group.Freeze();
            ((ModelVisual3D)UI<Viewport3D>("ModelViewport").Children[0]).Content=group;
            ProjectObjects(true);
            SkyFrame();
            if(climate.weather!=0)climateTimer.Start();else climateTimer.Stop();
        }
        private void SkyControls(StackPanel panel,WorldObjects doc,Dictionary<ModelVisual3D,int> markers,Action<WorldSky> save){
            climateWorld=doc;climateObjects=markers;
            var view=UI<Viewport3D>("ModelViewport");
            view.Children.Add(shade);view.Children.Add(waterMirror);view.Children.Add(atmosphere);
            climateTimer.Tick+=delegate{SkyFrame();};
            window.Closed+=delegate{climateTimer.Stop();};
            var root=new StackPanel{Margin=new Thickness(4)};
            panel.Children.Add(new Expander{Header=WL("Освещение и погода","Lighting and weather"),Content=root,Margin=new Thickness(0,7,0,3)});
            var state=doc.sky??new WorldSky();
            var preset=new ComboBox{ItemsSource=new[]{WL("День","Day"),WL("Закат","Sunset"),WL("Лунная ночь","Moonlight")},SelectedIndex=state.time};
            var weather=new ComboBox{ItemsSource=new[]{WL("Ясно","Clear"),WL("Дождь","Rain"),WL("Снег","Snow")},SelectedIndex=state.weather,Margin=new Thickness(0,4,0,0)};
            root.Children.Add(preset);root.Children.Add(weather);
            Func<string,double,double,double,Slider> slider=(name,min,max,value)=>{
                var title=new TextBlock{Text=name+" · "+value.ToString("0.##")};
                root.Children.Add(title);
                var control=new Slider{Minimum=min,Maximum=max,Value=value};
                control.ValueChanged+=delegate{title.Text=name+" · "+control.Value.ToString("0.##");};
                root.Children.Add(control);return control;
            };
            var az=slider(WL("Азимут","Azimuth"),0,360,state.heading);
            var tilt=slider(WL("Высота солнца","Elevation"),5,90,state.height);
            var light=slider(WL("Яркость","Intensity"),0,2,state.power);
            var fog=slider(WL("Туман","Fog"),0,1,state.fog);
            preset.SelectionChanged+=delegate{
                var p=ScenePlacement.lightPresets[preset.SelectedIndex];
                az.Value=p.yaw;tilt.Value=p.elevation;light.Value=p.intensity;fog.Value=p.density*12;
            };
            var opacity=slider(WL("Плотность тени","Shadow strength"),0,1,state.strength);
            var shadow=new CheckBox{Content=WL("Тени объектов","Object shadows"),IsChecked=state.shadows};
            var mirror=new CheckBox{Content=WL("Отражения на воде","Water reflections"),IsChecked=state.reflection};
            root.Children.Add(shadow);root.Children.Add(mirror);
            var ok=new Button{Content=WL("Применить и сохранить","Apply and save"),MinHeight=28,Margin=new Thickness(0,4,0,0)};
            root.Children.Add(ok);
            ok.Click+=delegate{save(new WorldSky{time=preset.SelectedIndex,weather=weather.SelectedIndex,
                heading=az.Value,height=tilt.Value,power=light.Value,fog=fog.Value,strength=opacity.Value,shadows=shadow.IsChecked==true,reflection=mirror.IsChecked==true});};
            if(doc.sky==null)doc.sky=state;
            UpdateSky();
        }
    }
}

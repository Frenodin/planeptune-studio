using System;
using System.Collections.Generic;
using System.Globalization;
using System.IO;
using System.Linq;
using System.Threading.Tasks;
using System.Web.Script.Serialization;
using System.Windows;
using System.Windows.Media;
using System.Windows.Media.Media3D;

namespace Svs.ModManager {
    public sealed class WorldPatch {
        public double width=8,depth=6;
        public int seed=41;
        public double[][] points;
        public static bool IsPatch(string key){return key=="tree" || key=="pine" || key=="grass" || key=="rock" || key=="water";}
        public void Validate(WorldObject v){
            if(!IsPatch(v.kind) || !(width>=.1 && width<=256 && depth>=.1 && depth<=256) || seed<0 || points==null ||
               points.Length<1 || points.Length>v.count || v.count>256 || (v.kind=="water" && v.count!=1) ||
               points.Any(p=>p==null || p.Length!=5 || !p.All(x=>Math.Abs(x)<=1000000) || p[4]<.1 || p[4]>3))
                throw new InvalidDataException(EditorText.English?"Check size and count (1–256).":"Проверьте размеры и количество (1–256).");
        }
    }

    internal sealed class WorldNature {
        private readonly Model3DGroup model=new Model3DGroup();
        private readonly Dictionary<uint,MeshGeometry3D> meshes=new Dictionary<uint,MeshGeometry3D>();
        private static readonly Dictionary<string,Model3DGroup> library=new Dictionary<string,Model3DGroup>();
        private void Face(uint color,Point3D a,Point3D b,Point3D c){
            MeshGeometry3D mesh;
            if(!meshes.TryGetValue(color,out mesh)){
                meshes.Add(color,mesh=new MeshGeometry3D());
                var tint=Color.FromArgb((byte)(color>0xffffff?color>>24:255),(byte)(color>>16),(byte)(color>>8),(byte)color);
                var m=new MaterialGroup();
                m.Children.Add(new DiffuseMaterial(new SolidColorBrush(tint)));
                if(tint.A<255)m.Children.Add(new SpecularMaterial(new SolidColorBrush(Color.FromArgb(95,210,245,255)),42));
                model.Children.Add(new GeometryModel3D(mesh,m){BackMaterial=m});
            }
            foreach(var p in new[]{a,b,c}){mesh.TriangleIndices.Add(mesh.Positions.Count);mesh.Positions.Add(p);}
        }
        private void Form(uint color,double x,double y,double z,double rx,double h,double rz,double top,int n){
            Func<int,double,Point3D> ring=(i,t)=>{
                double angle=i*2*Math.PI/n;
                double r=(1-t+t*top)*(1+.09*Math.Sin(angle*3+2*y));
                return new Point3D(x+r*rx*Math.Sin(angle),y+t*h,z+r*rz*Math.Cos(angle));
            };
            for(int i=0;i<n;i++){
                var a=ring(i,0);var b=ring(i+1,0);var c=ring(i+1,1);var d=ring(i,1);
                Face(color,a,b,c);
                if(top>.001){Face(color,c,d,a);Face(color,d,c,new Point3D(x,y+h+.08,z));}
                Face(color,b,a,new Point3D(x,y,z));
            }
        }
        private Model3DGroup Create(string kind){
            if(kind=="water"){
                var a=new Point3D(-.5,0,-.5);var b=new Point3D(-.5,0,.5);var c=new Point3D(.5,0,.5);var d=new Point3D(.5,0,-.5);
                Face(0x9229a8d1,a,b,c);Face(0x9229a8d1,c,d,a);
                for(int i=0;i<32;i++){
                    var t=(i*.618)%1-.5;var u=.37*Math.Sin(i*2.24);
                    Face(0x8cbeedff,new Point3D(u-.055,.003,t),new Point3D(u,.003,t+.009),new Point3D(u+.07,.003,t));
                }
            }else if(kind=="grass"){
                for(int i=0;i<24;i++){
                    double a=i*2.4,x=.26*Math.Cos(a)*i/24,z=.26*Math.Sin(a)*i/24;
                    Face(i%2==0?0x83b749u:0x507f35u,new Point3D(x-.025,-.03,z),new Point3D(x+.025,0,z+.02),
                        new Point3D(x*1.6,.18+.21*(1+Math.Cos(i*1.4))*.5,z*1.6));
                }
            }else if(kind=="rock"){
                Form(0x757983,0,-.18,0,.78,.62,.65,.83,7);
                Form(0x92979a,0,.44,0,.65,.45,.54,.39,7);
            }else{
                Form(0x75462c,0,-.18,0,.22,2.9,.19,.52,8);
                if(kind=="pine"){
                    for(int i=0;i<5;i++)Form(i%2==0?0x266952u:0x39875cu,0,1.05+i*.61,0,1.31-i*.205,1.9,1.31-i*.205,0,11);
                }else{
                    for(int i=0;i<5;i++){
                        double x=i==4?0:.74*Math.Sin(i*1.57),z=i==4?0:.74*Math.Cos(i*1.57),y=1.94+i*.16;
                        Form(0x447f39,x,y,z,.61,.68,.65,1.5,8);
                        Form(i%2==0?0x80b849u:0x62a449u,x,y+.68,z,.92,.79,.98,.46,8);
                    }
                }
            }
            model.Freeze();return model;
        }
        public static Model3DGroup Draw(WorldObject v){
            Model3DGroup shape;
            if(!library.TryGetValue(v.kind,out shape))library[v.kind]=shape=new WorldNature().Create(v.kind);
            var result=new Model3DGroup();
            foreach(var point in v.patch.points){
                var matrix=Matrix3D.Identity;
                double sc=point[4]*v.scale;
                matrix.Scale(v.kind=="water"?new Vector3D(v.patch.width*sc,1,v.patch.depth*sc):new Vector3D(sc,sc,sc));
                matrix.Rotate(new Quaternion(new Vector3D(0,1,0),point[3]));
                matrix.Translate(new Vector3D(point[0],point[1],point[2]));
                var child=new Model3DGroup{Transform=new MatrixTransform3D(matrix)};
                child.Children.Add(shape);result.Children.Add(child);
            }
            result.Freeze();return result;
        }
    }

    internal sealed partial class ModelPreview {
        private async Task PlacePlants(WorldObject v,string map,string key){
            var p=v.patch;
            if(v.kind=="water"){
                p.points=new[]{new[]{0.0,0.0,0.0,v.yaw,1.0}};
                return;
            }
            var values=new[]{v.x,v.y,v.z,v.yaw,p.width,(double)v.count,(double)p.seed};
            string args=StatusScreen.Argument(map)+" "+key+" "+String.Join(" ",values.Select(a=>a.ToString("R",CultureInfo.InvariantCulture)));
            var start=EditorRuntime.Command(python,Path.Combine(Path.GetDirectoryName(script),"world_biome.py"),args);
            p.points=await Task.Run(()=>{
                using(var child=System.Diagnostics.Process.Start(start)){
                    var errors=child.StandardError.ReadToEndAsync();
                    string text=child.StandardOutput.ReadToEnd();
                    child.WaitForExit();
                    if(child.ExitCode!=0)throw new IOException(errors.Result.Trim().Split('\n').Last());
                    return new JavaScriptSerializer().Deserialize<double[][]>(text);
                }
            });
        }
    }
}

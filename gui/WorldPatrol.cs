using System;
using System.IO;
using System.Collections.Generic;
using System.Linq;
using System.Text;
using System.Threading.Tasks;
using System.Web.Script.Serialization;
using System.Windows;
using System.Windows.Controls;
using System.Windows.Media;
using System.Windows.Media.Media3D;

namespace Svs.ModManager {
    // Navigation.cs runs the same pathfinder and traffic decisions in the player and in this isolated preview.
    internal sealed partial class PatrolEngine {
        internal struct Vector3 {
            internal float x,y,z;
            internal Vector3(double a,double b,double c){x=(float)a;y=(float)b;z=(float)c;}
            public static Vector3 operator +(Vector3 a,Vector3 b){return new Vector3(a.x+b.x,a.y+b.y,a.z+b.z);}
            public static Vector3 operator -(Vector3 a,Vector3 b){return new Vector3(a.x-b.x,a.y-b.y,a.z-b.z);}
            public static Vector3 operator *(Vector3 a,float d){return new Vector3(a.x*d,a.y*d,a.z*d);}
            public static Vector3 operator /(Vector3 a,float d){return a*(1/d);}
            internal static float Distance(Vector3 a,Vector3 b){var v=a-b;return (float)Math.Sqrt(v.x*v.x+v.z*v.z+v.y*v.y);}
            internal static Vector3 MoveTowards(Vector3 a,Vector3 b,float amount){return a+(b-a)*(amount/Distance(a,b));}
            internal Point3D Point3(){return new Point3D(x,y,z);}
        }
        internal sealed class Actor {
            internal string Id;
            internal WorldObject Source;
            internal Vector3 Position,Goal,LastGoal,TrafficPosition,PassingDirection,Target;
            internal int Generation,Movement,TrafficFace=-1;
            internal float Pace,Sight,Scale,PassUntil,NextPath;
            internal bool TrafficActive,Hunting,Enemy,Pending,Returning;
            internal readonly Queue<Vector3> Steps=new Queue<Vector3>();
            internal string State;
            internal double Yaw;
            public override string ToString(){return Source.ToString();}
        }
        sealed class BlockState {internal bool activeSelf;}
        sealed class WorldEvent {internal BlockState Block=new BlockState();}
        sealed class Clock {internal float time,deltaTime;}
        readonly Clock Time=new Clock();
        readonly Vector3 offset=new Vector3();
        readonly Dictionary<string,WorldEvent> events=new Dictionary<string,WorldEvent>();
        internal readonly List<Actor> actors=new List<Actor>();
        internal readonly Dictionary<string,Actor> byId=new Dictionary<string,Actor>();
        internal int frame;
        internal double seconds {get{return Time.time;}}
        static void note(string value){}
        static int Read(BinaryReader reader,int lo,int hi){
            int n=reader.ReadInt32();
            if(n<lo || n>hi)throw new InvalidDataException("NavMesh");
            return n;
        }
        static Vector3 Point(BinaryReader reader){return new Vector3(reader.ReadSingle(),reader.ReadSingle(),reader.ReadSingle());}
        static string L(string ru,string en){return EditorText.English?en:ru;}
        internal static PatrolEngine Open(WorldObjects doc,string path,string python,string script){
            var nav=new PatrolEngine();
            foreach(var o in doc.entries){
                if(o.blocksPath)nav.events.Add(o.id,new WorldEvent());
                if(o.kind!="npc" && o.kind!="enemy")continue;
                var a=new Actor{Source=o,Id=o.id,Movement=o.movement,Pace=(float)o.pace,Sight=(float)o.sight,
                    Position=new Vector3(o.x,o.y,o.z),Goal=new Vector3(o.patrolX,o.patrolY,o.patrolZ),
                    Scale=(float)o.scale,Enemy=o.kind=="enemy"};
                nav.actors.Add(a);nav.byId.Add(o.id,a);
            }
            if(nav.actors.Count>512)throw new InvalidDataException(L("На участке больше 512 персонажей.","Over 512 characters in this section."));
            if(!nav.actors.Exists(a=>a.Movement!=0 && a.Source.record>0))return nav;
            var parts=path.Split('|');
            var start=EditorRuntime.Command(python,Path.Combine(Path.GetDirectoryName(script),"world_runtime.py"),
                "--preview-nav "+StatusScreen.Argument(parts[0])+" "+parts[1].Split(':')[0],true);
            var input=new JavaScriptSerializer().Serialize(doc.entries.Where(o=>o.blocksPath)
                .Select(o=>new{o.id,o.kind,o.x,o.y,o.z,o.scale,o.blocksPath}).ToArray());
            using(var child=System.Diagnostics.Process.Start(start)){
                var errors=child.StandardError.ReadToEndAsync();
                child.StandardInput.Write(input);child.StandardInput.Close();
                using(var data=new MemoryStream()){
                    var stream=child.StandardOutput.BaseStream;
                    byte[] bytes=new byte[65536];
                    int length;
                    while((length=stream.Read(bytes,0,bytes.Length))!=0){
                        if(data.Length+length>(64<<20))throw new InvalidDataException("NavMesh · 64 MiB");
                        data.Write(bytes,0,length);
                    }
                    child.WaitForExit();
                    if(child.ExitCode!=0)throw new IOException(errors.Result.Trim().Split('\n').Last());
                    data.Position=0;
                    using(var r=new BinaryReader(data))nav.ReadNavigation(r);
                }
            }
            return nav;
        }
        internal void Reset(){
            frame=0;Time.time=0;maskRevision=-1;navRevision=0;
            foreach(var a in actors){
                a.Steps.Clear();a.TrafficPosition=a.Position;a.Target=a.Position;a.Yaw=a.Source.yaw;
                a.Hunting=a.Returning=a.Pending=a.TrafficActive=false;
                a.NextPath=a.PassUntil=0;a.TrafficFace=-1;
            }
        }
        internal void Step(Point3D player,Func<WorldObject,bool> visible,WorldObjects doc,bool advance){
            if(advance)frame++;
            Time.deltaTime=advance?1f/30:0;Time.time=frame/30f;
            navBudget=advance?3:actors.Count;
            foreach(var v in doc.entries){
                if(!v.blocksPath)continue;
                var block=events[v.id].Block;
                bool active=visible(v);
                if(block.activeSelf!=active){block.activeSelf=active;navRevision++;}
            }
            foreach(var a in actors){
                bool active=a.Source.record>0 && visible(a.Source);
                if(active!=a.TrafficActive){a.Pending=false;a.Steps.Clear();a.TrafficActive=active;}
            }
            var user=new Vector3(player.X,player.Y,player.Z);
            foreach(var a in actors){
                if(!a.TrafficActive){a.State=a.Source.record==0?L("Не назначена модель","Missing model"):L("Отключён событием","Disabled by event");continue;}
                if(a.Movement==0){a.State=L("На месте · движение отключено","Idle · movement disabled");continue;}
                var before=a.TrafficPosition;
                Navigate(a,user);
                a.Target=a.Hunting?user:(a.Returning || a.Movement==2?a.Position:a.Goal);
                if(!a.Pending)a.State=Vector3.Distance(a.TrafficPosition,a.Target)<(a.Hunting?1.56f:.11f)?
                    (a.Hunting?L("Цель рядом","Target in range"):L("Ожидание на позиции","At post")):L("Ожидает расчёта","Waiting to plan");
                else if(a.PassUntil>Time.time)a.State=L("Пропускает соседа","Passing another actor");
                else if(a.Steps.Count==0)a.State=Face(a.TrafficPosition)<0?L("Старт закрыт или вне сетки","Start blocked or off mesh"):
                    Face(a.Target)<0?L("Цель закрыта или вне сетки","Goal blocked or off mesh"):L("Нет пути до цели","No route to goal");
                else if(advance && Vector3.Distance(before,a.TrafficPosition)<.00001f)a.State=L("Проход занят","Waiting for clearance");
                else a.State=a.Hunting?L("Преследует","Pursuing"):a.Returning?L("Возвращается","Returning"):L("Патрулирует","Patrolling");
            }
        }
        void PlaceActor(Actor a,Vector3 pos,Vector3 current){
            var d=current-pos;
            if(d.x*d.x+d.z*d.z>.000001f)a.Yaw=Math.Atan2(d.x,d.z)*180/Math.PI;
            a.TrafficPosition=current;
        }
    }

    internal sealed partial class ModelPreview {
        private PatrolEngine patrol;
        private static Model3D PatrolPath(PatrolEngine.Actor a){
            if(a==null || !a.TrafficActive || a.Movement==0)return null;
            var group=new Model3DGroup();
            Action<MeshGeometry3D,Color> put=(mesh,color)=>{
                var paint=new EmissiveMaterial(new SolidColorBrush(color));
                group.Children.Add(new GeometryModel3D(mesh,paint){BackMaterial=paint});
            };
            var line=new MeshGeometry3D();
            var pos=a.TrafficPosition.Point3()+new Vector3D(0,.085,0);
            foreach(var p in a.Steps){
                var end=p.Point3()+new Vector3D(0,.085,0);
                var d=end-pos;
                var w=new Vector3D(-d.Z,0,d.X);
                if(w.Length>.001){
                    w.Normalize();w*=.046;
                    int i=line.Positions.Count;
                    line.Positions.Add(pos+w);line.Positions.Add(pos-w);line.Positions.Add(end+w);line.Positions.Add(end-w);
                    foreach(var j in new[]{0,1,2,1,3,2})line.TriangleIndices.Add(i+j);
                }
                pos=end;
            }
            if(line.Positions.Count!=0)put(line,Colors.Gold);
            var target=new MeshGeometry3D();
            var goal=a.Target.Point3()+new Vector3D(0,.11,0);
            target.Positions.Add(goal);target.Positions.Add(goal+new Vector3D(0,.56,0));
            for(int i=0;i<4;i++){
                double angle=i*Math.PI/2;
                target.Positions.Add(goal+new Vector3D(Math.Cos(angle)*.18,.27,Math.Sin(angle)*.18));
                foreach(var k in new[]{0,1})foreach(var j in new[]{k,2+i,2+(i+1)%4})target.TriangleIndices.Add(j);
            }
            put(target,a.Steps.Count==0 && a.Pending && a.PassUntil<=0?Colors.Crimson:Colors.DeepSkyBlue);
            group.Freeze();return group;
        }
    }
}

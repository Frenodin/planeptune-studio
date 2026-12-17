using System;
using System.IO;
using System.Collections.Generic;
#if STUDIO_PREVIEW
namespace Svs.ModManager {
internal sealed partial class PatrolEngine {
#else
using UnityEngine;
namespace Planeptune.Worlds {
public sealed partial class StudioWorld {
    static readonly Navigator navigation=new Navigator();
    static int navRevision {get{return navigation.navRevision;}set{navigation.navRevision=value;}}
    static int navBudget {get{return navigation.navBudget;}set{navigation.navBudget=value;}}
    static void StopNavigation(){navigation.StopNavigation();}
    static void StartNavigation(){
        if(!actors.Exists(a=>a.Movement!=0))return;
        using(var r=new BinaryReader(File.OpenRead(Path.Combine(Path.GetDirectoryName(path)!,"nav.bin"))))
            navigation.ReadNavigation(r);
    }
    static void Navigate(Actor a,Vector3 player){navigation.Navigate(a,player);}
    sealed class Navigator {
#endif
    struct Edge {internal readonly int Face;internal readonly Vector3 Via;internal Edge(int face,Vector3 via){Face=face;Via=via;}}
    internal Vector3[] corners=Array.Empty<Vector3>(),centers=Array.Empty<Vector3>();
    List<Edge>[] neighbors=Array.Empty<List<Edge>>();
    readonly Dictionary<WorldEvent,int[]> blocks=new Dictionary<WorldEvent,int[]>();
    bool[] blocked=Array.Empty<bool>();
    internal float[] weights=Array.Empty<float>();
    internal int navRevision,maskRevision=-1,navBudget;
    internal void StopNavigation(){
        corners=centers=Array.Empty<Vector3>();neighbors=Array.Empty<List<Edge>>();
        blocks.Clear();blocked=Array.Empty<bool>();maskRevision=-1;navRevision=0;
        weights=Array.Empty<float>();
    }
    Vector3 Mid(Vector3 a,Vector3 b,Vector3 c,Vector3 d){
        bool useX=Math.Abs(a.x-b.x)>Math.Abs(a.z-b.z);
        float x=useX?a.x:a.z,y=useX?b.x:b.z,u=useX?c.x:c.z,v=useX?d.x:d.z;
        float lo=Math.Max(Math.Min(x,y),Math.Min(u,v)),hi=Math.Min(Math.Max(x,y),Math.Max(u,v));
        if(hi<=lo || Math.Abs(y-x)<1e-8 || Math.Abs(v-u)<1e-8)throw new InvalidDataException("Navigation edge");
        float s=.5f*(lo+hi);
        return (a+(b-a)*((s-x)/(y-x))+c+(d-c)*((s-u)/(v-u)))*.5f;
    }
    internal void ReadNavigation(BinaryReader r){
        int version=Read(r,1,2);
        if(r.BaseStream.Length>64<<20)throw new InvalidDataException("Navigation");
        int count=Read(r,1,500000),links=Read(r,0,2000000),obstacles=Read(r,0,4096);
        corners=new Vector3[count*3];centers=new Vector3[count];neighbors=new List<Edge>[count];blocked=new bool[count];
        for(int i=0;i<corners.Length;i++)corners[i]=offset+Point(r);
        for(int i=0;i<count;i++)centers[i]=(corners[3*i]+corners[3*i+1]+corners[3*i+2])/3;
        for(int i=0;i<links;i++){
            int u=Read(r,0,count-1),v=Read(r,0,count-1),a=Read(r,0,2),b=Read(r,0,2);
            var mid=Mid(corners[u*3+a],corners[u*3+(a+1)%3],corners[v*3+b],corners[v*3+(b+1)%3]);
            if(neighbors[u]==null)neighbors[u]=new List<Edge>();
            if(neighbors[v]==null)neighbors[v]=new List<Edge>();
            neighbors[u].Add(new Edge(v,mid));neighbors[v].Add(new Edge(u,mid));
        }
        weights=new float[count];
        for(int i=0;i<count;i++){
            float cost=version==1?1:r.ReadSingle();
            if(!(cost==0 || cost>=1 && cost<=100))throw new InvalidDataException("Navigation cost");
            weights[i]=cost;
        }
        for(int i=0;i<obstacles;i++){
            string key=System.Text.Encoding.ASCII.GetString(r.ReadBytes(32));
            var indices=new int[Read(r,0,count)];
            for(int j=0;j<indices.Length;j++)indices[j]=Read(r,0,count-1);
            blocks.Add(events[key],indices);
        }
        if(r.BaseStream.Position!=r.BaseStream.Length)throw new InvalidDataException("Navigation size");
        note("world.nav|faces="+count+"|edges="+links+"|blocks="+obstacles);
    }
    internal int Face(Vector3 p,int only=-1){
        int best=-1;float min=1;
        for(int i=only<0?0:only;i<(only<0?centers.Length:only+1);i++){
            if(blocked[i])continue;
            var a=corners[3*i];var b=corners[3*i+1];var c=corners[3*i+2];
            if(p.x<a.x-.001f && p.x<b.x-.001f && p.x<c.x-.001f || p.x>a.x+.001f && p.x>b.x+.001f && p.x>c.x+.001f)continue;
            float ux=b.x-a.x,uz=b.z-a.z,vx=c.x-a.x,vz=c.z-a.z,det=ux*vz-uz*vx;
            if(Math.Abs(det)<1e-9)continue;
            float u=((p.x-a.x)*vz-(p.z-a.z)*vx)/det,v=(ux*(p.z-a.z)-uz*(p.x-a.x))/det;
            if(u<-.0001f || v<-.0001f || u+v>1.0001f)continue;
            float dist=Math.Abs(a.y+u*(b.y-a.y)+v*(c.y-a.y)-p.y);
            if(dist<min){min=dist;best=i;if(dist<.0005f)break;}
        }
        return best;
    }
    struct Visit {
        internal float g; internal int prev; internal Vector3 via;
        internal Visit(float cost,int face,Vector3 p){g=cost;prev=face;via=p;}
    }
    struct Candidate : IComparable<Candidate> {
        internal int face; float cost;
        internal Candidate(float g,int i){face=i;cost=g;}
        public int CompareTo(Candidate b){int n=cost.CompareTo(b.cost);return n==0?face.CompareTo(b.face):n;}
    }
    bool PlanPath(Actor a,Vector3 pos,Vector3 target){
        a.Steps.Clear();
        int start=Face(pos),goal=Face(target);
        if(start<0 || goal<0)return false;
        var path=new Dictionary<int,Visit>();
        var candidates=new SortedSet<Candidate>();
        path[start]=new Visit(0,-1,pos);
        candidates.Add(new Candidate(0,start));
        var seen=new HashSet<int>();
        while(candidates.Count!=0){
            var next=candidates.Min;candidates.Remove(next);
            int i=next.face;
            if(!seen.Add(i))continue;
            if(i==goal){
                var back=new Stack<Vector3>();
                for(int j=goal;j!=start;j=path[j].prev)back.Push(path[j].via);
                while(back.Count>0)a.Steps.Enqueue(back.Pop());
                a.Steps.Enqueue(target);return true;
            }
            if(neighbors[i]==null)continue;
            foreach(var e in neighbors[i]){
                int j=e.Face;
                if(blocked[j] || seen.Contains(j))continue;
                float g=path[i].g+Vector3.Distance(centers[i],centers[j])*(weights[i]+weights[j])*.5f;
                Visit prev;
                if(path.TryGetValue(j,out prev) && prev.g<=g)continue;
                path[j]=new Visit(g,i,e.Via);
                candidates.Add(new Candidate(g+Vector3.Distance(centers[j],centers[goal]),j));
            }
        }
        return false;
    }
    float DotXZ(Vector3 a,Vector3 b){return a.x*b.x+a.z*b.z;}
    float Separation(Actor a,Actor b){return .32f*(Math.Max(.6f,Math.Min(2,a.Scale))+Math.Max(.6f,Math.Min(2,b.Scale)));}

    // Test the swept step, not just its end. Also allow initially overlapping actors to separate.
    bool ClearStep(Actor a,Vector3 from,Vector3 to){
        var move=to-from;
        float den=Math.Max(.0000001f,DotXZ(move,move));
        foreach(var b in actors){
            if(a==b || !b.TrafficActive)continue;
            var delta=b.TrafficPosition-from;
            if(Math.Abs(delta.y)>1 || Math.Abs(delta.x)>3 || Math.Abs(delta.z)>3)continue;
            float along=DotXZ(delta,move);
            if(along<=0)continue;
            var closest=delta-move*Math.Min(1,along/den);
            float limit=Separation(a,b);
            if(DotXZ(closest,closest)<limit*limit)return false;
        }
        return true;
    }

    bool PassingStep(Actor a,Vector3 from,Vector3 next,out Vector3 step){
        step=from;
        int i=a.TrafficFace;
        if(i<0 || i>=centers.Length || Face(from,i)<0)i=Face(from);
        if(i<0)return false;
        int dest=Face(next,i);
        if(dest<0 && neighbors[i]!=null)
            foreach(var e in neighbors[i])if(Face(next,e.Face)>=0){dest=e.Face;break;}
        if(dest<0 || !ClearStep(a,from,next))return false;
        var p=corners[3*dest];var u=corners[3*dest+1]-p;var v=corners[3*dest+2]-p;
        var d=next-p;
        next.y=p.y+((d.x*v.z-d.z*v.x)*u.y+(u.x*d.z-u.z*d.x)*v.y)/(u.x*v.z-u.z*v.x);
        if(Math.Abs(next.y-from.y)>.45f)return false;
        a.TrafficFace=dest;step=next;return true;
    }

    bool AvoidTraffic(Actor a,Vector3 pos,Vector3 goal,float walk,out Vector3 next){
        next=pos;
        if(walk<=0)return false;
        bool passing=a.PassUntil>Time.time;
        Vector3 heading=passing?a.PassingDirection:goal-pos;
        float length=(float)Math.Sqrt(DotXZ(heading,heading));
        if(length<.0001f)return false;
        heading=heading*(1/length);
        var right=new Vector3(heading.z,0,-heading.x);
        float nearest=3,clearance=0;
        foreach(var b in actors){
            if(a==b || !b.TrafficActive)continue;
            var d=b.TrafficPosition-pos;
            if(Math.Abs(d.y)>1 || Math.Abs(d.x)>4 || Math.Abs(d.z)>4)continue;
            float ahead=DotXZ(heading,d),side=DotXZ(right,d),r=Separation(a,b);
            if(ahead<=0 || ahead>=nearest || ahead>r+1.25f || Math.Abs(side)>r+.12f)continue;
            if(!passing && length+.01f<ahead-r)continue;
            nearest=ahead;clearance=r;
        }
        if(clearance==0 && !passing)return false;
        if(!passing){
            a.PassingDirection=heading;
            a.PassUntil=Time.time+(nearest+clearance+.5f)/a.Pace;
            a.TrafficFace=-1;
        }
        float stride=Math.Min(walk,.24f);
        var candidate=clearance==0?heading:heading*.6f+right*.8f;
        if(PassingStep(a,pos,pos+candidate*stride,out next))return true;
        if(clearance!=0 && (PassingStep(a,pos,pos+right*stride,out next) ||
            PassingStep(a,pos,pos+(heading*.6f-right*.8f)*stride,out next)))return true;
        a.PassUntil=0;
        return false;
    }

    internal void Navigate(Actor a,Vector3 player){
        var pos=a.TrafficPosition;
        if(maskRevision!=navRevision){
            for(int i=0;i<blocked.Length;i++)blocked[i]=weights[i]==0;
            foreach(var pair in blocks)if(pair.Key.Block!=null && pair.Key.Block.activeSelf)
                foreach(int i in pair.Value)blocked[i]=true;
            maskRevision=navRevision;
        }
        bool track=a.Movement>=2 && Vector3.Distance(pos,player)<a.Sight*(a.Hunting?1.25f:1) &&
            Vector3.Distance(a.Position,player)<a.Sight*2;
        if(a.Hunting!=track){
            a.Hunting=track;a.Pending=false;
            note("world.nav.track|id="+a.Id+"|on="+track);
        }
        if(!track && a.Movement!=2 && Vector3.Distance(pos,a.Returning?a.Position:a.Goal)<.28f){
            a.Returning=!a.Returning;a.Pending=false;
            note("world.nav.arrive|id="+a.Id+"|at="+pos+"|return="+a.Returning);
        }
        var target=track?player:(a.Returning || a.Movement==2?a.Position:a.Goal);
        if(Vector3.Distance(pos,target)<(track?(a.Enemy?1:1.55f):.1f)){a.Pending=false;a.PassUntil=0;a.Steps.Clear();return;}
        if(!a.Pending || a.Generation!=navRevision)a.PassUntil=0;
        float walk=Math.Min(Time.deltaTime,.08f)*a.Pace;
        Vector3 passing;
        if(a.PassUntil>Time.time && AvoidTraffic(a,pos,target,walk,out passing)){
            PlaceActor(a,pos,passing);return;
        }
        if(a.PassUntil!=0 || a.Steps.Count==0 && a.Pending && a.NextPath==0){
            a.Pending=false;a.PassUntil=0;
        }
        if(!a.Pending || a.Generation!=navRevision || (a.NextPath<=Time.time && (a.Steps.Count==0 || Vector3.Distance(target,a.LastGoal)>.35f))){
            if(navBudget<=0)return;
            navBudget--;a.Generation=navRevision;a.Pending=true;a.LastGoal=target;
            a.NextPath=Time.time+(PlanPath(a,pos,target)?.35f:1);
        }
        var current=pos;
        while(a.Steps.Count>0 && walk>0){
            var goal=a.Steps.Peek();
            float d=Vector3.Distance(current,goal);
            var next=d<=walk?goal:Vector3.MoveTowards(current,goal,walk);
            Vector3 side;
            if(AvoidTraffic(a,current,goal,walk,out side)){
                current=side;a.Steps.Clear();a.NextPath=0;break;
            }
            if(!ClearStep(a,current,next))break;
            current=next;
            if(d<=walk){walk-=d;a.Steps.Dequeue();}
            else break;
        }
        PlaceActor(a,pos,current);
    }
#if !STUDIO_PREVIEW
    void PlaceActor(Actor a,Vector3 pos,Vector3 current){
        if(a.Body==null)return;
        a.TrafficPosition=current;
        var dir=current-pos;dir.y=0;
        if(dir.sqrMagnitude>.000001f)a.Body.transform.rotation=Quaternion.RotateTowards(a.Body.transform.rotation,Quaternion.LookRotation(dir),Time.deltaTime*450);
        a.Body.transform.position=current;
    }
    }
#endif
}
}

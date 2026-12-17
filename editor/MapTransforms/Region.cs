using System;
using System.Collections.Generic;

namespace Planeptune.Maps
{
    // Shared by the WPF preview, project reader and Unity runtime.
    public sealed class Region {
        public string id {get;set;}
        public string name {get;set;}
        public string[] layout {get;set;}
        public double[] gate {get;set;}
        public double[] center {get;set;}
        public double cell {get;set;}
        public double height {get;set;}
        public bool interior {get;set;}
        public Region(){
            id="";name="";layout=new string[0];gate=new double[0];center=new double[0];
        }
        public string Key(){return id;}
        public static bool Point(double[] p){
            return p!=null && p.Length==3 && Array.TrueForAll(p,v=>Math.Abs(v)<=200000);
        }
        public bool Inside(double[] p,double margin){
            return Math.Abs(center[0]-p[0])<layout[0].Length*cell*.5+margin &&
                Math.Abs(center[2]-p[2])<layout.Length*cell*.5+margin &&
                center[1]-.3-margin<p[1] && p[1]<center[1]+height+margin;
        }
        public bool Compatible(Region other){
            if(Inside(other.gate,2) || other.Inside(gate,2) ||
               (Math.Abs(gate[0]-other.gate[0])<2 && Math.Abs(gate[1]-other.gate[1])<2 && Math.Abs(gate[2]-other.gate[2])<2))return false;
            return Math.Abs(center[0]-other.center[0])>=(layout[0].Length*cell+other.layout[0].Length*other.cell)*.5+1 ||
                Math.Abs(center[2]-other.center[2])>=(layout.Length*cell+other.layout.Length*other.cell)*.5+1 ||
                center[1]>other.center[1]+other.height+1 || other.center[1]>center[1]+height+1;
        }
        public bool Valid(){
            Guid guid;
            if(!Guid.TryParseExact(id,"N",out guid) || String.IsNullOrWhiteSpace(name) || name.Length>64 ||
               !Point(center) || !Point(gate) || !(cell>=2 && cell<=8 && height>=3 && height<=15) ||
               layout==null || layout.Length<3 || layout.Length>32 || layout[0]==null || layout[0].Length<3 || layout[0].Length>32)return false;
            int w=layout[0].Length,h=layout.Length,start=-1,exit=-1;
            for(int y=0;y<h;y++){
                var line=layout[y];if(line==null || line.Length!=w)return false;
                for(int x=0;x<w;x++){
                    char ch=line[x];
                    if(".#SE".IndexOf(ch)<0)return false;
                    if(ch=='S'){if(start>=0)return false;start=y*w+x;}
                    if(ch=='E'){if(exit>=0)return false;exit=y*w+x;}
                }
            }
            if(start<0 || exit<0 || Inside(gate,2))return false;
            var queue=new Queue<int>();var seen=new HashSet<int>();
            queue.Enqueue(start);seen.Add(start);
            while(queue.Count>0){
                int n=queue.Dequeue();
                if(n==exit)return true;
                foreach(int m in new[]{n-w,n+w,n-1,n+1})
                    if(m>=0 && m<w*h && Math.Abs(m%w-n%w)<=1 && layout[m/w][m%w]!='#' && seen.Add(m))queue.Enqueue(m);
            }
            return false;
        }
        public double[] Position(char what){
            for(int y=0;y<layout.Length;y++){
                int x=layout[y].IndexOf(what);
                if(x>=0)return new[]{center[0]+(x-(layout[y].Length-1)*.5)*cell,center[1],center[2]+((layout.Length-1)*.5-y)*cell};
            }
            throw new FormatException(name);
        }
        public sealed class Part {
            public double x,y,z,w,h,d;
            public int color;
            public bool solid;
        }
        private Part Box(double x,double y,double z,double w,double h,double d,int color){
            return new Part{x=x+center[0],y=y+center[1],z=z+center[2],w=w,h=h,d=d,color=color,solid=true};
        }
        public IEnumerable<Part> Blocks(bool roof){
            int w=layout[0].Length,h=layout.Length;
            double width=w*cell,depth=h*cell;
            yield return Box(0,-.15,0,width,.3,depth,interior?0x9E8A76:0x598867);
            if(interior && roof)yield return Box(0,height+.1,0,width,.2,depth,0xCCD2DE);
            double rim=interior?height:1.2;
            foreach(int k in new[]{-1,1}){
                yield return Box(k*width*.5,rim*.5,0,.2,rim,depth,0x667B9D);
                yield return Box(0,rim*.5,k*depth*.5,width,rim,.2,0x667B9D);
            }
            for(int y=0;y<h;y++){
                for(int x=0;x<w;){
                    if(layout[y][x]!='#'){x++;continue;}
                    int first=x++;
                    while(x<w && layout[y][x]=='#')x++;
                    yield return Box((first+x-w)*cell*.5,height*.5,((h-1)*.5-y)*cell,(x-first)*cell,height,cell,0xADBFD7);
                }
            }
            var spawn=Position('S');
            foreach(var pos in new[]{gate,Position('E'),spawn}){
                yield return new Part{x=pos[0],y=pos[1]+.045,z=pos[2],w=1.6,h=.09,d=1.6,
                    color=pos==gate?0x20D9F9:pos==spawn?0x4FFAA8:0xFFA542};
            }
        }
    }
}

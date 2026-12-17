using System;
using System.Collections.Generic;

namespace Planeptune.Looks {
    // Shared by WPF and Unity. Key columns are percent, lift cm, yaw deg,
    // radius cm, effect altitude cm and effect rotation deg.
    internal sealed class Transition {
        public int ms,count;
        public string shape="",color="";
        public int[][] keys=new int[0][];
        internal static readonly int[] Min={1,0,-180,40,0,-720};
        internal static readonly int[] Max={99,65,180,180,230,720};
        internal bool Valid(){
            if(ms<400 || ms>3000 || count<4 || count>24 || color.Length!=6 ||
                (shape!="halo" && shape!="petals" && shape!="nova" && shape!="none") ||
                keys.Length<1 || keys.Length>12)return false;
            foreach(char c in color)if("0123456789ABCDEFabcdef".IndexOf(c)<0)return false;
            int last=0;
            foreach(var k in keys){
                if(k.Length!=6 || k[0]<=last)return false;
                for(int i=0;i<6;i++)if(k[i]<Min[i] || k[i]>Max[i])return false;
                last=k[0];
            }
            return true;
        }
        internal struct Pose {
            internal float lift,yaw,radius,height,spin,opacity;
        }
        internal Pose Sample(double progress){
            double t=Math.Max(0,Math.Min(1,progress))*100;
            int i=0;
            while(i<keys.Length && keys[i][0]<t)i++;
            var a=keys[Math.Max(0,i-1)];
            var b=keys[Math.Min(i,keys.Length-1)];
            double from=i==0?0:a[0],to=i==keys.Length?100:b[0];
            double u=(t-from)/(to-from);
            u=u*u*(3-2*u);
            double p=i==0?0:1-u,q=i==keys.Length?0:u;
            return new Pose{
                lift=(float)((p*a[1]+q*b[1])*.01),yaw=(float)(p*a[2]+q*b[2]),
                radius=(float)(((1-u)*a[3]+u*b[3])*.01),height=(float)(((1-u)*a[4]+u*b[4])*.01),
                spin=(float)((1-u)*a[5]+u*b[5]),opacity=(float)Math.Min(1,Math.Min(t,100-t)/15)};
        }
        internal sealed class Surface {
            internal readonly List<float> xyz=new List<float>();
            internal readonly List<int> triangles=new List<int>();
            void Point(double angle,double r,double y){
                xyz.Add((float)(Math.Sin(angle)*r));xyz.Add((float)y);xyz.Add((float)(Math.Cos(angle)*r));
            }
            void Quad(){
                int i=xyz.Count/3-4;
                triangles.AddRange(new[]{i,i+1,i+2,i,i+2,i+3});
            }
            void Band(double angle,double end,double r,double width,double y){
                Point(angle,r,y);Point(angle,r+width,y);Point(end,r+width,y);Point(end,r,y);Quad();
            }
            internal Surface(Transition t){
                if(t.shape=="none")return;
                double step=2*Math.PI/t.count;
                for(int i=0;i<t.count;i++){
                    double a=i*step;
                    if(t.shape=="halo"){
                        for(int j=0;j<8;j++){
                            double x=a+j*step/8;
                            Band(x,x+step/8,.94,.014,0);
                            if(j>0 && j<7)Band(x,x+step/8,1,.038,.03);
                        }
                        Point(a,1,.16);Point(a+.045,1,.04);Point(a,1,-.08);Point(a-.045,1,.04);Quad();
                    }else if(t.shape=="nova"){
                        double h=i%2==0?.33:.20;
                        Point(a,1,h);Point(a+.038,1,0);Point(a,1,-h);Point(a-.038,1,0);Quad();
                        Point(a-.13,1,0);Point(a,1,.037);Point(a+.13,1,0);Point(a,1,-.037);Quad();
                    }else{
                        for(int j=0;j<10;j++){
                            double x=j*.1,z=(j+1)*.1;
                            double u=a+x*step*.75,v=a+z*step*.75;
                            double r=.8+.36*x,s=.8+.36*z;
                            Point(u,r,-.3+.6*x);Point(u+Math.Sin(x*Math.PI)*step*.35,r,-.3+.6*x);
                            Point(v+Math.Sin(z*Math.PI)*step*.35,s,-.3+.6*z);Point(v,s,-.3+.6*z);Quad();
                        }
                    }
                }
            }
        }
    }
}

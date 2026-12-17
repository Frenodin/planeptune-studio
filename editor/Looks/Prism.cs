// An original, rigid fitting kit shared by the WPF viewer and the Unity plugin.
// Coordinates in metres, Unity space. Mirroring is baked into the triangles.
using System;
using System.Collections.Generic;

namespace Planeptune.Looks {
    internal sealed class Prism {
        internal readonly List<float> xyz=new List<float>();
        internal readonly List<uint> colors=new List<uint>();
        internal readonly List<int> indices=new List<int>();
        const uint Edge=0x291e57ff, Ice=0xe6f8ffff, Steel=0x59569aff,
            Mint=0x26e6eaff, Violet=0xa082ffff, Glass=0x51defa86, Lilac=0x9671ffac;
        readonly int sign;
        internal static bool Luminous(uint finish,string mask){
            return (finish==Mint && (mask=="lines" || mask=="both"))
                || ((finish==Glass || finish==Lilac) && (mask=="energy" || mask=="both"));
        }
        int Point(double x,double y,double z,uint color){
            xyz.Add((float)(x*sign));xyz.Add((float)y);xyz.Add((float)z);colors.Add(color);
            return colors.Count-1;
        }
        void Tri(int a,int b,int c){
            indices.Add(a);indices.Add(sign>0?b:c);indices.Add(sign>0?c:b);
        }
        // A shallow convex plate with a raised centre and a darker bevel.
        void Plate(uint finish,double z,double depth,params double[] xy){
            int n=xy.Length/2;
            double x=0,y=0;
            for(int i=0;i<n;i++){x+=xy[i*2]/n;y+=xy[2*i+1]/n;}
            int f=Point(x,y,z+depth,finish),b=Point(x,y,z-depth,finish);
            for(int i=0;i<n;i++){
                double u=xy[2*i],v=xy[2*i+1];
                Point(u,v,z,finish==Glass || finish==Lilac?finish:Steel);
                Point(x+(u-x)*.87,y+(v-y)*.87,z+depth*.68,finish);
            }
            for(int i=0;i<n;i++){
                int a=b+1+i*2,c=b+1+((i+1)%n)*2;
                Tri(f,a+1,c+1);Tri(a,a+1,c+1);Tri(a,c+1,c);Tri(b,c,a);
            }
        }
        void Cuff(uint finish,double x,double length,double radius){
            int first=colors.Count;
            for(int i=0;i<10;i++){
                double angle=i*Math.PI/5, y=Math.Cos(angle)*radius,z=Math.Sin(angle)*radius;
                Point(x,y,z,finish);Point(x+length,y*.9,z*.9,finish);
            }
            for(int i=0;i<10;i++){
                int a=first+i*2,b=first+(i+1)%10*2;
                Tri(a,b,b+1);Tri(a,b+1,a+1);
            }
        }
        void Wing(){
            Plate(Edge,0,.052,-.026,.08,.04,.16,.29,.26,.23,.025,.02,-.16,-.037,-.085);
            Plate(Ice,.02,.055,.005,.105,.17,.22,.52,.33,.31,.16,.064,-.015);
            Plate(Mint,.068,.011,.04,.087,.24,.207,.19,.139,.064,.033);
            Plate(Steel,-.01,.035,.01,-.079,.33,.102,.49,.11,.14,-.113,.04,-.172);
            Plate(Ice,.012,.024,.027,-.109,.117,-.092,.33,-.265,.23,-.242);
            Plate(Edge,-.015,.018,.194,.22,.714,.535,.566,.328,.315,.178);
            Plate(Mint,.01,.012,.4,.35,.739,.56,.58,.406);
            Plate(Glass,-.02,.007,.199,.175,.589,.388,.716,.415,.521,.183,.265,.099);
            Plate(Lilac,-.028,.006,.194,.081,.575,.211,.456,.063,.17,-.036);
            Plate(Glass,-.024,.006,.126,-.08,.378,.037,.58,-.074,.34,-.109);
            Plate(Lilac,-.02,.006,.149,-.111,.29,-.097,.448,-.337,.327,-.276);
            // Rear-facing inlays follow the two opaque spars, clear of the glass.
            Plate(Mint,-.054,.003,.035,.075,.175,.184,.259,.212,.118,.113);
            Plate(Mint,-.036,.002,.249,.235,.619,.461,.551,.391,.323,.245);
            Plate(Mint,-.051,.002,.055,-.074,.304,.062,.399,.087,.162,-.042);
        }
        internal Prism(string slot,int side){
            sign=side<0?-1:1;
            switch(slot){
            case "body":
                Plate(Edge,.091,.029,-.186,.104,-.098,.166,.098,.166,.186,.104,0,-.091);
                Plate(Ice,.124,.022,-.18,.108,-.084,.148,0,.079,-.034,.018);
                Plate(Ice,.124,.022,.18,.108,.084,.148,0,.079,.034,.018);
                Plate(Steel,.105,.042,-.067,.073,0,.132,.067,.073,0,-.05);
                Plate(Mint,.144,.012,0,.103,.028,.065,0,.014,-.028,.065);
                break;
            case "LOC_T01":
                for(int s=-1;s<=1;s+=2){
                    Plate(Edge,.028,.032,.066*s,-.073,.143*s,.03,.203*s,.174,.107*s,.102);
                    Plate(Ice,.039,.037,.091*s,-.035,.199*s,.134,.117*s,.07);
                    Plate(Mint,.07,.009,.104*s,.003,.151*s,.076,.114*s,.045);
                    Plate(Violet,.007,.02,.12*s,.013,.234*s,.078,.164*s,-.023);
                }
                break;
            case "LOC_T02":case "LOC_T03":
                Plate(Edge,0,.107,-.048,-.034,-.01,.058,.107,.116,.196,.03,.141,-.07);
                Plate(Ice,.032,.097,-.039,.02,.106,.112,.187,.041,.087,-.015);
                Plate(Mint,.118,.008,.01,.02,.081,.062,.123,.039,.071,.02);
                break;
            case "LOC_T04":case "LOC_T05":
                Plate(Edge,-.02,.111,-.037,.04,.024,.067,.133,.003,.193,-.247,.085,-.205,-.015,-.084);
                Plate(Ice,.036,.08,.004,.046,.09,.007,.16,-.185,.045,-.126);
                Plate(Mint,.1,.018,.039,.009,.069,-.01,.1,-.101,.063,-.061);
                Plate(Violet,-.103,.04,.016,.02,.15,-.023,.318,-.188,.169,-.169);
                break;
            case "LOC_T06":case "LOC_T07":
                Plate(Edge,.02,.142,-.057,-.073,-.047,.07,.078,.15,.067,-.079,.01,-.096);
                Plate(Ice,.097,.097,-.055,-.052,-.034,.067,.033,.081,.058,-.048,.01,-.092);
                Plate(Mint,.179,.018,-.029,-.032,0,.03,.026,-.032,0,-.055);
                Plate(Violet,-.038,.053,.027,.035,.106,.164,.065,-.03);
                break;
            case "LOC_T08":case "LOC_T09":Wing();break;
            case "gloveR":case "gloveL":
                Cuff(Edge,-.087,.116,.055);Cuff(Ice,-.078,.063,.059);Cuff(Mint,-.011,.013,.052);
                Plate(Violet,.026,.032,-.078,.033,-.006,.054,.084,.016,.019,-.026,-.059,-.025);
                break;
            default:throw new ArgumentException(slot);
            }
        }
    }
}

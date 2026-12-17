using System;
using System.Collections.Generic;
using System.Globalization;
using System.Windows;
using System.Windows.Media;
using System.Windows.Media.Media3D;

namespace Svs.ModManager
{
    // Project the world axes into a constant-size overlay. Drawing and picking use
    // the same segments, including the tilted parts of the rotation rings.
    internal sealed class SceneGizmo : FrameworkElement
    {
        private static readonly Brush[] paint={
            Brushes.White, new SolidColorBrush(Color.FromRgb(255,73,95)),
            new SolidColorBrush(Color.FromRgb(60,225,129)),new SolidColorBrush(Color.FromRgb(62,157,255))};
        private static readonly Brush ink=new SolidColorBrush(Color.FromArgb(229,24,27,60));
        private static readonly Typeface font=new Typeface(new FontFamily("Segoe UI"),FontStyles.Normal,FontWeights.Bold,FontStretches.Normal);
        internal static readonly Vector3D[] World={new Vector3D(),new Vector3D(1,0,0),new Vector3D(0,1,0),new Vector3D(0,0,-1)};
        private sealed class Edge {
            public Point A,B;
            public int Axis;
            public Edge(Point a,Point b,int axis){A=a;B=b;Axis=axis;}
        }
        private readonly List<Edge> edges=new List<Edge>();
        private readonly Point[] handles=new Point[4];
        private readonly Vector[] directions=new Vector[4];
        private readonly List<Point> extras=new List<Point>();
        private int mode,hot=-1;
        private bool visible;
        private double pixels;
        private Vector3D right,up,forward;
        internal Point Origin {get;private set;}
        internal bool Snapped;
        internal readonly List<Point> SnapCandidates=new List<Point>(3);
        internal double Units {get;private set;}
        internal Point Handle(int axis){return handles[axis];}
        internal void Highlight(int axis){if(hot!=axis){hot=axis;InvalidateVisual();}}
        internal void Hide(){visible=false;edges.Clear();InvalidateVisual();}
        internal void Place(int tool,Point3D anchor,PerspectiveCamera camera,Size size,IEnumerable<Point3D> others,double angle,double tilt,double roll) {
            Hide();mode=tool;Snapped=false;
            if(mode==0 || size.Width<30 || size.Height<30)return;
            forward=camera.LookDirection;forward.Normalize();
            right=Vector3D.CrossProduct(forward,new Vector3D(0,1,0));right.Normalize();
            up=Vector3D.CrossProduct(right,forward);
            pixels=size.Width*.5/Math.Tan(camera.FieldOfView*Math.PI/360);
            var ray=anchor-camera.Position;
            double z=Vector3D.DotProduct(ray,forward);
            if(z<camera.NearPlaneDistance)return;
            Units=z/pixels;
            var middle=new Point(size.Width*.5,size.Height*.5);
            Origin=middle+Project(ray)/Units;handles[0]=Origin;
            visible=true;extras.Clear();
            foreach(var p in others) {
                var v=p-camera.Position;double depth=Vector3D.DotProduct(v,forward);
                if(depth>0)extras.Add(middle+Project(v)*(pixels/depth));
            }
            double radius=Math.Min(94,Math.Min(size.Width,size.Height)*.19);
            var axes=(Vector3D[])World.Clone();
            var rot=Matrix3D.Identity;
            rot.Rotate(new Quaternion(World[2],-angle));
            axes[1]=rot.Transform(World[1]);
            rot.RotatePrepend(new Quaternion(World[1],-tilt));
            axes[3]=rot.Transform(World[3]);
            if(mode==3) {
                rot.RotatePrepend(new Quaternion(World[3],-roll));
                for(int i=1;i<=3;i++)axes[i]=rot.Transform(World[i]);
            }
            for(int i=1;i<=3;i++) {
                if(mode==2) {
                    var normal=axes[i];
                    var a=Vector3D.CrossProduct(normal,forward);
                    if(a.LengthSquared<.0001)a=right;
                    a.Normalize();var b=Vector3D.CrossProduct(normal,a);
                    double r=radius*(.86+.09*i);
                    var last=Origin+Project(a)*r;
                    for(int j=1;j<=96;j++) {
                        double t=j*Math.PI/48;
                        var next=Origin+Project(a*Math.Cos(t)+b*Math.Sin(t))*r;
                        edges.Add(new Edge(last,next,i));last=next;
                    }
                    handles[i]=Origin+Project(a)*r;
                } else {
                    var direction=mode==3?axes[i]:World[i];
                    var d=Project(direction);
                    d-=(Origin-middle)*(Vector3D.DotProduct(direction,forward)/pixels);
                    directions[i]=d;
                    if(d.Length<.08){handles[i]=Origin;continue;}
                    var unit=d;unit.Normalize();
                    handles[i]=Origin+unit*radius*Math.Max(.70,Math.Min(1,d.Length));
                    edges.Add(new Edge(Origin+unit*10,handles[i],i));
                }
            }
        }
        private Vector Project(Vector3D v){return new Vector(Vector3D.DotProduct(v,right),-Vector3D.DotProduct(v,up));}
        internal double Along(int axis,Vector delta) {
            var v=directions[axis];
            return (delta*v)*Units/Math.Max(.0225,v.LengthSquared);
        }
        internal Vector Tangent(int axis,Point p) {
            Vector best=new Vector(1,0);double min=double.MaxValue;
            foreach(var edge in edges)if(edge.Axis==axis) {
                double d=Distance(edge,p);
                if(d<min && (edge.B-edge.A).Length>.01){min=d;best=edge.B-edge.A;best.Normalize();}
            }
            return best*(axis==3?1:-1);
        }
        internal Vector3D Plane(Vector d) {
            var a=directions[1];var b=directions[3];
            double det=Vector.CrossProduct(a,b);
            if(Math.Abs(det)<.16)det=det<0?-.16:.16;
            return (World[1]*Vector.CrossProduct(d,b)+World[3]*Vector.CrossProduct(a,d))*(Units/det);
        }
        private static double Distance(Edge e,Point p) {
            var v=e.B-e.A;
            double t=Math.Max(0,Math.Min(1,((p-e.A)*v)/Math.Max(.0001,v.LengthSquared)));
            return (p-(e.A+v*t)).Length;
        }
        internal int Hit(Point pt) {
            if(!visible)return -1;
            if(mode!=2 && (pt-Origin).Length<=11)return 0;
            int id=-1;double nearest=10;
            foreach(var edge in edges) {
                double distance=Distance(edge,pt);
                if(distance<nearest){nearest=distance;id=edge.Axis;}
            }
            return id;
        }
        protected override void OnRender(DrawingContext dc) {
            if(!visible)return;
            foreach(var p in SnapCandidates)dc.DrawEllipse(Brushes.Aquamarine,new Pen(ink,2),p,4,4);
            foreach(var p in extras)dc.DrawEllipse(null,new Pen(Brushes.Gold,2),p,12,12);
            for(int pass=0;pass<2;pass++) {
                for(int i=1;i<=3;i++) {
                    var pen=new Pen(pass==0?ink:hot==i?Brushes.Gold:paint[i],(pass==0?6:3)+(hot==i?1:0));
                    foreach(var edge in edges)if(edge.Axis==i)dc.DrawLine(pen,edge.A,edge.B);
                }
            }
            for(int i=1;i<=3;i++) {
                var tip=handles[i];var unit=tip-Origin;if(unit.Length<1)continue;unit.Normalize();
                var brush=hot==i?Brushes.Gold:paint[i];
                if(mode==1) {
                    var v=new Vector(-unit.Y,unit.X)*6;
                    var triangle=new StreamGeometry();
                    using(var g=triangle.Open()){
                        g.BeginFigure(tip+unit*5,true,true);
                        g.LineTo(tip-unit*10+v,true,false);g.LineTo(tip-unit*10-v,true,false);
                    }
                    dc.DrawGeometry(brush,new Pen(ink,1.3),triangle);
                } else if(mode==3)dc.DrawRectangle(brush,new Pen(ink,1.5),new Rect(tip-new Vector(6,6),new Size(12,12)));
                var pos=tip+unit*16;
                dc.DrawEllipse(ink,null,pos,10,10);
                var t=new FormattedText(" XYZ"[i].ToString(),CultureInfo.InvariantCulture,FlowDirection.LeftToRight,font,12,brush,VisualTreeHelper.GetDpi(this).PixelsPerDip);
                dc.DrawText(t,pos-new Vector(t.Width/2,t.Height/2));
            }
            if(mode!=2)dc.DrawRoundedRectangle(hot==0?Brushes.Gold:Brushes.White,new Pen(ink,2),new Rect(Origin-new Vector(7,7),new Size(14,14)),mode==1?7:2,mode==1?7:2);
            if(Snapped){
                dc.DrawEllipse(null,new Pen(ink,6),Origin,14,14);
                dc.DrawEllipse(null,new Pen(Brushes.Aquamarine,3),Origin,14,14);
                dc.DrawEllipse(Brushes.Aquamarine,new Pen(ink,1),Origin,3,3);
            }
        }
    }
}

using System;
using System.IO;
using System.Linq;
using System.Collections.Generic;
using System.Windows;
using System.Windows.Controls;
using System.Windows.Media;
using System.Windows.Media.Animation;
using System.Windows.Media.Media3D;
using System.Windows.Media.Imaging;
using System.Threading.Tasks;

namespace Svs.ModManager {
    internal sealed partial class ScenePlayer {
        public class Layer {
            public string picture {get;set;}
            public double size {get;set;}
            public double rate {get;set;}
            public double life {get;set;}
            public double speed {get;set;}
        }
        public Func<int,Layer[]> readEffect;
        readonly Dictionary<int,Grid> effects=new Dictionary<int,Grid>();
        readonly Grid overlay=new Grid{IsHitTestVisible=false,ClipToBounds=true};
        readonly TranslateTransform quake=new TranslateTransform();
        void SetupCamera(Grid layout){
            Grid.SetZIndex(overlay,-1);layout.Children.Add(overlay);
            layout.RenderTransform=quake;
            var reset=new Button{Content=L("Камера","Camera"),Margin=new Thickness(10,0,0,0),Padding=new Thickness(6,2,6,2),
                ToolTip=L("Колесо — приближение, ПКМ — сдвиг. Нажмите для сброса.","Wheel to zoom, right drag to pan. Click to reset.")};
            var cam=(PerspectiveCamera)stage.Camera;
            reset.Click+=delegate{CameraMove(0,0,1,TimeSpan.Zero);};
            ((StackPanel)useStage.Parent).Children.Add(reset);
            Point last=new Point();
            layout.MouseWheel+=(s,e)=>{
                if(e.GetPosition(layout).Y>layout.ActualHeight*.7)return;
                double f=Math.Max(14,Math.Min(75,cam.FieldOfView*(e.Delta>0?.9:1.1)));
                cam.BeginAnimation(PerspectiveCamera.FieldOfViewProperty,null);cam.FieldOfView=f;e.Handled=true;
            };
            layout.MouseRightButtonDown+=(s,e)=>{last=e.GetPosition(layout);layout.CaptureMouse();};
            layout.MouseRightButtonUp+=delegate{layout.ReleaseMouseCapture();};
            layout.MouseMove+=(s,e)=>{
                if(!layout.IsMouseCaptured)return;
                var pt=e.GetPosition(layout);
                var p=cam.Position;
                cam.BeginAnimation(ProjectionCamera.PositionProperty,null);
                cam.Position=p+new Vector3D(last.X-pt.X,pt.Y-last.Y,0)*(cam.FieldOfView/48*3.4/Math.Max(1,layout.ActualWidth));last=pt;
            };
        }
        void CameraMove(double? x,double? y,double? zoom,TimeSpan duration){
            var cam=(PerspectiveCamera)stage.Camera;
            if(zoom.HasValue)cam.BeginAnimation(PerspectiveCamera.FieldOfViewProperty,new DoubleAnimation(Math.Max(12,Math.Min(80,48/Math.Max(.1,zoom.Value))),duration));
            if(x.HasValue)cam.BeginAnimation(ProjectionCamera.PositionProperty,new Point3DAnimation(new Point3D(-3.4*x.Value/1920,1.02-3.4*y.Value/1920,3.8),duration));
        }
        static void Vibrate(TranslateTransform target,double x,double y,double time){
            var duration=TimeSpan.FromSeconds(Math.Max(.02,Math.Min(time,.2)));
            foreach(var pair in new[]{Tuple.Create(TranslateTransform.XProperty,x),Tuple.Create(TranslateTransform.YProperty,y)}){
                var motion=new DoubleAnimation(-pair.Item2,pair.Item2,duration){AutoReverse=true,RepeatBehavior=new RepeatBehavior(3),FillBehavior=FillBehavior.Stop};
                target.BeginAnimation(pair.Item1,motion);
            }
        }
        void Shake(string[] r,Image bg,TranslateTransform bgMotion){
            if(r[0]=="eSHAKE_STOP"){
                foreach(var motion in new[]{quake,bgMotion}){
                    motion.BeginAnimation(TranslateTransform.XProperty,null);motion.BeginAnimation(TranslateTransform.YProperty,null);
                }
                foreach(var p in cast.Values)p.shake.BeginAnimation(TranslateTransform3D.OffsetXProperty,null);
                foreach(var p in cast.Values)p.shake.BeginAnimation(TranslateTransform3D.OffsetYProperty,null);
                return;
            }
            var args=r.Where(arg=>!String.IsNullOrEmpty(arg)).ToArray();
            if(args.Length<6){Unsupported(r[0]);return;}
            double amount=Math.Min(80,Math.Abs(Num(args[args.Length-2])));
            double t=Num(args.Last()),x=r[0].EndsWith("_Y")?0:amount,y=r[0].EndsWith("_X")?0:amount;
            if(r[0].Contains("CHARA")){
                Performer actor;if(!cast.TryGetValue(Int32.Parse(r[1]),out actor)){trace.Omit("3D #"+r[1]);return;}
                foreach(var prop in new[]{TranslateTransform3D.OffsetXProperty,TranslateTransform3D.OffsetYProperty}){
                    double delta=(prop==TranslateTransform3D.OffsetXProperty?x:y)*3.4/1920;
                    actor.shake.BeginAnimation(prop,new DoubleAnimation(-delta,delta,TimeSpan.FromSeconds(Math.Max(.02,Math.Min(t,.2)))){AutoReverse=true,RepeatBehavior=new RepeatBehavior(3),FillBehavior=FillBehavior.Stop});
                }
            }else Vibrate(r[0]=="eSHAKE_BG"?bgMotion:quake,x*bg.ActualWidth/1920,y*bg.ActualHeight/1080,t);
        }
        void ClearFx(int key){
            foreach(var id in effects.Keys.Where(i=>key==-1 || i==key).ToArray()){
                overlay.Children.Remove(effects[id]);effects.Remove(id);
            }
        }
        async Task Effect(string[] r){
            int id=Int32.Parse(r[1]);
            Grid group;
            if(r[0]=="eEFFECT_DELETE" || r[0]=="eEFFECT_END"){ClearFx(id);return;}
            if(r[0]=="eEFFECT_CREATE"){
                ClearFx(id);
                int file=Int32.Parse(r[3]);
                if(readEffect==null || r[2]!="2" || effects.Count>=8){Unsupported("FX #"+file);return;}
                Layer[] layers;
                try{layers=await Task.Run(()=>readEffect(file),stop.Token);}
                catch(Exception e){Unsupported("FX #"+file+" · "+e.GetBaseException().Message);return;}
                stop.Token.ThrowIfCancellationRequested();
                group=new Grid{Tag=layers,Visibility=Visibility.Hidden,RenderTransform=new TranslateTransform(Num(r[5])*overlay.ActualWidth/1920,-Num(r[6])*overlay.ActualHeight/1080)};
                group.LayoutTransform=new ScaleTransform(Math.Abs(Num(r[7])),Math.Abs(Num(r[7])));
                effects.Add(id,group);overlay.Children.Add(group);return;
            }
            if(!effects.TryGetValue(id,out group)){trace.Omit("FX #"+id);return;}
            if(r[0]=="eEFFECT_SET_POS"){
                var move=(TranslateTransform)group.RenderTransform;
                var duration=TimeSpan.FromSeconds(Math.Max(0,Math.Min(30,Num(r[5]))));
                move.BeginAnimation(TranslateTransform.XProperty,new DoubleAnimation(Num(r[2])*overlay.ActualWidth/1920,duration));
                move.BeginAnimation(TranslateTransform.YProperty,new DoubleAnimation(-Num(r[3])*overlay.ActualHeight/1080,duration));
                return;
            }
            group.Visibility=Visibility.Visible;group.Children.Clear();
            foreach(var layer in (Layer[])group.Tag){
                BitmapFrame bitmap;
                using(var stream=new MemoryStream(Convert.FromBase64String(layer.picture)))bitmap=BitmapFrame.Create(stream,BitmapCreateOptions.None,BitmapCacheOption.OnLoad);
                int n=layer.speed==0?1:Math.Max(1,Math.Min(16,(int)(layer.rate*layer.life)));
                double side=Math.Min(600,Math.Max(18,layer.size*overlay.ActualHeight));
                for(int i=0;i<n;i++){
                    var shift=new TranslateTransform();
                    var sprite=new Image{Source=bitmap,Width=side,Height=side,RenderTransform=shift,Opacity=0};
                    group.Children.Add(sprite);
                    double angle=i*2.39996,reach=Math.Min(280,layer.speed*layer.life*120);
                    var duration=TimeSpan.FromSeconds(Math.Min(8,Math.Max(.06,layer.life)));
                    foreach(var pair in new[]{Tuple.Create(TranslateTransform.XProperty,reach*Math.Cos(angle)),Tuple.Create(TranslateTransform.YProperty,reach*Math.Sin(angle)),Tuple.Create(UIElement.OpacityProperty,0.0)}){
                        bool alpha=pair.Item1==UIElement.OpacityProperty;
                        var anim=new DoubleAnimation(alpha?.90:0,pair.Item2,duration){BeginTime=TimeSpan.FromSeconds(i*.018)};
                        if(alpha)sprite.BeginAnimation(pair.Item1,anim);else shift.BeginAnimation(pair.Item1,anim);
                    }
                }
            }
        }
    }
}

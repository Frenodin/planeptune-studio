#pragma warning disable 0649
using System;
using System.Collections.Generic;
using System.Linq;
using System.Windows;
using System.Windows.Controls;
using System.Windows.Input;
using System.Windows.Media;
using System.Windows.Media.Media3D;

namespace Svs.ModManager {
    internal sealed partial class PlayableWizard {
        public class BrushMesh {
            public string xyz,tri,bone,value;
            public static T[] Read<T>(string text){
                var bytes=Convert.FromBase64String(text);
                var a=new T[bytes.Length/4];Buffer.BlockCopy(bytes,0,a,0,bytes.Length);return a;
            }
        }
        // Keep the four strongest influences and distribute rounding error in 1/10000 units.
        static int[] Reweight(Dictionary<int,double> row,int bone,double goal){
            var others=row.Where(v=>v.Key!=bone && v.Value>0).OrderByDescending(v=>v.Value).Take(goal>0?3:4).ToList();
            int amount=(int)Math.Round(Math.Min(1,Math.Max(0,goal))*10000);
            if(others.Count==0 && amount<10000)return null;
            var parts=new List<int>();
            if(amount>0){parts.Add(bone);parts.Add(amount);}
            int left=10000-amount;double sum=others.Sum(v=>v.Value);
            foreach(var pair in others){
                if(left==0)break;
                int n=pair.Key==others.Last().Key?left:Math.Min(left,(int)Math.Round(pair.Value/sum*left));
                sum-=pair.Value;
                if(n>0){parts.Add(pair.Key);parts.Add(n);left-=n;}
            }
            return parts.ToArray();
        }
        Dictionary<string,int[]> PaintVertices(Window parent,JointInfo[] nodes,BrushMesh data,Dictionary<string,int[]> prior,int selected){
            var win=new Window{Owner=parent,Title=D("Кисть весов","Weight brush"),Width=930,Height=690,MaxHeight=SystemParameters.WorkArea.Height,
                MaxWidth=SystemParameters.WorkArea.Width,WindowStartupLocation=WindowStartupLocation.CenterOwner};
            var dock=new DockPanel{Margin=new Thickness(10)};win.Content=dock;
            var side=new StackPanel{Width=262,Margin=new Thickness(0,0,10,0)};
            dock.Children.Add(new ScrollViewer{Content=side,VerticalScrollBarVisibility=ScrollBarVisibility.Auto});
            Func<string,TextBlock> label=text=>{
                var t=new TextBlock{Text=text,TextWrapping=TextWrapping.Wrap,Margin=new Thickness(0,6,0,4)};
                side.Children.Add(t);return t;
            };
            Func<string,Button> button=text=>{
                var b=new Button{Content=text,Margin=new Thickness(0,4,0,2)};side.Children.Add(b);return b;
            };
            label(D("Активная кость","Active bone"));
            var joint=new ComboBox{ItemsSource=nodes,SelectedIndex=selected,MaxDropDownHeight=330};side.Children.Add(joint);
            var focus=button(D("В фокус","Focus"));
            var mode=new ComboBox{ItemsSource=new[]{D("Задать вес","Set weight"),D("Восстановить исходный","Restore original")},SelectedIndex=0,Margin=new Thickness(0,8,0,0)};
            side.Children.Add(mode);
            var size=label("");
            var radius=new Slider{Minimum=0,Maximum=200,Value=30,TickFrequency=1,IsSnapToTickEnabled=true};side.Children.Add(radius);
            var strength=label("");
            var percent=new Slider{Maximum=100,Value=75,TickFrequency=1,IsSnapToTickEnabled=true};side.Children.Add(percent);
            var falloff=new CheckBox{Content=D("Мягкая граница","Soft edge"),IsChecked=true,Margin=new Thickness(0,6,0,6)};side.Children.Add(falloff);
            label(D("Вершина по ID · с нуля","Vertex ID · zero-based"));
            var idBox=new TextBox{Text="0"};side.Children.Add(idBox);
            var one=button(D("Изменить одну вершину","Change one vertex"));
            var undo=button(D("Отменить мазок","Undo stroke"));
            var redo=button(D("Повторить","Redo"));
            var result=label("");
            var ok=button(D("Применить","Apply"));
            label(D("ЛКМ — кисть, ПКМ — вращение, колесо — масштаб. Синий — 0%, красный — 100%. Правка в исходной позе до общей передачи весов. Радиус действует во все стороны. Единственную кость нельзя убрать без второй.",
                    "Paint with left drag, rotate with right drag, scroll to zoom. Blue is 0%, red is 100%. The brush affects a sphere in bind pose before joint transfers. Add another influence before removing the last one."));
            var camera=new PerspectiveCamera{FieldOfView=38,NearPlaneDistance=.001,FarPlaneDistance=500};
            var stage=new Viewport3D{Camera=camera};
            var screen=new Border{Child=stage,Background=new SolidColorBrush(Color.FromRgb(25,36,65)),ClipToBounds=true};
            dock.Children.Add(screen);
            var xyz=BrushMesh.Read<float>(data.xyz);
            var joints=BrushMesh.Read<int>(data.bone);
            var amounts=BrushMesh.Read<float>(data.value);
            var points=new Point3D[xyz.Length/3];
            for(int i=0;i<points.Length;i++)points[i]=new Point3D(xyz[3*i],xyz[3*i+1],xyz[3*i+2]);
            var mesh=new MeshGeometry3D{Positions=new Point3DCollection(points),TriangleIndices=new Int32Collection(BrushMesh.Read<int>(data.tri))};
            mesh.Positions.Freeze();mesh.TriangleIndices.Freeze();
            var heat=new LinearGradientBrush{StartPoint=new Point(0,0),EndPoint=new Point(1,0),MappingMode=BrushMappingMode.Absolute};
            heat.GradientStops.Add(new GradientStop(Colors.RoyalBlue,0));heat.GradientStops.Add(new GradientStop(Colors.Turquoise,.25));
            heat.GradientStops.Add(new GradientStop(Colors.Gold,.65));heat.GradientStops.Add(new GradientStop(Colors.OrangeRed,1));
            var material=new DiffuseMaterial(heat);
            stage.Children.Add(new ModelVisual3D{Content=new AmbientLight(Colors.LightGray)});
            stage.Children.Add(new ModelVisual3D{Content=new GeometryModel3D(mesh,material){BackMaterial=material}});
            var edits=new Dictionary<string,int[]>(prior);
            var history=new Stack<Dictionary<string,int[]>>();var future=new Stack<Dictionary<string,int[]>>();
            var cursor=new Point();double az=0,el=0,dist=2;
            var bnd=mesh.Bounds;var pivot=bnd.Location+new Vector3D(bnd.SizeX,bnd.SizeY,bnd.SizeZ)*.5;
            dist=Math.Max(.1,2*Math.Max(bnd.SizeY,bnd.SizeX));
            Action orbit=()=>{
                var offset=new Vector3D(Math.Sin(az)*Math.Cos(el),Math.Sin(el),Math.Cos(az)*Math.Cos(el))*dist;
                camera.Position=pivot+offset;camera.LookDirection=-offset;
            };
            orbit();
            focus.Click+=delegate{pivot=nodes[joint.SelectedIndex].Position;dist=.35;orbit();};
            Action describe=()=>{
                size.Text=radius.Value==0?D("Ближайшая вершина","Closest vertex"):D("Радиус, мм · ","Radius, mm · ")+radius.Value;
                strength.Text=D("Вес · ","Weight · ")+percent.Value+"%";
            };
            radius.ValueChanged+=delegate{describe();};percent.ValueChanged+=delegate{describe();};describe();
            Func<int,Dictionary<int,double>> row=i=>{
                int[] pairs;var weightsAt=new Dictionary<int,double>();
                if(edits.TryGetValue(i.ToString(),out pairs)){
                    for(int j=0;j<pairs.Length;j+=2)weightsAt[pairs[j]]=pairs[j+1]/10000.0;
                }else for(int j=i*4;j<i*4+4;j++){
                    double a;weightsAt.TryGetValue(joints[j],out a);weightsAt[joints[j]]=a+amounts[j];
                }
                return weightsAt;
            };
            var uv=new Point[points.Length];
            Action update=()=>{
                int active=joint.SelectedIndex;
                for(int i=0;i<points.Length;i++){
                    double v=0;int[] pairs;
                    if(edits.TryGetValue(i.ToString(),out pairs)){
                        for(int j=0;j<pairs.Length;j+=2)if(pairs[j]==active)v=pairs[j+1]/10000.0;
                    }else for(int j=i*4;j<i*4+4;j++)if(joints[j]==active)v+=amounts[j];
                    uv[i]=new Point(v,.5);
                }
                mesh.TextureCoordinates=new PointCollection(uv);
                undo.IsEnabled=history.Count>0;redo.IsEnabled=future.Count>0;
                int index;
                result.Text=D("Изменено · ","Edited · ")+edits.Count+" / "+points.Length;
                if(int.TryParse(idBox.Text,out index) && index>=0 && index<points.Length)
                    result.Text+="\n#"+index+"   "+(100*uv[index].X).ToString("F2")+"%";
            };
            joint.SelectionChanged+=delegate{update();};
            Action<Stack<Dictionary<string,int[]>>,Stack<Dictionary<string,int[]>>> swap=(a,b)=>{
                if(a.Count==0)return;
                b.Push(edits);edits=a.Pop();update();
            };
            undo.Click+=delegate{swap(history,future);};redo.Click+=delegate{swap(future,history);};
            win.PreviewKeyDown+=(s,e)=>{
                if(Keyboard.Modifiers!=ModifierKeys.Control)return;
                if(e.Key==Key.Z){e.Handled=true;swap(history,future);}
                if(e.Key==Key.Y){e.Handled=true;swap(future,history);}
            };
            var stroke=new HashSet<int>();
            Action begin=()=>{
                stroke.Clear();future.Clear();
                if(history.Count>=20)history=new Stack<Dictionary<string,int[]>>(history.Take(19).Reverse());
                history.Push(edits);edits=new Dictionary<string,int[]>(edits);
            };
            Action<int,double> paint=(index,factor)=>{
                if(!stroke.Add(index))return;
                if(mode.SelectedIndex==1){edits.Remove(index.ToString());return;}
                var old=row(index);double a;old.TryGetValue(joint.SelectedIndex,out a);
                var changes=Reweight(old,joint.SelectedIndex,a+(percent.Value*.01-a)*factor);
                if(changes!=null)edits[index.ToString()]=changes;
            };
            one.Click+=delegate{
                int k;if(!int.TryParse(idBox.Text,out k)||k<0||k>=points.Length){result.Text="0 … "+(points.Length-1);return;}
                begin();paint(k,1);update();
            };
            Action<Point> dab=p=>{
                var h=VisualTreeHelper.HitTest(stage,p) as RayMeshGeometry3DHitTestResult;
                if(h==null)return;
                int k=h.VertexIndex1;
                foreach(int i in new[]{h.VertexIndex2,h.VertexIndex3})if((points[i]-h.PointHit).LengthSquared<(points[k]-h.PointHit).LengthSquared)k=i;
                idBox.Text=k.ToString();
                if(radius.Value==0)paint(k,1);
                else{
                    double r=radius.Value*.001;
                    for(int i=0;i<points.Length;i++){
                        double d=(points[i]-h.PointHit).LengthSquared;
                        if(d<r*r)paint(i,falloff.IsChecked==true?1-Math.Sqrt(d)/r:1);
                    }
                }
                update();
            };
            screen.MouseLeftButtonDown+=(s,e)=>{screen.CaptureMouse();begin();dab(e.GetPosition(stage));};
            screen.MouseRightButtonDown+=(s,e)=>{cursor=e.GetPosition(stage);screen.CaptureMouse();};
            screen.MouseMove+=(s,e)=>{
                if(!screen.IsMouseCaptured)return;
                var p=e.GetPosition(stage);
                if(e.LeftButton==MouseButtonState.Pressed)dab(p);
                else if(e.RightButton==MouseButtonState.Pressed){
                    az-=(p.X-cursor.X)*.012;el=Math.Max(-1.5,Math.Min(1.5,el+(p.Y-cursor.Y)*.012));cursor=p;orbit();
                }
            };
            screen.MouseUp+=delegate{screen.ReleaseMouseCapture();};
            screen.MouseWheel+=(s,e)=>{dist=Math.Max(.02,Math.Min(200,dist*Math.Pow(.88,e.Delta/120.0)));orbit();};
            ok.Click+=delegate{win.DialogResult=true;};
            update();return win.ShowDialog()==true?edits:null;
        }
    }
}

#pragma warning disable 0649
using System;
using System.Collections.Generic;
using System.Linq;
using System.Threading.Tasks;
using System.Web.Script.Serialization;
using System.Windows;
using System.Windows.Controls;
using System.Windows.Media;
using System.Windows.Media.Media3D;

namespace Svs.ModManager {
    internal sealed partial class PlayableWizard {
        public class JointInfo {
            public int id,parent,influences;
            public string name;
            public double[] point;
            public Point3D Position{get{return new Point3D(point[0],point[1],point[2]);}}
            public override string ToString(){return "#"+id+"  "+name;}
        }
        readonly Dictionary<string,Dictionary<string,int[]>> bindings=new Dictionary<string,Dictionary<string,int[]>>();
        readonly Dictionary<string,Dictionary<string,int[]>> weights=new Dictionary<string,Dictionary<string,int[]>>();
        private void EditJoints(){
            var id=editingShape;
            if(id==null)return;
            var key=slots[formMenu.SelectedIndex];
            var selection=Picker(key).SelectedItem as Choice;
            if(selection==null || selection.info==null)return;
            Dictionary<string,int[]> changes;
            changes=bindings.ContainsKey(id)?new Dictionary<string,int[]>(bindings[id]):new Dictionary<string,int[]>();
            var painted=weights.ContainsKey(id)?new Dictionary<string,int[]>(weights[id]):new Dictionary<string,int[]>();
            var dialog=new Window{Owner=view,Title=D("Скелет и привязка вершин","Skeleton and vertex bindings"),Width=930,Height=690,
                MaxHeight=SystemParameters.WorkArea.Height,MaxWidth=SystemParameters.WorkArea.Width,WindowStartupLocation=WindowStartupLocation.CenterOwner};
            var grid=new DockPanel{Margin=new Thickness(10)};
            dialog.Content=grid;
            var controls=new StackPanel{Width=320,Margin=new Thickness(0,0,10,0)};
            var side=new ScrollViewer{Content=controls,VerticalScrollBarVisibility=ScrollBarVisibility.Auto};
            DockPanel.SetDock(side,Dock.Left);grid.Children.Add(side);
            var camera=new PerspectiveCamera{FieldOfView=38,NearPlaneDistance=.001,FarPlaneDistance=500};
            var stage=new Viewport3D{Camera=camera,ClipToBounds=true};
            var screen=new Border{Child=stage,Background=new SolidColorBrush(Color.FromRgb(25,36,65))};
            grid.Children.Add(screen);
            stage.Children.Add(new ModelVisual3D{Content=new AmbientLight(Colors.White)});
            var layer=new ModelVisual3D();stage.Children.Add(layer);
            var note=new TextBlock{TextWrapping=TextWrapping.Wrap,Margin=new Thickness(0,6,0,6)};
            controls.Children.Add(note);
            var form=new StackPanel{IsEnabled=false};controls.Children.Add(form);
            Action<string> label=s=>form.Children.Add(new TextBlock{Text=s,TextWrapping=TextWrapping.Wrap,Margin=new Thickness(0,6,0,4)});
            label(D("Поиск по имени или ID кости","Search by joint name or ID"));
            var find=new TextBox{MinHeight=27};
            var list=new ListBox{Height=158,Margin=new Thickness(0,4,0,4)};
            form.Children.Add(find);form.Children.Add(list);
            var stats=new TextBlock{TextWrapping=TextWrapping.Wrap};
            form.Children.Add(stats);
            label(D("Локальное смещение X, Y, Z · мм","Local X, Y, Z offset · mm"));
            var fields=new WrapPanel();
            var xyz=Enumerable.Range(0,3).Select(i=>new TextBox{Text="0",Width=80,Margin=new Thickness(0,0,6,0)}).ToArray();
            foreach(var input in xyz)fields.Children.Add(input);
            form.Children.Add(fields);
            label(D("Передать вес вершин кости","Transfer skin weights to"));
            var target=new ComboBox{MaxDropDownHeight=280,MinHeight=28};
            form.Children.Add(target);
            var actions=new WrapPanel{Margin=new Thickness(0,8,0,5)};
            form.Children.Add(actions);
            Func<string,Button> button=caption=>{
                var b=new Button{Content=caption,Margin=new Thickness(0,0,4,4)};
                actions.Children.Add(b);return b;
            };
            var set=button(D("Применить","Apply"));
            var clear=button(D("Сброс кости","Reset joint"));
            var focus=button(D("В фокус","Focus"));
            var fit=button(D("Весь скелет","Fit skeleton"));
            var brush=button(D("Кисть весов…","Weight brush…"));
            label(D("ЛКМ по узлу — выбрать. ПКМ — повернуть. Колесо — масштаб. Закрытие окна отменит правки.","Click a joint to select. Right drag to rotate. Scroll to zoom. Closing cancels edits."));
            var save=new Button{Content=D("Передать в мастер","Use in wizard"),Margin=new Thickness(0,8,0,0)};
            form.Children.Add(save);
            JointInfo[] nodes=new JointInfo[0];
            Point3D pivot=new Point3D();double radius=1,az=0,el=0;
            Action orbit=()=>{
                var dir=new Vector3D(Math.Sin(az)*Math.Cos(el),Math.Sin(el),Math.Cos(az)*Math.Cos(el));
                camera.Position=pivot+dir*radius;camera.LookDirection=-dir;
            };
            Action frame=()=>{
                var box=Rect3D.Empty;
                foreach(var n in nodes)box.Union(n.Position);
                pivot=box.Location+new Vector3D(box.SizeX,box.SizeY,box.SizeZ)*.5;
                radius=Math.Max(.1,2.1*Math.Max(box.SizeX,Math.Max(box.SizeZ,box.SizeY*stage.ActualWidth/Math.Max(1,stage.ActualHeight))));
                orbit();
            };
            var hitMap=new Dictionary<Model3D,JointInfo>();
            Action draw=()=>{
                var tree=new Model3DGroup();hitMap.Clear();
                var choice=list.SelectedItem as JointInfo;
                foreach(var n in nodes){
                    var mesh=new MeshGeometry3D();
                    var p=n.Position;
                    var q=n.parent<0?p:nodes[n.parent].Position;
                    double w=n==choice ? .014:.006;
                    foreach(var v in new[]{new Vector3D(w,0,0),new Vector3D(-w,0,0),new Vector3D(0,w,0),new Vector3D(0,-w,0),new Vector3D(0,0,w),new Vector3D(0,0,-w)})
                        mesh.Positions.Add(p+v);
                    mesh.Positions.Add(q);
                    foreach(var i in new[]{0,2,4,2,1,4,1,3,4,3,0,4,0,2,5,2,1,5,1,3,5,3,0,5,0,1,6,2,3,6,4,5,6})mesh.TriangleIndices.Add(i);
                    var material=new DiffuseMaterial(n==choice?Brushes.Gold:changes.ContainsKey(n.id.ToString())?Brushes.HotPink:Brushes.Turquoise);
                    var bone=new GeometryModel3D(mesh,material){BackMaterial=material};tree.Children.Add(bone);hitMap[bone]=n;
                }
                tree.Freeze();layer.Content=tree;
            };
            Action select=()=>{
                var n=list.SelectedItem as JointInfo;draw();
                clear.IsEnabled=set.IsEnabled=focus.IsEnabled=n!=null;
                if(n==null){stats.Text="";return;}
                int[] a;
                if(!changes.TryGetValue(n.id.ToString(),out a))a=new[]{0,0,0,n.id};
                for(int i=0;i<3;i++){xyz[i].Text=a[i].ToString();xyz[i].IsEnabled=n.parent>=0;}
                target.SelectedIndex=a[3];
                stats.Text=D("Родитель · ","Parent · ")+(n.parent<0?"—":nodes[n.parent].ToString())+"\n"+D("Вершин · ","Vertices · ")+n.influences;
                list.ScrollIntoView(n);
            };
            Action filter=()=>{
                string text=find.Text.Trim();
                list.ItemsSource=nodes.Where(n=>n.ToString().IndexOf(text,StringComparison.CurrentCultureIgnoreCase)>=0).ToArray();
                list.SelectedIndex=0;select();
            };
            find.TextChanged+=delegate{filter();};
            list.SelectionChanged+=delegate{select();};
            Point cursor=new Point();
            screen.MouseRightButtonDown+=(s,e)=>{cursor=e.GetPosition(screen);screen.CaptureMouse();};
            screen.MouseRightButtonUp+=delegate{screen.ReleaseMouseCapture();};
            screen.MouseMove+=(s,e)=>{
                if(!screen.IsMouseCaptured)return;
                var p=e.GetPosition(screen);az-=(p.X-cursor.X)*.012;el=Math.Max(-1.5,Math.Min(1.5,el+(p.Y-cursor.Y)*.012));
                cursor=p;orbit();
            };
            screen.MouseWheel+=(s,e)=>{radius=Math.Max(.025,Math.Min(200,radius*Math.Pow(.88,e.Delta/120.0)));orbit();};
            screen.MouseLeftButtonDown+=(s,e)=>{
                var hit=VisualTreeHelper.HitTest(stage,e.GetPosition(stage)) as RayMeshGeometry3DHitTestResult;
                JointInfo n;
                if(hit!=null && hitMap.TryGetValue(hit.ModelHit,out n)){find.Clear();list.SelectedItem=n;}
            };
            fit.Click+=delegate{frame();};
            focus.Click+=delegate{pivot=((JointInfo)list.SelectedItem).Position;radius=.4;orbit();};
            Func<Dictionary<string,int[]>,int,Task> load=async (next,index)=>{
                form.IsEnabled=false;note.Text=D("Чтение скелета…","Loading skeleton…");
                try{
                    var args=new{sha=selection.info.sha,address=selection.part.address,skeletonOnly=true,joints=next,painted=painted};
                    var result=await Task.Run(()=>new JavaScriptSerializer().Deserialize<JointInfo[]>(run("hero-preview",args)));
                    if(!dialog.IsVisible)return;
                    changes=next;nodes=result;target.ItemsSource=nodes;
                    filter();if(index<0)frame();else list.SelectedItem=nodes[index];
                    note.Text=D("Костей · ","Joints · ")+nodes.Length+D("   Правок · ","   Edits · ")+changes.Count+D("   Вершин · ","   Vertices · ")+painted.Count;
                }catch(Exception ex){note.Text=ex.GetBaseException().Message;}
                finally{form.IsEnabled=nodes.Length>0;}
            };
            Action<bool> update=async reset=>{
                var n=list.SelectedItem as JointInfo;
                if(n==null)return;
                var data=new int[4];data[3]=reset?n.id:target.SelectedIndex;
                if(!reset)for(int i=0;i<3;i++){
                    if(!Int32.TryParse(xyz[i].Text,out data[i]) || data[i]< -250 || data[i]>250){
                        note.Text=D("Смещение от −250 до 250 мм.","Offsets from −250 to 250 mm.");return;
                    }
                }
                var next=new Dictionary<string,int[]>(changes);
                if(data.SequenceEqual(new[]{0,0,0,n.id}))next.Remove(n.id.ToString());else next[n.id.ToString()]=data;
                await load(next,n.id);
            };
            brush.Click+=async delegate{
                if(list.SelectedIndex<0)return;
                int index=((JointInfo)list.SelectedItem).id;
                form.IsEnabled=false;
                try{
                    var args=new{sha=selection.info.sha,address=selection.part.address,brushOnly=true};
                    var mesh=await Task.Run(()=>new JavaScriptSerializer{MaxJsonLength=80000000}.Deserialize<BrushMesh>(run("hero-preview",args)));
                    if(!dialog.IsVisible)return;
                    var edited=PaintVertices(dialog,nodes,mesh,painted,index);
                    if(edited!=null){painted=edited;await load(changes,index);}
                }catch(Exception ex){note.Text=ex.GetBaseException().Message;}
                finally{form.IsEnabled=true;}
            };
            clear.Click+=delegate{update(true);};set.Click+=delegate{update(false);};
            save.Click+=delegate{dialog.DialogResult=true;};
            dialog.Loaded+=async delegate{await load(changes,-1);};
            if(dialog.ShowDialog()==true){
                bindings[id]=changes;weights[id]=painted;
                PreviewRig(key);
            }
        }
    }
}

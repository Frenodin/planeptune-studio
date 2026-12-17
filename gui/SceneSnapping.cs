using System;
using System.Linq;
using System.Windows;
using System.Windows.Automation;
using System.Windows.Controls;
using System.Windows.Input;
using System.Windows.Media;
using System.Windows.Media.Media3D;
using Row = Svs.ModManager.DetailScene.Row;

namespace Svs.ModManager
{
    internal sealed partial class ScenePlacement
    {
        private bool BypassSnap {get{return (Keyboard.Modifiers&ModifierKeys.Alt)!=0;}}
        private bool VertexSnap {get{return !BypassSnap && Element<CheckBox>("DetailVertexSnap").IsChecked==true;}}
        private double moveStep=.25,turnStep=15,scaleStep=.1;
        private void SnapModifier(object sender,KeyEventArgs e){
            var key=e.Key==Key.System?e.SystemKey:e.Key;
            if((key!=Key.LeftAlt && key!=Key.RightAlt) || !detailed || toolMode==0 ||
                (!surface.IsKeyboardFocusWithin && toolDrag==null))return;
            e.Handled=true;
            if(toolDrag!=null && !e.IsRepeat)DragTo(Mouse.GetPosition(surface));
        }
        private void StepList(string name,string label,double[] values,int index,Action<double> set){
            var box=Element<ComboBox>("DetailStep"+name);
            Txt("Step"+name+"Label").Text=label;
            AutomationProperties.SetName(box,label);
            box.ItemsSource=values.Select(v=>ValueText(v)).ToArray();
            box.SelectionChanged+=delegate {
                if(box.SelectedIndex<0)return;
                set(values[box.SelectedIndex]);
                Element<CheckBox>("DetailGridSnap").Content=D("Сетка ","Grid ")+ValueText(moveStep)+D(" м"," m");
            };
            box.SelectedIndex=index;
        }
        private void InitSnapping(){
            OnWindowKeyDown(SnapModifier);
            OnWindowKeyUp(SnapModifier);
            Element<Expander>("DetailSnapping").Header=D("Привязка","Snapping");
            StepList("Move",D("Шаг, м","Step, m"),new[]{.01,.05,.1,.25,.5,1,2,5},3,v=>moveStep=v);
            StepList("Turn",D("Угол, °","Angle, °"),new double[]{1,5,10,15,30,45,90},3,v=>turnStep=v);
            StepList("Scale",D("Размер","Scale"),new[]{.01,.05,.1,.25,.5,1},2,v=>scaleStep=v);
            var vertex=Element<CheckBox>("DetailVertexSnap");
            vertex.Content=D("Вершины","Vertices");
            vertex.Click+=delegate {surface.Focus();};
            Txt("SnapHelp").Text=D("Шаги действуют при включённой сетке. Тяните центр к вершине окружения или уголку модели. Стрелка меняет одну ось. Alt временно отключает привязки.",
                "Enable the grid to use these steps. Drag the centre to a mesh vertex or corner. Arrows constrain one axis. Hold Alt to bypass snapping.");
            vertex.ToolTip=Txt("SnapHelp").Text;
            Element<CheckBox>("DetailGridSnap").ToolTip=Txt("SnapHelp").Text;
            Btn("SnapNow").Content=D("Выровнять по сетке","Align to grid");
            Btn("SnapNow").Click+=delegate {
                if(!CanTransform() || toolDrag!=null || BypassSnap)return;
                var selection=StartTransform(new Point(),0);
                foreach(var item in selection.Items){
                    var delta=GridDelta(selection.Shared?selection.Pivot:PivotOf(item.Row),new Vector3D(),-1);
                    item.Change.x+=delta.X;item.Change.y+=delta.Y;item.Change.z-=delta.Z;
                }
                if(selection.Items.All(i=>i.Initial.x==i.Change.x && i.Initial.y==i.Change.y && i.Initial.z==i.Change.z))return;
                SaveGesture(selection);
                handles.Snapped=true;handles.InvalidateVisual();
            };
        }
        private Vector3D GridDelta(Point3D pivot,Vector3D by,int axis){
            var center=location.center;
            if(axis<=1)by.X=RoundStep(pivot.X+center["x"]+by.X,moveStep)-pivot.X-center["x"];
            if(axis<0 || axis==2)by.Y=RoundStep(pivot.Y+center["y"]+by.Y,moveStep)-pivot.Y-center["y"];
            if(axis<=0 || axis==3)by.Z=center["z"]-pivot.Z-RoundStep(center["z"]-pivot.Z-by.Z,moveStep);
            return by;
        }
        private Point3D? VertexAt(Point mouse,ToolDrag gesture){
            var camera=Element<PerspectiveCamera>("SceneCamera");
            var forward=camera.LookDirection;forward.Normalize();
            var right=Vector3D.CrossProduct(forward,new Vector3D(0,1,0));right.Normalize();
            var up=Vector3D.CrossProduct(right,forward);
            var half=new Point(viewport.ActualWidth/2,viewport.ActualHeight/2);
            double focal=half.X/Math.Tan(camera.FieldOfView*Math.PI/360);
            Point3D? result=null;
            double best=24*24;
            var direction=forward*focal+right*(mouse.X-half.X)+up*(half.Y-mouse.Y);
            direction.Normalize();
            double nearest=Double.PositiveInfinity;
            RayMeshGeometry3DHitTestResult face=null;
            Row surfaceRow=null;
            VisualTreeHelper.HitTest(Visual("Geometry"),null,hit=>{
                var ray=hit as RayMeshGeometry3DHitTestResult;
                Row row;
                if(ray==null || !targets.TryGetValue(ray.VisualHit,out row) || row.Mesh==0 ||
                    row.Layer!="environment" || gesture.Items.Any(i=>Affected(i.Row,row)))return HitTestResultBehavior.Continue;
                if(ray.DistanceToRayOrigin<nearest && ray.DistanceToRayOrigin>=camera.NearPlaneDistance){
                    nearest=ray.DistanceToRayOrigin;face=ray;surfaceRow=row;
                }
                return HitTestResultBehavior.Continue;
            },new RayHitTestParameters(camera.Position,direction));
            if(Environment.GetEnvironmentVariable("SVS_SCENE_TEST")=="1")
                AutomationProperties.SetHelpText(Element<CheckBox>("DetailVertexSnap"),face==null?"miss":surfaceRow.Id+" · "+surfaceRow.Title);
            if(face!=null){
                foreach(int index in new[]{face.VertexIndex1,face.VertexIndex2,face.VertexIndex3}){
                    var point=surfaceRow.World.Transform(face.MeshHit.Positions[index]);
                    var v=point-camera.Position;
                    var depth=Vector3D.DotProduct(v,forward);
                    if(depth<=camera.NearPlaneDistance)continue;
                    var screen=half+new Vector(Vector3D.DotProduct(v,right),-Vector3D.DotProduct(v,up))*(focal/depth);
                    if(screen.X>=0 && screen.X<viewport.ActualWidth && screen.Y>=0 && screen.Y<viewport.ActualHeight)
                        handles.SnapCandidates.Add(screen);
                    double dist=(screen-mouse).LengthSquared;
                    if(dist<best){best=dist;result=point;}
                }
            }
            return result;
        }
    }
}

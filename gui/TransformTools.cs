using System;
using System.Collections.Generic;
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
        private SceneGizmo handles;
        private int toolMode;
        private readonly string[] toolButtons={"CameraTool","MoveTool","RotateTool","ScaleTool"};
        private readonly List<Row> additional=new List<Row>();
        private bool keepSelection;
        private readonly List<MapDraft> undoMaps=new List<MapDraft>(),redoMaps=new List<MapDraft>();
        private sealed class PartView {
            public ModelVisual3D Visual;
            public Transform3D Before;
            public bool Solid;
        }
        private sealed class Moving {
            public Row Row;
            public MapChange Initial,Change;
            public Matrix3D Inverse;
            public double? BaseY;
            public readonly List<PartView> Views=new List<PartView>();
        }
        private sealed class ToolDrag {
            public Point Start;
            public Point3D Pivot;
            public bool Shared;
            public SceneGizmo Projection;
            public int Axis;
            public Vector Tangent;
            public bool Moved,Valid;
            public readonly List<Moving> Items=new List<Moving>();
        }
        private ToolDrag toolDrag;
        private bool GridSnap {get{return !BypassSnap && Element<CheckBox>("DetailGridSnap").IsChecked==true;}}
        private bool Follow {get{return Element<CheckBox>("DetailFollow").IsChecked==true;}}
        private void InitTools() {
            handles=new SceneGizmo();
            Element<Grid>("DetailOverlay").Children.Add(handles);
            var titles=new[]{D("Камера","Camera"),D("Перенос · W","Move · W"),D("Поворот · E","Rotate · E"),D("Масштаб · R","Scale · R")};
            for(int i=0;i<4;i++) {
                int mode=i;var button=Btn(toolButtons[i]);button.Content=titles[i];
                button.Click+=delegate {SetTool(mode);};
            }
            Btn("Drop").Content=D("На поверхность · End","Drop · End");
            Btn("Drop").Click+=delegate {DropToFloor();};
            var follow=Element<CheckBox>("DetailFollow");
            follow.Content=D("По поверхности","Follow surface");
            follow.ToolTip=D("При переносе по X/Z ставить основание на поверхность под объектом.","Keep the base on the surface below when moving along X/Z.");
            var grid=Element<CheckBox>("DetailGridSnap");
            InitSnapping();
            follow.Click+=delegate {surface.Focus();};grid.Click+=delegate {surface.Focus();};
            Btn("Undo").Content=D("Отменить","Undo");Btn("Undo").ToolTip="Ctrl+Z";
            Btn("Redo").Content=D("Повторить","Redo");Btn("Redo").ToolTip="Ctrl+Y";
            Btn("Undo").Click+=delegate {History(false);};
            Btn("Redo").Click+=delegate {History(true);};
            foreach(var button in Element<WrapPanel>("DetailTools").Children.OfType<Button>()) {
                button.Padding=new Thickness(9,3,9,3);button.Margin=new Thickness(0,0,4,0);
            }
            surface.MouseLeftButtonUp+=delegate(object sender,MouseButtonEventArgs e) {
                if(toolDrag==null)return;
                DragTo(e.GetPosition(surface));FinishDrag();e.Handled=true;
            };
            OnWindowDeactivated(delegate {CancelDrag();});
            OnWindowSizeChanged(delegate {CancelDrag();});
            UpdateToolButtons();
        }
        private bool CanTransform() {
            return detailed && detail!=null && detailPick!=null && draftMap!=null && draftError==null && TargetOf(detailPick).Layer!="project";
        }
        private void UpdateToolButtons() {
            for(int i=0;i<4;i++) {
                var button=Btn(toolButtons[i]);
                button.IsEnabled=i==0 || CanTransform();
                if(toolMode==i)button.SetResourceReference(FrameworkElement.StyleProperty,"Primary");
                else button.ClearValue(FrameworkElement.StyleProperty);
            }
            Btn("SnapNow").IsEnabled=CanTransform() && !studying;
            Btn("Drop").IsEnabled=CanTransform() && !studying;
            Element<CheckBox>("DetailFollow").IsEnabled=!studying;
            Btn("Undo").IsEnabled=undoMaps.Count>0;
            Btn("Redo").IsEnabled=redoMaps.Count>0;
        }
        private void ResetTools() {
            CancelDrag();toolMode=0;additional.Clear();handles.Hide();
            undoMaps.Clear();redoMaps.Clear();Txt("ToolValue").Text="";
            UpdateToolButtons();
            if(detailed)NavigationHint();
        }
        private void SetTool(int mode) {
            if(mode!=0 && !CanTransform())return;
            StopTravel();CancelDrag();
            toolMode=mode;
            if(mode==0){additional.Clear();CloseEdit();}
            Txt("ToolValue").Text="";
            UpdateToolButtons();NavigationHint();RefreshHandles();surface.Focus();
        }
        private void SelectionTools() {
            if(!keepSelection){additional.Clear();Txt("ToolValue").Text="";}
            if(!CanTransform())toolMode=0;
            UpdateToolButtons();NavigationHint();RefreshHandles();
        }
        private void PickForEdit(Row row) {
            var next=TargetOf(row);
            if(toolMode==0 || !CanTransform() || studying || next.Layer=="project" ||
                (Keyboard.Modifiers&ModifierKeys.Control)==0) {
                additional.Clear();SelectDetail(row);RefreshHandles();return;
            }
            var prev=TargetOf(detailPick);
            if(EditKey(prev)==EditKey(next))return;
            var found=additional.FindIndex(r=>EditKey(r)==EditKey(next));
            if(found>=0)additional.RemoveAt(found);
            else {
                if(next.Entry!=null && additional.Concat(new[]{prev}).Any(r=>r.Entry!=null &&
                    (r.Entry.key==next.Entry.parent || next.Entry.key==r.Entry.parent))) {
                    Txt("ToolValue").Text=D("Выберите группу или её участника","Choose group or member");return;
                }
                additional.Add(prev);keepSelection=true;
                try {SelectDetail(row);} finally {keepSelection=false;}
            }
            RefreshHandles();
        }
        private void RefreshHandles() {
            if(handles==null || toolDrag!=null)return;
            if(!CanTransform() || toolMode==0){handles.Hide();return;}
            var row=TargetOf(detailPick);MapChange c;
            draftMap.changes.TryGetValue(EditKey(row),out c);
            bool shared=additional.Count>0 && UseGroupPivot;
            var members=additional.Concat(new[]{row}).Select(PivotOf);
            var anchor=shared?MeanPivot(members):PivotOf(row);
            if(shared)c=null;
            handles.Place(toolMode,anchor,Element<PerspectiveCamera>("SceneCamera"),viewport.RenderSize,
                shared?members:additional.Select(PivotOf),c==null?0:c.angle,c==null?0:c.tiltX,c==null?0:c.tiltZ);
            if(additional.Count>0)Txt("ToolValue").Text=(shared?D("Общий центр · ","Shared pivot · "):D("Отдельно · ","Individual · "))+(1+additional.Count);
            if(Environment.GetEnvironmentVariable("SVS_SCENE_TEST")=="1") {
                var s=String.Join(";",Enumerable.Range(0,4).Select(i=>{
                    var p=handles.Handle(i);return Number(p.X)+","+Number(p.Y)+","+handles.Hit(p);
                }));
                AutomationProperties.SetItemStatus(Btn(toolButtons[toolMode]),s);
            }
        }
        private void ToolHint() {
            var action=toolMode==1?D("Стрелки · оси   Центр · XZ","Arrows · axes   Centre · XZ"):
                toolMode==2?D("Тяните за кольцо нужной оси","Drag an axis ring"):
                D("Оси · по отдельности   Центр · общий масштаб","Axes · stretch   Centre · uniform");
            Element<TextBlock>("SceneControls").Text=action+D("    Ctrl + щелчок · выбор нескольких    Esc · отменить / камера    При отпускании ЛКМ правка сохраняется",
                "    Ctrl + click · multi-select    Esc · cancel / camera    Release to save in map draft");
        }
        private bool ToolShortcut(KeyEventArgs e) {
            if(toolDrag!=null)return true;
            if(e.Key==Key.Delete && Keyboard.Modifiers==ModifierKeys.None && CanChangeInstance()) {
                if(!e.IsRepeat)DeleteInstance();return true;
            }
            if(e.Key==Key.D && Keyboard.Modifiers==ModifierKeys.Control && CanChangeInstance()) {
                if(!e.IsRepeat)DuplicateInstance();return true;
            }
            if(Keyboard.Modifiers==ModifierKeys.Control && (e.Key==Key.Z || e.Key==Key.Y)) {
                if(!e.IsRepeat)History(e.Key==Key.Y);return true;
            }
            if(Keyboard.Modifiers!=ModifierKeys.None || !CanTransform())return false;
            if(e.Key==Key.End){if(!e.IsRepeat)DropToFloor();return true;}
            if(toolMode==0 && e.Key!=Key.R)return false;
            int mode=e.Key==Key.W?1:e.Key==Key.E?2:e.Key==Key.R?3:0;
            if(mode==0)return false;
            if(!e.IsRepeat)SetTool(mode);
            return true;
        }
        private void RememberDraft() {
            if(undoMaps.Count>=64)undoMaps.RemoveAt(0);
            undoMaps.Add(draftMap);redoMaps.Clear();
        }
        private void History(bool redo) {
            var source=redo?redoMaps:undoMaps;
            if(source.Count==0 || draftMap==null)return;
            var before=draftMap;
            try {
                CommitDraft(source.Last(),false,false);
                source.RemoveAt(source.Count-1);(redo?undoMaps:redoMaps).Add(before);
                Txt("ToolValue").Text=redo?D("Повторено","Redone"):D("Отменено","Undone");
                UpdateToolButtons();surface.Focus();
            } catch(Exception ex){ToolError(ex.Message);}
        }
        private void ToolError(string message) {
            Txt("EditState").Text=message;Txt("EditState").ToolTip=message;
            Txt("ToolValue").Text=D("Не применено","Not applied");
        }
        private bool Affected(Row owner,Row row) {
            row=TargetOf(row);
            return owner==row || (owner.Group!=0 && row.Group==owner.Group) ||
                (owner.Entry!=null && row.Entry!=null && row.Entry.parent==owner.Entry.key);
        }
        private ToolDrag StartTransform(Point pt,int axis) {
            var dragInfo=new ToolDrag {Start=pt,Axis=axis,Tangent=handles.Tangent(axis,pt)};
            foreach(var row in new[]{TargetOf(detailPick)}.Concat(additional)) {
                var part=new Moving { Row=row,Initial=ChangeFor(row) };
                part.Change=part.Initial.Copy();
                var inverse=Adjustment(row,part.Initial);inverse.Invert();part.Inverse=inverse;
                foreach(var pair in targets) {
                    var v=pair.Key as ModelVisual3D;
                    if(v!=null && Affected(row,pair.Value))
                        part.Views.Add(new PartView {Visual=v,Before=v.Transform,Solid=pair.Value.Mesh!=0 || VisualTreeHelper.GetParent(v)==Visual("Prefabs")});
                }
                foreach(var pair in actorViews) {
                    Row actor;
                    if(detailEntries.TryGetValue(pair.Key,out actor) && Affected(row,actor))
                        part.Views.Add(new PartView {Visual=pair.Value,Before=pair.Value.Transform,Solid=true});
                }
                dragInfo.Items.Add(part);
            }
            dragInfo.Shared=dragInfo.Items.Count>1 && UseGroupPivot;
            dragInfo.Pivot=dragInfo.Shared?MeanPivot(dragInfo.Items.Select(i=>PivotOf(i.Row))):PivotOf(dragInfo.Items[0].Row);
            return dragInfo;
        }
        private bool BeginDrag(Point p) {
            if(!CanTransform() || toolMode==0 || orbiting || panning)return false;
            int axis=handles.Hit(p);
            if(axis<0)return false;
            toolDrag=StartTransform(p,axis);
            if(!surface.CaptureMouse()){toolDrag=null;return false;}
            toolDrag.Projection=new SceneGizmo();
            var pose=toolDrag.Shared?new MapChange():toolDrag.Items[0].Initial;
            toolDrag.Projection.Place(toolMode,toolDrag.Pivot,Element<PerspectiveCamera>("SceneCamera"),
                viewport.RenderSize,Enumerable.Empty<Point3D>(),pose.angle,pose.tiltX,pose.tiltZ);
            handles.Highlight(axis);
            return true;
        }
        private static double RoundStep(double n,double step) {return Math.Round(n/step,MidpointRounding.AwayFromZero)*step;}
        private static double Angle(double n) {return n%360;}
        private Matrix3D Delta(Moving item) {
            var m=item.Inverse;m.Append(Adjustment(item.Row,item.Change));return m;
        }
        private void Translate(Moving item,Vector3D by) {
            var c=item.Change;
            var p=toolDrag.Shared?toolDrag.Pivot:PivotOf(item.Row);
            if(GridSnap)by=GridDelta(p,by,toolDrag.Axis);
            c.x+=by.X;c.y+=by.Y;c.z-=by.Z;
        }

        private string ExtraTransform(MapChange c) {
            if(c==null || (c.tiltX==0 && c.tiltZ==0 && c.stretchX==1 && c.stretchY==1 && c.stretchZ==1))return "";
            return "\nX "+Number(c.tiltX)+"°   Z "+Number(c.tiltZ)+"°\n"+ScaleText(c);
        }
        private string ScaleText(MapChange c) {
            return "X ×"+Number(c.scale*c.stretchX)+"  Y ×"+Number(c.scale*c.stretchY)+"  Z ×"+Number(c.scale*c.stretchZ);
        }
        private void ResizeItem(MapChange c,double distance,int axis) {
            double value=axis==0?c.scale:axis==1?c.stretchX:axis==2?c.stretchY:c.stretchZ;
            value*=Math.Exp(distance/140);
            if(GridSnap)value=RoundStep(value,scaleStep);
            double min=axis==0?Math.Min(c.stretchX,Math.Min(c.stretchY,c.stretchZ)):c.scale;
            double max=axis==0?Math.Max(c.stretchX,Math.Max(c.stretchY,c.stretchZ)):c.scale;
            value=Math.Max(.01/Math.Min(min,1),Math.Min(100/Math.Max(max,1),value));
            if(axis==0)c.scale=value;
            else if(axis==1)c.stretchX=value;
            else if(axis==2)c.stretchY=value;
            else c.stretchZ=value;
        }
        private void RotateItem(MapChange c,double degrees,int axis) {
            double value=(axis==1?c.tiltX:axis==2?c.angle:c.tiltZ)+degrees;
            value=Angle(GridSnap?RoundStep(value,turnStep):value);
            if(axis==1)c.tiltX=value;
            else if(axis==2)c.angle=value;
            else c.tiltZ=value;
        }
        // A rotated bounding box can have empty corners below the actual model.
        // Measure the lowest transformed vertex once per translation gesture.
        private static double LowestPoint(Model3D model,Matrix3D parent) {
            var m=model.Transform.Value;m.Append(parent);
            var group=model as Model3DGroup;
            double y=double.PositiveInfinity;
            if(group!=null) {
                foreach(var child in group.Children)y=Math.Min(y,LowestPoint(child,m));
            } else {
                var part=model as GeometryModel3D;
                var mesh=part==null?null:part.Geometry as MeshGeometry3D;
                if(mesh!=null)foreach(var v in mesh.Positions)
                    y=Math.Min(y,v.X*m.M12+v.Y*m.M22+v.Z*m.M32+m.OffsetY);
            }
            return y;
        }
        // Cast against loaded scene meshes only. Ignore helpers, actors, steep
        // sides, and every member of the selection including alternate LODs.
        private bool SnapBase(Moving item,ToolDrag gesture) {
            if(studying)return false;
            var delta=Delta(item);
            var p=delta.Transform(item.Row.Center);
            if(!item.BaseY.HasValue) {
                double lowest=double.PositiveInfinity;
                foreach(var part in item.Views) {
                    if(!part.Solid || part.Visual.Content==null)continue;
                    lowest=Math.Min(lowest,LowestPoint(part.Visual.Content,part.Before.Value));
                }
                item.BaseY=double.IsInfinity(lowest)?item.Row.Center.Y:lowest;
            }
            double bottom=item.BaseY.Value+item.Change.y-item.Initial.y;
            var origin=new Point3D(p.X,bottom+.5,p.Z);
            double nearest=double.PositiveInfinity;
            VisualTreeHelper.HitTest(Visual("Geometry"),null,hit=>{
                var ray=hit as RayMeshGeometry3DHitTestResult;
                Row row;
                if(ray!=null && ray.DistanceToRayOrigin<nearest && targets.TryGetValue(ray.VisualHit,out row) &&
                    row.Layer=="environment" && row.Mesh!=0 && !gesture.Items.Any(i=>Affected(i.Row,row))) {
                    var v=ray.MeshHit.Positions;
                    var a=v[ray.VertexIndex1];
                    var n=Vector3D.CrossProduct(row.World.Transform(v[ray.VertexIndex2]-a),row.World.Transform(v[ray.VertexIndex3]-a));
                    if(Math.Abs(n.Y)>n.Length*.5)nearest=ray.DistanceToRayOrigin;
                }
                return HitTestResultBehavior.Continue;
            },new RayHitTestParameters(origin,new Vector3D(0,-1,0)));
            if(double.IsInfinity(nearest))return false;
            item.Change.y+=Offset(.5,nearest);
            return true;
        }
        private string NoSurface {get{return D("Под объектом нет видимой поверхности","No visible surface below selection");}}
        private void DropToFloor() {
            if(!CanTransform() || studying || toolDrag!=null)return;
            var gesture=StartTransform(new Point(),0);
            if(!gesture.Items.All(i=>SnapBase(i,gesture))) {Txt("ToolValue").Text=NoSurface;return;}
            if(gesture.Items.Any(i=>i.Change.y!=i.Initial.y))SaveGesture(gesture);
            surface.Focus();
        }
        // WPF row vectors. Compose the world turn after the current Z, X, Y
        // orientation, then recover the editor's three Unity angles.
        private static void RotateAboutWorld(MapChange c,int axis,double degrees) {
            if(axis==2){c.angle=Angle(c.angle+degrees);return;}
            var m=Matrix3D.Identity;
            m.Rotate(new Quaternion(SceneGizmo.World[3],-c.tiltZ));
            m.Rotate(new Quaternion(SceneGizmo.World[1],-c.tiltX));
            m.Rotate(new Quaternion(SceneGizmo.World[2],-c.angle));
            m.Rotate(new Quaternion(SceneGizmo.World[axis],-degrees));
            double rad=180/Math.PI;
            c.tiltX=Math.Asin(Math.Max(-1,Math.Min(1,m.M32)))*rad;
            bool locked=Math.Abs(m.M32)>1-1e-12;
            c.angle=(locked?Math.Atan2(m.M13,m.M11):Math.Atan2(-m.M31,m.M33))*rad;
            c.tiltZ=locked?0:Math.Atan2(m.M12,m.M22)*rad;
        }
        private static void OrbitMember(MapChange change,Point3D point,Point3D pivot,int mode,int axis,double amount) {
            var m=Matrix3D.Identity;
            if(mode==2) {
                m.RotateAt(new Quaternion(SceneGizmo.World[axis],-amount),pivot);
                RotateAboutWorld(change,axis,amount);
            } else {
                m.ScaleAt(new Vector3D(axis==0 || axis==1?amount:1,axis==0 || axis==2?amount:1,axis==0 || axis==3?amount:1),pivot);
                if(axis==0)change.scale*=amount;
                else if(axis==1)change.stretchX*=amount;
                else if(axis==2)change.stretchY*=amount;
                else change.stretchZ*=amount;
            }
            var shift=m.Transform(point)-point;
            change.x+=shift.X;change.y+=shift.Y;change.z-=shift.Z;
        }
        private void DragTo(Point point) {
            var drag=toolDrag;
            var d=point-drag.Start;
            if(!drag.Moved && d.Length<2)return;
            drag.Moved=true;drag.Valid=d.Length>=2;
            var axis=drag.Axis;
            var projection=drag.Projection;
            labels.Visibility=Visibility.Hidden;
            Element<ModelVisual3D>("ObjectHighlight").Content=null;
            handles.SnapCandidates.Clear();
            Point3D? vertex=toolMode==1 && drag.Valid && VertexSnap?VertexAt(point,drag):null;
            if(Environment.GetEnvironmentVariable("SVS_SCENE_TEST")=="1")
                AutomationProperties.SetItemStatus(Element<CheckBox>("DetailVertexSnap"),String.Join(";",handles.SnapCandidates.Select(v=>Number(v.X)+","+Number(v.Y))));
            double amount=0;
            if(drag.Shared && toolMode==2){
                amount=(d*drag.Tangent)*.65;
                if(GridSnap)amount=RoundStep(amount,turnStep);
            }else if(drag.Shared && toolMode==3){
                var direction=axis==0?new Vector(1,-1):projection.Handle(axis)-projection.Origin;
                direction.Normalize();
                amount=Math.Exp((d*direction)/140);
                if(GridSnap)amount=RoundStep(amount,scaleStep);
                foreach(var part in drag.Items){
                    var c=part.Initial;
                    double lo=axis==0?c.scale:axis==1?c.stretchX:axis==2?c.stretchY:c.stretchZ;
                    double hi=lo;
                    if(axis==0){
                        lo*=Math.Min(1,Math.Min(c.stretchX,Math.Min(c.stretchY,c.stretchZ)));
                        hi*=Math.Max(1,Math.Max(c.stretchX,Math.Max(c.stretchY,c.stretchZ)));
                    }else{lo*=Math.Min(1,c.scale);hi*=Math.Max(1,c.scale);}
                    amount=Math.Max(.01/lo,Math.Min(100/hi,amount));
                }
            }
            foreach(var item in drag.Items) {
                var c=item.Change=item.Initial.Copy();
                if(d.Length>=2) {
                    if(toolMode==1) {
                        if(vertex.HasValue){
                            var shift=vertex.Value-drag.Pivot;
                            if(axis==0 || axis==1)c.x+=shift.X;
                            if(axis==0 || axis==2)c.y+=shift.Y;
                            if(axis==0 || axis==3)c.z-=shift.Z;
                        }else{
                            Translate(item,axis==0?projection.Plane(d):SceneGizmo.World[axis]*projection.Along(axis,d));
                            if(!BypassSnap && Follow && !studying && axis!=2 && !SnapBase(item,drag))drag.Valid=false;
                        }
                    } else if(drag.Shared)OrbitMember(c,PivotOf(item.Row),drag.Pivot,toolMode,axis,amount);
                    else if(toolMode==2)RotateItem(c,(d*drag.Tangent)*.65,axis);
                    else {
                        var unit=axis==0?new Vector(1,-1):projection.Handle(axis)-projection.Origin;
                        unit.Normalize();ResizeItem(c,d*unit,axis);
                    }
                }
                var delta=Delta(item);
                foreach(var part in item.Views) {
                    var m=part.Before.Value;m.Append(delta);
                    part.Visual.Transform=new MatrixTransform3D(m);
                }
            }
            PaintGpu(true);
            var active=drag.Items[0];var change=active.Change;
            var moved=drag.Items.Select(i=>Delta(i).Transform(PivotOf(i.Row))).ToArray();
            var p=drag.Shared?MeanPivot(moved):moved[0];
            handles.Place(toolMode,p,Element<PerspectiveCamera>("SceneCamera"),viewport.RenderSize,
                moved.Skip(drag.Shared?0:1),drag.Shared?0:change.angle,drag.Shared?0:change.tiltX,drag.Shared?0:change.tiltZ);
            handles.Snapped=drag.Valid && (GridSnap || vertex.HasValue);
            if(Environment.GetEnvironmentVariable("SVS_SCENE_TEST")=="1")
                AutomationProperties.SetItemStatus(Btn("SnapNow"),vertex.HasValue?"vertex":BypassSnap?"bypass":GridSnap?"grid":"free");
            Txt("ToolValue").Text=!drag.Valid?(d.Length<2?"":NoSurface):toolMode==3?ScaleText(change):
                toolMode==2?"X "+Number(change.tiltX)+"°  Y "+Number(change.angle)+"°  Z "+Number(change.tiltZ)+"°":
                (vertex.HasValue?D("Вершина · ","Vertex · "):"")+"X "+Number(p.X+location.center["x"])+"  Y "+Number(p.Y+location.center["y"])+"  Z "+Number(location.center["z"]-p.Z);
        }
        private void SaveGesture(ToolDrag drag) {
            var next=NextDraft();
            foreach(var item in drag.Items)next.changes[EditKey(item.Row)]=item.Change;
            keepSelection=true;
            try {
                CommitDraft(next,true,false);
                Txt("ToolValue").Text=D("Сохранено","Saved")+" · "+drag.Items.Count;
            } catch(Exception ex){ToolError(ex.GetBaseException().Message);}
            finally {keepSelection=false;}
        }
        private void EndPreview() {
            handles.SnapCandidates.Clear();
            var drag=toolDrag;toolDrag=null;
            foreach(var item in drag.Items)foreach(var part in item.Views)part.Visual.Transform=part.Before;
            if(surface.IsMouseCaptured)surface.ReleaseMouseCapture();
            labels.Visibility=Visibility.Visible;
            handles.Highlight(-1);Txt("ToolValue").Text="";
            RefreshHandles();
            if(drag.Moved){DrawZones();RefreshLabels();}
            QueueDetail();
        }
        private bool CancelDrag() {
            if(toolDrag==null)return false;
            EndPreview();return true;
        }
        private void FinishDrag() {
            var drag=toolDrag;
            if(drag==null)return;
            var message=Txt("ToolValue").Text;
            EndPreview();
            if(drag.Moved && drag.Valid)SaveGesture(drag);
            else Txt("ToolValue").Text=message;
        }
    }
}

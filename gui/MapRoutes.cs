using System;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using System.Windows;
using System.Windows.Automation;
using System.Windows.Controls;
using System.Windows.Media;
using System.Windows.Media.Media3D;
using Row = Svs.ModManager.DetailScene.Row;

namespace Svs.ModManager
{
    internal sealed partial class ScenePlacement
    {
        public sealed class RouteData {
            public int direction,flags;
            public double speed,maximum;
            public double[][] points;
        }
        private bool movingWaypoint,loadingRoute;
        private ComboBox Waypoints {get{return Element<ComboBox>("DetailRouteList");}}
        private ComboBox RouteMode {get{return Element<ComboBox>("DetailRouteMode");}}
        private CheckBox RouteLoop {get{return Element<CheckBox>("DetailRouteLoop");}}
        private CheckBox RouteCurve {get{return Element<CheckBox>("DetailRouteCurve");}}
        private void InitRoutes(){
            Element<Expander>("DetailRoute").Header=D("Маршрут и движение","Route and movement");
            RouteMode.ItemsSource=new[]{D("Туда и обратно","Back and forth"),D("Вперёд","Forward"),D("Назад по маршруту","Reverse")};
            RouteLoop.Content=D("Кольцо","Loop");RouteCurve.Content=D("Сглаживание","Curve");
            AutomationProperties.SetName(RouteMode,D("Направление","Direction"));
            AutomationProperties.SetName(Waypoints,D("Точка маршрута","Waypoint"));
            Txt("RouteLocal").Text=D("Координаты от начала маршрута · X, Y, Z","Locator coordinates · X, Y, Z");
            foreach(var axis in new[]{"X","Y","Z"})AutomationProperties.SetName(Input("Route"+axis),axis);
            Btn("RouteSave").Content=D("Сохранить","Save");
            Btn("RoutePick").Content=D("На карту","Pick on map");
            Btn("RouteInsert").Content=D("+ Точка","+ Point");
            Btn("RouteDelete").Content=D("Удалить точку","Remove point");
            Btn("RouteFocus").Content=D("В фокус","Focus");
            Btn("RouteReset").Content=D("Сбросить","Reset");
            Btn("RouteSave").Click+=delegate {ChangeRoute("save");};
            Btn("RouteInsert").Click+=delegate {ChangeRoute("insert");};
            Btn("RouteDelete").Click+=delegate {ChangeRoute("delete");};
            Btn("RouteReset").Click+=delegate {ChangeRoute("reset");};
            Btn("RoutePick").Click+=delegate {
                if(CancelWaypoint())return;
                CancelInstance();movingWaypoint=true;
                Txt("RouteMessage").Text=D("Щёлкните по полу. Esc — отменить.","Click the floor. Esc to cancel.");
            };
            Btn("RouteFocus").Click+=delegate {
                if(detailPick==null || Waypoints.SelectedIndex<0)return;
                focus=WaypointPosition(detailPick,RouteFor(detailPick).points[Waypoints.SelectedIndex]);
                zoom=9/CameraDistance();pitch=44;Camera();
            };
            Waypoints.SelectionChanged+=delegate {if(!loadingRoute)ShowWaypoint();};
        }
        private bool CancelWaypoint(){
            if(!movingWaypoint)return false;
            movingWaypoint=false;Txt("RouteMessage").Text="";return true;
        }
        private bool PlaceWaypoint(Point screen){
            if(!movingWaypoint)return false;
            var hit=SupportAt(screen);
            if(!hit.HasValue || detailPick==null || !detailPick.World.HasInverse)return true;
            CancelWaypoint();
            var inverse=detailPick.World;inverse.Invert();
            var p=inverse.Transform(hit.Value);
            Input("RouteX").Text=ValueText(p.X);Input("RouteY").Text=ValueText(p.Y);Input("RouteZ").Text=ValueText(p.Z);
            ChangeRoute("save");
            return true;
        }
        private RouteData RouteFor(Row row){
            RouteData value;
            return draftMap!=null && draftMap.routes.TryGetValue(EditKey(row),out value)?value:row.Locator.route;
        }
        private void ValidateRoutes(MapDraft draft){
            if(draft.routes==null)throw new InvalidDataException("Map routes");
            foreach(var entry in draft.routes){
                Row row;var r=entry.Value;
                if(!detailEntries.TryGetValue(entry.Key,out row) || row.Locator==null || row.Locator.route==null ||
                    r==null || r.points==null || r.flags<0 || r.flags>3 || r.direction<0 || r.direction>2)
                    throw new InvalidDataException("Map route "+entry.Key);
                bool loop=(r.flags&1)!=0;
                if(!(r.speed>=(row.Layer=="enemy"?0:.01) && r.maximum>=r.speed && r.maximum<=100))
                    throw new InvalidDataException(D("Вторая скорость должна быть не ниже первой. Максимум 100 м/с.","The second speed must be at least the first. Limit 100 m/s."));
                if(r.points.Length<(loop?3:2) || r.points.Length>256)
                    throw new InvalidDataException(D("Нужны 2–256 точек, для кольца минимум 3.","Use 2–256 points, at least 3 for loops."));
                if(r.points.Any(p=>p==null || p.Length!=3 || !p.All(n=>Math.Abs(n)<=200000)))
                    throw new InvalidDataException("XYZ");
                for(int i=loop?0:1;i<r.points.Length;i++){
                    var a=r.points[i];var b=r.points[(i+r.points.Length-1)%r.points.Length];
                    if((new Point3D(a[0],a[1],a[2])-new Point3D(b[0],b[1],b[2])).Length<.01)
                        throw new InvalidDataException(D("Точки слишком близко.","Waypoints too close together."));
                }
            }
        }
        private void ShowRoute(Row row){
            CancelWaypoint();
            var panel=Element<Expander>("DetailRoute");
            if(row.Locator==null || row.Locator.route==null || row.Zone!=null || draftMap==null){
                panel.Visibility=Visibility.Collapsed;return;
            }
            loadingRoute=true;
            var route=RouteFor(row);
            panel.Visibility=Visibility.Visible;
            RouteMode.SelectedIndex=route.direction;
            RouteLoop.IsChecked=(route.flags&1)!=0;RouteCurve.IsChecked=(route.flags&2)!=0;
            Txt("RouteSpeeds").Text=row.Locator.subtype=="enemy"?D("Патруль и погоня · м/с, 0 — из игры","Patrol and chase · m/s, 0 uses game value"):
                D("Скорость от и до · м/с","Min and max speed · m/s");
            Input("RouteMin").Text=ValueText(route.speed);
            Input("RouteMax").Text=ValueText(route.maximum);
            AutomationProperties.SetName(Input("RouteMin"),Txt("RouteSpeeds").Text+" 1");
            AutomationProperties.SetName(Input("RouteMax"),Txt("RouteSpeeds").Text+" 2");
            Btn("RouteReset").IsEnabled=draftMap.routes.ContainsKey(EditKey(row));
            Waypoints.ItemsSource=Enumerable.Range(1,route.points.Length).Select(i=>D("Точка ","Point ")+i+" / "+route.points.Length).ToArray();
            Waypoints.SelectedIndex=route.points.Length==0?-1:0;
            loadingRoute=false;ShowWaypoint();
        }
        private void ShowWaypoint(){
            CancelWaypoint();
            int i=Waypoints.SelectedIndex;
            foreach(string key in new[]{"RouteSave","RouteFocus","RouteDelete","RoutePick"})Btn(key).IsEnabled=i>=0;
            var p=i<0?new double[3]:RouteFor(detailPick).points[i];
            for(int j=0;j<3;j++){
                var input=Input("Route"+"XYZ"[j]);input.Text=ValueText(p[j]);input.IsEnabled=i>=0;
            }
            Txt("RouteMessage").Text=i<0?D("Нажмите «+ Точка», чтобы создать путь из двух точек.","Use + Point to start a two-point path."):
                D("Линии соединяют опорные точки.","Lines connect control points.");
            if(detail!=null && detailPick!=null){DrawZones();QueueDetail();}
        }
        private void ChangeRoute(string command){
            CancelWaypoint();
            var row=detailPick;
            if(row==null || row.Locator==null || row.Locator.route==null || draftError!=null)return;
            try{
                var next=NextDraft();string key=EditKey(row);
                int i=Waypoints.SelectedIndex;
                if(command=="reset")next.routes.Remove(key);
                else{
                    var points=RouteFor(row).points.ToList();
                    if(command=="delete")points.RemoveAt(i);
                    else{
                        if(i>=0)points[i]=new[]{"X","Y","Z"}.Select(axis=>ReadCoordinate("Route"+axis,-200000,200000)).ToArray();
                        if(command=="insert"){
                            if(i<0){points.Add(new double[3]);i=0;}
                            var p=(double[])points[i].Clone();
                            if(i+1<points.Count)for(int j=0;j<3;j++)p[j]=(p[j]+points[i+1][j])*.5;
                            else p[0]+=2;
                            points.Insert(++i,p);
                        }
                    }
                    next.routes[key]=new RouteData{direction=RouteMode.SelectedIndex,
                        flags=(RouteLoop.IsChecked==true?1:0)+(RouteCurve.IsChecked==true?2:0),
                        speed=ReadCoordinate("RouteMin",0,100),maximum=ReadCoordinate("RouteMax",0,100),points=points.ToArray()};
                }
                CommitDraft(next,true,false);
                Waypoints.SelectedIndex=Math.Min(i,Waypoints.Items.Count-1);
                Txt("RouteMessage").Text=D("Точек сохранено · ","Saved points · ")+Waypoints.Items.Count;
            }catch(Exception ex){Txt("RouteMessage").Text=ex.GetBaseException().Message;}
        }
        private static Point3D WaypointPosition(Row row,double[] p){
            return row.World.Transform(new Point3D(p[0],p[1],p[2]));
        }
        private void DrawRoute(Model3DGroup halo){
            var row=detailPick;
            if(row==null || row.Locator==null || row.Locator.route==null || row.Zone!=null || studying)return;
            var r=RouteFor(row);
            var mesh=new MeshGeometry3D();
            var path=r.points.Select(p=>WaypointPosition(row,p)+new Vector3D(0,.14,0)).ToArray();
            for(int i=0;i<path.Length;i++){
                var a=path[i];
                halo.Children.Add(Ring(a.X,-a.Z,i==Waypoints.SelectedIndex?.39:.22,.09,i==Waypoints.SelectedIndex?Brushes.Gold:Brushes.Cyan,(x,z)=>a.Y));
                if(i==path.Length-1 && (r.flags&1)==0)break;
                var b=path[(i+1)%path.Length];
                var side=Vector3D.CrossProduct(b-a,new Vector3D(0,1,0));
                if(side.Length<.001)side=new Vector3D(1,0,0);
                side.Normalize();side*=.045;
                int first=mesh.Positions.Count;
                foreach(var v in new[]{a-side,b-side,a+side,b+side})mesh.Positions.Add(v);
                foreach(int idx in new[]{0,1,2,2,1,3})mesh.TriangleIndices.Add(first+idx);
            }
            if(mesh.Positions.Count>0){
                var ink=new EmissiveMaterial(Brushes.Cyan);
                halo.Children.Add(new GeometryModel3D(mesh,ink){BackMaterial=ink});
            }
        }
    }
}

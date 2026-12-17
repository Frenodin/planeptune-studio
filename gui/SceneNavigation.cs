using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.Linq;
using System.Windows;
using System.Windows.Automation;
using System.Windows.Controls;
using System.Windows.Input;
using System.Windows.Media.Media3D;
using System.Windows.Threading;
using Row = Svs.ModManager.DetailScene.Row;

namespace Svs.ModManager
{
    internal sealed partial class ScenePlacement
    {
        private bool studying, flight;
        private double speed = 4;
        private readonly HashSet<Key> movement = new HashSet<Key>();
        private readonly Stopwatch travel = new Stopwatch();
        private DispatcherTimer motion;
        private SceneLabels labels;
        private bool Signs { get {return Element<CheckBox>("DetailSigns").IsChecked==true;} }
        private void InitNavigation() {
            labels=new SceneLabels();
            Element<Grid>("DetailOverlay").Children.Add(labels);
            var mode=Element<ComboBox>("DetailMode");
            mode.ItemsSource=new[]{D("Орбита","Orbit"),D("Свободный полёт","Free flight")};
            mode.SelectedIndex=0;
            mode.SelectionChanged+=delegate {
                flight=mode.SelectedIndex==1;NavigationHint();surface.Focus();
                if(detail!=null)UpdateNavigation(Element<PerspectiveCamera>("SceneCamera"));
            };
            Txt("SpeedCaption").Text=D("Скорость","Speed");
            var rate=Element<Slider>("DetailSpeed");
            rate.ValueChanged+=delegate {speed=4*Math.Pow(2,rate.Value);ShowRate();};
            ShowRate();
            var tags=Element<CheckBox>("DetailTags");
            tags.Content=D("Подписи","Labels");
            RoutedEventHandler toggleTags=delegate {RefreshLabels();surface.Focus();};
            tags.Checked+=toggleTags;tags.Unchecked+=toggleTags;
            var signs=Element<CheckBox>("DetailSigns");
            signs.Content=D("Условные модели","Editor models");
            signs.ToolTip=D("Показывать модели редактора для точек без собственной геометрии.","Show editor models for points without geometry.");
            RoutedEventHandler toggleSigns=delegate {DrawObjectMarkers();QueueDetail();surface.Focus();};
            signs.Checked+=toggleSigns;signs.Unchecked+=toggleSigns;
            Btn("Study").Click+=delegate {
                if(EndStudy() || detailPick==null)return;
                CancelInstance();studying=true;additional.Clear();StudyCaption();UpdateToolButtons();InstanceButtons();RefreshHandles();
                mode.SelectedIndex=0;
                UpdateLayers();FocusDetail();
            };
            StudyCaption();
            motion=new DispatcherTimer(DispatcherPriority.Input) {Interval=TimeSpan.FromMilliseconds(16)};
            motion.Tick+=delegate {
                double dt=Math.Min(.08,travel.Elapsed.TotalSeconds);travel.Restart();
                if(!window.IsActive || detail==null || !surface.IsKeyboardFocusWithin){StopTravel();return;}
                var camera=Element<PerspectiveCamera>("SceneCamera");
                var f=camera.LookDirection;f.Normalize();
                var right=Vector3D.CrossProduct(f,new Vector3D(0,1,0));right.Normalize();
                var v=f*Axis(Key.W,Key.S)+right*Axis(Key.D,Key.A)+new Vector3D(0,Axis(Key.E,Key.Q),0);
                if(v.LengthSquared<.001)return;
                v.Normalize();focus+=v*speed*Gear()*dt;Camera();
            };
            OnWindowKeyDown(delegate(object sender,KeyEventArgs e) {
                if(routeStop!=null || Element<DockPanel>("DetailTourBar").IsKeyboardFocusWithin)return;
                if(!detailed || detail==null || Keyboard.FocusedElement is TextBox || Keyboard.FocusedElement is ComboBox ||
                    Element<Grid>("MapFinder").IsVisible || (Keyboard.Modifiers&ModifierKeys.Alt)!=0)return;
                if(!readOnly && ToolShortcut(e)){e.Handled=true;return;}
                if(e.Key==Key.F){if(!e.IsRepeat)FocusDetail();e.Handled=true;return;}
                if(e.Key==Key.Tab && surface.IsKeyboardFocusWithin && Keyboard.Modifiers==ModifierKeys.None) {
                    if(!e.IsRepeat)mode.SelectedIndex=flight?0:1;
                    e.Handled=true;return;
                }
                if(toolMode!=0 || Keyboard.Modifiers.HasFlag(ModifierKeys.Control) && e.Key==Key.D)return;
                if(e.Key!=Key.W && e.Key!=Key.S && e.Key!=Key.A && e.Key!=Key.D && e.Key!=Key.Q && e.Key!=Key.E)return;
                surface.Focus();
                if(movement.Add(e.Key) && !motion.IsEnabled){travel.Restart();motion.Start();}
                e.Handled=true;
            });
            OnWindowKeyUp(delegate(object s,KeyEventArgs e) {if(movement.Remove(e.Key) && movement.Count==0)StopTravel();});
            OnWindowDeactivated(delegate {StopTravel();});
            surface.LostKeyboardFocus+=delegate {StopTravel();};
        }
        private int Axis(Key a,Key b) {return (movement.Contains(a)?1:0)-(movement.Contains(b)?1:0);}
        private double Gear() {return (Keyboard.Modifiers&ModifierKeys.Control)!=0?.15:(Keyboard.Modifiers&ModifierKeys.Shift)!=0?4:1;}
        private void ShowRate(){Txt("Rate").Text=Number(speed)+D(" м/с"," m/s");}
        private void StopTravel(){motion.Stop();movement.Clear();travel.Reset();}
        private void NavigationHint() {
            if(toolMode!=0){ToolHint();return;}
            Element<TextBlock>("SceneControls").Text=(flight?D("ПКМ · взгляд    Колесо · вперёд / назад","RMB · look    Wheel · dolly"):
                D("ПКМ · орбита    Колесо · масштаб","RMB · orbit    Wheel · zoom"))+
                D("    СКМ · сдвиг    WASD · полёт    Q / E · высота    Ctrl · точно    Shift · быстрее    F · фокус    Tab · режим",
                  "    MMB · pan    WASD · move    Q / E · height    Ctrl · precise    Shift · faster    F · focus    Tab · mode");
        }
        private void StudyCaption() {
            Btn("Study").Content=studying?D("Вернуть сцену · Esc","Show scene · Esc"):D("Осмотреть отдельно","Inspect alone");
        }
        private void ResetNavigation() {
            StopTravel();studying=false;StudyCaption();Btn("Study").IsEnabled=false;
            labels.Clear();
            Element<PerspectiveCamera>("SceneCamera").NearPlaneDistance=.05;
            AutomationProperties.SetHelpText(surface,"");
            AutomationProperties.SetItemStatus(surface,"");
        }
        private bool EndStudy() {
            if(!studying)return false;
            studying=false;StudyCaption();UpdateToolButtons();InstanceButtons();UpdateLayers();return true;
        }
        private bool StudyMember(MapObjectInfo entry) {
            var o=detailPick==null?null:detailPick.Entry;
            return o!=null && (o==entry || entry.parent==o.key);
        }
        private void FrameSelection(Row row,ref double distance) {
            Rect3D box=Rect3D.Empty;
            if(row.Entry!=null) {
                foreach(var pair in actorViews) {
                    MapObjectInfo o;
                    if(objects.TryGetValue(pair.Key,out o) && StudyMember(o))
                        box.Union(pair.Value.Transform.TransformBounds(pair.Value.Content.Bounds));
                }
                foreach(ModelVisual3D v in Visual("Prefabs").Children)
                    if(targets[v]==row)box.Union(v.Transform.TransformBounds(v.Content.Bounds));
                foreach(ModelVisual3D v in Visual("Symbols").Children)
                    if(targets[v]==row)box.Union(v.Transform.TransformBounds(v.Content.Bounds));
            }
            double aspect=viewport.ActualWidth/Math.Max(1,viewport.ActualHeight);
            double fit=1.25*Math.Max(1,aspect)/Math.Tan(24*Math.PI/180);
            if(row.Layer=="rail" && !box.IsEmpty) {
                var first=Visual("Prefabs").Children.Cast<ModelVisual3D>().FirstOrDefault(v=>targets[v]==row);
                if(first!=null && !studying)box=first.Transform.TransformBounds(first.Content.Bounds);
            }
            if(!box.IsEmpty && row.Layer!="skit_event") {
                focus=new Point3D(box.X+box.SizeX*.5,box.Y+box.SizeY*.5,box.Z+box.SizeZ*.5);
                distance=Math.Max(.45,Math.Max(box.SizeX,Math.Max(box.SizeY,box.SizeZ))*.5*fit);
                if(row.Layer=="enemy" && !studying)distance=Math.Max(11,distance);
            } else if(row.Renderer!=0 || row.Mesh!=0) {
                distance=Math.Max(.35,row.Radius*fit);
            } else if(row.Zone==null && row.Layer!="skit_event") {
                if(row.Entry!=null)focus=row.Center+new Vector3D(0,.62,0);
                distance=row.Layer=="enemy"?12:4;
            }
            if(studying && row.Layer=="skit_event"){focus=row.Center+new Vector3D(0,.8,0);distance=4;}
        }
        private void RotateOrPan(Point pt) {
            var camera=Element<PerspectiveCamera>("SceneCamera");
            var f=camera.LookDirection;
            double distance=f.Length;
            f.Normalize();
            double precise=(Keyboard.Modifiers&ModifierKeys.Control)!=0?.22:1;
            var delta=pt-drag;drag=pt;
            if(panning) {
                var right=Vector3D.CrossProduct(f,new Vector3D(0,1,0));right.Normalize();
                var up=Vector3D.CrossProduct(right,f);
                focus+=(up*delta.Y-right*delta.X)*(precise*2*distance*Math.Tan(Math.PI/180*camera.FieldOfView/2)/Math.Max(1,viewport.ActualWidth));
            } else {
                yaw-=delta.X*.24*precise;
                pitch=Math.Max(-89.9,Math.Min(89.9,pitch+delta.Y*.24*precise));
                if(flight) {
                    double a=yaw*Math.PI/180,b=pitch*Math.PI/180;
                    focus=camera.Position-new Vector3D(Math.Sin(a)*Math.Cos(b),Math.Sin(b),Math.Cos(a)*Math.Cos(b))*distance;
                }
            }
            Camera();
        }
        private void DetailWheel(MouseWheelEventArgs e) {
            var camera=Element<PerspectiveCamera>("SceneCamera");
            var f=camera.LookDirection;double distance=f.Length;f.Normalize();
            double amount=e.Delta/120.0*Gear();
            if(flight)focus+=f*speed*.18*amount;
            else {
                double next=Math.Max(.09,Math.Min(Math.Max(500,CameraDistance()*2.4),distance*Math.Pow(.84,amount)));
                zoom=next/CameraDistance();
            }
            Camera();e.Handled=true;
        }
        private void UpdateNavigation(PerspectiveCamera camera) {
            if(detail==null)return;
            camera.NearPlaneDistance=camera.LookDirection.Length<2?.008:.05;
            PaintGpu(false);
            labels.View(camera);
            RefreshHandles();
            AutomationProperties.SetItemStatus(surface,(flight?"fly":"orbit")+"|"+(studying?"solo":"map")+"|"+
                camera.Position.ToString(System.Globalization.CultureInfo.InvariantCulture)+"|"+camera.LookDirection.Length.ToString(System.Globalization.CultureInfo.InvariantCulture));
        }
    }
}

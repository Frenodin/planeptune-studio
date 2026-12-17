using System;
using System.Collections.Generic;
using System.Linq;
using System.Windows;
using System.Windows.Controls;
using System.Windows.Input;
using System.Windows.Media;
using System.Windows.Media.Media3D;
using System.Windows.Threading;

namespace Svs.ModManager {
    internal sealed partial class ModelPreview {
        private sealed class BodySettings{
            public double height=1.8,radius=.25;
            public static BodySettings Read(string game){
                var parts=game.Split('|');
                if(parts.Length!=2)return new BodySettings();
                var path=System.IO.Path.ChangeExtension(parts[0],parts[1].Split(':')[0]+".svsnav");
                if(!System.IO.File.Exists(path))return new BodySettings();
                using(var f=System.IO.File.OpenRead(path))
                using(var z=new System.IO.Compression.ZipArchive(f,System.IO.Compression.ZipArchiveMode.Read)){
                    var meta=z.GetEntry("nav.json");
                    if(meta==null || meta.Length>=65536)throw new System.IO.InvalidDataException("NavMesh");
                    using(var r=new System.IO.StreamReader(meta.Open())){
                        var result=new System.Web.Script.Serialization.JavaScriptSerializer().Deserialize<BodySettings>(r.ReadToEnd());
                        if(result==null || !(result.height>=.1 && result.height<=20 && result.radius>=0 && result.radius<=5))
                            throw new System.IO.InvalidDataException("NavMesh");
                        return result;
                    }
                }
            }
        }
        private Point3D? tester;
        private Action<double,double> testStep;
        private Action testUse;
        private void PlayControls(StackPanel panel,ScrollViewer side,WorldObjects doc,
                                  Dictionary<ModelVisual3D,int> markers,Func<Point3D> start,TextBlock hint){
            string playLabel=WL("▶ Проверить на карте · Play Mode","▶ Play Mode");
            var play=new Button{Name="WorldPlay",Content=playLabel,Margin=new Thickness(0,0,0,5)};
            var source=doc;
            bool travelling=false;
            panel.Children.Insert(0,play);
            var view=UI<Viewport3D>("ModelViewport");
            var user=new ModelVisual3D{Content=SceneSymbol.For("npc")};
            var tools=new StackPanel{Margin=new Thickness(12)};
            var leave=new Button{Name="WorldLeave",Content=WL("Вернуться к правке · Esc","Back to editing · Esc")};
            var use=new Button{Name="WorldUse",Content=WL("Взаимодействовать · E","Interact · E"),Margin=new Thickness(0,8,0,5)};
            var restart=new Button{Name="WorldReset",Content=WL("Начать заново","Restart")};
            tools.Children.Add(leave);
            tools.Children.Add(new TextBlock{TextWrapping=TextWrapping.Wrap,Margin=new Thickness(0,12,0,6),Text=WL(
                "WASD или стрелки — движение, Shift — бег. Зажмите ЛКМ для поворота камеры. Проверка событий без записи в проект. Сцены запускаются автоматически.",
                "WASD or arrows to move, Shift to run. Drag to turn. Test events without writing the project. Scenes play automatically.")});
            tools.Children.Add(use);tools.Children.Add(restart);
            var patrolBar=new StackPanel{Margin=new Thickness(0,10,0,0)};
            var choose=new ComboBox{Name="PatrolActor",MinHeight=28};
            var buttons=new WrapPanel{Margin=new Thickness(0,5,0,4)};
            var pause=new Button{Name="PatrolPause",Padding=new Thickness(8,4,8,4)};
            var step=new Button{Name="PatrolStep",Content=WL("Шаг · 1/30 с","Step · 1/30 s"),Margin=new Thickness(4,0,0,0),Padding=new Thickness(8,4,8,4)};
            buttons.Children.Add(pause);buttons.Children.Add(step);
            var follow=new CheckBox{Name="PatrolFollow",Content=WL("Следить за выбранным NPC","Follow selected NPC")};
            var detail=new TextBlock{Name="PatrolStatus",TextWrapping=TextWrapping.Wrap,Margin=new Thickness(0,6,0,3)};
            patrolBar.Children.Add(new TextBlock{Text=WL("Симуляция NPC","NPC simulation"),FontWeight=FontWeights.SemiBold});
            patrolBar.Children.Add(choose);patrolBar.Children.Add(buttons);patrolBar.Children.Add(follow);patrolBar.Children.Add(detail);
            tools.Children.Add(patrolBar);
            var route=new ModelVisual3D();
            var original=new Dictionary<ModelVisual3D,Transform3D>();
            var actorMarkers=new Dictionary<PatrolEngine.Actor,ModelVisual3D>();
            bool paused=false;
            double elapsed=0;
            Action<bool> freeze=value=>{
                paused=value;step.IsEnabled=value;elapsed=0;
                pause.Content=value?WL("Продолжить","Resume"):WL("Пауза","Pause");
            };
            var readout=new TextBlock{TextWrapping=TextWrapping.Wrap,Margin=new Thickness(0,10,0,10)};
            tools.Children.Add(readout);
            var warning=new TextBlock{Name="PlayWarnings",TextWrapping=TextWrapping.Wrap,Foreground=Brushes.DarkOrange,FontWeight=FontWeights.SemiBold};
            tools.Children.Add(warning);
            var feed=new TextBlock{Name="PlayLog",TextWrapping=TextWrapping.Wrap,FontSize=12};
            tools.Children.Add(feed);
            var timer=new DispatcherTimer{Interval=TimeSpan.FromMilliseconds(33)};
            var clock=new System.Diagnostics.Stopwatch();
            Point3D? previous=null;
            double oldZoom=0,oldPitch=0,oldYaw=0,scroll=0;
            bool spin=false;
            Point3D origin=new Point3D();
            var hidden=new HashSet<ModelVisual3D>();
            Func<WorldObject,bool> visible=o=>simulation.active.Contains(o.id) &&
                !((o.kind=="treasure" || o.kind=="destroy_object") && simulation.completed.Contains(o.id));
            Func<WorldObject,Point3D> position=o=>{
                PatrolEngine.Actor a;
                return patrol!=null && patrol.byId.TryGetValue(o.id,out a)?a.TrafficPosition.Point3():new Point3D(o.x,o.y,o.z);
            };
            Func<WorldObject> nearby=()=>doc.entries.Where(o=>visible(o) &&
                (o.logic==null?new[]{"switch","npc","enemy","treasure","warp","destroy_object"}.Contains(o.kind):o.logic.when=="use"))
                .Select(o=>new{obj=o,dist=(tester.Value-position(o)).LengthSquared})
                .Where(o=>o.dist<=4).OrderBy(o=>o.dist).Select(o=>o.obj).FirstOrDefault();
            Action refresh=()=>{
                PlayPending();
                if(!tester.HasValue || simulation==null)return;
                var pos=tester.Value;
                user.Transform=new TranslateTransform3D(pos.X,pos.Y,pos.Z);
                var target=nearby();
                use.IsEnabled=target!=null && !paused && !travelling;
                warning.Text=simulation.unsupported.Count==0?"":WL("Не поддерживается в симуляции\n","Unsupported in this simulation\n")+
                    String.Join("\n",simulation.unsupported.OrderBy(v=>v));
                readout.Text=String.Format("X {0:F2}   Y {1:F2}   Z {2:F2}\n",pos.X,pos.Y,pos.Z)+
                    (target==null?WL("Подойдите к объекту на 2 м.","Move within 2 m of an object."):target.ToString())+
                    "\n"+WL("Инвентарь · ","Inventory · ")+String.Join(", ",simulation.items.Select(p=>"#"+p.Key+" × "+p.Value));
                feed.Text=String.Join("\n",simulation.log.Skip(Math.Max(0,simulation.log.Count-16)));
                var actor=choose.SelectedItem as PatrolEngine.Actor;
                if(actor!=null && patrol!=null){
                    detail.Text=String.Format(WL("Кадр {0} · {1:F2} с\n{2}\nПозиция  {3:F2}  {4:F2}  {5:F2}\nЦель  {6:F2}  {7:F2}  {8:F2}\nТочек пути · {9}",
                        "Frame {0} · {1:F2} s\n{2}\nPosition  {3:F2}  {4:F2}  {5:F2}\nGoal  {6:F2}  {7:F2}  {8:F2}\nWaypoints · {9}"),
                        patrol.frame,patrol.seconds,actor.State,actor.TrafficPosition.x,actor.TrafficPosition.y,actor.TrafficPosition.z,
                        actor.Target.x,actor.Target.y,actor.Target.z,actor.Steps.Count);
                    if(follow.IsChecked==true)pos=actor.TrafficPosition.Point3();
                    route.Content=PatrolPath(actor);
                }
                worldFocus=pos+new Vector3D(0,.8,0);Frame();
            };
            Action<bool> advance=move=>{
                patrol.Step(tester.Value,visible,doc,move);
                foreach(var pair in actorMarkers){
                    var a=pair.Key;
                    if(!a.TrafficActive || a.Movement==0)continue;
                    var pose=Matrix3D.Identity;
                    pose.Scale(new Vector3D(a.Scale,a.Scale,a.Scale));
                    pose.Rotate(new Quaternion(new Vector3D(0,1,0),a.Yaw));
                    pose.Translate(new Vector3D(a.TrafficPosition.x,a.TrafficPosition.y,a.TrafficPosition.z));
                    pair.Value.Transform=new MatrixTransform3D(pose);
                }
            };
            pause.Click+=delegate{freeze(!paused);refresh();};
            step.Click+=delegate{if(paused && tester.HasValue){advance(true);refresh();}};
            choose.SelectionChanged+=delegate{if(tester.HasValue)refresh();};
            follow.Click+=delegate{if(tester.HasValue)refresh();};
            Action sync=()=>{
                foreach(var pair in markers){
                    if(!visible(doc.entries[pair.Value])){
                        if(hidden.Add(pair.Key))view.Children.Remove(pair.Key);
                    }else if(hidden.Remove(pair.Key))view.Children.Insert(3,pair.Key);
                }
                if(climate!=null)ProjectObjects(true);
            };
            Func<Point3D,double,Point3D?> ground=(p,reach)=>{
                double best=reach;
                Point3D? result=null;
                VisualTreeHelper.HitTest(model,null,hit=>{
                    var h=hit as RayMeshGeometry3DHitTestResult;
                    if(h!=null && Math.Abs(h.PointHit.Y-p.Y)<=best){
                        best=Math.Abs(h.PointHit.Y-p.Y);
                        result=new Point3D(p.X,h.PointHit.Y,p.Z);
                    }
                    return HitTestResultBehavior.Continue;
                },new RayHitTestParameters(p+new Vector3D(0,reach+.01,0),new Vector3D(0,-1,0)));
                return result;
            };
            var body=new BodySettings();
            Func<Point3D,bool> covered=p=>{
                bool hitRoof=false;
                foreach(int direction in new[]{1,-1}){
                    var ray=new RayHitTestParameters(p+new Vector3D(0,direction>0?.015:body.height-.001,0),new Vector3D(0,direction,0));
                    VisualTreeHelper.HitTest(model,null,hit=>{
                        var h=hit as RayMeshGeometry3DHitTestResult;
                        if(h!=null && h.PointHit.Y-p.Y>.01 && h.PointHit.Y-p.Y<body.height-.0001){
                            hitRoof=true;return HitTestResultBehavior.Stop;
                        }
                        return HitTestResultBehavior.Continue;
                    },ray);
                    if(hitRoof)break;
                }
                return hitRoof;
            };
            testStep=(x,z)=>{
                if(!tester.HasValue || paused || travelling)return;
                var next=ground(tester.Value+new Vector3D(x,0,z),.55);
                if(!next.HasValue || simulation.Blocked(next.Value.X,next.Value.Y,next.Value.Z,body.height,body.radius) || covered(next.Value))return;
                int before=simulation.log.Count;
                tester=next;
                simulation.Move(next.Value.X,next.Value.Y,next.Value.Z);
                if(simulation.log.Count!=before){sync();advance(false);}
                refresh();
            };
            testUse=async ()=>{
                if(!tester.HasValue || paused || travelling)return;
                var target=nearby();
                if(target==null)return;
                var session=simulation;
                bool done=session.Run(target.id,"use");
                if(!done)session.log.Add(WL("Недоступно · ","Unavailable · ")+target);
                else if(target.kind=="enemy")session.Unsupported(WL("Вход в бой · ","Battle · ")+target);
                else if(target.kind=="warp" && target.pass==null)session.Unsupported(WL("Переход без точки входа","Portal without arrival"));
                sync();advance(false);refresh();
                if(done && session==simulation && target.pass!=null){
                    travelling=true;tools.IsEnabled=false;
                    session.log.Add(WL("Загрузка перехода · ","Loading portal · ")+target.pass);refresh();
                    try{await VisitPortal(target.pass,session);}
                    finally{
                        travelling=false;tools.IsEnabled=true;
                        if(tester.HasValue && session==simulation){clock.Restart();refresh();}
                    }
                }
            };
            use.Click+=delegate{testUse();};
            Action reset=()=>{
                tester=origin;simulation=new WorldSimulation(doc);
                simulation.Move(origin.X,origin.Y,origin.Z);
                elapsed=0;patrol.Reset();
                foreach(var pair in original)pair.Key.Transform=pair.Value;
                sync();advance(false);refresh();
            };
            restart.Click+=delegate{reset();};
            timer.Tick+=delegate{
                double dt=Math.Min(.05,clock.Elapsed.TotalSeconds);clock.Restart();
                if(!window.IsActive || !tester.HasValue || paused || travelling)return;
                if(patrol.actors.Count!=0){
                    elapsed+=dt;
                    bool changed=false;
                    while(elapsed>=1.0/30){advance(true);elapsed-=1.0/30;changed=true;}
                    if(changed)refresh();
                }
                Func<Key,Key,int> down=(a,b)=>Keyboard.IsKeyDown(a)||Keyboard.IsKeyDown(b)?1:0;
                int right=down(Key.D,Key.Right)-down(Key.A,Key.Left),forward=down(Key.W,Key.Up)-down(Key.S,Key.Down);
                if(right==0 && forward==0)return;
                double amount=dt*(Keyboard.Modifiers.HasFlag(ModifierKeys.Shift)?6:3)/Math.Sqrt(right*right+forward*forward);
                double angle=yaw.Value*Math.PI/180;
                testStep(amount*(right*Math.Cos(angle)-forward*Math.Sin(angle)),amount*(-right*Math.Sin(angle)-forward*Math.Cos(angle)));
            };
            play.Click+=async delegate{
                if(model.Content==null || !panel.IsEnabled || travelling || tester.HasValue)return;
                Point3D? spawn;
                try{body=BodySettings.Read(game);spawn=ground(start(),Math.Max(2,viewBounds.SizeY));}
                catch(Exception ex){hint.Text=ex.Message;return;}
                if(!spawn.HasValue){hint.Text=WL("Укажите старт на поверхности правой кнопкой мыши.","Right-click a starting point on the surface.");return;}
                if(covered(spawn.Value) || new WorldSimulation(doc).Blocked(spawn.Value.X,spawn.Value.Y,spawn.Value.Z,body.height,body.radius)){
                    hint.Text=WL("Старт перекрыт. Выберите другую точку.","Start is blocked. Choose a different point.");return;
                }
                panel.IsEnabled=false;
                play.Content=WL("Подготовка маршрутов…","Preparing routes…");
                try{
                    var copy=await System.Threading.Tasks.Task.Run(()=>{
                        var json=new System.Web.Script.Serialization.JavaScriptSerializer{MaxJsonLength=16<<20};
                        var snapshot=json.Deserialize<WorldObjects>(json.Serialize(source));
                        snapshot.Validate(source.world,source.cell);
                        return new{world=snapshot,engine=PatrolEngine.Open(snapshot,game,python,script)};
                    });
                    if(!window.IsVisible)return;
                    doc=copy.world;patrol=copy.engine;
                }catch(Exception ex){
                    hint.Text=WL("Не удалось открыть навигацию. ","Cannot open navigation. ")+ex.GetBaseException().Message;
                    hint.BringIntoView();return;
                }finally{panel.IsEnabled=true;play.Content=playLabel;}
                foreach(var pair in markers){
                    PatrolEngine.Actor a;
                    if(!patrol.byId.TryGetValue(doc.entries[pair.Value].id,out a))continue;
                    original[pair.Key]=pair.Key.Transform;actorMarkers[a]=pair.Key;
                }
                choose.ItemsSource=patrol.actors;choose.SelectedIndex=patrol.actors.Count==0?-1:0;
                patrolBar.Visibility=patrol.actors.Count==0?Visibility.Collapsed:Visibility.Visible;
                freeze(false);
                origin=spawn.Value;scroll=side.VerticalOffset;
                previous=worldFocus;oldZoom=zoom.Value;oldPitch=pitch;oldYaw=yaw.Value;
                var turn=UI<CheckBox>("Spin");
                spin=turn.IsChecked==true;turn.IsChecked=false;turn.IsEnabled=false;
                UI<Button>("ResetView").IsEnabled=false;
                side.Content=tools;side.ScrollToTop();
                pitch=30;zoom.Value=Math.Max(zoom.Minimum,Math.Min(zoom.Maximum,Math.Max(viewBounds.SizeX,viewBounds.SizeZ)*.24));
                view.Children.Insert(3,user);view.Children.Add(route);reset();clock.Restart();timer.Start();leave.Focus();
            };
            Action exit=()=>{
                timer.Stop();clock.Stop();tester=null;simulation=null;
                doc=source;detail.Text=feed.Text=warning.Text=readout.Text="";
                view.Children.Remove(route);route.Content=null;
                foreach(var pair in original)pair.Key.Transform=pair.Value;
                actorMarkers.Clear();original.Clear();choose.ItemsSource=null;patrol=null;freeze(false);
                view.Children.Remove(user);
                foreach(var marker in hidden)view.Children.Insert(3,marker);
                hidden.Clear();side.Content=panel;side.ScrollToVerticalOffset(scroll);
                pitch=oldPitch;yaw.Value=oldYaw;zoom.Value=oldZoom;worldFocus=previous;
                UI<Button>("ResetView").IsEnabled=true;
                var turn=UI<CheckBox>("Spin");turn.IsEnabled=true;turn.IsChecked=spin;
                if(climate!=null)ProjectObjects(true);Frame();
            };
            leave.Click+=delegate{exit();};
            window.PreviewKeyDown+=delegate(object sender,KeyEventArgs e){
                if(!tester.HasValue)return;
                if(e.Key==Key.Escape){e.Handled=true;exit();}
                else if(e.Key==Key.E){e.Handled=true;if(!e.IsRepeat)testUse();}
                else if(e.Key==Key.Left || e.Key==Key.Right || e.Key==Key.Up || e.Key==Key.Down)e.Handled=true;
            };
            window.Closed+=delegate{timer.Stop();clock.Stop();doc=source;patrol=null;tester=null;simulation=null;};
        }
    }
}

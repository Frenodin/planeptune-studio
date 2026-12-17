using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.IO;
using System.Linq;
using System.Security.Cryptography;
using System.Text;
using System.Threading;
using System.Threading.Tasks;
using System.Web.Script.Serialization;
using System.Windows;
using System.Windows.Controls;
using System.Windows.Media;
using System.Windows.Media.Imaging;
using System.Windows.Media.Media3D;
using System.Windows.Threading;
using Row=Svs.ModManager.DetailScene.Row;

namespace Svs.ModManager {
    internal sealed partial class ScenePlacement {
        // A camera route is a local review aid. It is never part of the map patch.
        private sealed class CameraBook {
            public int format, map;
            public string asset;
            public Dictionary<string,List<CameraMark>> routes=new Dictionary<string,List<CameraMark>>();
        }
        private sealed class CameraMark {
            public string title;
            public double x,y,z,yaw,pitch,distance,speed;
            public bool fly,wide,tags,signs,study;
            public string[] layers,selection;
            public Dictionary<string,int> variants;
        }
        private CameraBook book;
        private string bookPath,bookVersion;
        private CancellationTokenSource routeStop;
        private ComboBox TourList {get{return Element<ComboBox>("DetailTourList");}}
        private ComboBox TourPoints {get{return Element<ComboBox>("DetailTourPoints");}}
        private string TourName {get{return TourList.Text.Trim();}}
        private void TourMessage(string text) {
            Txt("TourStatus").Text=text;Txt("TourStatus").ToolTip=text;
        }
        private void InitCameraRoutes() {
            Btn("CameraRoutes").Content=D("Закладки камеры","Camera bookmarks");
            Btn("CameraRoutes").Click+=delegate {
                var bar=Element<DockPanel>("DetailTourBar");
                bar.Visibility=bar.IsVisible?Visibility.Collapsed:Visibility.Visible;
            };
            TourList.ToolTip=D("Выберите маршрут или введите новое название","Select a route or enter a new name");
            TourList.AddHandler(TextBox.TextChangedEvent,new TextChangedEventHandler(delegate {ShowTourPoints(0);}));

            Element<TextBox>("DetailTourTitle").ToolTip=D("Название новой закладки (необязательно)","Optional bookmark name");
            Btn("TourGo").Content=D("К точке","Go to");
            Btn("TourUp").ToolTip=D("Раньше","Move earlier");
            Btn("TourDown").ToolTip=D("Позже","Move later");
            Btn("TourDelete").Content=D("Удалить","Remove");
            Btn("TourAdd").Content=D("+ Закладка","+ Bookmark");
            Btn("TourPlay").Content=D("Повторить","Replay");
            Btn("TourCapture").Content=D("Снять маршрут","Capture route");
            Btn("TourCompare").Content=D("Сравнить","Compare");
            Btn("TourStop").Content=D("Стоп · Esc","Stop · Esc");
            Btn("TourGo").Click+=delegate {PlayTour(true,false);};
            Btn("TourPlay").Click+=delegate {PlayTour(false,false);};
            Btn("TourCapture").Click+=delegate {PlayTour(false,true);};
            Btn("TourStop").Click+=delegate {if(routeStop!=null)routeStop.Cancel();};
            Btn("TourCompare").Click+=delegate {try{CompareTour();}catch(Exception e){TourMessage(e.Message);}};
            Btn("TourAdd").Click+=delegate {EditTour(2);};
            Btn("TourDelete").Click+=delegate {EditTour(0);};
            Btn("TourUp").Click+=delegate {EditTour(-1);};
            Btn("TourDown").Click+=delegate {EditTour(1);};
            sceneLayout.PreviewMouseDown+=delegate(object s,System.Windows.Input.MouseButtonEventArgs e) {
                if(routeStop!=null && !Btn("TourStop").IsMouseOver)e.Handled=true;
            };
            sceneLayout.PreviewMouseWheel+=delegate(object s,System.Windows.Input.MouseWheelEventArgs e) {
                if(routeStop!=null)e.Handled=true;
            };
        }
        private void CloseCameraRoutes() {
            if(routeStop!=null)routeStop.Cancel();
            routeStop=null;Btn("TourStop").IsEnabled=false;
            book=null;
            Btn("CameraRoutes").IsEnabled=false;
            Element<DockPanel>("DetailTourBar").Visibility=Visibility.Collapsed;
        }
        private static bool ValidMark(CameraMark v) {
            return v!=null && !String.IsNullOrWhiteSpace(v.title) && v.title.Length<=64 &&
                v.selection!=null && v.selection.All(k=>!String.IsNullOrEmpty(k)) && v.layers!=null && v.variants!=null && (!v.study || v.selection.Length==1) &&
                new[]{v.x,v.y,v.z,v.yaw,v.pitch,v.distance,v.speed}.All(x=>Math.Abs(x)<10000000) &&
                v.distance>0 && Math.Abs(v.pitch)<=90 && v.speed>=-3 && v.speed<=4;
        }
        private void OpenCameraRoutes() {
            if(readOnly || String.IsNullOrEmpty(objectContext.MapProjects))return;
            Btn("CameraRoutes").IsEnabled=true;
            try {
                bookPath=Path.Combine(objectContext.MapProjects,"Camera",detail.Data.map.ToString(),"bookmarks.json");
                bookVersion=File.Exists(bookPath)?File.ReadAllText(bookPath):null;
                var loaded=bookVersion==null?new CameraBook{format=1,map=detail.Data.map,asset=detail.Data.asset}:
                    new JavaScriptSerializer().Deserialize<CameraBook>(bookVersion);
                if(loaded==null || loaded.format!=1 || loaded.map!=detail.Data.map || loaded.asset!=detail.Data.asset ||
                   loaded.routes==null || loaded.routes.Any(pair=>String.IsNullOrWhiteSpace(pair.Key) || pair.Key.Length>64 ||
                    pair.Value==null || pair.Value.Count==0 || !pair.Value.All(ValidMark)))
                    throw new InvalidDataException(D("Неверные закладки или другая карта","Invalid bookmarks or map mismatch"));
                book=loaded;Element<TextBox>("DetailTourTitle").Clear();
                ShowTours(book.routes.Keys.FirstOrDefault()??D("Маршрут 1","Route 1"),0);
                TourMessage(D("Введите название маршрута в первом поле. Для сравнения снимите один маршрут дважды.",
                    "Type a route name in the first field. Capture the same route twice to compare."));
            }catch(Exception e){book=null;TourList.ItemsSource=null;TourPoints.ItemsSource=null;TourMessage(e.Message+" · "+bookPath);}
            Element<WrapPanel>("DetailTourCommands").IsEnabled=book!=null;
        }
        private void ShowTours(string name,int index) {
            TourList.ItemsSource=book.routes.Keys.ToArray();TourList.Text=name;ShowTourPoints(index);
        }
        private void ShowTourPoints(int index) {
            List<CameraMark> marks;
            if(book==null)return;
            if(!book.routes.TryGetValue(TourName,out marks)){TourPoints.ItemsSource=null;return;}
            TourPoints.ItemsSource=marks.Select((m,i)=>(i+1)+" · "+m.title).ToArray();
            TourPoints.SelectedIndex=Math.Min(index,marks.Count-1);
        }
        private void EditTour(int action) {
            if(book==null || routeStop!=null)return;
            try {
                string name=TourName;
                if(name.Length==0 || name.Length>64)throw new InvalidOperationException(D("Введите название до 64 символов","Enter a name of up to 64 characters"));
                var json=new JavaScriptSerializer();
                var next=json.Deserialize<CameraBook>(json.Serialize(book));
                List<CameraMark> marks;
                if(!next.routes.TryGetValue(name,out marks))next.routes[name]=marks=new List<CameraMark>();
                int i=TourPoints.SelectedIndex;
                if(action==2) {
                    var title=Element<TextBox>("DetailTourTitle").Text.Trim();
                    if(title.Length==0)title=D("Точка ","Point ")+(marks.Count+1);
                    i=marks.Count;marks.Add(CurrentMark(title));
                }else {
                    if(i<0 || i>=marks.Count || i+action<0 || i+action>=marks.Count)return;
                    var item=marks[i];marks.RemoveAt(i);
                    if(action!=0)marks.Insert(i+=action,item);
                    if(marks.Count==0)next.routes.Remove(name);
                }
                string body=json.Serialize(next);
                Directory.CreateDirectory(Path.GetDirectoryName(bookPath));
                using(new FileStream(bookPath+".lock",FileMode.OpenOrCreate,FileAccess.Write,FileShare.None)) {
                    if((File.Exists(bookPath)?File.ReadAllText(bookPath):null)!=bookVersion)
                        throw new IOException(D("Закладки изменены в другом окне. Откройте карту заново.","Bookmarks changed in another window. Reopen this map."));
                    string tmp=bookPath+"."+Guid.NewGuid().ToString("N");
                    try {
                        File.WriteAllText(tmp,body,new UTF8Encoding(false));
                        if(bookVersion==null)File.Move(tmp,bookPath);else File.Replace(tmp,bookPath,null);
                    }finally{if(File.Exists(tmp))File.Delete(tmp);}
                }
                book=next;bookVersion=body;
                if(action==2)Element<TextBox>("DetailTourTitle").Clear();
                ShowTours(name,i);
                TourMessage(D("Сохранено","Saved")+" · "+name+" · "+marks.Count);
            }catch(Exception e){TourMessage(e.Message);}
        }
        private static string TourKey(Row r) {
            if(r.Zone!=null)return "zone/"+r.Owner.Entry.key+"/"+Array.IndexOf(r.Locator.zones,r.Zone);
            if(r.Instance!=null)return "copy/"+r.Instance;
            if(r.Entry!=null)return "entry/"+r.Entry.key;
            return r.Layer+"/"+r.NativeId+"/"+r.Renderer+"/"+r.Script;
        }
        private CameraMark CurrentMark(string title) {
            return new CameraMark {title=title,x=focus.X,y=focus.Y,z=focus.Z,yaw=yaw,pitch=pitch,
                distance=Element<PerspectiveCamera>("SceneCamera").LookDirection.Length,
                speed=Element<Slider>("DetailSpeed").Value,fly=flight,study=studying,
                wide=Element<CheckBox>("DetailWide").IsChecked==true,
                tags=Element<CheckBox>("DetailTags").IsChecked==true,signs=Signs,
                layers=shown.OrderBy(x=>x,StringComparer.Ordinal).ToArray(),
                selection=new[]{detailPick}.Concat(additional).Where(r=>r!=null).Select(TourKey).ToArray(),
                variants=new Dictionary<string,int>(shownVariants)};
        }

        private List<CameraMark> SelectedTour() {
            List<CameraMark> result;
            if(book==null || !book.routes.TryGetValue(TourName,out result))
                throw new InvalidOperationException(D("Сначала добавьте закладку","Add a bookmark first"));
            return result;
        }
        private string ShotRoot(List<CameraMark> marks) {
            var json=new JavaScriptSerializer().Serialize(new{book.map,book.asset,name=TourName,marks,
                dx11=UseGpu,effects=UseGpu && Element<CheckBox>("DetailEffects").IsChecked==true});
            using(var sha=SHA256.Create())return Path.Combine(Path.GetDirectoryName(bookPath),"Shots",
                BitConverter.ToString(sha.ComputeHash(Encoding.UTF8.GetBytes(json))).Replace("-","").Substring(0,24));
        }
        private async Task<int> RestoreView(CameraMark mark,Dictionary<string,Row> lookup,CancellationToken token) {
            EndStudy();SetTool(0);
            var rows=mark.selection.Where(lookup.ContainsKey).Select(k=>lookup[k]).ToArray();
            int missed=mark.selection.Length-rows.Length;
            bool changed=false;
            foreach(var pair in mark.variants) {
                int[] ids;
                if(!variants.TryGetValue(pair.Key,out ids) || !ids.Contains(pair.Value)){missed++;continue;}
                if(shownVariants[pair.Key]!=pair.Value){shownVariants[pair.Key]=pair.Value;changed=true;}
            }
            if(changed){await LoadActorModels();token.ThrowIfCancellationRequested();}
            changingLayers=true;
            try {
                shown.Clear();
                foreach(var pair in layers) {
                    bool visible=mark.layers.Contains(pair.Key);
                    pair.Value.IsChecked=visible;
                    if(visible)shown.Add(pair.Key);
                }
            }finally{changingLayers=false;}
            if(rows.Length>0) {
                SelectDetail(rows[0]);
                if(rows.Length>1){SetTool(1);additional.AddRange(rows.Skip(1));}
            }else{
                table.SelectedItem=null;detailPick=null;
                Element<Border>("DetailRight").Visibility=Visibility.Collapsed;
                FitDetail();
                Btn("Study").IsEnabled=false;SelectionTools();
            }
            studying=mark.study && rows.Length==1;
            StudyCaption();UpdateToolButtons();InstanceButtons();
            Element<ComboBox>("DetailMode").SelectedIndex=mark.fly?1:0;
            Element<Slider>("DetailSpeed").Value=mark.speed;
            Element<CheckBox>("DetailTags").IsChecked=mark.tags;
            Element<CheckBox>("DetailSigns").IsChecked=mark.signs;
            Element<CheckBox>("DetailWide").IsChecked=mark.wide;
            UpdateLayers();window.UpdateLayout();RefreshHandles();
            return missed;
        }
        private async Task MoveCameraTo(CameraMark mark,bool animate,CancellationToken token) {
            var from=focus;var to=new Point3D(mark.x,mark.y,mark.z);
            double a=yaw,b=pitch,d=Element<PerspectiveCamera>("SceneCamera").LookDirection.Length;
            double turn=Math.IEEERemainder(mark.yaw-a,360);
            var clock=Stopwatch.StartNew();
            while(animate && clock.ElapsedMilliseconds<650) {
                double t=clock.ElapsedMilliseconds/650.0;t=t*t*(3-2*t);
                focus=from+(to-from)*t;yaw=a+turn*t;pitch=b+(mark.pitch-b)*t;
                zoom=(d+(mark.distance-d)*t)/CameraDistance();Camera();
                await Task.Delay(25,token);
            }
            token.ThrowIfCancellationRequested();
            window.UpdateLayout();
            int start=frameNumber;
            focus=to;yaw=mark.yaw;pitch=mark.pitch;
            UpdateFieldAngle(Element<PerspectiveCamera>("SceneCamera"));
            zoom=mark.distance/CameraDistance();Camera();
            do {
                await Task.Delay(60,token);
                if(clock.ElapsedMilliseconds>60000)throw new TimeoutException(D("Не удалось дождаться загрузки кадра","Frame loading timed out"));
            }while(frameNumber==start || drawing!=null || detailTimer.IsEnabled || building!=null ||
                actorRequest!=null || detail.PendingInstances!=0);
            await Dispatcher.Yield(DispatcherPriority.ApplicationIdle);
            token.ThrowIfCancellationRequested();
        }
        private async void PlayTour(bool single,bool capture) {
            if(routeStop!=null || book==null || detail==null)return;
            if(editTarget!=null || toolDrag!=null || placing!=null || movingWaypoint || brushStroke!=null) {
                TourMessage(D("Сначала закончите правку объекта","Finish editing the object first"));return;
            }
            var cancel=CancellationTokenSource.CreateLinkedTokenSource(stop.Token);
            routeStop=cancel;
            var token=cancel.Token;
            try {
                var marks=SelectedTour();
                int start=single?TourPoints.SelectedIndex:0;
                if(start<0)throw new InvalidOperationException(D("Выберите точку","Select a point"));
                int end=single?start+1:marks.Count;
                StopTravel();
                Element<WrapPanel>("DetailTourCommands").IsEnabled=false;
                Btn("TourStop").IsEnabled=true;
                var keys=new HashSet<string>(marks.SelectMany(m=>m.selection));
                var lookup=new Dictionary<string,Row>();
                foreach(var k in keys.Where(k=>k.StartsWith("entry/",StringComparison.Ordinal)).ToArray()) {
                    Row row;
                    if(detailEntries.TryGetValue(k.Substring(6),out row) && !row.Hidden)lookup.Add(k,row);
                    keys.Remove(k);
                }
                if(keys.Count!=0)foreach(var row in detail.Rows) {
                    if(row.Hidden)continue;
                    string key=TourKey(row);
                    if(keys.Remove(key))lookup.Add(key,row);
                    if(keys.Count==0)break;
                }
                string run=null;
                if(capture) {
                    run=Path.Combine(ShotRoot(marks),DateTime.UtcNow.ToString("yyyyMMdd-HHmmss-fffffff"));
                    Directory.CreateDirectory(run);
                }
                int missed=0;
                var frames=new List<object>();
                for(int i=start;i<end;i++) {
                    token.ThrowIfCancellationRequested();
                    var mark=marks[i];TourPoints.SelectedIndex=i;
                    TourMessage((i+1)+" / "+marks.Count+" · "+mark.title);
                    missed+=await RestoreView(mark,lookup,token);
                    await MoveCameraTo(mark,i>start,token);
                    if(!capture)continue;
                    var camera=Element<PerspectiveCamera>("SceneCamera");
                    var pos=camera.Position;
                    frames.Add(new{pose=CurrentMark(mark.title),position=new[]{pos.X,pos.Y,pos.Z},
                        fov=camera.FieldOfView,dx11=UseGpu,effects=Element<CheckBox>("DetailEffects").IsChecked});
                    var image=CaptureTourFrame();
                    string path=Path.Combine(run,i.ToString("D4")+".png");
                    await Task.Run(()=> {
                        var encoder=new PngBitmapEncoder();encoder.Frames.Add(BitmapFrame.Create(image));
                        using(var output=File.Create(path))encoder.Save(output);
                    },token);
                }
                token.ThrowIfCancellationRequested();
                if(capture) {
                    string log=new JavaScriptSerializer().Serialize(new{book.map,name=TourName,frames,missed});
                    File.WriteAllText(Path.Combine(run,"frames.json"),log,new UTF8Encoding(false));
                    File.Move(Path.Combine(run,"frames.json"),Path.Combine(run,"completed.json"));
                }
                TourMessage((capture?D("Снято кадров","Captured"):D("Показано точек","Points visited"))+" · "+(end-start)+
                    (missed>0?D(" · Не найдены объекты или варианты · "," · Missing objects or variants · ")+missed:"")+
                    (capture?" · "+run:""));
            }catch(OperationCanceledException){if(routeStop==cancel)TourMessage(D("Остановлено","Stopped"));}
            catch(Exception e){if(routeStop==cancel)TourMessage(e.Message);}
            finally {
                if(routeStop==cancel) {
                    routeStop=null;
                    Element<WrapPanel>("DetailTourCommands").IsEnabled=book!=null;
                    Btn("TourStop").IsEnabled=false;
                }
                cancel.Dispose();
            }
        }
        private BitmapSource CaptureTourFrame() {
            var view=Element<Border>("DetailSky");
            double scale=Math.Min(1,1600/Math.Max(view.ActualWidth,view.ActualHeight));
            int width=(int)Math.Round(view.ActualWidth*scale),height=(int)Math.Round(view.ActualHeight*scale);
            if(width<1 || height<1)throw new InvalidOperationException(D("Разверните окно карты","Expand the map view"));
            var bitmap=new RenderTargetBitmap(width,height,96,96,PixelFormats.Pbgra32);
            var visual=new DrawingVisual();
            using(var ctx=visual.RenderOpen())
                ctx.DrawRectangle(new VisualBrush(view),null,new Rect(0,0,width,height));
            bitmap.Render(visual);bitmap.Freeze();return bitmap;
        }
        private void CompareTour() {
            var marks=SelectedTour();string root=ShotRoot(marks);
            var pair=Directory.Exists(root)?Directory.EnumerateDirectories(root)
                .Where(d=>File.Exists(Path.Combine(d,"completed.json")))
                .OrderByDescending(d=>d,StringComparer.Ordinal).Take(2).Reverse().ToArray():new string[0];
            if(pair.Length<2)throw new InvalidOperationException(D("Снимите два полных прохода одного маршрута","Capture two full runs of this route"));
            var wrap=new DockPanel{Margin=new Thickness(12)};
            var dialog=new Window {Owner=window,Title=D("Сравнение кадров","Compare frames")+" · "+TourName,
                Width=Math.Min(1240,window.ActualWidth),Height=Math.Min(740,window.ActualHeight),
                Content=wrap,WindowStartupLocation=WindowStartupLocation.CenterOwner};
            var picker=new ComboBox {Name="ShotPoint",ItemsSource=marks.Select((m,i)=>(i+1)+" · "+m.title).ToArray()};
            NameScope.SetNameScope(dialog,new NameScope());
            dialog.RegisterName(picker.Name,picker);
            DockPanel.SetDock(picker,Dock.Top);wrap.Children.Add(picker);
            var panes=new System.Windows.Controls.Primitives.UniformGrid{Columns=2};
            wrap.Children.Add(panes);
            var images=new List<Image>();
            foreach(var dir in pair) {
                var panel=new DockPanel {Margin=new Thickness(4)};
                var caption=new TextBlock {Text=(images.Count==0?D("До","Before"):D("После","After"))+" · "+Path.GetFileName(dir)+" UTC",
                    ToolTip=dir,Margin=new Thickness(0,8,0,6)};
                DockPanel.SetDock(caption,Dock.Top);panel.Children.Add(caption);
                var img=new Image{Stretch=Stretch.Uniform};
                panel.Children.Add(img);images.Add(img);panes.Children.Add(panel);
            }
            picker.SelectionChanged+=delegate {
                for(int j=0;j<2;j++) {
                    images[j].Source=null;
                    try {
                        var bitmap=new BitmapImage();bitmap.BeginInit();bitmap.CacheOption=BitmapCacheOption.OnLoad;
                        bitmap.UriSource=new Uri(Path.Combine(pair[j],picker.SelectedIndex.ToString("D4")+".png"));
                        bitmap.EndInit();images[j].Source=bitmap;
                    }catch(Exception e){TourMessage(e.Message);}
                }
            };
            picker.SelectedIndex=Math.Max(0,TourPoints.SelectedIndex);
            dialog.ShowDialog();
        }
    }
}

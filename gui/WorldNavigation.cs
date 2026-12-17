using System;
using System.IO;
using System.Globalization;
using System.Linq;
using System.Threading.Tasks;
using System.Web.Script.Serialization;
using System.Windows;
using System.Windows.Controls;
using System.Windows.Input;
using System.Windows.Media;
using System.Windows.Media.Media3D;

namespace Svs.ModManager {
    internal sealed partial class ModelPreview {
        private sealed class NavigationResult {
            public string version {get;set;}
            public string state {get;set;}
            public int steps {get;set;}
            public int areas {get;set;}
            public int closed {get;set;}
            public int costly {get;set;}
        }

        private void NavigationControls(StackPanel panel,string path,string section,Viewport3D view){
            var nav=Path.ChangeExtension(path,section+".svsnav");
            if(!File.Exists(nav))return;
            string version=WorldObjects.Digest(nav);
            var box=new StackPanel{Margin=new Thickness(0,0,0,9)};
            panel.Children.Add(new Expander{Header=WL("Проходимость и маршрут","Walkability and route"),Content=box,IsExpanded=true});
            var info=new TextBlock{TextWrapping=TextWrapping.Wrap,Margin=new Thickness(0,5,0,5),
                Text=WL("ПКМ по поверхности задаёт точку. Выберите старт или цель. Жёлтый путь соединяет зелёный старт с синей целью. Красная цель недоступна.",
                        "Right-click a point, then set the start or goal. Yellow links the green start to the blue goal. A red goal is unreachable.")};
            box.Children.Add(info);
            var row=new WrapPanel();box.Children.Add(row);
            Func<string,string,string,TextBox> field=(id,label,value)=>{
                var col=new StackPanel{Margin=new Thickness(0,0,4,4)};
                var input=new TextBox{Name="Nav"+id,Text=value,Width=73,MinHeight=25};
                col.Children.Add(new TextBlock{Text=label,FontSize=12});col.Children.Add(input);row.Children.Add(col);
                return input;
            };
            var x=field("X","X","0");var y=field("Y","Y","0");var z=field("Z","Z","0");
            var buttons=new WrapPanel();box.Children.Add(buttons);
            Func<string,string,Button> button=(id,label)=>{
                var b=new Button{Name="Nav"+id,Content=label,Padding=new Thickness(6,4,6,4),Margin=new Thickness(0,2,4,4)};
                buttons.Children.Add(b);return b;
            };
            var start=button("Start",WL("Старт","Start"));
            var end=button("End",WL("Цель","Goal"));
            var review=button("Review",WL("Проверить","Check"));
            box.Children.Add(new TextBlock{TextWrapping=TextWrapping.Wrap,FontSize=12,
                Text=WL("Радиус охватывает центры треугольников. 0 закрывает проход, 1 открывает, 2–100 повышает стоимость (оранжевый).",
                        "Radius selects triangle centres. 0 closes, 1 reopens, 2–100 raises the cost (orange).")});
            row=new WrapPanel();box.Children.Add(row);
            var radius=field("Radius",WL("Радиус, м","Radius, m"),"2");
            var band=field("Band",WL("Слой ± м","Band ± m"),"1");
            var cost=field("Cost",WL("Стоимость","Cost"),"5");
            buttons=new WrapPanel();box.Children.Add(buttons);
            var apply=button("Apply",WL("Изменить зону","Paint area"));
            var undo=button("Undo",WL("Отменить зону","Undo area"));
            var result=new TextBlock{Name="NavResult",TextWrapping=TextWrapping.Wrap,Margin=new Thickness(0,4,0,4),FontWeight=FontWeights.SemiBold};
            box.Children.Add(result);
            var report=Path.ChangeExtension(nav,"nav-report.json");
            box.Children.Add(new TextBlock{TextWrapping=TextWrapping.Wrap,FontSize=11,ToolTip=report,
                Text=WL("Отчёт рядом с картой · ","Report beside map · ")+Path.GetFileName(report)});
            var inv=CultureInfo.InvariantCulture;
            surface.PreviewMouseRightButtonDown+=delegate(object sender,MouseButtonEventArgs e){
                if(!box.IsVisible || !box.IsEnabled || model.Content==null)return;
                RayMeshGeometry3DHitTestResult hit=null;
                VisualTreeHelper.HitTest(view,null,r=>{
                    var h=r as RayMeshGeometry3DHitTestResult;
                    if(h!=null && h.VisualHit==model && (hit==null || h.DistanceToRayOrigin<hit.DistanceToRayOrigin))hit=h;
                    return HitTestResultBehavior.Continue;
                },new PointHitTestParameters(e.GetPosition(view)));
                if(hit==null)return;
                var point=hit.PointHit;
                x.Text=point.X.ToString("0.#####",inv);y.Text=point.Y.ToString("0.#####",inv);z.Text=point.Z.ToString("0.#####",inv);
                e.Handled=true;
            };
            Action<string> run=async op=>{
                try{
                    box.IsEnabled=false;
                    var inputs=op=="area"?new[]{x,y,z,radius,band,cost}:op=="start" || op=="end"?new[]{x,y,z}:new TextBox[0];
                    var args=new[]{"edit",path,section,op,version}.Concat(inputs.Select(t=>
                        Double.Parse(t.Text.Replace(',','.'),NumberStyles.Float,inv).ToString("R",inv)));
                    var command=EditorRuntime.Command(python,Path.Combine(Path.GetDirectoryName(script),"world_nav.py"),
                        String.Join(" ",args.Select(StatusScreen.Argument)));
                    result.Text=WL("Поиск пути…","Routing…");
                    var r=await Task.Run(()=>{
                        using(var child=System.Diagnostics.Process.Start(command)){
                            var errors=child.StandardError.ReadToEndAsync();
                            var output=child.StandardOutput.ReadToEnd();
                            child.WaitForExit();
                            if(child.ExitCode!=0)throw new IOException(errors.Result.Trim().Split('\n').Last());
                            return new JavaScriptSerializer().Deserialize<NavigationResult>(output);
                        }
                    });
                    version=r.version;undo.IsEnabled=r.areas>0;
                    result.Foreground=r.state=="reachable" || r.state=="incomplete"?SystemColors.ControlTextBrush:Brushes.Crimson;
                    result.Text=(r.state=="incomplete"?WL("Задайте старт и цель","Set both endpoints"):
                        r.state=="reachable"?WL("Маршрут · граней ","Route · faces ")+r.steps:
                        r.state=="outside"?WL("Точка вне поверхности","Endpoint off surface"):
                        r.state=="blocked"?WL("Старт или цель закрыты","Start or goal blocked"):
                        WL("Цель недостижима","Unreachable goal"))+
                        WL("\nЗоны · ","\nAreas · ")+r.areas+WL("  Закрыто · ","  Closed · ")+r.closed+WL("  Дороже · ","  Costly · ")+r.costly;
                    if(window.IsVisible)LoadSelected();
                }catch(Exception ex){
                    string msg=ex.GetBaseException().Message;
                    result.Foreground=Brushes.Crimson;
                    result.Text=msg.EndsWith("NavMesh version")?WL("Карта изменилась. Откройте участок заново.","Section changed. Reopen it."):
                        msg.EndsWith("NavMesh miss")?WL("Промах. Выберите точку на сетке или увеличьте радиус.","Missed. Pick a face or enlarge the radius."):
                        msg.EndsWith("NavMesh empty")?WL("Нет зон для отмены.","No areas to undo."):
                        msg.EndsWith("NavMesh range")?WL("Радиус 0,01–500, слой 0,01–100, стоимость 0 или 1–100.","Radius 0.01–500, band 0.01–100, cost 0 or 1–100."):
                        msg.EndsWith("NavMesh limit")?WL("Не более 256 зон.","Maximum 256 areas."):msg;
                }finally{box.IsEnabled=true;}
            };
            start.Click+=delegate{run("start");};end.Click+=delegate{run("end");};apply.Click+=delegate{run("area");};
            undo.Click+=delegate{run("undo");};review.Click+=delegate{run("review");};
        }
    }
}

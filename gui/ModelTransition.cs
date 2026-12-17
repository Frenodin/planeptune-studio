using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.Linq;
using System.Windows;
using System.Windows.Controls;
using System.Windows.Media;
using System.Windows.Media.Media3D;
using System.Windows.Threading;
using Planeptune.Looks;

namespace Svs.ModManager {
    internal sealed partial class ModelPreview {
        private Button transitionButton;
        private sealed class TransitionEditor {
            private readonly ModelPreview owner;
            private readonly Window dialog;
            private readonly StackPanel rows;
            private readonly List<TextBox[]> cells=new List<TextBox[]>();
            private readonly ComboBox shape;
            private readonly TextBox duration,colour,count;
            private readonly TextBlock notice,cursor;
            private readonly Slider seek;
            private readonly Button play;
            private readonly Model3DGroup actor=new Model3DGroup();
            private readonly GeometryModel3D fx=new GeometryModel3D();
            private readonly SolidColorBrush paint=new SolidColorBrush();
            private readonly DispatcherTimer timer=new DispatcherTimer{Interval=TimeSpan.FromMilliseconds(16)};
            private readonly Stopwatch clock=new Stopwatch();
            private static readonly string[] shapes={"halo","petals","nova","none"};
            private Transition live;
            private bool building;
            private double begin;
            internal bool saved;

            private TextBox Field(Panel panel,string title,string key,int width,string value){
                var stack=new StackPanel{Width=width};panel.Children.Add(stack);
                owner.LookLabel(stack,title);
                return owner.LookControl(stack,new TextBox{Text=value},"Cue"+key);
            }
            internal TransitionEditor(ModelPreview parent){
                owner=parent;
                var source=owner.lookDoc.transition??new Transition{ms=1400,shape="halo",color="5BE9FF",count=12,
                    keys=new[]{new[]{10,0,-12,70,8,0},new[]{42,26,38,122,89,145},new[]{78,12,-5,90,180,285}}};
                dialog=new Window{Owner=owner.window,Title=L("Превращение HDD","HDD transition"),
                    Width=1050,Height=690,MinWidth=820,MinHeight=485,
                    MaxHeight=SystemParameters.WorkArea.Height,MaxWidth=SystemParameters.WorkArea.Width,
                    WindowStartupLocation=WindowStartupLocation.CenterOwner,ShowInTaskbar=false,
                    FontFamily=owner.window.FontFamily,FontSize=14,UseLayoutRounding=true};
                dialog.SetResourceReference(Window.BackgroundProperty,"MenuBackdrop");
                dialog.SetResourceReference(Window.ForegroundProperty,"Ink");
                var panel=new DockPanel{Margin=new Thickness(16)};
                dialog.Content=panel;
                var bar=new DockPanel{Margin=new Thickness(0,0,0,12)};DockPanel.SetDock(bar,Dock.Top);panel.Children.Add(bar);
                owner.LookButton(bar,L("← Назад","← Back"),"CueBack",dialog.Close).IsCancel=true;
                var apply=owner.LookButton(bar,L("Применить к облику","Apply to look"),"CueApply",delegate{
                    if(!Refresh())return;
                    owner.lookDoc.transition=live;saved=true;dialog.Close();
                });
                DockPanel.SetDock(apply,Dock.Right);
                var reset=owner.LookButton(bar,L("Вернуть штатное","Use stock"),"CueReset",delegate{
                    owner.lookDoc.transition=null;saved=true;dialog.Close();
                });
                DockPanel.SetDock(reset,Dock.Right);
                bar.Children.Add(new TextBlock{Text=dialog.Title,FontWeight=FontWeights.SemiBold,FontSize=20,Margin=new Thickness(12,2,0,0)});
                var controls=new DockPanel{Width=455,Margin=new Thickness(16,0,0,0)};
                DockPanel.SetDock(controls,Dock.Right);panel.Children.Add(controls);
                var top=new StackPanel();DockPanel.SetDock(top,Dock.Top);controls.Children.Add(top);
                top.Children.Add(new TextBlock{Text=L("Появление формы","Form entrance"),FontWeight=FontWeights.SemiBold,FontSize=17});
                owner.LookLabel(top,L("Переход начинается после штатной сцены. Изменяется только модель.","Plays after the stock scene. Only the visual model moves."));
                var line=new WrapPanel();top.Children.Add(line);
                var types=new StackPanel{Width=145};line.Children.Add(types);
                owner.LookLabel(types,L("Эффект","Effect"));
                shape=owner.LookControl(types,new ComboBox{ItemsSource=new[]{L("Ореол","Halo"),L("Лепестки","Petals"),L("Звёзды","Stars"),L("Без эффекта","None")},
                    SelectedIndex=Array.IndexOf(shapes,source.shape)},"CueShape");
                colour=Field(line,L("Цвет","Colour"),"Color",116,"#"+source.color);
                count=Field(line,L("Частиц","Sparks"),"Count",82,source.count.ToString());
                duration=Field(line,L("Время, мс","Time, ms"),"Ms",101,source.ms.ToString());
                top.Children.Add(new TextBlock{Text=L("Ключевые кадры","Keyframes"),FontWeight=FontWeights.SemiBold,FontSize=17,Margin=new Thickness(0,18,0,0)});
                owner.LookLabel(top,L("Время в процентах. Подъём и поворот героини, радиус, высота и вращение эффекта. Расстояния в см, углы в градусах.",
                    "Time in percent. Hero lift and yaw, then effect radius, height and spin. Distances in cm, angles in degrees."));
                var heads=new StackPanel{Orientation=Orientation.Horizontal};top.Children.Add(heads);
                foreach(var title in new[]{"%",L("Подъём","Lift"),L("Угол","Yaw"),L("Радиус","Radius"),L("Высота","Height"),L("Вращ.","Spin")})
                    owner.LookLabel(heads,title).Width=64;
                var footer=new StackPanel();DockPanel.SetDock(footer,Dock.Bottom);controls.Children.Add(footer);
                notice=owner.LookControl(footer,new TextBlock{TextWrapping=TextWrapping.Wrap,MinHeight=34},"CueStatus");
                var body=new StackPanel();
                controls.Children.Add(new ScrollViewer{Content=body,VerticalScrollBarVisibility=ScrollBarVisibility.Auto});
                rows=new StackPanel();body.Children.Add(rows);
                owner.LookButton(body,L("+ Добавить кадр","+ Add keyframe"),"CueAdd",Insert);
                owner.LookLabel(body,L("На 0% и 100% героиня в исходной позе, эффект погашен. Можно задать до 12 кадров.",
                    "At 0% and 100% the hero is at rest and the effect is invisible. Up to 12 keyframes."));
                var left=new DockPanel();panel.Children.Add(left);
                var transport=new DockPanel{Margin=new Thickness(0,12,0,0)};DockPanel.SetDock(transport,Dock.Bottom);left.Children.Add(transport);
                play=owner.LookButton(transport,L("Пуск","Play"),"CuePlay",Toggle);
                cursor=new TextBlock{MinWidth=82,TextAlignment=TextAlignment.Right,VerticalAlignment=VerticalAlignment.Center};
                DockPanel.SetDock(cursor,Dock.Right);transport.Children.Add(cursor);
                seek=owner.LookControl(transport,new Slider{Minimum=0,Maximum=100,Value=42,VerticalAlignment=VerticalAlignment.Center,IsMoveToPointEnabled=true},"CueSeek");
                var viewport=new Viewport3D{Camera=new PerspectiveCamera(new Point3D(.6,1.64,4.2),new Vector3D(-.6,-.52,-4.2),new Vector3D(0,1,0),46)};
                var backdrop=new Border{Child=viewport,ClipToBounds=true,CornerRadius=new CornerRadius(8),
                    Background=new LinearGradientBrush(Color.FromRgb(25,33,66),Color.FromRgb(77,81,138),90)};
                left.Children.Add(backdrop);
                var scene=new Model3DGroup();
                scene.Children.Add(new AmbientLight(Color.FromRgb(171,170,194)));
                scene.Children.Add(new DirectionalLight(Colors.White,new Vector3D(-.3,-1,-1)));
                actor.Children.Add(owner.model.Content);scene.Children.Add(actor);
                var material=new EmissiveMaterial(paint);fx.Material=fx.BackMaterial=material;scene.Children.Add(fx);
                viewport.Children.Add(new ModelVisual3D{Content=scene});
                Load(source.keys);
                shape.SelectionChanged+=delegate{Changed();};
                foreach(var box in new[]{colour,count,duration})box.TextChanged+=delegate{Changed();};
                seek.ValueChanged+=delegate{Draw();};
                seek.PreviewMouseDown+=delegate{Pause();};
                timer.Tick+=delegate{
                    seek.Value=Math.Min(100,begin+clock.Elapsed.TotalMilliseconds*100/live.ms);
                    if(seek.Value>=100)Pause();
                };
                dialog.Closed+=delegate{Pause();actor.Children.Clear();};
                Refresh();
            }
            internal void Open(){dialog.ShowDialog();}
            private void Pause(){
                timer.Stop();clock.Stop();play.Content=L("Пуск","Play");
            }
            private void Toggle(){
                if(timer.IsEnabled){Pause();return;}
                if(!Refresh())return;
                if(seek.Value>=100)seek.Value=0;
                begin=seek.Value;clock.Restart();play.Content=L("Пауза","Pause");timer.Start();
            }
            private void Load(int[][] keys){
                building=true;rows.Children.Clear();cells.Clear();
                for(int i=0;i<keys.Length;i++){
                    int row=i;
                    var line=new StackPanel{Orientation=Orientation.Horizontal};rows.Children.Add(line);
                    var inputs=new TextBox[6];cells.Add(inputs);
                    for(int j=0;j<inputs.Length;j++){
                        var box=owner.LookControl(line,new TextBox{Text=keys[i][j].ToString(),Width=60,MaxLength=5,
                            ToolTip=Transition.Min[j]+" … "+Transition.Max[j]},"CueKey"+i+"_"+j);
                        box.TextChanged+=delegate{Changed();};
                        inputs[j]=box;
                    }
                    var delete=owner.LookButton(line,"×","CueDelete"+row,delegate{
                        var data=ReadRows(row);
                        if(data==null)return;
                        Load(data);Changed();
                    });
                    delete.IsEnabled=keys.Length>1;delete.ToolTip=L("Удалить кадр","Delete keyframe");
                }
                building=false;
            }
            private int[][] ReadRows(int skip){
                var data=new List<int[]>();int last=0;
                for(int i=0;i<cells.Count;i++){
                    if(i==skip)continue;
                    var row=new int[6];
                    for(int j=0;j<6;j++){
                        int min=j==0?last+1:Transition.Min[j];
                        if(!Int32.TryParse(cells[i][j].Text,out row[j]) || row[j]<min || row[j]>Transition.Max[j]){
                            notice.Text=L("Кадр ","Key ")+(i+1)+L(" · столбец "," · column ")+(j+1)+" · "+min+" … "+Transition.Max[j];
                            return null;
                        }
                    }
                    data.Add(row);last=row[0];
                }
                return data.ToArray();
            }
            private void Insert(){
                if(!Refresh())return;
                if(cells.Count==12){notice.Text=L("Максимум 12 кадров","Maximum 12 keyframes");return;}
                var data=live.keys.ToList();
                int best=0,time=0,at=0;
                for(int i=0;i<=data.Count;i++){
                    int a=i==0?0:data[i-1][0],b=i==data.Count?100:data[i][0];
                    if(b-a>best){best=b-a;time=(a+b)/2;at=i;}
                }
                var pose=live.Sample(time/100.0);
                data.Insert(at,new[]{time,(int)Math.Round(pose.lift*100),(int)Math.Round(pose.yaw),
                    (int)Math.Round(pose.radius*100),(int)Math.Round(pose.height*100),(int)Math.Round(pose.spin)});
                Load(data.ToArray());Changed();seek.Value=time;cells[at][0].BringIntoView();
            }
            private void Changed(){if(!building){Pause();Refresh();}}
            private bool Refresh(){
                int n,ms;
                if(!Int32.TryParse(duration.Text,out ms) || ms<400 || ms>3000){
                    notice.Text=L("Длительность 400–3000 мс","Duration 400–3000 ms");return false;
                }
                if(!Int32.TryParse(count.Text,out n) || n<4 || n>24){
                    notice.Text=L("Количество частиц 4–24","Spark count 4–24");return false;
                }
                var keys=ReadRows(-1);if(keys==null)return false;
                var t=new Transition{ms=ms,count=n,keys=keys,shape=shapes[shape.SelectedIndex],color=colour.Text.Trim().TrimStart('#').ToUpperInvariant()};
                if(!t.Valid()){notice.Text=L("Цвет в формате #RRGGBB","Use #RRGGBB colour");return false;}
                if(live==null || live.count!=n || live.shape!=t.shape){
                    var surface=new Transition.Surface(t);
                    var xyz=new Point3DCollection();
                    for(int i=0;i<surface.xyz.Count;i+=3)xyz.Add(new Point3D(-surface.xyz[i],surface.xyz[i+1],surface.xyz[i+2]));
                    fx.Geometry=new MeshGeometry3D{Positions=xyz,TriangleIndices=new Int32Collection(surface.triangles)};
                }
                live=t;
                paint.Color=(Color)ColorConverter.ConvertFromString("#"+t.color);
                notice.Text=L("Кадров · ","Keys · ")+keys.Length+" / 12";
                Draw();return true;
            }
            private void Draw(){
                if(live==null)return;
                var p=live.Sample(seek.Value/100);
                var up=new Vector3D(0,1,0);
                var a=Matrix3D.Identity;a.Rotate(new Quaternion(up,-p.yaw));a.Translate(up*p.lift);
                actor.Transform=new MatrixTransform3D(a);
                var b=Matrix3D.Identity;b.Scale(new Vector3D(p.radius,1,p.radius));b.Rotate(new Quaternion(up,-p.spin));b.Translate(up*p.height);
                fx.Transform=new MatrixTransform3D(b);paint.Opacity=p.opacity;
                cursor.Text=Math.Round(live.ms*seek.Value/100)+L(" мс"," ms");
            }
        }
        private void EditTransition(){
            if(!ApplyLook())return;
            PauseMotion();
            int previous=lookView.SelectedIndex;lookView.SelectedIndex=1;
            try{
                var dialog=new TransitionEditor(this);dialog.Open();
                if(dialog.saved){
                    CommitLook(SelectedLook.slot);
                    LookNotice(lookDoc.transition==null?L("Штатное превращение","Stock transition"):L("Переход применён","Transition applied"));
                }
            }finally{lookView.SelectedIndex=previous;}
        }
    }
}

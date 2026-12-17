using System;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using System.Threading.Tasks;
using System.Web.Script.Serialization;
using System.Windows;
using System.Windows.Controls;
using System.Windows.Media;
using System.Windows.Shapes;
using System.Windows.Threading;

namespace Svs.ModManager {
    internal sealed partial class PlayableWizard {
        public class Timeline {
            public int start,end,speed;
            public bool reverse,inPlace;
            public List<int[]> keys;
        }
        public class MotionPreview {
            public int count {get;set;}
            public double dt {get;set;}
            public string[] names {get;set;}
            public int[] parents {get;set;}
            public string points {get;set;}
            public double[][] travel {get;set;}
            public Timeline timeline {get;set;}
        }
        void EditTimeline(){
            var key=slots[formMenu.SelectedIndex];
            var rig=ReadRig(key);
            if(rig==null || rig.motion==null)return;
            var id=key+rig.sha+"|"+rig.address;
            var dialog=new Window{Owner=view,Title=D("Шкала анимации","Motion timeline"),Width=930,Height=690,
                MaxHeight=SystemParameters.WorkArea.Height,MaxWidth=SystemParameters.WorkArea.Width,WindowStartupLocation=WindowStartupLocation.CenterOwner};
            var layout=new DockPanel{Margin=new Thickness(10)};
            dialog.Content=layout;
            var strip=new StackPanel{Margin=new Thickness(0,8,0,0)};
            DockPanel.SetDock(strip,Dock.Bottom);layout.Children.Add(strip);
            var note=new TextBlock{TextWrapping=TextWrapping.Wrap};
            strip.Children.Add(note);
            var seek=new Slider{Minimum=0,Maximum=1,IsSnapToTickEnabled=true,TickFrequency=1,MinHeight=36};
            strip.Children.Add(seek);
            var buttons=new WrapPanel();
            strip.Children.Add(buttons);
            Func<Panel,string,Button> button=(container,caption)=>{
                var b=new Button{Content=caption,Margin=new Thickness(0,4,4,4),Padding=new Thickness(9,4,9,4)};
                container.Children.Add(b);return b;
            };
            var play=button(buttons,D("Пуск","Play"));
            var first=button(buttons,D("Начало","In"));
            var last=button(buttons,D("Конец","Out"));
            var all=button(buttons,D("Весь клип","Full clip"));
            var reverse=new CheckBox{Content=D("Назад","Reverse"),VerticalAlignment=VerticalAlignment.Center,Margin=new Thickness(5)};
            buttons.Children.Add(reverse);
            var fixedRoot=new CheckBox{Content=D("На месте","In place"),VerticalAlignment=VerticalAlignment.Center,Margin=new Thickness(5)};
            fixedRoot.ToolTip=D("Без отметки Ctrl+M перемещает героя по траектории клипа с учётом коллизий. В бою движением управляет SvS.","When unchecked, Ctrl+M moves the field character along the clip path with collision checks. SvS handles combat movement.");
            buttons.Children.Add(fixedRoot);
            var speed=new ComboBox{ItemsSource=new[]{25,50,75,100,125,150,175,200,250,300,400},SelectedItem=100,Width=75,Margin=new Thickness(4),ToolTip=D("Скорость, %","Speed, %")};
            buttons.Children.Add(speed);
            buttons.Children.Add(new TextBlock{Text="%",VerticalAlignment=VerticalAlignment.Center,Margin=new Thickness(0,0,10,0)});
            var accept=button(buttons,D("Передать в мастер","Use in wizard"));
            var form=new StackPanel{Width=295,Margin=new Thickness(10,0,0,0)};
            var side=new ScrollViewer{Content=form,VerticalScrollBarVisibility=ScrollBarVisibility.Auto};
            DockPanel.SetDock(side,Dock.Right);layout.Children.Add(side);
            var canvas=new Canvas{Background=new SolidColorBrush(Color.FromRgb(25,36,65)),ClipToBounds=true};
            layout.Children.Add(canvas);
            Action<string> label=s=>form.Children.Add(new TextBlock{Text=s,TextWrapping=TextWrapping.Wrap,Margin=new Thickness(0,6,0,6)});
            label(D("Поворот кости · X, Y, Z в градусах","Joint rotation · X, Y, Z in degrees"));
            var joint=new ComboBox{MinHeight=28};form.Children.Add(joint);
            var fields=new WrapPanel();form.Children.Add(fields);
            var angles=Enumerable.Range(0,3).Select(i=>new TextBox{Text="0",Width=80,Margin=new Thickness(0,6,5,0)}).ToArray();
            foreach(var input in angles)fields.Children.Add(input);
            var edits=new WrapPanel();form.Children.Add(edits);
            var add=button(edits,D("Задать ключ","Set key"));
            var remove=button(edits,D("Удалить ключ","Delete key"));
            var keys=new ListBox{Height=138};form.Children.Add(keys);
            label(D("Угол обзора","View angle"));
            var yaw=new Slider{Minimum=-180,Maximum=180,Value=0};form.Children.Add(yaw);
            label(D("Укажите первый и последний кадры кнопками под шкалой. Ключи задают поправку к повороту исходника. Соседние значения интерполируются.","Choose first and last frames below the timeline. Keys offset source rotations. Adjacent adjustments are interpolated."));
            var status=new TextBlock{TextWrapping=TextWrapping.Wrap,Foreground=Brushes.DarkRed};
            form.Children.Add(status);
            var clock=new System.Diagnostics.Stopwatch();
            var timer=new DispatcherTimer{Interval=TimeSpan.FromMilliseconds(20)};
            MotionPreview data=null;
            float[] points=null;
            Timeline timeline=null;
            Line[] lines=null;
            Action pause=()=>{timer.Stop();clock.Stop();play.Content=D("Пуск","Play");};
            Action draw=()=>{
                if(data==null)return;
                var frame=(int)seek.Value;
                var width=canvas.ActualWidth;var height=canvas.ActualHeight;
                double angle=yaw.Value*Math.PI/180;
                var size=Math.Min(width,height)*.52;
                int count=data.names.Length;
                double dx=0,dy=0,dz=0;
                if(data.travel!=null && !timeline.inPlace){
                    var origin=data.travel[timeline.reverse?timeline.end:timeline.start];var v=data.travel[frame];
                    dx=origin[0]-v[0];dy=v[1]-origin[1];dz=v[2]-origin[2];
                    size/=1+Math.Max(Math.Abs(dx),Math.Max(Math.Abs(dy),Math.Abs(dz)));
                }
                Func<int,Point> position=i=>{
                    int idx=(frame*count+i)*3;
                    return new Point(width*.5+((points[idx]+dx)*Math.Cos(angle)+(points[idx+2]+dz)*Math.Sin(angle))*size,
                       height*.5-(points[idx+1]+dy-points[frame*count*3+1])*size);
                };
                for(int i=0;i<count;i++){
                    var a=position(i);var b=position(Math.Max(0,data.parents[i]));
                    var l=lines[i];l.X1=a.X;l.Y1=a.Y;l.X2=b.X;l.Y2=b.Y;
                    l.Stroke=i==joint.SelectedIndex || data.parents[i]==joint.SelectedIndex?Brushes.Gold:Brushes.Turquoise;
                }
                note.Text=String.Format(D("Кадр {0} / {1}    ·    Фрагмент {2}–{3}    ·    {4:F2} с    ·    Ключей {5}","Frame {0} / {1}    ·    Range {2}–{3}    ·    {4:F2} s    ·    Keys {5}"),
                    frame,data.count-1,timeline.start,timeline.end,(timeline.end-timeline.start+1)*data.dt*100/timeline.speed,timeline.keys.Count);
                if(data.travel!=null)note.Text+=String.Format("   Δ XYZ   {0:F3} / {1:F3} / {2:F3} m",-dx,dy,dz);
            };
            bool moving=false,loading=false;
            Action enabled=()=>{
                double dt=data==null?0:data.dt*100/timeline.speed;
                accept.IsEnabled=play.IsEnabled=data!=null && dt>=.008 && dt<=1 && (timeline.end-timeline.start+1)*dt<=61;
                status.Text=accept.IsEnabled?"":D("Проверьте скорость и длину клипа.","Check speed and duration.");
                draw();
            };
            Func<Timeline,Task> load=async draft=>{
                pause();loading=true;buttons.IsEnabled=form.IsEnabled=seek.IsEnabled=false;
                status.Text=D("Подготовка кадров…","Preparing frames…");
                try{
                    var args=new{sha=rig.sha,address=rig.address,motion=rig.motion,timelineOnly=true,timeline=draft};
                    var result=await Task.Run(()=>new JavaScriptSerializer{MaxJsonLength=8000000}.Deserialize<MotionPreview>(run("hero-preview",args)));
                    if(!dialog.IsVisible)return;
                    var raw=Convert.FromBase64String(result.points);
                    if(raw.Length!=result.count*result.names.Length*12)throw new InvalidDataException("Frames");
                    points=new float[raw.Length/4];Buffer.BlockCopy(raw,0,points,0,raw.Length);
                    var index=joint.SelectedIndex;
                    bool init=data==null;data=result;timeline=result.timeline;
                    canvas.Children.Clear();
                    lines=data.names.Select(n=>new Line{StrokeThickness=4,StrokeStartLineCap=PenLineCap.Round,StrokeEndLineCap=PenLineCap.Round,ToolTip=n}).ToArray();
                    for(int i=0;i<lines.Length;i++){
                        int j=i;lines[i].MouseLeftButtonDown+=delegate{joint.SelectedIndex=j;};
                        canvas.Children.Add(lines[i]);
                    }
                    joint.ItemsSource=data.names;joint.SelectedIndex=Math.Max(0,index);
                    seek.Maximum=data.count-1;
                    if(init)seek.Value=timeline.start;
                    reverse.IsChecked=timeline.reverse;
                    fixedRoot.IsEnabled=data.travel!=null;fixedRoot.IsChecked=timeline.inPlace;
                    if(!speed.Items.Contains(timeline.speed))speed.ItemsSource=speed.Items.Cast<int>().Concat(new[]{timeline.speed}).OrderBy(i=>i).ToArray();
                    speed.SelectedItem=timeline.speed;
                    keys.ItemsSource=timeline.keys.Select(k=>k[0]+" · "+data.names[k[1]]+" · "+String.Join("/",k.Skip(2))).ToArray();
                    enabled();
                }catch(Exception ex){status.Text=ex.GetBaseException().Message;}
                finally{loading=false;buttons.IsEnabled=form.IsEnabled=seek.IsEnabled=data!=null;}
            };
            int start=0;
            timer.Tick+=delegate{
                int frame=start+(timeline.reverse?-1:1)*(int)(clock.Elapsed.TotalSeconds*timeline.speed/(100*data.dt));
                if(frame<timeline.start || frame>timeline.end)pause();
                moving=true;seek.Value=Math.Max(timeline.start,Math.Min(timeline.end,frame));moving=false;
            };
            play.Click+=delegate{
                if(timer.IsEnabled){pause();return;}
                start=(int)seek.Value;
                if(start<timeline.start || start>timeline.end || start==(timeline.reverse?timeline.start:timeline.end))
                    start=timeline.reverse?timeline.end:timeline.start;
                clock.Restart();timer.Start();play.Content=D("Пауза","Pause");
            };
            first.Click+=delegate{pause();if(seek.Value<timeline.end)timeline.start=(int)seek.Value;enabled();};
            last.Click+=delegate{pause();if(seek.Value>timeline.start)timeline.end=(int)seek.Value;enabled();};
            all.Click+=delegate{pause();timeline.start=0;timeline.end=data.count-1;enabled();};
            reverse.Click+=delegate{pause();timeline.reverse=reverse.IsChecked==true;draw();};
            fixedRoot.Click+=delegate{pause();timeline.inPlace=fixedRoot.IsChecked==true;draw();};
            speed.SelectionChanged+=delegate{if(!loading && speed.SelectedItem!=null){pause();timeline.speed=(int)speed.SelectedItem;enabled();}};
            seek.ValueChanged+=delegate{if(!moving)pause();draw();};
            canvas.SizeChanged+=delegate{draw();};yaw.ValueChanged+=delegate{draw();};joint.SelectionChanged+=delegate{draw();};
            keys.SelectionChanged+=delegate{
                if(loading || keys.SelectedIndex<0)return;
                pause();var k=timeline.keys[keys.SelectedIndex];seek.Value=k[0];joint.SelectedIndex=k[1];
                for(int i=0;i<3;i++)angles[i].Text=k[i+2].ToString();
            };
            Action<bool> update=async erase=>{
                var edit=new int[]{(int)seek.Value,joint.SelectedIndex,0,0,0};
                if(!erase)for(int i=0;i<3;i++){
                    if(!Int32.TryParse(angles[i].Text,out edit[i+2]) || Math.Abs((long)edit[i+2])>180){status.Text="−180° … 180°";return;}
                }
                var next=timeline.keys.Where(k=>k[0]!=edit[0] || k[1]!=edit[1]).ToList();
                if(!erase)next.Add(edit);
                await load(new Timeline{start=timeline.start,end=timeline.end,speed=timeline.speed,reverse=timeline.reverse,inPlace=timeline.inPlace,keys=next});
            };
            add.Click+=delegate{update(false);};remove.Click+=delegate{update(true);};
            accept.Click+=delegate{dialog.DialogResult=true;};
            dialog.Loaded+=async delegate{await load(rig.timeline);};
            dialog.Closed+=delegate{pause();};
            if(dialog.ShowDialog()==true){
                rig.timeline=timeline;motions[id]=rig;
                Status.Text=note.Text;
            }
        }
    }
}

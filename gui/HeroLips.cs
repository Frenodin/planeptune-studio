using System;
using System.IO;
using System.Collections.Generic;
using System.Linq;
using System.Windows;
using System.Windows.Controls;
using System.Windows.Media;
using System.Windows.Shapes;
using System.Windows.Threading;
using Planeptune.Characters;

namespace Svs.ModManager {
    internal sealed partial class PlayableWizard {
        public class LipCue {
            public int start,duration,level;
            public override string ToString(){
                return start+" – "+(start+duration)+D(" мс     ·     Рот "," ms     ·     Mouth ")+level;
            }
        }
        public class LipTrack {
            public string sha;
            public LipCue[] cues;
        }
        Dictionary<string,LipTrack> lipTracks=new Dictionary<string,LipTrack>();
        static LipTrack EditLips(Window owner,string file,string sha,LipTrack track){
            var original=VoiceEnvelope.Read(File.ReadAllBytes(file));
            int total=original.Length*20;
            var rows=(track==null || track.sha!=sha?new LipCue[0]:track.cues).ToList();
            var panel=new DockPanel{Margin=new Thickness(16)};
            var win=new Window{Owner=owner,Title=D("Синхронизация губ","Lip sync"),
                WindowStartupLocation=WindowStartupLocation.CenterOwner,Width=800,Height=560,MinWidth=690,MinHeight=500,
                Background=SystemColors.WindowBrush,Content=panel};
            Action<FrameworkElement,Dock> add=(child,edge)=>{DockPanel.SetDock(child,edge);panel.Children.Add(child);};
            var hint=new TextBlock{Text=D("Выделите участок мышью или задайте время с шагом 20 мс. Вне выделенных участков рот движется по громкости речи.",
                "Drag on the track or enter times in 20 ms steps. Outside the marked intervals, speech volume drives the mouth."),TextWrapping=TextWrapping.Wrap};
            add(hint,Dock.Top);
            var canvas=new Canvas{Background=new SolidColorBrush(Color.FromRgb(238,243,251)),Height=114,
                ClipToBounds=true,Margin=new Thickness(0,12,0,4)};
            add(canvas,Dock.Top);
            var axis=new TextBlock{Text="0   ·   "+D("Авто — синий, ручная поза — фиолетовый","Auto in blue, manual in purple")+"    ·    "+total+D(" мс"," ms")};
            add(axis,Dock.Top);
            var form=new StackPanel{Orientation=Orientation.Horizontal,Margin=new Thickness(0,12,0,10)};
            add(form,Dock.Top);
            Action<string> label=s=>form.Children.Add(new TextBlock{Text=s,VerticalAlignment=VerticalAlignment.Center,Margin=new Thickness(0,0,6,0)});
            Func<string,TextBox> field=s=>{
                label(s);
                var input=new TextBox{Width=72,VerticalContentAlignment=VerticalAlignment.Center,Margin=new Thickness(0,0,14,0)};
                form.Children.Add(input);return input;
            };
            var start=field(D("Начало, мс","Start, ms"));
            var length=field(D("Длина, мс","Length, ms"));
            label(D("Рот","Mouth"));
            var level=new ComboBox{ItemsSource=new[]{"0 · "+D("закрыт","closed"),"1","2","3","4 · "+D("открыт","open")},
                Width=108,SelectedIndex=2,VerticalContentAlignment=VerticalAlignment.Center};
            form.Children.Add(level);
            Func<Panel,string,Button> button=(container,s)=>{
                var b=new Button{Content=s,Padding=new Thickness(10,5,10,5),Margin=new Thickness(6,0,0,0)};
                container.Children.Add(b);return b;
            };
            var apply=button(form,D("Добавить","Add"));
            var actions=new StackPanel{Orientation=Orientation.Horizontal,HorizontalAlignment=HorizontalAlignment.Right};
            add(actions,Dock.Bottom);
            var back=button(actions,D("Назад","Back"));back.IsCancel=true;
            var play=button(actions,D("Слушать участок","Play range"));
            var clear=button(actions,D("Новый участок","New range"));
            var remove=button(actions,D("Удалить","Delete"));
            var done=button(actions,D("Готово","Done"));
            var status=new TextBlock{Margin=new Thickness(0,8,0,10),TextWrapping=TextWrapping.Wrap};
            add(status,Dock.Bottom);
            var list=new ListBox{ItemsSource=rows,FontSize=14};
            panel.Children.Add(list);
            var player=new MediaPlayer();
            var timer=new DispatcherTimer{Interval=TimeSpan.FromMilliseconds(20)};
            var cursor=new Line{Y1=0,Y2=114,Stroke=Brushes.DarkOrange,StrokeThickness=2};
            int stop=0;
            Action pause=()=>{timer.Stop();player.Pause();cursor.Visibility=Visibility.Hidden;};
            win.Closed+=delegate{timer.Stop();player.Close();};
            player.MediaFailed+=(s,e)=>{pause();status.Text=e.ErrorException.Message;};
            player.MediaEnded+=delegate{pause();};
            timer.Tick+=delegate{
                double ms=player.Position.TotalMilliseconds;
                if(ms>=stop){pause();return;}
                cursor.X1=cursor.X2=ms/total*canvas.ActualWidth;
            };
            player.Open(new Uri(file,UriKind.Absolute));
            Func<LipCue> current=()=>{
                int a,d;
                if(!Int32.TryParse(start.Text,out a) || !Int32.TryParse(length.Text,out d) ||
                    a<0 || a%20!=0 || a>=total || d<20 || d%20!=0 || d>total-a)return null;
                return new LipCue{start=a,duration=d,level=level.SelectedIndex};
            };
            bool changing=false,dirty=false;
            Action draw=()=>{
                if(changing)return;
                var cue=current();
                var selected=list.SelectedItem as LipCue;
                var pending=rows.Where(r=>r!=selected).ToList();
                if(cue!=null)pending.Add(cue);
                var levels=(byte[])original.Clone();
                bool valid=cue!=null;
                int end=0;
                try{
                    foreach(var r in pending.OrderBy(r=>r.start))
                        end=VoiceEnvelope.Overlay(levels,end,r.start,r.duration,r.level);
                }catch(InvalidDataException){valid=false;}
                apply.IsEnabled=valid;play.IsEnabled=cue!=null;remove.IsEnabled=selected!=null;
                apply.Content=selected==null?D("Добавить","Add"):D("Изменить","Update");
                done.IsEnabled=!dirty || valid;
                status.Foreground=valid?SystemColors.ControlTextBrush:Brushes.Firebrick;
                status.Text=!valid?D("Проверьте границы, шаг 20 мс и пересечения участков.","Check bounds, 20 ms steps and overlapping ranges."):
                    dirty?D("Нажмите «Готово», чтобы применить правку и закрыть окно.","Done applies this edit and closes the window."):
                    D("Ручных участков · ","Manual ranges · ")+rows.Count;
                double w=canvas.ActualWidth;
                canvas.Children.Clear();
                Action<double,double,double,double,Brush> rect=(x,y,width,height,brush)=>{
                    var bar=new Rectangle{Width=width,Height=height,Fill=brush,IsHitTestVisible=false};
                    Canvas.SetLeft(bar,x);Canvas.SetTop(bar,y);canvas.Children.Add(bar);
                };
                if(cue!=null)rect(w*cue.start/total,0,w*cue.duration/total,114,Brushes.LightCyan);
                var graph=new StreamGeometry();
                using(var ctx=graph.Open()){
                    for(int i=0;i<original.Length;i++){
                        double x=w*(i+.5)/original.Length;
                        ctx.BeginFigure(new Point(x,80),false,false);
                        ctx.LineTo(new Point(x,77-original[i]*17),true,false);
                    }
                }
                graph.Freeze();
                canvas.Children.Add(new System.Windows.Shapes.Path{Data=graph,Stroke=Brushes.SteelBlue,
                    StrokeThickness=Math.Max(1,w/original.Length-.8),IsHitTestVisible=false});
                foreach(var r in (valid?pending:rows))
                    rect(w*r.start/total,105-r.level*4,w*r.duration/total,5,Brushes.MediumPurple);
                canvas.Children.Add(cursor);cursor.Visibility=timer.IsEnabled?Visibility.Visible:Visibility.Hidden;
            };
            Action<LipCue> select=cue=>{
                changing=true;
                start.Text=cue.start.ToString();length.Text=cue.duration.ToString();level.SelectedIndex=cue.level;
                dirty=false;changing=false;draw();
            };
            Action fresh=()=>{
                list.SelectedIndex=-1;
                int a=rows.Count==0?0:rows.Last().start+rows.Last().duration;
                if(a>=total)a=0;
                select(new LipCue{start=a,duration=Math.Min(100,total-a),level=2});
            };
            list.SelectionChanged+=delegate{if(list.SelectedItem!=null)select((LipCue)list.SelectedItem);};
            clear.Click+=delegate{fresh();};
            remove.Click+=delegate{
                rows.Remove((LipCue)list.SelectedItem);list.Items.Refresh();fresh();
            };
            Action commit=()=>{
                var cue=current();
                rows.Remove(list.SelectedItem as LipCue);rows.Add(cue);
                rows.Sort((a,b)=>a.start.CompareTo(b.start));
                list.Items.Refresh();list.SelectedItem=cue;list.ScrollIntoView(cue);select(cue);
            };
            apply.Click+=delegate{if(apply.IsEnabled)commit();};
            done.Click+=delegate{if(!done.IsEnabled)return;if(dirty)commit();win.DialogResult=true;};
            play.Click+=delegate{
                var cue=current();if(cue==null)return;
                stop=cue.start+cue.duration;player.Position=TimeSpan.FromMilliseconds(cue.start);
                player.Play();cursor.Visibility=Visibility.Visible;timer.Start();
            };
            start.TextChanged+=delegate{if(!changing){dirty=true;draw();}};
            length.TextChanged+=delegate{if(!changing){dirty=true;draw();}};
            level.SelectionChanged+=delegate{if(!changing){dirty=true;draw();}};
            canvas.SizeChanged+=delegate{draw();};
            int anchor=0;
            Func<int> tick=()=>Math.Max(0,Math.Min(original.Length-1,(int)(System.Windows.Input.Mouse.GetPosition(canvas).X/canvas.ActualWidth*original.Length)));
            Action drag=()=>{
                int b=tick();changing=true;
                start.Text=(Math.Min(anchor,b)*20).ToString();
                length.Text=((Math.Abs(anchor-b)+1)*20).ToString();
                changing=false;dirty=true;draw();
            };
            canvas.MouseLeftButtonDown+=delegate{anchor=tick();canvas.CaptureMouse();drag();};
            canvas.MouseMove+=delegate{if(canvas.IsMouseCaptured)drag();};
            canvas.MouseLeftButtonUp+=delegate{if(canvas.IsMouseCaptured){drag();canvas.ReleaseMouseCapture();}};
            if(rows.Count==0)fresh();else list.SelectedIndex=0;
            return win.ShowDialog()==true?new LipTrack{sha=sha,cues=rows.ToArray()}:null;
        }
    }
}

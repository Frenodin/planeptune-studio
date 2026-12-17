using System;
using System.Collections.Generic;
using System.Linq;
using System.Windows;
using System.Windows.Controls;
using System.Windows.Controls.Primitives;
using System.Windows.Media;
using Planeptune.Rules;

namespace Svs.ModManager {
    internal sealed partial class RuleGraph : Window {
        internal BattleRule[] Output;
        internal bool ToLua;
        readonly Canvas board=new Canvas{Width=1400,Height=900};
        readonly Canvas wires=new Canvas{IsHitTestVisible=false};
        readonly List<BattleRule> rows=new List<BattleRule>();
        readonly List<Border> nodes=new List<Border>();
        readonly List<Func<bool>> validate=new List<Func<bool>>();
        readonly List<Point> positions=new List<Point>();
        readonly TextBlock status=new TextBlock{Margin=new Thickness(10),TextWrapping=TextWrapping.Wrap};
        readonly ScrollViewer viewport=new ScrollViewer{HorizontalScrollBarVisibility=ScrollBarVisibility.Auto,VerticalScrollBarVisibility=ScrollBarVisibility.Auto};
        int output=-1;
        string T(string ru,string en){return EditorText.English?en:ru;}
        Brush ColorOf(string name){return (Brush)FindResource(name);}
        Button Btn(string name,Action click){
            var b=new Button{Content=name,Margin=new Thickness(3),Padding=new Thickness(8,4,8,4)};
            b.Click+=delegate{click();};
            return b;
        }
        internal RuleGraph(BattleRule[] data){
            Title=T("Схема логики боя","Battle logic graph");
            Width=1100;Height=690;MinWidth=650;MinHeight=400;
            WindowStartupLocation=WindowStartupLocation.CenterOwner;
            Background=ColorOf("MenuRail");
            var root=new DockPanel();
            var top=new WrapPanel{Margin=new Thickness(6)};
            DockPanel.SetDock(top,Dock.Top);root.Children.Add(top);
            top.Children.Add(Btn(T("+ Правило","+ Rule"),Add));
            top.Children.Add(Btn(T("Упорядочить","Arrange"),Arrange));
            top.Children.Add(Btn(T("Проверить","Simulate"),Simulate));
            top.Children.Add(Btn(T("В скрипт Lua","Create Lua script"),delegate{
                if(Check()){Output=rows.ToArray();ToLua=true;DialogResult=true;}
            }));
            top.Children.Add(Btn(T("Применить","Apply"),delegate{if(Check()){Output=rows.ToArray();DialogResult=true;}}));
            var cancel=Btn(T("Отмена","Cancel"),Close);cancel.IsCancel=true;top.Children.Add(cancel);
            top.Children.Add(Btn(T("Импорт…","Import…"),delegate{Exchange(false);}));
            top.Children.Add(Btn(T("В файл…","Save file…"),delegate{Exchange(true);}));
            status.Foreground=ColorOf("Ink");
            DockPanel.SetDock(status,Dock.Bottom);root.Children.Add(status);
            board.Background=ColorOf("MenuGrid");
            viewport.Content=board;root.Children.Add(viewport);
            Content=root;
            if(data!=null)rows.AddRange(data.Select(r=>r.Copy()));
            Arrange();
            Hint();
        }
        void Hint(){
            status.Text=T("Выберите «Выход» и затем вход следующего узла. Щелчок по входу без выбора возвращает запуск с начала боя. Перемещайте узлы за заголовок.",
                          "Choose Out, then a later input. Click an input alone to reset to battle start. Drag nodes by the title bar.");
        }
        bool Check(){
            for(int i=0;i<validate.Count;i++)if(!validate[i]()){
                status.Text=T("Проверьте значения в узле ","Check values in node ")+"#"+(i+1);
                nodes[i].BringIntoView();return false;
            }
            return true;
        }
        void Add(){
            if(!Check())return;
            if(rows.Count>=12){status.Text=T("Максимум 12 узлов","Up to 12 nodes");return;}
            rows.Add(new BattleRule{after=output+1});Arrange();
            nodes.Last().BringIntoView();
        }
        void Remove(int index){
            if(!validate.Where((v,i)=>i!=index).All(v=>v())){status.Text=T("Исправьте другие узлы.","Check the other nodes.");return;}
            var source=rows[index].after;
            rows.RemoveAt(index);
            foreach(var r in rows)r.after=r.after==index+1?source:r.after>index+1?r.after-1:r.after;
            Arrange();Hint();
        }
        void Arrange(){
            positions.Clear();var depth=new List<int>{-1};var lanes=new int[12];
            foreach(var r in rows){
                int column=depth[r.after]+1;
                depth.Add(column);positions.Add(new Point(18+column*337,20+lanes[column]++*268));
            }
            if(nodes.Count!=rows.Count)Draw();
            else{for(int i=0;i<nodes.Count;i++)Place(i);Wires();}
        }
        void Connect(int target){
            if(!Check())return;
            if(output>=target){
                status.Text=T("Связь возможна только с более поздним узлом. Циклы запрещены.","Choose a later node. Cycles are not allowed.");
                return;
            }
            rows[target].after=output+1;
            Draw();Hint();
        }
        void Place(int i){
            Canvas.SetLeft(nodes[i],positions[i].X);Canvas.SetTop(nodes[i],positions[i].Y);
        }
        void Wires(){
            wires.Children.Clear();
            board.Width=Math.Max(1024,positions.Select(p=>p.X+328).DefaultIfEmpty().Max());
            board.Height=Math.Max(600,positions.Select(p=>p.Y+268).DefaultIfEmpty().Max());
            for(int i=0;i<rows.Count;i++){
                var r=rows[i];if(r.after==0)continue;
                var start=positions[r.after-1]+new Vector(300,61);
                var end=positions[i]+new Vector(0,61);
                var g=new PathGeometry();
                var f=new PathFigure{StartPoint=start};
                f.Segments.Add(new BezierSegment(start+new Vector(65,0),end-new Vector(65,0),end,true));
                g.Figures.Add(f);
                wires.Children.Add(new System.Windows.Shapes.Path{Data=g,Stroke=ColorOf("MenuFocus"),StrokeThickness=3});
            }
        }
        void Draw(){
            output=-1;
            board.Children.Clear();board.Children.Add(wires);nodes.Clear();validate.Clear();
            for(int i=0;i<rows.Count;i++)CreateNode(i);
            Wires();
        }
        void CreateNode(int i){
            var r=rows[i];
            var content=new StackPanel();
            var box=new Border{Child=content,Width=300,Background=ColorOf("MenuField"),BorderBrush=ColorOf("Accent"),BorderThickness=new Thickness(2)};
            nodes.Add(box);board.Children.Add(box);Place(i);
            var head=new DockPanel{Background=ColorOf("MenuHeader"),Height=35};
            var remove=Btn("×",delegate{Remove(i);});DockPanel.SetDock(remove,Dock.Right);head.Children.Add(remove);
            var title=new TextBlock{Text=T("Правило  #","Rule  #")+(i+1),FontWeight=FontWeights.Bold,Foreground=ColorOf("Ink"),Margin=new Thickness(9,6,0,0)};
            var drag=new Grid{Background=Brushes.Transparent,Cursor=System.Windows.Input.Cursors.SizeAll};
            drag.Children.Add(title);head.Children.Add(drag);content.Children.Add(head);
            Vector offset=new Vector();
            drag.MouseLeftButtonDown+=delegate(object o,System.Windows.Input.MouseButtonEventArgs e){
                offset=e.GetPosition(board)-positions[i];drag.CaptureMouse();
            };
            drag.MouseMove+=delegate(object o,System.Windows.Input.MouseEventArgs e){
                if(!drag.IsMouseCaptured)return;
                Point p=e.GetPosition(board)-offset;
                positions[i]=new Point(Math.Max(0,p.X),Math.Max(0,p.Y));Place(i);Wires();
            };
            drag.MouseLeftButtonUp+=delegate{drag.ReleaseMouseCapture();};
            var ports=new DockPanel{Height=44};
            var send=Btn(T("Выход  ●","Out  ●"),delegate{
                output=i;foreach(var n in nodes)n.BorderBrush=ColorOf("Accent");box.BorderBrush=ColorOf("MenuCyan");
                status.Text=T("Выберите вход после ","Select an input after ")+"#"+(i+1);
            });
            DockPanel.SetDock(send,Dock.Right);ports.Children.Add(send);
            ports.Children.Add(Btn("●  "+(r.after==0?T("Начало боя","Battle start"):T("После #","After #")+r.after),delegate{Connect(i);}));
            content.Children.Add(ports);
            var grid=new UniformGrid{Columns=2,Margin=new Thickness(6)};
            var signal=new ComboBox{ItemsSource=T("Таймер|Потеря HP|Прирост HP","Timer|HP loss|HP gain").Split('|'),SelectedIndex=r.signal};
            var action=new ComboBox{ItemsSource=T("Вернуть %|Отнять %|Задать HP %","Recover %|Drain %|Set HP to %").Split('|'),SelectedIndex=r.action};
            grid.Children.Add(signal);grid.Children.Add(action);
            var labels=T("HP ≤ %|Доля %|Пауза, с|Срабатываний","HP ≤ %|Amount %|Delay (s)|Uses").Split('|');
            var fields=new[]{r.hp,r.amount,r.seconds,r.limit}.Select(n=>new TextBox{Text=n.ToString(),MaxLength=3,Height=29}).ToArray();
            for(int k=0;k<4;k++){
                var cell=new StackPanel{Margin=new Thickness(2,0,2,2)};
                cell.Children.Add(new TextBlock{Text=labels[k]});cell.Children.Add(fields[k]);grid.Children.Add(cell);
            }
            content.Children.Add(grid);
            validate.Add(delegate{
                var copy=r.Copy();copy.signal=signal.SelectedIndex;copy.action=action.SelectedIndex;
                if(!Int32.TryParse(fields[0].Text,out copy.hp)||!Int32.TryParse(fields[1].Text,out copy.amount)||
                    !Int32.TryParse(fields[2].Text,out copy.seconds)||!Int32.TryParse(fields[3].Text,out copy.limit)||!copy.Valid(i))return false;
                r.hp=copy.hp;r.amount=copy.amount;r.limit=copy.limit;r.seconds=copy.seconds;r.signal=copy.signal;r.action=copy.action;return true;
            });
        }
        void Simulate(){
            if(!Check())return;
            var model=new BattleLogic(rows.ToArray());
            var trace=new List<string>();
            uint hp=100;
            for(int t=0;t<=10;t++){
                if(t==1)hp=50;
                hp=model.Sample(hp,100,t,delegate(int id,int count,long before,long after){
                    if(trace.Count<15)trace.Add(t+"s #"+id+"  "+before+" → "+after);
                });
            }
            status.Text=T("10 с · 100 HP, на 1-й секунде 50 HP. Итог ","10 s · 100 HP, set to 50 at 1 s. Final ")+hp+" HP    "+String.Join("   ·   ",trace);
        }
    }
}

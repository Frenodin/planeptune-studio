using System;
using System.Linq;
using System.Windows;
using System.Windows.Controls;
using System.Windows.Media;

namespace Svs.ModManager {
    internal sealed partial class ModsPage {
        void DrawGraph(){
            var canvas=UI<Canvas>("Graph");
            canvas.Children.Clear();
            var active=data.packages.Where(r=>r.active).ToDictionary(r=>r.id);
            var positions=data.order.Select((key,i)=>new{key,i}).ToDictionary(p=>p.key,p=>p.i);
            var issues=data.Issues;
            canvas.Width=740;
            canvas.Height=18+Math.Max(60*active.Count,60*issues.Length);
            var link=Brushes.SteelBlue;
            var alert=Brushes.IndianRed;
            var fixedLink=Brushes.SeaGreen;
            UI<TextBlock>("GraphHint").Text=M("Сверху вниз — порядок загрузки. Синие стрелки ведут от зависимостей к модам. Красный — конфликт, зелёный — выбор сохранён.",
                "Top to bottom is load order. Blue arrows go from requirements to mods. Red means a conflict, green a saved choice.")+
                (active.Count==0?"  "+L("LibraryEmpty"):"")+"\n"+data.conflict;
            Action<UIElement,double,double> place=(e,x,y)=>{Canvas.SetLeft(e,x);Canvas.SetTop(e,y);canvas.Children.Add(e);};
            Func<double,double,double,string,Button> node=(x,y,width,title)=>{
                var button=new Button{Width=width,Height=46,Padding=new Thickness(10,2,10,2),Content=new TextBlock{
                    Text=title,TextTrimming=TextTrimming.CharacterEllipsis,VerticalAlignment=VerticalAlignment.Center},
                    HorizontalContentAlignment=HorizontalAlignment.Left};
                place(button,x,y);return button;
            };
            Action<Point,Point,Brush,int> edge=(a,b,color,lane)=>{
                double offset=lane<0?50:-35-12*(lane%7);
                var figure=new PathFigure{StartPoint=a};
                figure.Segments.Add(new BezierSegment(new Point(a.X+offset,a.Y),new Point(b.X-Math.Abs(offset),b.Y),b,true));
                var path=new System.Windows.Shapes.Path{Data=new PathGeometry(new[]{figure}),Stroke=color,StrokeThickness=1.7};
                place(path,0,0);
                place(new System.Windows.Shapes.Polygon{Fill=color,Points=new PointCollection{b,new Point(b.X-7,b.Y-4),new Point(b.X-7,b.Y+4)}},0,0);
            };
            foreach(string key in data.order){
                int i=positions[key];
                var row=active[key];
                foreach(var dep in row.dependencies){
                    int j;
                    if(positions.TryGetValue(dep.id,out j))edge(new Point(105,j*60+38),new Point(105,i*60+26),link,i-j);
                }
                var item=node(105,i*60+9,280,row.Rank+"   "+row.Title+"\n"+row.version);
                item.ToolTip=row.id+"\n"+String.Join("\n",row.dependencies.Select(d=>d.ToString()));
                item.Click+=delegate{
                    UI<TabControl>("Tabs").SelectedIndex=0;
                    filter.SelectedIndex=0;UI<ComboBox>("Labels").SelectedIndex=0;search.Clear();
                    grid.SelectedItem=row;grid.ScrollIntoView(row);
                };
            }
            for(int index=0;index<issues.Length;index++){
                var field=issues[index];
                var color=field.selected!=null?fixedLink:alert;
                foreach(var offer in field.offers){
                    int i;
                    if(positions.TryGetValue(offer.owner,out i))edge(new Point(385,i*60+32),new Point(472,index*60+32),color,-1);
                }
                var heading=field.FileConflict?System.IO.Path.GetFileName(field.offers[0].path):
                    (EditorText.English?field.en:field.ru)+" #"+field.record+" · "+field.field;
                var choice=node(472,index*60+9,255,heading+
                    "\n"+String.Join(" / ",field.offers.Select(o=>(o.sha==field.selected?"✓ ":"")+o.ShortValue)));
                choice.BorderBrush=color;choice.BorderThickness=new Thickness(2);
                choice.ToolTip=String.Join("\n",field.offers.Select(o=>o.owner+" · "+o.ShortValue));
                choice.Click+=delegate{
                    UI<TabItem>("FieldsTab").IsSelected=true;
                    var box=UI<StackPanel>("FieldRows").Children.OfType<Border>().FirstOrDefault(b=>Equals(b.Tag,field.key));
                    if(box!=null)box.Dispatcher.BeginInvoke(new Action(()=>box.BringIntoView()));
                };
            }
        }
    }
}

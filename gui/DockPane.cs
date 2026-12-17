using System;
using System.Windows;
using System.Windows.Controls;
using System.Windows.Input;
using System.Windows.Automation;
using System.Windows.Data;

namespace Svs.ModManager {
    internal sealed class DockPane {
        readonly Window owner;
        readonly Border host;
        readonly Grid parent;
        readonly TextBlock heading;
        readonly Button side,pin;
        readonly Func<string> title;
        readonly Action move,layout;
        readonly HorizontalAlignment alignment;
        Window detached;
        int index;
        double width;
        internal bool Floating {get{return detached!=null;}}
        internal DockPane(Window owner,Border host,Func<string> title,Action move,Action layout){
            this.owner=owner;this.host=host;this.title=title;this.move=move;this.layout=layout;
            parent=(Grid)host.Parent;
            alignment=host.HorizontalAlignment;
            var content=host.Child;host.Child=null;
            var frame=new DockPanel();
            var bar=new DockPanel{Margin=new Thickness(0,0,0,5),LastChildFill=true};
            DockPanel.SetDock(bar,Dock.Top);
            pin=Control(bar,"↗",Toggle);side=Control(bar,"⇄",delegate{move();layout();});
            heading=new TextBlock{VerticalAlignment=VerticalAlignment.Center,TextTrimming=TextTrimming.CharacterEllipsis,
                FontSize=12,FontWeight=FontWeights.SemiBold,Cursor=Cursors.SizeAll};
            heading.SetResourceReference(TextBlock.ForegroundProperty,"Muted");
            heading.MouseLeftButtonDown+=delegate(object sender,MouseButtonEventArgs e){
                if(e.ClickCount==2){Toggle();e.Handled=true;}
                else if(Floating && e.LeftButton==MouseButtonState.Pressed)detached.DragMove();
            };
            bar.Children.Add(heading);frame.Children.Add(bar);frame.Children.Add(content);host.Child=frame;
            host.IsVisibleChanged+=delegate{if(Floating && host.Visibility==Visibility.Collapsed)detached.Close();};
            Update();
        }
        static Button Control(Panel bar,string glyph,Action command){
            var b=new Button{Content=glyph,Padding=new Thickness(0),Width=30,Height=24,MinHeight=22,Margin=new Thickness(3,0,0,0),FontSize=15};
            DockPanel.SetDock(b,Dock.Right);bar.Children.Add(b);
            b.Click+=delegate{command();};
            return b;
        }
        internal void Update(){
            bool en=EditorText.English;
            string label=title();
            heading.Text=label;
            pin.Content=Floating?"↙":"↗";
            pin.ToolTip=Floating?(en?"Dock panel":"Закрепить панель"):(en?"Float panel":"Отделить панель");
            side.ToolTip=en?"Switch sides":"Перенести на другую сторону";
            side.Visibility=Floating?Visibility.Collapsed:Visibility.Visible;
            heading.ToolTip=pin.ToolTip;
            AutomationProperties.SetName(pin,(string)pin.ToolTip);
            AutomationProperties.SetName(side,(string)side.ToolTip);
            if(Floating)detached.Title=label;
        }
        internal void Toggle(){
            if(Floating){detached.Close();return;}
            width=host.Width;
            index=parent.Children.IndexOf(host);
            var w=new Window{Owner=owner,ShowInTaskbar=false,WindowStartupLocation=WindowStartupLocation.CenterOwner,
                Width=Math.Max(width+36,345),Height=Math.Max(390,Math.Min(800,owner.ActualHeight)),MinWidth=310,MinHeight=270,
                FontSize=owner.FontSize,FontFamily=owner.FontFamily,Resources=owner.Resources};
            w.SetBinding(FrameworkElement.DataContextProperty,new Binding("DataContext"){Source=parent});
            detached=w;
            parent.Children.Remove(host);
            host.Width=Double.NaN;host.HorizontalAlignment=HorizontalAlignment.Stretch;
            w.Content=host;
            w.Closed+=delegate{
                w.Content=null;detached=null;
                host.Width=width;host.HorizontalAlignment=alignment;
                parent.Children.Insert(Math.Min(index,parent.Children.Count),host);
                Update();if(owner.IsVisible)layout();
            };
            Update();w.Show();layout();
        }
    }
}

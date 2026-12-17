// Standalone .NET Framework example. It has no reference to Studio.exe or the game.
using System;
using System.IO;
using System.Linq;
using System.Reflection;
using System.Security.Cryptography;
using System.Text;
using System.Windows;
using System.Windows.Automation;
using System.Windows.Controls;
using System.Windows.Media;
using Planeptune.Extensions;

public static class SelectionInspector {
    static Manifest Describe(){
        string path=Assembly.GetExecutingAssembly().Location;
        string hash;
        using(var sha=SHA256.Create())
        using(var file=File.OpenRead(path))
            hash=BitConverter.ToString(sha.ComputeHash(file)).Replace("-","").ToLowerInvariant();
        return new Manifest{
            api=Api.Version,id="example.inspector",entry=Path.GetFileName(path),sha256=hash,
            ru="Инспектор выделения",en="Selection inspector",
            capabilities=new[]{"selection.read","panel.show","record.pin"},
            actions=new[]{
                new Operation{id="inspect",kind="panel",ru="Характеристики",en="Statistics",categories=new[]{"hero","enemy"}},
                new Operation{id="pin",kind="command",ru="Закрепить карточку",en="Pin record"}
            }
        };
    }

    [STAThread] public static int Main(string[] args){
        if(args.Length==1 && args[0]=="--studio-extension")return Api.Run(Handle);
        Console.OutputEncoding=new UTF8Encoding(false);
        var spec=Describe();
        if(args.Length==1 && args[0]=="--manifest"){
            spec.Validate(Api.Version,Api.Available,true);
            Console.WriteLine(Api.Json().Serialize(spec));
            return 0;
        }
        Console.WriteLine("API "+spec.api+" | "+String.Join(", ",spec.capabilities));
        try{
            int host=args.Length>0?Int32.Parse(args[0]):Api.Version;
            var available=args.Length>1?args[1].Split(','):Api.Available;
            spec.Validate(host,available,true);
            Console.WriteLine("Compatible");
            return 0;
        }catch(Exception e){Console.WriteLine("Incompatible | "+e.Message);return 2;}
    }

    static Reply Handle(Request request){
        var r=request.selection;
        bool en=request.language=="en";
        string label=r.name+"  #"+r.id;
        if(request.action=="pin")return Reply.Pin((en?"Pinned · ":"Закреплено · ")+label);
        if(request.action!="inspect" || (r.kind!="enemy" && r.kind!="hero"))
            throw new ArgumentException("Expected hero or enemy");
        var root=new DockPanel{Margin=new Thickness(22)};
        var panel=new Window{Title=(en?"Statistics · ":"Характеристики · ")+label,Content=root,Width=452,Height=510,
            MinHeight=330,MinWidth=360,WindowStartupLocation=WindowStartupLocation.CenterScreen,Background=Brushes.White,
            FontFamily=new FontFamily("Segoe UI"),FontSize=14};
        var heading=new StackPanel();
        DockPanel.SetDock(heading,Dock.Top);root.Children.Add(heading);
        heading.Children.Add(new TextBlock{Text=label,FontSize=23,FontWeight=FontWeights.SemiBold,TextWrapping=TextWrapping.Wrap});
        heading.Children.Add(new TextBlock{Text=(en?"Level ":"Уровень ")+r.level+"     ·     "+(r.modelKey??r.kind),
            Foreground=Brushes.SlateGray,Margin=new Thickness(0,4,0,15)});
        var actions=new StackPanel{Orientation=Orientation.Horizontal,HorizontalAlignment=HorizontalAlignment.Right,
            Margin=new Thickness(0,14,0,0)};
        DockPanel.SetDock(actions,Dock.Bottom);root.Children.Add(actions);
        var close=new Button{Content=en?"Back":"Назад",IsCancel=true,Padding=new Thickness(14,6,14,6)};
        var pin=new Button{Content=en?"Pin record":"Закрепить карточку",Padding=new Thickness(14,6,14,6),Margin=new Thickness(8,0,0,0)};
        AutomationProperties.SetAutomationId(pin,"InspectorPin");
        pin.Click+=delegate{panel.DialogResult=true;};
        actions.Children.Add(close);actions.Children.Add(pin);
        var rows=new StackPanel();
        root.Children.Add(new ScrollViewer{Content=rows,VerticalScrollBarVisibility=ScrollBarVisibility.Auto});
        if(r.stats==null || r.stats.Count==0)
            rows.Children.Add(new TextBlock{Text=en?"No statistics":"Нет характеристик"});
        else foreach(var pair in r.stats.OrderBy(x=>x.Key,StringComparer.Ordinal)){
            var line=new DockPanel{Margin=new Thickness(2,7,8,7)};
            var value=new TextBlock{Text=pair.Value.ToString(),FontWeight=FontWeights.SemiBold};
            DockPanel.SetDock(value,Dock.Right);line.Children.Add(value);
            line.Children.Add(new TextBlock{Text=pair.Key});
            rows.Children.Add(line);
            rows.Children.Add(new Border{Height=1,Background=Brushes.AliceBlue});
        }
        return panel.ShowDialog()==true?Reply.Pin((en?"Pinned · ":"Закреплено · ")+label):
            Reply.Note((en?"Viewed · ":"Просмотрено · ")+label);
    }
}

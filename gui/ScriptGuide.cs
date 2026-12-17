using System;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using System.Text.RegularExpressions;
using System.Windows;
using System.Windows.Controls;
using System.Windows.Automation;
using System.Windows.Input;
using System.Windows.Media;
using Dict=System.Collections.Generic.Dictionary<string,object>;

namespace Svs.ModManager {
    internal sealed partial class ScriptEditor {
        Dictionary<string,Dict> guide;
        string guideVersion;
        Window guideWindow;
        Action<string> selectArticle;
        void LoadGuide(Dict schema){
            Dict book;
            using(var reader=new StreamReader(typeof(ScriptEditor).Assembly.GetManifestResourceStream("LuaGuide.json")))
                book=(Dict)json.DeserializeObject(reader.ReadToEnd());
            var entries=((object[])book["entries"]).Cast<Dict>().ToDictionary(row=>(string)row["name"]);
            var expected=new HashSet<string>(api.Where(x=>x.StartsWith("svs.",StringComparison.Ordinal)));
            expected.UnionWith(events.Items.Cast<string>());
            bool valid=expected.SetEquals(entries.Keys);
            foreach(string section in new[]{"actions","functions"}){
                if(!schema.ContainsKey(section))continue;
                foreach(object[] pair in (object[])schema[section]){
                    Dict row;
                    valid &= entries.TryGetValue("svs."+pair[0],out row) && (string)row["sig"]==(string)pair[1];
                }
            }
            if(!valid)throw new InvalidDataException(L("Версии справки и команд Lua расходятся.","Lua reference and worker API differ."));
            guideVersion=(string)book["version"];guide=entries;B("Guide").IsEnabled=true;
        }
        static string GuideText(Dict row){return (string)row[L("ru","en")];}
        static string GuideArticle(Dict row){return GuideText(row)+"\n"+(string)row[L("ruDetail","enDetail")];}
        void GuideHint(){
            Dict row;
            string name=menu.SelectedItem as string;
            string text=name!=null && guide!=null && guide.TryGetValue(name,out row)?
                "F1  ·  "+row["signature"]+"  —  "+GuideText(row):name??"";
            T("Hint").Text=text;T("Hint").ToolTip=text;menu.ToolTip=text;
        }
        string GuideTopic(){
            if(menu.IsVisible && menu.SelectedItem!=null)return menu.SelectedItem.ToString();
            string token=Regex.Match(code.Text.Substring(0,code.CaretIndex),@"[\w.]+$").Value
                +Regex.Match(code.Text.Substring(code.CaretIndex),@"^[\w.]+").Value;
            return guide.ContainsKey(token)?token:null;
        }
        void ShowGuide(){
            string topic=GuideTopic();
            if(guideWindow!=null){guideWindow.Activate();if(topic!=null)selectArticle(topic);return;}
            var win=new Window{Owner=window,Title=L("Справка Lua","Lua reference")+" · "+guideVersion,
                Width=Math.Min(930,SystemParameters.WorkArea.Width),Height=Math.Min(590,SystemParameters.WorkArea.Height),
                MinWidth=640,MinHeight=420,WindowStartupLocation=WindowStartupLocation.CenterOwner,ShowInTaskbar=false};
            guideWindow=win;
            win.SetResourceReference(Window.BackgroundProperty,"MenuPaper");
            win.SetResourceReference(Window.ForegroundProperty,"Ink");
            var pane=new DockPanel{Margin=new Thickness(16)};
            pane.SetResourceReference(Panel.BackgroundProperty,"MenuPaper");
            win.Content=pane;
            var tools=new WrapPanel{Margin=new Thickness(0,0,0,12)};
            DockPanel.SetDock(tools,Dock.Top);pane.Children.Add(tools);
            var back=new Button{Name="GuideBack",Content=L("← Назад","← Back"),Padding=new Thickness(12,5,12,5)};
            tools.Children.Add(back);
            var examples=new Button{Name="GuideExamples",Content=L("Примеры","Examples"),
                Padding=new Thickness(10,5,10,5),Margin=new Thickness(8,0,0,0)};
            examples.Click+=delegate{ExampleLibrary(win);};
            tools.Children.Add(examples);
            var label=new TextBlock{Text=L("Метод, событие или описание","Method, event or description"),
                VerticalAlignment=VerticalAlignment.Center,Margin=new Thickness(16,0,10,0)};
            tools.Children.Add(label);
            var filter=new TextBox{Width=228,MinHeight=30,VerticalContentAlignment=VerticalAlignment.Center};
            AutomationProperties.SetName(filter,label.Text);tools.Children.Add(filter);
            var count=new TextBlock{Margin=new Thickness(12,0,0,0),VerticalAlignment=VerticalAlignment.Center};
            tools.Children.Add(count);
            var list=new ListBox{Width=220,FontFamily=new FontFamily("Consolas"),FontSize=14};
            AutomationProperties.SetName(list,L("Статьи","Articles"));
            DockPanel.SetDock(list,Dock.Left);pane.Children.Add(list);
            var detail=new DockPanel{Margin=new Thickness(18,0,0,0)};pane.Children.Add(detail);
            var body=new StackPanel();
            var notes=new ScrollViewer{Content=body,VerticalScrollBarVisibility=ScrollBarVisibility.Auto,
                HorizontalScrollBarVisibility=ScrollBarVisibility.Disabled,Margin=new Thickness(0,0,0,7)};
            detail.SizeChanged+=delegate{notes.MaxHeight=Math.Max(85,detail.ActualHeight*.49);};
            DockPanel.SetDock(notes,Dock.Top);detail.Children.Add(notes);
            Func<int,TextBlock> line=size=>{
                var t=new TextBlock{FontSize=size,TextWrapping=TextWrapping.Wrap,Margin=new Thickness(0,0,0,7)};
                body.Children.Add(t);return t;
            };
            var title=line(18);title.FontWeight=FontWeights.SemiBold;
            var types=line(13);types.SetResourceReference(TextBlock.ForegroundProperty,"Muted");
            var description=line(15);
            var test=new TextBlock{FontWeight=FontWeights.SemiBold,TextWrapping=TextWrapping.Wrap,
                Margin=new Thickness(0,0,0,7)};
            DockPanel.SetDock(test,Dock.Top);detail.Children.Add(test);
            var copy=new Button{Name="GuideCopy",Content=L("Копировать пример","Copy example"),
                Padding=new Thickness(12,5,12,5),Margin=new Thickness(0,10,0,0),HorizontalAlignment=HorizontalAlignment.Left};
            DockPanel.SetDock(copy,Dock.Bottom);detail.Children.Add(copy);
            var sample=new TextBox{IsReadOnly=true,FontFamily=new FontFamily("Consolas"),FontSize=15,
                VerticalScrollBarVisibility=ScrollBarVisibility.Auto,HorizontalScrollBarVisibility=ScrollBarVisibility.Disabled,
                Padding=new Thickness(8),TextWrapping=TextWrapping.Wrap,VerticalContentAlignment=VerticalAlignment.Top};
            AutomationProperties.SetName(sample,L("Пример","Example"));detail.Children.Add(sample);
            list.SelectionChanged+=delegate{
                string name=list.SelectedItem as string;
                copy.IsEnabled=name!=null;sample.Text=title.Text=types.Text=description.Text=test.Text="";
                if(name==null){title.Text=L("Ничего не найдено","No matches");return;}
                Dict row=guide[name];title.Text=(string)row["signature"];
                types.Text=(bool)row["event"]?L("Событие","Event"):L("Метод","Method")+
                    ((string)row["types"]==""?"":"  ·  "+row["types"]);
                description.Text=GuideArticle(row);notes.ScrollToTop();
                test.Text=L("Событие для проверки по F5","Test event for F5")+"  ·  "+row["trigger"];
                sample.Text=(string)row["code"];sample.ScrollToHome();
            };
            Action refresh=delegate{
                string term=filter.Text.Trim();
                var names=guide.Keys.Where(k=>k.IndexOf(term,StringComparison.OrdinalIgnoreCase)>=0 ||
                    GuideArticle(guide[k]).IndexOf(term,StringComparison.OrdinalIgnoreCase)>=0)
                    .OrderBy(k=>(bool)guide[k]["event"]).ThenBy(k=>k,StringComparer.Ordinal).ToArray();
                list.ItemsSource=names;count.Text=names.Length+" / "+guide.Count;
                if(names.Length>0)list.SelectedIndex=0;
            };
            filter.TextChanged+=delegate{refresh();};
            selectArticle=key=>{
                filter.Clear();
                if(key!=null && guide.ContainsKey(key)){list.SelectedItem=key;list.ScrollIntoView(key);}
            };
            copy.Click+=delegate{
                try{Clipboard.SetText(sample.Text);count.Text=L("Скопировано","Copied");}
                catch(System.Runtime.InteropServices.COMException){sample.Focus();sample.SelectAll();count.Text="Ctrl+C";}
            };
            back.Click+=delegate{win.Close();};
            win.PreviewKeyDown+=(s,e)=>{if(e.Key==Key.Escape)win.Close();};
            win.Closed+=delegate{guideWindow=null;selectArticle=null;};
            refresh();selectArticle(topic??"svs.on");win.Show();filter.Focus();
        }
    }
}

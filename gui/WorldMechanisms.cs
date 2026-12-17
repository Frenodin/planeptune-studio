using System;
using System.IO;
using System.Linq;
using System.Threading.Tasks;
using System.Collections.Generic;
using System.Web.Script.Serialization;
using System.Windows;
using System.Windows.Controls;

namespace Svs.ModManager {
    internal sealed partial class ModelPreview {
        private sealed class MechanismRow {
            public int index {get;set;}
            public long number {get;set;}
            public string tag {get;set;}
            public string name {get;set;}
            public string command {get;set;}
            public string[] keys {get;set;}
            public override string ToString(){return tag+" #"+number+" · "+name;}
        }
        private sealed class MechanismPage {
            public string path {get;set;}
            public string raw {get;set;}
            public long map {get;set;}
            public MechanismRow[] rows {get;set;}
        }
        private Task<MechanismPage> ReadMechanisms(string file,string section,int layout,int index){
            var command=EditorRuntime.Command(python,Path.Combine(Path.GetDirectoryName(script),"world_project.py"),
                "--mechanisms "+StatusScreen.Argument(file)+" "+section+" "+layout+" "+index);
            return Task.Run(()=>{
                using(var child=System.Diagnostics.Process.Start(command)){
                    var err=child.StandardError.ReadToEndAsync();
                    var output=child.StandardOutput.ReadToEnd();child.WaitForExit();
                    if(child.ExitCode!=0)throw new IOException(err.Result.Trim().Split('\n').Last());
                    return new JavaScriptSerializer{MaxJsonLength=64<<20}.Deserialize<MechanismPage>(output);
                }
            });
        }
        private static string DescribeMechanism(MechanismRow r,WorldObject obj,Dictionary<string,WorldObject> all){
            if(obj==null)return WL("Нет в текущей расстановке","Absent from current layout");
            var lines=new List<string>{obj.ToString()+" · "+obj.id};
            if(obj.kind=="warp")lines.Add(obj.pass==null?WL("Нужна привязка к точке входа SvS","Bind an SvS arrival point"):obj.pass.ToString());
            if(obj.blocksPath)lines.Add(WL("Преграда на маршруте","Path obstacle"));
            if((r.tag=="door" || r.tag=="barricade") && !obj.blocksPath)
                lines.Add(WL("Только метка · преграда не задана","Marker only · no obstacle"));
            if((obj.kind=="npc" || obj.kind=="enemy" || obj.kind=="treasure") && obj.record==0)
                lines.Add(WL("Нет привязки к записи каталога","Catalog record not assigned"));
            if(obj.kind=="treasure")lines.Add(obj.count+" × #"+obj.record+" · "+obj.money+" C / "+obj.coins+" DC");
            var logic=obj.logic;
            Func<string,string> label=id=>all.ContainsKey(id)?all[id].ToString():WL("Нет цели · ","Missing target · ")+id;
            if(logic!=null){
                lines.Add(logic.when+(logic.once?WL(" · однократно"," · once"):"")+(logic.disabled?WL(" · выключено"," · disabled"):""));
                if(!String.IsNullOrEmpty(logic.requires))lines.Add(WL("Требуется · ","Requires · ")+label(logic.requires));
                foreach(var c in logic.commands)
                    lines.Add(c.action+" → "+(c.action=="message"?c.text:c.action=="scene"?"#"+c.scene:label(c.target)));
            }
            if((obj.kind=="trigger" || obj.kind=="switch") && !obj.blocksPath && (logic==null || logic.commands.Count==0))
                lines.Add(WL("Логика источника не перенесена · нет команд SvS","Source behavior not converted · no SvS commands"));
            return String.Join("\n",lines);
        }
        private void MechanismWindow(string path,string key,int layout,WorldPreset preset,WorldObjects doc,WorldObject selected,Action<string> locate){
            var win=new Window{Owner=window,Title=WL("Механизмы карты · #","Map mechanisms · #")+preset.map,Width=960,Height=688,
                MaxHeight=SystemParameters.WorkArea.Height,MaxWidth=SystemParameters.WorkArea.Width,MinWidth=620,MinHeight=410,
                WindowStartupLocation=WindowStartupLocation.CenterOwner};
            var root=new DockPanel{Margin=new Thickness(14)};win.Content=root;
            var header=new DockPanel{Margin=new Thickness(0,0,0,10)};DockPanel.SetDock(header,Dock.Top);root.Children.Add(header);
            var back=new Button{Name="MechanismBack",Content=WL("← Назад","← Back"),Padding=new Thickness(10,4,10,4)};
            back.Click+=delegate{win.Close();};header.Children.Add(back);
            var types=new ComboBox{Name="MechanismTypes",Width=180,Margin=new Thickness(8,0,8,0)};header.Children.Add(types);
            var query=new TextBox{Name="MechanismSearch",ToolTip=WL("Тип, имя, ID или команда","Type, name, ID or command")};header.Children.Add(query);
            var note=new TextBlock{TextWrapping=TextWrapping.Wrap,Margin=new Thickness(0,8,0,0),Text=WL("Чтение исходных записей…","Reading source records…")};
            DockPanel.SetDock(note,Dock.Bottom);root.Children.Add(note);
            var list=new ListBox{Name="MechanismList",Margin=new Thickness(0,0,12,0)};
            list.Width=290;win.SizeChanged+=delegate{list.Width=Math.Max(174,Math.Min(345,win.ActualWidth*.33));};
            DockPanel.SetDock(list,Dock.Left);root.Children.Add(list);
            var right=new DockPanel();root.Children.Add(right);
            var top=new StackPanel();DockPanel.SetDock(top,Dock.Top);right.Children.Add(top);
            Action<string> label=s=>top.Children.Add(new TextBlock{Text=s,FontWeight=FontWeights.SemiBold,Margin=new Thickness(0,0,0,5)});
            label(WL("Исходная команда","Source command"));
            var source=new TextBox{Name="MechanismCommand",IsReadOnly=true,TextWrapping=TextWrapping.Wrap,MaxHeight=74,VerticalScrollBarVisibility=ScrollBarVisibility.Auto,Margin=new Thickness(0,0,0,8)};
            top.Children.Add(source);
            label(WL("Соответствие в проекте SvS","Mapping in the SvS project"));
            var row=new DockPanel();
            var jump=new Button{Name="MechanismLocate",Content=WL("На карте","Locate"),Padding=new Thickness(9,4,9,4),Margin=new Thickness(5,0,0,0)};
            DockPanel.SetDock(jump,Dock.Right);row.Children.Add(jump);
            var choices=new ComboBox{Name="MechanismTargets"};row.Children.Add(choices);top.Children.Add(row);
            var mapping=new TextBox{Name="MechanismMapping",IsReadOnly=true,TextWrapping=TextWrapping.Wrap,AcceptsReturn=true,MaxHeight=134,
                VerticalScrollBarVisibility=ScrollBarVisibility.Auto,Margin=new Thickness(0,6,0,8)};
            top.Children.Add(mapping);
            label(WL("Данные локатора и условия","Locator and conditions"));
            var raw=new TextBox{Name="MechanismRaw",IsReadOnly=true,AcceptsReturn=true,FontFamily=new System.Windows.Media.FontFamily("Consolas"),
                HorizontalScrollBarVisibility=ScrollBarVisibility.Auto,VerticalScrollBarVisibility=ScrollBarVisibility.Auto};
            right.Children.Add(raw);
            var active=doc.entries.ToDictionary(o=>o.id);
            var original=preset.entries.ToDictionary(o=>o.id);
            var rows=new MechanismRow[0];
            string origin="";
            int request=0;
            Action describe=()=>{
                var item=list.SelectedItem as MechanismRow;
                var obj=choices.SelectedItem as WorldObject;
                jump.IsEnabled=obj!=null && active.ContainsKey(obj.id);
                if(item==null){mapping.Text="";return;}
                var text=DescribeMechanism(item,obj,active);
                if(obj!=null && !active.ContainsKey(obj.id))
                    text=WL("Только в исходной расстановке\n","Source layout only\n")+DescribeMechanism(item,obj,original);
                mapping.Text=text;
            };
            choices.SelectionChanged+=delegate{describe();};
            jump.Click+=delegate{var o=choices.SelectedItem as WorldObject;if(o!=null && active.ContainsKey(o.id)){win.Close();locate(o.id);}};
            list.SelectionChanged+=async delegate{
                int id=++request;
                var item=list.SelectedItem as MechanismRow;
                source.Text=item==null?"":item.command;
                raw.Text="";
                choices.ItemsSource=item==null?null:item.keys.Select(k=>active.ContainsKey(k)?active[k]:original[k]).ToArray();
                choices.SelectedIndex=choices.Items.Count>0?0:-1;describe();
                if(item==null)return;
                try{
                    await Task.Delay(150);
                    if(!win.IsVisible || request!=id)return;
                    var page=await ReadMechanisms(path,key,layout,item.index);
                    if(win.IsVisible && id==request){raw.Text=page.raw;raw.ScrollToHome();}
                }catch(Exception e){if(id==request)raw.Text=e.GetBaseException().Message;}
            };
            Action filter=()=>{
                var text=query.Text.Trim();
                var matches=rows.Where(r=>(types.SelectedIndex<=0 || r.tag==(string)types.SelectedItem) &&
                    (text=="" || (r+" "+r.command+" "+String.Join(" ",r.keys)).IndexOf(text,StringComparison.OrdinalIgnoreCase)>=0)).ToArray();
                list.ItemsSource=matches;
                list.SelectedItem=matches.FirstOrDefault(r=>selected!=null && r.keys.Contains(selected.id))??matches.FirstOrDefault();
                if(list.SelectedItem!=null)list.ScrollIntoView(list.SelectedItem);
                note.Text=matches.Length+" / "+rows.Length+" · "+origin;
            };
            query.TextChanged+=delegate{filter();};types.SelectionChanged+=delegate{filter();};
            win.Loaded+=async delegate{
                try{
                    var page=await ReadMechanisms(path,key,layout,-1);
                    if(!win.IsVisible)return;
                    if(page.map!=preset.map || page.rows.Any(r=>r.keys.Any(k=>!original.ContainsKey(k))))
                        throw new IOException(WL("Исходная карта изменилась. Откройте её заново.","Source map changed. Reopen it."));
                    rows=page.rows;origin=page.path;
                    types.ItemsSource=new[]{WL("Все типы","All types")}.Concat(rows.Select(r=>r.tag).Distinct().OrderBy(t=>t));
                    types.SelectedIndex=0;
                }catch(Exception ex){note.Text=ex.GetBaseException().Message;}
            };
            win.PreviewKeyDown+=delegate(object sender,System.Windows.Input.KeyEventArgs e){if(e.Key==System.Windows.Input.Key.Escape)win.Close();};
            win.ShowDialog();
        }
    }
}

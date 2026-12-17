using System;
using System.IO;
using System.Linq;
using System.Collections.Generic;
using System.Diagnostics;
using System.Threading.Tasks;
using System.Windows;
using System.Windows.Controls;
using System.Windows.Media;
using System.Web.Script.Serialization;

namespace Svs.ModManager {
    internal sealed partial class CrossGame {
        sealed class MoveRow {
            public int code {get;set;}
            public int skill {get;set;}
            public int level {get;set;}
            public int[] power {get;set;}
            public bool available {get;set;}
            public string ru {get;set;}
            public string en {get;set;}
            public string action {get;set;}
        }
        sealed class PickedMove {
            public int skill,code,percent;
            public string clip,effect;
        }
        readonly Dictionary<string,PickedMove[]> selectedMoves=new Dictionary<string,PickedMove[]>();
        void SetupMoveSet(string scripts,string svsRoot,CheckBox inherit,CheckBox combat,ComboBox slot){
            var open=B("Moves");
            Action refresh=()=>{
                int n=selectedMoves.Values.Sum(a=>a.Length);
                open.Content=L("Набор движений","Move set")+(n>0?" · "+n:"")+"…";
                if(n>0)combat.IsChecked=false;
                combat.IsEnabled=n==0;
                combat.ToolTip=n>0?L("Уже выбран набор движений.","A move set is already active."):null;
            };
            RoutedEventHandler reset=delegate{selectedMoves.Clear();refresh();};
            inherit.Checked+=reset;inherit.Unchecked+=reset;
            E<ComboBox>("Person").SelectionChanged+=delegate{selectedMoves.Clear();refresh();};
            refresh();
            open.Click+=async delegate{
                if(Player==null || slot.SelectedIndex<0 || String.IsNullOrEmpty(svsRoot))return;
                var kind=Player.forms.Keys.ElementAt(slot.SelectedIndex);
                int game=title.SelectedIndex+1;
                int owner=inherit.IsChecked==true?Int32.Parse(Player.id):1;
                if(game==19 && owner>1)owner-=9;
                try{
                    converting=true;w.IsEnabled=false;progress.IsIndeterminate=true;
                    info.Text=L("Чтение действий SvS…","Reading SvS actions…");
                    var start=EditorRuntime.Command(pythonExe,Path.Combine(scripts,"hero_moves.py"),
                        StatusScreen.Argument(svsRoot)+" "+owner);
                    var text=await Task.Run(()=>{
                        using(var child=Process.Start(start)){
                            var errors=child.StandardError.ReadToEndAsync();
                            var json=child.StandardOutput.ReadToEnd();child.WaitForExit();
                            if(child.ExitCode!=0)throw new InvalidDataException(errors.Result.Trim().Split('\n').Last());
                            return json;
                        }
                    });
                    w.IsEnabled=true;progress.IsIndeterminate=false;
                    PickedMove[] prior;
                    selectedMoves.TryGetValue(kind,out prior);
                    var result=ChooseMoves(w,Player.name+" · "+slot.SelectedItem+" · SvS #"+owner,
                        text,Player.clips[kind],Player.effects,prior);
                    if(result!=null){
                        if(result.Length==0)selectedMoves.Remove(kind);else selectedMoves[kind]=result;
                        refresh();
                    }
                    info.Text=String.Join("   ·   ",selectedMoves.Select(pair=>pair.Key+" × "+pair.Value.Length));
                }catch(Exception e){info.Text=e.GetBaseException().Message;}
                finally{converting=false;progress.IsIndeterminate=false;w.IsEnabled=true;}
            };
        }
        static PickedMove[] ChooseMoves(Window parent,string title,string json,string[] clips,string[] effects,PickedMove[] prior){
            var rows=new JavaScriptSerializer().Deserialize<MoveRow[]>(json);
            var panel=new DockPanel{Margin=new Thickness(16)};
            var win=new Window{Owner=parent,Content=panel,Width=1090,Height=690,MinWidth=720,MinHeight=420,
                Background=SystemColors.WindowBrush,WindowStartupLocation=WindowStartupLocation.CenterOwner,
                Title=L("Набор движений · ","Move set · ")+title};
            var hint=new TextBlock{TextWrapping=TextWrapping.Wrap,Margin=new Thickness(0,0,0,10),Text=
                L("Для каждого навыка выберите клип этой формы. Автоподбор использует только однозначные коды событий. Параметры SvS указаны в порядке затрат, силы, пробития и числа попаданий.",
                "Select a clip for each skill on this form. Auto-match uses unique event codes only. SvS stats show cost, power, break and hits.")};
            DockPanel.SetDock(hint,Dock.Top);panel.Children.Add(hint);
            var actions=new DockPanel{Margin=new Thickness(0,10,0,0)};
            DockPanel.SetDock(actions,Dock.Bottom);panel.Children.Add(actions);
            Func<string,Button> button=s=>{
                var b=new Button{Content=s,Padding=new Thickness(11,5,11,5),Margin=new Thickness(6,0,0,0)};
                DockPanel.SetDock(b,Dock.Right);actions.Children.Add(b);return b;
            };
            var ok=button(L("Готово","Done"));var cancel=button(L("Назад","Back"));cancel.IsCancel=true;
            var reset=button(L("Сбросить","Reset"));var match=button(L("По коду события","Match event codes"));
            var status=new TextBlock{VerticalAlignment=VerticalAlignment.Center,TextWrapping=TextWrapping.Wrap};actions.Children.Add(status);
            var body=new StackPanel{MinWidth=920};
            panel.Children.Add(new ScrollViewer{Content=body,VerticalScrollBarVisibility=ScrollBarVisibility.Auto,
                HorizontalScrollBarVisibility=ScrollBarVisibility.Auto});
            var controls=new List<Tuple<MoveRow,ComboBox,ComboBox,TextBox>>();
            var choices=new[]{L("Из SvS","SvS default")}.Concat(clips).ToArray();
            var particles=new[]{L("Без эффекта","No effect")}.Concat(effects??new string[0]).ToArray();
            Func<Grid> line=()=>{
                var grid=new Grid{Margin=new Thickness(0,2,6,2)};
                foreach(var width in new[]{238,112,295,181,70})
                    grid.ColumnDefinitions.Add(new ColumnDefinition{Width=new GridLength(width,GridUnitType.Star)});
                body.Children.Add(grid);return grid;
            };
            Action<Grid,int,FrameworkElement> cell=(grid,i,view)=>{
                view.Margin=new Thickness(3,3,3,3);
                view.VerticalAlignment=VerticalAlignment.Center;
                Grid.SetColumn(view,i);grid.Children.Add(view);
            };
            var header=line();
            string[] headings={L("Навык · событие","Skill · event"),L("Параметры","Stats"),L("Клип источника","Source clip"),L("Эффект","Effect"),L("Время %","Time %")};
            for(int i=0;i<5;i++)cell(header,i,new TextBlock{Text=headings[i],FontWeight=FontWeights.SemiBold});
            Action refresh=()=>{
                int n=0;bool valid=true;
                foreach(var item in controls){
                    bool used=item.Item2.SelectedIndex>0;
                    if(used)n++;
                    item.Item3.IsEnabled=used && particles.Length>1 && item.Item1.code!=50000;
                    item.Item4.IsEnabled=item.Item3.IsEnabled && item.Item3.SelectedIndex>0;
                    int time;
                    if(item.Item4.IsEnabled && (!Int32.TryParse(item.Item4.Text,out time) || time<0 || time>99))valid=false;
                }
                ok.IsEnabled=valid;
                status.Text=valid?L("Связано · ","Linked · ")+n+"    SvS · "+(rows.Length-n):L("Укажите 0–99%","Enter 0–99%");
            };
            foreach(var r in rows){
                var grid=line();
                var old=(prior??new PickedMove[0]).FirstOrDefault(v=>v.skill==r.skill && v.code==r.code);
                string name="#"+r.skill+"  "+L(r.ru,r.en);
                var titleCell=new StackPanel{ToolTip=name+"\n"+r.action};
                titleCell.Children.Add(new TextBlock{Text=name,TextTrimming=TextTrimming.CharacterEllipsis});
                titleCell.Children.Add(new TextBlock{Text=r.action,FontSize=11,Foreground=Brushes.SteelBlue,TextTrimming=TextTrimming.CharacterEllipsis});
                cell(grid,0,titleCell);
                cell(grid,1,new TextBlock{Text=String.Join(" / ",r.power),TextWrapping=TextWrapping.Wrap});
                var clip=new ComboBox{ItemsSource=choices,SelectedIndex=old==null?0:Math.Max(0,Array.IndexOf(choices,old.clip)),IsEnabled=r.available,Height=31};
                var fx=new ComboBox{ItemsSource=particles,SelectedIndex=old==null?0:Math.Max(0,Array.IndexOf(particles,old.effect)),Height=31};
                var percent=new TextBox{Text=old==null?"35":old.percent.ToString(),Height=31,MaxLength=2,VerticalContentAlignment=VerticalAlignment.Center};
                cell(grid,2,clip);cell(grid,3,fx);cell(grid,4,percent);
                controls.Add(Tuple.Create(r,clip,fx,percent));
                clip.SelectionChanged+=delegate{refresh();};fx.SelectionChanged+=delegate{refresh();};
                percent.TextChanged+=delegate{refresh();};
            }
            match.Click+=delegate{
                foreach(var item in controls){
                    if(!item.Item1.available || item.Item2.SelectedIndex>0)continue;
                    var prefix=item.Item1.code.ToString();
                    var hits=clips.Where(c=>c==prefix || c.StartsWith(prefix+"_",StringComparison.Ordinal)).ToArray();
                    if(hits.Length==1)item.Item2.SelectedItem=hits[0];
                }
            };
            reset.Click+=delegate{foreach(var item in controls){item.Item2.SelectedIndex=0;item.Item3.SelectedIndex=0;item.Item4.Text="35";}};
            ok.Click+=delegate{if(ok.IsEnabled)win.DialogResult=true;};
            refresh();
            if(win.ShowDialog()!=true)return null;
            return controls.Where(v=>v.Item2.SelectedIndex>0).Select(v=>new PickedMove{skill=v.Item1.skill,code=v.Item1.code,
                clip=(string)v.Item2.SelectedItem,effect=v.Item4.IsEnabled?(string)v.Item3.SelectedItem:null,
                percent=v.Item4.IsEnabled?Int32.Parse(v.Item4.Text):35}).ToArray();
        }
    }
}

using System;
using System.Collections.Generic;
using System.Linq;
using System.Threading.Tasks;
using System.Windows;
using System.Windows.Automation;
using System.Windows.Controls;
using System.Windows.Input;

namespace Svs.ModManager {
    internal sealed partial class ModelPreview {
        private sealed class BattlePreset {
            public int[] rates {get;set;}
            public int[] skills {get;set;}
        }
        private sealed class EntryRule {
            public int level {get;set;}
            public int threshold {get;set;}
            public int fee {get;set;}
        }
        private sealed class BattlePair {
            public EntryRule entry {get;set;}
            public BattlePreset normal {get;set;}
            public BattlePreset hdd {get;set;}
        }
        private sealed class BattleChoice {
            public int id {get;set;}
            public string kind {get;set;}
            public string ru {get;set;}
            public string en {get;set;}
            public string action {get;set;}
            public int[] owners {get;set;}
            public override string ToString(){
                return id==0?L("Как в игре","Game default"):"#"+id+"  "+(EditorText.English?en:ru);
            }
        }
        private sealed class BattleReply {
            public BattlePair pair {get;set;}
            public string revision {get;set;}
            public BattleChoice[] options {get;set;}
            public string[] stats {get;set;}
            public string[] slots {get;set;}
        }

        private async void OpenBattleForms(Button source){
            string key=LookKey;
            int hero=record.id;
            source.IsEnabled=false;
            try{
                var request=new {cmd="form-open",key,hero};
                var data=await Task.Run(()=>WorkspaceReply<BattleReply>(request));
                if(!window.IsVisible || LookKey!=key)return;
                PauseMotion();
                var dialog=new Window{Owner=window,Title=L("Боевые формы","Battle forms")+" · "+record.Name+" #"+hero,
                    Width=900,Height=840,MinWidth=720,MinHeight=485,
                    MaxHeight=SystemParameters.WorkArea.Height,MaxWidth=SystemParameters.WorkArea.Width,
                    WindowStartupLocation=WindowStartupLocation.CenterOwner,ShowInTaskbar=false,
                    FontFamily=window.FontFamily,FontSize=14,UseLayoutRounding=true};
                dialog.SetResourceReference(Window.BackgroundProperty,"MenuBackdrop");
                dialog.SetResourceReference(Window.ForegroundProperty,"Ink");
                var panel=new DockPanel{Margin=new Thickness(16)};
                dialog.Content=panel;
                var top=new StackPanel();DockPanel.SetDock(top,Dock.Top);panel.Children.Add(top);
                var bar=new DockPanel();top.Children.Add(bar);
                LookButton(bar,L("← Назад","← Back"),"FormsBack",dialog.Close).IsCancel=true;
                var save=LookControl(bar,new Button{Content=L("Сохранить в проект","Save to project"),Padding=new Thickness(12,5,12,5)},"FormsSave");
                DockPanel.SetDock(save,Dock.Right);
                bar.Children.Add(new TextBlock{Text=dialog.Title,FontWeight=FontWeights.SemiBold,FontSize=19,Margin=new Thickness(12,2,0,0)});
                LookLabel(top,L("Только в бою. 100% сохраняет текущую характеристику. Выбранные приёмы доступны в своей форме без изучения. Облик на них не влияет.",
                    "Battle only. 100% keeps the current stat. Selected moves are available in that form without learning them. Looks are independent."));
                var bottom=new StackPanel();DockPanel.SetDock(bottom,Dock.Bottom);panel.Children.Add(bottom);
                var notice=LookControl(bottom,new TextBlock{TextWrapping=TextWrapping.Wrap,Text="Combat.svsforms.json"},"FormsStatus");
                var body=new StackPanel();
                panel.Children.Add(new ScrollViewer{Content=body,VerticalScrollBarVisibility=ScrollBarVisibility.Visible});
                Func<Panel,Grid> row=parent=>{
                    var g=new Grid();parent.Children.Add(g);
                    g.ColumnDefinitions.Add(new ColumnDefinition{Width=new GridLength(156)});
                    for(int i=0;i<2;i++)g.ColumnDefinitions.Add(new ColumnDefinition());
                    return g;
                };
                var names=new[]{L("Обычная форма","Normal form"),"HDD"};
                var pair=new[]{data.pair.normal,data.pair.hdd};
                var enable=LookControl(body,new CheckBox{Content=L("Свои условия входа в HDD","Custom HDD requirements"),
                    IsChecked=data.pair.entry!=null,Margin=new Thickness(0,8,0,4)},"FormsGate");
                var gate=new StackPanel();body.Children.Add(gate);
                var line=new System.Windows.Controls.Primitives.UniformGrid{Columns=3};
                gate.Children.Add(line);
                Func<string,string,int,TextBox> field=(id,label,value)=>{
                    var column=new StackPanel{Margin=new Thickness(0,0,8,0)};line.Children.Add(column);
                    LookLabel(column,label);
                    var box=LookControl(column,new TextBox{MaxLength=3,Text=value.ToString()},id);
                    AutomationProperties.SetName(box,label);return box;
                };
                var level=field("GateLevel",L("Уровень от","Minimum level"),data.pair.entry==null?1:data.pair.entry.level);
                var threshold=field("GateThreshold",L("Порог EXE, %","Required EXE, %"),data.pair.entry==null?100:data.pair.entry.threshold);
                var fee=field("GateFee",L("Плата за вход, %","Entry cost, %"),data.pair.entry==null?0:data.pair.entry.fee);
                LookLabel(gate,L("Проценты от полной шкалы. Плата снимается один раз при входе в HDD. Затем EXE убывает как в игре.",
                    "Percent of maximum EXE. The fee applies once on entering HDD. Normal drain continues."));
                Action showGate=()=>gate.Visibility=enable.IsChecked==true?Visibility.Visible:Visibility.Collapsed;
                enable.Checked+=delegate{showGate();};enable.Unchecked+=delegate{showGate();};showGate();
                var rates=new TextBox[2,8];
                var slots=new ComboBox[2,12];
                var settings=new DockPanel{Margin=new Thickness(0,8,0,7)};
                top.Children.Add(settings);
                var reset=LookControl(settings,new Button{Content=L("Сбросить обе","Reset both"),Padding=new Thickness(9,4,9,4)},"FormsReset");
                DockPanel.SetDock(reset,Dock.Right);
                var copy=LookControl(settings,new Button{Content=L("Обычная → HDD","Normal → HDD"),Padding=new Thickness(9,4,9,4)},"FormsCopy");
                DockPanel.SetDock(copy,Dock.Right);
                settings.Children.Add(new TextBlock{Text=L("Навык или ID","Move or ID"),Width=115,VerticalAlignment=VerticalAlignment.Center});
                var search=LookControl(settings,new TextBox{MaxLength=100},"FormsSearch");
                var title=row(top);title.Margin=new Thickness(0,0,SystemParameters.VerticalScrollBarWidth,5);
                for(int i=0;i<2;i++){
                    var t=LookControl(title,new TextBlock{Text=names[i],FontWeight=FontWeights.SemiBold,FontSize=16},"FormsHeader"+i);
                    Grid.SetColumn(t,i+1);
                }
                LookLabel(body,L("Характеристики · 1–300%","Stats · 1–300%"));
                for(int j=0;j<8;j++){
                    var g=row(body);
                    LookLabel(g,data.stats[j]+"  %");
                    for(int i=0;i<2;i++){
                        var box=LookControl(g,new TextBox{MaxLength=3,Text=pair[i].rates[j].ToString()},"Rate"+i+"_"+j);
                        AutomationProperties.SetName(box,names[i]+" "+data.stats[j]+" %");
                        rates[i,j]=box;Grid.SetColumn(box,i+1);
                    }
                }
                var byKind=data.options.GroupBy(x=>x.kind).ToDictionary(g=>g.Key,g=>g.OrderByDescending(x=>x.owners.Contains(hero)).ThenBy(x=>x.id).ToArray());
                var inherit=new BattleChoice();
                for(int j=0;j<12;j++){
                    if(j==0 || j==4)LookLabel(body,L("Комбо ","Combo ")+(1+j/4));
                    if(j==8)LookLabel(body,L("Тактические навыки и EXE","Tactical skills and EXE"));
                    var g=row(body);
                    var label=j==11?"EXE":j>=8?"SP "+(j-7):j%4==0?L("Начало","Starter"):L("Удар ","Hit ")+(j%4+1);
                    LookLabel(g,label);
                    var options=new[]{inherit}.Concat(byKind[data.slots[j]]).ToArray();
                    for(int i=0;i<2;i++){
                        var box=LookControl(g,new ComboBox{ItemsSource=options,SelectedValuePath="id",SelectedValue=pair[i].skills[j],
                            MaxDropDownHeight=300},"Move"+i+"_"+j);
                        AutomationProperties.SetName(box,names[i]+" "+label);
                        Grid.SetColumn(box,i+1);slots[i,j]=box;
                        box.SelectionChanged+=delegate{
                            var option=box.SelectedItem as BattleChoice;
                            box.ToolTip=option==null || option.id==0?null:option+" · "+option.action;
                        };
                    }
                }
                search.TextChanged+=delegate{
                    string q=search.Text.Trim().TrimStart('#');
                    var found=new HashSet<int>();
                    for(int i=0;i<2;i++)for(int j=0;j<12;j++){
                        var box=slots[i,j];
                        var active=box.SelectedItem as BattleChoice;
                        var matches=byKind[data.slots[j]].Where(c=>(c.id+" "+c.en+" "+c.ru+" "+c.action)
                            .IndexOf(q,StringComparison.OrdinalIgnoreCase)>=0).ToArray();
                        foreach(var item in matches)found.Add(item.id);
                        var list=new List<BattleChoice>{inherit};
                        list.AddRange(matches);
                        if(active!=null && !list.Contains(active))list.Add(active);
                        box.ItemsSource=list;box.SelectedItem=active??inherit;
                        box.Opacity=matches.Length>0?1:.6;
                    }
                    notice.Text=L("Найдено навыков · ","Matching moves · ")+found.Count+L("   Выбранные значения сохранены в списках.","   Current choices stay in the lists.");
                };
                reset.Click+=delegate{
                    enable.IsChecked=false;level.Text="1";threshold.Text="100";fee.Text="0";
                    search.Clear();
                    foreach(var box in rates)box.Text="100";
                    foreach(var box in slots)box.SelectedValue=0;
                };
                copy.Click+=delegate{
                    search.Clear();
                    for(int i=0;i<8;i++)rates[1,i].Text=rates[0,i].Text;
                    for(int i=0;i<12;i++)slots[1,i].SelectedValue=slots[0,i].SelectedValue;
                };
                bool busy=false;
                dialog.Closing+=delegate(object s,System.ComponentModel.CancelEventArgs e){if(busy)e.Cancel=true;};
                save.Click+=async delegate{
                    if(busy)return;
                    data.pair.entry=null;
                    if(enable.IsChecked==true){
                        int lv,need,cost;
                        Action<TextBox,string> invalid=(box,message)=>{
                            notice.Text=message;box.BringIntoView();box.Focus();box.SelectAll();
                        };
                        if(!Int32.TryParse(level.Text,out lv) || lv<1 || lv>99){
                            invalid(level,L("Уровень от 1 до 99","Level must be 1–99"));return;}
                        if(!Int32.TryParse(threshold.Text,out need) || need<1 || need>100){
                            invalid(threshold,L("Порог EXE от 1 до 100%","EXE threshold must be 1–100%"));return;}
                        if(!Int32.TryParse(fee.Text,out cost) || cost<0 || cost>=need){
                            invalid(fee,L("Плата за вход от 0 до ","Entry cost from 0 to ")+(need-1)+"%");return;}
                        data.pair.entry=new EntryRule{level=lv,threshold=need,fee=cost};
                    }
                    for(int i=0;i<2;i++){
                        for(int j=0;j<8;j++){
                            int n;
                            if(!Int32.TryParse(rates[i,j].Text,out n) || n<1 || n>300){
                                notice.Text=names[i]+" · "+data.stats[j]+" · 1–300%";
                                rates[i,j].BringIntoView();rates[i,j].Focus();rates[i,j].SelectAll();return;
                            }
                            pair[i].rates[j]=n;
                        }
                        for(int j=0;j<12;j++){
                            var selected=slots[i,j].SelectedItem as BattleChoice;
                            if(selected==null){notice.Text=names[i]+" · "+data.slots[j];slots[i,j].Focus();return;}
                            pair[i].skills[j]=selected.id;
                        }
                    }
                    busy=true;panel.IsEnabled=false;
                    try{
                        var change=new {cmd="form-save",key,hero,expected=data.revision,data.pair};
                        var result=await Task.Run(()=>WorkspaceReply<BattleReply>(change));
                        data.revision=result.revision;
                        notice.Text=L("Сохранено","Saved")+" · Combat.svsforms.json";
                        status.Text=notice.Text;
                    }catch(Exception e){notice.Text=e.Message;}
                    finally{busy=false;panel.IsEnabled=true;}
                };
                dialog.InputBindings.Add(new KeyBinding(ApplicationCommands.Save,Key.S,ModifierKeys.Control));
                dialog.CommandBindings.Add(new CommandBinding(ApplicationCommands.Save,delegate{save.RaiseEvent(new RoutedEventArgs(Button.ClickEvent));}));
                dialog.ShowDialog();
            }catch(Exception e){status.Text=e.Message;}
            finally{source.IsEnabled=true;}
        }
    }
}

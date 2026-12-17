using System;
using System.IO;
using System.Linq;
using System.Collections.Generic;
using System.Threading.Tasks;
using System.Windows;
using System.Windows.Controls;
using System.Windows.Automation;

namespace Svs.ModManager {
    internal sealed partial class ModsPage {
        sealed class AffectedPackage {
            public bool active {get;set;}
            public string[] chain {get;set;}
        }
        sealed class SlotHero {
            public string owner {get;set;}
            public uint id {get;set;}
            public string[] hits {get;set;}
        }
        sealed class SlotImpact {
            public string package {get;set;}
            public string version {get;set;}
            public string token {get;set;}
            public bool recognized {get;set;}
            public bool blocked {get;set;}
            public AffectedPackage[] dependents {get;set;}
            public SlotHero[] heroes {get;set;}
            public string[] unreadable {get;set;}
            public string slot_hash {get;set;}
            public string revision {get;set;}
        }

        static string Hit(string value){
            var parts=value.Split('/');
            switch(parts[0]){
                case "leader":return M("лидер","leader");
                case "battle":return M("в бою №","battle #")+parts[1];
                case "support":return M("партнёр №","partner #")+parts[1];
                case "roster":return M("состав №","roster #")+parts[1];
                default:return value;
            }
        }

        internal static string[] ReviewRemoval(Window owner,string cli,string root,string profile,string action,string hash){
            var verb=action=="disable"?M("Отключить","Disable"):M("Убрать из профиля","Remove from profile");
            var pane=new DockPanel{Margin=new Thickness(18)};
            var dialog=new Window{Owner=owner,Content=pane,Title=M("Влияние на сохранения","Save impact")+" · "+profile,
                MinWidth=600,MinHeight=470,Width=Math.Min(800,SystemParameters.WorkArea.Width),Height=Math.Min(595,SystemParameters.WorkArea.Height),
                WindowStartupLocation=WindowStartupLocation.CenterOwner};
            AutomationProperties.SetAutomationId(dialog,"SaveImpact");
            dialog.SetResourceReference(Control.BackgroundProperty,"MenuPaper");
            dialog.SetResourceReference(Control.ForegroundProperty,"Ink");
            var header=new StackPanel();var footer=new StackPanel();
            DockPanel.SetDock(header,Dock.Top);DockPanel.SetDock(footer,Dock.Bottom);
            pane.Children.Add(header);pane.Children.Add(footer);
            var heading=new TextBlock{FontSize=19,FontWeight=FontWeights.SemiBold,TextWrapping=TextWrapping.Wrap};
            header.Children.Add(heading);
            header.Children.Add(new TextBlock{Margin=new Thickness(0,6,0,10),TextWrapping=TextWrapping.Wrap,
                Text=M("Выберите .sav, чтобы проверить состав группы. Анализ не меняет слот. Проверка относится только к выбранному файлу.",
                    "Choose a .sav file to check party references. The scan is read-only and covers only that slot.")});
            Func<string,string,Button> button=(id,label)=>{
                var b=new Button{Content=label,Margin=new Thickness(6,0,0,0),Padding=new Thickness(12,5,12,5)};
                b.SetResourceReference(FrameworkElement.StyleProperty,"MenuButton");
                AutomationProperties.SetAutomationId(b,"Impact"+id);return b;
            };
            var selector=new DockPanel{Margin=new Thickness(0,0,0,12)};
            var browse=button("Browse",M("Выбрать…","Browse…"));
            var check=button("Check",M("Проверить","Check"));
            var path=new TextBox{VerticalContentAlignment=VerticalAlignment.Center,Padding=new Thickness(5,2,5,2)};
            AutomationProperties.SetAutomationId(path,"ImpactSlot");
            AutomationProperties.SetName(path,M("Путь к файлу сохранения","Save slot path"));
            DockPanel.SetDock(check,Dock.Right);DockPanel.SetDock(browse,Dock.Right);
            selector.Children.Add(check);selector.Children.Add(browse);selector.Children.Add(path);header.Children.Add(selector);
            var rows=new StackPanel();
            pane.Children.Add(new ScrollViewer{Content=rows,VerticalScrollBarVisibility=ScrollBarVisibility.Auto});
            var info=new TextBlock{Margin=new Thickness(0,10,0,8),TextWrapping=TextWrapping.Wrap};
            AutomationProperties.SetAutomationId(info,"ImpactStatus");
            var backup=new CheckBox{Content=M("Сохранить слот, мир, квесты, Lua и состав профиля","Back up the slot, world, quests, Lua and profile revision")};
            AutomationProperties.SetAutomationId(backup,"ImpactBackup");
            var commands=new DockPanel{Margin=new Thickness(0,12,0,0)};
            var cancel=button("Cancel",M("Отмена","Cancel"));cancel.IsCancel=true;cancel.HorizontalAlignment=HorizontalAlignment.Left;
            var apply=button("Apply",verb);
            DockPanel.SetDock(apply,Dock.Right);commands.Children.Add(apply);commands.Children.Add(cancel);
            footer.Children.Add(info);footer.Children.Add(backup);footer.Children.Add(commands);

            Action<string,bool> line=(text,strong)=>{
                var row=new TextBlock{Text=text,TextWrapping=TextWrapping.Wrap,Margin=new Thickness(0,strong?8:3,8,2),
                                      FontWeight=strong?FontWeights.SemiBold:FontWeights.Normal};
                if(strong)row.SetResourceReference(TextBlock.ForegroundProperty,"Accent");
                rows.Children.Add(row);
            };
            SlotImpact report=null;
            string[] result=null;
            bool pending=false;
            Action reset=()=>{
                report=null;rows.Children.Clear();apply.IsEnabled=backup.IsEnabled=false;backup.IsChecked=false;
                info.Text=M("Проверьте выбранный слот.","Check the selected slot.");
            };
            Func<Task> scan=async ()=>{
                if(pending)return;
                reset();pending=true;pane.IsEnabled=false;
                info.Text=M("Проверяю профиль…","Checking profile…");
                try{
                    var args=new List<string>{action,hash};
                    if(!String.IsNullOrWhiteSpace(path.Text)){args.Add("--slot");args.Add(path.Text.Trim());}
                    report=await ModLibrary.Request<SlotImpact>(cli,root,"impact",profile,args.ToArray());
                    heading.Text=verb+"   ·   "+report.package+"   "+report.version;
                    line(M("Зависимые моды","Dependent mods"),true);
                    if(report.dependents.Length==0)line(M("В профиле не найдены.","None in this profile."),false);
                    foreach(var mod in report.dependents)
                        line((mod.active?M("Включён","Enabled"):M("Отключён","Disabled"))+"   ·   "+String.Join("  →  ",mod.chain),false);
                    bool chosen=report.slot_hash!=null;
                    line(M("Ссылки на героев","Hero references")+(chosen?"   ·   "+Path.GetFileName(path.Text.Trim()):""),true);
                    if(!chosen)line(M("Слот не выбран. Ссылки не проверены.","No slot selected. References have not been checked."),false);
                    else if(!report.recognized)line(M("Структура слота не распознана. Ссылки неизвестны.","Unrecognized slot layout. References are unknown."),false);
                    if(report.heroes.Length==0)line(M("В этих пакетах не найдены известные описания героев.","No supported hero definitions in these packages."),false);
                    foreach(var hero in report.heroes){
                        string hits=!report.recognized?M("не проверено","not checked"):hero.hits.Length==0?
                            M("в составе не найден","not found in the party"):String.Join(", ",hero.hits.Select(Hit));
                        line(hero.owner+"  #"+hero.id+"   ·   "+hits,false);
                    }
                    foreach(string file in report.unreadable)
                        line(M("Описание не прочитано · ","Unreadable definition · ")+file,false);
                    line(M("Что остаётся неизвестным","Outside this check"),true);
                    line(M("Инвентарь, квесты, состояние мира, Lua и внутренние данные других модов. Отсутствие ссылок в группе не гарантирует совместимость.",
                           "Inventory, quests, world state, Lua and private mod data. An empty party match does not guarantee compatibility."),false);
                    if(chosen)line("SHA-256   "+report.slot_hash,false);
                    if(report.blocked)info.Text=M("Сначала отключите зависимые моды.","Disable the dependent mods first.");
                    else if(report.heroes.Any(h=>h.hits.Length>0))
                        info.Text=M("Герой есть в группе. Сохраните копию и выведите героя из группы в игре до отключения.","A hero is in the party. Back up the slot and remove the hero from the party in game first.");
                    else info.Text=M("Сохраните копию перед изменением профиля. В неё войдут доступные сопутствующие файлы.","Back up before changing the profile. Available companion files will be included.");
                    bool offer=chosen && !report.blocked;
                    backup.IsEnabled=offer;backup.IsChecked=offer;
                    apply.Content=chosen?verb:verb+M(" без проверки слота"," without slot check");
                    apply.IsEnabled=!report.blocked && !String.IsNullOrEmpty(report.token);
                }catch(Exception e){reset();info.Text=e.GetBaseException().Message;}
                finally{pending=false;pane.IsEnabled=true;}
            };
            path.TextChanged+=delegate{path.ToolTip=path.Text;reset();};
            check.Click+=async delegate{await scan();};
            browse.Click+=async delegate{
                var picker=new Microsoft.Win32.OpenFileDialog{Filter="SvS|*.sav"};
                if(picker.ShowDialog(dialog)!=true)return;
                path.Text=picker.FileName;await scan();
            };
            apply.Click+=async delegate{
                if(report==null || pending)return;
                var args=new List<string>{hash,"--expect",report.token};
                var slot=path.Text.Trim();
                if(report.slot_hash!=null)args.AddRange(new[]{"--slot",slot});
                if(backup.IsChecked==true){
                    pending=true;pane.IsEnabled=false;
                    try{
                        await ModLibrary.Request<SaveResult>(cli,root,"saves",profile,
                            "backup",report.revision,"--slot",slot,"--expect",report.slot_hash);
                    }catch(Exception e){reset();info.Text=e.GetBaseException().Message;return;}
                    finally{pending=false;pane.IsEnabled=true;}
                }
                result=args.ToArray();dialog.DialogResult=true;
            };
            dialog.Closing+=delegate(object s,System.ComponentModel.CancelEventArgs e){if(pending)e.Cancel=true;};
            dialog.Loaded+=async delegate{await scan();};
            return dialog.ShowDialog()==true?result:null;
        }
    }
}

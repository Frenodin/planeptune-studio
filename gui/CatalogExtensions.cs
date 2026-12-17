using System;
using System.IO;
using System.Linq;
using System.Collections.Generic;
using System.Threading;
using System.Threading.Tasks;
using System.Web.Script.Serialization;
using System.Windows;
using System.Windows.Controls;

namespace Svs.ModManager {
    internal sealed partial class GameEditor {
        internal class CatalogRule {
            public int api {get;set;}
            public string ru {get;set;}
            public string en {get;set;}
            public string kind {get;set;}
            public int[] ids {get;set;}
            public int? levelMax {get;set;}
            public string stat {get;set;}
            public int? minimum {get;set;}
            public override string ToString(){return EditorText.English?en:ru;}
            public bool Accept(CatalogRecord r){
                int value;
                return (kind==null || r.kind==kind) && (ids==null || ids.Contains(r.id))
                    && (!levelMax.HasValue || r.level<=levelMax.Value)
                    && (stat==null || (r.stats!=null && r.stats.TryGetValue(stat,out value) && value>=minimum.Value));
            }
            public static CatalogRule Read(string file){
                var info=new FileInfo(file);
                if(info.Length>65536 || (info.Attributes&FileAttributes.ReparsePoint)!=0)throw new InvalidDataException();
                var rule=new JavaScriptSerializer{MaxJsonLength=65536,RecursionLimit=6}.Deserialize<CatalogRule>(File.ReadAllText(file));
                if(rule==null || rule.api!=1 || String.IsNullOrWhiteSpace(rule.en) || String.IsNullOrWhiteSpace(rule.ru)
                    || rule.en.Length>100 || rule.ru.Length>100 || (rule.stat!=null)!=rule.minimum.HasValue
                    || (rule.ids!=null && rule.ids.Length>1024))throw new InvalidDataException();
                return rule;
            }
        }
        FrameworkElement ModuleControls(Window dialog,TabControl tabs,Button back,List<EditorModule> modules){
            bool en=EditorText.English;
            var selected=heroes.SelectedItem as CatalogRecord;
            var layout=new DockPanel{Margin=new Thickness(12)};
            var selection=new TextBlock{Text=selected==null?(en?"Select a catalog record first.":"Сначала выберите запись в каталоге."):
                selected.Description,FontSize=17,FontWeight=FontWeights.SemiBold,TextWrapping=TextWrapping.Wrap,Margin=new Thickness(0,0,0,12)};
            DockPanel.SetDock(selection,Dock.Top);layout.Children.Add(selection);
            var list=new ListBox{Name="Modules",Width=208,ItemsSource=modules,Margin=new Thickness(0,0,16,0)};
            DockPanel.SetDock(list,Dock.Left);layout.Children.Add(list);
            var stack=new StackPanel();
            layout.Children.Add(new ScrollViewer{Content=stack,VerticalScrollBarVisibility=ScrollBarVisibility.Auto});
            var detail=new TextBlock{Name="ModuleDetails",TextWrapping=TextWrapping.Wrap,Margin=new Thickness(0,0,0,12),
                Text=en?"Copy the module files to the folder above, then reopen this window.":"Поместите файлы модуля в папку выше и откройте окно заново."};
            stack.Children.Add(detail);
            var trust=new CheckBox{Name="TrustModule",Content=new TextBlock{TextWrapping=TextWrapping.Wrap,Text=en?
                "I trust this program. It runs with my Windows permissions. API capabilities only limit messages to Studio.":
                "Я доверяю этой программе. Она запускается с моими правами Windows. Возможности API ограничивают только обмен данными с редактором."},
                Margin=new Thickness(0,6,0,12),Visibility=Visibility.Collapsed};
            stack.Children.Add(trust);
            var commands=new WrapPanel{Name="Commands"};stack.Children.Add(commands);
            var toggle=new Button{Name="ToggleModule",Visibility=Visibility.Collapsed,Padding=new Thickness(10,4,10,4),
                HorizontalAlignment=HorizontalAlignment.Left,Margin=new Thickness(0,10,0,6)};
            stack.Children.Add(toggle);
            var result=new TextBlock{Name="ModuleResult",TextWrapping=TextWrapping.Wrap,Margin=new Thickness(0,8,0,4)};
            stack.Children.Add(result);
            EditorModule current=null;
            CancellationTokenSource running=null;
            Action update=()=>{
                commands.IsEnabled=trust.IsChecked==true && running==null;
                trust.IsEnabled=toggle.IsEnabled=list.IsEnabled=running==null;
                ((TabItem)tabs.Items[0]).IsEnabled=running==null;
                back.IsCancel=running==null;
                back.Content=running!=null?(en?"Stop":"Остановить"):(en?"Back":"Назад");
            };
            trust.Checked+=delegate{update();};trust.Unchecked+=delegate{update();};
            back.Click+=delegate{if(running!=null)running.Cancel();};
            dialog.Closing+=(s,e)=>{if(running!=null){e.Cancel=true;running.Cancel();}};
            Action refresh=null;
            refresh=()=>{
                commands.Children.Clear();
                trust.IsChecked=false;
                bool compatible=current!=null && current.Problem==null;
                toggle.Visibility=compatible?Visibility.Visible:Visibility.Collapsed;
                trust.Visibility=compatible && current.Disabled==null?Visibility.Visible:Visibility.Collapsed;
                if(current==null)return;
                detail.Text=current.Details;
                if(!compatible)return;
                toggle.Content=current.Disabled!=null?(en?"Enable again":"Включить снова"):(en?"Disable":"Отключить");
                if(current.Disabled==null)foreach(var op in current.Data.actions){
                    var action=op;
                    var button=new Button{Content=new TextBlock{Text=(en?op.en:op.ru)+(op.kind=="panel"?"…":""),
                        TextWrapping=TextWrapping.Wrap,MaxWidth=260},Padding=new Thickness(12,6,12,6),
                        Tag=op.id,IsEnabled=current.Accepts(op,selected),Margin=new Thickness(0,4,8,4)};
                    button.Click+=async delegate{
                        if(running!=null || trust.IsChecked!=true || !current.Accepts(action,selected))return;
                        var token=running=new CancellationTokenSource();
                        update();result.Text=en?"Running…":"Выполняется…";
                        try{
                            var reply=await Task.Run(()=>current.Launch(action,selected,token.Token));
                            if(token.IsCancellationRequested)throw new OperationCanceledException();
                            if(reply.command=="pin"){
                                if(busy || heroes.SelectedItem!=selected)throw new InvalidOperationException(en?"Selection changed":"Выбор изменился");
                                PinRecord();
                            }
                            result.Text=reply.message;
                        }catch(OperationCanceledException){result.Text=en?"Stopped.":"Остановлено.";}
                        catch(Exception ex){result.Text=ex.GetBaseException().Message;}
                        finally{
                            running=null;token.Dispose();update();
                            if(current.Disabled!=null){list.Items.Refresh();refresh();}
                        }
                    };
                    commands.Children.Add(button);
                }
                if(current.Disabled==null && selected!=null && !current.Data.actions.Any(a=>current.Accepts(a,selected)))
                    result.Text=en?"Select a supported record category.":"Выберите запись подходящей категории.";
                update();
            };
            toggle.Click+=delegate{
                if(running!=null || current==null || current.Problem!=null)return;
                try{
                    if(current.Disabled==null)current.Disable(en?"Disabled manually":"Отключено вручную");
                    else current.Reset();
                    result.Text="";list.Items.Refresh();refresh();
                }catch(Exception ex){result.Text=ex.GetBaseException().Message;}
            };
            list.SelectionChanged+=delegate{current=list.SelectedItem as EditorModule;result.Text="";refresh();};
            if(modules.Count>0)list.SelectedIndex=Math.Max(0,modules.FindIndex(m=>m.Problem==null));
            return layout;
        }
        bool scanningExtensions;
        async void ShowExtensions(){
            if(scanningExtensions)return;
            scanningExtensions=true;
            try{
                string root=Path.Combine(Path.GetDirectoryName(EditorText.Preference),"Extensions");
                var filters=new List<CatalogRule>();
                var modules=new List<EditorModule>();
                var invalid=new List<string>();
                await Task.Run(()=>{
                    Directory.CreateDirectory(root);
                    foreach(var file in Directory.EnumerateFiles(root,"*.svsext.json").OrderBy(x=>x).Take(100)){
                        try{
                            var info=new FileInfo(file);
                            if(info.Length>65536 || (info.Attributes&FileAttributes.ReparsePoint)!=0)throw new InvalidDataException();
                            var raw=File.ReadAllText(file);
                            var doc=Planeptune.Extensions.Api.Json().Deserialize<Dictionary<string,object>>(raw);
                            object api;
                            if(doc!=null && doc.TryGetValue("api",out api) && api is int && (int)api!=1)
                                modules.Add(new EditorModule(file,raw));
                            else filters.Add(CatalogRule.Read(file));
                        }catch(Exception){invalid.Add(Path.GetFileName(file));}
                    }
                });
                if(!window.IsVisible || busy || catalog==null)return;
                foreach(var group in modules.Where(m=>m.Problem==null).GroupBy(m=>m.Data.id).Where(g=>g.Count()>1))
                    foreach(var m in group)m.Problem=(EditorText.English?"Duplicate module ID · ":"ID модуля уже занят · ")+group.Key;
                invalid.AddRange(modules.Where(m=>m.Problem!=null).Select(m=>Path.GetFileName(m.FileName)+" · "+m.Problem));
                OpenExtensionsDialog(root,filters,modules,invalid);
            }catch(Exception ex){if(window.IsVisible)Message(ex.GetBaseException().Message,null,true);}
            finally{scanningExtensions=false;}
        }
        void OpenExtensionsDialog(string root,List<CatalogRule> filters,List<EditorModule> modules,List<string> invalid){
            bool en=EditorText.English;
            var shell=new DockPanel{Margin=new Thickness(16)};
            var pane=new DockPanel{Margin=new Thickness(10)};
            var dialog=new Window{Owner=window,Content=shell,Title=en?"Catalog extensions":"Расширения каталога",Width=830,Height=600,MinWidth=650,MinHeight=450,
                WindowStartupLocation=WindowStartupLocation.CenterOwner};
            dialog.SetResourceReference(Control.BackgroundProperty,"MenuPaper");
            dialog.SetResourceReference(Control.ForegroundProperty,"Ink");
            var path=new TextBox{IsReadOnly=true,Text=root,Padding=new Thickness(6),Margin=new Thickness(0,0,0,10)};
            DockPanel.SetDock(path,Dock.Top);shell.Children.Add(path);
            var back=new Button{Content=en?"Back":"Назад",IsCancel=true,HorizontalAlignment=HorizontalAlignment.Right,
                Padding=new Thickness(16,5,16,5),Margin=new Thickness(0,10,0,0)};
            DockPanel.SetDock(back,Dock.Bottom);shell.Children.Add(back);
            var tabs=new TabControl{Name="ExtensionTabs"};
            shell.Children.Add(tabs);
            var rules=new TabItem{Header=en?"Catalog filters":"Фильтры каталога",Content=pane};
            var programs=new TabItem{Header=en?"Windows and commands":"Окна и команды"};
            tabs.Items.Add(rules);tabs.Items.Add(programs);
            var status=new TextBlock{TextWrapping=TextWrapping.Wrap};
            var choose=new ComboBox{Name="Rules",Margin=new Thickness(0,8,0,6)};
            var open=new Button{Name="GoToRecord",Content=en?"Open record":"Перейти к карточке",IsEnabled=false};
            var list=new ListBox{Name="Results",Margin=new Thickness(0,6,0,8)};
            foreach(var item in new FrameworkElement[]{choose,status,open,list}){
                DockPanel.SetDock(item,item==open?Dock.Bottom:Dock.Top);pane.Children.Add(item);
            }
            int errors=invalid.Count;
            if(errors>0)status.ToolTip=String.Join("\n",invalid);
            choose.SelectionChanged+=delegate{
                var rule=choose.SelectedItem as CatalogRule;
                if(rule==null)return;
                list.ItemsSource=catalog.records.Where(rule.Accept).Select(r=>new{Record=r,Title=r.Category+"   #"+r.id+"   "+r.Name}).ToArray();
                list.DisplayMemberPath="Title";list.SelectedValuePath="Record";
                status.Text=(en?"Records · ":"Записей · ")+list.Items.Count+(en?"    Invalid files · ":"    Ошибок · ")+errors;
            };
            list.SelectionChanged+=delegate{open.IsEnabled=list.SelectedItem!=null;};
            open.Click+=delegate{dialog.DialogResult=true;};
            choose.ItemsSource=filters;
            if(choose.Items.Count>0)choose.SelectedIndex=0;
            else status.Text=(en?"Copy a *.svsext.json file here and reopen. Invalid files · ":"Скопируйте сюда *.svsext.json и откройте окно заново. Ошибок · ")+errors;
            programs.Content=ModuleControls(dialog,tabs,back,modules);
            tabs.SelectedItem=modules.Any(m=>m.Problem==null) || (modules.Count>0 && choose.Items.Count==0)?programs:rules;
            if(dialog.ShowDialog()!=true)return;
            var hit=list.SelectedValue as CatalogRecord;
            if(hit==null)return;
            catalogFilter.SelectedIndex=0;search.Clear();heroes.SelectedItem=hit;heroes.ScrollIntoView(hit);OpenSelection();
        }
    }
}

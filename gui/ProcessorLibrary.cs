using System;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using System.Threading.Tasks;
using System.Windows;
using System.Windows.Controls;
using System.Windows.Data;
using System.Windows.Input;

namespace Svs.ModManager {
    internal sealed partial class ModelPreview {
        private sealed class Processor {
            public int hero {get;set;}
            public int item {get;set;}
            public int side {get;set;}
            public string kind {get;set;}
            public string socket {get;set;}
            public string name {get;set;}
            public string alias {get;set;}
            public string node {get;set;}
            public string mesh {get;set;}
            public string texture {get;set;}
            public string archive {get;set;}
            public string Asset {get{return Path.GetFileName(mesh);}}
            public string HeroLabel {get{return name+"  #"+hero;}}
            public string SideLabel {get{return side==0?L("Центр","Centre"):side>0?L("Справа","Right"):L("Слева","Left");}}
            public string Part {get{
                switch(kind){
                    case "head":return L("Голова","Head");
                    case "arm":return L("Рука","Arm");
                    case "hip":return L("Бедро","Hip");
                    case "foot":return L("Нога","Leg");
                    case "wing":return L("Крыло","Wing");
                    default:return kind;
                }
            }}
        }

        private void OpenProcessorLibrary(){
            var dialog=new Window{Owner=window,Title=L("Библиотека процессоров HDD","HDD processor library"),
                Width=965,Height=690,MaxHeight=SystemParameters.WorkArea.Height,MaxWidth=SystemParameters.WorkArea.Width,
                MinHeight=460,MinWidth=650,WindowStartupLocation=WindowStartupLocation.CenterOwner,
                FontFamily=window.FontFamily,FontSize=14,UseLayoutRounding=true,ShowInTaskbar=false};
            dialog.SetResourceReference(Window.BackgroundProperty,"MenuBackdrop");
            dialog.SetResourceReference(Window.ForegroundProperty,"Ink");
            var root=new DockPanel{Margin=new Thickness(16)};
            dialog.Content=root;
            var top=new StackPanel();DockPanel.SetDock(top,Dock.Top);root.Children.Add(top);
            var head=new DockPanel();top.Children.Add(head);
            LookButton(head,L("← Назад","← Back"),"ProcessorBack",dialog.Close);
            head.Children.Add(new TextBlock{Text=dialog.Title,FontWeight=FontWeights.SemiBold,FontSize=19,Margin=new Thickness(10,0,0,0)});
            var filters=new WrapPanel();top.Children.Add(filters);
            Func<string,string,int,ComboBox> filter=(key,title,width)=>{
                var panel=new StackPanel{Width=width};filters.Children.Add(panel);
                LookLabel(panel,title);
                return LookControl(panel,new ComboBox{MinHeight=30},"Processor"+key);
            };
            var gameList=filter("Game",L("Игра","Game"),305);
            var hero=filter("Hero",L("Героиня","Hero"),182);
            var part=filter("Part",L("Деталь","Part"),118);
            var side=filter("Side",L("Сторона","Side"),115);
            var socket=filter("Socket",L("Крепление","Mount"),165);
            var choices=new[]{hero,part,side,socket};
            var status=LookControl(top,new TextBlock{TextWrapping=TextWrapping.Wrap,Margin=new Thickness(0,6,0,6)},"ProcessorStatus");
            var bottom=new StackPanel();DockPanel.SetDock(bottom,Dock.Bottom);root.Children.Add(bottom);
            var description=LookControl(bottom,new TextBox{IsReadOnly=true,TextWrapping=TextWrapping.Wrap,MinHeight=58,MaxHeight=85,
                VerticalScrollBarVisibility=ScrollBarVisibility.Auto},"ProcessorSource");
            var buttons=new WrapPanel();bottom.Children.Add(buttons);
            var grid=new GridView();
            var list=LookControl(root,new ListView{View=grid,SelectionMode=SelectionMode.Single},"ProcessorList");
            Action<string,string,int> col=(key,title,width)=>grid.Columns.Add(new GridViewColumn{
                Header=title,DisplayMemberBinding=new Binding(key),Width=width});
            col("HeroLabel",L("Героиня","Hero"),177);col("Part",L("Деталь","Part"),106);
            col("SideLabel",L("Сторона","Side"),102);col("socket",L("Крепление","Mount"),128);
            col("item","ID",86);col("Asset",L("Модель","Mesh"),267);
            var open=LookButton(buttons,L("Перейти к детали","Go to part"),"ProcessorOpen",()=>{
                var selected=(Processor)list.SelectedItem;
                lookSlot.SelectedItem=lookSlots.First(s=>s.slot==selected.socket && s.asset==selected.mesh);
                dialog.Close();lookSlot.BringIntoView();lookSlot.Focus();
            });
            bool busy=false,closed=false;
            var borrow=LookControl(buttons,new Button{Content=L("Примерить","Try on"),Padding=new Thickness(9,3,9,3)},"ProcessorBorrow");
            borrow.Click+=async delegate{
                if(busy || !borrow.IsEnabled)return;
                var row=(Processor)list.SelectedItem;
                var target=lookDoc.target;
                var req=new {cmd="look-borrow",key=LookKey,id=lookDoc.id,target.hero,target.prefab,target.form,
                    target.skeleton,donor=row.hero,row.socket,row.mesh};
                busy=true;filters.IsEnabled=buttons.IsEnabled=list.IsEnabled=false;
                status.Text=L("Сверяем скелеты и крепления…","Checking rigs and mounts…");
                try{
                    var reply=await Task.Run(()=>LookRequest(req));
                    if(closed)return;
                    var asset=reply.resources.Single();
                    string key=reply.destination;
                    if(Mount(key)==null)throw new InvalidDataException(key);
                    if(!lookAssets.Any(r=>r.address==asset.address))lookAssets.Add(asset);
                    lookDoc.ru=lookRu.Text;lookDoc.en=lookEn.Text;
                    var prior=lookDoc.parts.FirstOrDefault(e=>e.slot==key);
                    if(prior==null || prior.address!=asset.address){
                        lookDoc.parts.RemoveAll(e=>e.slot==key);
                        lookDoc.parts.Add(new LookEdit{slot=key,mode="replace",socket=key,address=asset.address,
                            offset=new double[3],rotation=new double[3],scale=new double[]{1,1,1}});
                    }
                    CommitLook(key);
                    LookNotice(row.HeroLabel+" · "+row.socket+" → "+key);
                    dialog.Close();lookSlot.BringIntoView();lookSlot.Focus();
                }catch(Exception e){if(!closed)status.Text=e.Message;}
                finally{busy=false;filters.IsEnabled=buttons.IsEnabled=list.IsEnabled=true;}
            };
            var copy=LookButton(buttons,L("Копировать ID","Copy ID"),"ProcessorCopy",()=>{
                try{Clipboard.SetText(((Processor)list.SelectedItem).item.ToString());}
                catch(System.Runtime.InteropServices.COMException ex){status.Text=ex.Message;}
            });
            var reasons=LookControl(bottom,new Expander{MaxHeight=110},"ProcessorIssues");
            var report=new TextBox{IsReadOnly=true,TextWrapping=TextWrapping.Wrap,MaxHeight=79,VerticalScrollBarVisibility=ScrollBarVisibility.Auto};
            reasons.Content=report;
            Action selection=()=>{
                var row=list.SelectedItem as Processor;
                open.IsEnabled=row!=null && gameList.SelectedIndex==0 && row.hero==lookDoc.target.hero &&
                    lookSlots.Any(s=>s.slot==row.socket && s.asset==row.mesh);
                copy.IsEnabled=row!=null;
                borrow.IsEnabled=row!=null && gameList.SelectedIndex==0 && row.hero!=lookDoc.target.hero;
                description.Text=row==null?"":String.Join("\n",new[]{row.archive+"  ·  "+row.node,row.mesh,row.texture}
                    .Where(x=>!String.IsNullOrEmpty(x)));
                if(borrow.IsEnabled)description.Text=L("При примерке проверим скелет и сторону детали.","Try on to check the rig and side.")+"\n"+description.Text;
                else if(row!=null && !open.IsEnabled)description.Text=L("Справочно · совместимость с текущей моделью не проверена.",
                    "Reference only · compatibility with the current model has not been verified.")+"\n"+description.Text;
            };
            list.SelectionChanged+=delegate{selection();};
            list.MouseDoubleClick+=delegate{if(open.IsEnabled)open.RaiseEvent(new RoutedEventArgs(Button.ClickEvent));};
            dialog.PreviewKeyDown+=delegate(object sender,KeyEventArgs e){if(e.Key==Key.Escape && !gameList.IsDropDownOpen && !choices.Any(x=>x.IsDropDownOpen))dialog.Close();};
            Processor[] rows=new Processor[0];
            var cache=new Dictionary<int,LookReply>();
            Dictionary<string,string> paths=null;
            Action apply=()=>{
                if(busy)return;
                var result=rows.Where(r=>(hero.SelectedIndex<=0 || r.HeroLabel==(string)hero.SelectedItem)
                    && (part.SelectedIndex<=0 || r.Part==(string)part.SelectedItem)
                    && (side.SelectedIndex<=0 || r.SideLabel==(string)side.SelectedItem)
                    && (socket.SelectedIndex<=0 || r.socket==(string)socket.SelectedItem)).ToArray();
                list.ItemsSource=result;
                if(result.Length>0)list.SelectedIndex=0;
                status.Text=L("Деталей · ","Parts · ")+result.Length+" / "+rows.Length;
                if(result.Length==0 && rows.Length>0)status.Text+=L("   Нет подтверждённых совпадений. Измените фильтры.","   No verified matches. Change filters.");
                selection();
            };
            foreach(var box in choices)box.SelectionChanged+=delegate{apply();};
            LookButton(buttons,L("Сбросить фильтры","Reset filters"),"ProcessorReset",()=>{
                if(busy)return;
                busy=true;foreach(var box in choices)box.SelectedIndex=0;busy=false;apply();
            });
            gameList.ItemsSource=new[]{"Neptunia Sisters VS Sisters · PC"}.Concat(CrossGame.SourceTitles().Where((name,i)=>i!=CrossGame.VitaIndex)).ToArray();
            dialog.Closed+=delegate{closed=true;};
            gameList.SelectionChanged+=async delegate{
                int n=gameList.SelectedIndex;
                if(n<0)return;
                busy=true;filters.IsEnabled=false;rows=new Processor[0];list.ItemsSource=null;selection();
                reasons.Visibility=Visibility.Collapsed;
                foreach(var box in choices)box.ItemsSource=null;
                status.Text=L("Проверка креплений…","Checking mounts…");
                try{
                    LookReply reply;
                    if(!cache.TryGetValue(n,out reply)){
                        string folder=n==0?null:CrossGame.ResolveSource(n,EditorRuntime.Preferences,script,ref paths);
                        reply=await Task.Run(()=>LookRequest(new {cmd="look-library",source=n,folder=folder}));
                        if(closed)return;
                        cache[n]=reply;
                    }
                    rows=reply.processors;
                    Func<IEnumerable<string>,string[]> options=values=>new[]{L("Все","All")}.Concat(values.Distinct().OrderBy(x=>x)).ToArray();
                    hero.ItemsSource=options(rows.Select(r=>r.HeroLabel));
                    part.ItemsSource=options(rows.Select(r=>r.Part));
                    side.ItemsSource=options(rows.Select(r=>r.SideLabel));
                    socket.ItemsSource=options(rows.Select(r=>r.socket));
                    foreach(var box in choices)box.SelectedIndex=0;
                    reasons.Header=L("Недоступные детали · ","Unavailable parts · ")+reply.issues.Length;
                    report.Text=String.Join("\n",reply.issues);
                    reasons.Visibility=reply.issues.Length>0?Visibility.Visible:Visibility.Collapsed;
                    reasons.IsExpanded=rows.Length==0;
                    busy=false;apply();
                }catch(Exception e){status.Text=L("Не удалось открыть источник. ","Cannot open source. ")+e.Message;}
                finally{busy=false;filters.IsEnabled=true;}
            };
            gameList.SelectedIndex=0;
            dialog.ShowDialog();
        }
    }
}

using System;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using System.Threading.Tasks;
using System.Windows;
using System.Windows.Automation;
using System.Windows.Controls;

namespace Svs.ModManager {
    internal static class ModDependencies {
        sealed class Issue {
            public string chain {get;set;}
            public string dependency {get;set;}
            public string current {get;set;}
            public bool conflict {get;set;}
            public string requirement {get;set;}
            public string found {get;set;}
            public string[] available {get;set;}
        }
        sealed class Change {
            public string id {get;set;}
            public string from {get;set;}
            public string to {get;set;}
            public bool disabled {get;set;}
            public bool reset {get;set;}
            public string sha256 {get;set;}
        }
        sealed class Plan {
            public Change[] changes {get;set;}
            public string token {get;set;}
            public string[] order {get;set;}
            public int unresolved {get;set;}
            public int dropped {get;set;}
        }
        sealed class Review {
            public string profile {get;set;}
            public string[] requested {get;set;}
            public string[] before {get;set;}
            public bool compatible {get;set;}
            public Issue[] issues {get;set;}
            public string[] errors {get;set;}
            public Plan[] plans {get;set;}
            public bool limited {get;set;}
        }
        static string T(string ru,string en){return EditorText.English?en:ru;}

        internal static async Task<string[]> Add(Window owner,string cli,string store,string profile,string hash,IEnumerable<ModEntry> catalog){
            var view=await ModLibrary.Request<Review>(cli,store,"add",profile,hash,"--explain");
            Plan plan=view.compatible?view.plans.Single():Choose(owner,view,false);
            if(plan==null)return null;
            var changed=plan.changes.Select(c=>catalog.FirstOrDefault(e=>Hash(e)==c.sha256)).ToArray();
            if(changed.Any(r=>r==null))throw new InvalidDataException(T("Обновите список модов.","Refresh the mod list."));
            if(!ModEntry.ConfirmCode(owner,changed))return null;
            return new[]{hash,"--solution",plan.token};
        }
        static string Hash(ModEntry e){
            var row=e as ModsPage.Row;
            return row!=null?row.sha256:((LibraryPackage)e).sha256;
        }
        internal static async Task<string> Preview(Window owner,string cli,string store,string profile,string[] paths,System.Threading.CancellationToken stop=default(System.Threading.CancellationToken)){
            var view=await ModLibrary.RequestWithStop<Review>(cli,store,"preview",profile,stop,paths.Concat(new[]{"--explain"}).ToArray());
            stop.ThrowIfCancellationRequested();
            if(view.compatible)throw new InvalidDataException(T("Повторите предварительную проверку.","Run preview again."));
            var plan=Choose(owner,view,true);
            return plan==null?null:plan.token;
        }
        static string Explain(Issue item,Plan plan){
            var change=plan==null?null:plan.changes.FirstOrDefault(c=>c.id==item.dependency);
            return item.chain+(item.conflict?T("   ·   несовместимо с ","   ·   conflicts with "):T("   ·   требуется ","   ·   requires "))+item.requirement+
                (item.current==null?T("   ·   нет в профиле","   ·   not active"):T("   ·   в профиле ","   ·   in profile ")+item.current)+
                (change==null?"":T("   ·   в варианте ","   ·   proposed ")+change.to)+
                (plan==null && item.found!=null && item.current!=item.found?T("   ·   проверена ","   ·   tested ")+item.found:"")+
                (item.available.Length==0?T("   ·   нет в библиотеке","   ·   missing from library"):T("   ·   доступны ","   ·   available ")+String.Join(", ",item.available));
        }
        static string Impact(Review view,Plan p){
            var lines=new List<string>();
            foreach(var c in p.changes){
                string previous=c.from==null?T("добавить","add"):c.from+(c.disabled?T(" (отключён)"," (disabled)"):"");
                lines.Add(c.id+"     "+previous+" → "+c.to+(c.reset?T("   ·   настройки сбросятся","   ·   settings will reset"):""));
            }
            if(p.dropped!=0)lines.Add(T("Прежних решений конфликтов будет сброшено — ","Conflict choices to reset — ")+p.dropped);
            if(p.unresolved!=0)lines.Add(T("После выбора потребуется решить конфликтов — ","Conflicts to resolve after selection — ")+p.unresolved);
            lines.Add("");
            lines.Add(T("Сейчас    ","Current    ")+String.Join(" → ",view.before.DefaultIfEmpty("—")));
            lines.Add(T("После      ","After        ")+String.Join(" → ",p.order));
            return String.Join(Environment.NewLine,lines);
        }
        static Plan Choose(Window owner,Review view,bool preview){
            bool any=view.plans.Length!=0;
            var panel=new DockPanel{Margin=new Thickness(18)};
            var w=new Window{Owner=owner,Title=T("Зависимости","Dependencies")+" · "+view.profile,Content=panel,
                WindowStartupLocation=WindowStartupLocation.CenterOwner,Width=Math.Min(910,SystemParameters.WorkArea.Width),
                Height=Math.Min(any?640:475,SystemParameters.WorkArea.Height),MinHeight=450,MinWidth=560,
                Background=owner.Background,Foreground=owner.Foreground};
            AutomationProperties.SetAutomationId(w,"DependencyReview");
            var head=new StackPanel();
            DockPanel.SetDock(head,Dock.Top);panel.Children.Add(head);
            head.Children.Add(new TextBlock{Text=any?T("Выберите совместимые версии","Choose compatible versions"):
                T("Совместимый набор не найден","No compatible set found"),FontSize=19,FontWeight=FontWeights.SemiBold});
            var label=new TextBlock{Text=String.Join(", ",view.requested),TextTrimming=TextTrimming.CharacterEllipsis,Margin=new Thickness(0,5,0,10)};
            label.ToolTip=label.Text;head.Children.Add(label);
            var footer=new DockPanel{Margin=new Thickness(0,12,0,0)};
            DockPanel.SetDock(footer,Dock.Bottom);panel.Children.Add(footer);
            Func<string,string,Button> button=(id,text)=>{
                var b=new Button{Content=text,Padding=new Thickness(12,5,12,5),VerticalAlignment=VerticalAlignment.Center,Margin=new Thickness(6,0,0,0)};
                b.SetResourceReference(FrameworkElement.StyleProperty,"MenuButton");
                AutomationProperties.SetAutomationId(b,"Dependency"+id);
                DockPanel.SetDock(b,Dock.Right);footer.Children.Add(b);return b;
            };
            var ok=button("Accept",preview?T("К проверке импорта","Preview import"):T("Применить к профилю","Apply to profile"));
            ok.IsEnabled=any;ok.Visibility=any?Visibility.Visible:Visibility.Collapsed;
            var cancel=button("Cancel",any?T("Отмена","Cancel"):T("Назад","Back"));
            cancel.IsCancel=true;cancel.IsDefault=true;
            cancel.Click+=delegate{w.DialogResult=false;};
            footer.Children.Add(new TextBlock{VerticalAlignment=VerticalAlignment.Center,TextWrapping=TextWrapping.Wrap,Text=any?
                (preview?T("Изменения вступят в силу после импорта.","Changes take effect only after import."):
                T("Изменится только выбранный профиль. Файлы игры останутся прежними.","Only the selected profile changes. Game files stay untouched.")):
                T("Добавьте подходящие версии в библиотеку или выберите другую версию мода.","Add compatible releases to the library or choose another mod version.")});
            var grid=new Grid();
            panel.Children.Add(grid);
            grid.RowDefinitions.Add(new RowDefinition{Height=new GridLength(any?0.86:1,GridUnitType.Star)});
            if(any){
                grid.RowDefinitions.Add(new RowDefinition{Height=GridLength.Auto});
                grid.RowDefinitions.Add(new RowDefinition{Height=new GridLength(1,GridUnitType.Star)});
            }
            Func<int,string,TextBox> box=(index,key)=>{
                var t=new TextBox{IsReadOnly=true,TextWrapping=TextWrapping.Wrap,VerticalScrollBarVisibility=ScrollBarVisibility.Auto,
                    Padding=new Thickness(9,7,9,7),VerticalContentAlignment=VerticalAlignment.Top};
                AutomationProperties.SetAutomationId(t,"Dependency"+key);
                Grid.SetRow(t,index);grid.Children.Add(t);return t;
            };
            var reasons=box(0,"Chains");
            Action<Plan> describe=plan=>{
                var lines=view.issues.Select(i=>Explain(i,plan)).Concat(view.errors).ToList();
                if(view.limited)lines.Insert(0,T("Достигнут предел поиска. Показаны найденные варианты.","Search limit reached. Showing the results found."));
                reasons.Text=String.Join(Environment.NewLine+Environment.NewLine,lines);
                reasons.ScrollToHome();
            };
            if(any){
                var select=new ComboBox{Margin=new Thickness(0,12,0,10),MaxDropDownHeight=280};
                AutomationProperties.SetAutomationId(select,"DependencyPlans");
                AutomationProperties.SetName(select,T("Варианты замены","Replacement options"));
                Grid.SetRow(select,1);grid.Children.Add(select);
                var changes=box(2,"Impact");
                for(int i=0;i<view.plans.Length;i++){
                    var p=view.plans[i];
                    var parts=p.changes.Where(c=>c.from!=null || view.plans.Any(q=>!q.changes.Any(other=>other.sha256==c.sha256)));
                    select.Items.Add(T("Вариант ","Option ")+(i+1)+"    ·    "+String.Join(", ",parts.Select(c=>c.id+" "+c.to).DefaultIfEmpty(String.Join(", ",p.changes.Select(c=>c.id+" "+c.to)))));
                }
                select.SelectionChanged+=delegate{
                    if(select.SelectedIndex<0)return;
                    describe(view.plans[select.SelectedIndex]);
                    changes.Text=Impact(view,view.plans[select.SelectedIndex]);changes.ScrollToHome();
                    select.ToolTip=select.SelectedItem;
                };
                select.SelectedIndex=0;
                ok.Click+=delegate{w.DialogResult=true;};
                if(w.ShowDialog()==true)return view.plans[select.SelectedIndex];
            }else{describe(null);w.ShowDialog();}
            return null;
        }
    }
}

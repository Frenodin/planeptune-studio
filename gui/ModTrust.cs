using System;
using System.IO;
using System.Linq;
using System.Windows;
using System.Windows.Automation;
using System.Windows.Controls;

namespace Svs.ModManager {
    public sealed class ProfilePolicy {
        public string state {get;set;}
        public string[] classes {get;set;}
        public string previous {get;set;}
        public string previous_release {get;set;}
        internal static string T(string ru,string en){return EditorText.English?en:ru;}
        public bool Restricted {get{return state!="default" && state!="allowed";}}
        public string Label {get{
            switch(state){
                case "default":return T("Общие правила","Default rules");
                case "blocked":return T("Запрещено","Blocked");
                case "allowed":return T("Разрешено","Allowed");
                case "release_changed":return T("Пакет изменён","Package changed");
                case "signer_changed":return T("Подписант изменился","Signer changed");
                default:return T("Неизвестно","Unknown");
            }
        }}
        internal static string TypeName(string value){
            switch(value){
                case "data":return T("Данные","Data");
                case "lua":return "Lua";
                case "native":return T("Нативный код и плагины","Native code and plugins");
                default:return T("Другой код","Other code");
            }
        }
        public string Description {get{return Label+"   ·   "+String.Join("  /  ",classes.Select(TypeName));}}
    }
    internal sealed partial class ModLibrary {
        sealed class TrustFile {
            public string kind {get;set;}
            public string path {get;set;}
            public string sha256 {get;set;}
            public string sample {get;set;}
            public long size {get;set;}
            public override string ToString(){return ProfilePolicy.TypeName(kind)+"   ·   "+Path.GetFileName(path);}
        }
        sealed class TrustReview {
            public string profile {get;set;}
            public string id {get;set;}
            public string version {get;set;}
            public string sha256 {get;set;}
            public string token {get;set;}
            public bool selected {get;set;}
            public ModSigner signature {get;set;}
            public ProfilePolicy policy {get;set;}
            public TrustFile[] files {get;set;}
            public ModsPage.Requirement[] dependencies {get;set;}
            static string T(string ru,string en){return ProfilePolicy.T(ru,en);}
            static Button Make(Panel panel,string id,string title){
                var b=new Button{Content=title,Padding=new Thickness(10,5,10,5),Margin=new Thickness(0,4,7,0)};
                b.SetResourceReference(FrameworkElement.StyleProperty,"MenuButton");
                AutomationProperties.SetAutomationId(b,"Trust"+id);panel.Children.Add(b);return b;
            }
            public string Choose(Window owner){
                string decision=null;
                var panel=new DockPanel{Margin=new Thickness(18)};
                var dialog=new Window{Owner=owner,Content=panel,Title=T("Доверие в профиле","Profile trust")+" · "+profile,
                    WindowStartupLocation=WindowStartupLocation.CenterOwner,Width=Math.Min(920,SystemParameters.WorkArea.Width),
                    Height=Math.Min(602,SystemParameters.WorkArea.Height),MinWidth=650,MinHeight=485,
                    Background=owner.Background,Foreground=owner.Foreground};
                AutomationProperties.SetAutomationId(dialog,"TrustWindow");
                var top=new StackPanel();DockPanel.SetDock(top,Dock.Top);panel.Children.Add(top);
                top.Children.Add(new TextBlock{Text=id+"  ·  "+version+"   /   "+profile,
                    FontSize=20,FontWeight=FontWeights.SemiBold,TextWrapping=TextWrapping.Wrap});
                var title=new TextBlock{Text=policy.Description,FontWeight=FontWeights.SemiBold,TextWrapping=TextWrapping.Wrap,Margin=new Thickness(0,6,0,6)};
                AutomationProperties.SetAutomationId(title,"TrustTitle");top.Children.Add(title);
                string unsigned=T("Без подписи","Unsigned");
                string info=T("Пакет","Package")+" SHA-256   "+sha256+"\n"+
                    (signature==null?unsigned:signature.author+"   ·   "+(!signature.current?T("Вне срока","Expired or not yet valid"):signature.trusted?T("Знакомый ключ","Known key"):T("Незнакомый ключ","Unknown key"))+"\n"+
                    T("Сертификат","Certificate")+" SHA-256   "+signature.fingerprint);
                if(policy.state=="signer_changed" || (policy.previous_release!=null && policy.previous!=(signature==null?null:signature.fingerprint)))
                    info+="\n"+T("Прежний сертификат","Previous certificate")+"   "+(policy.previous??unsigned);
                if(dependencies.Length>0)info+="\n"+T("Зависимости","Dependencies")+"   "+String.Join(", ",dependencies.Select(x=>x.ToString()));
                top.Children.Add(new TextBox{Text=info,IsReadOnly=true,TextWrapping=TextWrapping.Wrap,Margin=new Thickness(0,0,0,10),
                    Padding=new Thickness(7),MaxHeight=128,VerticalScrollBarVisibility=ScrollBarVisibility.Auto});
                var bottom=new StackPanel();DockPanel.SetDock(bottom,Dock.Bottom);panel.Children.Add(bottom);
                bottom.Children.Add(new TextBlock{Text=selected?
                    T("Запрет действует на все версии этого ID в профиле. Разрешение действует только на этот файл пакета. Изменения вступят в силу при следующем применении. Для уже установленной версии нужен откат.",
                    "Blocking covers this ID in the current profile. Approval covers this exact archive only. Rules apply on the next deployment. Roll back any existing installation separately."):
                    T("В профиле выбрана другая версия. Для изменения правила сначала выберите эту версию в профиле.",
                    "Another version is selected in this profile. Select this release in the profile to change its rule."),
                    TextWrapping=TextWrapping.Wrap,Margin=new Thickness(0,10,0,4)});
                var buttons=new WrapPanel();bottom.Children.Add(buttons);
                var back=Make(buttons,"Back",T("Назад","Back"));
                var block=Make(buttons,"Block",T("Запретить в профиле","Block in profile"));
                var allow=Make(buttons,"Allow",T("Разрешить эту версию","Allow this release"));
                back.IsCancel=true;back.Click+=delegate{dialog.Close();};
                block.IsEnabled=selected && policy.state!="blocked";
                allow.IsEnabled=selected && policy.state!="allowed";
                allow.Click+=delegate{decision="allow";dialog.Close();};
                block.Click+=delegate{decision="block";dialog.Close();};
                var grid=new Grid();
                grid.ColumnDefinitions.Add(new ColumnDefinition{Width=new GridLength(35,GridUnitType.Star)});
                grid.ColumnDefinitions.Add(new ColumnDefinition{Width=new GridLength(65,GridUnitType.Star)});
                panel.Children.Add(grid);
                var list=new ListBox{ItemsSource=files,Margin=new Thickness(0,0,9,0)};
                AutomationProperties.SetAutomationId(list,"TrustFiles");grid.Children.Add(list);
                var details=new TextBox{IsReadOnly=true,TextWrapping=TextWrapping.Wrap,AcceptsReturn=true,Padding=new Thickness(9),
                    VerticalScrollBarVisibility=ScrollBarVisibility.Auto};
                AutomationProperties.SetAutomationId(details,"TrustDetails");Grid.SetColumn(details,1);grid.Children.Add(details);
                list.SelectionChanged+=delegate{
                    var f=list.SelectedItem as TrustFile;
                    if(f==null)return;
                    details.Text=f.path+"\n"+ProfilePolicy.TypeName(f.kind)+"   ·   "+ModDisplay.Size(f.size)+"\nSHA-256   "+f.sha256+
                        (f.sample!=null?"\n\n"+T("Текст Lua без запуска","Lua source without execution")+"\n\n"+f.sample:
                         f.kind=="lua"?"\n\n"+T("Для просмотра доступны файлы UTF-8 объёмом до 64 КиБ на пакет.","Preview supports UTF-8 files up to 64 KiB per package."):"");
                    details.ScrollToHome();
                };
                list.SelectedIndex=0;
                dialog.ShowDialog();
                return decision;
            }
        }
        async void ReviewTrust(object sender,RoutedEventArgs args){
            var row=packages.SelectedItem as LibraryPackage;
            if(row==null || busy || current==null)return;
            ResetPreview();CloseFileForm();ResetCleanup();
            busy=true;
            UI<StackPanel>("LibraryBody").IsEnabled=false;
            UI<Button>("LibraryBack").IsEnabled=false;
            ShowState("busy",Label("Working"));
            string error=null;
            try{
                var review=await Request<TrustReview>(cli,store,"trust",current.profile,row.sha256,"show");
                var decision=review.Choose(window);
                if(decision!=null)
                    await Request<ProfilePolicy>(cli,store,"trust",current.profile,row.sha256,decision,"--expect",review.token);
            }catch(Exception e){error=e.GetBaseException().Message;}
            finally{busy=false;}
            await Perform("status",current.profile);
            if(error!=null)ShowState("error",error);
        }
    }
}

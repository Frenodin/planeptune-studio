using System;
using System.Collections.Generic;
using System.Globalization;
using System.Linq;
using System.Windows;
using System.Windows.Automation;
using System.Windows.Controls;

namespace Svs.ModManager {
    internal sealed partial class ModsPage {
        sealed class SettingField {
            public string key {get;set;}
            public string kind {get;set;}
            public string ru {get;set;}
            public string en {get;set;}
            public int? min {get;set;}
            public int? max {get;set;}
            public string[] choices {get;set;}
        }
        sealed class SettingsForm {
            public string token {get;set;}
            public SettingField[] fields {get;set;}
            public Dictionary<string,object> defaults {get;set;}
            public Dictionary<string,object> values {get;set;}
        }
        void InitModSettings(){
            var open=UI<Button>("Options");
            open.Content=M("Настройки мода…","Mod settings…");
            open.ToolTip=M("Доступно для модов в профиле с настройками от автора.","Available for mods in this profile with author-defined settings.");
            ToolTipService.SetShowOnDisabled(open,true);
            On("Options",async delegate {
                if(busy || selected==null || data==null)return;
                string profile=data.profile;
                Row row=selected;
                busy=true;page.IsEnabled=false;
                bool changed=false;
                try{
                    var schema=await ModLibrary.Request<SettingsForm>(paths.Cli,store,"mod-settings",profile,row.sha256,"show");
                    changed=ShowModSettings(row,profile,schema);
                }catch(Exception e){Status("error",e.GetBaseException().Message);}
                finally{busy=false;page.IsEnabled=true;}
                if(changed)await Load("list");
            });
        }
        bool ShowModSettings(Row row,string profile,SettingsForm schema){
            var pane=new DockPanel{Margin=new Thickness(18)};
            var dialog=new Window{Owner=window,Content=pane,Title=M("Настройки мода","Mod settings")+" · "+profile,
                Width=Math.Min(620,SystemParameters.WorkArea.Width),
                Height=Math.Min(Math.Min(635,220+schema.fields.Length*66),SystemParameters.WorkArea.Height),
                MinWidth=460,MinHeight=390,WindowStartupLocation=WindowStartupLocation.CenterOwner};
            AutomationProperties.SetAutomationId(dialog,"ModSettings");
            dialog.SetResourceReference(Control.BackgroundProperty,"MenuPaper");
            dialog.SetResourceReference(Control.ForegroundProperty,"Ink");
            var head=new StackPanel();
            var foot=new StackPanel();
            DockPanel.SetDock(head,Dock.Top);pane.Children.Add(head);
            DockPanel.SetDock(foot,Dock.Bottom);pane.Children.Add(foot);
            head.Children.Add(new TextBlock{Text=row.id+"   ·   "+row.version,FontSize=18,FontWeight=FontWeights.SemiBold,TextWrapping=TextWrapping.Wrap});
            head.Children.Add(new TextBlock{Text=M("Только для профиля «","Only for profile “")+profile+
                M("». Изменения вступят в силу при следующем применении профиля.","”. Changes take effect the next time you apply this profile."),
                TextWrapping=TextWrapping.Wrap,Margin=new Thickness(0,5,0,14)});
            var form=new StackPanel();
            pane.Children.Add(new ScrollViewer{Content=form,VerticalScrollBarVisibility=ScrollBarVisibility.Auto});
            var status=new TextBlock{TextWrapping=TextWrapping.Wrap,Margin=new Thickness(0,10,0,10),MaxHeight=80};
            AutomationProperties.SetAutomationId(status,"SettingStatus");foot.Children.Add(status);
            var actions=new WrapPanel{HorizontalAlignment=HorizontalAlignment.Right};
            foot.Children.Add(actions);
            Func<string,string,Button> button=(id,label)=>{
                var b=new Button{Content=label,Padding=new Thickness(11,5,11,5),Margin=new Thickness(5,2,0,2)};
                b.SetResourceReference(FrameworkElement.StyleProperty,"MenuButton");
                AutomationProperties.SetAutomationId(b,"Setting"+id);
                actions.Children.Add(b);return b;
            };
            var reset=button("Reset",M("По умолчанию","Defaults"));
            var back=button("Cancel",M("Отмена","Cancel"));back.IsCancel=true;
            back.Click+=delegate{dialog.DialogResult=false;};
            var save=button("Save",M("Сохранить","Save"));save.IsDefault=true;
            var inputs=new Dictionary<string,Control>();
            Func<object,string> format=v=>v is bool ? ((bool)v?M("Да","Yes"):M("Нет","No")) : Convert.ToString(v,CultureInfo.InvariantCulture);
            foreach(var field in schema.fields){
                string key=field.key;
                string title=M(field.ru,field.en);
                var line=new DockPanel{Margin=new Thickness(0,8,10,12)};
                Control input;
                if(field.kind=="bool") input=new CheckBox{HorizontalAlignment=HorizontalAlignment.Right,Padding=new Thickness(5)};
                else if(field.kind=="choice")input=new ComboBox{ItemsSource=field.choices,Width=178};
                else input=new TextBox{MaxLength=11,Width=145,Padding=new Thickness(7,4,7,4)};
                inputs.Add(key,input);input.VerticalAlignment=VerticalAlignment.Center;
                AutomationProperties.SetAutomationId(input,"Setting."+key);AutomationProperties.SetName(input,title);
                input.ToolTip=key;DockPanel.SetDock(input,Dock.Right);line.Children.Add(input);
                var label=new StackPanel{Margin=new Thickness(0,0,12,0)};
                label.Children.Add(new TextBlock{Text=title,FontWeight=FontWeights.SemiBold,TextWrapping=TextWrapping.Wrap});
                label.Children.Add(new TextBlock{FontSize=12,Opacity=.8,TextWrapping=TextWrapping.Wrap,Text=
                    (field.kind=="int"?field.min+" … "+field.max+"    ·    ":"")+M("По умолчанию  ","Default  ")+format(schema.defaults[key])});
                line.Children.Add(label);form.Children.Add(line);
            }
            Action<Dictionary<string,object>> fill=values=>{
                foreach(var pair in inputs){
                    var value=values[pair.Key];
                    if(pair.Value is CheckBox)((CheckBox)pair.Value).IsChecked=(bool)value;
                    else if(pair.Value is ComboBox)((ComboBox)pair.Value).SelectedItem=value;
                    else ((TextBox)pair.Value).Text=format(value);
                }
            };
            fill(schema.values);
            bool saving=false;
            dialog.Closing+=delegate(object s,System.ComponentModel.CancelEventArgs e){if(saving)e.Cancel=true;};
            reset.Click+=delegate{
                fill(schema.defaults);
                status.Text=M("Нажмите «Сохранить», чтобы сбросить настройки в этом профиле.","Save to reset settings in this profile.");
            };
            save.Click+=async delegate{
                if(saving)return;
                var args=new List<string>{row.sha256,"set","--expect",schema.token};
                foreach(var f in schema.fields){
                    var c=inputs[f.key];
                    string text;
                    if(c is CheckBox)text=((CheckBox)c).IsChecked==true?"true":"false";
                    else if(c is ComboBox)text=(string)((ComboBox)c).SelectedItem;
                    else{
                        int number;
                        if(!Int32.TryParse(((TextBox)c).Text,NumberStyles.Integer,CultureInfo.InvariantCulture,out number) || number<f.min || number>f.max){
                            status.Text=M(f.ru,f.en)+M(" — введите целое число в диапазоне "," — enter a whole number in the range ")+f.min+" … "+f.max;
                            c.BringIntoView();c.Focus();return;
                        }
                        text=number.ToString(CultureInfo.InvariantCulture);
                    }
                    args.Add(f.key+"="+text);
                }
                saving=true;pane.IsEnabled=false;status.Text=L("LibraryWorking");
                try{
                    await ModLibrary.Request<LibraryResult>(paths.Cli,store,"mod-settings",profile,args.ToArray());
                    saving=false;dialog.DialogResult=true;
                }catch(Exception e){status.ToolTip=status.Text=e.GetBaseException().Message;}
                finally{saving=false;pane.IsEnabled=true;}
            };
            return dialog.ShowDialog()==true;
        }
    }
}

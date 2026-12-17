using System;
using System.IO;
using System.Linq;
using System.Collections.Generic;
using System.Web.Script.Serialization;
using System.Windows;
using System.Windows.Automation;
using System.Windows.Controls;

namespace Svs.ModManager {
    internal sealed partial class SettingsPage {
        readonly Dictionary<string,string> installations=new Dictionary<string,string>(StringComparer.OrdinalIgnoreCase);
        ComboBox installationList;
        bool canEditInstallations;

        static bool SameGameFolder(string a, string b) {
            return String.Equals(a.Trim().Replace('/','\\').TrimEnd('\\'), b.Trim().Replace('/','\\').TrimEnd('\\'), StringComparison.OrdinalIgnoreCase);
        }

        void InstallationPicker() {
            installations.Clear();
            bool en=EditorText.English;
            canEditInstallations=preferences.Argument("Game")==null;
            try {
                var old=new JavaScriptSerializer().Deserialize<Dictionary<string,string>>(preferences.Custom("installations")??"{}");
                foreach(var pair in old){
                    if(String.IsNullOrWhiteSpace(pair.Key) || String.IsNullOrWhiteSpace(pair.Value))throw new InvalidDataException();
                    installations.Add(pair.Key,pair.Value);
                }
            } catch(Exception) {
                installations.Clear();
                canEditInstallations=false;
                Error(en?"Cannot read the installation list. It will be preserved.":"Ошибка чтения списка установок. Список будет сохранён без изменений.");
            }
            var box=new StackPanel{Margin=new Thickness(0,0,0,5),IsEnabled=canEditInstallations};
            var form=new Grid();
            form.ColumnDefinitions.Add(new ColumnDefinition{Width=GridLength.Auto});
            form.ColumnDefinitions.Add(new ColumnDefinition());
            form.ColumnDefinitions.Add(new ColumnDefinition{Width=GridLength.Auto});
            form.RowDefinitions.Add(new RowDefinition{Height=GridLength.Auto});
            form.RowDefinitions.Add(new RowDefinition{Height=GridLength.Auto});
            var add=new Button{Content=en?"Add path":"Добавить путь"};
            var remove=new Button{Content=en?"Forget path":"Убрать из списка"};
            var name=new TextBox{MaxLength=60};
            installationList=new ComboBox{MaxDropDownHeight=270};
            AutomationProperties.SetAutomationId(installationList,"InstallationList");
            AutomationProperties.SetAutomationId(name,"InstallationName");
            AutomationProperties.SetAutomationId(remove,"RemoveInstallation");
            AutomationProperties.SetAutomationId(add,"AddInstallation");
            for(int i=0;i<2;i++){
                Control input=i==0?(Control)installationList:name;
                var button=i==0?remove:add;
                string text=i==0?(en?"SvS installations":"Установки SvS"):(en?"Installation name":"Название установки");
                var label=new TextBlock{Text=text,VerticalAlignment=VerticalAlignment.Center};
                AutomationProperties.SetName(input,text);
                input.Margin=new Thickness(10,3,7,3);
                button.Margin=new Thickness(0,3,0,3);
                Grid.SetColumn(input,1);Grid.SetColumn(button,2);
                foreach(var item in new FrameworkElement[]{label,input,button}){
                    Grid.SetRow(item,i);form.Children.Add(item);
                }
            }
            box.Children.Add(form);
            var hint=new TextBlock{Text=en?"To add an installation, choose the game folder below and enter a name. Apply changes and restart to switch installations.":"Чтобы добавить установку, выберите папку игры ниже и введите название. После смены установки примените настройки и перезапустите программу.",TextWrapping=TextWrapping.Wrap,FontSize=12,Margin=new Thickness(0,3,0,0)};
            hint.SetResourceReference(TextBlock.ForegroundProperty,"Muted");
            box.Children.Add(hint);
            UI<StackPanel>("SettingsPaths").Children.Insert(0,box);
            var field=fields["Game"];
            // The folder currently in the form is not a saved alias until the user adds it.
            var current=new ComboBoxItem{MinHeight=30,VerticalContentAlignment=VerticalAlignment.Center};
            bool updating=false;
            Action match=delegate{
                string path=field.Text.Trim();
                var saved=installationList.Items.OfType<ComboBoxItem>().FirstOrDefault(item=>item.Tag!=null && SameGameFolder(installations[(string)item.Tag],path));
                updating=true;
                current.Visibility=saved==null?Visibility.Visible:Visibility.Collapsed;
                current.Content=path.Length>0?(en?"Game folder · ":"Папка игры · ")+path:
                    installations.Count>0?(en?"Choose an installation":"Выберите установку"):(en?"Choose a game folder below":"Укажите папку игры ниже");
                current.ToolTip=installationList.ToolTip=path.Length>0?path:null;
                current.IsEnabled=path.Length>0;
                installationList.IsEnabled=path.Length>0 || installations.Count>0;
                installationList.SelectedItem=saved??current;
                remove.IsEnabled=saved!=null;
                updating=false;
            };
            Action refresh=delegate{
                installationList.Items.Clear();
                installationList.Items.Add(current);
                foreach(var key in installations.Keys.OrderBy(x=>x))
                    installationList.Items.Add(new ComboBoxItem{Content=key,Tag=key,ToolTip=installations[key],MinHeight=30,VerticalContentAlignment=VerticalAlignment.Center});
                match();
            };
            refresh();
            installationList.SelectionChanged+=delegate{
                if(updating)return;
                var item=installationList.SelectedItem as ComboBoxItem;
                string key=item==null?null:item.Tag as string;
                if(key!=null)field.Text=installations[key];
            };
            field.TextChanged+=delegate{match();};
            add.Click+=delegate{
                string key=name.Text.Trim(), path;
                if(key.Length==0 || installations.ContainsKey(key)){
                    Error(en?"Enter an unused name.":"Введите свободное имя.");return;
                }
                if(!Validate("Game",out path,true))return;
                path=Path.GetFullPath(field.Text.Trim()).TrimEnd('\\','/');
                if(!Directory.Exists(Path.Combine(path,"neptunia-sisters-vs-sisters_Data")) || installations.Values.Any(other=>SameGameFolder(path,other))){
                    Error(en?"Missing game data or duplicate path.":"Нет данных игры или путь уже добавлен.");return;
                }
                installations.Add(key,path);field.Text=path;name.Clear();refresh();Error(null);
            };
            remove.Click+=delegate{
                var item=installationList.SelectedItem as ComboBoxItem;
                string key=item==null?null:item.Tag as string;
                if(key!=null){installations.Remove(key);refresh();Error(null);}
            };
        }
    }
}

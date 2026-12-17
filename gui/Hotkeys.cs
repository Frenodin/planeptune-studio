using System;
using System.Collections.Generic;
using System.Linq;
using System.Windows;
using System.Windows.Controls;
using System.Windows.Input;

namespace Svs.ModManager {
    internal static class Hotkeys {
        internal static readonly Dictionary<string,string> Defaults=new Dictionary<string,string>{
            {"search","Ctrl+F"},{"global","Ctrl+Shift+F"},{"open","Ctrl+O"},{"save","Ctrl+S"},
            {"pin","Ctrl+T"},{"close","Ctrl+W"},{"next","Ctrl+Tab"},{"compare","Ctrl+Shift+B"},
            {"resources","Ctrl+Shift+R"},{"collections","Ctrl+Shift+L"}
        };
        static Dictionary<string,string> current=new Dictionary<string,string>(Defaults);
        internal static string Name(string id){return current[id];}
        internal static string Gesture(Key key,ModifierKeys mods){
            if(mods==ModifierKeys.None && key>=Key.F2 && key<=Key.F12)return key.ToString();
            if(mods==ModifierKeys.Control && key==Key.Tab)return "Ctrl+Tab";
            if(key<Key.A || key>Key.Z)return null;
            if(mods==(ModifierKeys.Control|ModifierKeys.Shift))return "Ctrl+Shift+"+key;
            if(mods!=ModifierKeys.Control || "ACDVXYZ".Contains(key.ToString()))return null;
            return "Ctrl+"+key;
        }
        internal static bool Valid(string gesture){
            if(String.IsNullOrEmpty(gesture))return false;
            var parts=gesture.Split('+');
            Key key;
            return Enum.TryParse(parts.Last(),out key) && Gesture(key,parts.Length==1?ModifierKeys.None:
                parts.Length==2?ModifierKeys.Control:ModifierKeys.Control|ModifierKeys.Shift)==gesture;
        }
        internal static void Load(ManagerPreferences preferences){
            var next=Defaults.ToDictionary(p=>p.Key,p=>preferences.Get("key."+p.Key)??p.Value);
            current=next.Values.All(Valid) && next.Values.Distinct().Count()==next.Count?next:new Dictionary<string,string>(Defaults);
        }
        internal static string Match(Key key,ModifierKeys mods){
            var gesture=Gesture(key,mods);
            return gesture==null?null:current.FirstOrDefault(p=>p.Value==gesture).Key;
        }
        internal static bool Is(KeyEventArgs e,string command){return Match(e.Key,Keyboard.Modifiers)==command;}
    }
    internal sealed partial class SettingsPage {
        readonly Dictionary<string,TextBox> keyInputs=new Dictionary<string,TextBox>();
        void LoadBindings(bool resetKeys){
            var panel=UI<StackPanel>("BindingRows");
            panel.Children.Clear();keyInputs.Clear();
            var labels=(EditorText.English?"Catalog and mods search|Search games|Open project|Save|Keep record open|Close tab|Next tab|Compare|Resources|Collections":
                "Поиск в каталоге и модах|Поиск по играм|Открыть проект|Сохранить|Оставить карточку открытой|Закрыть вкладку|Следующая вкладка|Сравнить|Ресурсы|Коллекции").Split('|');
            int i=0;
            foreach(var pair in Hotkeys.Defaults){
                var row=new DockPanel{Margin=new Thickness(0,0,0,6)};
                var input=new TextBox{IsReadOnly=true,Width=176,Text=resetKeys?pair.Value:Hotkeys.Name(pair.Key),ToolTip=pair.Value};
                keyInputs.Add(pair.Key,input);
                input.PreviewKeyDown+=delegate(object sender,KeyEventArgs e){
                    if(e.Key==Key.Tab && Keyboard.Modifiers!=ModifierKeys.Control || e.Key==Key.Escape ||
                        e.Key==Key.LeftCtrl || e.Key==Key.RightCtrl || e.Key==Key.LeftShift || e.Key==Key.RightShift || e.Key==Key.System)return;
                    e.Handled=true;
                    var chord=Hotkeys.Gesture(e.Key,Keyboard.Modifiers);
                    if(chord==null){Error(EditorText.English?"Reserved or unsupported shortcut.":"Сочетание занято системой или не поддерживается.");return;}
                    input.Text=chord;Error(null);
                };
                DockPanel.SetDock(input,Dock.Right);row.Children.Add(input);
                row.Children.Add(new Label{Target=input,Content=labels[i++],VerticalAlignment=VerticalAlignment.Center});
                panel.Children.Add(row);
            }
        }
        bool ReadBindings(Dictionary<string,string> changes){
            var seen=new HashSet<string>();
            foreach(var pair in keyInputs){
                var key=pair.Value.Text;
                if(!Hotkeys.Valid(key) || !seen.Add(key)){
                    tabs.SelectedIndex=4;pair.Value.Focus();
                    Error((EditorText.English?"Duplicate or invalid shortcut: ":"Повтор или недопустимое сочетание · ")+key);return false;
                }
                changes["key."+pair.Key]=key==Hotkeys.Defaults[pair.Key]?null:key;
            }
            return true;
        }
    }
}

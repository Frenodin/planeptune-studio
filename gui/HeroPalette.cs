using System;
using System.Collections.Generic;
using System.Linq;
using System.Windows;
using System.Windows.Controls;
using System.Windows.Media;
using System.Threading.Tasks;
using System.Web.Script.Serialization;

namespace Svs.ModManager {
    internal sealed partial class PlayableWizard {
        readonly Dictionary<string,Dictionary<string,string>> paints=new Dictionary<string,Dictionary<string,string>>();
        string paletteId;
        ComboBox paletteBox{get{return E<ComboBox>("PaletteMaterial");}}
        void SetPalette(string id){
            E<Expander>("PartPalette").IsEnabled=id!=null;
            if(id==paletteId)return;
            paletteId=id;
            paletteBox.ItemsSource=null;
            Input("PaletteValue").Text="";
            Label("PaletteInfo").Text=D("Цвет заменяет оттенок текстуры с сохранением теней и прозрачности. Общие текстуры меняются вместе.",
                "Change a texture’s hue while keeping shading and transparency. Shared textures change together.");
        }
        void PaletteControls(){
            E<Expander>("PartPalette").Header=D("Цвет деталей","Part colours");
            Btn("PaletteLoad").Content=D("Найти текстуры","Find textures");
            Btn("PaletteApply").Content=D("Окрасить","Tint");
            Btn("PaletteReset").Content=D("Исходный цвет","Original colour");
            var input=Input("PaletteValue");
            Func<string> value=()=>input.Text.Trim().TrimStart('#').ToUpperInvariant();
            input.TextChanged+=delegate{
                string hex=value();
                bool valid=hex.Length==6 && hex.All(Uri.IsHexDigit);
                E<Border>("PaletteSample").Background=valid?new SolidColorBrush((Color)ColorConverter.ConvertFromString("#"+hex)):Brushes.Transparent;
                Btn("PaletteApply").IsEnabled=valid && paletteBox.SelectedIndex>=0;
            };
            foreach(string hex in new[]{"#23BCB6","#54A6FD","#6248CE","#CC62CF","#F15582","#FFC44C","#F1F1FA","#485270"}){
                string code=hex;
                var chip=new Button{Width=25,Height=24,ToolTip=code,Margin=new Thickness(0,0,4,3),Padding=new Thickness(3),
                    Content=new Border{Width=16,Height=15,Background=new SolidColorBrush((Color)ColorConverter.ConvertFromString(code))}};
                chip.Click+=delegate{input.Text=code;};
                E<WrapPanel>("PaletteChips").Children.Add(chip);
            }
            Btn("PaletteApply").IsEnabled=Btn("PaletteReset").IsEnabled=false;
            paletteBox.SelectionChanged+=delegate{
                string key=paletteBox.SelectedItem==null?null:((KeyValuePair<string,string>)paletteBox.SelectedItem).Key,hex;
                Btn("PaletteReset").IsEnabled=key!=null;
                input.Text="";
                if(paletteId!=null && key!=null && paints.ContainsKey(paletteId) && paints[paletteId].TryGetValue(key,out hex))input.Text="#"+hex;
            };
            Btn("PaletteLoad").Click+=async delegate{
                string id=paletteId;
                if(id==null)return;
                try{
                    var rig=ReadRig(slots[formMenu.SelectedIndex]);
                    Btn("PaletteLoad").IsEnabled=false;
                    var result=await Task.Run(()=>new JavaScriptSerializer().Deserialize<Dictionary<string,string>>(
                        run("hero-preview",new{sha=rig.sha,address=rig.address,paletteOnly=true})));
                    if(id!=paletteId || !view.IsVisible)return;
                    paletteBox.ItemsSource=result.Select(p=>new KeyValuePair<string,string>(p.Key,
                        System.Text.RegularExpressions.Regex.Replace(p.Value,@"^rb_[a-f0-9]{32}-","")+" · #"+p.Key)).ToArray();
                    paletteBox.SelectedIndex=0;
                    if(result.Count==0)Label("PaletteInfo").Text=D("Нет цветовых текстур.","No colour textures.");
                }catch(Exception ex){Label("PaletteInfo").Text=ex.GetBaseException().Message;}
                finally{Btn("PaletteLoad").IsEnabled=true;}
            };
            Action<bool> paint=reset=>{
                var key=paletteBox.SelectedItem==null?null:((KeyValuePair<string,string>)paletteBox.SelectedItem).Key;
                if(key==null || paletteId==null)return;
                if(!paints.ContainsKey(paletteId))paints[paletteId]=new Dictionary<string,string>();
                if(reset){paints[paletteId].Remove(key);input.Text="";}
                else if(value().Length==6 && value().All(Uri.IsHexDigit))paints[paletteId][key]=value();
                else return;
                PreviewRig(slots[formMenu.SelectedIndex]);
            };
            Btn("PaletteApply").Click+=delegate{paint(false);};
            Btn("PaletteReset").Click+=delegate{paint(true);};
        }
    }
}

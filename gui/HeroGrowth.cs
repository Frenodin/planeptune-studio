#pragma warning disable 0649
using System;
using System.Linq;
using System.Windows;
using System.Windows.Controls;
using System.Collections.Generic;

namespace Svs.ModManager {
    internal sealed partial class PlayableWizard {
        public class Growth {public int start,early,middle,late;}
        public class Gauges {public int ap,cap,tactical,recovery,exe,gain,drain;}
        TextBox[] growthFields,gaugeFields;
        Dictionary<string,long[]> xpCurves;
        TextBox[] Numbers(string section,string[] labels){
            var grid=E<Panel>(section+"Values");
            var boxes=new TextBox[labels.Length];
            for(int i=0;i<boxes.Length;i++){
                var cell=new StackPanel{Margin=new Thickness(0,4,6,0)};
                var input=boxes[i]=new TextBox{MaxLength=7,Padding=new Thickness(4)};
                cell.Children.Add(new Label{Content=labels[i],Target=input,Padding=new Thickness(0,3,0,3)});
                cell.Children.Add(input);grid.Children.Add(cell);
                input.TextChanged+=delegate{ShowGrowth();};
            }
            var enable=E<CheckBox>(section+"On");
            enable.Checked+=delegate{grid.IsEnabled=true;ShowGrowth();};
            enable.Unchecked+=delegate{grid.IsEnabled=false;ShowGrowth();};
            grid.IsEnabled=false;
            return boxes;
        }
        void SetupGrowth(Listing docs){
            xpCurves=docs.experience??new Dictionary<string,long[]>();
            E<Expander>("GrowthBox").Header=D("Уровни и опыт","Levels and experience");
            E<Expander>("GaugeBox").Header=D("AP, спецнавыки и EXE","AP, tactical skills and EXE");
            E<CheckBox>("GrowthOn").Content=D("Свой стартовый уровень и опыт","Custom starting level and XP");
            E<CheckBox>("GaugeOn").Content=D("Свои шкалы ресурсов","Custom gauges");
            growthFields=Numbers("Growth",new[]{D("Уровень · 1–99","Level · 1–99"),"XP % · 1–29","XP % · 30–59","XP % · 60–99"});
            gaugeFields=Numbers("Gauge",new[]{D("Базовый AP","Base AP"),D("Максимум AP","Max AP"),D("Шкала спецнавыков","Tactical gauge"),D("Восстановление %","Recovery %"),D("Максимум EXE","EXE capacity"),D("Набор EXE %","EXE gain %"),D("Расход EXE %","EXE drain %")});
            Label("GaugeSample").Text=D("AP 1–999, шкала спецнавыков 1–100 000, восстановление 1–10 000%, EXE 100–1 000 000, набор и расход 1–1000%.","AP 1–999, tactical gauge 1–100,000, recovery 1–10,000%, EXE 100–1,000,000, gain and drain 1–1000%.");
        }
        void OpenGrowth(Growth g,Gauges p){
            if(HeroBase.SelectedIndex<0)return;
            var row=prototypes[HeroBase.SelectedIndex];
            E<CheckBox>("GrowthOn").IsChecked=g!=null;
            E<CheckBox>("GaugeOn").IsChecked=p!=null;
            g=g??new Growth{start=progressData==null?Math.Max(1,row.level):progressData.level,early=100,middle=100,late=100};
            p=p??new Gauges{ap=row.stats!=null && row.stats.ContainsKey("ap_base")?row.stats["ap_base"]:10,
                cap=row.stats!=null && row.stats.ContainsKey("ap_max")?row.stats["ap_max"]:18,tactical=1000,recovery=100,exe=10000,gain=100,drain=100};
            int i=0;
            foreach(var value in new[]{g.start,g.early,g.middle,g.late})growthFields[i++].Text=value.ToString();
            i=0;
            foreach(var value in new[]{p.ap,p.cap,p.tactical,p.recovery,p.exe,p.gain,p.drain})gaugeFields[i++].Text=value.ToString();
            ShowGrowth();
        }
        int Number(TextBox field,int low,int high){
            int x;
            if(!Int32.TryParse(field.Text,out x) || x<low || x>high)
                throw new FormatException(((Label)((Panel)field.Parent).Children[0]).Content+" · "+low+"–"+high);
            return x;
        }
        Growth ReadGrowth(){
            var f=growthFields;
            if(E<CheckBox>("GrowthOn").IsChecked!=true)return null;
            return new Growth{start=Number(f[0],1,99),early=Number(f[1],1,1000),middle=Number(f[2],1,1000),late=Number(f[3],1,1000)};
        }
        Gauges ReadGauges(){
            if(E<CheckBox>("GaugeOn").IsChecked!=true)return null;
            var f=gaugeFields;
            int ap=Number(f[0],1,999);
            return new Gauges{ap=ap,cap=Number(f[1],ap,999),tactical=Number(f[2],1,100000),recovery=Number(f[3],1,10000),
                exe=Number(f[4],100,1000000),gain=Number(f[5],1,1000),drain=Number(f[6],1,1000)};
        }
        void ShowGrowth(){
            if(growthFields==null || HeroBase.SelectedIndex<0)return;
            var hint=Label("GrowthSample");
            try{
                var g=ReadGrowth();
                hint.Text=D("Стартовый уровень для нового героя. Бонус к опыту действует и в текущем сохранении. Диапазон 1–1000%.","Start level for new heroes. XP rates also apply to existing saves. Range 1–1000%.");
                long[] levels;
                if(progressData!=null && progressData.levels!=null){
                    levels=progressData.levels.Select(row=>row[0]).ToArray();
                    if(g==null)g=new Growth{start=progressData.level,early=100,middle=100,late=100};
                }else if(!xpCurves.TryGetValue(prototypes[HeroBase.SelectedIndex].id.ToString(),out levels))return;
                if(g==null || g.start==99 || levels.Length!=99)return;
                int rate=g.start<30?g.early:g.start<60?g.middle:g.late;
                hint.Text+="\n"+g.start+" → "+(g.start+1)+"   ·   "+(levels[g.start]-levels[g.start-1])+" XP   ·   100 XP → "+rate+" XP";
            }catch(FormatException ex){hint.Text=ex.Message;}
        }
    }
}

using System;
using System.Collections.Generic;
using System.Linq;
using System.Windows;
using System.Windows.Controls;

namespace Svs.ModManager {
    public sealed class Difficulty {
        public int hp=100,attack=100,defense=100,level,perLevel;
        internal int Stat(EncounterEnemy e,string key){
            var rate=key=="hp"?hp:key=="vit" || key=="men"?defense:attack;
            long scale=level==0?100:Math.Max(1L,100L+(level-(long)e.level)*perLevel);
            int raw=e.stats[key];
            return checked((int)Math.Max(raw==0?0L:1L,(raw*scale*rate+5000)/10000));
        }
    }
    public sealed class Economy {
        public int exp=100,money=100,discCoins=100;
    }
    internal sealed partial class GameEditor {
        TextBox[] economyBoxes;
        void SetupEconomy(){
            economyBoxes=BalanceInputs("EconomyValues",3,delegate{FieldsChanged();});
            Element<Button>("EconomyReset").Click+=delegate{project.economy=null;OpenEconomy();FieldsChanged();};
        }
        void EconomyLabels(){
            bool en=EditorText.English;
            Element<Expander>("EconomyPanel").Header=en?"Encounter rewards · 0–1000%":"Награды за встречу · 0–1000%";
            BalanceLabels(economyBoxes,en?new[]{"EXP %","Credits %","Coins %"}:new[]{"Опыт %","Кредиты %","Монеты %"});
            Element<Button>("EconomyReset").Content=en?"Reset to 100%":"Вернуть 100%";
        }
        void OpenEconomy(){
            var rule=project==null?null:project.economy;
            Element<Expander>("EconomyPanel").IsExpanded=rule!=null;
            rule=rule??new Economy();
            balancing=true;
            try{
                int i=0;
                foreach(int value in new[]{rule.exp,rule.money,rule.discCoins})economyBoxes[i++].Text=value.ToString();
            }finally{balancing=false;}
        }
        bool ReadEconomy(EncounterEnemy edit){
            var preview=Element<TextBlock>("EconomyPreview");
            var rates=new int[3];var sums=new int[3];
            var items=new List<int>();
            bool en=EditorText.English;
            try{
                for(int i=0;i<3;i++)
                    if(!Int32.TryParse(economyBoxes[i].Text,out rates[i]) || rates[i]<0 || rates[i]>1000)throw new FormatException();
                foreach(var e in project.enemies.Select((m,i)=>i==memberIndex?edit:m)){
                    for(int i=0;i<3;i++)
                        sums[i]=checked(sums[i]+(int)((e.reward[RewardKeys[i]]*(long)rates[i]+50)/100));
                    if(e.reward["item"]!=0)items.Add(e.reward["item"]);
                }
                preview.Text=String.Format(en?"Total · {0} EXP · {1} credits · {2} disc coins":"Итого · {0} опыта · {1} кредитов · {2} диск. монет",sums[0],sums[1],sums[2])+
                    (items.Count==0?"":"\n"+String.Join(", ",items.GroupBy(id=>id).Select(g=>"#"+g.Key+" × "+g.Count())));
                project.economy=rates.All(v=>v==100)?null:new Economy{exp=rates[0],money=rates[1],discCoins=rates[2]};
                preview.Foreground=window.FindResource("Ink") as System.Windows.Media.Brush;
                return true;
            }catch(Exception e){
                if(!(e is OverflowException) && !(e is FormatException))throw;
                preview.Foreground=window.FindResource("ErrorInk") as System.Windows.Media.Brush;
                preview.Text=en?"Check rates and reward totals.":"Проверьте проценты и сумму наград.";
                return false;
            }
        }
        TextBox[] difficultyBoxes;
        bool balancing;
        TextBox[] BalanceInputs(string panel,int n,Action change){
            var fields=Element<Panel>(panel);
            var boxes=new TextBox[n];
            for(int i=0;i<n;i++){
                var cell=new StackPanel{Margin=new Thickness(0,0,6,3)};
                var input=boxes[i]=new TextBox{MaxLength=4};
                input.TextChanged+=delegate{if(!balancing && !filling)change();};
                cell.Children.Add(new Label{Target=input,Padding=new Thickness(0,3,0,3)});
                cell.Children.Add(input);fields.Children.Add(cell);
            }
            return boxes;
        }
        void BalanceLabels(TextBox[] boxes,string[] labels){
            for(int i=0;i<boxes.Length;i++)((Label)((Panel)boxes[i].Parent).Children[0]).Content=labels[i];
        }
        void SetupDifficulty(){
            var preset=Element<ComboBox>("DifficultyPreset");
            difficultyBoxes=BalanceInputs("DifficultyValues",5,delegate{
                balancing=true;try{preset.SelectedIndex=4;}finally{balancing=false;}
                FieldsChanged();
            });
            preset.SelectionChanged+=delegate{
                if(filling || balancing || preset.SelectedIndex<0)return;
                int index=preset.SelectedIndex;
                if(index!=4)WriteDifficulty(index==0?null:index==1?new Difficulty{hp=70,attack=75,defense=85}:index==2?new Difficulty():new Difficulty{hp=150,attack=125,defense=115},index);
                else Element<Panel>("DifficultyValues").IsEnabled=true;
                FieldsChanged();
            };
        }
        void DifficultyLabels(){
            bool en=EditorText.English;
            Element<Expander>("DifficultyPanel").Header=en?"Encounter difficulty":"Сложность встречи";
            Element<TextBlock>("DifficultyHint").Text=en?"Each enemy · 1–500%. Level 0 keeps the original. Growth 0–25% per level relative to base stats.":"Все противники · 1–500%. Уровень 0 оставляет исходный. Рост 0–25% за уровень от базовых значений.";
            BalanceLabels(difficultyBoxes,en?new[]{"HP %","Attack %","Defense %","Level · 0–99","Growth %"}:new[]{"HP %","Атака %","Защита %","Уровень · 0–99","Рост %"});
            var p=Element<ComboBox>("DifficultyPreset");
            int old=p.SelectedIndex;
            balancing=true;
            try{
                p.ItemsSource=en?new[]{"Off","Easy","Normal","Hard","Custom"}:new[]{"Без изменений","Легко","Обычно","Сложно","Своя настройка"};
                p.SelectedIndex=Math.Max(0,old);
            }finally{balancing=false;}
        }
        void OpenDifficulty(){
            var d=project==null?null:project.difficulty;
            WriteDifficulty(d,d==null?0:4);
            Element<Expander>("DifficultyPanel").IsExpanded=d!=null;
        }
        void WriteDifficulty(Difficulty d,int index){
            balancing=true;
            try{
                Element<ComboBox>("DifficultyPreset").SelectedIndex=index;
                Element<Panel>("DifficultyValues").IsEnabled=index!=0;
                d=d??new Difficulty();
                int i=0;
                foreach(var value in new[]{d.hp,d.attack,d.defense,d.level,d.perLevel})difficultyBoxes[i++].Text=value.ToString();
            }finally{balancing=false;}
        }
        bool ReadDifficulty(EncounterEnemy edit){
            var preview=Element<TextBlock>("DifficultyPreview");
            if(Element<ComboBox>("DifficultyPreset").SelectedIndex<=0){
                project.difficulty=null;preview.Text="";return true;
            }
            var v=new int[5];
            var d=new Difficulty();
            try{
                for(int i=0;i<5;i++){
                    if(!Int32.TryParse(difficultyBoxes[i].Text,out v[i]) || v[i]<(i<3?1:0) || v[i]>(i<3?500:i==3?99:25))throw new FormatException();
                }
                d.hp=v[0];d.attack=v[1];d.defense=v[2];d.level=v[3];d.perLevel=v[4];
                preview.Text=String.Join("\n",project.enemies.Select((m,i)=>{
                    var row=i==memberIndex?edit:m;
                    return "#"+row.id+"   ·   "+(EditorText.English?"Lv. ":"Ур. ")+(d.level>0?d.level:row.level)+"   "+
                        String.Join("  ",new[]{"hp","str","vit","int","men"}.Select(k=>k.ToUpperInvariant()+" "+d.Stat(row,k)));
                }));
                project.difficulty=d;
                preview.Foreground=window.FindResource("Ink") as System.Windows.Media.Brush;
                return true;
            }catch(Exception e){
                if(!(e is OverflowException) && !(e is FormatException))throw;
                preview.Foreground=window.FindResource("ErrorInk") as System.Windows.Media.Brush;
                preview.Text=EditorText.English?"Check difficulty ranges and stat limits.":"Проверьте диапазоны сложности и пределы характеристик.";
                return false;
            }
        }
    }
}

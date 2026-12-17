#pragma warning disable 0649
using System;
using System.Linq;
using System.Windows;
using System.Windows.Controls;
using System.Windows.Controls.Primitives;
namespace Svs.ModManager {
    internal sealed partial class PlayableWizard {
        public class Move {
            public int owner,id,kind,cost,level;
            public bool start;
            public string name;
            public string label;
            public override string ToString(){return label;}
        }
        public class Combat {public int[] correction;public int[][] lines;}
        public class Tactics {public int id,search,heal,skill;}
        TextBox[] ai=new TextBox[3];
        ComboBox tacticsMenu;
        void SetupTactics(){
            E<Expander>("TacticsBox").Header=D("Тактика союзника · ИИ","Ally tactics · AI");
            tacticsMenu=E<ComboBox>("TacticsType");
            tacticsMenu.ItemsSource=new[]{D("По настройкам игры","Use game settings"),D("Баланс","Balanced"),D("Атака","Offensive"),D("Защита","Defensive"),D("Поддержка","Support")};
            Label("TacticsHint").Text=D("Тактика применяется к этому герою при входе на карту. Интервал поиска от 1 до 3600 игровых тактов. Лечение и спецнавыки от 0 до 100%.","Applies to this hero on map entry. Search interval from 1 to 3600 ticks. Heal and tactical skills from 0 to 100%.");
            var fields=E<UniformGrid>("TacticsValues");
            var titles=new[]{D("Поиск","Search"),D("Лечение %","Heal %"),D("Навыки %","Skills %")};
            for(int i=0;i<3;i++){
                var group=new StackPanel{Margin=new Thickness(0,0,5,0)};
                group.Children.Add(new TextBlock{Text=titles[i]});
                ai[i]=new TextBox{MaxLength=4,Padding=new Thickness(4)};
                group.Children.Add(ai[i]);fields.Children.Add(group);
            }
            tacticsMenu.SelectionChanged+=delegate{
                int id=tacticsMenu.SelectedIndex;
                fields.IsEnabled=id>0;
                var defaults=new[]{new[]{180,25,30},new[]{120,10,50},new[]{240,50,10},new[]{180,35,80}};
                for(int i=0;i<3;i++)ai[i].Text=id<=0?"":defaults[id-1][i].ToString();
            };
        }
        void OpenTactics(Tactics p){
            tacticsMenu.SelectedIndex=p==null?0:p.id;
            if(p!=null){ai[0].Text=p.search.ToString();ai[1].Text=p.heal.ToString();ai[2].Text=p.skill.ToString();}
        }
        Tactics ReadTactics(){
            if(tacticsMenu.SelectedIndex<=0)return null;
            var t=new Tactics{id=tacticsMenu.SelectedIndex};
            if(!Int32.TryParse(ai[0].Text,out t.search) || !Int32.TryParse(ai[1].Text,out t.heal) || !Int32.TryParse(ai[2].Text,out t.skill) ||
                t.search<1 || t.search>3600 || t.heal<0 || t.heal>100 || t.skill<0 || t.skill>100)
                throw new FormatException(Label("TacticsHint").Text);
            return t;
        }
        Move[] attacks;
        ComboBox[] chain=new ComboBox[8];
        TextBox[] style=new TextBox[3];
        TextBlock[] totals=new TextBlock[2];
        void SetupCombat(Listing records){
            attacks=records.attacks??new Move[0];
            E<Expander>("CombatBox").Header=D("Боевой стиль и комбинации","Fighting style and combos");
            E<CheckBox>("CombatEnabled").Content=D("Назначать при входе на карту","Apply on map entry");
            Label("CombatHint").Text=D("Выберите по одному стартовому удару и до трёх продолжений без повторов. Обе цепочки применятся после изучения всех выбранных атак. Коэффициенты от 1 до 500%.","Choose an opener and up to three follow-ups per line without duplicates. Both lines apply once all selected moves are learned. Multipliers from 1 to 500%.");
            var titles=new[]{D("Быстрые","Rush"),D("Силовые","Power"),D("Пробитие","Break")};
            for(int i=0;i<3;i++){
                var group=new StackPanel{Margin=new Thickness(0,0,5,0)};
                group.Children.Add(new TextBlock{Text=titles[i]+" %"});
                style[i]=new TextBox{MaxLength=3,Padding=new Thickness(4)};
                group.Children.Add(style[i]);
                E<UniformGrid>("Corrections").Children.Add(group);
            }
            var host=E<StackPanel>("CombatFields");
            for(int j=0;j<2;j++){
                totals[j]=new TextBlock{Margin=new Thickness(0,8,0,3),FontWeight=FontWeights.SemiBold};
                host.Children.Add(totals[j]);
                for(int i=j*4;i<j*4+4;i++){
                    var row=new DockPanel{Margin=new Thickness(0,2,0,2)};
                    row.Children.Add(new TextBlock{Text=(i%4+1).ToString(),Width=20,VerticalAlignment=VerticalAlignment.Center});
                    chain[i]=new ComboBox{Height=30};
                    chain[i].SelectionChanged+=delegate{UpdateCost();};
                    row.Children.Add(chain[i]);host.Children.Add(row);
                }
            }
        }
        void UpdateCost(){
            if(chain.Any(x=>x==null))return;
            for(int j=0;j<2;j++){
                var line=chain.Skip(j*4).Take(4).Select(x=>x.SelectedItem as Move).Where(x=>x!=null);
                totals[j].Text=D("Цепочка ","Line ")+(j+1)+"   ·   "+line.Sum(x=>x.cost)+" AP   ·   "+D("с ур. ","Lv. ")+line.Select(x=>x.level).DefaultIfEmpty(1).Max();
            }
        }
        void OpenCombat(Combat c){
            if(HeroBase.SelectedIndex<0)return;
            var id=prototypes[HeroBase.SelectedIndex].id;
            E<CheckBox>("CombatEnabled").IsChecked=c!=null;
            for(int i=0;i<3;i++)style[i].Text=(c==null?115:c.correction[i]).ToString();
            var moves=attacks.Where(x=>x.owner==id && (progressData==null || progressData.skills.Any(g=>g.target==x.id))).OrderBy(x=>x.id).Select(x=>new Move{owner=x.owner,id=x.id,name=x.name,cost=x.cost,start=x.start,kind=x.kind,level=progressData==null?x.level:progressData.skills.First(g=>g.target==x.id).level}).ToArray();
            foreach(var m in moves){
                int lv=m.level;
                m.label=m.name+"  #"+m.id+"  ·  "+m.cost+" AP  ·  "+D("ур. ","Lv. ")+lv;
            }
            for(int i=0;i<8;i++){
                var options=moves.Where(m=>m.start==(i%4==0)).OrderBy(m=>m.level).ToArray();
                if(i%4!=0)options=new[]{new Move{label="—"}}.Concat(options).ToArray();
                chain[i].ItemsSource=options;
                if(c!=null){
                    int key=c.lines[i/4].ElementAtOrDefault(i%4);
                    chain[i].SelectedIndex=Array.FindIndex(options,m=>m.id==key);
                }else chain[i].SelectedIndex=i==4?1:0;
            }
            UpdateCost();
        }
        Combat ReadCombat(){
            if(E<CheckBox>("CombatEnabled").IsChecked!=true)return null;
            var c=new Combat{correction=new int[3],lines=new int[2][]};
            for(int i=0;i<3;i++)if(!Int32.TryParse(style[i].Text,out c.correction[i]) || c.correction[i]<1 || c.correction[i]>500)
                throw new FormatException(D("Коэффициент от 1 до 500%.","Multiplier from 1 to 500%."));
            for(int j=0;j<2;j++){
                var keys=chain.Skip(4*j).Take(4).Select(x=>x.SelectedItem as Move).ToArray();
                if(keys.Any(x=>x==null) || keys.SkipWhile(x=>x.id!=0).Any(x=>x.id!=0))
                    throw new FormatException(D("Заполните цепочку без пропусков.","Fill the combo without gaps."));
                c.lines[j]=keys.Where(x=>x.id!=0).Select(x=>x.id).ToArray();
            }
            return c;
        }
    }
}

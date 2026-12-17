using System;
using System.Collections.Generic;
using System.Linq;
using System.Windows;
using System.Windows.Controls;
using System.Windows.Controls.Primitives;

namespace Svs.ModManager {
    internal sealed partial class GameEditor {
        sealed class EffectRow {
            internal ComboBox type=new ComboBox{Height=30};
            internal TextBox title=new TextBox{MaxLength=40};
            internal TextBox[] values;
            internal Label[] labels;
            internal void Language(){
                bool en=EditorText.English;
                int index=type.SelectedIndex;
                var names=en?"Regeneration|Vigor|Haste|STR ↑|VIT ↑|INT ↑|MEN ↑|Evasion ↑|Accuracy ↑|Critical ↑|Poison|Weakness|Slow|STR ↓|VIT ↓|INT ↓|MEN ↓|Evasion ↓|Accuracy ↓|Critical ↓":
                  "Исцеление|Бодрость|Проворство|СИЛ ↑|ВЫН ↑|ИНТ ↑|ДУХ ↑|Уклонение ↑|Точность ↑|Шанс крита ↑|Яд|Ослабление|Замедление|СИЛ ↓|ВЫН ↓|ИНТ ↓|ДУХ ↓|Уклонение ↓|Точность ↓|Шанс крита ↓";
                type.ItemsSource=names.Split('|').Select((n,i)=>n+"  #"+(i+1)).ToArray();
                type.SelectedIndex=index;
                var headers=en?new[]{"HP ≤ %","Power","Frames","Interval"}:new[]{"HP ≤ %","Сила","Кадры","Интервал"};
                for(int i=0;i<4;i++)labels[i].Content=headers[i];
            }
        }
        readonly List<EffectRow> effectInputs=new List<EffectRow>();
        private void StatusLabels(){
            bool en=EditorText.English;
            Element<Expander>("StatusPanel").Header=en?"Status effects":"Статусные эффекты";
            Element<Button>("NewStatus").Content=en?"+ New effect":"+ Новый эффект";
            Element<TextBlock>("StatusHint").Text=en?"Once per battle as HP falls to the threshold. Give each effect a project name. Power 1–100, time 1–36000 frames. Opposite effects share a slot.":
              "Каждый эффект срабатывает один раз за бой при достижении порога HP. Укажите имя для проекта, силу 1–100 и время 1–36 000 кадров. Противоположные эффекты занимают один слот.";
            bool prev=filling;filling=true;
            try{foreach(var row in effectInputs)row.Language();}finally{filling=prev;}
        }
        private void SetupStatuses(){
            Element<Button>("NewStatus").Click+=delegate{
                int k=Enumerable.Range(0,10).FirstOrDefault(i=>!effectInputs.Any(r=>r.type.SelectedIndex%10==i));
                AddStatus(new EncounterEffect{name=(EditorText.English?"Effect ":"Эффект ")+(k+1),template=k+1,hp=100,power=k==0?2:20,time=900,interval=k==0?120:0});
                FieldsChanged();
            };
        }
        private void OpenStatuses(EncounterEffect[] data){
            effectInputs.Clear();Element<Panel>("StatusRows").Children.Clear();
            Element<Button>("NewStatus").IsEnabled=true;
            if(data!=null)foreach(var e in data)AddStatus(e);
            Element<Expander>("StatusPanel").IsExpanded=effectInputs.Count>0;
        }
        private void AddStatus(EncounterEffect e){
            var row=new EffectRow();
            var host=Element<Panel>("StatusRows");
            var inner=new StackPanel{Margin=new Thickness(0,5,0,9)};
            var top=new DockPanel();
            var remove=new Button{Content="×",Margin=new Thickness(5,0,0,0),Width=32};
            DockPanel.SetDock(remove,Dock.Right);top.Children.Add(remove);
            row.title.Text=e.name;
            top.Children.Add(row.title);inner.Children.Add(top);
            inner.Children.Add(row.type);
            var grid=new UniformGrid{Columns=4};
            row.values=new[]{e.hp,e.power,e.time,e.interval}.Select(x=>new TextBox{Text=x.ToString(),MaxLength=5}).ToArray();
            row.labels=row.values.Select(v=>new Label{Target=v,Padding=new Thickness(0,3,0,3)}).ToArray();
            for(int i=0;i<4;i++){
                var cell=new StackPanel{Margin=new Thickness(0,0,3,0)};
                cell.Children.Add(row.labels[i]);cell.Children.Add(row.values[i]);grid.Children.Add(cell);
                row.values[i].TextChanged+=delegate{FieldsChanged();};
            }
            row.Language();row.type.SelectedIndex=e.template-1;
            row.values[3].IsEnabled=(e.template-1)%10==0;
            row.title.TextChanged+=delegate{FieldsChanged();};
            row.type.SelectionChanged+=delegate{
                if(filling || row.type.SelectedIndex<0)return;
                bool periodic=row.type.SelectedIndex%10==0;
                row.values[3].IsEnabled=periodic;
                row.values[3].Text=periodic?"120":"0";
                FieldsChanged();
            };
            inner.Children.Add(grid);host.Children.Add(inner);effectInputs.Add(row);
            Element<Button>("NewStatus").IsEnabled=effectInputs.Count<10;
            remove.Click+=delegate{host.Children.Remove(inner);effectInputs.Remove(row);Element<Button>("NewStatus").IsEnabled=true;FieldsChanged();};
        }
        private string ReadStatuses(EncounterEnemy target){
            var rows=new List<EncounterEffect>();
            foreach(var input in effectInputs){
                var r=new EncounterEffect{name=input.title.Text.Trim(),template=input.type.SelectedIndex+1};
                var v=input.values;
                if(r.name.Length==0 || r.name.Any(ch=>Char.IsControl(ch) || "|<>".Contains(ch)) || r.template<1 ||
                   rows.Any(x=>x.template%10==r.template%10) || !Int32.TryParse(v[0].Text,out r.hp) || r.hp<1 || r.hp>100 ||
                   !Int32.TryParse(v[1].Text,out r.power) || r.power<1 || r.power>100 ||
                   !Int32.TryParse(v[2].Text,out r.time) || r.time<1 || r.time>36000 ||
                   !Int32.TryParse(v[3].Text,out r.interval) || (r.template%10==1?(r.interval<1 || r.interval>r.time):r.interval!=0))
                    return EditorText.English?"Check the effect name, parameters and duplicates.":"Проверьте имя и параметры эффекта, исключите совпадения видов.";
                rows.Add(r);
            }
            target.effects=rows.Count==0?null:rows.ToArray();
            return null;
        }
    }
}

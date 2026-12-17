using System;
using System.Collections.Generic;
using System.Linq;
using System.Windows;
using System.Windows.Controls;
using System.Windows.Controls.Primitives;
using Planeptune.Rules;

namespace Svs.ModManager {
    internal sealed partial class GameEditor {
        sealed class MechanicRow {
            internal ComboBox source=new ComboBox(),signal=new ComboBox(),action=new ComboBox();
            internal TextBox[] fields;
            internal Label[] labels;
            internal StackPanel panel=new StackPanel{Margin=new Thickness(0,4,0,10)};
            internal void Language(int i){
                bool en=EditorText.English;
                int a=source.SelectedIndex,b=signal.SelectedIndex,c=action.SelectedIndex;
                source.ItemsSource=Enumerable.Range(0,i+1).Select(n=>n==0?(en?"Battle start":"Начало боя"):(en?"After #":"После №")+n).ToArray();
                signal.ItemsSource=en?new[]{"Timer","HP loss","HP gain"}:new[]{"Таймер","Потеря HP","Прирост HP"};
                action.ItemsSource=en?new[]{"Recover %","Drain %","Set HP to %"}:new[]{"Вернуть %","Отнять %","Задать HP %"};
                source.SelectedIndex=a;signal.SelectedIndex=b;action.SelectedIndex=c;
                var titles=en?new[]{"HP ≤ %","Value %","Delay, s","Uses"}:new[]{"HP ≤ %","Доля %","Пауза, с","Раз"};
                for(int j=0;j<4;j++)labels[j].Content=titles[j];
            }
            internal BattleRule Read(int i){
                var r=new BattleRule{after=source.SelectedIndex,signal=signal.SelectedIndex,action=action.SelectedIndex};
                if(!Int32.TryParse(fields[0].Text,out r.hp)||!Int32.TryParse(fields[1].Text,out r.amount)||
                   !Int32.TryParse(fields[2].Text,out r.seconds)||!Int32.TryParse(fields[3].Text,out r.limit)||!r.Valid(i))return null;
                return r;
            }
        }
        readonly List<MechanicRow> mechanics=new List<MechanicRow>();
        void SetupMechanics(){
            Element<Button>("RuleGraphButton").Click+=delegate{
                var copy=new EncounterEnemy();
                string error=ReadMechanics(copy);
                if(error!=null){MessageBox.Show(window,error);return;}
                var graph=new RuleGraph(copy.rules){Owner=window};
                if(graph.ShowDialog()!=true)return;
                if(graph.ToLua){
                    int target;
                    if(!Int32.TryParse(id.Text,out target) || target<=0){MessageBox.Show(window,EditorText.English?"Check the enemy ID.":"Проверьте ID противника.");return;}
                    scripts.BindGraph(target,RuleGraph.Lua(target,graph.Output));
                    return;
                }
                ShowMechanics(graph.Output);
                FieldsChanged();
            };
            Element<Button>("AddRule").Click+=delegate{AddRule(new BattleRule());FieldsChanged();};
        }
        void MechanicLabels(){
            bool en=EditorText.English;
            Element<Expander>("MechanicPanel").Header=en?"Custom mechanics":"Свои механики";
            Element<Button>("RuleGraphButton").Content=en?"Logic graph…":"Схема логики…";
            Element<Button>("AddRule").Content=en?"+ Rule":"+ Правило";
            Element<TextBlock>("RuleHint").Text=en?
                "At HP ≤ threshold, apply a share of max HP. Delay 1–600 s between uses, 1–99 uses. A timer waits before the first use.":
                "При HP не выше порога меняется доля от максимума HP. Пауза 1–600 с между срабатываниями, всего 1–99 раз. Таймер ждёт и перед первым запуском.";
            bool prev=filling;filling=true;
            try{for(int i=0;i<mechanics.Count;i++)mechanics[i].Language(i);}finally{filling=prev;}
        }
        void ShowMechanics(BattleRule[] rules){
            mechanics.Clear();Element<Panel>("RuleList").Children.Clear();
            if(rules!=null)foreach(var rule in rules)AddRule(rule);
            Element<Button>("AddRule").IsEnabled=mechanics.Count<12;
            Element<Expander>("MechanicPanel").IsExpanded=mechanics.Count>0;
        }
        void AddRule(BattleRule r){
            var row=new MechanicRow();
            var remove=new Button{Content="×",Width=32};
            var top=new DockPanel();
            int i=mechanics.Count;
            DockPanel.SetDock(remove,Dock.Right);
            top.Children.Add(remove);
            top.Children.Add(new TextBlock{Text="#"+(i+1),VerticalAlignment=VerticalAlignment.Center,Width=32});
            top.Children.Add(row.source);
            row.panel.Children.Add(top);
            var pair=new UniformGrid{Columns=2};
            pair.Children.Add(row.signal);pair.Children.Add(row.action);row.panel.Children.Add(pair);
            var grid=new UniformGrid{Columns=4};
            row.fields=new[]{r.hp,r.amount,r.seconds,r.limit}.Select(n=>new TextBox{Text=n.ToString(),MaxLength=3}).ToArray();
            row.labels=row.fields.Select(box=>new Label{Target=box,Padding=new Thickness(0,3,0,3)}).ToArray();
            for(int j=0;j<4;j++){
                var cell=new StackPanel{Margin=new Thickness(0,0,4,0)};
                cell.Children.Add(row.labels[j]);cell.Children.Add(row.fields[j]);grid.Children.Add(cell);
                row.fields[j].TextChanged+=delegate{FieldsChanged();};
            }
            row.panel.Children.Add(grid);row.Language(i);
            row.source.SelectedIndex=r.after;row.signal.SelectedIndex=r.signal;row.action.SelectedIndex=r.action;
            foreach(var combo in new[]{row.source,row.signal,row.action})combo.SelectionChanged+=delegate{FieldsChanged();};
            mechanics.Add(row);Element<Panel>("RuleList").Children.Add(row.panel);
            Element<Button>("AddRule").IsEnabled=mechanics.Count<12;
            remove.Click+=delegate{
                int k=mechanics.IndexOf(row);
                bool prev=filling;filling=true;
                try{
                    mechanics.RemoveAt(k);Element<Panel>("RuleList").Children.Remove(row.panel);
                    for(int j=k;j<mechanics.Count;j++){
                        var m=mechanics[j];int n=m.source.SelectedIndex;
                        ((TextBlock)((Panel)m.panel.Children[0]).Children[1]).Text="#"+(j+1);
                        m.Language(j);m.source.SelectedIndex=n==k+1?0:n>k+1?n-1:n;
                    }
                    Element<Button>("AddRule").IsEnabled=true;
                }finally{filling=prev;}
                FieldsChanged();
            };
        }
        string ReadMechanics(EncounterEnemy target){
            var rows=mechanics.Select((m,i)=>m.Read(i)).ToArray();
            if(rows.Any(r=>r==null)||rows.Length>12)return EditorText.English?"Check rule inputs, percentages (1–100), delays and use limits.":"Проверьте входы правил, проценты (1–100), паузы и число срабатываний.";
            target.rules=rows.Length==0?null:rows;return null;
        }
    }
}

using System;
using System.Linq;
using System.Reflection;
using System.Windows;
using System.Windows.Controls;
using System.Windows.Markup;

namespace Svs.ModManager
{
    internal sealed partial class GameEditor
    {
        private static string StoryModeLabel(string state)
        {
            return EditorText.T(state=="completed" ? "После завершения события" : "До завершения события");
        }

        private void ShowSpawnCondition()
        {
            var area=project==null ? null : location.custom;
            Element<FrameworkElement>("SpawnConditionPanel").Visibility=Shown(area!=null);
            string hint=area!=null && area.condition!=null ? "Text.ConditionTestHint" : "Text.PlacementDescription";
            Element<TextBlock>("PlacementHelp").SetResourceReference(TextBlock.TextProperty,hint);
            test.SetResourceReference(FrameworkElement.ToolTipProperty,hint);
            if (area==null) return;
            var rule=area.condition;
            Element<TextBlock>("ConditionSummary").Text=rule==null ? EditorText.T("Всегда") :
                StoryModeLabel(rule.state)+" · "+catalog.scenario.storyEvents.First(e=>e.questId==rule.questId).Label;
        }

        private void EditSpawnCondition()
        {
            if (busy || project==null || project.custom==null) return;
            Window dialog;
            using (var stream=Assembly.GetExecutingAssembly().GetManifestResourceStream("ConditionWindow.xaml"))
                dialog=(Window)XamlReader.Load(stream);
            dialog.Owner=window;
            dialog.Resources.MergedDictionaries.Add(window.Resources);
            EditorText.Apply(dialog);
            var mode=(ComboBox)dialog.FindName("StoryMode");
            var query=(TextBox)dialog.FindName("StoryQuery");
            var results=(ListBox)dialog.FindName("StoryResults");
            var apply=(Button)dialog.FindName("ApplyCondition");
            var rule=project.custom.condition;
            var events=catalog.scenario.storyEvents;
            Func<string> state=()=> (string)((ComboBoxItem)mode.SelectedItem).Tag;
            mode.SelectedIndex=rule==null ? 0 : rule.state=="completed" ? 1 : 2;
            Action filter=delegate {
                var previous=results.SelectedItem as StoryEvent;
                var words=query.Text.Trim().Replace('ё','е').Replace('Ё','Е').Split(new[]{' ','\t'},StringSplitOptions.RemoveEmptyEntries);
                var matches=events.Where(e=>{
                    string label=("#"+e.questId+" "+e.name+" "+e.en+" #"+e.sceneId).Replace('ё','е').Replace('Ё','Е');
                    return words.All(s=>label.IndexOf(s,StringComparison.OrdinalIgnoreCase)>=0);
                }).ToList();
                results.ItemsSource=matches;
                results.SelectedItem=matches.Contains(previous) ? previous :
                    matches.FirstOrDefault(e=>rule!=null && e.questId==rule.questId) ?? (matches.Count==1 ? matches[0] : null);
                if (results.SelectedItem!=null) results.ScrollIntoView(results.SelectedItem);
                ((FrameworkElement)dialog.FindName("StoryEmpty")).Visibility=Shown(matches.Count==0);
                apply.IsEnabled=state()=="always" || results.SelectedItem!=null;
            };
            Action refresh=delegate {
                bool needsEvent=state()!="always";
                dialog.MinHeight=needsEvent ? 335 : 200;
                dialog.Height=needsEvent ? 465 : 210;
                ((FrameworkElement)dialog.FindName("StoryFields")).Visibility=Shown(needsEvent);
                ((FrameworkElement)dialog.FindName("AlwaysHint")).Visibility=Shown(!needsEvent);
                filter();
            };
            mode.SelectionChanged+=delegate {refresh();};
            query.TextChanged+=delegate {filter();};
            results.SelectionChanged+=delegate {apply.IsEnabled=state()=="always" || results.SelectedItem!=null;};
            apply.Click+=delegate {dialog.DialogResult=true;};
            refresh();
            if (dialog.ShowDialog()!=true) return;
            var selected=results.SelectedItem as StoryEvent;
            if (rule==null ? state()=="always" : state()==rule.state && selected!=null && selected.questId==rule.questId) return;
            project.custom.condition=state()=="always" ? null : new StoryCondition {state=state(),questId=selected.questId};
            ShowSpawnCondition(); ClearEvidence(); ValidateFields();
        }
    }
}

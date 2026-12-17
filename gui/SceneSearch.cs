using System;
using System.Linq;
using System.Text;
using System.Windows;
using System.Windows.Controls;
using System.Windows.Input;

namespace Svs.ModManager
{
    internal sealed partial class ScenePlacement
    {
        private static string SearchText(string value)
        {
            return (value??"").Normalize(NormalizationForm.FormKC).ToLowerInvariant().Replace('ё','е');
        }

        private void InitializeMapFinder(EncounterLocation[] maps,ComboBox picker)
        {
            var open=Element<Button>("FindSceneMap");
            var query=Element<TextBox>("MapFinderQuery");
            var results=Element<ListBox>("MapFinderResults");
            var use=Element<Button>("UseFoundMap");
            Action filter=delegate {
                string text=SearchText(query.Text).Trim();
                Element<TextBlock>("MapFinderHint").Visibility=query.Text.Length==0?Visibility.Visible:Visibility.Collapsed;
                var words=text.Split(new[]{' ','\t'},StringSplitOptions.RemoveEmptyEntries);
                var matches=maps.Where(m=>{
                    string label=SearchText(m.name+" "+m.en+" #"+m.map);
                    return words.All(label.Contains);
                }).ToList();
                results.ItemsSource=matches;
                results.SelectedItem=matches.Contains(PickedMap)?PickedMap:matches.FirstOrDefault();
                use.IsEnabled=matches.Count!=0;
                Element<FrameworkElement>("MapFinderEmpty").Visibility=matches.Count==0?Visibility.Visible:Visibility.Collapsed;
            };
            Action choose=delegate {
                var map=results.SelectedItem as EncounterLocation;
                if (map==null) return;
                CloseMapFinder();
                picker.SelectedItem=map;
            };
            query.TextChanged+=delegate {filter();};
            open.Visibility=Visibility.Visible;
            open.Click+=delegate {
                if (CloseMapFinder()) return;
                Element<FrameworkElement>("MapFinder").Visibility=Visibility.Visible;
                query.Clear(); filter(); query.Focus();
            };
            use.Click+=delegate {choose();};
            results.MouseDoubleClick+=delegate {choose();};
            results.PreviewKeyDown+=delegate(object s,KeyEventArgs e) {if(e.Key==Key.Enter){choose();e.Handled=true;}};
            query.PreviewKeyDown+=delegate(object s,KeyEventArgs e) {
                if (e.Key==Key.Enter) {choose(); e.Handled=true;}
                else if ((e.Key==Key.Up || e.Key==Key.Down) && results.Items.Count>0) {
                    results.SelectedIndex=Math.Max(0,Math.Min(results.Items.Count-1,results.SelectedIndex+(e.Key==Key.Down?1:-1)));
                    results.ScrollIntoView(results.SelectedItem); e.Handled=true;
                }
            };
        }

        private bool CloseMapFinder()
        {
            var panel=Element<FrameworkElement>("MapFinder");
            if (panel.Visibility!=Visibility.Visible) return false;
            panel.Visibility=Visibility.Collapsed; Element<Button>("FindSceneMap").Focus(); return true;
        }

        private void InitializeObjectSearch()
        {
            var query=Element<TextBox>("SceneObjectSearch");
            var tree=Element<TreeView>("SceneObjectTree");
            var panel=Element<Border>("SceneObjectPanel");
            Element<Button>("FindSceneObject").Click+=delegate {FindNextObject();};
            query.PreviewKeyDown+=delegate(object sender,KeyEventArgs e) {
                if (e.Key==Key.Enter) {FindNextObject(); e.Handled=true;}
            };
            OnWindowSizeChanged(delegate {panel.Width=window.ActualWidth<730?246:282;});
            panel.SizeChanged+=delegate {Element<ScrollViewer>("SceneDetailsScroll").MaxHeight=Math.Max(82,panel.ActualHeight*.55);};
            tree.SizeChanged+=delegate {FitTreeLabels();};
        }

        private void FitTreeLabels()
        {
            var tree=Element<TreeView>("SceneObjectTree");
            foreach (var item in treeItems.Values) {
                var entry=item.Tag as MapObjectInfo;
                int depth=entry==null?1:entry.parent==null?2:3;
                ((TextBlock)item.Header).MaxWidth=Math.Max(32,tree.ActualWidth-20*depth-19);
            }
        }

        private void FindNextObject()
        {
            var query=Element<TextBox>("SceneObjectSearch");
            string text=query.Text.Trim();
            if (text.Length==0) {query.Focus(); return;}
            var hits=treeItems.Values.Where(i=>i.Tag is MapObjectInfo && Matches((MapObjectInfo)i.Tag,text)).ToList();
            if (hits.Count==0) return;
            int previous=hits.FindIndex(i=>i.Tag==selectedObject);
            var next=hits[(previous+1)%hits.Count];
            Reveal(next); SelectObject((MapObjectInfo)next.Tag,true);
        }
    }
}

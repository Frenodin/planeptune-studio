using System;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using System.Windows;
using System.Windows.Automation;
using System.Windows.Controls;
using System.Windows.Input;

namespace Svs.ModManager
{
    internal sealed partial class ModelPreview
    {
        private sealed class FittedPart
        {
            public string asset { get; set; }
            public string slot { get; set; }
            public string socket { get; set; }
            public string parent { get; set; }
            public string bone { get; set; }
            public int attachment { get; set; }
            public int firstMesh {get;set;}
            public int meshCount {get;set;}
            public double[] mountMatrix {get;set;}
        }

        private sealed class FittedOutfit
        {
            public string body { get; set; }
            public int model { get; set; }
            public string form { get; set; }
            public int weapon { get; set; }
            public int costume { get; set; }
            public int accessory { get; set; }
            public FittedPart[] parts { get; set; }
        }

        private sealed class Wearable
        {
            public int Id;
            public string Title;
            public CatalogRecord Item;
            public string Name {get {return Item==null ? Title : Item.Name;}}
            public string Number {get {return Item==null ? "" : "#"+Id;}}
            public string Label {get {return Item==null ? Title : Item.Name+"  "+Number;}}
            public override string ToString() {return Label;}
            public bool Matches(string query)
            {
                if (query.Length==0) return true;
                int number;
                if (Int32.TryParse(query.TrimStart('#'),out number)) return Item!=null && number==Id;
                return Label.IndexOf(query,StringComparison.OrdinalIgnoreCase)>=0 ||
                    (Item!=null && Item.aliases.Any(alias=>alias.IndexOf(query,StringComparison.OrdinalIgnoreCase)>=0));
            }
        }

        private Border fitPane;
        private TabControl fitSlot;
        private ListBox fitItems;
        private TextBox fitSearch;
        private Dictionary<int,Wearable> wearables;
        private FittedOutfit displayedOutfit;
        private bool fitting, fillingFit, showProcessors=true;
        private int fittedWeapon, fittedCostume, fittedAccessory=-1;

        private bool FittingHdd {get {var form=variants.SelectedItem as GameAsset; return form!=null && form.role=="hdd";}}

        private void InitializeFitting(CatalogRecord[] catalog)
        {
            fitPane=UI<Border>("FitPanel");
            if (catalog==null || record.kind!="hero") return;
            InitializeLooks();
            string heroKey="hero/"+record.id;
            wearables=catalog.Where(r=>r.item!=null && r.prefab!=null &&
                    (r.item.category==1 || r.item.category==3 || r.item.category==4) &&
                    !r.item.related.Any(link=>link.relation=="wearer" && link.target!=heroKey))
                .ToDictionary(r=>r.id,r=>new Wearable{Id=r.id,Item=r});
            fittedWeapon=record.weapon.GetValueOrDefault(); fittedCostume=record.costume.GetValueOrDefault();
            fitSlot=UI<TabControl>("FitSlot"); fitSearch=UI<TextBox>("FitSearch"); fitItems=UI<ListBox>("FitItems");
            var button=UI<Button>("ShowFitting");
            button.Visibility=Visibility.Visible;
            button.Click+=delegate {
                if (fitPane.IsVisible) {SetInspector(null);return;}
                if (materialBusy || (!fitting && !MayLeaveMaterials())) return;
                SetInspector(fitPane);
                if (!fitting) {fitting=true;LoadSelected();} else RefreshFitting(false);
                fitSearch.Focus();
            };
            UI<Button>("FitBack").Click+=delegate {SetInspector(null);};
            fitSlot.SelectionChanged+=delegate(object sender,SelectionChangedEventArgs e) {
                if (e.OriginalSource==fitSlot && !fillingFit) RefreshFitting(true);
            };
            fitSearch.TextChanged+=delegate {if (!fillingFit) RefreshFitting(false);};
            fitItems.SelectionChanged+=delegate {if (!fillingFit) UpdateFitAction();};
            fitItems.SizeChanged+=delegate {
                if (fitItems.IsVisible && fitItems.SelectedItem!=null) fitItems.ScrollIntoView(fitItems.SelectedItem);
            };
            fitItems.MouseDoubleClick+=delegate(object sender, MouseButtonEventArgs e) {
                if (ItemsControl.ContainerFromElement(fitItems,e.OriginalSource as DependencyObject)!=null) ApplyFitting();
            };
            fitItems.KeyDown+=delegate(object sender,KeyEventArgs e) {
                if (e.Key==Key.Enter) {e.Handled=true;ApplyFitting();}
                else if (e.Key==Key.C && Keyboard.Modifiers==ModifierKeys.Control) {e.Handled=true;CopyFittedItemId();}
            };
            UI<Button>("FitCopyId").Click+=delegate {CopyFittedItemId();};
            UI<Button>("FitApply").Click+=delegate {ApplyFitting();};
            UI<Button>("FitReset").Click+=delegate {
                if (!MayLeaveMaterials()) return;
                fittedWeapon=record.weapon.GetValueOrDefault(); fittedCostume=record.costume.GetValueOrDefault();
                fittedAccessory=-1; showProcessors=true;
                RefreshFitting(true); LoadSelected();
            };
        }

        private int[] FittingRequest()
        {
            return fitting ? new[]{record.id,fittedWeapon,fittedCostume,fittedAccessory,showProcessors ? 1 : 0} : null;
        }

        private int CurrentFitChoice()
        {
            if (fitSlot.SelectedIndex==0) return fittedWeapon;
            if (fitSlot.SelectedIndex==2) return fittedAccessory;
            return FittingHdd ? (showProcessors ? 1 : 0) : fittedCostume;
        }

        private IEnumerable<Wearable> Choices()
        {
            int slot=fitSlot.SelectedIndex;
            if (slot==1 && FittingHdd) {
                yield return new Wearable{Id=1,Title=T("Штатные детали HDD")};
                yield return new Wearable{Id=0,Title=T("Базовая модель HDD")};
                yield break;
            }
            if (slot==0) yield return new Wearable{Id=0,Title=T("Без оружия")};
            if (slot==2) {
                yield return new Wearable{Id=-1,Title=T(FittingHdd ? "По умолчанию для HDD" : "Из комплекта костюма")};
                yield return new Wearable{Id=0,Title=T("Без аксессуара")};
            }
            int category=slot==0 ? 1 : slot==1 ? 3 : 4;
            foreach(var option in wearables.Values.Where(w=>w.Item.item.category==category).OrderBy(w=>w.Id)) yield return option;
        }

        private void RefreshFitting(bool clearSearch)
        {
            if (!fitting) return;
            fillingFit=true;
            try {
                if (clearSearch) fitSearch.Clear();
                var options=Choices().Where(w=>w.Matches(fitSearch.Text.Trim())).ToList();
                fitItems.ItemsSource=options;
                fitItems.SelectedItem=options.FirstOrDefault(w=>w.Id==CurrentFitChoice()) ?? options.FirstOrDefault();
                if (fitItems.SelectedItem!=null) fitItems.ScrollIntoView(fitItems.SelectedItem);
                UI<TextBlock>("FitEmpty").Visibility=options.Count==0 ? Visibility.Visible : Visibility.Collapsed;
            } finally {fillingFit=false;}
            UpdateFitAction();
            if (displayedOutfit==null) {
                UI<TextBlock>("FitSummary").Text=T("Сборка комплекта…");
                AutomationProperties.SetItemStatus(UI<TextBlock>("FitSummary"),"");
            }
            UpdateFitNote();
        }

        private void UpdateFitNote()
        {
            var note=UI<TextBlock>("FitBinding");
            var transferred=displayedOutfit==null ? null : displayedOutfit.parts.FirstOrDefault(p=>p.bone!=null);
            if (fitSlot.SelectedIndex==1 && FittingHdd)
                note.Text=T("У HDD своё тело и комплект деталей. Выбранный костюм вернётся в обычной форме.");
            else if (transferred!=null)
                note.Text=T("Крепление для примерки")+" · "+transferred.socket+" → "+transferred.bone;
            else note.Text="";
            note.Visibility=note.Text.Length==0 ? Visibility.Collapsed : Visibility.Visible;
        }

        private void UpdateFitAction()
        {
            var choice=fitItems.SelectedItem as Wearable;
            UI<Button>("FitApply").IsEnabled=choice!=null && (choice.Id!=CurrentFitChoice() || displayedOutfit==null);
            UI<Button>("FitCopyId").IsEnabled=choice!=null && choice.Item!=null;
        }

        private void CopyFittedItemId()
        {
            var choice=fitItems.SelectedItem as Wearable;
            if (choice==null || choice.Item==null) return;
            try {Clipboard.SetText(choice.Id.ToString(System.Globalization.CultureInfo.InvariantCulture));}
            catch (System.Runtime.InteropServices.ExternalException ex) {status.Text=ex.Message;}
        }

        private void ApplyFitting()
        {
            var choice=fitItems.SelectedItem as Wearable;
            if (choice==null || (choice.Id==CurrentFitChoice() && displayedOutfit!=null) || !MayLeaveMaterials()) return;
            if (fitSlot.SelectedIndex==0) fittedWeapon=choice.Id;
            else if (fitSlot.SelectedIndex==2) fittedAccessory=choice.Id;
            else if (FittingHdd) showProcessors=choice.Id!=0;
            else fittedCostume=choice.Id;
            LoadSelected();
        }

        private string WearableLabel(int id,string fallback)
        {
            Wearable item;
            return wearables.TryGetValue(id,out item) ? item.Label : T(fallback);
        }

        private void ShowFittedOutfit()
        {
            RefreshLookStart();
            var o=displayedOutfit;
            var summary=UI<TextBlock>("FitSummary");
            bool hdd=o.form=="hdd";
            string costume=hdd ? T("Детали HDD")+" × "+o.parts.Count(p=>p.slot=="processor") : WearableLabel(o.costume,"Костюм");
            string accessory=o.accessory==-1 && !hdd ? "Из комплекта костюма" : "Без аксессуара";
            summary.Text=T("Оружие")+" · "+WearableLabel(o.weapon,"Без оружия")+"\n"+T("Костюм")+" · "+costume+"\n"+
                T("Аксессуар")+" · "+WearableLabel(o.accessory,accessory);
            summary.ToolTip=o.body+"\n"+String.Join("\n",o.parts.Select(p=>p.socket+" · DbAttach #"+p.attachment+" · "+p.asset));
            AutomationProperties.SetItemStatus(summary,Path.GetFileNameWithoutExtension(o.body)+"|"+o.weapon+"|"+o.costume+"|"+o.accessory+"|"+
                String.Join(",",o.parts.Select(p=>Path.GetFileNameWithoutExtension(p.asset)+"@"+p.socket+(p.bone==null ? "" : ">"+p.bone))));
            UpdateFitAction();
            UpdateFitNote();
        }
    }
}

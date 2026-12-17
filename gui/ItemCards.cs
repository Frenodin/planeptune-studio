using System;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using System.Reflection;
using System.Windows;
using System.Windows.Controls;
using System.Windows.Input;
using System.Windows.Markup;

namespace Svs.ModManager
{
    public sealed class ItemDetails
    {
        private static readonly string[] Categories = {
            "Расходный предмет","Оружие","Броня","Костюм","Аксессуар","Диск","Материал для дисков","Ключевой предмет"
        };
        public int category, stock, buy, sell, nameId, descriptionId;
        public string icon, description, descriptionEn, data;
        public int[] attributes;
        public ItemReference[] uses, related;
        public string CategoryName { get { return EditorText.T(Categories[category]); } }
    }

    public sealed class ItemReference
    {
        public string target, field, relation;
        public int? slot, ratio, quantity, maxQuantity;
    }

    public sealed class NativeRecord
    {
        public string table, name, en, data;
        public int id, rowIndex;
        public string Name { get { return EditorText.English ? en : name; } }
    }

    internal sealed partial class GameEditor
    {
        private static readonly Dictionary<string,string> Relations = new Dictionary<string,string> {
            {"wearer","Подходит персонажу"}, {"effect","Эффект предмета"}, {"equipped","Стартовая экипировка"},
            {"drop","Гарантированная добыча"}, {"dropRoll","Возможная добыча"}, {"shop","В продаже"},
            {"chest","Содержимое сундука"}, {"floor","Сокровище этажа"}, {"lottery","Таблица добычи"},
            {"objective","Цель поручения"}, {"orderReward","Награда поручения"}, {"arenaReward","Награда арены"},
            {"equip_weapon_","Оружие"}, {"equip_costume_","Костюм"}, {"equip_armor_","Броня"}
        };
        private sealed class CardLink
        {
            public string Title { get; set; }
            public string Detail { get; set; }
            public string Field { get; set; }
            public string AutomationId { get; set; }
            public string Search;
            public CatalogRecord Card { get; set; }
            public NativeRecord Native;
            public string Relation { get; set; }
            public string SlotName { get { return EditorText.T(Relations[Relation]); } }
            public string TargetName { get { return Card == null ? Native.Name : Card.Name; } }
            public string TargetNumber { get { return Card == null ? "#" + Native.id : Card.Number; } }
        }

        private CardLink MakeLink(ItemReference reference, CatalogRecord origin)
        {
            CatalogRecord card;
            NativeRecord native;
            linkedRecords.TryGetValue(reference.target,out card);
            catalog.referenceRows.TryGetValue(reference.target,out native);
            if (card==null && native==null) throw new InvalidDataException(reference.target);
            string table=card==null ? native.table : Path.GetFileNameWithoutExtension(card.source.asset);
            int number=card==null ? native.id : card.id;
            string name=card==null ? native.Name : card.Name;
            string role=EditorText.T(Relations[reference.relation]);
            var detail=new List<string> {table+" #"+number};
            if (reference.slot.HasValue) detail.Add(EditorText.T("Слот")+" "+reference.slot);
            if (reference.quantity.HasValue) {
                string quantity=reference.quantity.ToString();
                if (reference.maxQuantity.HasValue && reference.maxQuantity!=reference.quantity) quantity+="–"+reference.maxQuantity;
                detail.Add(EditorText.T("Количество")+" "+quantity);
            }
            if (reference.ratio.HasValue) detail.Add(EditorText.T("Коэффициент")+" "+reference.ratio);
            string title=role+" · "+name+"  #"+number;
            string details=String.Join("   ·   ",detail);
            string aliases=card==null ? native.name+" "+native.en : String.Join(" ",card.aliases);
            string field=(origin==null ? table+" #"+number : Path.GetFileNameWithoutExtension(origin.source.asset)+" "+origin.Number)+" · "+reference.field;
            return new CardLink {Title=title, Detail=details, Field=field, Relation=reference.relation,
                AutomationId="ResourceLink/"+reference.relation+"/"+reference.target+"/"+reference.field,
                Search=SearchName(title+" "+details+" "+aliases+" "+reference.target+" "+reference.field), Card=card, Native=native};
        }

        private void WireCardLinks(Window view, Action<CatalogRecord> openCard)
        {
            WireQuestScene(view);
            RoutedEventHandler openLink=delegate(object sender,RoutedEventArgs e) {
                var button=e.OriginalSource as Button;
                var link=button==null ? null : button.DataContext as CardLink;
                if (link==null) return;
                e.Handled=true;
                if (link.Card!=null) openCard(link.Card);
                else ShowNativeRecord(view,link);
            };
            foreach (var list in new[] {"ItemUses","RelatedRecords","Equipment","LootRecords","LearnedSkills"})
                CardPart<ItemsControl>(view,list).AddHandler(Button.ClickEvent,openLink);
            var edit=CardPart<Button>(view,"EditSkill");
            edit.Click+=delegate { EditSkill(view,(CatalogRecord)edit.Tag); };
            var assign=CardPart<Button>(view,"AssignSkill");
            assign.Click+=delegate { EditSkill(view,(CatalogRecord)assign.Tag,true); };
            var test=CardPart<Button>(view,"TestAssignedSkill");
            test.Click+=delegate {ShowSkillBattle(view,(CatalogRecord)test.Tag);};
            CardPart<TextBox>(view,"ItemUseQuery").TextChanged+=delegate { FilterItemUses(view); };
        }

        private void FilterItemUses(Window view)
        {
            var list=CardPart<ItemsControl>(view,"ItemUses");
            var links=list.Tag as List<CardLink>;
            if (links==null) return;
            var terms=SearchName(CardPart<TextBox>(view,"ItemUseQuery").Text).Split(new[]{' '},StringSplitOptions.RemoveEmptyEntries);
            var found=terms.Length==0 ? links : links.Where(link=>terms.All(link.Search.Contains)).ToList();
            list.ItemsSource=found;
            CardPart<TextBlock>(view,"ItemUseCount").Text=found.Count==links.Count ? links.Count.ToString() : found.Count+" / "+links.Count;
            var empty=CardPart<TextBlock>(view,"ItemUseEmpty");
            empty.Visibility=Shown(found.Count==0);
            empty.Text=EditorText.T(links.Count==0 ? "Прямых ссылок в игровых таблицах нет." : "Нет совпадений");
            CardPart<ScrollViewer>(view,"ItemUseScroll").ScrollToTop();
        }

        private void FillItem(Window view, CatalogRecord row)
        {
            var item=row.item;
            CardPart<ItemsControl>(view,"IdentityFacts").ItemsSource=new[] {
                Metric(EditorText.T("Игровой ID"),row.id,"DbItem"), Metric(EditorText.T("Цена покупки"),item.buy,EditorText.T("Кредиты")),
                Metric(EditorText.T("Цена продажи"),item.sell,EditorText.T("Кредиты")) };
            var description=CardPart<TextBlock>(view,"ItemDescription");
            description.Text=EditorText.English ? item.descriptionEn : item.description;
            description.Visibility=Shown(!String.IsNullOrWhiteSpace(description.Text));
            CardPart<TextBlock>(view,"ItemParameters").Text=EditorText.T("Максимум в запасе")+"  "+item.stock;
            CardPart<TextBox>(view,"RawItemData").Text=item.data;
            CardPart<ItemsControl>(view,"RelatedRecords").ItemsSource=item.related.Select(link=>MakeLink(link,row)).ToList();
            var modifiers=new List<object>();
            foreach (var stat in row.stats.Where(p=>p.Value!=0)) {
                string label=stat.Key=="ap_base" ? "Базовый AP" : stat.Key=="ap_max" ? "Максимум AP" : stat.Key.ToUpperInvariant();
                modifiers.Add(Metric(EditorText.T(label),stat.Value.ToString("+0;-0;0"),"param_."+stat.Key+"_"));
            }
            string[] attributes={"Без стихии","Огонь","Вода","Ветер","Земля","Свет","Тьма"};
            for (int i=0;i<item.attributes.Length;i++) if (item.attributes[i]!=0)
                modifiers.Add(Metric(EditorText.T(attributes[i]),item.attributes[i].ToString("+0;-0;0"),"attribute_.power_["+i+"]"));
            CardPart<FrameworkElement>(view,"CardStatsPanel").Visibility=Shown(modifiers.Count>0);
            CardPart<TextBlock>(view,"StatsTitle").Text=EditorText.T("Изменения характеристик");
            CardPart<ItemsControl>(view,"HeroStats").ItemsSource=modifiers;
            var links=item.uses.Select(link=>MakeLink(link,null)).ToList();
            CardPart<ItemsControl>(view,"ItemUses").Tag=links;
            CardPart<FrameworkElement>(view,"ItemUseSearch").Visibility=Shown(links.Count>1);
            CardPart<TextBox>(view,"ItemUseQuery").Clear();
            FilterItemUses(view);
            CardPart<TextBlock>(view,"ModelHeading").Text=EditorText.T(row.prefab==null ? "Игровая иконка" : "Игровая модель");
            CardPart<TextBlock>(view,"ModelKey").Text=row.prefab==null ? item.icon : row.modelKey;
        }

        private void FillEquipment(Window view, CatalogRecord row)
        {
            var equipment=new List<CardLink>();
            foreach (var gear in new[] {new {id=row.weapon,field="equip_weapon_"}, new {id=row.costume,field="equip_costume_"},
                                        new {id=row.armor,field="equip_armor_"}}) {
                if (gear.id.GetValueOrDefault()==0) continue;
                equipment.Add(MakeLink(new ItemReference {target="DbItem/"+gear.id,field=gear.field,relation=gear.field},row));
            }
            CardPart<ItemsControl>(view,"Equipment").ItemsSource=equipment;
            CardPart<TextBlock>(view,"EquipmentEmpty").Visibility=Shown(equipment.Count==0);
            CardPart<ItemsControl>(view,"LootRecords").ItemsSource=row.drops==null ? null : row.drops.Select(link=>MakeLink(link,row)).ToList();
        }

        private void ShowNativeRecord(Window owner, CardLink link)
        {
            Window view;
            using (var stream=Assembly.GetExecutingAssembly().GetManifestResourceStream("NativeRecord.xaml"))
                view=(Window)XamlReader.Load(stream);
            view.Owner=owner;
            view.Resources.MergedDictionaries.Add(window.Resources);
            EditorText.Apply(view);
            view.MaxWidth=SystemParameters.WorkArea.Width;
            view.MaxHeight=SystemParameters.WorkArea.Height;
            var row=link.Native;
            var source=catalog.referenceSources[row.table];
            view.Title=row.table+" #"+row.id;
            CardPart<TextBlock>(view,"NativeTitle").Text=link.Title;
            CardPart<TextBlock>(view,"NativeField").Text=link.Field;
            CardPart<TextBox>(view,"NativeSource").Text=source.asset+"    ·    PathID "+source.pathID+
                "    ·    datas_["+row.rowIndex+"]\n"+Path.GetFullPath(Path.Combine(game,source.bundle));
            CardPart<TextBox>(view,"NativeData").Text=row.data;
            CardPart<Button>(view,"NativeBack").Click+=delegate { view.Close(); };
            CardPart<Button>(view,"NativeCopyID").Click+=delegate { CopyValue(row.id.ToString()); };
            CardPart<Button>(view,"NativeLocate").Click+=delegate { LocateSourceFile(view,source); };
            if (row.table=="DbSkill") {
                var button=CardPart<Button>(view,"NativeSkill");
                var skill=catalog.records.First(r=>r.skill!=null && r.id==row.id);
                button.Visibility=Visibility.Visible;
                button.Click+=delegate {ShowSceneRecord(view,skill);};
            }
            view.PreviewKeyDown+=delegate(object sender,KeyEventArgs e) {
                if (e.Key==Key.Escape || (e.SystemKey==Key.Left && Keyboard.Modifiers==ModifierKeys.Alt)) { e.Handled=true; view.Close(); }
            };
            view.ShowDialog();
        }
    }
}

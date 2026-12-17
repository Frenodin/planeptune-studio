using System;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using System.Windows;
using System.Windows.Automation;
using System.Windows.Controls;
using Row = Svs.ModManager.DetailScene.Row;

namespace Svs.ModManager
{
    internal sealed partial class ScenePlacement
    {
        public sealed class LootItem {
            public int id,count;
        }
        public sealed class ChestEdit {
            public int id;
            public long money,coins;
            public LootItem[] items;
        }
        private string[] chestChoices;
        private ComboBox ChestSlot(int i){return Element<ComboBox>("DetailLoot"+i);}
        private void InitChests() {
            Txt("LootHelp").Text=D("Выберите предмет или введите ID. Очистите название, чтобы убрать предмет.",
                "Choose an item or enter its ID. Clear the name to remove an item.");
            Txt("CreditTitle").Text=D("Кредиты","Credits");
            Txt("CoinTitle").Text=D("Диск-монеты","Disc coins");
            AutomationProperties.SetName(Input("Credits"),Txt("CreditTitle").Text);
            AutomationProperties.SetName(Input("Coins"),Txt("CoinTitle").Text);
            for(int i=0;i<3;i++){
                AutomationProperties.SetName(ChestSlot(i),D("Предмет ","Item ")+(i+1));
                AutomationProperties.SetName(Input("Qty"+i),D("Количество ","Quantity ")+(i+1));
            }
            Btn("SaveLoot").Content=D("Сохранить добычу","Save loot");
            Btn("ResetLoot").Content=D("Вернуть","Restore");
            Btn("SaveLoot").Click+=delegate {SaveChest(false);};
            Btn("ResetLoot").Click+=delegate {SaveChest(true);};
        }
        private ChestEdit Contents(Row row){
            ChestEdit saved;
            if(draftMap!=null && draftMap.treasures.TryGetValue(EditKey(TargetOf(row)),out saved))return saved;
            var loc=row.Locator;
            return new ChestEdit {id=loc.treasure,money=loc.money,coins=loc.coins,
                items=(loc.items??new DetailScene.Reward[0]).Select(i=>new LootItem{id=i.id,count=i.count}).ToArray()};
        }
        private void ValidateChests(MapDraft draft){
            if(draft.treasures==null)throw new InvalidDataException("DbTreasure");
            foreach(var pair in draft.treasures){
                Row row;var data=pair.Value;
                if(!detailEntries.TryGetValue(pair.Key,out row) || row.Layer!="treasure" || row.Locator==null ||
                    data==null || data.id<=0 || data.id!=row.Locator.treasure || data.items==null ||
                    data.items.Length>3 || data.money<0 || data.coins<0)throw new InvalidDataException("DbTreasure · "+pair.Key);
                var used=new HashSet<int>();
                foreach(var i in data.items){
                    if(i==null || i.id<=0 || i.count<1 || !used.Add(i.id))
                        throw new InvalidDataException(D("Укажите разные предметы и положительное количество.","Use distinct items and positive quantities."));
                    var record=objectContext.FindRecord("item",i.id);
                    if(row.Locator.items.Any(x=>x.id==i.id && x.count==i.count))continue;
                    if(record==null)throw new InvalidDataException(D("Неизвестный предмет #","Unknown item #")+i.id);
                    if(i.count>record.item.stock)throw new InvalidDataException(record.Name+D(" · максимум "," · maximum ")+record.item.stock);
                }
            }
        }
        private static string LootName(CatalogRecord record){return record.Name+"  #"+record.id;}
        private void ShowChest(Row row){
            var box=Element<Expander>("DetailLoot");
            if(row.Locator==null || row.Locator.treasure==0 || row.Zone!=null || draftMap==null){
                box.Visibility=Visibility.Collapsed;return;
            }
            box.Visibility=Visibility.Visible;
            box.IsEnabled=draftError==null;
            var chest=Contents(row);
            bool edited=draftMap.treasures.ContainsKey(EditKey(row));
            box.Header=D("Содержимое сундука","Chest contents")+(edited?" •":"");
            if(chestChoices==null)chestChoices=new[]{""}.Concat(objectContext.MapItems.Select(LootName)).ToArray();
            for(int j=0;j<3;j++){
                var combo=ChestSlot(j);combo.ItemsSource=chestChoices;
                var item=j<chest.items.Length?chest.items[j]:null;
                var record=item==null?null:objectContext.FindRecord("item",item.id);
                combo.Text=item==null?"":record==null?"#"+item.id:LootName(record);
                combo.ToolTip=record==null?null:combo.Text+" · ≤ "+record.item.stock;
                Input("Qty"+j).Text=(item==null?1:item.count).ToString();
            }
            Input("Credits").Text=chest.money.ToString();
            Input("Coins").Text=chest.coins.ToString();
            Txt("LootMessage").Text="";
            Btn("ResetLoot").IsEnabled=edited;
        }
        private void SaveChest(bool reset){
            var row=detailPick;
            if(row==null || row.Locator==null || row.Locator.treasure==0 || draftError!=null)return;
            try{
                var next=NextDraft();var key=EditKey(row);
                next.treasures.Remove(key);
                if(!reset){
                    var data=new ChestEdit{id=row.Locator.treasure};
                    if(!Int64.TryParse(Input("Credits").Text,out data.money) || data.money<0 ||
                       !Int64.TryParse(Input("Coins").Text,out data.coins) || data.coins<0)
                        throw new FormatException(D("Введите целые суммы от нуля.","Enter whole amounts from zero."));
                    var items=new List<LootItem>();
                    for(int i=0;i<3;i++){
                        string label=ChestSlot(i).Text.Trim();
                        if(label.Length==0)continue;
                        var item=new LootItem();
                        var match=objectContext.MapItems.FirstOrDefault(x=>LootName(x)==label);
                        if(match!=null)item.id=match.id;
                        else if(!Int32.TryParse(label.TrimStart('#'),out item.id))
                            throw new FormatException(D("Выберите предмет в строке ","Choose an item in row ")+(i+1));
                        if(!Int32.TryParse(Input("Qty"+i).Text,out item.count))
                            throw new FormatException(D("Проверьте количество в строке ","Check quantity in row ")+(i+1));
                        items.Add(item);
                    }
                    data.items=items.ToArray();
                    var loc=row.Locator;
                    if(data.money!=loc.money || data.coins!=loc.coins ||
                       !data.items.Select(x=>x.id+"/"+x.count).SequenceEqual(loc.items.Select(x=>x.id+"/"+x.count)))
                        next.treasures[key]=data;
                }
                CommitDraft(next,true,false);
                Txt("LootMessage").Text=reset?D("Исходная добыча восстановлена.","Original loot restored."):D("Добыча сохранена.","Loot saved.");
            }catch(Exception ex){Txt("LootMessage").Text=ex.GetBaseException().Message;}
        }
    }
}

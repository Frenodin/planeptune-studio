using System;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using System.Threading.Tasks;
using System.Windows;
using System.Windows.Automation;
using System.Windows.Controls;
using Row = Svs.ModManager.DetailScene.Row;

namespace Svs.ModManager
{
    internal sealed partial class ScenePlacement
    {
        public sealed class LinkEdit {
            public int mode,destination,point,menu;
            public bool Same(LinkEdit e){
                return e.mode==mode && e.destination==destination && e.point==point && e.menu==menu;
            }
        }
        private bool updatingLink;
        private int linkRequest;
        private readonly Dictionary<int,int[]> arrivals=new Dictionary<int,int[]>();
        private ComboBox LinkMode {get{return Element<ComboBox>("DetailPassMode");}}
        private ComboBox LinkMap {get{return Element<ComboBox>("DetailPassMap");}}
        private ComboBox LinkPoint {get{return Element<ComboBox>("DetailPassPoint");}}
        private IEnumerable<EncounterLocation> Destinations(){
            return Element<ComboBox>("SceneMap").Items.OfType<EncounterLocation>();
        }
        private void InitLinks(){
            Txt("PassMapTitle").Text=D("Карта назначения","Destination map");
            AutomationProperties.SetName(LinkMap,Txt("PassMapTitle").Text);
            AutomationProperties.SetName(LinkMode,D("Действие","Action"));
            Btn("PassSave").Content=D("Сохранить","Save");
            Btn("PassReset").Content=D("Вернуть","Restore");
            Btn("PassSave").Click+=delegate {SaveLink(false);};
            Btn("PassReset").Click+=delegate {SaveLink(true);};
            LinkMode.SelectionChanged+=delegate {if(!updatingLink)LoadEndpoints(false);};
            LinkMap.SelectionChanged+=delegate {if(!updatingLink)LoadEndpoints(false);};
            LinkPoint.SelectionChanged+=delegate {
                if(!updatingLink && LinkPoint.Visibility==Visibility.Visible)
                    Btn("PassSave").IsEnabled=LinkPoint.SelectedIndex>=0 && draftError==null;
            };
        }
        private LinkEdit InitialLink(Row r){
            var l=r.Locator;
            return new LinkEdit{mode=l.mode,destination=l.mode==0?l.destination:0,
                point=l.mode==0?l.point:0,menu=l.mode==3?l.menu:0};
        }
        private LinkEdit LinkFor(Row row){
            LinkEdit value;
            return draftMap!=null && draftMap.links.TryGetValue(EditKey(row),out value)?value:InitialLink(row);
        }
        private string[] PassageModes(string type){
            if(type=="door")return new[]{D("Открыть вручную","Interact"),D("Автоматически","Automatic"),D("От механизма","Linked mechanism")};
            return new[]{D("На другую карту","Change map"),D("Только вход","Arrival only"),D("Выйти из подземелья","Leave dungeon"),D("Выбор из меню","Select from menu")};
        }
        private string PassageSuffix(Row row){
            var v=LinkFor(row);
            return v.destination<=0?"":" → #"+v.destination+(v.point>0?" / #"+v.point:"");
        }
        private string PassageSummary(Row row){
            var v=LinkFor(row);
            if(row.Locator.subtype=="warp")return D("Телепорт","Warp")+PassageSuffix(row);
            var modes=PassageModes(row.Locator.subtype);
            return (modes.ElementAtOrDefault(v.mode)??("#"+v.mode))+PassageSuffix(row)+(v.menu>0?" #"+v.menu:"");
        }
        private int[] LocalPoints(string type,int exclude){
            return detail.Data.locators.Where(x=>x.subtype==type)
                .Select(x=>type=="in"?x.menu:x.number).Where(n=>n>0 && n!=exclude).Distinct().OrderBy(n=>n).ToArray();
        }
        private void ValidateLinks(MapDraft draft){
            if(draft.links==null)throw new InvalidDataException("Map links");
            foreach(var pair in draft.links){
                Row row;var e=pair.Value;
                if(e==null || !detailEntries.TryGetValue(pair.Key,out row) || row.Locator==null)
                    throw new InvalidDataException("Map link · "+pair.Key);
                var l=row.Locator;
                if(l.subtype=="door" && e.mode>=0 && e.mode<=2 && e.destination==0 && e.point==0 && e.menu==0)continue;
                if(l.subtype=="warp" && e.mode==0 && e.point==0 && e.menu==0 && LocalPoints("warp",l.number).Contains(e.destination))continue;
                if(l.subtype=="in"){
                    if(e.mode==0 && e.menu==0 && e.point>0 && Destinations().Any(x=>x.map==e.destination) &&
                       (!arrivals.ContainsKey(e.destination) || arrivals[e.destination].Contains(e.point)))continue;
                    if(e.destination==0 && e.point==0 && (e.mode==3?LocalPoints("in",0).Contains(e.menu):
                        (e.mode==1 || e.mode==2) && e.menu==0))continue;
                }
                throw new InvalidDataException(D("Проверьте назначение ","Check destination ")+l.name);
            }
        }
        private void ShowLinkEdit(Row r){
            ++linkRequest;
            var panel=Element<Expander>("DetailPassage");
            var l=r.Locator;
            if(l==null || draftMap==null || r.Zone!=null || (l.subtype!="door" && l.subtype!="warp" && l.subtype!="in")){
                panel.Visibility=Visibility.Collapsed;return;
            }
            panel.Visibility=Visibility.Visible;
            panel.Header=l.subtype=="door"?D("Открытие двери","Door action"):l.subtype=="warp"?D("Телепорт","Warp"):D("Переход","Exit");
            var e=LinkFor(r);
            updatingLink=true;
            LinkMode.Visibility=l.subtype=="warp"?Visibility.Collapsed:Visibility.Visible;
            LinkMode.ItemsSource=PassageModes(l.subtype);
            LinkMode.SelectedIndex=e.mode;
            var maps=Destinations().ToArray();
            LinkMap.ItemsSource=maps;
            LinkMap.SelectedItem=maps.FirstOrDefault(x=>x.map==e.destination);
            Btn("PassReset").IsEnabled=draftMap.links.ContainsKey(EditKey(r));
            updatingLink=false;
            LoadEndpoints(true);
        }
        private async void LoadEndpoints(bool initialValue){
            var r=detailPick;
            if(r==null || r.Locator==null)return;
            int requestId=++linkRequest;
            var l=r.Locator;
            var e=LinkFor(r);
            bool exit=l.subtype=="in" && LinkMode.SelectedIndex==0,warp=l.subtype=="warp",menu=l.subtype=="in" && LinkMode.SelectedIndex==3;
            LinkMap.Visibility=Txt("PassMapTitle").Visibility=exit?Visibility.Visible:Visibility.Collapsed;
            LinkPoint.Visibility=Txt("PassPointTitle").Visibility=(exit || warp || menu)?Visibility.Visible:Visibility.Collapsed;
            Txt("PassPointTitle").Text=warp?D("Телепорт назначения","Target warp"):menu?D("Группа меню","Menu group"):D("Точка входа","Arrival point");
            AutomationProperties.SetName(LinkPoint,Txt("PassPointTitle").Text);
            LinkPoint.ItemsSource=null;
            Txt("PassMessage").Text="";
            Btn("PassSave").IsEnabled=draftError==null && !exit && !warp && !menu;
            if(!(exit || warp || menu)){
                if(l.subtype=="door" && LinkMode.SelectedIndex==2)
                    Txt("PassMessage").Text=D("Требуется связь с механизмом на карте.","Requires a linked mechanism on this map.");
                return;
            }
            int[] ids;
            if(exit){
                var map=LinkMap.SelectedItem as EncounterLocation;
                if(map==null){Txt("PassMessage").Text=D("Выберите карту.","Choose a map.");return;}
                if(!arrivals.TryGetValue(map.map,out ids)){
                    Txt("PassMessage").Text=D("Загрузка точек…","Loading arrivals…");
                    try{
                        var token=stop.Token;
                        ids=await Task.Run(()=>readSurface(map,token).objects.Where(x=>x.kind=="locator" && x.subtype=="in")
                            .Select(x=>Int32.Parse(x.id)).Where(n=>n>0).Distinct().OrderBy(n=>n).ToArray(),token);
                        if(requestId!=linkRequest || stop.IsCancellationRequested || r!=detailPick)return;
                        arrivals[map.map]=ids;
                    }catch(Exception ex){
                        if(requestId==linkRequest && !stop.IsCancellationRequested)Txt("PassMessage").Text=ex.GetBaseException().Message;
                        return;
                    }
                }
            }else ids=LocalPoints(l.subtype,warp?l.number:0);
            LinkPoint.ItemsSource=ids.Select(i=>"#"+i).ToArray();
            if(initialValue)LinkPoint.SelectedItem="#"+(exit?e.point:warp?e.destination:e.menu);
            Txt("PassMessage").Text=ids.Length==0?D("Нет других доступных точек.","No available destinations."):
                LinkPoint.SelectedIndex<0?D("Выберите назначение.","Select a destination."):"";
            Btn("PassSave").IsEnabled=draftError==null && LinkPoint.SelectedIndex>=0;
        }
        private void SaveLink(bool reset){
            var r=detailPick;
            if(r==null || r.Locator==null || draftError!=null)return;
            try{
                var next=NextDraft();string key=EditKey(r);
                next.links.Remove(key);
                if(!reset){
                    var e=new LinkEdit{mode=LinkMode.SelectedIndex};
                    if(LinkPoint.Visibility==Visibility.Visible){
                        int n=Int32.Parse(((string)LinkPoint.SelectedItem).TrimStart('#'));
                        if(r.Locator.subtype=="warp")e.destination=n;
                        else if(e.mode==3)e.menu=n;
                        else {e.point=n;e.destination=((EncounterLocation)LinkMap.SelectedItem).map;}
                    }
                    if(!e.Same(InitialLink(r)))next.links[key]=e;
                }
                CommitDraft(next,true,false);
                Txt("PassMessage").Text=PassageSummary(r);
            }catch(Exception ex){Txt("PassMessage").Text=ex.GetBaseException().Message;}
        }
    }
}

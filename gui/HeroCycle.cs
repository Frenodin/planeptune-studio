using System;
using System.Collections.Generic;
using System.Linq;
using System.Windows.Controls;
using System.Windows;
using Planeptune.Characters;

namespace Svs.ModManager {
    internal sealed partial class PlayableWizard {
        readonly List<Rig> cycle=new List<Rig>();
        public sealed class FormLink {public int source,back;}
        readonly List<FormLink> links=new List<FormLink>();
        string RouteName(int id){return id<0?D("Обычная","Base"):id==0?"HDD":SlotTitle(id-1);}
        void CheckLinks(bool normal,bool hdd,bool next){
            try{
                new FormRoutes(normal,hdd,next,links.Select(x=>x.source).ToArray(),links.Select(x=>x.back).ToArray());
            }catch(FormatException ex){
                throw new FormatException(ex.Message=="cycle"?D("Цикл форм без выхода. Проверьте входы и возвраты.","Form cycle without exit. Check sources and returns."):
                    ex.Message=="return"?D("Возврат должен вести к исходному состоянию.","Return must reach the original state."):
                    D("Для перехода нужна модель исходной формы и возврата.","Assign models for the source and return forms."));
            }
        }
        void RouteSummary(){
            var custom=E<CheckBox>("RouteEnabled").IsChecked==true;
            E<StackPanel>("RouteControls").Visibility=custom?Visibility.Visible:Visibility.Collapsed;
            if(!custom || switching || currentSlot==0)return;
            var info=Label("RouteInfo");
            try{
                var link=links[currentSlot-1];
                CheckLinks(Picker("Normal").SelectedIndex>0,Picker("Hdd").SelectedIndex>0,cycle[0]!=null);
                info.Foreground=System.Windows.Media.Brushes.SteelBlue;
                info.Text=RouteName(link.source)+"  →  "+SlotTitle(currentSlot)+"  →  "+RouteName(link.back)+
                    D("\nПрямой вход из исходной формы · Ctrl+Shift+","\nDirect entry from source · Ctrl+Shift+")+currentSlot;
            }catch(FormatException ex){
                info.Foreground=System.Windows.Media.Brushes.Firebrick;
                info.Text=ex.Message;
            }
        }
        void RemapLinks(Func<int,int> map){
            foreach(var l in links){l.source=map(l.source);l.back=map(l.back);}
        }
        int currentSlot;
        bool switching;
        ComboBox slotPicker{get{return E<ComboBox>("CycleSlots");}}
        string SlotTitle(int i){return i==0?"NEXT":D("Доп. форма ","Extra form ")+i;}
        void StoreCycle(){
            cycle[currentSlot]=ReadRig("Next");
        }
        void ShowCycle(int index){
            switching=true;
            currentSlot=index;
            slotPicker.ItemsSource=Enumerable.Range(0,cycle.Count).Select(SlotTitle).ToArray();
            slotPicker.SelectedIndex=index;
            Label("NextRigLabel").Text=D("Модель · ","Model · ")+SlotTitle(index);
            Btn("CycleAdd").IsEnabled=cycle.Count<9;
            Btn("CycleDelete").IsEnabled=index>0;
            Btn("CycleUp").IsEnabled=index>1;
            Btn("CycleDown").IsEnabled=index>0 && index<cycle.Count-1;
            ((string[])formMenu.ItemsSource)[2]=SlotTitle(index);
            formMenu.Items.Refresh();
            E<StackPanel>("FormRoutePanel").Visibility=index>0?Visibility.Visible:Visibility.Collapsed;
            if(index>0){
                var link=links[index-1];
                var options=Enumerable.Range(-1,cycle.Count+2).Select(RouteName).ToArray();
                var from=E<ComboBox>("RouteFrom");var back=E<ComboBox>("RouteBack");
                from.ItemsSource=options;back.ItemsSource=options;
                from.SelectedIndex=link.source+1;back.SelectedIndex=link.back+1;
            }
            switching=false;RouteSummary();
        }
        void OpenCycle(Project p){
            cycle.Clear();cycle.Add(p.nextRig);cycle.AddRange(p.extraRigs??new Rig[0]);
            switching=true;
            links.Clear();
            for(int i=1;i<cycle.Count;i++){
                var prior=p.formRoutes!=null && i<=p.formRoutes.Length?p.formRoutes[i-1]:null;
                links.Add(prior==null?new FormLink{source=i==1 && p.nextRig==null?0:i}:
                    new FormLink{source=prior.source,back=prior.back});
            }
            E<CheckBox>("RouteEnabled").IsChecked=p.formRoutes!=null;
            ShowCycle(0);
        }
        static void ForgetNext<T>(Dictionary<string,T> records){
            foreach(var key in records.Keys.Where(k=>k.StartsWith("Next",StringComparison.Ordinal)).ToArray())records.Remove(key);
        }
        void CycleCommand(string action,int index){
            if(inProgress || switching || index<0)return;
            try{
                StoreCycle();
                if(action=="add"){
                    if(cycle.Count>=9)return;
                    index=cycle.Count;
                    cycle.Add(cycle[currentSlot]??ReadRig("Hdd")??ReadRig("Normal"));
                    int source=index==1?(cycle[0]!=null?1:ReadRig("Hdd")!=null?0:-1):index;
                    links.Add(new FormLink{source=source,back=source<0 || index>1 && links.Last().back<0?-1:0});
                    if(index==1)E<CheckBox>("RouteEnabled").IsChecked=true;
                }else if(action=="remove"){
                    if(currentSlot<=0)return;
                    var removed=links[currentSlot-1];
                    links.RemoveAt(currentSlot-1);
                    foreach(var l in links){
                        if(l.source==currentSlot+1)l.source=removed.source==currentSlot+1?0:removed.source;
                        if(l.back==currentSlot+1)l.back=removed.back==currentSlot+1?0:removed.back;
                    }
                    RemapLinks(id=>id>currentSlot+1?id-1:id);
                    cycle.RemoveAt(currentSlot);index=Math.Min(currentSlot,cycle.Count-1);
                }else if(action=="move"){
                    if(currentSlot<=0 || index<1 || index>=cycle.Count)return;
                    var tmp=cycle[index];cycle[index]=cycle[currentSlot];cycle[currentSlot]=tmp;
                    var moved=links[index-1];links[index-1]=links[currentSlot-1];links[currentSlot-1]=moved;
                    RemapLinks(id=>id==currentSlot+1?index+1:id==index+1?currentSlot+1:id);
                }
                ShowCycle(index);
                ForgetNext(motions);ForgetNext(moveSets);ForgetNext(shapes);ForgetNext(paints);ForgetNext(bindings);ForgetNext(weights);ForgetNext(springs);
                paletteId=null;
                FillChoices("Next",cycle[index]);
                PreviewRig("Next");
            }catch(Exception ex){
                switching=true;slotPicker.SelectedIndex=currentSlot;switching=false;
                Status.Text=ex.GetBaseException().Message;
            }
        }
        void SetupCycle(){
            Label("CycleLabel").Text=D("Дополнительные формы","Extra forms");
            var enabled=E<CheckBox>("RouteEnabled");
            enabled.Content=D("Настроить переходы всех форм","Configure routes for all extra forms");
            enabled.Checked+=delegate{RouteSummary();};
            enabled.Unchecked+=delegate{RouteSummary();};
            Label("RouteFromLabel").Text=D("Исходная форма","Source form");
            Label("RouteBackLabel").Text=D("Вернуться в","Return to");
            foreach(var k in new[]{"RouteFrom","RouteBack"}){
                var combo=E<ComboBox>(k);
                combo.SelectionChanged+=delegate{
                    if(switching || currentSlot<1 || combo.SelectedIndex<0)return;
                    var l=links[currentSlot-1];
                    if(k=="RouteFrom")l.source=combo.SelectedIndex-1;
                    else l.back=combo.SelectedIndex-1;
                    RouteSummary();
                };
            }
            foreach(var k in new[]{"Normal","Hdd"})Picker(k).SelectionChanged+=delegate{RouteSummary();};
            Btn("CycleAdd").Content=D("+ Форма","+ Form");
            Btn("CycleDelete").Content=D("Убрать","Remove");
            Btn("CycleAdd").Click+=delegate{CycleCommand("add",currentSlot);};
            Btn("CycleDelete").Click+=delegate{CycleCommand("remove",currentSlot);};
            Btn("CycleUp").Click+=delegate{CycleCommand("move",currentSlot-1);};
            Btn("CycleDown").Click+=delegate{CycleCommand("move",currentSlot+1);};
            slotPicker.SelectionChanged+=delegate{CycleCommand("select",slotPicker.SelectedIndex);};
        }
    }
}

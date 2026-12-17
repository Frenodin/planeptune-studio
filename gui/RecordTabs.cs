using System;
using System.Collections.Generic;
using System.Linq;
using System.Windows;
using System.Windows.Controls;
using System.Windows.Input;
using System.Windows.Automation;
using System.Windows.Threading;

namespace Svs.ModManager {
    internal sealed partial class GameEditor {
        sealed class RecordPage {
            internal CatalogRecord Record;
            internal string Query;
            internal int Category;
            internal double Offset;
            internal Button Tab;
            internal bool Matches(CatalogRecord r){return r!=null && Record.kind==r.kind && Record.id==r.id;}
        }
        readonly List<RecordPage> recordPages=new List<RecordPage>();
        bool restoringRecord;
        RecordPage currentPage;
        void InitRecordTabs(){
            var pin=Element<Button>("PinRecord");
            pin.Click+=delegate{PinRecord();};
            var scroll=Element<ScrollViewer>("Card");
            scroll.ScrollChanged+=delegate(object sender,ScrollChangedEventArgs e){
                if(e.OriginalSource==scroll && currentPage!=null && !restoringRecord && currentPage.Matches(heroes.SelectedItem as CatalogRecord))
                    currentPage.Offset=scroll.VerticalOffset;
            };
            RefreshRecordTabs();
        }
        void PinRecord(){
            var row=heroes.SelectedItem as CatalogRecord;
            if(row==null || busy)return;
            RememberSelection();
            var page=recordPages.FirstOrDefault(p=>p.Matches(row));
            if(page==null){
                page=new RecordPage{Record=row};recordPages.Add(page);
            }
            page.Query=search.Text;page.Category=catalogFilter.SelectedIndex;
            page.Offset=Element<ScrollViewer>("Card").VerticalOffset;
            RefreshRecordTabs();
            page.Tab.BringIntoView();
        }
        void RefreshRecordTabs(){
            bool en=EditorText.English;
            var panel=Element<StackPanel>("RecordTabs");panel.Children.Clear();
            if(catalog!=null){
                foreach(var p in recordPages.ToArray()){
                    var row=catalog.records.FirstOrDefault(r=>p.Matches(r));
                    if(row==null)recordPages.Remove(p);else p.Record=row;
                }
            }
            foreach(var p in recordPages){
                var page=p;
                var wrap=new StackPanel{Orientation=Orientation.Horizontal,Margin=new Thickness(0,0,4,0)};
                var tab=page.Tab=new Button{Content=new TextBlock{Text=p.Record.Name+"  "+p.Record.Number,TextTrimming=TextTrimming.CharacterEllipsis,MaxWidth=176},
                    FontSize=12,MinHeight=27,Padding=new Thickness(8,2,6,2),ToolTip=p.Record.Description};
                AutomationProperties.SetName(tab,p.Record.Description);
                tab.Click+=delegate{ActivatePage(page);};
                var close=new Button{Content="×",FontSize=14,MinHeight=27,Width=24,Padding=new Thickness(0),ToolTip=(en?"Close tab · ":"Закрыть вкладку · ")+Hotkeys.Name("close")};
                AutomationProperties.SetName(close,(en?"Close ":"Закрыть ")+p.Record.Description);
                close.Click+=delegate{ClosePage(page);};
                wrap.Children.Add(tab);wrap.Children.Add(close);panel.Children.Add(wrap);
            }
            UpdateRecordTabs(heroes.SelectedItem as CatalogRecord);
        }
        void UpdateRecordTabs(CatalogRecord row){
            LabelCollections(row);
            var pin=Element<Button>("PinRecord");
            currentPage=recordPages.FirstOrDefault(p=>p.Matches(row));
            pin.IsEnabled=row!=null;
            pin.Content=(EditorText.English?"+ Tab · ":"+ Вкладка · ")+Hotkeys.Name("pin");
            pin.ToolTip=(EditorText.English?"Keep this record open · next tab ":"Оставить карточку открытой · следующая вкладка ")+Hotkeys.Name("next");
            foreach(var p in recordPages)p.Tab.Style=(Style)window.FindResource(p==currentPage?"Primary":"MenuButton");
        }
        void ActivatePage(RecordPage page){
            if(busy || page==null || catalog==null)return;
            if(course!=null && course.Current.Key=="return")
                switchedToEnemy=page.Record.kind=="enemy" && page.Record.id==110 &&
                    recordPages.Any(p=>p.Record.kind=="hero" && p.Record.id==1);
            double offset=page.Offset;
            restoringRecord=true;
            try{catalogFilter.SelectedIndex=page.Category;search.Text=page.Query;}
            finally{restoringRecord=false;}
            Filter();
            if(!heroes.Items.Contains(page.Record)){catalogFilter.SelectedIndex=0;search.Clear();}
            heroes.SelectedItem=page.Record;heroes.ScrollIntoView(page.Record);OpenSelection();
            page.Tab.BringIntoView();
            window.Dispatcher.BeginInvoke(DispatcherPriority.Loaded,new Action(delegate{
                if(currentPage==page)Element<ScrollViewer>("Card").ScrollToVerticalOffset(offset);
            }));
        }
        void ClosePage(RecordPage page){
            int index=recordPages.IndexOf(page);
            if(index<0 || busy)return;
            bool active=currentPage==page;
            recordPages.RemoveAt(index);RefreshRecordTabs();
            if(active && recordPages.Count>0)ActivatePage(recordPages[Math.Min(index,recordPages.Count-1)]);
        }
        bool RecordKeys(Key key){
            if(key==Key.T){PinRecord();return true;}
            if(key==Key.W && currentPage!=null){ClosePage(currentPage);return true;}
            if(key==Key.Tab && recordPages.Count>0){ActivatePage(recordPages[(recordPages.IndexOf(currentPage)+1)%recordPages.Count]);return true;}
            return false;
        }
    }
}

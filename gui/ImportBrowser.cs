using System;
using System.Collections.Generic;
using System.Linq;
using System.IO;
using System.Windows;
using System.Windows.Automation;
using System.Windows.Controls;
using System.Windows.Input;

namespace Svs.ModManager {
    internal sealed partial class CrossGame {
        sealed class ViewState {
            internal int Game,Scope,Sort;
            internal bool Media;
            internal Group Category;
            internal string Archive,Id,Path,Query="";
            internal ViewState Copy(){return (ViewState)MemberwiseClone();}
            internal string Key {get{return Game+"|"+Media+"|"+Scope+"|"+Archive;}}
        }
        sealed class Package {
            internal string Name;
            internal int Scope;
            internal int Count;
            internal string Label;
            public override string ToString(){return Label+"   ·   "+Count;}
        }
        sealed class Branch {
            internal int Game, Scope;
            internal string VitaKey;
        }
        readonly Dictionary<string,ViewState> lastView=new Dictionary<string,ViewState>();
        readonly List<ViewState> history=new List<ViewState>();
        TreeView tree;
        TreeViewItem currentRoot;
        ViewState current,backTarget,bankTarget;
        bool navigating,scopeAvailable;
        string selectedArchive;

        TreeViewItem MakeNode(string name,int game,int mode){
            var node=new TreeViewItem{Header=name,Tag=new Branch{Game=game,Scope=mode},ToolTip=name};
            AutomationProperties.SetName(node,name);
            return node;
        }
        void SetupBrowser(){
            tree=E<TreeView>("Tree");
            AutomationProperties.SetName(tree,L("Игры и архивы","Games and archives"));
            E<TextBlock>("LibraryLabel").Text=L("Источники","Sources");
            B("Previous").ToolTip=L("Назад по истории · Alt+←","Previous view · Alt+Left");
            AutomationProperties.SetName(B("Previous"),(string)B("Previous").ToolTip);
            B("Previous").Click+=delegate{GoBack();};
            w.PreviewKeyDown+=delegate(object sender,KeyEventArgs e){
                if(e.SystemKey==Key.Left && Keyboard.Modifiers==ModifierKeys.Alt && B("Previous").IsEnabled){
                    GoBack();e.Handled=true;
                }
            };
            var names=SourceTitles();
            for(int i=0;i<names.Length;i++)tree.Items.Add(MakeNode(names[i],i,0));
            tree.SelectedItemChanged+=delegate(object sender,RoutedPropertyChangedEventArgs<object> change){
                if(navigating || change.NewValue==null)return;
                var node=change.NewValue as TreeViewItem;
                if(node!=null){
                    var tag=node.Tag as Branch;
                    if(tag==null)return;
                    if(title.SelectedIndex!=tag.Game){title.SelectedIndex=tag.Game;return;}
                    if(rows!=null)ChangeBranch(tag.Scope,tag.VitaKey);
                }else if(change.NewValue is Package){
                    var pack=(Package)change.NewValue;
                    ChangeBranch(pack.Scope,pack.Name);
                }
            };
            w.SizeChanged+=delegate{FitPreview();};
            B("Links").Content=L("Связанные файлы…","Related files…");
            B("Links").Click+=delegate{ShowLinks();};
            SetupImages();
        }
        void SaveRow(Row row){
            if(row==null || navigating || current==null)return;
            current.Id=row.Id;current.Path=row.Name;
        }
        void Remember(bool push){
            if(current==null)return;
            var copy=current.Copy();
            lastView[current.Key]=copy;
            lastView[current.Key+"|"+current.Category]=copy;
            lastView[current.Game+"|"+current.Media]=copy;
            lastView[current.Game+"|last"]=copy;
            if(push){
                if(history.Count>=64)history.RemoveAt(0);
                history.Add(copy);
                B("Previous").IsEnabled=true;
            }
        }
        void GoBack(){
            if(history.Count==0 || converting)return;
            var target=history[history.Count-1];history.RemoveAt(history.Count-1);
            B("Previous").IsEnabled=history.Count!=0;
            if(target.Game!=title.SelectedIndex || rows==null){
                backTarget=target;
                if(target.Game!=title.SelectedIndex)title.SelectedIndex=target.Game;else Scan();
            }else if(target.Media!=(sourceRows!=null)){
                bankTarget=target;
                B("Banks").RaiseEvent(new RoutedEventArgs(Button.ClickEvent));
            }else{
                Remember(false);
                Restore(target);
            }
        }
        ViewState BeginBrowse(int game){
            var target=backTarget;backTarget=null;
            Remember(target==null && current!=null && current.Game!=game);
            current=null;
            selectedArchive=null;
            timer.Stop();
            StopImages();
            navigating=true;
            try{
                if(currentRoot!=null){currentRoot.IsExpanded=false;currentRoot.Items.Clear();}
                currentRoot=(TreeViewItem)tree.Items[game];
                currentRoot.IsSelected=true;currentRoot.BringIntoView();
            }finally{navigating=false;}
            ViewState last;
            if(globalId!=null)return new ViewState{Game=game,Query=globalId,Id=globalId};
            if(target!=null)return target;
            return lastView.TryGetValue(game+"|last",out last)?last.Copy():new ViewState{Game=game};
        }
        void EndBrowse(ViewState target){
            BuildArchives();
            if(target.Media){
                ViewState files;
                Restore(lastView.TryGetValue(target.Game+"|False",out files)?files.Copy():new ViewState{Game=target.Game});
                bankTarget=target;
                B("Banks").RaiseEvent(new RoutedEventArgs(Button.ClickEvent));
            }else Restore(target);
        }
        void MediaChanged(){
            if(title.SelectedIndex==VitaIndex)vitaFilter.Visibility=sourceRows==null?Visibility.Visible:Visibility.Collapsed;
            Remember(bankTarget==null);
            BuildArchives();
            ViewState last;
            bool media=sourceRows!=null;
            var target=bankTarget;bankTarget=null;
            if(target==null)target=lastView.TryGetValue(title.SelectedIndex+"|"+media,out last)?
                last.Copy():new ViewState{Game=title.SelectedIndex,Media=media};
            Restore(target);
        }
        void BuildArchives(){
            navigating=true;
            try{
                currentRoot.Items.Clear();
                currentRoot.IsExpanded=true;
                bool media=sourceRows!=null;
                scope.IsEnabled=scopeAvailable=!media && (title.SelectedIndex<11 || rows.Any(r=>r.Dlc));
                if(!media && title.SelectedIndex==VitaIndex)BuildVitaTree();
                var packages=rows.GroupBy(r=>new{r.Archive,r.Dlc})
                    .Select(g=>new Package{Name=g.Key.Archive,Scope=media?0:g.Key.Dlc?2:1,Count=g.Count(),
                        Label=Path.GetFileName(g.Key.Archive)??g.Key.Archive})
                    .OrderBy(x=>x.Name,StringComparer.OrdinalIgnoreCase).ToArray();
                foreach(var names in packages.GroupBy(x=>x.Label).Where(g=>g.Count()>1))
                    foreach(var package in names)package.Label=package.Name;
                foreach(int mode in media?new[]{0}:new[]{1,2}){
                    var group=packages.Where(x=>x.Scope==mode).ToArray();
                    if(group.Length==0)continue;
                    var node=MakeNode((media?L("Медиа","Media"):mode==1?L("Основная игра","Base game"):"DLC")+"   ·   "+group.Length,title.SelectedIndex,mode);
                    node.ItemsSource=group;
                    currentRoot.Items.Add(node);
                }
            }finally{navigating=false;}
        }
        static VirtualizingPanel FindPanel(DependencyObject node){
            int count=System.Windows.Media.VisualTreeHelper.GetChildrenCount(node);
            for(int i=0;i<count;i++){
                var child=System.Windows.Media.VisualTreeHelper.GetChild(node,i);
                var panel=child as VirtualizingPanel;
                if(panel!=null)return panel;
                if(child is TreeViewItem)continue;
                panel=FindPanel(child);
                if(panel!=null)return panel;
            }
            return null;
        }
        void SyncBranch(){
            navigating=true;
            try{
                TreeViewItem chosen=currentRoot;
                foreach(TreeViewItem child in currentRoot.Items){
                    var branch=(Branch)child.Tag;
                    if(branch.Scope!=current.Scope)continue;
                    if(branch.VitaKey!=null){
                        if(branch.VitaKey==selectedArchive){chosen=child;break;}
                        if(!child.Items.Cast<Package>().Any(x=>x.Name==selectedArchive))continue;
                    }else if(selectedArchive!=null && selectedArchive.StartsWith(VitaPrefix,StringComparison.Ordinal))continue;
                    chosen=child;
                    if(selectedArchive!=null){
                        child.IsExpanded=true;
                        var item=child.Items.Cast<Package>().FirstOrDefault(p=>p.Name==selectedArchive);
                        if(item==tree.SelectedItem && item!=null){
                            var selected=child.ItemContainerGenerator.ContainerFromItem(item) as TreeViewItem;
                            if(selected!=null)selected.BringIntoView();
                            return;
                        }
                        child.BringIntoView();
                        tree.UpdateLayout();
                        var leaf=item==null?null:child.ItemContainerGenerator.ContainerFromItem(item) as TreeViewItem;
                        if(leaf==null && item!=null){
                            var panel=FindPanel(child);
                            if(panel!=null){
                                panel.BringIndexIntoViewPublic(child.Items.IndexOf(item));
                                tree.UpdateLayout();
                                leaf=child.ItemContainerGenerator.ContainerFromItem(item) as TreeViewItem;
                            }
                        }
                        if(leaf!=null){chosen=leaf;break;}
                    }
                }
                chosen.IsSelected=true;
                chosen.BringIntoView();
            }finally{navigating=false;}
        }
        void ChangeBranch(int mode,string archive){
            if(current==null || navigating || rows==null || (current.Scope==mode && archive==selectedArchive))return;
            Remember(true);
            var next=current.Copy();
            next.Scope=mode;next.Archive=archive;
            if(timer.IsEnabled)next.Query=query.Text;
            ViewState previous;
            Restore(lastView.TryGetValue(next.Key,out previous)?previous.Copy():next);
        }
        void Restore(ViewState next){
            navigating=true;
            try{
                if(next.Archive!=null && !rows.Any(r=>InBranch(r,next.Archive)))next.Archive=null;
                if(!scopeAvailable)next.Scope=0;
                current=next;
                selectedArchive=next.Archive;
                scope.SelectedIndex=next.Scope;
                groupSort=next.Sort;
                var label=(GridViewColumnHeader)((GridView)list.View).Columns[5].Header;
                label.Content=L("Категория","Category")+(groupSort==1?" ▲":groupSort==2?" ▼":"");
                FillGroups(next.Category);
                current.Category=ActiveGroup;
                query.Text=next.Query;timer.Stop();
                ApplyFilter();
            }finally{navigating=false;}
            SyncBranch();
        }
        void Filter(){
            if(rows==null || navigating || current==null)return;
            timer.Stop();
            if(current.Category!=ActiveGroup || current.Query!=query.Text || current.Sort!=groupSort){
                Remember(true);
                ViewState previous;
                if(current.Category!=ActiveGroup && current.Query==query.Text &&
                    lastView.TryGetValue(current.Key+"|"+ActiveGroup,out previous)){
                    Restore(previous.Copy());return;
                }
                current.Query=query.Text;current.Category=ActiveGroup;current.Sort=groupSort;
            }
            ApplyFilter();
        }
        void ApplyFilter(){
            var previous=current.Id;
            var path=current.Path;
            var view=FilteredRows();
            list.ItemsSource=view;
            var selected=previous==null?null:view.FirstOrDefault(r=>r.Id==previous && (path==null || r.Name==path));
            if(selected==null)selected=view.FirstOrDefault();
            list.SelectedItem=selected;
            current.Id=selected==null?null:selected.Id;
            current.Path=selected==null?null:selected.Name;
            if(selected!=null)list.ScrollIntoView(selected);
            ShowSelection(selected);
            if(selectedArchive!=null)info.Text+="    ·    "+(selectedArchive.StartsWith(VitaPrefix,StringComparison.Ordinal)?
                VitaName(selectedArchive.Substring(VitaPrefix.Length)):selectedArchive);
            E<TextBlock>("LibraryLabel").ToolTip=selectedArchive;
        }
        void Fact(string caption,string value){
            if(String.IsNullOrEmpty(value))return;
            var panel=E<StackPanel>("Facts");
            var label=new TextBlock{Text=caption,FontSize=12,Margin=new Thickness(0,6,0,1)};
            label.SetResourceReference(TextBlock.ForegroundProperty,"Muted");
            panel.Children.Add(label);
            panel.Children.Add(new TextBlock{Text=value,TextWrapping=TextWrapping.Wrap,ToolTip=value});
        }
        void FitPreview(){
            var row=list.SelectedItem as Row;
            E<Border>("Canvas").Height=row!=null && (row.Picture || row.Kind==Group.Video || streamPlayer!=null && streamPlayer.HasVideo)?Math.Max(90,Math.Min(204,w.ActualHeight-480)):64;
            E<TextBlock>("Hint").Visibility=w.ActualWidth<1070?Visibility.Collapsed:Visibility.Visible;
        }
        void ShowSelection(Row row){
            B("Links").IsEnabled=row!=null && sourceRows==null;
            E<StackPanel>("Facts").Children.Clear();
            E<TextBlock>("PreviewTitle").Text=row==null?L("Выберите ресурс","Select an asset"):
                row.ModelLabel??row.Hero??Path.GetFileName(row.Name);
            E<Image>("PreviewImage").Source=null;
            E<TextBlock>("Mark").Text=row==null?"":row.Icon;
            E<Border>("Canvas").Visibility=row==null?Visibility.Collapsed:Visibility.Visible;
            FitPreview();
            var hint=E<TextBlock>("PreviewHint");
            hint.Text="";
            if(row==null){QueueImages();return;}
            E<ScrollViewer>("PreviewScroll").ScrollToHome();
            if(row.VitaStatus!=null && !row.Picture && row.VitaStatus!="media")VitaSelection(row,hint);
            else if(row.Picture){hint.Text=L("Загружается изображение…","Loading image…");RestorePreview(row);}
            else if(B("Spine").Visibility==Visibility.Visible)hint.Text=L("Откройте анимацию, чтобы выбрать движение и внешний вид персонажа.","Open the animation to choose a clip and a skin.");
            else if(B("Curves").Visibility==Visibility.Visible)hint.Text=L("Двойной щелчок откроет график движения, кадры и ключи.","Double-click to inspect curves, frames and key values.");
            else if(row.MorphTable)hint.Text=L("Здесь хранятся названия и веса мимики. Откройте таблицу двойным щелчком.","This bundle contains expression names and weights. Double-click to view the table.");
            else if(row.NodesOnly)hint.Text=L("Двойной щелчок откроет узлы и их параметры.","Double-click to inspect the nodes and their properties.");
            else if(B("Package").Visibility==Visibility.Visible)hint.Text=row.Kind==Group.Models?
                L("Двойной щелчок откроет 3D. Внутри пакета можно выбрать отдельный объект.","Double-click for 3D. Browse the package to inspect individual objects."):
                L("Откройте содержимое пакета, чтобы выбрать тип и найти объект по имени или ID.","Browse the package to choose a type and find an object by name or ID.");
            else if(B("ToMedia").Visibility==Visibility.Visible)hint.Text=L("Дважды щёлкните, чтобы найти запись в медиатеке. Вернуться к файлу можно через Alt+←.",
                "Double-click to locate the track or bank in the media library. Press Alt+← to return to this file.");
            else if(B("Data").Visibility==Visibility.Visible)hint.Text=L("Поля и команды доступны только для чтения.","Read-only fields and commands.");
            else if(B("Cell").Visibility==Visibility.Visible)hint.Text=L("Обзор участка без экспорта. Отдельная сфера неба скрыта.","View geometry without exporting. Separate sky domes are hidden.");
            else if(row.Kind==Group.Models)hint.Text=row.EmptyModel?L("В файле нет геометрии.","No geometry in this file."):
                L("Двойной щелчок или Enter откроет модель в 3D.","Double-click or press Enter to view in 3D.");
            else if(B("Media").Visibility==Visibility.Visible)hint.Text=L("Просмотр не добавляет файлы в проект.","Preview leaves your project unchanged.");
            else if(row.Kind==Group.Other || row.Kind==Group.Tables || row.Kind==Group.Scripts)
                hint.Text=L("Для просмотра нужен декодер формата ","Preview requires a decoder for ")+
                    (Path.HasExtension(row.Name.Split('#')[0])?
                    Path.GetExtension(row.Name.Split('#')[0]).TrimStart('.').ToUpperInvariant():L("без расширения","unidentified data"))+".";
            else hint.Text=L("Доступны свойства файла","File properties available");
            if(row.VitaStatus!=null)VitaFacts(row);
            Fact(L("Категория","Category"),row.CategoryLabel+"  ·  "+row.Role);
            Fact("ID",row.Id);
            Fact(L("Путь в игре","Game path"),row.Name);
            Fact(sourceRows!=null?L("Банк","Bank"):row.Dlc?"DLC":L("Основная игра","Base game"),row.Archive);
            var columns=((GridView)list.View).Columns;
            Fact(columns[2].Header.ToString(),row.Size);
            if(!String.IsNullOrEmpty(row.Packed))Fact(columns[3].Header.ToString(),row.Packed);
            if(row.Offset!=null && row.Offset!=row.Stored)Fact(L("Смещение","Offset"),row.Offset);
            QueueImages();
        }
    }
}

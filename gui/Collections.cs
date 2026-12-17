using System;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using System.Web.Script.Serialization;
using System.Windows;
using System.Windows.Controls;

namespace Svs.ModManager {
    public sealed class RecordCollections {
        public int format=1;
        public List<string> recent=new List<string>();
        public List<string> favorite=new List<string>();
        public Dictionary<string,List<string>> groups=new Dictionary<string,List<string>>();
        public static string Key(CatalogRecord r){return r.kind+"/"+r.id;}
        public static RecordCollections Read(string path){
            if(!File.Exists(path))return new RecordCollections();
            var data=new JavaScriptSerializer().Deserialize<RecordCollections>(File.ReadAllText(path));
            if(data==null || data.format!=1 || data.recent==null || data.favorite==null || data.groups==null ||
               data.groups.Values.Any(v=>v==null))throw new InvalidDataException(path);
            return data;
        }
        public void Save(string path){
            Directory.CreateDirectory(Path.GetDirectoryName(path));
            string tmp=path+"."+Guid.NewGuid().ToString("N")+".tmp";
            try{
                File.WriteAllText(tmp,new JavaScriptSerializer().Serialize(this));
                if(File.Exists(path))File.Replace(tmp,path,null);else File.Move(tmp,path);
            }finally{if(File.Exists(tmp))File.Delete(tmp);}
        }
    }

    internal sealed partial class GameEditor {
        readonly string collectionFile=Path.Combine(Path.GetDirectoryName(EditorText.Preference),"record-collections.json");
        RecordCollections bookmarks=new RecordCollections();
        static string CL(string ru,string en){return EditorText.English?en:ru;}
        void InitCollections(){
            try{bookmarks=RecordCollections.Read(collectionFile);}
            catch(Exception e){Message(e.Message,collectionFile,true);}
            ActionButton("FavoriteRecord",delegate{
                var row=heroes.SelectedItem as CatalogRecord;
                if(row!=null)ChangeCollections(data=>{
                    string key=RecordCollections.Key(row);
                    if(!data.favorite.Remove(key))data.favorite.Insert(0,key);
                });
            });
            ActionButton("OpenCollections",delegate{if(catalog!=null && !busy)ShowCollections();});
        }
        void LabelCollections(CatalogRecord row){
            Element<Button>("CompareRecords").Content=CL("Сравнить","Compare");
            var star=Element<Button>("FavoriteRecord");
            bool saved=row!=null && bookmarks.favorite.Contains(RecordCollections.Key(row));
            star.Content=saved?"★":"☆";
            star.IsEnabled=row!=null;
            star.ToolTip=saved?CL("Убрать из избранного","Remove from favorites"):CL("В избранное","Add to favorites");
            System.Windows.Automation.AutomationProperties.SetName(star,(string)star.ToolTip);
            Element<Button>("OpenCollections").Content=CL("Коллекции","Collections");
        }
        void ChangeCollections(Action<RecordCollections> change){
            try{
                Directory.CreateDirectory(Path.GetDirectoryName(collectionFile));
                using(var guard=new FileStream(collectionFile+".lock",FileMode.OpenOrCreate,FileAccess.ReadWrite,FileShare.None,1,FileOptions.DeleteOnClose)){
                    var data=RecordCollections.Read(collectionFile);
                    change(data);data.Save(collectionFile);bookmarks=data;
                }
                LabelCollections(heroes.SelectedItem as CatalogRecord);
            }catch(Exception e){Message(e.Message,collectionFile,true);}
        }
        void RememberSelection(){
            if(course!=null)return;
            var row=heroes.SelectedItem as CatalogRecord;
            if(row==null)return;
            var key=RecordCollections.Key(row);
            if(bookmarks.recent.FirstOrDefault()==key)return;
            ChangeCollections(data=>{
                data.recent.Remove(key);data.recent.Insert(0,key);
                if(data.recent.Count>50)data.recent.RemoveRange(50,data.recent.Count-50);
            });
        }
        void ShowCollections(){
            try{bookmarks=RecordCollections.Read(collectionFile);}
            catch(Exception e){Message(e.Message,collectionFile,true);return;}
            var root=new DockPanel{Margin=new Thickness(12)};
            var w=new Window{Owner=window,Content=root,Title=CL("Коллекции","Collections"),Width=670,Height=510,MinHeight=350,MinWidth=480,WindowStartupLocation=WindowStartupLocation.CenterOwner};
            var groups=new ComboBox{Margin=new Thickness(0,0,0,6)};
            DockPanel.SetDock(groups,Dock.Top);root.Children.Add(groups);
            var edit=new DockPanel{Margin=new Thickness(0,0,0,8)};
            DockPanel.SetDock(edit,Dock.Top);root.Children.Add(edit);
            var commands=new WrapPanel{Margin=new Thickness(0,8,0,0)};
            DockPanel.SetDock(commands,Dock.Bottom);root.Children.Add(commands);
            Func<Panel,string,Button> button=(host,title)=>{
                var b=new Button{Content=title,Margin=new Thickness(0,0,4,4)};
                DockPanel.SetDock(b,Dock.Right);host.Children.Add(b);return b;
            };
            var create=button(edit,CL("Создать","Create"));
            var delete=button(edit,CL("Удалить подборку","Delete collection"));
            var name=new TextBox{MaxLength=48,Margin=new Thickness(0,0,4,4),ToolTip=CL("Название коллекции","Collection name")};
            edit.Children.Add(name);
            var openPage=button(commands,CL("Открыть","Open"));
            var add=button(commands,CL("+ Текущая карточка","+ Current record"));
            var remove=button(commands,CL("Убрать из списка","Remove from list"));
            var list=new ListBox{DisplayMemberPath="Description"};
            root.Children.Add(list);
            var current=heroes.SelectedItem as CatalogRecord;
            var index=catalog.records.GroupBy(RecordCollections.Key).ToDictionary(g=>g.Key,g=>g.First());
            string selected=null;
            Func<RecordCollections,List<string>> entries=data=>groups.SelectedIndex==0?data.favorite:groups.SelectedIndex==1?data.recent:data.groups[selected];
            Action display=()=>{
                if(groups.SelectedIndex<0)return;
                selected=groups.SelectedIndex>=2?(string)groups.SelectedItem:null;
                list.ItemsSource=entries(bookmarks).Where(index.ContainsKey).Select(id=>index[id]).ToArray();
                list.SelectedIndex=0;
                add.IsEnabled=groups.SelectedIndex!=1 && current!=null && !entries(bookmarks).Contains(RecordCollections.Key(current));
                delete.IsEnabled=selected!=null;
                remove.IsEnabled=openPage.IsEnabled=list.SelectedItem!=null;
            };
            Action<string> refresh=pick=>{
                var labels=new[]{CL("★ Избранное","★ Favorites"),CL("Недавние","Recent")}.Concat(bookmarks.groups.Keys.OrderBy(n=>n)).ToArray();
                groups.ItemsSource=labels;
                groups.SelectedIndex=pick==null?0:Math.Max(0,Array.IndexOf(labels,pick,2));
            };
            groups.SelectionChanged+=delegate{display();};
            create.Click+=delegate{
                var n=name.Text.Trim();
                if(n.Length==0 || n.Any(Char.IsControl) || bookmarks.groups.Keys.Any(s=>String.Equals(s,n,StringComparison.OrdinalIgnoreCase))){
                    MessageBox.Show(w,CL("Укажите уникальное название.","Enter a unique name."));return;
                }
                ChangeCollections(data=>data.groups.Add(n,new List<string>()));name.Clear();refresh(n);
            };
            delete.Click+=delegate{
                if(selected==null || MessageBox.Show(w,CL("Удалить только подборку «","Delete collection “")+selected+CL("»?","”?"),w.Title,
                    MessageBoxButton.YesNo,MessageBoxImage.Question)!=MessageBoxResult.Yes)return;
                ChangeCollections(data=>data.groups.Remove(selected));refresh(null);
            };
            add.Click+=delegate{
                if(current==null)return;
                string key=RecordCollections.Key(current);
                ChangeCollections(data=>{var values=entries(data);if(!values.Contains(key))values.Add(key);});display();
            };
            remove.Click+=delegate{
                var row=list.SelectedItem as CatalogRecord;
                if(row!=null){ChangeCollections(data=>entries(data).Remove(RecordCollections.Key(row)));display();}
            };
            openPage.Click+=delegate{if(list.SelectedItem!=null)w.DialogResult=true;};
            list.MouseDoubleClick+=delegate{if(list.SelectedItem!=null)w.DialogResult=true;};
            refresh(null);
            if(w.ShowDialog()!=true)return;
            var target=(CatalogRecord)list.SelectedItem;
            if(!heroes.Items.Contains(target)){catalogFilter.SelectedIndex=0;search.Clear();}
            heroes.SelectedItem=target;heroes.ScrollIntoView(target);OpenSelection();PinRecord();
        }
    }
}

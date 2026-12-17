using System;
using System.Collections.Generic;
using System.ComponentModel;
using System.IO;
using System.Linq;
using System.Reflection;
using System.Threading;
using System.Threading.Tasks;
using System.Windows;
using System.Windows.Controls;
using System.Windows.Input;
using System.Windows.Markup;
using System.Windows.Media;
using System.Windows.Media.Imaging;

namespace Svs.ModManager {
    internal sealed partial class GameEditor {
        void AssetLabels(){
            var command=Element<Button>("SearchGames");
            Element<TextBlock>("FindKey").Text=Hotkeys.Name("search");
            Element<TextBlock>("OpenKey").Text=Hotkeys.Name("open");
            Element<Button>("BrowseAssets").ToolTip=(EditorText.English?"Resources · ":"Ресурсы · ")+Hotkeys.Name("resources");
            Element<Button>("OpenCollections").ToolTip=Hotkeys.Name("collections");
            Element<Button>("CompareRecords").ToolTip=Hotkeys.Name("compare");
            command.ToolTip=(EditorText.English?"Search games · ":"Поиск по играм · ")+Hotkeys.Name("global");
            System.Windows.Automation.AutomationProperties.SetName(command,(string)command.ToolTip);
            SetNavigation(navigationOpen);
            command.Content=EditorText.English?"Search games":"Поиск по играм";
            Element<Button>("OpenMedia").Content=EditorText.English?"Music, sound and video":"Музыка, звуки и видео";
            Element<Button>("OpenRecords").Content=EditorText.English?"Record editor":"Редактор записей";
            Element<Button>("OpenStudio").Content=EditorText.English?"Mod project":"Проект мода";
            Element<Button>("OpenExtensions").Content=EditorText.English?"Catalog extensions":"Расширения каталога";
            Element<Button>("BrowseAssets").Content=EditorText.English?"Resources":"Ресурсы";
        }
        void InitAssets(){
            AssetLabels();
            ActionButton("BrowseAssets",delegate{
                if(catalog==null || busy)return;
                var browser=new AssetBrowser(window,catalog.records,EditorRuntime.Active??preferences.Get("Projects"));
                var target=browser.Choose();
                if(target==null)return;
                if(!heroes.Items.Contains(target)){catalogFilter.SelectedIndex=0;search.Clear();}
                heroes.SelectedItem=target;heroes.ScrollIntoView(target);OpenSelection();PinRecord();
            });
        }
    }

    internal sealed class AssetBrowser {
        static readonly SemaphoreSlim slots=new SemaphoreSlim(2);
        internal sealed class Entry : INotifyPropertyChanged {
            public string path,description;
            public bool folder,disk;
            public CatalogRecord record;
            public GameAsset asset;
            public string Label {get{return record==null?Path.GetFileName(path):record.Name+"  "+record.Number;}}
            public string Detail {get{return description??path;}}
            public string Symbol {get{
                if(folder)return "▸";
                if(thumb!=null || (record!=null && record.Image!=null))return "";
                string ext=Path.GetExtension(path).TrimStart('.').ToUpperInvariant();
                return ext.Length==0?"•":ext.Substring(0,Math.Min(6,ext.Length));
            }}
            public event PropertyChangedEventHandler PropertyChanged;
            ImageSource thumb;
            bool attempted;
            public ImageSource Thumb {get{
                if(record!=null)return record.Image;
                if(!attempted && disk && !folder){
                    attempted=true;
                    if(new[]{".jpg",".jpeg",".png",".bmp",".gif"}.Contains(Path.GetExtension(path).ToLowerInvariant()))Load();
                }
                return thumb;
            }}
            async void Load(){
                await slots.WaitAsync();
                try{
                    thumb=await Task.Run(()=>ReadImage(path,96));
                    var update=PropertyChanged;
                    if(update!=null){update(this,new PropertyChangedEventArgs("Thumb"));update(this,new PropertyChangedEventArgs("Symbol"));}
                }finally{slots.Release();}
            }
        }
        static BitmapImage ReadImage(string file,int edge){
            try{
                using(var s=File.OpenRead(file)){
                    if(s.Length>67108864)return null;
                    var image=new BitmapImage();
                    image.BeginInit();image.StreamSource=s;image.CacheOption=BitmapCacheOption.OnLoad;
                    image.DecodePixelWidth=edge;image.EndInit();image.Freeze();return image;
                }
            }catch(Exception){return null;}
        }
        internal readonly Window view;
        readonly List<Entry> all=new List<Entry>();
        readonly ComboBox source;
        readonly ListBox files;
        readonly TextBox query;
        readonly string root;
        string folder="";
        CatalogRecord choice;
        int generation;
        static string L(string ru,string en){return EditorText.English?en:ru;}
        T E<T>(string name)where T:class{return (T)view.FindName(name);}
        internal AssetBrowser(Window owner,CatalogRecord[] records,string project){
            using(var stream=Assembly.GetExecutingAssembly().GetManifestResourceStream("AssetBrowser.xaml"))
                view=(Window)XamlReader.Load(stream);
            EditorText.Apply(view);view.Owner=owner;view.Title=L("Ресурсы","Resources");
            source=E<ComboBox>("Source");files=E<ListBox>("Files");query=E<TextBox>("Query");
            E<TextBlock>("QueryLabel").Text=L("Имя, ID или путь","Name, ID or path");
            E<Button>("Up").ToolTip=L("На уровень выше","Parent folder");
            E<Button>("Copy").Content=L("Копировать путь","Copy path");
            E<Button>("Reset").ToolTip=L("Сбросить поиск","Clear search");
            foreach(var r in records){
                var seen=new HashSet<string>();
                foreach(var asset in new[]{r.source,r.prefab}.Concat(r.prefabVariants??new GameAsset[0])){
                    if(asset==null || String.IsNullOrEmpty(asset.asset) || !seen.Add(asset.asset))continue;
                    all.Add(new Entry{path=asset.asset.Replace('\\','/'),record=r,asset=asset});
                }
            }
            root=String.IsNullOrEmpty(project)?null:Path.GetFullPath(project);
            var modes=new List<string>{L("Ресурсы SvS","SvS assets"),L("Все записи","All records")};
            if(root!=null && Directory.Exists(root))modes.Add(L("Файлы проекта","Project files"));
            source.ItemsSource=modes.ToArray();
            source.SelectionChanged+=delegate{folder="";query.Clear();Refresh();};
            query.TextChanged+=delegate{Refresh();};
            files.SelectionChanged+=delegate{Describe();};
            files.MouseDoubleClick+=delegate(object sender,MouseButtonEventArgs e){if(ItemsControl.ContainerFromElement(files,e.OriginalSource as DependencyObject)!=null)Open();};
            E<Button>("Copy").Click+=delegate{
                var row=files.SelectedItem as Entry;if(row==null)return;
                try{Clipboard.SetText(row.path);}catch(Exception e){E<TextBlock>("Note").Text=e.Message;}
            };
            E<Button>("Reset").Click+=delegate{query.Clear();query.Focus();};
            E<Button>("Up").Click+=delegate{Up();};
            E<Button>("Open").Click+=delegate{Open();};
            view.PreviewKeyDown+=delegate(object sender,KeyEventArgs e){
                if(e.Key==Key.Escape){view.Close();e.Handled=true;}
                if(e.Key==Key.Back && files.IsKeyboardFocusWithin){Up();e.Handled=true;}
                if(e.Key==Key.Enter && (files.IsKeyboardFocusWithin || query.IsKeyboardFocused)){Open();e.Handled=true;}
            };
            view.Closed+=delegate{generation++;};
            RowActions.Bind(files,E<Button>("Open"),E<Button>("Copy"));
            source.SelectedIndex=0;
        }
        void Describe(){
            var row=files.SelectedItem as Entry;
            E<Image>("Preview").Source=row==null?null:row.Thumb;
            E<TextBlock>("Glyph").Text=row==null?"":row.Symbol;
            E<TextBlock>("Name").Text=row==null?"":row.Label;
            E<TextBlock>("Info").Text=row==null?"":row.asset==null?row.Detail:row.record.Category+"\n"+row.asset.bundle+"\nPathID "+row.asset.pathID;
            E<TextBlock>("Note").Text=row==null?"":row.path;
            E<Button>("Copy").IsEnabled=row!=null;
            E<Button>("Open").IsEnabled=row!=null;
            E<Button>("Open").Content=row==null || row.folder?L("Открыть","Open"):row.disk?L("В проводнике","Show in folder"):L("К карточке","Open record");
            if(row!=null && row.disk && !row.folder)Preview(row);
        }
        async void Preview(Entry row){
            if(!new[]{".jpg",".jpeg",".png",".bmp",".gif"}.Contains(Path.GetExtension(row.path).ToLowerInvariant()))return;
            await slots.WaitAsync();
            try{
                if(!view.IsVisible || row!=files.SelectedItem)return;
                E<TextBlock>("Glyph").Text=L("Загрузка…","Loading…");
                var result=await Task.Run(()=>ReadImage(row.path,1024));
                if(result==null && files.SelectedItem==row) E<TextBlock>("Glyph").Text=L("Нет просмотра","No preview");
                if(result!=null && files.SelectedItem==row){E<Image>("Preview").Source=result;E<TextBlock>("Glyph").Text="";}
            }finally{slots.Release();}
        }
        void Open(){
            var row=files.SelectedItem as Entry;
            if(row==null)return;
            if(row.folder){folder=row.path;query.Clear();Refresh();}
            else if(row.disk){
                try{System.Diagnostics.Process.Start("explorer.exe","/select,"+StatusScreen.Argument(row.path));}
                catch(Exception e){E<TextBlock>("Note").Text=e.Message;}
            }else{choice=row.record;view.Close();}
        }
        void Up(){
            if(folder.Length==0)return;
            folder=source.SelectedIndex==2?(Path.GetDirectoryName(folder)??""):folder.Substring(0,Math.Max(0,folder.LastIndexOf('/')));
            if(folder==root)folder="";
            query.Clear();Refresh();
        }
        static List<Entry> Local(string dir){
            var rows=new List<Entry>();
            foreach(var f in new DirectoryInfo(dir).EnumerateFileSystemInfos()){
                if((f.Attributes&FileAttributes.ReparsePoint)!=0)continue;
                var file=f as FileInfo;
                rows.Add(new Entry{disk=true,path=f.FullName,folder=file==null,description=file==null?f.FullName:ModDisplay.Size(file.Length)});
            }
            return rows;
        }
        async void Refresh(){
            int request=++generation;
            int mode=source.SelectedIndex;
            string term=query.Text.Trim();
            Func<string,bool> match=s=>s!=null && s.IndexOf(term,StringComparison.OrdinalIgnoreCase)>=0;
            E<Button>("Up").IsEnabled=folder.Length>0;
            E<TextBlock>("Breadcrumb").Text=folder.Length==0?(mode==2?root:"/"):folder;
            IEnumerable<Entry> values;
            if(mode==2){
                string dir=folder.Length==0?root:folder;
                files.ItemsSource=null;
                try{values=(await Task.Run(()=>Local(dir))).Where(v=>match(v.Label));}
                catch(Exception e){if(request==generation)E<TextBlock>("Note").Text=e.Message;return;}
                if(request!=generation)return;
            }else{
                string prefix=folder.Length==0?"":folder+"/";
                values=all.Where(r=>r.path.StartsWith(prefix,StringComparison.OrdinalIgnoreCase));
                if(term.Length>0)values=values.Where(r=>match(r.Label)||match(r.path)||match(r.asset.bundle)||match(r.asset.pathID)||(r.record.aliases??new string[0]).Any(match));
                if(mode==1)values=values.GroupBy(r=>r.record).Select(g=>g.First());
                else if(term.Length==0){
                    var folders=values.Select(v=>v.path.IndexOf('/',prefix.Length)<0?null:v.path.Substring(0,v.path.IndexOf('/',prefix.Length)))
                        .Where(v=>v!=null).Distinct().Select(v=>new Entry{path=v,folder=true});
                    values=folders.Concat(values.Where(v=>v.path.IndexOf('/',prefix.Length)<0));
                }
            }
            var entries=values.OrderByDescending(r=>r.folder).ThenBy(r=>r.Label).ToArray();
            files.ItemsSource=entries;files.SelectedIndex=entries.Length>0?0:-1;
            E<TextBlock>("Total").Text=entries.Length.ToString();Describe();
        }
        internal void ShowPalette(SceneDrag drag){
            drag.Source(files,delegate{var entry=files.SelectedItem as Entry;return entry==null?null:entry.record;});
            source.SelectedIndex=1;
            view.Title=L("Перетащите ресурс на карту","Drag a resource onto the map");
            view.Width=630;view.Height=510;
            view.WindowStartupLocation=WindowStartupLocation.Manual;
            view.Left=view.Owner.Left-140;
            view.Top=view.Owner.Top+54;
            view.Show();
        }
        internal CatalogRecord Choose(){view.ShowDialog();return choice;}
    }
}

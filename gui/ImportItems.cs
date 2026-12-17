using System;
using System.IO;
using System.Collections.Generic;
using System.Windows.Media.Imaging;
using System.Linq;
using System.Reflection;
using System.Text;
using System.Threading.Tasks;
using System.Web.Script.Serialization;
using System.Windows;
using System.Windows.Automation;
using System.Windows.Controls;
using System.Windows.Markup;

namespace Svs.ModManager {
    internal sealed partial class CrossGame {
        static string ItemCategory(int kind){
            switch(kind){
                case 0:return L("Оружие","Weapons");
                case 1:return L("Браслеты","Bangles");
                case 2:return L("Украшения","Ornaments");
                case 3:return L("Костюмы","Outfits");
                case 4:return L("Аксессуары","Accessories");
                case 5:return L("Костюмы HDD","HDD outfits");
                case 6:case 7:case 8:case 9:case 10:return L("Модули HDD","HDD parts");
                default:return L("Предметы","Items");
            }
        }

        sealed class ItemIndex {
            public DonorItem[] items {get;set;}
            public Dictionary<string,string> icons {get;set;}
        }

        sealed class DonorItem {
            public int id {get;set;}
            public int kind {get;set;}
            public string name {get;set;}
            public string description {get;set;}
            public int limit {get;set;}
            public long buy {get;set;}
            public long sell {get;set;}
            public int[] owners {get;set;}
            public string archive {get;set;}
            public string table {get;set;}
            public int record {get;set;}
            public int ordinal {get;set;}
            public bool dlc {get;set;}
            public string mesh {get;set;}
            public int? meshId {get;set;}
            public string meshArchive {get;set;}
            public int? colour {get;set;}
            public int icon {get;set;}
            public string Category {get{return ItemCategory(kind);}}
            public string Origin {get{return dlc?"DLC":"—";}}
        }

        sealed class ItemBrowser {
            readonly CrossGame host;
            readonly Window dialog;
            readonly ListView items;
            readonly TextBox query;
            readonly ComboBox scope,category;
            readonly int game;
            readonly string folder,script;
            readonly Dictionary<string,BitmapImage> icons=new Dictionary<string,BitmapImage>();
            DonorItem[] all;
            DonorItem current;
            ImageSourceSession session;
            bool closed,reading;
            int generation;

            T UI<T>(string key) where T:class{return (T)dialog.FindName("Item"+key);}
            void Text(string key,string value){UI<TextBlock>(key).Text=value??"";}

            internal ItemBrowser(CrossGame owner){
                host=owner;
                game=owner.title.SelectedIndex+1;
                folder=owner.SourcePath(game);
                script=Path.GetDirectoryName(owner.gmrScript);
                using(var stream=Assembly.GetExecutingAssembly().GetManifestResourceStream("ImportItems.xaml"))
                    dialog=(Window)XamlReader.Load(stream);
                dialog.Owner=owner.w;
                dialog.MaxWidth=SystemParameters.WorkArea.Width;dialog.MaxHeight=SystemParameters.WorkArea.Height;
                dialog.Title=L("Каталог предметов","Item catalogue")+" · "+owner.title.SelectedItem;
                Text("Heading",dialog.Title);
                items=UI<ListView>("List");query=UI<TextBox>("Query");
                scope=UI<ComboBox>("Scope");category=UI<ComboBox>("Kind");
                UI<Label>("Hint").Content=L("Имя или ID","Name or ID");
                var columns=((GridView)items.View).Columns;
                columns[1].Header=L("Название","Name");columns[2].Header=L("Категория","Category");
                category.ItemsSource=new[]{L("Все категории","All categories")}.Concat(Enumerable.Range(0,12).Select(ItemCategory).Distinct()).ToArray();
                scope.ItemsSource=new[]{L("Игра и DLC","Base and DLC"),L("Основная игра","Base game"),"DLC"};
                category.SelectedIndex=0;
                scope.SelectedIndex=Math.Max(0,owner.scope.SelectedIndex);
                AutomationProperties.SetName(items,dialog.Title);
                AutomationProperties.SetName(scope,L("Источник","Source"));
                AutomationProperties.SetName(category,L("Категория","Category"));
                UI<Button>("Back").Content=L("← Назад","← Back");
                UI<Button>("Copy").Content=L("Копировать ID","Copy ID");
                UI<Button>("Open").Content=L("Открыть в 3D","View in 3D");
                UI<Button>("Open").Click+=delegate{Open();};
                items.MouseDoubleClick+=delegate{Open();};
                UI<Button>("Copy").Click+=delegate{
                    if(current!=null)try{Clipboard.SetText(current.id.ToString());}
                    catch(System.Runtime.InteropServices.ExternalException ex){Text("Count",ex.Message);}
                };
                items.SelectionChanged+=delegate{ShowItem();};
                query.TextChanged+=delegate{Filter();};
                category.SelectionChanged+=delegate{Filter();};
                scope.SelectionChanged+=delegate{Filter();};
                dialog.Closed+=delegate{closed=true;if(session!=null)session.Dispose();};
                dialog.Loaded+=async delegate{
                    query.Focus();
                    Text("Count",L("Читаем таблицы предметов…","Reading item tables…"));
                    try{
                        var start=EditorRuntime.Command(host.pythonExe,Path.Combine(script,"donor_items.py"),
                            StatusScreen.Argument(folder)+" "+StatusScreen.Argument(host.cli),true);
                        session=new ImageSourceSession(start);
                        var header=await session.Header();
                        if(closed)return;
                        var result=await Task.Run(()=>new JavaScriptSerializer{MaxJsonLength=32*1024*1024}.Deserialize<ItemIndex>(header));
                        if(closed)return;
                        foreach(var pair in result.icons){
                            using(var input=new MemoryStream(Convert.FromBase64String(pair.Value))){
                                var icon=new BitmapImage();
                                icon.BeginInit();icon.StreamSource=input;icon.CacheOption=BitmapCacheOption.OnLoad;
                                icon.EndInit();icon.Freeze();
                                icons[pair.Key]=icon;
                            }
                        }
                        all=result.items;
                        Filter();
                    }catch(Exception e){if(!closed)Text("Count",e.GetBaseException().Message);}
                };
                ShowItem();
            }

            internal void Show(){dialog.ShowDialog();}

            void Filter(){
                if(all==null)return;
                string term=query.Text.Trim();
                int id;
                bool numeric=Int32.TryParse(term.TrimStart('#'),out id);
                var view=all.Where(i=>(scope.SelectedIndex==0 || i.dlc==(scope.SelectedIndex==2)) &&
                    (category.SelectedIndex==0 || i.Category==(string)category.SelectedItem) &&
                    (numeric?i.id==id:i.name.IndexOf(term,StringComparison.OrdinalIgnoreCase)>=0)).ToArray();
                items.ItemsSource=view;
                if(view.Length>0){items.SelectedIndex=0;items.ScrollIntoView(view[0]);}
                Text("Count",L("Найдено ","Found ")+view.Length+" / "+all.Length);
            }

            void ShowItem(){
                current=items.SelectedItem as DonorItem;
                generation++;
                UI<Image>("Picture").Source=UI<Image>("Icon").Source=null;
                foreach(string key in new[]{"Name","Type","Description","Stats","Source","Caption","Symbol"})Text(key,"");
                UI<Button>("Open").IsEnabled=current!=null && current.mesh!=null;
                UI<Button>("Copy").IsEnabled=current!=null;
                if(current==null)return;
                var i=current;
                Text("Name",i.name+"  #"+i.id);
                Text("Type",i.Category+"   ·   "+(i.dlc?"DLC":L("Основная игра","Base game")));
                Text("Description",i.description);
                Text("Stats",L("Покупка ","Buy ")+i.buy+"     "+L("Продажа ","Sell ")+i.sell+"     "+L("Лимит ","Limit ")+i.limit+
                    (i.owners.Length==0?"":"\n"+L("Герои по ID  #","Character IDs  #")+String.Join(", #",i.owners))+
                    (i.mesh==null?"\n"+L("Отдельная модель не найдена","No standalone model found"):"\n"+L("Вариант текстур ","Texture set ")+i.colour));
                Text("Source",i.table+"  #"+i.record+"   ·   "+L("Строка ","Row ")+(i.ordinal+1)+"\n"+i.archive+
                    (i.mesh==null?"":"\n\n"+i.mesh+"  #"+i.meshId+"\n"+i.meshArchive));
                Text("Symbol",i.kind==0?"\uE735":i.kind==3?"\uE7EE":i.kind==4?"\uE734":"\uE7B8");
                BitmapImage icon;
                icons.TryGetValue(i.icon.ToString(),out icon);
                UI<Image>("Icon").Source=icon;
                UI<Image>("Icon").ToolTip=icon==null?null:"window/icon01.tid  #"+i.icon;
                if(i.mesh==null && icon!=null){Text("Symbol","");UI<Image>("Picture").Source=icon;}
                Text("Caption",i.mesh!=null?L("Миниатюра модели","Model thumbnail"):icon!=null?
                    L("Игровой значок · ","Game icon · ")+"window/icon01.tid  #"+i.icon:
                    L("Условный значок · картинка не найдена","Placeholder · picture not found"));
                ReadPictures();
            }

            async void ReadPictures(){
                if(reading)return;
                reading=true;
                try{
                    while(!closed && current!=null && current.mesh!=null){
                        int version=generation;
                        await Task.Delay(140);
                        if(closed)return;
                        if(generation!=version)continue;
                        try{
                            var bitmap=await session.Read(new Row{Archive=current.archive,Name=current.table,Index=current.ordinal.ToString()},96);
                            if(!closed && generation==version){Text("Symbol","");UI<Image>("Picture").Source=bitmap;}
                        }catch(Exception e){if(!closed && generation==version)Text("Caption",e.GetBaseException().Message);}
                        if(generation==version)return;
                    }
                }finally{reading=false;}
            }

            void Open(){
                var i=current;
                if(i==null || i.mesh==null)return;
                string encoded=Convert.ToBase64String(Encoding.UTF8.GetBytes(i.archive)).Replace('/','_').Replace('+','-');
                var file=new GameAsset{asset="@item/"+game+"/"+i.ordinal+"/"+encoded+"/"+i.table,bundle=i.meshArchive,pathID=i.meshId.ToString()};
                var record=new CatalogRecord{kind="resource",name=i.name,en=i.name,prefab=file};
                ModelPreview.ShowSource(dialog,host.pythonExe,Path.Combine(script,"rebirth_preview.py"),folder,record,host.cli);
            }
        }
    }
}

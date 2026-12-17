using System;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using System.Web.Script.Serialization;
using System.Windows;
using System.Windows.Controls;
using System.Windows.Media;
using System.Windows.Media.Imaging;
using System.Security.Cryptography;

namespace Svs.ModManager {
    internal sealed partial class ModsPage {
        internal sealed class CardInfo {
            public string author="",description="";
            public string category="";
            public string[] tags=new string[0],groups=new string[0];
            public string[] gallery=new string[0];
            [ScriptIgnore] public string Search {get{return author+" "+description+" "+String.Join(" ",Labels);}}
            [ScriptIgnore] public IEnumerable<string> Labels {get{
                if(category.Length>0)yield return M("Категория · ","Category · ")+category;
                foreach(var tag in tags)yield return "#"+tag;
                foreach(var group in groups)yield return M("Группа · ","Group · ")+group;
            }}
            internal bool broken;
        }
        static string M(string ru,string en){return EditorText.English?en:ru;}
        static string CardFile(string root,string id){return Path.Combine(root,"studio-cards",ModEntry.Hash(id)+".json");}
        internal static CardInfo ReadCard(string root,string id){
            string path=CardFile(root,id);
            if(!File.Exists(path))return new CardInfo();
            try{
                if(new FileInfo(path).Length>131072)throw new InvalidDataException();
                var doc=new JavaScriptSerializer().Deserialize<CardInfo>(File.ReadAllText(path));
                if(doc.gallery.Length>12 || doc.gallery.Any(x=>x.Length!=64||!x.All(Uri.IsHexDigit)) ||
                    doc.category.Length>64 || doc.tags.Length>24 || doc.groups.Length>24 ||
                    doc.tags.Concat(doc.groups).Any(x=>String.IsNullOrWhiteSpace(x)||x.Length>64) || doc.author.Length>120 || doc.description.Length>6000)throw new InvalidDataException();
                return doc;
            }catch(Exception){return new CardInfo{broken=true};}
        }
        static void SaveFile(string path,byte[] data){
            Directory.CreateDirectory(Path.GetDirectoryName(path));
            string temp=path+"."+Guid.NewGuid().ToString("N");
            try{
                File.WriteAllBytes(temp,data);
                if(File.Exists(path))File.Replace(temp,path,null);
                else File.Move(temp,path);
            }finally{if(File.Exists(temp))File.Delete(temp);}
        }
        static string PictureKey(byte[] bytes){
            using(var sha=SHA256.Create())return BitConverter.ToString(sha.ComputeHash(bytes)).Replace("-","");
        }
        static byte[] GalleryPicture(string path){
            var png=new PngBitmapEncoder();
            png.Frames.Add(BitmapFrame.Create(ModEntry.Load(path,1600)));
            using(var stream=new MemoryStream()){png.Save(stream);return stream.ToArray();}
        }
        static void SaveCard(string store,string id,CardInfo doc,Dictionary<string,byte[]> pending){
            string path=CardFile(store,id);
            foreach(string k in doc.gallery){
                byte[] bytes;if(!pending.TryGetValue(k,out bytes))continue;
                if(PictureKey(bytes)!=k)throw new InvalidDataException("SHA-256");
                string file=Path.Combine(Path.GetDirectoryName(path),k+".png");
                if(!File.Exists(file) || new FileInfo(file).Length!=bytes.Length || PictureKey(File.ReadAllBytes(file))!=k)SaveFile(file,bytes);
            }
            SaveFile(path,System.Text.Encoding.UTF8.GetBytes(new JavaScriptSerializer().Serialize(doc)));
        }
        static string[] Terms(string raw){
            var terms=raw.Split(',',';').Select(x=>x.Trim().TrimStart('#').Trim()).Where(x=>x.Length!=0).Distinct(StringComparer.OrdinalIgnoreCase).ToArray();
            if(terms.Length>24 || terms.Any(x=>x.Length>64))throw new InvalidDataException(M("До 24 значений по 64 знака.","Up to 24 values of 64 characters each."));
            return terms;
        }
        bool labelsBusy;
        void RefreshLabels(){
            var box=UI<ComboBox>("Labels");
            string old=box.SelectedItem as string;
            labelsBusy=true;
            try{
                var options=new[]{M("Все категории и группы","All categories and groups")}.Concat(
                    data.packages.SelectMany(r=>r.card.Labels).Distinct(StringComparer.OrdinalIgnoreCase).OrderBy(l=>l)).ToList();
                box.ItemsSource=options;box.SelectedIndex=Math.Max(0,options.IndexOf(old));
            }finally{labelsBusy=false;}
        }
        void InitCard(){
            UI<ComboBox>("Labels").SelectionChanged+=delegate{if(!labelsBusy && !busy)Filter();};
            UI<Button>("Card").Content=M("Карточка","Details");
            On("Card",delegate{
                if(selected==null || busy)return;
                try{
                    var id=selected.id;
                    if(!EditCard(window,store,selected))return;
                    foreach(var r in data.packages.Where(x=>x.id==id)){r.card=ReadCard(store,id);r.CardAuthor=r.card.author;}
                    RefreshLabels();Filter();Preview();
                }catch(Exception ex){Status("error",ex.GetBaseException().Message);}
            });
        }
        static bool EditCard(Window owner,string store,ModEntry row){
            var card=ReadCard(store,row.id);
            if(card.broken)throw new InvalidDataException(CardFile(store,row.id));
            var root=new DockPanel{Margin=new Thickness(16)};
            var win=new Window{Owner=owner,Title=row.Title+" · "+row.version,Content=root,Width=812,Height=580,
                MinWidth=590,MinHeight=420,WindowStartupLocation=WindowStartupLocation.CenterOwner};
            win.SetResourceReference(Control.BackgroundProperty,"MenuPaper");
            win.SetResourceReference(Control.ForegroundProperty,"Ink");
            var bottom=new WrapPanel{HorizontalAlignment=HorizontalAlignment.Right};
            DockPanel.SetDock(bottom,Dock.Bottom);root.Children.Add(bottom);
            Func<Panel,string,Button> button=(host,title)=>{
                var b=new Button{Content=title,Margin=new Thickness(3),Padding=new Thickness(10,4,10,4)};
                host.Children.Add(b);return b;
            };
            var back=button(bottom,M("Назад","Back"));back.IsCancel=true;
            var save=button(bottom,M("Сохранить","Save"));
            var left=new StackPanel{Width=268,Margin=new Thickness(0,0,14,0)};
            var scroll=new ScrollViewer{Content=left,VerticalScrollBarVisibility=ScrollBarVisibility.Auto};
            DockPanel.SetDock(scroll,Dock.Left);root.Children.Add(scroll);
            left.Children.Add(new TextBlock{Text=row.Title,TextWrapping=TextWrapping.Wrap,FontSize=21,FontWeight=FontWeights.SemiBold});
            left.Children.Add(new TextBlock{Text=row.id+"  ·  "+row.version,TextWrapping=TextWrapping.Wrap});
            Func<string,string,int,TextBox> field=(title,value,len)=>{
                left.Children.Add(new TextBlock{Text=title,Margin=new Thickness(0,10,0,4)});
                var box=new TextBox{MaxLength=len,Text=value};
                left.Children.Add(box);return box;
            };
            var author=field(M("Автор","Author"),card.author,120);
            var description=field(M("Описание","Description"),card.description,6000);
            description.AcceptsReturn=true;description.TextWrapping=TextWrapping.Wrap;
            description.Height=154;description.VerticalScrollBarVisibility=ScrollBarVisibility.Auto;
            var category=field(M("Категория","Category"),card.category,64);
            var tags=field(M("Теги через запятую","Comma-separated tags"),String.Join(", ",card.tags),1600);
            var groups=field(M("Группы через запятую","Comma-separated groups"),String.Join(", ",card.groups),1600);
            var note=new TextBlock{TextWrapping=TextWrapping.Wrap,Margin=new Thickness(0,10,0,0)};left.Children.Add(note);
            var gallery=new DockPanel();root.Children.Add(gallery);
            var tools=new WrapPanel{HorizontalAlignment=HorizontalAlignment.Center};DockPanel.SetDock(tools,Dock.Bottom);gallery.Children.Add(tools);
            var prev=button(tools,"←");var next=button(tools,"→");
            var add=button(tools,M("Добавить фото","Add image"));var remove=button(tools,M("Убрать","Remove"));
            var image=new Image{Stretch=Stretch.Uniform,Margin=new Thickness(6)};gallery.Children.Add(image);
            var keys=card.gallery.ToList();var pending=new Dictionary<string,byte[]>();int at=0;
            Action draw=()=>{
                prev.IsEnabled=next.IsEnabled=keys.Count>1;remove.IsEnabled=keys.Count!=0;add.IsEnabled=keys.Count<12;
                image.Source=null;
                if(keys.Count==0){image.Source=row.Preview;note.Text=M("Нет фото. Показан значок мода.","No gallery images. Showing the mod icon.");return;}
                string key=keys[at];byte[] bytes;
                try{
                    if(!pending.TryGetValue(key,out bytes)){
                        var file=Path.Combine(Path.GetDirectoryName(CardFile(store,row.id)),key+".png");
                        if(new FileInfo(file).Length>16*1024*1024)throw new InvalidDataException("16 MB");
                        bytes=File.ReadAllBytes(file);
                    }
                    if(PictureKey(bytes)!=key)throw new InvalidDataException("SHA-256");
                    using(var s=new MemoryStream(bytes))image.Source=BitmapFrame.Create(s,BitmapCreateOptions.None,BitmapCacheOption.OnLoad);
                    note.Text=M("Галерея","Gallery")+"  "+(at+1)+" / "+keys.Count;
                }catch(Exception e){note.Text=e.GetBaseException().Message;}
            };
            prev.Click+=delegate{at=(at+keys.Count-1)%keys.Count;draw();};
            next.Click+=delegate{at=(at+1)%keys.Count;draw();};
            remove.Click+=delegate{keys.RemoveAt(at);at=Math.Max(0,Math.Min(at,keys.Count-1));draw();};
            add.Click+=delegate{
                var picker=new Microsoft.Win32.OpenFileDialog{Filter="PNG, JPEG, BMP|*.png;*.jpg;*.jpeg;*.bmp",Multiselect=true};
                if(picker.ShowDialog(win)!=true)return;
                try{
                    foreach(var file in picker.FileNames.Take(12-keys.Count)){
                        byte[] bytes=GalleryPicture(file);string key=PictureKey(bytes);
                        if(!keys.Contains(key)){keys.Add(key);pending[key]=bytes;}
                        at=keys.IndexOf(key);
                    }
                    draw();
                }catch(Exception ex){draw();note.Text=ex.GetBaseException().Message;}
            };
            save.Click+=delegate{
                try{
                    card.author=author.Text.Trim();card.description=description.Text.Trim();card.gallery=keys.ToArray();
                    card.category=category.Text.Trim();card.tags=Terms(tags.Text);card.groups=Terms(groups.Text);
                    SaveCard(store,row.id,card,pending);win.DialogResult=true;
                }catch(Exception ex){note.Text=ex.GetBaseException().Message;}
            };
            draw();return win.ShowDialog()==true;
        }
    }
}

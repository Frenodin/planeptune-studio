using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.IO;
using System.Linq;
using System.Reflection;
using System.Text;
using System.Threading;
using System.Threading.Tasks;
using System.Web.Script.Serialization;
using System.Windows;
using System.Windows.Automation;
using System.Windows.Controls;
using System.Windows.Input;
using System.Windows.Markup;
using System.Windows.Media.Imaging;
using System.Windows.Threading;

namespace Svs.ModManager {
    internal sealed partial class CrossGame {
        sealed class PinnedModel {
            public string Folder;
            public Row Selection;
        }
        readonly Dictionary<int,PinnedModel> poseModels=new Dictionary<int,PinnedModel>();
        readonly string poseGameRoot;
        Row ModelForMotion(int game){
            PinnedModel item;
            return poseModels.TryGetValue(game,out item) &&
                   String.Equals(item.Folder,SourcePath(game),StringComparison.OrdinalIgnoreCase)?item.Selection:null;
        }
        void PinModel(int game,Row row){
            if(row==null)return;
            poseModels[game]=new PinnedModel{Folder=SourcePath(game),Selection=row};
        }
        static string ModelTitle(Row selection){
            return Path.GetFileNameWithoutExtension(selection.Name.Split('#')[0])+" · #"+selection.Index;
        }
        void SetPinButton(Button button,int game,Row candidate,bool allow){
            button.Visibility=allow?Visibility.Visible:Visibility.Collapsed;
            if(!allow)return;
            var current=ModelForMotion(game);
            bool same=current!=null && current.Name==candidate.Name && current.Index==candidate.Index &&
                current.Archive==candidate.Archive;
            button.Content=same?L("✓ Для анимации","✓ Animation model"):L("Для анимации","Use for motion");
            button.ToolTip=L("Затем выберите клип в этой игре и откройте «Дорожки движения».",
                "Then select a clip from this game and open Motion tracks.")+
                (current==null?"":"\n"+L("Сейчас выбрана ","Selected ")+current.Name);
        }
        static object SourceRef(Row row){
            return new {archive=row.Archive,name=row.Name,index=Int32.Parse(row.Index)};
        }
        void ShowPairedMotion(Window parent,Row model,Row clip,int game,string member,int frame){
            var request=new {game=game,mesh=SourceRef(model),motion=SourceRef(clip),svs=poseGameRoot,member=member,frame=frame};
            string json=new JavaScriptSerializer().Serialize(request);
            string key=Convert.ToBase64String(Encoding.UTF8.GetBytes(json)).Replace('/','_').Replace('+','-');
            var file=new GameAsset{asset="@pose/"+key,bundle=clip.Archive,pathID=clip.Index};
            string name=ModelTitle(model)+"  ·  "+(member??Path.GetFileName(clip.Name));
            var record=new CatalogRecord{kind="resource",name=name,en=name,prefab=file,prefabVariants=new GameAsset[0]};
            ModelPreview.ShowSource(parent,pythonExe,Path.Combine(Path.GetDirectoryName(gmrScript),"rebirth_preview.py"),SourcePath(game),record,cli);
        }
        static bool UnityGame(int game){return game==6 || game==7 || game==18 || game==19;}
        static bool SwitchStartup(string path){
            return path=="data/managed/metadata/global-metadata.dat" || path=="data/level0" || path=="data/globalgamemanagers" ||
                   path=="data/resources/unity default resources" || path=="data/resources/unity_builtin_extra";
        }
        bool CanOpenPackage(Row row){
            if(row==null || sourceRows!=null)return false;
            string path=KeyPath(row);
            int game=title.SelectedIndex+1;
            if(game==13)return path.EndsWith(".uasset") || path.EndsWith(".umap") ||
                path=="cyberdimensionneptunia4goddessesonline/assetregistry.bin";
            if(game==6 || game==7)return row.Archive.EndsWith(".bundle",StringComparison.OrdinalIgnoreCase) || path=="data.unity3d" ||
                path=="resources/unity default resources" || path=="resources/unity_builtin_extra";
            return game==18 && SwitchStartup(path) || (game==18 || game==19) && (path.EndsWith(".bundle") ||
                System.Text.RegularExpressions.Regex.IsMatch(path,@"^data/(?:globalgamemanagers|resources|sharedassets\d+)\.assets$"));
        }
        void ShowPackage(){
            Row row=list.SelectedItem as Row;
            if(!CanOpenPackage(row))return;
            timer.Stop();
            try {using(var viewer=new PackageInspector(this,row,title.SelectedIndex+1)){viewer.Show();}}
            catch(Exception e){MessageBox.Show(w,e.GetBaseException().Message,L("Содержимое пакета","Package contents"),MessageBoxButton.OK,MessageBoxImage.Warning);}
        }

        void OpenIndexedModel(Window parent,int game,Row row){
            string archive=Convert.ToBase64String(Encoding.UTF8.GetBytes(row.Archive)).Replace('/','_').Replace('+','-');
            var file=new GameAsset{asset="@file/"+game+"/"+row.Index+"/"+archive+"/"+row.Name,bundle=row.Archive,pathID=row.Index};
            var record=ModelRecord(row,game,file,null,null);
            ModelPreview.ShowSource(parent,pythonExe,Path.Combine(Path.GetDirectoryName(gmrScript),"rebirth_preview.py"),SourcePath(game),record,cli);
        }

        // One reader owns the package. A switch of type never opens a second copy.
        sealed class PackageReader : IDisposable {
            readonly Process process;
            readonly Task<string> errors;
            readonly SemaphoreSlim gate=new SemaphoreSlim(1);
            readonly CancellationTokenSource stop=new CancellationTokenSource();
            readonly CancellationToken lifetime;
            readonly JavaScriptSerializer json=new JavaScriptSerializer{MaxJsonLength=96*1024*1024};
            public PackageReader(ProcessStartInfo start){
                lifetime=stop.Token;process=Process.Start(start);
                errors=process.StandardError.ReadToEndAsync();
            }
            public async Task<T> Read<T>(string query,Func<List<string>,T> decode,CancellationToken cancel){
                await gate.WaitAsync(cancel);
                try {
                    // Once the request has been sent, consume the whole response even
                    // if the row has changed. Otherwise the next #END is ambiguous.
                    return await Task.Run(()=>{
                        cancel.ThrowIfCancellationRequested();lifetime.ThrowIfCancellationRequested();
                        if(query!=null){
                            if(query.IndexOfAny(new[]{'\n','\r','\0'})>=0)throw new InvalidDataException("Package request");
                            byte[] data=Encoding.UTF8.GetBytes(query+"\n");
                            var input=process.StandardInput.BaseStream;
                            input.Write(data,0,data.Length);input.Flush();
                        }
                        var lines=new List<string>();
                        long size=0;
                        string error=null;
                        for(;;){
                            lifetime.ThrowIfCancellationRequested();
                            string line=process.StandardOutput.ReadLine();
                            if(line==null){
                                var msg=errors.GetAwaiter().GetResult().Trim().Split('\n').LastOrDefault();
                                throw new IOException(String.IsNullOrEmpty(msg)?L("Чтение пакета прервано.","Package reader stopped."):msg);
                            }
                            if(line=="#END")break;
                            size+=line.Length;
                            if(size>(192L<<20) || lines.Count>=1000000)error=L("Слишком много объектов в группе.","This group has too many objects.");
                            if(line.StartsWith("#ERROR\t",StringComparison.Ordinal))error=line.Substring(7);
                            if(error==null && !cancel.IsCancellationRequested)lines.Add(line);
                        }
                        cancel.ThrowIfCancellationRequested();
                        if(error!=null)throw new InvalidDataException(error);
                        return decode(lines);
                    },cancel);
                } finally { gate.Release(); }
            }
            public Task<T> Detail<T>(string query,CancellationToken token){
                return Read(query,lines=>json.Deserialize<T>(lines.Single()),token);
            }
            public void Dispose(){
                stop.Cancel();
                try{if(!process.HasExited)process.Kill();}catch(InvalidOperationException){}catch(System.ComponentModel.Win32Exception){}
                process.Dispose();stop.Dispose();
            }
        }

        sealed class PackageInspector : IDisposable {
            sealed class Kind {
                public string Key;
                public int Count;
                public override string ToString(){return Key+"   ·   "+Count.ToString("N0");}
            }
            sealed class Item {
                public string Name;
                public string Title {get;set;}
                public string Id {get;set;}
                public string Size {get;set;}
                public bool Image {get{return Name.EndsWith(".png",StringComparison.Ordinal);}}
            }
            sealed class Visit {
                public Row Root;
                public string Kind,Path,Query;
            }
            readonly Window dialog;
            readonly CrossGame owner;
            readonly int game;
            readonly ComboBox kinds;
            readonly ListView objects,fields;
            readonly TextBlock status,caption,total;
            readonly Button open,follow,up,copy,rig;
            readonly TextBox query,filter,details;
            readonly Image image;
            readonly ProgressBar busy;
            readonly Stack<Visit> history=new Stack<Visit>();
            readonly DispatcherTimer search=new DispatcherTimer{Interval=TimeSpan.FromMilliseconds(145)};
            readonly DispatcherTimer inspect=new DispatcherTimer{Interval=TimeSpan.FromMilliseconds(120)};
            readonly CancellationTokenSource close=new CancellationTokenSource();
            CancellationTokenSource change;
            PackageReader reader;
            Row root;
            Kind[] types;
            Item[] all=new Item[0];
            DataLine[] properties=new DataLine[0];
            bool updating,disposed;
            string KindName {get{return kinds.SelectedItem==null?"":((Kind)kinds.SelectedItem).Key;}}
            Item Current {get{return objects.SelectedItem as Item;}}
            T Find<T>(string key) where T:DependencyObject{return (T)dialog.FindName("Package"+key);}
            public PackageInspector(CrossGame parent, Row row,int number){
                owner=parent;root=row;game=number;
                using(var stream=Assembly.GetExecutingAssembly().GetManifestResourceStream("ImportPackage.xaml"))
                    dialog=(Window)XamlReader.Load(stream);
                dialog.Owner=parent.w;dialog.MaxWidth=SystemParameters.WorkArea.Width;dialog.MaxHeight=SystemParameters.WorkArea.Height;
                Find<Button>("Close").Content=L("← Закрыть","← Close");
                up=Find<Button>("Up"); up.Content=L("Назад","Back");up.ToolTip="Alt + ←";
                Find<Label>("Find").Content=L("Имя или #ID","Name or #ID");
                Find<Label>("Props").Content=L("Свойства","Properties");
                kinds=Find<ComboBox>("Kind");
                objects=Find<ListView>("List");fields=Find<ListView>("Fields");
                status=Find<TextBlock>("Status");caption=Find<TextBlock>("Name");total=Find<TextBlock>("Total");
                busy=Find<ProgressBar>("Reader");
                copy=Find<Button>("Copy");copy.Content=L("Копировать путь","Copy path");
                open=Find<Button>("Open");follow=Find<Button>("Follow");rig=Find<Button>("Rig");
                rig.Click+=delegate{
                    if(Current==null || rig.Visibility!=Visibility.Visible)return;
                    var item=new Row{Name=Current.Name,Archive=root.Archive,Index=root.Index,Role=KindName};
                    owner.PinModel(game,item);
                    owner.SetPinButton(rig,game,item,true);
                    status.Text=L("Выберите клип и откройте «Дорожки движения». Модель ","Select a clip and open Motion tracks. Model ")+ModelTitle(item);
                };
                image=Find<Image>("Image");details=Find<TextBox>("Details");
                query=Find<TextBox>("Query");filter=Find<TextBox>("Filter");
                var cols=((GridView)objects.View).Columns;
                cols[0].Header=L("Объект","Object");cols[1].Header=game==13?"Export":"PathID";cols[2].Header=L("Запись","Record size");
                objects.SizeChanged+=delegate{
                    ((GridView)objects.View).Columns[0].Width=Math.Max(132,objects.ActualWidth-316);
                };
                fields.SizeChanged+=delegate{
                    ((GridView)fields.View).Columns[1].Width=Math.Max(102,fields.ActualWidth-172);
                };
                cols=((GridView)fields.View).Columns;cols[0].Header=L("Тип","Type");cols[1].Header=L("Значение","Value");
                kinds.SelectionChanged+=async delegate{if(!updating && kinds.SelectedIndex>=0)await LoadType(null);};
                objects.SelectionChanged+=delegate{if(!updating)SelectObject();};
                objects.MouseDoubleClick+=delegate(object sender,MouseButtonEventArgs e){
                    if(ItemsControl.ContainerFromElement(objects,e.OriginalSource as DependencyObject)!=null)OpenSelected();
                };
                objects.PreviewKeyDown+=delegate(object sender,KeyEventArgs e){if(e.Key==Key.Enter){e.Handled=true;OpenSelected();}};
                query.TextChanged+=delegate{if(!updating){search.Stop();search.Start();}};
                filter.TextChanged+=delegate{if(!updating)FilterProperties();};
                kinds.SetValue(AutomationProperties.NameProperty,L("Тип объекта","Object type"));
                fields.SelectionChanged+=delegate{ShowProperty();};
                search.Tick+=delegate{search.Stop();FilterObjects(null);};
                inspect.Tick+=async delegate{inspect.Stop();await Inspect();};
                up.Click+=async delegate{await Back();};
                follow.Click+=async delegate{await Follow();};
                open.Click+=delegate{OpenSelected();};
                copy.Click+=delegate{
                    if(Current==null)return;
                    try{Clipboard.SetText(Current.Name);status.Text=L("Путь скопирован","Path copied");}
                    catch(System.Runtime.InteropServices.COMException ex){status.Text=ex.Message;}
                };
                dialog.PreviewKeyDown+=async delegate(object sender, KeyEventArgs e){
                    if(e.Key==Key.F && Keyboard.Modifiers==ModifierKeys.Control){e.Handled=true;query.Focus();query.SelectAll();}
                    if(e.SystemKey==Key.Left && Keyboard.Modifiers==ModifierKeys.Alt){e.Handled=true;await Back();}
                };
                dialog.ContentRendered+=Start;
            }
            string initialPath;
            public void Show(Window parent=null,string path=null){
                if(parent!=null)dialog.Owner=parent;
                initialPath=path;
                dialog.ShowDialog();
            }
            async void Start(object sender,EventArgs e){
                dialog.ContentRendered-=Start;
                await OpenRoot(new Visit{Root=root,Path=initialPath});
            }
            CancellationToken Next(){
                inspect.Stop();search.Stop();
                if(change!=null){change.Cancel();change.Dispose();}
                change=CancellationTokenSource.CreateLinkedTokenSource(close.Token);
                return change.Token;
            }
            static int Rank(Kind type){
                switch(type.Key){
                    case "PrefabVariant":return 0;
                    case "Mesh":case "StaticMesh":case "SkeletalMesh":return 1;
                    case "World":return 2;
                    case "Texture2D":case "TextureCube":case "Sprite":return 3;
                    case "AnimationClip":case "AnimSequence":case "AnimMontage":return 4;
                    case "Material":case "MaterialInstanceConstant":return 5;
                    case "DataTable":case "TextAsset":return 6;
                    default:return 7;
                }
            }
            void Working(bool value){
                busy.IsIndeterminate=value;busy.Visibility=value?Visibility.Visible:Visibility.Hidden;
            }
            void ShowError(Exception ex){
                status.Text=L("Не удалось прочитать объект","Could not read object")+" · "+ex.GetBaseException().Message;
                Working(false);
            }
            async Task OpenRoot(Visit target){
                var token=Next();
                try{
                    updating=true;up.IsEnabled=history.Count!=0;
                    if(root!=target.Root || reader==null){
                        if(reader!=null){reader.Dispose();reader=null;}
                        root=target.Root;
                        kinds.ItemsSource=null;objects.ItemsSource=null;all=new Item[0];
                        ClearItem();
                        Working(true);total.Text="";
                        status.Text=L("Чтение оглавления пакета…","Reading package index…");
                        dialog.Title=Find<TextBlock>("Heading").Text=L("Содержимое пакета","Package contents")+" · "+root.Name;
                        Find<TextBlock>("Heading").ToolTip=root.Name+"\n"+root.Archive;
                        var args=new[]{owner.SourcePath(game),owner.cli,game.ToString(),root.Archive,root.Name,root.Index,"--serve"};
                        var script=game==13?"donor_ue_preview.py":"donor_unity_preview.py";
                        var start=EditorRuntime.Command(owner.pythonExe,Path.Combine(Path.GetDirectoryName(owner.gmrScript),script),
                            String.Join(" ",args.Select(StatusScreen.Argument)),true);
                        reader=new PackageReader(start);
                        var group=await reader.Read(null,rows=>rows.Select(line=>{
                            var v=line.Split('\t');
                            if(v.Length!=3 || v[0]!="#TYPE")throw new InvalidDataException("Object type");
                            return new Kind{Key=v[1],Count=int.Parse(v[2])};
                        }).OrderBy(Rank).ThenBy(x=>x.Key,StringComparer.Ordinal).ToArray(),token);
                        if(token.IsCancellationRequested)return;
                        types=group;kinds.ItemsSource=types;
                        kinds.ToolTip=String.Format(L("{0:N0} типов · {1:N0} объектов","{0:N0} types · {1:N0} objects"),types.Length,types.Sum(x=>x.Count));
                        if(types.Length==0){status.Text=L("В пакете нет объектов.","No objects in this package.");Working(false);return;}
                    }
                    if(game==13 && target.Kind==null && !String.IsNullOrEmpty(target.Path)){
                        target.Kind=await reader.Detail<string>("#LOCATE\t"+target.Path,token);
                        if(token.IsCancellationRequested)return;
                    }
                    kinds.SelectedItem=types.FirstOrDefault(x=>x.Key==target.Kind)??types[0];
                    query.Text=target.Query??"";
                    updating=false;
                    await LoadType(target);
                }catch(Exception e){if(!token.IsCancellationRequested)ShowError(e);}
                finally{if(!token.IsCancellationRequested)updating=false;}
            }
            async Task LoadType(Visit target){
                string key=KindName;
                if(String.IsNullOrEmpty(key))return;
                var token=Next();
                try {
                    updating=true;
                    if(target==null)query.Clear();
                    all=new Item[0];objects.ItemsSource=null;ClearItem();
                    updating=false;
                    Working(true);
                    total.Text="";status.Text=L("Чтение списка","Reading list")+" · "+key;
                    int count=((Kind)kinds.SelectedItem).Count;
                    var entries=await reader.Read(key,lines=>{
                        if(lines.Count!=count)throw new InvalidDataException("Object count");
                        return lines.Select(line=>{
                            var v=line.Split('\t');
                            if(v.Length!=6 || v[0]!=root.Index || v[2]!=root.Archive)throw new InvalidDataException("Object reference");
                            var parts=v[1].Split('/');
                            bool registry=game==13 && parts.Length==5 && parts[2]=="registry";
                            if(parts.Length!=(game==13?(registry?5:4):6) || parts[1]!=v[0])throw new InvalidDataException("Object path");
                            var title=Path.GetFileNameWithoutExtension(v[1]);
                            if(title.EndsWith(".sprite",StringComparison.Ordinal))title=Path.GetFileNameWithoutExtension(title);
                            return new Item{Name=v[1],Title=title,Id=parts[game==13 && !registry?2:3],Size=ModDisplay.SizeText(v[3])};
                        }).ToArray();
                    },token);
                    if(token.IsCancellationRequested)return;
                    all=entries;
                    FilterObjects(target==null?null:target.Path);
                }catch(Exception e){if(!token.IsCancellationRequested)ShowError(e);}
            }
            void FilterObjects(string returnTo){
                if(updating || disposed || all.Length==0)return;
                string term=query.Text.Trim();
                bool byId=term.StartsWith("#",StringComparison.Ordinal);
                string id=term.TrimStart('#');
                var view=term.Length==0?all:all.Where(x=>byId?x.Id==id:
                    x.Id==term || x.Title.IndexOf(term,StringComparison.OrdinalIgnoreCase)>=0).ToArray();
                var selected=view.FirstOrDefault(x=>x.Name==returnTo)??view.FirstOrDefault();
                updating=true;
                objects.ItemsSource=view;objects.SelectedItem=selected;
                if(selected!=null)objects.ScrollIntoView(selected);
                total.Text=String.Format("{0:N0} / {1:N0}",view.Length,all.Length);
                updating=false;SelectObject();
            }
            void ClearItem(){
                caption.Text="";caption.ToolTip=null;
                properties=new DataLine[0];fields.ItemsSource=null;filter.Clear();details.Clear();
                open.Visibility=rig.Visibility=Visibility.Collapsed;image.Source=null;image.Visibility=Visibility.Collapsed;
                follow.Visibility=Visibility.Collapsed;copy.IsEnabled=false;
            }
            void SelectObject(){
                Next();ClearItem();
                var item=Current;
                if(item==null){Working(false);status.Text=L("Объекты не найдены.","No matching objects.");return;}
                copy.IsEnabled=true;
                caption.Text=KindName+" · "+item.Title;caption.ToolTip=item.Name;
                owner.SetPinButton(rig,game,new Row{Name=item.Name,Archive=root.Archive,Index=root.Index},
                    item.Name.EndsWith(".mesh",StringComparison.Ordinal) && (game!=13 || KindName=="SkeletalMesh"));
                string action=ActionFor(item);
                open.Content=action;open.Visibility=action==null?Visibility.Collapsed:Visibility.Visible;
                Working(true);status.Text=L("Чтение свойств…","Reading properties…");
                inspect.Start();
            }
            string ActionFor(Item item){
                if(item.Image)return L("Открыть текстуру","View texture");
                if(item.Name.EndsWith(".anim",StringComparison.Ordinal) && root.UeKind!="AnimMontageData")
                    return L("Дорожки движения","Motion tracks");
                if(item.Name.EndsWith(".mesh",StringComparison.Ordinal) || (KindName=="World" && root.UeKind=="World"))
                    return L("Смотреть в 3D","View in 3D");
                return null;
            }
            async Task Inspect(){
                var item=Current;
                if(item==null || disposed)return;
                var token=change.Token;
                try{
                    var data=await reader.Detail<DataLine[]>("#DATA\t"+item.Name,token);
                    if(token.IsCancellationRequested)return;
                    properties=data??new DataLine[0];
                    FilterProperties();
                    status.Text=String.Format(L("{0:N0} полей","{0:N0} fields"),properties.Length)+" · "+item.Name;
                    if(item.Image){
                        var result=await reader.Detail<ResultImage>("#IMAGE\t"+item.Name+"\t512",token);
                        if(token.IsCancellationRequested)return;
                        using(var payload=new MemoryStream(Convert.FromBase64String(result.png))){
                            var pic=new BitmapImage();
                            pic.BeginInit();pic.CacheOption=BitmapCacheOption.OnLoad;pic.StreamSource=payload;
                            pic.EndInit();pic.Freeze();
                            image.Source=pic;
                            image.MaxHeight=Math.Max(65,Math.Min(214,dialog.ActualHeight*0.25));
                            image.Visibility=Visibility.Visible;
                        }
                    }
                }catch(Exception e){if(!token.IsCancellationRequested)ShowError(e);}
                finally{if(!token.IsCancellationRequested)Working(false);}
            }
            void FilterProperties(){
                string s=filter.Text.Trim();
                var view=s.Length==0?properties:properties.Where(p=>
                    (p.text??"").IndexOf(s,StringComparison.OrdinalIgnoreCase)>=0 ||
                    (p.fields??"").IndexOf(s,StringComparison.OrdinalIgnoreCase)>=0 ||
                    (p.key??"").IndexOf(s,StringComparison.OrdinalIgnoreCase)>=0 ||
                    (p.TypeName??"").IndexOf(s,StringComparison.OrdinalIgnoreCase)>=0).ToArray();
                fields.ItemsSource=view;
                if(view.Length>0){fields.SelectedIndex=0;fields.ScrollIntoView(view[0]);}
                ShowProperty();
            }
            void ShowProperty(){
                var p=fields.SelectedItem as DataLine;
                details.Text=p==null?"":(p.key+" · "+p.TypeName+" · "+p.Address+"\n"+p.text+"\n"+p.fields+
                    (String.IsNullOrEmpty(p.link)?"":"\n\n"+p.link));
                details.ScrollToHome();
                follow.Visibility=p!=null && !String.IsNullOrEmpty(p.link)?Visibility.Visible:Visibility.Collapsed;
                if(follow.Visibility==Visibility.Visible){
                    follow.Content="→  "+Path.GetFileName(p.link);follow.ToolTip=p.link;
                }
            }
            Visit Save(){
                return new Visit{Root=root,Kind=KindName,Path=Current==null?null:Current.Name,Query=query.Text};
            }
            async Task Follow(){
                var p=fields.SelectedItem as DataLine;
                if(updating || p==null || String.IsNullOrEmpty(p.link))return;
                var token=change.Token;
                try{
                    var next=new Visit{Root=root};
                    string prefix=(game==13?"ue4/":"unity/")+root.Index+"/";
                    if(p.link.StartsWith(prefix,StringComparison.Ordinal)){
                        next.Path=p.link;
                        next.Kind=game==13?await reader.Detail<string>("#LOCATE\t"+p.link,token):p.link.Split('/')[4];
                        if(token.IsCancellationRequested)return;
                    }else{
                        string path=p.link.Split('#')[0].ToLowerInvariant();
                        var candidates=owner.rows.Where(r=>KeyPath(r)==path && owner.CanOpenPackage(r)).Take(2).ToArray();
                        if(candidates.Length!=1){
                            status.Text=L("Нельзя однозначно определить пакет","No unique linked package")+" · "+p.link;
                            return;
                        }
                        next.Root=candidates[0];
                    }
                    history.Push(Save());await OpenRoot(next);
                }catch(Exception e){if(!token.IsCancellationRequested)ShowError(e);}
            }
            async Task Back(){
                if(updating || history.Count==0)return;
                await OpenRoot(history.Pop());
            }
            void OpenSelected(){
                var item=Current;
                if(item==null || ActionFor(item)==null)return;
                try{
                    var row=new Row{Name=item.Name,Archive=root.Archive,Index=root.Index,Role=KindName};
                    if(item.Image){
                        var map=new TexturePreview.Map{path=row.Name,archive=row.Archive,index=int.Parse(row.Index),game=game};
                        TexturePreview.Show(dialog,KindName+" · "+item.Title,owner.pythonExe,
                            Path.Combine(Path.GetDirectoryName(owner.gmrScript),"donor_image.py"),owner.SourcePath(game),owner.cli,
                            new[]{map},0,owner.textureDecoder);
                    }else if(item.Name.EndsWith(".anim",StringComparison.Ordinal)){
                        using(var player=new CurveInspector(owner,row,game,dialog))player.Show();
                    }else owner.OpenIndexedModel(dialog,game,row);
                }catch(Exception e){ShowError(e);}
            }
            public void Dispose(){
                disposed=true;search.Stop();inspect.Stop();
                close.Cancel();
                if(reader!=null)reader.Dispose();
                if(change!=null)change.Dispose();
                close.Dispose();
            }
        }
    }
}

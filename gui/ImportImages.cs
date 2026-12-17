using System;
using System.Collections.Generic;
using System.ComponentModel;
using System.Diagnostics;
using System.IO;
using System.Linq;
using System.Text;
using System.Threading;
using System.Threading.Tasks;
using System.Web.Script.Serialization;
using System.Windows;
using System.Windows.Controls;
using System.Windows.Media.Imaging;
using System.Windows.Threading;

namespace Svs.ModManager {
    internal sealed partial class CrossGame {
        sealed partial class Row:INotifyPropertyChanged {
            public event PropertyChangedEventHandler PropertyChanged;
            public BitmapImage Thumbnail {get;private set;}
            public bool HasThumbnail {get{return Thumbnail!=null;}}
            internal void SetThumbnail(BitmapImage value){
                Thumbnail=value;
                var notify=PropertyChanged;
                if(notify==null)return;
                notify(this,new PropertyChangedEventArgs("Thumbnail"));
                notify(this,new PropertyChangedEventArgs("HasThumbnail"));
            }
        }
        sealed class ResultImage {
            public string png {get;set;}
            public string error {get;set;}
        }
        sealed class ImageSourceSession:IDisposable {
            readonly Process process;
            readonly CancellationTokenSource lifetime=new CancellationTokenSource();
            readonly Task<string> errors;
            readonly JavaScriptSerializer json=new JavaScriptSerializer{MaxJsonLength=4*1024*1024};
            internal ImageSourceSession(ProcessStartInfo start){
                process=Process.Start(start);
                errors=process.StandardError.ReadToEndAsync();
            }
            internal async Task<string> Header(){
                string line=await process.StandardOutput.ReadLineAsync();
                if(line==null)throw new IOException((await errors).Trim());
                return line;
            }
            internal async Task<BitmapImage> Read(Row row,int pixels){
                var payload=new{archive=row.Archive,name=row.Name,index=row.Index,pixels=pixels};
                var buffer=Encoding.UTF8.GetBytes(json.Serialize(payload)+"\n");
                var input=process.StandardInput.BaseStream;
                await input.WriteAsync(buffer,0,buffer.Length);
                await input.FlushAsync();
                var task=process.StandardOutput.ReadLineAsync();
                using(var limit=CancellationTokenSource.CreateLinkedTokenSource(lifetime.Token)){
                    if(await Task.WhenAny(task,Task.Delay(30000,limit.Token))!=task){
                        limit.Token.ThrowIfCancellationRequested();
                        throw new TimeoutException(L("Долгое чтение текстуры","Texture read timed out"));
                    }
                    limit.Cancel();
                }
                var answer=await task;
                if(answer==null)throw new IOException((await errors).Trim());
                return await Task.Run(()=>{
                    var data=json.Deserialize<ResultImage>(answer);
                    if(data.error!=null)throw new InvalidDataException(TexturePreview.Describe(data.error,EditorText.English));
                    using(var stream=new MemoryStream(Convert.FromBase64String(data.png))){
                        var image=new BitmapImage();
                        image.BeginInit();image.StreamSource=stream;image.CacheOption=BitmapCacheOption.OnLoad;
                        image.EndInit();image.Freeze();
                        return image;
                    }
                });
            }
            public void Dispose(){
                lifetime.Cancel();
                try{if(!process.HasExited)process.Kill();}catch(InvalidOperationException){}catch(Win32Exception){}
                process.Dispose();lifetime.Dispose();
            }
        }
        readonly DispatcherTimer imageTimer=new DispatcherTimer{Interval=TimeSpan.FromMilliseconds(115)};
        readonly Queue<Row> miniatures=new Queue<Row>();
        // At most six 512px previews plus 96 visible-row thumbnails, scoped to this index.
        readonly LinkedList<KeyValuePair<Row,BitmapImage>> recentImages=new LinkedList<KeyValuePair<Row,BitmapImage>>();
        void CachePreview(Row row,BitmapImage bitmap){
            largeRow=row;largeImage=bitmap;
            recentImages.AddFirst(new KeyValuePair<Row,BitmapImage>(row,bitmap));
            if(recentImages.Count>6)recentImages.RemoveLast();
        }
        void RestorePreview(Row row){
            if(row!=largeRow){
                for(var node=recentImages.First;node!=null;node=node.Next){
                    if(node.Value.Key!=row)continue;
                    recentImages.Remove(node);
                    CachePreview(row,node.Value.Value);
                    break;
                }
            }
            DrawPreview(row);
        }
        readonly Dictionary<Row,string> imageErrors=new Dictionary<Row,string>();
        ImageSourceSession images;
        int imageGeneration;
        bool fetching;
        Row largeRow;
        BitmapImage largeImage;
        void SetupImages(){
            imageTimer.Tick+=delegate{imageTimer.Stop();FetchVisible();};
            list.AddHandler(ScrollViewer.ScrollChangedEvent,new ScrollChangedEventHandler(delegate(object sender,ScrollChangedEventArgs e){imageOffset=e.VerticalOffset;QueueImages();}));
            list.SizeChanged+=delegate{QueueImages();};
        }
        void StopImages(){
            imageTimer.Stop();imageGeneration++;
            if(images!=null){images.Dispose();images=null;}
            while(miniatures.Count!=0)miniatures.Dequeue().SetThumbnail(null);
            imageErrors.Clear();recentImages.Clear();largeImage=null;largeRow=null;
        }
        void QueueImages(){
            imageGeneration++;
            imageTimer.Stop();
            if(rows!=null && sourceRows==null && title.SelectedIndex<5 && w.IsVisible)imageTimer.Start();
        }
        IEnumerable<Row> VisibleImages(){
            // The virtualized GridView scrolls in rows. Inspect only realized containers in the viewport.
            int first=Math.Max(0,(int)imageOffset-1);
            for(int i=first;i<list.Items.Count && i<first+Math.Ceiling(list.ActualHeight/36)+5;i++){
                var item=list.ItemContainerGenerator.ContainerFromIndex(i) as ListViewItem;
                if(item==null || !item.IsVisible)continue;
                var row=item.Content as Row;
                if(row!=null && row.Picture && !row.HasThumbnail && !imageErrors.ContainsKey(row))yield return row;
            }
        }
        double imageOffset;
        void DrawPreview(Row row){
            if(row!=list.SelectedItem)return;
            var hint=E<TextBlock>("PreviewHint");
            string message;
            if(imageErrors.TryGetValue(row,out message)){hint.Text=message;return;}
            if(row!=largeRow || largeImage==null)return;
            E<Image>("PreviewImage").Source=largeImage;
            E<TextBlock>("Mark").Text="";
            hint.Text=L("Миниатюра","Preview")+"   ·   "+largeImage.PixelWidth+" × "+largeImage.PixelHeight;
        }
        async void FetchVisible(){
            if(fetching || rows==null || sourceRows!=null || title.SelectedIndex>=5 || !w.IsVisible)return;
            int version=imageGeneration;
            fetching=true;
            try{
                var selected=list.SelectedItem as Row;
                if(selected!=null && selected.Picture)DrawPreview(selected);
                var requests=VisibleImages().ToList();
                if(selected!=null && selected.Picture && selected!=largeRow && !imageErrors.ContainsKey(selected))
                    requests.Insert(0,selected);
                foreach(var row in requests){
                    if(version!=imageGeneration)break;
                    bool big=row==selected && row!=largeRow;
                    if(imageErrors.ContainsKey(row))continue;
                    if(images==null){
                        int game=title.SelectedIndex+1;
                        var args=new[]{SourcePath(game),cli,game.ToString()};
                        var start=EditorRuntime.Command(pythonExe,Path.Combine(Path.GetDirectoryName(gmrScript),"donor_image.py"),
                            "--stream "+String.Join(" ",args.Select(StatusScreen.Argument)),true);
                        images=new ImageSourceSession(start);
                    }
                    var session=images;
                    try{
                        var bitmap=await session.Read(row,big?512:96);
                        if(session!=images || version!=imageGeneration)return;
                        if(bitmap.PixelWidth>(big?512:96) || bitmap.PixelHeight>(big?512:96))
                            throw new InvalidDataException("Preview size");
                        if(big){
                            if(row==list.SelectedItem){CachePreview(row,bitmap);DrawPreview(row);}
                        }else{
                            row.SetThumbnail(bitmap);
                            miniatures.Enqueue(row);
                        }
                    }catch(InvalidDataException ex){
                        if(session!=images || version!=imageGeneration)return;
                        imageErrors[row]=ex.Message;miniatures.Enqueue(row);DrawPreview(row);
                    }
                    while(miniatures.Count>96){
                        var old=miniatures.Dequeue();old.SetThumbnail(null);imageErrors.Remove(old);
                    }
                }
            }catch(Exception e){
                if(version==imageGeneration){
                    var error=e.GetBaseException().Message;
                    E<TextBlock>("PreviewHint").Text=L("Ошибка просмотра · ","Preview failed · ")+error;
                }
                if(images!=null){images.Dispose();images=null;}
            }finally{
                fetching=false;
                if(version!=imageGeneration)QueueImages();
            }
        }
    }
}

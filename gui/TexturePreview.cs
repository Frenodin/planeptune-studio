using System;
using System.IO;
using System.Diagnostics;
using System.Threading;
using System.Threading.Tasks;
using System.Windows;
using System.Windows.Automation;
using System.Windows.Controls;
using System.Windows.Input;
using System.Windows.Media;
using System.Windows.Media.Imaging;

namespace Svs.ModManager {
    internal static class TexturePreview {
        internal static string Describe(string message,bool en) {
            string[] parts=message.Split(new[]{" · "},2,StringSplitOptions.None);
            if(parts.Length!=2)return message;
            string label;
            switch(parts[0]){
                case "damaged":label=en?"Damaged texture data":"Данные текстуры повреждены";break;
                case "unknown":label=en?"Unsupported format or layout":"Неизвестный формат или вариант файла";break;
                case "missing":label=en?"Missing texture reference":"Не найдена текстура по ссылке";break;
                case "limit":label=en?"Preview size limit":"Превышен размер для просмотра";break;
                case "read":label=en?"Cannot read texture":"Не удалось прочитать текстуру";break;
                case "unassigned":label=en?"No material assigned in source":"В исходнике материал не назначен";break;
                case "unresolved":label=en?"No texture matched":"Текстура не подобрана";break;
                default:return message;
            }
            return label+" · "+parts[1];
        }
        internal sealed class Map {
            public string path {get;set;}
            public string archive {get;set;}
            public string role {get;set;}
            public string original {get;set;}
            public int index {get;set;}
            public int game {get;set;}
            internal string slot,embedded;
            internal int initialPage;
            internal int initialLevel;
            public override string ToString(){
                bool en=EditorText.English;
                string use=role=="colour"?(en?"Base colour":"Основной цвет"):
                    role=="ramp"?(en?"Shading ramp · same folder":"Градации тени · та же папка"):
                    role=="reference"?(en?"Material reference":"Ссылка материала"):
                    role=="overlay"?(en?"Overlay on adjacent model":"Накладка соседней модели"):
                    role=="missing"?(en?"Missing file":"Файл отсутствует"):
                    role=="render"?(en?"Rendered texture":"Текстура из просмотра"):"";
                return (slot==null?"":slot+"  ·  ")+(use.Length==0?"":use+"  ·  ")+Path.GetFileName(path);
            }
        }

        internal sealed class Level {
            public string codec {get;set;}
            public int width {get;set;}
            public int height {get;set;}
            public int levels {get;set;}
            public int alphaMin {get;set;}
            public int alphaMax {get;set;}
            public int faces {get;set;}
            public int layers {get;set;}
            public int[] depthByLevel {get;set;}
            internal byte[] bgra;

            internal static Level Embedded(string png){
                using(var stream=new MemoryStream(Convert.FromBase64String(png))){
                    var image=BitmapFrame.Create(stream,BitmapCreateOptions.PreservePixelFormat,BitmapCacheOption.OnLoad);
                    var rgba=new FormatConvertedBitmap(image,PixelFormats.Bgra32,null,0);
                    var data=new Level{width=image.PixelWidth,height=image.PixelHeight,codec="PNG",levels=1,alphaMin=255};
                    data.bgra=new byte[checked(data.width*data.height*4)];
                    rgba.CopyPixels(data.bgra,data.width*4,0);
                    for(int i=3;i<data.bgra.Length;i+=4){
                        data.alphaMin=Math.Min(data.alphaMin,data.bgra[i]);
                        data.alphaMax=Math.Max(data.alphaMax,data.bgra[i]);
                    }
                    return data;
                }
            }

            internal BitmapSource Draw(int channel,CancellationToken cancel){
                byte[] output=bgra;
                if(channel>0){
                    output=new byte[bgra.Length];
                    int component=channel==5?3:4-channel;
                    for(int i=0;i<output.Length;i+=4){
                        if((i&65535)==0)cancel.ThrowIfCancellationRequested();
                        if(channel==1){
                            output[i]=bgra[i];output[i+1]=bgra[i+1];output[i+2]=bgra[i+2];
                        }else output[i]=output[i+1]=output[i+2]=bgra[i+component];
                        output[i+3]=255;
                    }
                }
                var bitmap=BitmapSource.Create(width,height,96,96,PixelFormats.Bgra32,null,output,width*4);
                bitmap.Freeze();
                return bitmap;
            }
        }

        // One decoder per open inspector. Images stream directly as BGRA, including
        // small mips. Cancelling an in-flight frame invalidates its pipe, not the UI.
        internal sealed class Decoder : IDisposable {
            readonly object gate=new object();
            Process child;
            Task<string> errors;
            string identity;
            bool closed;

            static void Stop(Process p){
                try{if(!p.HasExited)p.Kill();}
                catch(InvalidOperationException){}
                catch(System.ComponentModel.Win32Exception){}
            }
            void Close(){
                if(child==null)return;
                Stop(child);child.Dispose();child=null;
            }
            public void Dispose(){
                lock(gate){closed=true;Close();}
            }
            internal Level Read(ProcessStartInfo start,Map choice,int mip,int sub,CancellationToken cancel){
                lock(gate){
                    cancel.ThrowIfCancellationRequested();
                    if(closed)throw new OperationCanceledException();
                    string key=start.FileName+"\n"+start.Arguments;
                    if(child==null || child.HasExited || identity!=key){
                        Close();
                        child=Process.Start(start);
                        identity=key;
                        errors=child.StandardError.ReadToEndAsync();
                    }
                    var proc=child;
                    using(cancel.Register(()=>Stop(proc))){
                        try{
                            var json=new System.Web.Script.Serialization.JavaScriptSerializer();
                            var bytes=System.Text.Encoding.UTF8.GetBytes(json.Serialize(new {
                                archive=choice.archive,name=choice.path,index=choice.index,level=mip,layer=sub
                            })+"\n");
                            var stream=proc.StandardInput.BaseStream;
                            stream.Write(bytes,0,bytes.Length);stream.Flush();
                            using(var reader=new BinaryReader(proc.StandardOutput.BaseStream,System.Text.Encoding.UTF8,true)){
                                var tag=reader.ReadUInt32();
                                int size=reader.ReadInt32();
                                if(size<1 || size>65536)throw new InvalidDataException("TEX1 header");
                                var raw=reader.ReadBytes(size);
                                if(raw.Length!=size)throw new EndOfStreamException("TEX1");
                                var header=System.Text.Encoding.UTF8.GetString(raw);
                                if(tag==0x52524554)throw new InvalidDataException(header);
                                if(tag!=0x31584554)throw new InvalidDataException("TEX1");
                                var data=json.Deserialize<Level>(header);
                                if(data==null || data.width<1 || data.height<1 || (long)data.width*data.height>67108864 ||
                                   data.levels<1 || data.levels>16 || data.layers<0 || data.layers>4096 ||
                                   (data.faces!=0 && data.faces!=1 && data.faces!=6))throw new InvalidDataException("RGBA");
                                data.bgra=new byte[data.width*data.height*4];
                                for(int pos=0;pos<data.bgra.Length;){
                                    cancel.ThrowIfCancellationRequested();
                                    int got=reader.Read(data.bgra,pos,data.bgra.Length-pos);
                                    if(got==0)throw new EndOfStreamException("BGRA");
                                    pos+=got;
                                }
                                return data;
                            }
                        }catch(EndOfStreamException){
                            Close();cancel.ThrowIfCancellationRequested();
                            var reason=errors.Result.Trim();
                            if(reason.Length>0)throw new InvalidDataException(reason);
                            throw;
                        }catch{Close();throw;}
                    }
                }
            }
        }

        internal static void Show(Window owner,string title,string python,string script,string folder,string cli,Map[] maps,int selected=0,Decoder shared=null){
            new Inspector(owner,title,python,script,folder,cli,maps,selected,shared).window.ShowDialog();
        }

        sealed class Inspector {
            internal readonly Window window;
            readonly string python,script,folder,cli;
            readonly Decoder decoder;
            readonly ComboBox map,channel,level,layer;
            readonly ScrollViewer canvas;
            readonly Image image;
            readonly WrapPanel tools;
            readonly bool en=EditorText.English;
            Button versions;
            Level data;
            int[] depthByLevel;
            BitmapSource bitmap;
            CancellationTokenSource loading,painting;
            bool updating,closed,auto=true;
            double scale=1;
            T UI<T>(string name) where T:class{return (T)window.FindName("Texture"+name);}
            void Hint(string text){
                UI<Border>("Progress").Visibility=text==null?Visibility.Collapsed:Visibility.Visible;
                UI<TextBlock>("Hint").Text=text??"";
            }

            internal Inspector(Window owner,string title,string python,string script,string folder,string cli,Map[] maps,int selected,Decoder shared){
                this.decoder=shared??new Decoder();
                this.python=python;this.script=script;this.folder=folder;this.cli=cli;
                using(var stream=typeof(TexturePreview).Assembly.GetManifestResourceStream("TexturePreview.xaml"))
                    window=(Window)System.Windows.Markup.XamlReader.Load(stream);
                window.Owner=owner;window.Title=title;
                window.MaxWidth=SystemParameters.WorkArea.Width;window.MaxHeight=SystemParameters.WorkArea.Height;
                UI<TextBlock>("Title").Text=title;
                map=UI<ComboBox>("Map");channel=UI<ComboBox>("Channel");level=UI<ComboBox>("Level");
                layer=UI<ComboBox>("Layer");
                AutomationProperties.SetName(layer,en?"Image or cube face":"Изображение или грань куба");
                canvas=UI<ScrollViewer>("Canvas");image=UI<Image>("Image");tools=UI<WrapPanel>("Tools");
                foreach(var name in new[]{"Map","Channel","Level","Size","Image","Back","Fit","Actual","In","Out","Background"})
                    AutomationProperties.SetAutomationId(UI<FrameworkElement>(name),"Texture"+name);
                AutomationProperties.SetName(map,en?"Material and texture":"Материал и текстура");
                AutomationProperties.SetName(channel,en?"Channel":"Канал");
                AutomationProperties.SetName(level,en?"Mip level":"Уровень детализации");
                AutomationProperties.SetName(UI<Button>("Out"),en?"Zoom out":"Уменьшить");
                AutomationProperties.SetName(UI<Button>("In"),en?"Zoom in":"Увеличить");
                map.ItemsSource=maps;map.SelectedIndex=selected;
                channel.ItemsSource=en?new[]{"RGBA","RGB · opaque","R · Red","G · Green","B · Blue","A · Alpha"}:
                    new[]{"RGBA","RGB · без альфы","R · Красный","G · Зелёный","B · Синий","A · Альфа"};
                channel.SelectedIndex=0;
                UI<Button>("Back").Content=en?"← Back":"← Назад";
                UI<Button>("Fit").Content=en?"Fit":"Вписать";
                UI<Button>("Background").Content=en?"Background":"Фон";
                UI<Button>("Fit").Click+=delegate{auto=true;Frame();};
                UI<Button>("Actual").Click+=delegate{auto=false;scale=1;Frame();};
                UI<Button>("In").Click+=delegate{Zoom(1.25);};
                UI<Button>("Out").Click+=delegate{Zoom(.8);};
                var pattern=canvas.Background;
                UI<Button>("Background").Click+=delegate{
                    canvas.Background=canvas.Background==pattern?Brushes.White:canvas.Background==Brushes.White?Brushes.Black:pattern;
                };
                canvas.SizeChanged+=delegate{if(auto)Frame();};
                window.DpiChanged+=delegate{Frame();};
                canvas.PreviewMouseWheel+=delegate(object sender,MouseWheelEventArgs e){
                    if(Keyboard.Modifiers!=ModifierKeys.Control)return;
                    Zoom(e.Delta>0?1.25:.8);e.Handled=true;
                };
                window.Closed+=delegate{closed=true;if(loading!=null)loading.Cancel();if(painting!=null)painting.Cancel();if(shared==null)Task.Run(()=>decoder.Dispose());};
                window.Loaded+=delegate{Load(true);};
                map.SelectionChanged+=delegate{Load(true);};
                layer.SelectionChanged+=delegate{if(!updating && layer.SelectedIndex>=0)Load(depthByLevel==null,true);};
                level.SelectionChanged+=delegate{if(!updating && level.SelectedIndex>=0)Load(false);};
                channel.SelectionChanged+=delegate{Paint();};
            }

            void Zoom(double factor){
                auto=false;scale=Math.Max(.01,Math.Min(64,scale*factor));Frame();
            }

            void Frame(){
                if(bitmap==null)return;
                var dpi=VisualTreeHelper.GetDpi(canvas);
                double x=bitmap.PixelWidth/dpi.DpiScaleX,y=bitmap.PixelHeight/dpi.DpiScaleY;
                if(auto)scale=Math.Max(.001,Math.Min((canvas.ActualWidth-6)/x,(canvas.ActualHeight-6)/y));
                image.Width=x*scale;image.Height=y*scale;
                RenderOptions.SetBitmapScalingMode(image,scale>=1?BitmapScalingMode.NearestNeighbor:BitmapScalingMode.HighQuality);
                UI<TextBlock>("Size").Text=data.width+" × "+data.height+"   ·   "+data.codec+"   ·   "+
                    (data.alphaMin==255?(en?"Opaque":"Непрозрачная"):"A "+data.alphaMin+"–"+data.alphaMax)+"   ·   "+scale.ToString("P0");
            }

            async void Load(bool first,bool changingLayer=false){
                if(closed)return;
                if(loading!=null)loading.Cancel();
                if(painting!=null)painting.Cancel();
                var request=loading=new CancellationTokenSource();
                var chosen=(Map)map.SelectedItem;
                int index=first?0:level.SelectedIndex;
                int sub=first && !changingLayer?chosen.initialPage:Math.Max(0,layer.SelectedIndex);
                if(first && !changingLayer){depthByLevel=null;layer.Visibility=Visibility.Collapsed;layer.Items.Clear();}
                if(!first && depthByLevel!=null && index>=0 && index<depthByLevel.Length){
                    int depth=depthByLevel[index];
                    if(depth!=layer.Items.Count){
                        updating=true;
                        try{
                            sub=Math.Min(sub,depth-1);
                            layer.Items.Clear();
                            for(int i=1;i<=depth;i++)layer.Items.Add((en?"Slice ":"Срез ")+i);
                            layer.SelectedIndex=sub;
                            layer.Visibility=depth>1?Visibility.Visible:Visibility.Collapsed;
                        }finally{updating=false;}
                    }
                }
                if(first){updating=true;level.Items.Clear();updating=false;auto=true;}
                data=null;bitmap=null;image.Source=null;
                tools.IsEnabled=false;
                UI<TextBlock>("Size").Text="";
                UI<TextBlock>("Origin").Text=(chosen.original==null?"":chosen.original+" → ")+chosen.path+
                    (chosen.archive==null?"":"   ·   "+chosen.archive+"  #"+chosen.index);
                Hint(en?"Loading texture…":"Загрузка текстуры…");
                try{
                    if(chosen.role=="missing")throw new InvalidDataException("missing · "+chosen.path);
                    Level loaded;
                    if(chosen.embedded!=null)loaded=await Task.Run(()=>Level.Embedded(chosen.embedded),request.Token);
                    else{
                        var args=new[]{folder,cli,chosen.game.ToString()};
                        var start=EditorRuntime.Command(python,script,"--levels "+String.Join(" ",Array.ConvertAll(args,StatusScreen.Argument)),true);
                        loaded=await Task.Run(()=>decoder.Read(start,chosen,index,sub,request.Token),request.Token);
                    }
                    if(request.IsCancellationRequested)return;
                    data=loaded;
                    if(first){
                        updating=true;
                        try{
                            if(data.depthByLevel!=null){
                                if(data.depthByLevel.Length!=data.levels || Array.Exists(data.depthByLevel,n=>n<1 || n>4096))
                                    throw new InvalidDataException("Mip depth");
                                depthByLevel=data.depthByLevel;
                            }
                            if(!changingLayer && (data.layers>1 || data.faces==6)){
                                if(data.faces==6){
                                    foreach(var axis in new[]{"+X","−X","+Y","−Y","+Z","−Z"})layer.Items.Add(axis);
                                }else{
                                    bool font=(data.codec??"").StartsWith("FFU ",StringComparison.Ordinal) || (data.codec??"").StartsWith("TTF ",StringComparison.Ordinal);
                                    string label=font?(en?"Page ":"Страница "):depthByLevel!=null?(en?"Slice ":"Срез "):(en?"Image ":"Кадр ");
                                    for(int i=1;i<=data.layers;i++)layer.Items.Add(label+i);
                                }
                                layer.SelectedIndex=sub;
                                layer.Visibility=Visibility.Visible;
                            }
                            for(int i=0;i<data.levels;i++)level.Items.Add("Mip "+i+"  ·  "+Math.Max(1,data.width>>i)+" × "+Math.Max(1,data.height>>i));
                            level.SelectedIndex=0;
                        }finally{updating=false;}
                        if(!changingLayer && chosen.initialLevel>0 && chosen.initialLevel<level.Items.Count){
                            level.SelectedIndex=chosen.initialLevel;
                            return;
                        }
                    }
                    Paint();
                }catch(Exception e){
                    if(!request.IsCancellationRequested)Hint(Describe(e.GetBaseException().Message,en));
                }
            }

            async void Paint(){
                if(closed || data==null)return;
                if(painting!=null)painting.Cancel();
                var request=painting=new CancellationTokenSource();
                var pixels=data;
                int mode=channel.SelectedIndex;
                tools.IsEnabled=false;
                try{
                    var rendered=await Task.Run(()=>pixels.Draw(mode,request.Token),request.Token);
                    if(request.IsCancellationRequested)return;
                    image.Source=bitmap=rendered;
                    if(versions!=null)tools.Children.Remove(versions);
                    versions=ModelPreview.TextureVersions(window,map.SelectedItem+" · mip "+level.SelectedIndex+" · "+channel.SelectedItem,rendered);
                    tools.Children.Add(versions);
                    tools.IsEnabled=true;
                    Hint(null);Frame();
                }catch(Exception e){
                    if(!request.IsCancellationRequested)Hint(e.GetBaseException().Message);
                }
            }
        }
    }
}

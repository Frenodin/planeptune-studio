using System;
using System.IO;
using System.Linq;
using System.Collections.Generic;
using System.Threading;
using System.Threading.Tasks;
using System.Windows;
using System.Windows.Controls;
using System.Windows.Controls.Primitives;
using System.Windows.Media;
using System.Windows.Media.Media3D;
using System.Windows.Media.Imaging;

namespace Svs.ModManager {
    internal sealed partial class ModelPreview {
        Model3DGroup versionModel;
        static VersionData pinnedModel, pinnedTexture;
        static string V(string ru,string en){return EditorText.English?en:ru;}

        void SetupVersions(bool world){
            var tool=UI<Button>("VersionTools");
            if(world){tool.Visibility=Visibility.Collapsed;return;}
            BindVersions(tool,window,false,()=> {
                PauseMotion();
                var asset=variants.SelectedItem as GameAsset;
                return Capture(record.Name+" · "+(asset==null?"":asset.VariantName),exchangeScene,versionModel,compareMaterials.IsChecked==true);
            });
        }
        internal static Button TextureVersions(Window owner,string title,BitmapSource image){
            var tool=new Button{Margin=new Thickness(3)};
            BindVersions(tool,owner,true,()=>new VersionData{Name=title,Images=new[]{image}});
            return tool;
        }
        static void BindVersions(Button tool,Window owner,bool texture,Func<VersionData> capture){
            tool.Content=V("Версии ▾","Versions ▾");
            tool.ToolTip=V("Закрепите A, откройте вторую версию и сравните с A.","Pin A, open another version and compare it with A.");
            tool.Click+=delegate{
                var a=texture?pinnedTexture:pinnedModel;
                var menu=new ContextMenu{PlacementTarget=tool,Placement=PlacementMode.Top};
                var pin=new MenuItem{Header=a==null?V("Закрепить как A","Pin as A"):V("Заменить A","Replace A")};
                var compare=new MenuItem{Header=V("Сравнить с A","Compare with A")+(a==null?"":" · "+a.Name),IsEnabled=a!=null};
                var clear=new MenuItem{Header=V("Снять закрепление","Unpin A"),IsEnabled=a!=null};
                Action<VersionData> set=value=>{
                    if(texture)pinnedTexture=value;else pinnedModel=value;
                    tool.Content=value==null?V("Версии ▾","Versions ▾"):V("Версии · A ✓ ▾","Versions · A ✓ ▾");
                };
                pin.Click+=delegate{set(capture());};
                compare.Click+=delegate{new VersionView(owner,a,capture()).ShowDialog();};
                clear.Click+=delegate{set(null);};
                menu.Items.Add(pin);menu.Items.Add(compare);menu.Items.Add(clear);
                tool.ContextMenu=menu;menu.Closed+=delegate{tool.ContextMenu=null;};menu.IsOpen=true;
            };
        }
        internal sealed class VersionData {
            public string Name;
            public BitmapSource[] Images;
            public GeometryModel3D[] Parts;
            public int[] Mesh,Counts;
            public string[] Paint,Labels;
            public AnimationSource Motion;
        }
        internal static VersionData ReadComparison(string python,string script,string game,string asset,string name,CancellationToken cancel,out Model3DGroup model){
            var scene=ReadScene(python,script,game,asset,cancel,null,true);
            model=CreateModel(scene,cancel);
            cancel.ThrowIfCancellationRequested();
            return model.Children.All(p=>p is GeometryModel3D)?Capture(name,scene,model,false):null;
        }
        static VersionData Capture(string name,SceneData data,Model3DGroup displayed,bool original){
            var result=new VersionData{Name=name,Motion=data.animation};
            var parts=new List<GeometryModel3D>();
            var slots=new List<int>();var counts=new List<int>();
            var paint=new List<string>();var labels=new List<string>();
            var images=new List<BitmapSource>();
            var signatures=new Dictionary<Material,string>();
            var fields=new Dictionary<string,string>();
            foreach(var m in data.materials??new ModelMaterial[0]){
                var properties=new List<string>{m.shader,m.name};
                foreach(var f in m.fields.OrderBy(x=>x.key,StringComparer.Ordinal)){
                    MaterialEdit edit=null;
                    if(!original && m.draft!=null)m.draft.TryGetValue(f.key,out edit);
                    var values=edit==null?f.values:edit.values;
                    string png=null;
                    if(edit!=null)png=edit.png;
                    else if(f.texture!=null && data.maps!=null)data.maps.TryGetValue(f.texture,out png);
                    properties.Add(f.key+"="+(values==null?"":String.Join(",",values.Select(x=>x.ToString("R",System.Globalization.CultureInfo.InvariantCulture))))+
                        "/"+(png==null?f.textureName:PreviewCache.Hash(png)));
                }
                fields[m.key]=String.Join("\n",properties);
            }
            foreach(var mesh in data.meshes){
                int count=0;
                foreach(var part in mesh.parts){
                    var surface=(GeometryModel3D)displayed.Children[parts.Count];
                    count=((MeshGeometry3D)surface.Geometry).Positions.Count;
                    var copy=new GeometryModel3D(surface.Geometry,surface.Material){BackMaterial=surface.BackMaterial};
                    copy.Freeze();parts.Add(copy);slots.Add(counts.Count);
                    var diffuse=copy.Material as DiffuseMaterial;
                    var image=diffuse==null?null:diffuse.Brush as ImageBrush;
                    var bitmap=image==null?null:image.ImageSource as BitmapSource;
                    if(bitmap!=null && !images.Contains(bitmap))images.Add(bitmap);
                    string signature;
                    if(!signatures.TryGetValue(copy.Material,out signature)){
                        using(var hash=System.Security.Cryptography.SHA256.Create())
                            signature=bitmap==null?(diffuse==null?"":Convert.ToString(diffuse.Brush)):
                                bitmap.PixelWidth+"x"+bitmap.PixelHeight+" "+Convert.ToBase64String(hash.ComputeHash(Pixels(bitmap)));
                        signatures.Add(copy.Material,signature);
                    }
                    string extra;
                    if(part.material!=null && fields.TryGetValue(part.material,out extra))signature+="|"+extra;
                    paint.Add(signature);
                    var mat=(data.materials??new ModelMaterial[0]).FirstOrDefault(x=>x.key==part.material);
                    labels.Add(mat==null?part.texture:mat.name);
                }
                counts.Add(count);
            }
            result.Parts=parts.ToArray();result.Images=images.ToArray();result.Counts=counts.ToArray();
            result.Mesh=slots.ToArray();result.Paint=paint.ToArray();result.Labels=labels.ToArray();
            return result;
        }
        static byte[] Pixels(BitmapSource bitmap){
            if(bitmap.Format!=PixelFormats.Bgra32)bitmap=new FormatConvertedBitmap(bitmap,PixelFormats.Bgra32,null,0);
            var buffer=new byte[checked(bitmap.PixelWidth*bitmap.PixelHeight*4)];
            bitmap.CopyPixels(buffer,bitmap.PixelWidth*4,0);return buffer;
        }

        sealed class Delta {
            public int Faces,Total,Materials,Changed,Area;
            public string Labels;
            public BitmapSource Mask;
            public Model3DGroup[] Models={new Model3DGroup(),new Model3DGroup()};
            public Model3DGroup[] Heat={new Model3DGroup(),new Model3DGroup()};
        }
        // Compare coordinates in the original integer grid, including alpha and missing borders.
        static Delta ComparePixels(BitmapSource a,BitmapSource b,CancellationToken cancel){
            var d=new Delta();
            int w=Math.Max(a.PixelWidth,b.PixelWidth),h=Math.Max(a.PixelHeight,b.PixelHeight);
            if((long)w*h>16777216)throw new InvalidDataException(V("Область сравнения больше 16 Мп.","Comparison area exceeds 16 MP."));
            var left=Pixels(a);var right=Pixels(b);var mask=new byte[w*h*4];
            for(int y=0;y<h;y++){
                cancel.ThrowIfCancellationRequested();
                for(int x=0;x<w;x++){
                    bool l=x<a.PixelWidth && y<a.PixelHeight,r=x<b.PixelWidth && y<b.PixelHeight;
                    if(!l && !r)continue;
                    d.Area++;
                    int i=(y*a.PixelWidth+x)*4,j=(y*b.PixelWidth+x)*4,k=(y*w+x)*4;
                    int diff=0;
                    if(l && r)for(int c=0;c<4;c++)diff=Math.Max(diff,Math.Abs(left[i+c]-right[j+c]));
                    else diff=255;
                    if(diff!=0)d.Changed++;
                    mask[k]=(byte)(!r?255:diff==0?44:42);
                    mask[k+1]=(byte)(!r?177:diff==0?31:50+diff/2);
                    mask[k+2]=(byte)(!r?20:diff==0?24:255);
                    mask[k+3]=255;
                }
            }
            d.Mask=BitmapSource.Create(w,h,96,96,PixelFormats.Bgra32,null,mask,4*w);d.Mask.Freeze();
            return d;
        }
        static GeometryModel3D Posed(VersionData v,int i,MeshPose[] pose){
            if(i>=v.Parts.Length)return null;
            var src=v.Parts[i];if(pose==null)return src;
            var frame=pose[v.Mesh[i]];
            var geo=(MeshGeometry3D)src.Geometry;
            var moved=new MeshGeometry3D{Positions=frame.Points??geo.Positions,TextureCoordinates=geo.TextureCoordinates,TriangleIndices=geo.TriangleIndices};
            var part=new GeometryModel3D(moved,src.Material){BackMaterial=src.BackMaterial};
            if(frame.Transform!=null)part.Transform=frame.Transform;
            part.Freeze();return part;
        }
        static Material Solid(byte r,byte g,byte b){
            var mat=new DiffuseMaterial(new SolidColorBrush(Color.FromRgb(r,g,b)));mat.Freeze();return mat;
        }
        static void Highlight(Model3DGroup group,GeometryModel3D original,Int32Collection indices,Material mat){
            if(indices.Count==0)return;
            var mesh=(MeshGeometry3D)original.Geometry;
            var geo=new MeshGeometry3D{Positions=mesh.Positions,TriangleIndices=indices};
            group.Children.Add(new GeometryModel3D(geo,mat){BackMaterial=mat,Transform=original.Transform});
        }
        static bool SameCorner(MeshGeometry3D a,MeshGeometry3D b,int k){
            int i=a.TriangleIndices[k];
            return i==b.TriangleIndices[k] && a.Positions[i]==b.Positions[i] &&
                a.TextureCoordinates[i]==b.TextureCoordinates[i] && a.Normals.Count==b.Normals.Count &&
                (a.Normals.Count==0 || a.Normals[i]==b.Normals[i]);
        }
        static Delta CompareParts(VersionData[] data,MeshPose[][] pose,CancellationToken cancel){
            var d=new Delta();
            var grey=Solid(87,98,123);var gold=Solid(255,176,35);var red=Solid(255,67,98);
            var labels=new List<string>();
            for(int i=0;i<Math.Max(data[0].Parts.Length,data[1].Parts.Length);i++){
                cancel.ThrowIfCancellationRequested();
                var parts=new[]{Posed(data[0],i,pose[0]),Posed(data[1],i,pose[1])};
                var mesh=parts.Select(x=>x==null?null:(MeshGeometry3D)x.Geometry).ToArray();
                var lengths=mesh.Select(x=>x==null?0:x.TriangleIndices.Count).ToArray();
                bool added=parts[0]==null || parts[1]==null;
                bool material=added || data[0].Paint[i]!=data[1].Paint[i];
                if(material){
                    d.Materials++;
                    labels.Add("#"+(i+1)+" "+(parts[1]==null?data[0]:data[1]).Labels[i]);
                }
                bool moved=added || parts[0].Transform.Value!=parts[1].Transform.Value;
                var changed=new[]{new Int32Collection(),new Int32Collection()};
                var same=new[]{new Int32Collection(),new Int32Collection()};
                for(int k=0;k<Math.Max(lengths[0],lengths[1]);k+=3){
                    bool diff=moved || k>=Math.Min(lengths[0],lengths[1]) ||
                        !SameCorner(mesh[0],mesh[1],k) || !SameCorner(mesh[0],mesh[1],k+1) || !SameCorner(mesh[0],mesh[1],k+2);
                    d.Total++;if(diff)d.Faces++;
                    for(int s=0;s<2;s++)if(k<lengths[s]){
                        var indices=diff?changed[s]:same[s];
                        for(int j=0;j<3;j++)indices.Add(mesh[s].TriangleIndices[k+j]);
                    }
                }
                for(int s=0;s<2;s++)if(parts[s]!=null){
                    d.Models[s].Children.Add(parts[s]);
                    Highlight(d.Heat[s],parts[s],same[s],material?gold:grey);
                    Highlight(d.Heat[s],parts[s],changed[s],red);
                }
            }
            d.Labels=String.Join(" · ",labels);
            foreach(var group in d.Models.Concat(d.Heat))group.Freeze();
            return d;
        }
        internal sealed class VersionView : Window {
            readonly VersionData[] data;
            readonly CancellationTokenSource lifetime=new CancellationTokenSource();
            readonly object samplingGate=new object();
            readonly AnimationSampler[] players=new AnimationSampler[2];
            readonly Grid canvas=new Grid{ClipToBounds=true,Background=new SolidColorBrush(Color.FromRgb(33,40,59))};
            readonly Grid[] layers={new Grid{ClipToBounds=true},new Grid{ClipToBounds=true}};
            readonly Viewport3D[] views={new Viewport3D(),new Viewport3D()};
            readonly Image[] pictures={new Image(),new Image()};
            readonly ComboBox[] maps={new ComboBox(),new ComboBox()};
            readonly ComboBox mode=new ComboBox{MinWidth=128};
            readonly ComboBox clip=new ComboBox{MinWidth=148,MaxWidth=320};
            readonly Slider frame=Bar(0,0,0,180), angle=Bar(-180,180,0,115), zoom=Bar(.25,6,1,100), blend=Bar(0,1,.5,90);
            readonly TextBlock status=new TextBlock{TextWrapping=TextWrapping.Wrap,Margin=new Thickness(4)};
            readonly TextBlock motion=new TextBlock{Margin=new Thickness(5),TextWrapping=TextWrapping.Wrap};
            readonly TextBlock number=new TextBlock{MinWidth=56,VerticalAlignment=VerticalAlignment.Center};
            readonly WrapPanel animation=new WrapPanel();
            readonly CheckBox texture=new CheckBox{VerticalAlignment=VerticalAlignment.Center};
            CancellationTokenSource request;
            Delta result;
            bool initializing=true;
            static Slider Bar(double min,double max,double value,double width){
                return new Slider{Minimum=min,Maximum=max,Value=value,Width=width,VerticalAlignment=VerticalAlignment.Center};
            }
            static void Field(Panel parent,string title,FrameworkElement field){
                var row=new StackPanel{Orientation=Orientation.Horizontal,Margin=new Thickness(3)};
                row.Children.Add(new Label{Content=title,Target=field,VerticalAlignment=VerticalAlignment.Center});
                row.Children.Add(field);parent.Children.Add(row);
            }
            public VersionView(Window owner,VersionData a,VersionData b){
                Owner=owner;WindowStartupLocation=WindowStartupLocation.CenterOwner;
                Title=V("Сравнение версий","Compare versions");data=new[]{a,b};
                Width=Math.Min(1090,SystemParameters.WorkArea.Width);Height=Math.Min(790,SystemParameters.WorkArea.Height);
                MinWidth=590;MinHeight=450;
                SetResourceReference(BackgroundProperty,"MenuPaper");SetResourceReference(ForegroundProperty,"Ink");
                var root=new DockPanel{Margin=new Thickness(10)};Content=root;
                var top=new WrapPanel();var header=new UniformGrid{Columns=2};
                foreach(FrameworkElement element in new FrameworkElement[]{top,header,animation,motion}){
                    DockPanel.SetDock(element,Dock.Top);root.Children.Add(element);
                }
                DockPanel.SetDock(status,Dock.Bottom);root.Children.Add(status);root.Children.Add(canvas);
                var back=new Button{Content=V("← Назад","← Back"),Margin=new Thickness(3)};
                back.Click+=delegate{Close();};top.Children.Add(back);
                mode.ItemsSource=new[]{V("Рядом","Side by side"),V("Наложение","Overlay"),V("Отличия","Differences")};
                mode.SelectedIndex=0;
                Field(top,V("Вид","View"),mode);Field(top,"B",blend);
                Field(top,V("Поворот","Rotation"),angle);Field(top,V("Масштаб","Zoom"),zoom);
                texture.Content=V("Текстуры","Textures");texture.Margin=new Thickness(8,3,3,3);top.Children.Add(texture);
                texture.IsChecked=a.Parts==null;texture.IsEnabled=a.Parts!=null && data.All(x=>x.Images.Length>0);
                for(int s=0;s<2;s++){
                    var row=new DockPanel{Margin=new Thickness(5)};
                    var label=new TextBlock{Text=(s==0?"A    ":"B    ")+data[s].Name,ToolTip=data[s].Name,
                        FontWeight=FontWeights.SemiBold,TextTrimming=TextTrimming.CharacterEllipsis,VerticalAlignment=VerticalAlignment.Center};
                    header.Children.Add(row);
                    maps[s].ItemsSource=data[s].Images.Select((im,i)=>"#"+(i+1)+"   "+im.PixelWidth+" × "+im.PixelHeight).ToArray();
                    maps[s].SelectedIndex=0;maps[s].MinWidth=145;DockPanel.SetDock(maps[s],Dock.Right);
                    row.Children.Add(maps[s]);row.Children.Add(label);
                    maps[s].SelectionChanged+=delegate{Refresh();};
                    canvas.ColumnDefinitions.Add(new ColumnDefinition());
                    canvas.Children.Add(layers[s]);layers[s].Children.Add(views[s]);layers[s].Children.Add(pictures[s]);
                    RenderOptions.SetBitmapScalingMode(pictures[s],BitmapScalingMode.NearestNeighbor);
                }
                Field(animation,V("Движение","Motion"),clip);
                clip.Items.Add(V("Исходная поза","Rest pose"));clip.SelectedIndex=0;
                Field(animation,V("Кадр","Frame"),frame);
                frame.IsSnapToTickEnabled=true;frame.TickFrequency=1;animation.Children.Add(number);
                clip.SelectionChanged+=delegate{
                    if(clip.SelectedIndex<0)return;
                    initializing=true;frame.Value=0;
                    frame.Maximum=clip.SelectedIndex==0?0:players.Min(p=>{
                        var c=p.Clips.First(x=>x.Name==(string)clip.SelectedItem);
                        return Math.Max(0,Math.Ceiling(Math.Round(c.Seconds*c.Rate,4))-1);
                    });
                    initializing=false;Refresh();
                };
                frame.ValueChanged+=delegate{Refresh();};
                texture.Checked+=delegate{Refresh();};texture.Unchecked+=delegate{Refresh();};
                mode.SelectionChanged+=delegate{Draw();};
                blend.ValueChanged+=delegate{layers[1].Opacity=blend.Value;};
                angle.ValueChanged+=delegate{Camera();};zoom.ValueChanged+=delegate{Camera();};
                canvas.MouseWheel+=delegate(object sender,System.Windows.Input.MouseWheelEventArgs e){zoom.Value*=e.Delta>0?1.12:1/1.12;};
                layers[0].SizeChanged+=delegate{Camera();};
                Loaded+=delegate{initializing=false;Refresh();LoadMotion();};
                Closed+=delegate{
                    lifetime.Cancel();if(request!=null)request.Cancel();
                    foreach(var player in players)if(player!=null)player.Dispose();
                };
            }
            async void LoadMotion(){
                if(data.Any(x=>x.Motion==null))return;
                motion.Text=V("Поиск общих клипов…","Finding common clips…");
                var exe=Path.Combine(AppDomain.CurrentDomain.BaseDirectory,"AnimationPlayer","StudioAnimation.exe");
                try{
                    for(int i=0;i<2;i++){
                        var v=data[i];
                        if(i==1 && v.Motion==data[0].Motion && v.Counts.SequenceEqual(data[0].Counts)){
                            players[i]=players[0];break;
                        }
                        var next=await Task.Run(()=>AnimationSampler.Open(exe,v.Motion,v.Counts,lifetime.Token),lifetime.Token);
                        if(lifetime.IsCancellationRequested){next.Dispose();return;}
                        players[i]=next;
                    }
                    var common=players.Select(p=>p.Clips.Where(c=>c.Rate>0 && c.Seconds>0).Select(c=>c.Name)).ToArray();
                    foreach(string name in common[0].Intersect(common[1]))clip.Items.Add(name);
                    motion.Text=clip.Items.Count==1?V("Общих клипов нет.","No shared clips."):"";
                }catch(Exception e){
                    if(!lifetime.IsCancellationRequested)motion.Text=e.GetBaseException().Message;
                }finally{
                    if(clip.Items.Count==1)foreach(var p in players)if(p!=null)p.Dispose();
                }
            }
            bool IsTexture{get{return texture.IsChecked==true;}}
            async void Refresh(){
                if(initializing || lifetime.IsCancellationRequested)return;
                if(request!=null)request.Cancel();
                var current=request=new CancellationTokenSource();
                var cancel=current.Token;
                bool pixels=IsTexture;
                angle.IsEnabled=!pixels;
                animation.Visibility=pixels?Visibility.Collapsed:Visibility.Visible;
                foreach(var field in maps)field.Visibility=pixels?Visibility.Visible:Visibility.Collapsed;
                number.Text="  "+frame.Value+" / "+frame.Maximum;
                status.Text=V("Сравнение…","Comparing…");status.ToolTip=null;
                result=null;
                try{
                    var selected=maps.Select(m=>m.SelectedItem==null?-1:m.SelectedIndex).ToArray();
                    string name=clip.SelectedIndex>0?(string)clip.SelectedItem:null;
                    double n=frame.Value;
                    var delta=await Task.Run(()=>{
                        if(pixels)return ComparePixels(data[0].Images[selected[0]],data[1].Images[selected[1]],cancel);
                        var pose=new MeshPose[2][];
                        if(name!=null)lock(samplingGate){
                            for(int i=0;i<2;i++){
                                cancel.ThrowIfCancellationRequested();
                                if(i==1 && players[0]==players[1]){pose[1]=pose[0];break;}
                                int index=Array.FindIndex(players[i].Clips,c=>c.Name==name);
                                pose[i]=players[i].Sample(index,n/players[i].Clips[index].Rate);
                            }
                        }
                        return CompareParts(data,pose,cancel);
                    },cancel);
                    if(cancel.IsCancellationRequested)return;
                    result=delta;
                    status.Text=pixels?
                        V("Изменено пикселей RGBA  ","Changed RGBA pixels  ")+delta.Changed+" / "+delta.Area+
                        V("    ·    Оранжевый — изменения или только B, голубой — только A.","    ·    Orange — changed or B only, blue — A only."):
                        V("Красный — треугольники и UV  ","Red — triangles and UVs  ")+delta.Faces+" / "+delta.Total+
                        V("    ·    Золотой — изменённые слоты материалов  ","    ·    Gold — changed material slots  ")+delta.Materials+
                        V("    ·    По порядку частей и индексов.","    ·    Matched by part and index order.");
                    if(!String.IsNullOrEmpty(delta.Labels))status.ToolTip=delta.Labels;
                    Draw();
                }catch(Exception e){
                    if(!cancel.IsCancellationRequested){
                        status.Text=e.GetBaseException().Message;
                        foreach(var layer in layers)layer.Visibility=Visibility.Hidden;
                    }
                }finally{if(current==request)request=null;current.Dispose();}
            }
            void Draw(){
                if(result==null)return;
                bool heat=mode.SelectedIndex==2,overlay=mode.SelectedIndex==1;
                bool single=overlay || (heat && IsTexture);
                blend.IsEnabled=overlay;
                for(int s=0;s<2;s++){
                    Grid.SetColumn(layers[s],single?0:s);Grid.SetColumnSpan(layers[s],single?2:1);
                    layers[s].Visibility=s==1 && heat && IsTexture?Visibility.Hidden:Visibility.Visible;
                    layers[s].Opacity=s==1 && overlay?blend.Value:1;
                    pictures[s].Visibility=IsTexture?Visibility.Visible:Visibility.Collapsed;
                    views[s].Visibility=IsTexture?Visibility.Collapsed:Visibility.Visible;
                    views[s].Children.Clear();pictures[s].Source=null;
                    if(IsTexture)pictures[s].Source=heat?result.Mask:data[s].Images[maps[s].SelectedIndex];
                    else{
                        var scene=new Model3DGroup();
                        scene.Children.Add(new AmbientLight(Color.FromRgb(180,180,180)));
                        scene.Children.Add(new DirectionalLight(Colors.White,new Vector3D(-.6,-.9,-1)));
                        scene.Children.Add(heat?result.Heat[s]:result.Models[s]);
                        views[s].Children.Add(new ModelVisual3D{Content=scene});
                    }
                }
                Camera();
            }
            void Camera(){
                if(result==null)return;
                double w=Math.Max(1,layers[0].ActualWidth),h=Math.Max(1,layers[0].ActualHeight);
                if(IsTexture){
                    if(pictures.Any(p=>p.Source==null))return;
                    int width=pictures.Max(p=>((BitmapSource)p.Source).PixelWidth),height=pictures.Max(p=>((BitmapSource)p.Source).PixelHeight);
                    double k=Math.Min(w/width,h/height)*zoom.Value;
                    foreach(var image in pictures){
                        var bitmap=(BitmapSource)image.Source;
                        image.Stretch=Stretch.Fill;image.Width=k*bitmap.PixelWidth;image.Height=k*bitmap.PixelHeight;
                        image.RenderTransform=new TranslateTransform((bitmap.PixelWidth-width)*k*.5,(bitmap.PixelHeight-height)*k*.5);
                    }
                    return;
                }
                var b=result.Models[0].Bounds;b.Union(result.Models[1].Bounds);
                if(b.IsEmpty)return;
                var center=new Point3D(b.X+b.SizeX*.5,b.Y+b.SizeY*.5,b.Z+b.SizeZ*.5);
                double extent=Math.Max(.01,Math.Max(b.SizeY*w/h,Math.Sqrt(b.SizeX*b.SizeX+b.SizeZ*b.SizeZ)));
                var rad=angle.Value*Math.PI/180;
                var dir=new Vector3D(Math.Sin(rad),.08,Math.Cos(rad));
                var camera=new OrthographicCamera(center+dir*(extent+b.SizeY+1)*3,-dir,new Vector3D(0,1,0),extent*1.14/zoom.Value);
                foreach(var view in views)view.Camera=camera;
            }
        }
    }
}

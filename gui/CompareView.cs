using System;
using System.Collections.Generic;
using System.Linq;
using System.Threading;
using System.Threading.Tasks;
using System.Windows;
using System.Windows.Controls;
using System.Windows.Controls.Primitives;
using System.Windows.Media;
using System.Windows.Media.Media3D;
using System.Windows.Media.Imaging;

namespace Svs.ModManager {
    internal sealed class CompareView : Window {
        internal sealed class Side {
            internal ComboBox record=new ComboBox{DisplayMemberPath="Description",IsTextSearchEnabled=true};
            internal ComboBox form=new ComboBox{DisplayMemberPath="VariantName"};
            internal ComboBox texture=new ComboBox();
            internal Viewport3D viewport=new Viewport3D{ClipToBounds=true};
            internal Image image=new Image{Stretch=Stretch.Uniform};
            internal TextBlock note=new TextBlock{TextTrimming=TextTrimming.CharacterEllipsis};
            internal Model3DGroup model;
            internal ModelPreview.VersionData version;
            internal ImageSource[] images;
            internal CancellationTokenSource active;
            internal CatalogRecord Selected {get{return record.SelectedItem as CatalogRecord;}}
        }
        readonly Side[] sides={new Side(),new Side()};
        readonly string python,script,game;
        readonly UniformGrid stats=new UniformGrid{Columns=4};
        readonly Slider angle=new Slider{Minimum=-180,Maximum=180,Value=0};
        readonly Slider zoom=new Slider{Minimum=.6,Maximum=3,Value=1};
        readonly CheckBox textures=new CheckBox();
        readonly Button details=new Button{IsEnabled=false,Margin=new Thickness(9,0,0,0)};
        static string T(string ru,string en){return EditorText.English?en:ru;}
        internal CompareView(Window owner,string python,string script,string game,CatalogRecord[] records,CatalogRecord left,CatalogRecord right){
            this.python=python;this.script=script;this.game=game;
            Owner=owner;Title=T("Сравнение","Compare");WindowStartupLocation=WindowStartupLocation.CenterOwner;
            Width=Math.Min(1100,SystemParameters.WorkArea.Width);Height=Math.Min(820,SystemParameters.WorkArea.Height);MinWidth=650;MinHeight=450;
            var root=new DockPanel{Margin=new Thickness(10)};
            var top=new DockPanel{Margin=new Thickness(6,0,6,9)};
            DockPanel.SetDock(top,Dock.Top);root.Children.Add(top);
            textures.Content=T("Текстуры","Textures");top.Children.Add(textures);
            details.Content=T("Наложение и отличия…","Overlay and differences…");
            details.Click+=delegate{new ModelPreview.VersionView(this,sides[0].version,sides[1].version).ShowDialog();};
            top.Children.Add(details);
            var sliders=new UniformGrid{Columns=2};
            foreach(var input in new[]{angle,zoom}){
                var row=new DockPanel();
                var label=new Label{Content=input==angle?T("Поворот","Rotation"):T("Масштаб","Zoom"),Target=input,Margin=new Thickness(16,0,6,0)};
                row.Children.Add(label);row.Children.Add(input);sliders.Children.Add(row);
                input.ValueChanged+=delegate{Frame();};
            }
            top.Children.Add(sliders);
            textures.Checked+=delegate{Mode();};textures.Unchecked+=delegate{Mode();};
            var scroll=new ScrollViewer{Content=stats,MaxHeight=168,VerticalScrollBarVisibility=ScrollBarVisibility.Auto,Margin=new Thickness(5,5,5,0)};
            scroll.SetResourceReference(BackgroundProperty,"MenuPaper");DockPanel.SetDock(scroll,Dock.Bottom);root.Children.Add(scroll);
            var pair=new UniformGrid{Columns=2};root.Children.Add(pair);Content=root;
            foreach(var item in sides){
                var side=item;
                var panel=new DockPanel{Margin=new Thickness(5)};
                pair.Children.Add(panel);
                foreach(var field in new[]{side.record,side.form,side.texture}){
                    field.Margin=new Thickness(0,0,0,4);DockPanel.SetDock(field,Dock.Top);panel.Children.Add(field);
                }
                DockPanel.SetDock(side.note,Dock.Bottom);panel.Children.Add(side.note);
                var surface=new Grid();surface.SetResourceReference(BackgroundProperty,"MenuPortraitField");
                surface.Children.Add(side.viewport);surface.Children.Add(side.image);panel.Children.Add(surface);
                side.record.ItemsSource=records;
                side.record.SelectionChanged+=delegate{
                    if(side.Selected==null)return;
                    var r=side.Selected;
                    var variants=new[]{r.prefab}.Concat(r.prefabVariants??new GameAsset[0]).Where(a=>a!=null && !String.IsNullOrEmpty(a.asset)).GroupBy(a=>a.asset).Select(g=>g.First()).ToArray();
                    side.form.ItemsSource=variants;side.form.SelectedIndex=variants.Length>0?0:-1;
                    if(variants.Length==0)LoadSide(side);
                    Differences();
                };
                side.form.SelectionChanged+=delegate{if(side.form.SelectedIndex>=0)LoadSide(side);};
                side.texture.SelectionChanged+=delegate{
                    int i=side.texture.SelectedIndex;
                    side.image.Source=i>=0 && side.images!=null && i<side.images.Length?side.images[i]:null;
                };
                side.viewport.SizeChanged+=delegate{Frame();};
                surface.MouseWheel+=delegate(object s,System.Windows.Input.MouseWheelEventArgs e){zoom.Value*=e.Delta>0?1.12:1/1.12;};
            }
            Closed+=delegate{foreach(var side in sides)if(side.active!=null)side.active.Cancel();};
            Loaded+=delegate{
                sides[0].record.SelectedItem=records.Contains(left)?left:records[0];
                sides[1].record.SelectedItem=records.Contains(right)?right:records.FirstOrDefault(r=>r!=sides[0].Selected)??records[0];
            };
            Mode();
        }
        void Mode(){
            foreach(var s in sides){
                s.viewport.Visibility=textures.IsChecked==true?Visibility.Collapsed:Visibility.Visible;
                s.image.Visibility=s.texture.Visibility=textures.IsChecked==true?Visibility.Visible:Visibility.Collapsed;
            }
        }
        void Differences(){
            stats.Children.Clear();
            if(sides.Any(s=>s.Selected==null))return;
            var a=sides[0].Selected.stats??new Dictionary<string,int>();
            var b=sides[1].Selected.stats??new Dictionary<string,int>();
            Action<string,bool> cell=(text,bold)=>stats.Children.Add(new TextBlock{Text=text,Margin=new Thickness(9,3,4,3),FontWeight=bold?FontWeights.Bold:FontWeights.Normal,TextTrimming=TextTrimming.CharacterEllipsis});
            foreach(var h in new[]{T("Параметр","Stat"),sides[0].Selected.Name,sides[1].Selected.Name,T("Разница","Delta")})cell(h,true);
            foreach(string k in a.Keys.Union(b.Keys)){
                int l,r;
                bool one=a.TryGetValue(k,out l),two=b.TryGetValue(k,out r);
                cell(k.ToUpperInvariant(),false);cell(one?l.ToString():"—",false);cell(two?r.ToString():"—",false);
                cell(one && two?((long)r-l).ToString("+0;-0;0"):"—",r!=l);
            }
            stats.Visibility=stats.Children.Count>4?Visibility.Visible:Visibility.Collapsed;
        }
        async void LoadSide(Side s){
            if(s.active!=null)s.active.Cancel();
            var token=new CancellationTokenSource();s.active=token;
            s.version=null;details.IsEnabled=false;
            s.viewport.Children.Clear();s.model=null;s.images=null;s.image.Source=null;s.texture.ItemsSource=null;
            var asset=s.form.SelectedItem as GameAsset;
            if(asset==null){s.note.Text=T("Нет модели","No model");return;}
            s.note.Text=T("Чтение модели…","Reading model…");
            try{
                string title=s.Selected.Name+" · "+asset.VariantName;
                Model3DGroup result=null;
                var version=await Task.Run(()=>ModelPreview.ReadComparison(python,script,game,asset.asset,title,token.Token,out result));
                if(token.IsCancellationRequested)return;
                s.version=version;details.IsEnabled=sides.All(side=>side.version!=null);
                s.model=result;
                var scene=new Model3DGroup();
                scene.Children.Add(new AmbientLight(Color.FromRgb(180,180,180)));
                scene.Children.Add(new DirectionalLight(Colors.White,new Vector3D(-.6,-.9,-1)));
                scene.Children.Add(result);scene.Children.Add(ModelPreview.Platform(result.Bounds));
                s.viewport.Children.Add(new ModelVisual3D{Content=scene});
                s.images=Surfaces(result).Distinct().ToArray();
                s.texture.ItemsSource=s.images.Select((im,i)=>"#"+(i+1)+"    "+im.Width.ToString("0")+" × "+im.Height.ToString("0")).ToArray();
                s.texture.SelectedIndex=0;
                s.note.Text=asset.VariantName+"   ·   "+T("текстур ","textures ")+s.images.Length;
                s.note.ToolTip=asset.asset;Frame();
            }catch(Exception e){if(!token.IsCancellationRequested)s.note.ToolTip=s.note.Text=e.GetBaseException().Message;}
        }
        static IEnumerable<ImageSource> Surfaces(Model3D data){
            var group=data as Model3DGroup;
            if(group!=null){foreach(var image in group.Children.SelectMany(Surfaces))yield return image;yield break;}
            var mesh=data as GeometryModel3D;
            var paint=mesh==null?null:mesh.Material as DiffuseMaterial;
            var brush=paint==null?null:paint.Brush as ImageBrush;
            if(brush!=null && brush.ImageSource!=null)yield return brush.ImageSource;
        }
        void Frame(){
            double radians=angle.Value*Math.PI/180;
            double extent=sides.Where(s=>s.model!=null).Select(s=>{
                var b=s.model.Bounds;
                double ratio=s.viewport.ActualWidth/Math.Max(1,s.viewport.ActualHeight);
                return Math.Max(b.SizeY*Math.Max(.1,ratio),Math.Sqrt(b.SizeX*b.SizeX+b.SizeZ*b.SizeZ));
            }).DefaultIfEmpty(1).Max();
            foreach(var s in sides.Where(t=>t.model!=null)){
                var b=s.model.Bounds;
                var center=new Point3D(b.X+b.SizeX*.5,b.Y+b.SizeY*.5,b.Z+b.SizeZ*.5);
                var direction=new Vector3D(Math.Sin(radians),.1,Math.Cos(radians));
                s.viewport.Camera=new OrthographicCamera(center+direction*extent*4,-direction,new Vector3D(0,1,0),Math.Max(.01,extent*1.17/zoom.Value));
            }
        }
    }
}

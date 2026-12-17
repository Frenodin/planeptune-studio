using System;
using System.Collections.Generic;
using System.Globalization;
using System.Windows;
using System.Windows.Controls;
using System.Windows.Media;
using System.Windows.Media.Media3D;
using System.Windows.Media.Imaging;
using Planeptune.Looks;

namespace Svs.ModManager {
    internal sealed partial class ModelPreview {
        private sealed class HairRig {
            public double[] head {get;set;}
            public string anchors {get;set;}
        }
        private HairRig headRig;
        private bool portrait;
        private StackPanel mountFields,headFields,hairFields,eyeFields;
        private TextBox headTint,headInk,hairBack,hairFront;
        private TextBlock tintTitle;
        private ComboBox headSymbol;
        private string[] mountModes;
        private static readonly string[] symbols={"stock","none","diamond","star","ring","cross"};

        private void BuildHeadFields(Panel panel){
            mountModes=(string[])lookMode.ItemsSource;
            panel.Children.Add(headFields=new StackPanel());
            tintTitle=LookLabel(headFields,"");
            headTint=LookControl(headFields,new TextBox{MaxLength=7},"HeadTint");
            LookLabel(headFields,L("#RRGGBB · пусто для исходного цвета","#RRGGBB · blank for original colour"));
            headFields.Children.Add(eyeFields=new StackPanel());
            LookLabel(eyeFields,L("Символ в глазах","Eye symbol"));
            headSymbol=LookControl(eyeFields,new ComboBox{ItemsSource=new[]{
                L("Исходный","Original"),L("Без символа","None"),L("Ромб","Diamond"),
                L("Звезда","Star"),L("Кольцо","Ring"),L("Крест","Cross")}},"HeadSymbol");
            LookLabel(eyeFields,L("Цвет символа","Symbol colour"));
            headInk=LookControl(eyeFields,new TextBox{MaxLength=7},"HeadInk");
            headSymbol.SelectionChanged+=delegate{headInk.IsEnabled=headSymbol.SelectedIndex>1;};
            headFields.Children.Add(hairFields=new StackPanel());
            LookLabel(hairFields,L("Задние пряди · 50–130 %","Back locks · 50–130 %"));
            hairBack=LookControl(hairFields,new TextBox(),"HairBack");
            LookLabel(hairFields,L("Чёлка · 75–115 %","Fringe · 75–115 %"));
            hairFront=LookControl(hairFields,new TextBox(),"HairFront");
        }
        private void FillHead(string slot,LookEdit e){
            bool hair=slot=="hair";
            lookMode.ItemsSource=hair || slot=="face"?new[]{mountModes[0],mountModes[1],
                hair?L("Настроить причёску","Style hair"):L("Настроить глаза","Style eyes")}:mountModes;
            tintTitle.Text=hair?L("Цвет волос","Hair colour"):L("Цвет радужки","Iris colour");
            hairFields.Visibility=hair?Visibility.Visible:Visibility.Collapsed;
            eyeFields.Visibility=hair?Visibility.Collapsed:Visibility.Visible;
            if(e!=null && e.mode!="style")e=null;
            headTint.Text=e==null || String.IsNullOrEmpty(e.tint)?"":"#"+e.tint;
            headInk.Text=e==null || hair?"#FFF5B1":"#"+e.ink;
            headSymbol.SelectedIndex=e==null || hair?0:Array.IndexOf(symbols,e.symbol);
            hairBack.Text=e==null?"100":(e.back*100).ToString("G15",CultureInfo.InvariantCulture);
            hairFront.Text=e==null?"100":(e.front*100).ToString("G15",CultureInfo.InvariantCulture);
        }
        private bool ReadHead(LookEdit e){
            uint rgb;
            e.tint=headTint.Text.Trim().TrimStart('#').ToUpperInvariant();
            if(e.tint!="" && (e.tint.Length!=6 || !uint.TryParse(e.tint,NumberStyles.AllowHexSpecifier,CultureInfo.InvariantCulture,out rgb)))
                return LookError(headTint,"#RRGGBB");
            if(e.slot=="hair"){
                double back,front;
                if(!Double.TryParse(hairBack.Text.Replace(',','.'),NumberStyles.Float,CultureInfo.InvariantCulture,out back) ||
                    !(back>=50 && back<=130))return LookError(hairBack,"50–130 %");
                if(!Double.TryParse(hairFront.Text.Replace(',','.'),NumberStyles.Float,CultureInfo.InvariantCulture,out front) ||
                    !(front>=75 && front<=115))return LookError(hairFront,"75–115 %");
                e.back=back/100;e.front=front/100;
            }else{
                e.symbol=symbols[headSymbol.SelectedIndex];
                e.ink=headInk.Text.Trim().TrimStart('#').ToUpperInvariant();
                if(e.ink.Length!=6 || !uint.TryParse(e.ink,NumberStyles.AllowHexSpecifier,CultureInfo.InvariantCulture,out rgb)){
                    if(headInk.IsEnabled)return LookError(headInk,"#RRGGBB");
                    e.ink="FFFFFF";
                }
            }
            return true;
        }

        private Matrix3D HeadMatrix(Model3DGroup pose){
            Matrix3D anchor;
            if(pose==animated && lookBonePoses.TryGetValue("Character1_Head",out anchor))return anchor;
            return SocketMatrix(new FittedPart{mountMatrix=headRig.head});
        }
        private static Material HeadColour(Material source,LookEdit e){
            var surface=source as DiffuseMaterial;
            var brush=surface==null?null:surface.Brush as ImageBrush;
            if(brush==null)return source;
            var input=new FormatConvertedBitmap((BitmapSource)brush.ImageSource,PixelFormats.Bgra32,null,0);
            int w=input.PixelWidth,h=input.PixelHeight;
            var data=new byte[w*h*4];input.CopyPixels(data,w*4,0);
            HeadPaint.Apply(data,w,h,false,e.slot=="hair",e.tint,e.symbol??"stock",e.ink??"FFFFFF");
            var copy=brush.Clone();
            copy.ImageSource=BitmapSource.Create(w,h,96,96,PixelFormats.Bgra32,null,data,w*4);
            var paint=new DiffuseMaterial(copy);paint.Freeze();return paint;
        }
        private void RenderHead(Model3DGroup output,Model3DGroup pose,LookEdit e,int index,int first){
            bool hair=e.slot=="hair";
            var parts=exchangeScene.meshes[index].parts;
            var colours=new Dictionary<string,Material>();
            var targets=new List<MeshGeometry3D>();
            for(int j=0;j<parts.Length;j++){
                var source=(GeometryModel3D)pose.Children[first+j];
                var geo=(MeshGeometry3D)source.Geometry;
                var mat=source.Material;
                if(hair || (j>0 && parts[j].texture==parts[1].texture)){
                    if(!colours.TryGetValue(parts[j].texture,out mat))
                        colours[parts[j].texture]=mat=HeadColour(source.Material,e);
                }
                if(hair){
                    geo=new MeshGeometry3D{TriangleIndices=geo.TriangleIndices,TextureCoordinates=geo.TextureCoordinates};
                    targets.Add(geo);
                }
                output.Children.Add(new GeometryModel3D(geo,mat){BackMaterial=mat,Transform=source.Transform});
            }
            if(!hair)return;
            var weights=FloatArray(headRig.anchors);
            var original=(MeshGeometry3D)((GeometryModel3D)pose.Children[first]).Geometry;
            lookUpdates.Add(delegate{
                var points=original.Positions;
                var matrix=HeadMatrix(pose);
                var result=new Point3DCollection(points.Count);
                for(int i=0;i<points.Count;i++){
                    var p=points[i];var moved=p;
                    for(int j=8*i;j<8*i+8;j+=4){
                        double w=weights[j+3];
                        if(w<=0)continue;
                        var anchor=matrix.Transform(new Point3D(weights[j]/w,weights[j+1]/w,weights[j+2]/w));
                        moved+=(p-anchor)*(w*((j==8*i?e.back:e.front)-1));
                    }
                    result.Add(moved);
                }
                result.Freeze();
                foreach(var target in targets)target.Positions=result;
            });
        }
    }
}

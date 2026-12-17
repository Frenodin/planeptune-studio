using System;
using System.Globalization;
using System.IO;
using System.Linq;
using System.Windows;
using System.Windows.Controls;
using System.Windows.Media;
using System.Windows.Media.Imaging;
using System.Windows.Media.Media3D;

namespace Svs.ModManager {
    internal sealed partial class ModelPreview {
        private sealed class LookGlow {
            public string mask {get;set;}
            public string color {get;set;}
            public double power {get;set;}
            public byte Channel(int i,byte source){
                double tint=Convert.ToByte(color.Substring(2*i,2),16)/255.0;
                // Compress highlights in the SDR preview without clipping individual channels.
                double exposure=power<=1?.8*power:1-.2/ power;
                return (byte)Math.Round(exposure*source*tint);
            }
        }
        private ComboBox glowMask;
        private TextBox glowColor,glowPower;
        private StackPanel glowFields;
        private CheckBox showGlow;
        private ModelVisual3D studioLights;
        private Model3DGroup originalLights;
        private void BuildLighting(Panel panel){
            var row=new WrapPanel();panel.Children.Add(row);
            var light=LookControl(row,new ComboBox{ItemsSource=new[]{L("Дневной свет","Daylight"),
                L("Сумерки","Dusk")},SelectedIndex=0,Width=132},"LookLight");
            showGlow=LookControl(row,new CheckBox{Content=L("Свечение","Glow"),IsChecked=true,
                VerticalAlignment=VerticalAlignment.Center},"LookPreviewGlow");
            studioLights=(ModelVisual3D)UI<Viewport3D>("ModelViewport").Children[0];
            originalLights=(Model3DGroup)studioLights.Content;
            light.SelectionChanged+=delegate{
                if(light.SelectedIndex==0){studioLights.Content=originalLights;return;}
                var dim=originalLights.Clone();
                foreach(Light l in dim.Children){
                    var c=l.Color;
                    l.Color=Color.FromRgb((byte)(c.R*.18),(byte)(c.G*.24),(byte)(c.B*.42));
                }
                studioLights.Content=dim;
            };
            showGlow.Click+=delegate{RenderLook(lookPose);};
        }
        private void BuildGlow(Panel panel){
            LookLabel(panel,L("Маска свечения","Glow mask"));
            glowMask=LookControl(panel,new ComboBox(),"LookGlowMask");
            glowFields=new StackPanel();panel.Children.Add(glowFields);
            LookLabel(glowFields,L("Цвет RGB · интенсивность 0–8","RGB colour · intensity 0–8"));
            var row=new WrapPanel();glowFields.Children.Add(row);
            glowColor=LookControl(row,new TextBox{MaxLength=7,Width=115},"LookGlowColor");
            glowPower=LookControl(row,new TextBox{MaxLength=12,Width=85},"LookGlowPower");
            glowMask.SelectionChanged+=delegate{glowFields.Visibility=glowMask.SelectedIndex>0?Visibility.Visible:Visibility.Collapsed;};
        }
        private string[] StockMasks(string key){
            var mount=Mount(key);
            if(mount==null)return new string[0];
            return exchangeScene.meshes.Skip(mount.firstMesh).Take(mount.meshCount)
                .SelectMany(m=>m.parts.Select(p=>p.emission)).ToArray();
        }
        private void FillGlow(LookGlow g){
            int mode=lookMode.SelectedIndex;
            bool native=false;
            if(mode==0 || mode==2)native=StockMasks(SelectedLook.slot).Any(x=>x!=null);
            if(mode==6 && lookPending!=null)native=lookPending.masks!=null && lookPending.masks.Any(x=>x!=null);
            glowMask.Items.Clear();
            glowMask.Items.Add(L("Без изменений","Unchanged"));
            if(native)glowMask.Items.Add(L("Игровая маска","Game mask"));
            if(mode==5){
                glowMask.Items.Add(L("Неоновые линии","Neon lines"));
                if(lookSocket.Text=="LOC_T08" || lookSocket.Text=="LOC_T09"){
                    glowMask.Items.Add(L("Энергия крыльев","Wing energy"));
                    glowMask.Items.Add(L("Линии и энергия","Lines and energy"));
                }
            }
            glowMask.IsEnabled=glowMask.Items.Count>1;
            if(!glowMask.IsEnabled)glowMask.Items[0]=L("Нет доступной маски","No mask available");
            glowMask.SelectedIndex=g==null?0:g.mask=="both"?3:g.mask=="energy"?2:1;
            glowColor.Text=g==null?"#29EEFF":"#"+g.color;
            glowPower.Text=g==null?"1.5":g.power.ToString("R",CultureInfo.InvariantCulture);
        }
        private bool ApplyGlow(LookEdit edit){
            if(glowMask.SelectedIndex<=0)return true;
            string hex=glowColor.Text.Trim().TrimStart('#');
            uint rgb;double power;
            if(hex.Length!=6 || !uint.TryParse(hex,NumberStyles.AllowHexSpecifier,CultureInfo.InvariantCulture,out rgb))
                return LookError(glowColor,L("Цвет в формате #RRGGBB","Use #RRGGBB colour"));
            if(!double.TryParse(glowPower.Text.Replace(',','.'),NumberStyles.Float,CultureInfo.InvariantCulture,out power) ||
                !(power>=0 && power<=8))return LookError(glowPower,L("Интенсивность 0–8","Intensity 0–8"));
            string mask=edit.address!="studio.prism"?"native":glowMask.SelectedIndex==1?"lines":glowMask.SelectedIndex==2?"energy":"both";
            if((mask=="energy" || mask=="both") && edit.socket!="LOC_T08" && edit.socket!="LOC_T09")
                return LookError(glowMask,L("Выберите крепление крыла.","Select a wing socket."));
            edit.glow=new LookGlow{color=hex.ToUpperInvariant(),mask=mask,power=power};
            return true;
        }
        private LookGlow VisibleGlow(LookEdit edit){return showGlow.IsChecked==true?edit.glow:null;}
        private static GeometryModel3D GlowSurface(GeometryModel3D source,string mask,LookGlow g){
            if(g==null || mask==null || g.power==0)return source;
            var bitmap=new BitmapImage();
            using(var stream=new MemoryStream(Convert.FromBase64String(mask))){
                bitmap.BeginInit();bitmap.CacheOption=BitmapCacheOption.OnLoad;
                bitmap.StreamSource=stream;bitmap.EndInit();
            }
            var input=new FormatConvertedBitmap(bitmap,PixelFormats.Bgra32,null,0);
            int w=input.PixelWidth,h=input.PixelHeight;
            var data=new byte[w*h*4];input.CopyPixels(data,w*4,0);
            var ramps=new byte[3,256];
            for(int i=0;i<3;i++)for(int j=0;j<256;j++)ramps[i,j]=g.Channel(2-i,(byte)j);
            for(int i=0;i<data.Length;i+=4)for(int j=0;j<3;j++)data[i+j]=ramps[j,data[i+j]];
            var map=BitmapSource.Create(w,h,96,96,PixelFormats.Bgra32,null,data,w*4);
            var brush=new ImageBrush(map){TileMode=TileMode.Tile,ViewportUnits=BrushMappingMode.Absolute,Viewport=new Rect(0,0,1,1)};
            var paint=new MaterialGroup();
            paint.Children.Add(source.Material);paint.Children.Add(new EmissiveMaterial(brush));
            return new GeometryModel3D(source.Geometry,paint){BackMaterial=paint,Transform=source.Transform};
        }
    }
}

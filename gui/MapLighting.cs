using System;
using System.IO;
using System.Linq;
using System.Windows;
using System.Windows.Automation;
using System.Windows.Controls;
using System.Windows.Media;
using System.Windows.Media.Media3D;

namespace Svs.ModManager
{
    internal sealed partial class ScenePlacement
    {
        public sealed class Lighting {
            public string sky,ambient,sun,fog;
            public double density,intensity,yaw,elevation;
        }
        private float[] sceneLighting;
        private ComboBox LightPreset {get{return Element<ComboBox>("DetailLightPreset");}}
        private Border LightPanel {get{return Element<Border>("DetailLightPanel");}}
        internal static readonly Lighting[] lightPresets={
            new Lighting{sky="#98CFFA",ambient="#9DAAAD",sun="#F4F5F3",fog="#C5E7FF",density=0,intensity=1,yaw=308,elevation=58},
            new Lighting{sky="#F6AA87",ambient="#716887",sun="#FFD598",fog="#DF9D86",density=.014,intensity=1.1,yaw=235,elevation=25},
            new Lighting{sky="#162544",ambient="#485277",sun="#B1D7FF",fog="#263853",density=.023,intensity=.65,yaw=50,elevation=35}
        };
        private void InitEnvironment(){
            Btn("Lighting").Content=Txt("LightTitle").Text=D("Окружение","Environment");
            Btn("Lighting").Click+=delegate{
                if(LightPanel.IsVisible){CloseEnvironment();return;}
                if(draftMap==null || draftError!=null)return;
                CloseAreas();FillLighting();LightPanel.Visibility=Visibility.Visible;
            };
            AutomationProperties.SetName(Btn("LightClose"),D("Закрыть","Close"));
            Btn("LightClose").Click+=delegate {CloseEnvironment();};
            AutomationProperties.SetName(LightPreset,D("Пример","Preset"));
            LightPreset.ItemsSource=new[]{D("Из проекта","From project"),D("День","Day"),D("Закат","Sunset"),D("Лунная ночь","Moonlight")};
            LightPreset.SelectionChanged+=delegate{
                if(LightPreset.SelectedIndex<0 || draftMap==null)return;
                FillLightFields(LightPreset.SelectedIndex==0?draftMap.environment??lightPresets[0]:lightPresets[LightPreset.SelectedIndex-1]);
            };
            string[] keys={"Sky","Ambient","Sun","Intensity","Yaw","Elevation","Fog","Density"};
            string[] titles={D("Небо","Sky"),D("Рассеянный свет","Ambient"),D("Цвет солнца","Sun color"),D("Яркость, ×","Intensity"),
                D("Азимут, °","Azimuth, °"),D("Высота, °","Elevation, °"),D("Цвет тумана","Fog color"),D("Плотность · 0–1","Density · 0–1")};
            for(int i=0;i<keys.Length;i++){
                Txt("Light"+keys[i]+"Label").Text=titles[i];
                AutomationProperties.SetName(Input("Light"+keys[i]),titles[i]);
            }
            Btn("LightPreview").Content=D("Просмотр","Preview");
            Btn("LightSave").Content=D("Сохранить","Save");
            Btn("LightReset").Content=D("Сбросить","Reset");
            Btn("LightPreview").Click+=delegate {EditLighting(false,true);};
            Btn("LightSave").Click+=delegate {EditLighting(false,false);};
            Btn("LightReset").Click+=delegate {EditLighting(true,false);};
        }
        private void CloseEnvironment(){
            LightPanel.Visibility=Visibility.Collapsed;
            if(draftMap!=null && detail!=null){ApplyEnvironment(draftMap.environment);PaintGpu(false);}
        }
        private void FillLighting(){
            LightPreset.SelectedIndex=draftMap.environment==null?1:0;
            FillLightFields(draftMap.environment??lightPresets[0]);
        }
        private void FillLightFields(Lighting p){
            Input("LightSky").Text=p.sky;Input("LightSun").Text=p.sun;
            Input("LightAmbient").Text=p.ambient;Input("LightFog").Text=p.fog;
            Input("LightDensity").Text=ValueText(p.density);Input("LightIntensity").Text=ValueText(p.intensity);
            Input("LightYaw").Text=ValueText(p.yaw);Input("LightElevation").Text=ValueText(p.elevation);
            Txt("LightStatus").Text=D("Примеры освещения редактора. Цвета в формате #RRGGBB. Плотность 0 отключает туман. Сброс вернёт освещение игры.",
                "Editor lighting presets. Use #RRGGBB colors. Density 0 disables fog. Reset restores game lighting.");
        }
        private void ValidateLighting(Lighting p){
            if(p==null)return;
            if(new[]{p.ambient,p.sky,p.sun,p.fog}.Any(c=>c==null || c.Length!=7 || c[0]!='#' || !c.Skip(1).All(Uri.IsHexDigit)))
                throw new FormatException(D("Укажите цвет в формате #RRGGBB.","Enter a #RRGGBB color."));
            if(!(p.density>=0 && p.density<=1 && p.intensity>=0 && p.intensity<=8 &&
                p.yaw>=0 && p.yaw<=360 && p.elevation>=0 && p.elevation<=90))throw new InvalidDataException("Environment");
        }
        private void EditLighting(bool reset,bool preview){
            if(draftMap==null || draftError!=null)return;
            try{
                var p=reset?null:new Lighting{
                    sky=Input("LightSky").Text.Trim(),ambient=Input("LightAmbient").Text.Trim(),
                    sun=Input("LightSun").Text.Trim(),fog=Input("LightFog").Text.Trim(),
                    intensity=ReadCoordinate("LightIntensity",0,8),density=ReadCoordinate("LightDensity",0,1),
                    yaw=ReadCoordinate("LightYaw",0,360),elevation=ReadCoordinate("LightElevation",0,90)};
                ValidateLighting(p);
                if(preview){ApplyEnvironment(p);PaintGpu(false);}
                else{
                    var next=NextDraft();next.environment=p;
                    CommitDraft(next,true,false);ApplyEnvironment(p);FillLighting();PaintGpu(false);UpdateToolButtons();
                }
                Txt("LightStatus").Text=(preview?D("Предпросмотр без записи.","Unsaved preview."):reset?D("Восстановлено.","Restored."):D("Сохранено.","Saved."))+
                    (UseGpu?"":D(" Туман виден в DirectX 11."," Fog preview requires DirectX 11."));
            }catch(Exception e){Txt("LightStatus").Text=e.GetBaseException().Message;}
        }
        private void ApplyEnvironment(Lighting p){
            var sky=Element<Border>("DetailSky");
            var lamps=Element<ModelVisual3D>("DetailLights");
            var group=new Model3DGroup();
            if(p==null){
                sceneLighting=null;
                sky.Background=new LinearGradientBrush(Color.FromRgb(116,183,236),Color.FromRgb(225,237,246),90);
                group.Children.Add(new AmbientLight(Color.FromRgb(157,170,173)));
                group.Children.Add(new DirectionalLight(Color.FromRgb(244,245,243),new Vector3D(-.45,-.9,-.35)));
            }else{
                var ambient=(Color)ColorConverter.ConvertFromString(p.ambient);
                var sun=(Color)ColorConverter.ConvertFromString(p.sun);
                var fog=(Color)ColorConverter.ConvertFromString(p.fog);
                sky.Background=new SolidColorBrush((Color)ColorConverter.ConvertFromString(p.sky));
                double a=p.yaw*Math.PI/180,b=p.elevation*Math.PI/180;
                var dir=new Vector3D(Math.Sin(a)*Math.Cos(b),-Math.Sin(b),-Math.Cos(a)*Math.Cos(b));
                group.Children.Add(new AmbientLight(ambient));
                group.Children.Add(new DirectionalLight(Color.FromRgb((byte)Math.Min(255,sun.R*p.intensity),
                    (byte)Math.Min(255,sun.G*p.intensity),(byte)Math.Min(255,sun.B*p.intensity)),dir));
                sceneLighting=new[]{ambient.R/255f,ambient.G/255f,ambient.B/255f,0f,sun.R/255f,sun.G/255f,sun.B/255f,(float)p.intensity,
                    (float)-dir.X,(float)-dir.Y,(float)-dir.Z,0f,fog.R/255f,fog.G/255f,fog.B/255f,(float)p.density};
            }
            lamps.Content=group;
        }
    }
}

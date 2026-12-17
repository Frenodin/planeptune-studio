using System;
using System.Windows;
using System.Windows.Controls;
using System.Windows.Threading;

namespace Svs.ModManager {
    internal sealed partial class ModelPreview {
        private SceneGpu worldGpu;
        private bool queuedGpu,worldClosed;
        private float[] worldLight;
        private void InitWorldGpu(){
            var toggle=UI<CheckBox>("WorldAcceleration");
            toggle.Visibility=Visibility.Visible;
            toggle.Checked+=delegate{RequestWorldFrame();};
            toggle.Unchecked+=delegate{StopWorldGpu();};
            window.Closed+=delegate{worldClosed=true;StopWorldGpu();};
            toggle.IsChecked=true;
        }
        private void StopWorldGpu(){
            var old=worldGpu;worldGpu=null;
            UI<Image>("WorldOutput").Visibility=Visibility.Collapsed;
            UI<Viewport3D>("ModelViewport").Opacity=1;
            if(old!=null)old.Dispose();
        }
        private void RequestWorldFrame(){
            if(queuedGpu || worldClosed || model==null || model.Content==null || record.prefab==null ||
               record.prefab.asset!="@world.glb")return;
            var toggle=UI<CheckBox>("WorldAcceleration");
            if(toggle.IsChecked!=true)return;
            queuedGpu=true;
            window.Dispatcher.BeginInvoke(DispatcherPriority.Render,new Action(delegate{
                queuedGpu=false;
                if(worldClosed || !window.IsVisible || toggle.IsChecked!=true || model.Content==null)return;
                var host=UI<Image>("WorldOutput");
                var viewport=UI<Viewport3D>("ModelViewport");
                if(viewport.ActualWidth<1 || viewport.ActualHeight<1)return;
                try{
                    if(worldGpu==null){
                        worldGpu=new SceneGpu();
                        worldGpu.Open(window,host,model);
                    }
                    worldGpu.World=true;
                    worldGpu.Shade=shade;worldGpu.Mirror=waterMirror;
                    worldGpu.ShadowStrength=climate!=null && climate.shadows && climate.power>0?climate.strength:0;
                    worldGpu.Water.Clear();
                    if(climate!=null && climate.reflection && climateObjects!=null){
                        double distance=Double.PositiveInfinity;
                        foreach(var p in climateObjects){
                            var obj=climateWorld.entries[p.Value];
                            if(obj.kind!="water" || camera.Position.Y<=obj.y || !viewport.Children.Contains(p.Key))continue;
                            double d=(camera.Position-new System.Windows.Media.Media3D.Point3D(obj.x,obj.y,obj.z)).Length;
                            if(d<distance){distance=d;worldGpu.Plane=obj.y;}
                        }
                        if(!Double.IsPositiveInfinity(distance))foreach(var p in climateObjects){
                            var obj=climateWorld.entries[p.Value];
                            if(obj.kind=="water" && Math.Abs(obj.y-worldGpu.Plane)<.01)worldGpu.Water.Add(p.Key);
                        }
                    }
                    worldGpu.Render(viewport,true,worldLight);
                    host.Visibility=Visibility.Visible;
                    viewport.Opacity=0;
                    toggle.ToolTip=WL("Экземпляры / вызовы","Instances / draws")+"  "+worldGpu.Count+" / "+worldGpu.Calls+((worldGpu.Passes&1)!=0?WL(" · Тени 2048"," · Shadows 2048"):"")+((worldGpu.Passes&2)!=0?WL(" · Отражения"," · Reflections"):"");
                }catch(Exception ex){
                    toggle.IsChecked=false;
                    toggle.ToolTip=WL("Включён WPF. ","Using WPF. ")+ex.GetBaseException().Message;
                    status.Text=toggle.ToolTip.ToString();
                }
            }));
        }
    }
}

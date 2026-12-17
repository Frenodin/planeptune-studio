using System;
using System.IO;
using System.Linq;
using System.Threading;
using System.Threading.Tasks;
using System.Collections.Generic;
using System.Windows;
using System.Windows.Controls;
using System.Windows.Media;
using System.Windows.Media.Animation;
using System.Windows.Media.Media3D;
using System.Windows.Threading;

namespace Svs.ModManager {
    internal sealed partial class ModelPreview {
        internal sealed class StoryRig : IDisposable {
            public Model3DGroup model;
            public AnimationSampler sampler;
            public int[] counts;
            public double floor;
            public void Dispose(){if(sampler!=null)sampler.Dispose();}
        }

        internal static StoryRig OpenStory(string python,string script,string game,string exe,string asset,CancellationToken cancel){
            var scene=ReadScene(python,script,game,asset,cancel,null,true);
            var model=CreateModel(scene,cancel);
            var counts=scene.meshes.Select(m=>m.parts.Length).ToArray();
            if(scene.animation==null || counts.Sum()!=model.Children.Count)throw new InvalidDataException(asset);
            int i=0;
            var sizes=counts.Select(n=>{
                var g=(GeometryModel3D)model.Children[i];i+=n;
                return ((MeshGeometry3D)g.Geometry).Positions.Count;
            }).ToArray();
            return new StoryRig{model=model,counts=counts,floor=scene.animation.floorY,
                sampler=AnimationSampler.Open(exe,scene.animation,sizes,cancel)};
        }
    }

    internal sealed partial class ScenePlayer {
        public string python,modelScript,game,animationExe;
        readonly Viewport3D stage=new Viewport3D{Name="StoryStage",ClipToBounds=true,IsHitTestVisible=false};
        readonly CheckBox useStage=new CheckBox{Content="3D",IsChecked=true,Foreground=Brushes.White,VerticalAlignment=VerticalAlignment.Center,Margin=new Thickness(10,0,0,0)};
        readonly Dictionary<int,Performer> cast=new Dictionary<int,Performer>();
        readonly DispatcherTimer frames=new DispatcherTimer{Interval=TimeSpan.FromMilliseconds(50)};
        readonly System.Diagnostics.Stopwatch elapsed=System.Diagnostics.Stopwatch.StartNew();
        sealed class Performer : IDisposable {
            public ModelPreview.StoryRig rig;
            public ModelVisual3D view=new ModelVisual3D();
            public ScaleTransform3D size=new ScaleTransform3D();
            public TranslateTransform3D shake=new TranslateTransform3D();
            public TranslateTransform3D offset=new TranslateTransform3D();
            public AxisAngleRotation3D facing=new AxisAngleRotation3D(new Vector3D(0,1,0),0);
            public GeometryModel3D[] parts;
            public int clip,version;
            public double start;
            public bool busy,removed;
            public void Dispose(){removed=true;rig.Dispose();}
            public void Motion(bool battle,double clock){
                var clips=rig.sampler.Clips;
                int n=Array.FindIndex(clips,c=>c.Name.Contains(battle?"_BT_Idle":"_DG_Idle"));
                if(n<0)n=Array.FindIndex(clips,c=>c.Name.Contains("_Idle"));
                if(n<0)throw new InvalidDataException("Idle");
                clip=n;version++;start=clock;
            }
            public async Task Animate(double clock){
                if(busy || removed)return;
                busy=true;
                try{
                    int v=version,k=clip;
                    double t=Math.Floor(20*Math.Max(0,clock-start))/20%Math.Max(.01,rig.sampler.Clips[k].Seconds);
                    var sample=await Task.Run(()=>rig.sampler.Sample(k,t));
                    if(removed || v!=version)return;
                    int index=0;
                    for(int i=0;i<sample.Length;i++)for(int j=0;j<rig.counts[i];j++){
                        var g=parts[index++];
                        if(sample[i].Points!=null)((MeshGeometry3D)g.Geometry).Positions=sample[i].Points;
                        else g.Transform=sample[i].Transform;
                    }
                }finally{busy=false;}
            }
        }
        void Dismiss(int id){
            foreach(int k in cast.Keys.Where(x=>id==-1 || x==id).ToArray()){
                var p=cast[k];stage.Children.Remove(p.view);cast.Remove(k);p.Dispose();
            }
        }
        void SetupStage(Grid layout){
            stage.Camera=new PerspectiveCamera(new Point3D(0,1.02,3.8),new Vector3D(0,0,-1),new Vector3D(0,1,0),48);
            stage.Children.Add(new ModelVisual3D{Content=new AmbientLight(Color.FromRgb(184,184,184))});
            stage.Children.Add(new ModelVisual3D{Content=new DirectionalLight(Colors.White,new Vector3D(.3,-.4,-1))});
            Grid.SetZIndex(stage,-1);layout.Children.Add(stage);
            useStage.IsEnabled=python!=null;
            useStage.IsChecked=python!=null;
            useStage.ToolTip=L("Игровые 3D-модели и адаптированные позы","Game models and adapted poses");
            useStage.Unchecked+=delegate{stage.Visibility=Visibility.Hidden;};
            useStage.Checked+=delegate{stage.Visibility=Visibility.Visible;};
            frames.Tick+=async delegate{
                if(useStage.IsChecked!=true)return;
                foreach(var pair in cast.ToArray()){
                    try{await pair.Value.Animate(elapsed.Elapsed.TotalSeconds);}
                    catch(Exception e){if(!pair.Value.removed){Dismiss(pair.Key);Note(e.Message);}}
                }
            };
            frames.Start();
        }
        async Task Spawn(int key,CatalogRecord[] records){
            Dismiss(key);
            if(python==null){trace.Omit(L("3D недоступно","3D unavailable"));return;}
            var asset=records.Where(c=>c.kind=="hero").SelectMany(c=>new[]{c.model==key?c.prefab:null}
                .Concat(c.prefabVariants??new GameAsset[0]).Where(a=>a!=null && (a==c.prefab || a.modelId==key))).FirstOrDefault();
            if(asset==null || cast.Count>=6){Unsupported("3D #"+key);return;}
            Note(L("Загрузка модели #","Loading model #")+key);
            Performer p=null;
            try{
                var token=stop.Token;
                var rig=await Task.Run(()=>ModelPreview.OpenStory(python,modelScript,game,animationExe,asset.asset,token),token);
                p=new Performer{rig=rig};
                token.ThrowIfCancellationRequested();
                var body=new Model3DGroup();
                p.parts=rig.model.Children.Cast<GeometryModel3D>().Select(g=>{
                    var mesh=(MeshGeometry3D)g.Geometry;
                    return new GeometryModel3D(new MeshGeometry3D{Positions=mesh.Positions,TextureCoordinates=mesh.TextureCoordinates,TriangleIndices=mesh.TriangleIndices},g.Material){BackMaterial=g.BackMaterial};
                }).ToArray();
                foreach(var g in p.parts)body.Children.Add(g);
                p.view.Content=body;
                var move=new Transform3DGroup();
                move.Children.Add(new TranslateTransform3D(0,-rig.floor,0));
                move.Children.Add(p.size);move.Children.Add(new RotateTransform3D(p.facing));move.Children.Add(p.offset);move.Children.Add(p.shake);
                p.view.Transform=move;
                p.Motion(false,elapsed.Elapsed.TotalSeconds);
                await p.Animate(p.start);
                token.ThrowIfCancellationRequested();
                stage.Children.Add(p.view);cast.Add(key,p);
            }catch(Exception e){
                if(p!=null)p.Dispose();
                if(stop.IsCancellationRequested)throw;
                Unsupported("3D #"+key+" · "+e.GetBaseException().Message);
            }
        }
        async Task ActorCommand(string[] r,CatalogRecord[] records){
            int id=Int32.Parse(r[1]);
            if(r[0]=="eCHARA_CREATE"){await Spawn(id,records);return;}
            if(r[0]=="eCHARA_DELETE"){Dismiss(id);return;}
            Performer p;
            if(!cast.TryGetValue(id,out p)){trace.Omit(L("Нет модели #","No model #")+id);return;}
            switch(r[0]){
                case "eCHARA_SET_IN_POS":case "eCHARA_SET_POS":{
                    double x=Num(r[2])*1.9,y=Num(r[3]),z=Num(r[4]);
                    var dt=TimeSpan.FromSeconds(r[0]=="eCHARA_SET_POS"?Math.Min(10,Math.Max(0,Num(r[5]))):0);
                    p.offset.BeginAnimation(TranslateTransform3D.OffsetXProperty,new DoubleAnimation(x,dt));
                    p.offset.BeginAnimation(TranslateTransform3D.OffsetYProperty,new DoubleAnimation(y,dt));
                    p.offset.BeginAnimation(TranslateTransform3D.OffsetZProperty,new DoubleAnimation(z,dt));
                    p.facing.BeginAnimation(AxisAngleRotation3D.AngleProperty,new DoubleAnimation(-x*16,dt));
                    if(dt.TotalSeconds>0)await Task.Delay(dt,stop.Token);
                    break;
                }
                case "eCHARA_SET_SCALE":{
                    var d=TimeSpan.FromSeconds(Math.Max(0,Math.Min(10,Num(r[4]))));
                    double x=Num(r[2]),y=Num(r[3]);
                    p.size.BeginAnimation(ScaleTransform3D.ScaleXProperty,new DoubleAnimation(x,d));
                    p.size.BeginAnimation(ScaleTransform3D.ScaleYProperty,new DoubleAnimation(y,d));
                    p.size.BeginAnimation(ScaleTransform3D.ScaleZProperty,new DoubleAnimation(Math.Abs(x),d));break;
                }
                case "eCHARA_SET_ALPHA":{
                    var d=TimeSpan.FromSeconds(Math.Max(0,Math.Min(10,Num(r[3]))));
                    foreach(var part in p.parts){
                        var mat=part.Material as DiffuseMaterial;
                        if(mat==null || mat.Brush==null)continue;
                        var copy=mat.CloneCurrentValue();
                        copy.Brush.BeginAnimation(Brush.OpacityProperty,new DoubleAnimation(Math.Max(0,Math.Min(1,Num(r[2]))),d));
                        part.Material=part.BackMaterial=copy;
                    }
                    break;
                }
                case "eCHARA_ADD_POS":{
                    int last=Array.FindLastIndex(r,a=>!String.IsNullOrEmpty(a));
                    var d=TimeSpan.FromSeconds(last>=4?Math.Min(10,Math.Max(0,Num(r[last]))):0);
                    p.offset.BeginAnimation(TranslateTransform3D.OffsetXProperty,new DoubleAnimation(p.offset.OffsetX+Num(r[2])*1.9,d));
                    p.offset.BeginAnimation(TranslateTransform3D.OffsetYProperty,new DoubleAnimation(p.offset.OffsetY+Num(r[3]),d));break;
                }
                case "eCHARA_SET_POSE":p.Motion(r[2]=="2",elapsed.Elapsed.TotalSeconds);break;
                case "eCHARA_SET_ORDER":if(r.Length>2 && r[2]!="")p.offset.OffsetZ=Num(r[2])*.002;break;
                case "eCHARA_SET_OFFSET":
                    if(r.Skip(2).Any(x=>x!="" && Num(x)!=0))Unsupported(r[0]);break;
            }
        }
    }
}

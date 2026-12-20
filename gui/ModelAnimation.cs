using System;
using Planeptune.Characters;
using System.Diagnostics;
using System.Globalization;
using System.IO;
using System.Linq;
using System.Threading;
using System.Threading.Tasks;
using System.Windows;
using System.Windows.Automation;
using System.Windows.Controls;
using System.Windows.Media.Media3D;
using System.Windows.Threading;

namespace Svs.ModManager
{
    internal sealed partial class ModelPreview
    {
        private readonly Stopwatch motionClock=new Stopwatch();
        private readonly DispatcherTimer motionTimer=new DispatcherTimer {Interval=TimeSpan.FromSeconds(1.0/30)};
        private ComboBox clips,faceMenu;
        private GeometryModel3D facePart;
        private Material[] expressionSet;
        private System.Windows.Media.MediaPlayer speech;
        private byte[] voiceLevels;
        private Button voiceButton;
        private readonly DispatcherTimer lipTimer=new DispatcherTimer {Interval=TimeSpan.FromMilliseconds(20)};
        private void StopSpeech()
        {
            lipTimer.Stop();
            var old=speech;speech=null;
            if(old!=null)old.Close();
            voiceLevels=null;
            voiceButton.Content=EditorText.English?"Voice…":"Голос…";
            faceMenu.IsEnabled=clips.SelectedIndex>0;
            SetExpression(seek.Value);
        }
        private void PreviewSpeech(string path)
        {
            StopSpeech();
            try {
                if(new FileInfo(path).Length>6000000)throw new InvalidDataException("WAV ≤ 30 s");
                voiceLevels=VoiceEnvelope.Read(File.ReadAllBytes(path));
                var player=speech=new System.Windows.Media.MediaPlayer();
                faceMenu.SelectedIndex=0;
                faceMenu.IsEnabled=false;
                voiceButton.Content=EditorText.English?"Stop":"Стоп";
                player.MediaEnded+=delegate{if(player==speech)StopSpeech();};
                player.MediaFailed+=(s,e)=>{if(player==speech){StopSpeech();MotionNotice(e.ErrorException.Message,true);}};
                player.Open(new Uri(path,UriKind.Absolute));
                player.Play();
                lipTimer.Start();
            } catch(Exception e){StopSpeech();MotionNotice(e.Message,true);}
        }
        private void SetExpression(double seconds){
            if(facePart==null || expressionSet==null)return;
            int index=faceMenu.SelectedIndex-1;
            if(index<0){
                double t=speech==null?seconds:speech.Position.TotalSeconds;
                int phase=(int)(t*10)%10;
                int mouth=speech==null?Math.Min(phase,9-phase):VoiceEnvelope.At(voiceLevels,(long)(t*1000));
                bool blink=t%2.1>.42 && t%2.1<.56;
                index=expressionSet.Length>=10 && mouth%2!=0 ? (blink?8:6)+(mouth-1)/2 : (blink?3:0)+(mouth+1)/2;
            }
            facePart.Material=facePart.BackMaterial=expressionSet[index];
        }
        private void PrepareExpressions(SceneData scene){
            var images=scene.animation.imported==null?null:scene.animation.imported.expressions;
            if(images==null || images.Length!=6 && images.Length!=10)return;
            int part=Array.FindIndex(scene.meshes[0].parts,x=>x.texture=="face");
            if(part<0)return;
            facePart=surfaces[0][part];
            var labels=new System.Collections.Generic.List<string>{EditorText.English?"Demo":"Показ мимики"};
            expressionSet=new Material[images.Length];
            for(int i=0;i<images.Length;i++){
                using(var stream=new MemoryStream(Convert.FromBase64String(images[i]))){
                    var image=System.Windows.Media.Imaging.BitmapFrame.Create(stream,System.Windows.Media.Imaging.BitmapCreateOptions.PreservePixelFormat,System.Windows.Media.Imaging.BitmapCacheOption.OnLoad);
                    var brush=new System.Windows.Media.ImageBrush(image){TileMode=System.Windows.Media.TileMode.Tile,ViewportUnits=System.Windows.Media.BrushMappingMode.Absolute,Viewport=new Rect(0,0,1,1)};
                    var material=new DiffuseMaterial(brush);material.Freeze();expressionSet[i]=material;
                }
                bool closed=i>=3 && i<=5 || i>=8;
                int mouth=i<6?i%3*2:i%2*2+1;
                labels.Add((closed?(EditorText.English?"Blink":"Моргание"):(EditorText.English?"Open eyes":"Открыты"))+" · "+mouth);
            }
            faceMenu.ItemsSource=labels;faceMenu.SelectedIndex=0;
            faceMenu.ToolTip=EditorText.English?"Eye state and mouth pose. Demo cycles through expressions.":"Состояние век и поза рта. В показе выражения меняются автоматически.";
            var missing=scene.animation.imported.missingChannels;
            if(missing!=null && missing.Length>0){
                var names=missing.Select(k=>EditorText.English?k:k.Replace("mouth","рот").Replace("blink","веки"));
                faceMenu.ToolTip+="\n"+(EditorText.English?"Missing or identical poses · ":"Отсутствуют или совпадают позы · ")+String.Join(", ",names);
            }
            faceMenu.Visibility=voiceButton.Visibility=Visibility.Visible;
        }
        private Slider seek;
        private Button play;
        private CheckBox loop;
        private TextBlock time, notice;
        private FrameworkElement motionPanel;
        private AnimationSampler sampler;
        private CancellationTokenSource opening;
        private Model3DGroup rest, animated;
        private GeometryModel3D[][] surfaces;
        private Rect3D viewBounds;
        private double nativeFloor;
        private Rect3D motionBounds;
        private bool updatingTime, sampling, requested;
        private double startSeconds;
        private int poseVersion;
        private sealed class FittingMotion
        {
            public string Name;
            public double Phase;
            public bool Playing, Repeat;
        }
        private FittingMotion fittingMotion;

        private void InitializeAnimation()
        {
            clips=(ComboBox)window.FindName("MotionClips");
            seek=(Slider)window.FindName("MotionSeek");
            loop=(CheckBox)window.FindName("MotionLoop");
            play=(Button)window.FindName("MotionPlay");
            time=(TextBlock)window.FindName("MotionTime");
            notice=(TextBlock)window.FindName("MotionNotice");
            motionPanel=(FrameworkElement)window.FindName("MotionPanel");
            faceMenu=UI<ComboBox>("MotionFace");
            voiceButton=UI<Button>("MotionVoice");
            voiceButton.ToolTip="WAV · PCM16 · 8–48 kHz · mono/stereo · ≤30 s";
            voiceButton.Click+=delegate{
                if(speech!=null){StopSpeech();return;}
                var wav=new Microsoft.Win32.OpenFileDialog{Filter="WAV|*.wav"};
                if(wav.ShowDialog(window)==true)PreviewSpeech(wav.FileName);
            };
            lipTimer.Tick+=delegate{SetExpression(seek.Value);};
            window.Closed+=delegate{StopSpeech();};
            StopSpeech();
            faceMenu.SelectionChanged+=delegate{SetExpression(seek.Value);};
            UI<Button>("EditNativeClip").Content=EditorText.English?"Edit clip…":"Правка клипа…";
            UI<Button>("EditNativeClip").Click+=delegate{EditNative();};
            InitializeImportPlayback();
            clips.SelectionChanged+=delegate { SelectClip(); };
            seek.ValueChanged+=delegate {
                if (updatingTime || clips.SelectedIndex<1) return;
                PauseMotion();
                poseVersion++;
                SetTime(seek.Value);
                RequestPose();
            };
            play.Click+=delegate {
                if (sampler==null) return;
                if (motionClock.IsRunning) { PauseMotion(); return; }
                if (clips.SelectedIndex==0) {
                    int idle=Array.FindIndex(sampler.Clips,c=>c.Name.Contains("_DG_Idle"));
                    if (idle<0) idle=Array.FindIndex(sampler.Clips,c=>c.Name.Contains("_Idle"));
                    clips.SelectedIndex=idle<0 ? 1 : idle+1;
                }
                StartMotion();
            };
            motionTimer.Tick+=delegate {
                double seconds=startSeconds+motionClock.Elapsed.TotalSeconds*playRate;
                if (seconds>=seek.Maximum) {
                    if (loop.IsChecked==true) seconds%=seek.Maximum;
                    else {seconds=seek.Maximum; PauseMotion();}
                }
                SetTime(seconds);
                RequestPose();
            };
        }

        private void PauseMotion()
        {
            motionTimer.Stop();
            motionClock.Reset();
            play.Content=EditorText.T("Воспроизвести");
        }

        private void StartMotion()
        {
            if (seek.Value>=seek.Maximum) SetTime(0);
            startSeconds=seek.Value;
            motionClock.Restart();
            play.Content=EditorText.T("Пауза");
            motionTimer.Start();
            RequestPose();
        }

        private void RememberFittingMotion()
        {
            if (!fitting || sampler==null) return;
            var clip=clips.SelectedItem as MotionClip;
            fittingMotion=clip!=null && clips.SelectedIndex>0 ? new FittingMotion {
                Name=clip.Name,Phase=seek.Value/clip.Seconds,Playing=motionClock.IsRunning,Repeat=loop.IsChecked==true} : null;
        }

        private void RestoreFittingMotion()
        {
            var saved=fittingMotion;
            fittingMotion=null;
            if (saved==null) return;
            int index=Array.FindIndex(sampler.Clips,c=>c.Name==saved.Name);
            if (index<0) {
                int suffix=saved.Name.LastIndexOf("_C",StringComparison.Ordinal);
                if (suffix>0) index=Array.FindIndex(sampler.Clips,c=>c.Name.StartsWith(saved.Name.Substring(0,suffix+2),StringComparison.Ordinal));
            }
            if (index<0) return;
            clips.SelectedIndex=index+1;
            loop.IsChecked=saved.Repeat;
            poseVersion++;
            SetTime(saved.Phase*seek.Maximum);
            if (saved.Playing) StartMotion(); else RequestPose();
        }

        private void EndAnimation()
        {
            PauseMotion();
            if (opening!=null) { opening.Cancel(); opening=null; }
            if (sampler!=null) { var old=sampler; sampler=null; old.Dispose(); }
            requested=false; sampling=false; poseVersion++;
            UI<Button>("EditNativeClip").Visibility=Visibility.Collapsed;
            clips.ItemsSource=null;
            importedClip=null;
            UI<WrapPanel>("MotionExtra").Visibility=Visibility.Collapsed;
            playRate=1;
            StopSpeech();voiceButton.Visibility=Visibility.Collapsed;
            facePart=null;expressionSet=null;faceMenu.ItemsSource=null;faceMenu.Visibility=Visibility.Collapsed;
            rest=null; animated=null; surfaces=null;
            lookBonePoses.Clear();
            motionPanel.Visibility=Visibility.Collapsed;
        }

        private void MotionNotice(string message,bool error)
        {
            motionPanel.Visibility=Visibility.Visible;
            notice.Text=message;
            notice.Visibility=Visibility.Visible;
            clips.IsEnabled=play.IsEnabled=seek.IsEnabled=loop.IsEnabled=false;
            AutomationProperties.SetItemStatus(notice,error ? EditorText.T("Ошибка") : "");
        }

        private async void OpenAnimation(SceneData scene,Model3DGroup original)
        {
            if (scene.animation==null) {
                MotionNotice(scene.animationError ?? EditorText.T("Для этой модели нет игрового контроллера анимации."),scene.animationError!=null);
                return;
            }
            MotionNotice(EditorText.T("Открываем игровые анимации…"),false);
            rest=original;
            nativeFloor=scene.animation.floorY;
            motionBounds=Rect3D.Empty;
            var selection=new CancellationTokenSource();
            opening=selection;
            try {
                int child=0;
                int[] counts=scene.meshes.Select(mesh=>{
                    var first=(GeometryModel3D)original.Children[child]; child+=mesh.parts.Length;
                    return ((MeshGeometry3D)first.Geometry).Positions.Count;
                }).ToArray();
                string exe=Path.Combine(AppDomain.CurrentDomain.BaseDirectory,"AnimationPlayer","StudioAnimation.exe");
                var bones=scene.outfit!=null && scene.outfit.form=="hdd" ? LookBones:null;
                var client=await Task.Run(()=>AnimationSampler.Open(exe,scene.animation,counts,selection.Token,bones),selection.Token);
                if (selection.IsCancellationRequested) {client.Dispose(); return;}
                sampler=client;
                if (client.Clips.Length==0) {
                    client.Dispose(); sampler=null;
                    MotionNotice(EditorText.T("В контроллере нет клипов движения."),false); return;
                }
                CreateAnimatedSurfaces(original,scene.meshes);
                PrepareExpressions(scene);
                clips.ToolTip=scene.animation.controller+"\n"+scene.animation.controllerBundle;
                clips.IsEnabled=play.IsEnabled=true;
                notice.Visibility=Visibility.Collapsed;
                clips.ItemsSource=new[]{new MotionClip{Name=EditorText.T("Исходная поза")}}.Concat(client.Clips).ToArray();
                clips.SelectedIndex=0;
                if(scene.animation.imported!=null){
                    ShowImportPlayback(scene.animation.imported);
                    clips.SelectedIndex=1;
                    StartMotion();
                }else if(reopenNative!=null){
                    var name=reopenNative;reopenNative=null;fittingMotion=null;
                    clips.SelectedIndex=Array.FindIndex(client.Clips,x=>x.Name==name)+1;
                }else RestoreFittingMotion();
            } catch (Exception ex) {
                if (!selection.IsCancellationRequested) {
                    if (sampler!=null) {sampler.Dispose(); sampler=null;}
                    MotionNotice(EditorText.T("Не удалось открыть анимации.")+" "+ex.GetBaseException().Message,true);
                }
            } finally {
                if (opening==selection) opening=null;
                selection.Dispose();
            }
        }

        private void CreateAnimatedSurfaces(Model3DGroup original,MeshData[] meshes)
        {
            animated=new Model3DGroup();
            surfaces=new GeometryModel3D[meshes.Length][];
            int child=0;
            for (int i=0;i<meshes.Length;i++) {
                surfaces[i]=new GeometryModel3D[meshes[i].parts.Length];
                for (int j=0;j<surfaces[i].Length;j++) {
                    var part=(GeometryModel3D)original.Children[child++];
                    var fixedMesh=(MeshGeometry3D)part.Geometry;
                    var moving=new MeshGeometry3D {Positions=fixedMesh.Positions,TextureCoordinates=fixedMesh.TextureCoordinates,
                        TriangleIndices=fixedMesh.TriangleIndices};
                    var surfacePart=new GeometryModel3D(moving,part.Material){BackMaterial=part.BackMaterial};
                    surfaces[i][j]=surfacePart;
                    animated.Children.Add(surfacePart);
                }
            }
            if(sampler.MaterialTracks>0)sampler.BindMaterials(surfaces.Single());
        }

        private void SelectClip()
        {
            if (sampler==null) return;
            var clip=clips.SelectedItem as MotionClip;
            if (clip==null) return;
            PauseMotion(); poseVersion++;
            bool selected=clips.SelectedIndex>0;
            StopSpeech();voiceButton.IsEnabled=faceMenu.IsEnabled=selected;
            UI<Button>("EditNativeClip").Visibility=selected && sourceReader==null && exchangeScene!=null && exchangeScene.animation.imported==null?Visibility.Visible:Visibility.Collapsed;
            seek.IsEnabled=loop.IsEnabled=selected;
            UI<WrapPanel>("MotionExtra").Visibility=selected && importedClip!=null?Visibility.Visible:Visibility.Collapsed;
            loop.IsChecked=clip.Loop;
            updatingTime=true;
            try {
                seek.Maximum=selected ? clip.Seconds : 1;
                seek.SmallChange=clip.Rate>0 ? 1.0/clip.Rate : .05;
                seek.LargeChange=selected ? Math.Min(1,clip.Seconds/4) : .25;
            } finally {updatingTime=false;}
            SetTime(0);
            if (selected) RequestPose();
            else {
                requested=false;
                ShowRestPose();
                time.Text=EditorText.T("Клипы")+" · "+sampler.Clips.Length;
                AutomationProperties.SetItemStatus(seek,"");
            }
        }

        private void SetTime(double seconds)
        {
            updatingTime=true;
            try { seek.Value=seconds; }
            finally {updatingTime=false;}
            if(importedClip!=null)UpdateImportFrame();
            time.Text=String.Format(CultureInfo.CurrentCulture,"{0:0.00} / {1:0.00} {2}",seek.Value,seek.Maximum,EditorText.T("с"));
        }

        private void ShowRestPose()
        {
            model.Content=rest;
            if(lookDoc!=null) RenderLook(rest);
            viewBounds=rest.Bounds;
            ((ModelVisual3D)window.FindName("GroundModel")).Content=Platform(viewBounds);
            Frame();
        }

        private async void RequestPose()
        {
            if (sampler==null || clips.SelectedIndex<=0) return;
            requested=true;
            if (sampling) return;
            sampling=true;
            var client=sampler;
            try {
                while (requested && clips.SelectedIndex>0 && sampler==client) {
                    requested=false;
                    int index=clips.SelectedIndex-1, version=poseVersion;
                    double seconds=seek.Value;
                    if (!client.MaterialOnly) {
                        var pose=await Task.Run(()=>client.Sample(index,seconds));
                        if (client!=sampler || version!=poseVersion) continue;
                        for(int i=surfaces.Length;i<pose.Length;i++)lookBonePoses[LookBones[i-surfaces.Length]]=pose[i].Transform.Value;
                        for (int i=0;i<surfaces.Length;i++) foreach (var part in surfaces[i]) {
                            if (pose[i].Points!=null) ((MeshGeometry3D)part.Geometry).Positions=pose[i].Points;
                            else part.Transform=pose[i].Transform;
                            if (pose[i].Coordinates!=null) ((MeshGeometry3D)part.Geometry).TextureCoordinates=pose[i].Coordinates;
                        }
                    }
                    client.ApplyMaterials(seconds);
                    SetExpression(seconds);
                    if (model.Content!=animated && lookPose!=animated) {
                        model.Content=animated;
                        if (motionBounds.IsEmpty) {
                            // Bind poses can float above the Animator origin, especially on optimized enemy rigs.
                            motionBounds=rest.Bounds;
                            motionBounds.Y=nativeFloor;
                            motionBounds.Union(animated.Bounds);
                        }
                        viewBounds=motionBounds;
                        if(lookDoc!=null) RenderLook(animated);
                        ((ModelVisual3D)window.FindName("GroundModel")).Content=Platform(viewBounds,nativeFloor);
                        Frame();
                    }
                    if(lookDoc!=null) UpdateLookMounts();
                    AutomationProperties.SetItemStatus(seek,client.Clips[index].Name+" @ "+seconds.ToString("0.000",CultureInfo.InvariantCulture));
                }
            } catch (Exception ex) {
                if (client==sampler) {
                    PauseMotion(); ShowRestPose(); sampler=null; client.Dispose();
                    MotionNotice(EditorText.T("Не удалось прочитать позу.")+" "+ex.GetBaseException().Message,true);
                }
            } finally { if (client==sampler) sampling=false; }
        }
    }
}

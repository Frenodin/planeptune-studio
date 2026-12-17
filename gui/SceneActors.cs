using System;
using System.Collections.Generic;
using System.Linq;
using System.Threading;
using System.Threading.Tasks;
using System.Windows;
using System.Windows.Automation;
using System.Windows.Controls;
using System.Windows.Media;
using System.Windows.Media.Media3D;

namespace Svs.ModManager
{
    internal sealed partial class ScenePlacement
    {
        private readonly Dictionary<string,ModelVisual3D> actorViews=new Dictionary<string,ModelVisual3D>();
        private readonly Dictionary<string,string> modelErrors=new Dictionary<string,string>();
        private readonly Dictionary<string,int[]> variants=new Dictionary<string,int[]>();
        private readonly Dictionary<string,int> shownVariants=new Dictionary<string,int>();
        private CancellationTokenSource actorRequest;
        private string variantParent;
        private bool updatingVariant, updatingFacing;

        private void ClearActorViews()
        {
            if (actorRequest!=null) actorRequest.Cancel();
            actorViews.Clear(); instanceKeys.Clear(); models.Clear(); modelErrors.Clear();
            variants.Clear(); shownVariants.Clear(); variantParent=null;
            Element<ModelVisual3D>("ActorModels").Children.Clear();
            var label=Element<TextBlock>("SceneModelStatus");
            label.Visibility=Visibility.Collapsed;
            AutomationProperties.SetItemStatus(label,"");
        }

        private bool VisibleVariant(MapObjectInfo entry)
        {
            int current;
            if(training)return entry.key==MapObjectInfo.CopyKey(location.battle,0);
            return entry.variant==0 || (shownVariants.TryGetValue(entry.parent,out current) && current==entry.variant);
        }

        private void IndexVariants()
        {
            foreach (var group in objects.Values.Where(o=>o.variant>0).GroupBy(o=>o.parent)) {
                var ids=group.Select(o=>o.variant).Distinct().OrderBy(i=>i).ToArray();
                variants.Add(group.Key,ids); shownVariants.Add(group.Key,ids[0]);
            }
        }

        private void InitializeVariants()
        {
            var picker=Element<ComboBox>("SceneVariant");
            picker.SelectionChanged+=async delegate {
                if (updatingVariant || variantParent==null || picker.SelectedItem==null) return;
                var parent=objects[variantParent];
                shownVariants[parent.key]=(int)picker.SelectedItem;
                selectedObject=parent;
                Element<TextBox>("SceneObjectSearch").Clear();
                BuildTree();
                Reveal(treeItems[parent.key]); SelectObject(parent,false);
                await LoadActorModels();
            };
        }

        private void UpdateVariantChoice(MapObjectInfo entry)
        {
            string key=entry==null?null:entry.variant>0?entry.parent:entry.key;
            int[] ids=null;
            bool show=key!=null && variants.TryGetValue(key,out ids) && ids.Length>1;
            Element<FrameworkElement>("VariantBox").Visibility=show?Visibility.Visible:Visibility.Collapsed;
            if (!show) { variantParent=null; return; }
            if (variantParent==key) return;
            variantParent=key;
            updatingVariant=true;
            try {
                var picker=Element<ComboBox>("SceneVariant");
                picker.ItemsSource=ids; picker.SelectedItem=shownVariants[key];
            } finally { updatingVariant=false; }
        }

        private async Task LoadActorModels()
        {
            if (actorRequest!=null) actorRequest.Cancel();
            var current=CancellationTokenSource.CreateLinkedTokenSource(stop.Token);
            actorRequest=current;
            var token=current.Token;
            try {
                var actors=objects.Values.Where(o=>o.sourceKind!=null && VisibleVariant(o) && !IsRemoved(o.key))
                    .OrderBy(o=>o.kind=="copy"?0:o.kind=="stock"?1:2).ToArray();
                var assets=actors.Select(SourceRecord).Where(r=>r!=null && r.prefab!=null)
                    .Select(r=>r.prefab.asset).Distinct().ToArray();
                RefreshActorViews();
                ShowActorStatus(actors.Length,true);
                foreach (var asset in assets) {
                    if (models.ContainsKey(asset) || modelErrors.ContainsKey(asset)) continue;
                    try {
                        var model=await Task.Run(()=>objectContext.ReadModel(asset,token),token);
                        token.ThrowIfCancellationRequested();
                        models.Add(asset,model);
                    } catch (Exception ex) {
                        token.ThrowIfCancellationRequested();
                        modelErrors[asset]=ex.GetBaseException().Message;
                    }
                    // Copy instances share frozen mesh and material data, but have their own transforms and hit targets.
                    RefreshActorViews();
                    ShowActorStatus(actors.Length,true);
                }
                ShowActorStatus(actors.Length,false);
            } catch (OperationCanceledException) {
                if (!token.IsCancellationRequested) throw;
            } finally { if (actorRequest==current) actorRequest=null; current.Dispose(); }
        }

        private void ShowActorStatus(int total,bool loading)
        {
            var label=Element<TextBlock>("SceneModelStatus");
            label.Visibility=total>0?Visibility.Visible:Visibility.Collapsed;
            string count=actorViews.Count+" / "+total;
            label.Text=T("Игровые модели")+"  "+count+(loading&&actorViews.Count<total?"  …":"");
            if (!loading && actorViews.Count<total) label.Text+="  ·  "+T("Для недоступных моделей показаны метки");
            label.ToolTip=String.Join(Environment.NewLine,modelErrors.Select(p=>p.Key+" · "+p.Value));
            AutomationProperties.SetItemStatus(label,(loading?"loading:":"ready:")+actorViews.Count+"/"+total);
        }

        private void RefreshActorViews()
        {
            var layer=Element<ModelVisual3D>("ActorModels");
            var keep=new HashSet<string>();
            bool refocus=selectedObject!=null && (focus-ObjectFocus(selectedObject)).Length<.001;
            bool newlyVisible=refocus && !actorViews.ContainsKey(selectedObject.key);
            foreach (var entry in objects.Values.Where(o=>o.sourceKind!=null && VisibleVariant(o) && DetailVisible(o))) {
                var record=SourceRecord(entry);
                Model3DGroup model;
                if (record==null || record.prefab==null || !models.TryGetValue(record.prefab.asset,out model)) continue;
                keep.Add(entry.key);
                ModelVisual3D view;
                if (!actorViews.TryGetValue(entry.key,out view)) {
                    view=new ModelVisual3D {Content=model};
                    actorViews.Add(entry.key,view); instanceKeys.Add(view,entry.key); layer.Children.Add(view);
                }
                var p=ScenePoint(entry);
                double scale=record.scalePercent/100;
                var transform=new Transform3DGroup();
                transform.Children.Add(new ScaleTransform3D(scale,scale,scale));
                // The prefab reader reflects X, while map coordinates reflect Z. Convert the authored Unity yaw accordingly.
                if (entry.yaw.HasValue)
                    transform.Children.Add(new RotateTransform3D(new AxisAngleRotation3D(new Vector3D(0,1,0),180-entry.yaw.Value)));
                transform.Children.Add(new TranslateTransform3D(p.X,p.Y-model.Bounds.Y*scale,p.Z));
                if(detailed)AppendEdit(entry,transform);
                transform.Freeze(); view.Transform=transform;
            }
            foreach (string key in actorViews.Keys.Where(k=>!keep.Contains(k)).ToArray()) {
                var view=actorViews[key]; instanceKeys.Remove(view); layer.Children.Remove(view); actorViews.Remove(key);
            }
            if (inspecting) {
                DrawObjectMarkers();
                if(gpu!=null)QueueDetail();
                if (selectedObject!=null) {
                    SelectObject(selectedObject,false);
                    if (refocus) {
                        focus=ObjectFocus(selectedObject);
                        if (overview && newlyVisible && actorViews.ContainsKey(selectedObject.key)) FrameMapActor(selectedObject);
                        Camera();
                    }
                }
            }
        }

        private void FrameMapActor(MapObjectInfo entry)
        {
            var actor=actorViews[entry.key];
            var b=actor.Transform.TransformBounds(actor.Content.Bounds);
            double span=Math.Max(b.SizeX,Math.Max(b.SizeY,b.SizeZ));
            zoom=Math.Min(zoom,Math.Max(.003,Math.Max(14,span*6)/CameraDistance()));
            pitch=Math.Min(pitch,38);
        }

        private void InitializeFacing()
        {
            var panel=Element<FrameworkElement>("FacingPanel");
            panel.Visibility=overview?Visibility.Collapsed:Visibility.Visible; panel.IsEnabled=!readOnly;
            var enabled=Element<CheckBox>("UseSpawnYaw");
            var slider=Element<Slider>("SpawnYaw");
            enabled.Checked+=delegate { EditFacing(); }; enabled.Unchecked+=delegate { EditFacing(); };
            slider.ValueChanged+=delegate { EditFacing(); };
            SyncFacing();
        }

        private void SyncFacing()
        {
            if (overview || SelectedIndex<0) return;
            updatingFacing=true;
            try {
                var angle=members[SelectedIndex].yaw;
                Element<CheckBox>("UseSpawnYaw").IsChecked=angle.HasValue;
                var slider=Element<Slider>("SpawnYaw");
                slider.IsEnabled=angle.HasValue && !readOnly; slider.Value=angle.GetValueOrDefault();
                Element<TextBlock>("SpawnYawValue").Text=angle.HasValue?angle.Value+"°":T("Авто");
            } finally { updatingFacing=false; }
        }

        private void EditFacing()
        {
            if (updatingFacing || readOnly || SelectedIndex<0) return;
            var slider=Element<Slider>("SpawnYaw");
            members[SelectedIndex].yaw=Element<CheckBox>("UseSpawnYaw").IsChecked==true?(int?)Math.Round(slider.Value):null;
            SyncFacing();
            if (floors.Count==0) return;
            UpdateDraftPoint(SelectedIndex); RefreshActorViews(); DrawSpawns();
        }

        private GeometryModel3D FacingArrow(double x,double y,double z,int angle)
        {
            double a=angle*Math.PI/180;
            var forward=new Vector3D(Math.Sin(a),0,-Math.Cos(a));
            var side=new Vector3D(Math.Cos(a),0,Math.Sin(a));
            ModelVisual3D actor;
            double r=.8;
            if (actorViews.TryGetValue(MapObjectInfo.CopyKey(location.battle,SelectedIndex),out actor)) {
                var b=actor.Transform.TransformBounds(actor.Content.Bounds);
                r=Math.Max(r,Math.Max(b.SizeX,b.SizeZ)/2+.12);
            }
            var center=new Point3D(x,y+.12,z)+r*forward;
            var mesh=new MeshGeometry3D {Positions=new Point3DCollection(new[]{center-.24*side,center+.24*side,center+.82*forward}),
                TriangleIndices=new Int32Collection(new[]{0,1,2})};
            var ink=new EmissiveMaterial(Brushes.Gold);
            return new GeometryModel3D(mesh,ink){BackMaterial=ink};
        }
    }
}

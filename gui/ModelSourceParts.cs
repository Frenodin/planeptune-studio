using System;
using System.Collections.Generic;
using System.Linq;
using System.Windows;
using System.Windows.Automation;
using System.Windows.Controls;
using System.Windows.Media.Media3D;

namespace Svs.ModManager {
    internal sealed partial class ModelPreview {
        private sealed class SourceGroup {
            public CheckBox Check;
            public GeometryModel3D[] Pieces;
            public Rect3D Bounds=Rect3D.Empty;
        }

        private static string SurfaceNote(string key){
            bool en=EditorText.English;
            switch(key){
                case "ueGrid":return en?"UE4 grid at close range. Its brightness stays fixed as you zoom.":"Сетка UE4 вблизи. Яркость сохраняется при изменении масштаба.";
                case "ueDefault":return en?"Unassigned slot. The default grid comes from BaseEngine.ini.":"Свободный слот. Показана сетка по умолчанию из BaseEngine.ini.";
                case "ueMask":return en?"Colour from the mask and material settings.":"Цвет рассчитан по маске и параметрам материала.";
                case "ueGradient":return en?"The vertical UV coordinate controls the gradient.":"Градиент задан вертикальной координатой UV.";
                case "ueConstant":return en?"The material stores a solid colour.":"Цвет задан числом в материале.";
                case "ueEmission":return en?"Emission colour without scene lighting or opacity masking.":"Цвет свечения без освещения сцены и маски прозрачности.";
                case "ueParticle":return en?"Static mesh. Particles control colour and opacity during playback.":"Показана неподвижная модель. Во время эффекта её цвет и прозрачность задают частицы.";
                case "ueVertex":return en?"Vertex colours and opacity without animation or view angle fading.":"Цвета и прозрачность вершин без анимации и затухания при повороте камеры.";
                case "ueFacing":return en?"This preview uses the colour from a fixed viewing angle.":"Цвет рассчитан для одного ракурса и сохраняется при повороте.";
                case "ueHidden":return en?"The source material makes this surface fully transparent.":"Исходный материал полностью скрывает эту поверхность.";
                case "unityInactiveSlot":return en?"This part is disabled in the prefab and has no assigned material. Grey shows its shape.":"В префабе эта часть отключена, материал не назначен. Серым показана её форма.";
                case "unityEmpty":return en?"This part has no assigned material in the prefab. Grey shows its shape.":"В префабе для этой части не назначен материал. Серым показана её форма.";
                default:return null;
            }
        }

        private Action<GeometryModel3D> inspectSource;
        private void PickSourceMaterial(Point point){
            if(inspectSource==null)return;
            GeometryModel3D chosen=null;
            double distance=Double.MaxValue;
            var viewport=UI<Viewport3D>("ModelViewport");
            System.Windows.Media.VisualTreeHelper.HitTest(viewport,null,result=>{
                var hit=result as RayMeshGeometry3DHitTestResult;
                if(hit!=null && hit.VisualHit==model && hit.DistanceToRayOrigin<distance){
                    distance=hit.DistanceToRayOrigin;
                    chosen=hit.ModelHit as GeometryModel3D;
                }
                return System.Windows.Media.HitTestResultBehavior.Continue;
            },new System.Windows.Media.PointHitTestParameters(point));
            if(chosen!=null)inspectSource(chosen);
        }

        private void BindSourceMaps(SceneData scene,Model3DGroup full,PartData[] parts){
            var maps=new List<TexturePreview.Map>();
            var targets=new Dictionary<GeometryModel3D,int>();
            var blends=new Dictionary<string,int>();
            for(int i=0;i<parts.Length;i++){
                var part=parts[i];
                // A terrain material can be rendered by several weighted
                // draws. Picking any of them should inspect one source slot.
                if(!String.IsNullOrEmpty(part.blendParent)){
                    int existing;
                    if(blends.TryGetValue(part.blendParent,out existing)){
                        targets[(GeometryModel3D)full.Children[i]]=existing;
                        continue;
                    }
                    blends.Add(part.blendParent,maps.Count);
                }
                var slot=SourcePartName(part.sourcePart??part.texture);
                if(part.materialNote=="unityInactiveSlot" || part.materialNote=="unityEmpty")continue;
                var group=part.sourceMaps;
                if(group==null || group.Length==0){
                    string image;
                    if(!scene.textures.TryGetValue(part.texture,out image))continue;
                    group=new[]{new TexturePreview.Map{path=part.texture,role="render",embedded=image}};
                }
                targets[(GeometryModel3D)full.Children[i]]=maps.Count;
                foreach(var resource in group){
                    resource.slot=slot;
                    maps.Add(resource);
                }
            }
            var button=UI<Button>("SourceInspect");
            button.Content=EditorText.English?"Inspect materials":"Материалы и текстуры";
            button.ToolTip=EditorText.English?"Click a surface on the model to inspect it":"Щёлкните по поверхности модели для просмотра материала";
            button.IsEnabled=maps.Count!=0;
            if(maps.Count==0)return;
            inspectSource=piece=>{
                int selected=0;
                if(piece!=null && !targets.TryGetValue(piece,out selected)){
                    // The animation sampler replaces the geometry but preserves
                    // the source draw order, including multiple materials.
                    int i=animated==null ? -1 : animated.Children.IndexOf(piece);
                    if(i<0)i=Array.FindIndex(full.Children.Cast<GeometryModel3D>().ToArray(),
                        p=>Object.ReferenceEquals(p.Geometry,piece.Geometry));
                    if(i<0 || i>=full.Children.Count ||
                        !targets.TryGetValue((GeometryModel3D)full.Children[i],out selected))return;
                }
                UI<CheckBox>("Spin").IsChecked=false;
                TexturePreview.Show(window,button.Content+" · "+UI<TextBlock>("ModelName").Text,
                    python,System.IO.Path.Combine(System.IO.Path.GetDirectoryName(script),"donor_image.py"),
                    game,sourceReader,maps.ToArray(),selected);
            };
        }

        private void ClearSourceParts(){
            portraitMode=false;
            inspectSource=null;
            UI<Border>("SourceParts").Visibility=Visibility.Collapsed;
            UI<StackPanel>("SourceRows").Children.Clear();
            UI<Button>("SourceReset").Click-=ResetSourceParts;
            resetSource=null;
        }

        private Action resetSource;
        private void ResetSourceParts(object sender,RoutedEventArgs e){if(resetSource!=null)resetSource();}

        private static string SourcePartName(string key){
            bool en=EditorText.English;
            if(key.StartsWith("donor_weapon_"))return en?"Weapon":"Оружие";
            if(key.StartsWith("donor_accessory_"))return en?"Accessory":"Аксессуар";
            switch(key){
                case "noire_stage":return en?"Map":"Карта";
                case "noire_backdrop":return en?"Outer shell":"Внешняя оболочка";
                case "noire_surface":return en?"Surface overlay":"Слой поверхности";
                case "body":return en?"Body":"Тело";
                case "face":return en?"Face":"Лицо";
                case "hair":return en?"Hair":"Волосы";
                default:return key;
            }
        }

        // ADV portraits contain alternative drawings in one plane. Keep the
        // complete model for inspection and export. Offset only the displayed
        // copies to prevent WPF's depth buffer masking transparent layers.
        private void BindPortrait(SceneData scene,Model3DGroup full,PartData[] parts,ModelVisual3D floor){
            bool en=EditorText.English;
            portraitMode=true;
            pitch=0;yaw.Value=0;
            floor.Content=null;
            var drawings=new Model3DGroup();
            var step=Math.Max(.0001,full.Bounds.SizeY*.0006);
            for(int i=0;i<parts.Length;i++){
                var part=(GeometryModel3D)full.Children[i];
                var shift=new Matrix3D(1,0,0,0,0,1,0,0,0,0,1,0,0,0,i*step,1);
                drawings.Children.Add(new GeometryModel3D(part.Geometry,part.Material){
                    BackMaterial=part.BackMaterial,Transform=new MatrixTransform3D(shift)});
            }
            BindSourceMaps(scene,drawings,parts);
            var list=UI<StackPanel>("SourceRows");
            UI<TextBlock>("SourceHeading").Text=en?"Portrait layers":"Слои портрета";
            list.Children.Add(new TextBlock{Text=en?"Static preview. Select one drawing per layer.":"Статичный просмотр. Выберите по одному варианту каждого слоя.",
                TextWrapping=TextWrapping.Wrap,Margin=new Thickness(0,0,0,10),FontSize=12});
            var reset=UI<Button>("SourceReset");
            reset.Content=en?"Reset layers":"Сбросить слои";
            var choices=new List<ComboBox>();
            bool loading=true;
            Action update=()=>{
                if(loading)return;
                var indices=choices.Where(c=>c.SelectedIndex>0).Select(c=>(int)((ComboBoxItem)c.SelectedItem).Tag).OrderBy(i=>i).ToArray();
                if(indices.Length==0)return;
                var view=new Model3DGroup();
                foreach(int i in indices)view.Children.Add(drawings.Children[i]);
                model.Content=view;
                foreach(var c in choices)((ComboBoxItem)c.Items[0]).IsEnabled=indices.Length>1 || c.SelectedIndex==0;
                reset.IsEnabled=choices.Any(c=>c.SelectedIndex!=1);
                Frame();
            };
            foreach(var layer in Enumerable.Range(0,parts.Length).GroupBy(i=>parts[i].portraitLayer)){
                string label=(en?"Layer ":"Слой ")+layer.Key;
                var row=new DockPanel{Margin=new Thickness(0,0,0,6)};
                var caption=new TextBlock{Text=label,Width=68,VerticalAlignment=VerticalAlignment.Center};
                row.Children.Add(caption);
                var choose=new ComboBox{MinWidth=95,MinHeight=27,FontSize=12};
                AutomationProperties.SetName(choose,label);
                AutomationProperties.SetAutomationId(choose,"PortraitLayer"+layer.Key);
                choose.Items.Add(new ComboBoxItem{Content=en?"Hidden":"Скрыть"});
                foreach(int index in layer)choose.Items.Add(new ComboBoxItem{
                    Content=(en?"Variant ":"Вариант ")+choose.Items.Count,Tag=index,
                    ToolTip=(en?"Source draw #":"В исходнике №")+parts[index].sourcePart});
                choose.SelectedIndex=1;
                choose.SelectionChanged+=delegate{update();};
                choices.Add(choose);row.Children.Add(choose);list.Children.Add(row);
            }
            resetSource=()=>{loading=true;foreach(var c in choices)c.SelectedIndex=1;loading=false;update();};
            reset.Visibility=Visibility.Visible;reset.Click+=ResetSourceParts;
            loading=false;update();
        }

        private void BindSourceParts(SceneData scene,Model3DGroup full,ModelVisual3D floor){
            if(scene.meshes.Any(m=>m.instances!=null) || full.Children.Any(x=>!(x is GeometryModel3D)))return;
            var parts=scene.meshes.SelectMany(m=>m.parts).ToArray();
            if(parts.Length!=full.Children.Count || parts.Length==0)return;
            bool en=EditorText.English;
            var panel=UI<Border>("SourceParts");
            var list=UI<StackPanel>("SourceRows");
            var warning=UI<TextBlock>("SourceMissing");
            var issues=(scene.missingParts??new string[0]).Concat((scene.textureIssues??new TextureIssue[0])
                .Where(x=>x.reason!="unassigned").Select(x=>x.slot+" → "+x.name)).Distinct().ToArray();
            warning.Visibility=issues.Length==0?Visibility.Collapsed:Visibility.Visible;
            warning.Text=(en?"Missing parts or textures":"Недостающие части или текстуры")+"\n"+String.Join("\n",issues);
            if(parts.All(p=>p.portraitLayer>0)){
                BindPortrait(scene,full,parts,floor);
                panel.Visibility=Visibility.Visible;
                return;
            }
            BindSourceMaps(scene,full,parts);
            UI<TextBlock>("SourceHeading").Text=en?"Model parts":"Части модели";
            var reset=UI<Button>("SourceReset");
            reset.Content=en?"Show full set":"Показать весь комплект";
            var hidden=new HashSet<GeometryModel3D>();
            for(int i=0;i<parts.Length;i++)
                if(parts[i].materialNote=="ueHidden")hidden.Add((GeometryModel3D)full.Children[i]);
            CheckBox reveal=null;
            if(hidden.Count>0){
                string title=en?"Show hidden geometry in blue":"Показать скрытую геометрию синим";
                reveal=new CheckBox{Content=new TextBlock{Text=title,TextWrapping=TextWrapping.Wrap},
                    Margin=new Thickness(0,8,0,0),IsChecked=hidden.Count==parts.Length};
                AutomationProperties.SetAutomationId(reveal,"PreviewHiddenSurface");
                AutomationProperties.SetName(reveal,title);
            }
            var groups=new List<SourceGroup>();
            Action update=()=>{
                var visible=groups.Where(g=>g.Check.IsChecked==true).ToArray();
                var bounds=Rect3D.Empty;
                var partial=new Model3DGroup();
                foreach(var g in visible){
                    // The shared vertex buffer also contains all the hidden parts.
                    if(g.Bounds.IsEmpty)foreach(var piece in g.Pieces){
                        var mesh=(MeshGeometry3D)piece.Geometry;
                        foreach(var index in mesh.TriangleIndices)g.Bounds.Union(mesh.Positions[index]);
                    }
                    bounds.Union(g.Bounds);
                }
                bool all=visible.Length==groups.Count;
                bool showHidden=reveal!=null && reveal.IsChecked==true;
                if(!all || showHidden){
                    var keep=new HashSet<GeometryModel3D>(visible.SelectMany(g=>g.Pieces));
                    foreach(GeometryModel3D piece in full.Children)if(keep.Contains(piece)){
                        if(showHidden && hidden.Contains(piece)){
                            // A diagnostic draw, detached from the source model, cache and export.
                            var material=new DiffuseMaterial(System.Windows.Media.Brushes.CornflowerBlue);
                            partial.Children.Add(new GeometryModel3D(piece.Geometry,material){
                                BackMaterial=material,Transform=piece.Transform});
                        }else partial.Children.Add(piece);
                    }
                }
                model.Content=all && !showHidden?full:partial;
                viewBounds=all || bounds.IsEmpty?full.Bounds:bounds;
                floor.Content=Platform(viewBounds);
                reset.IsEnabled=!all;
                foreach(var g in groups)g.Check.IsEnabled=visible.Length!=1 || g!=visible[0];
                Frame();
            };
            foreach(var group in parts.Select((p,i)=>new{key=SourcePartName(p.sourcePart??p.texture),index=i}).GroupBy(x=>x.key)){
                var line=new DockPanel{Margin=new Thickness(0,0,0,7)};
                var partKey=parts[group.First().index].sourcePart;
                var check=new CheckBox{Content=new TextBlock{Text=group.Key,TextWrapping=TextWrapping.Wrap},
                    VerticalAlignment=VerticalAlignment.Center,IsChecked=partKey!="noire_backdrop" && partKey!="noire_surface",ToolTip=group.Key};
                var hints=group.Select(x=>SurfaceNote(parts[x.index].materialNote)).Where(x=>x!=null).Distinct().ToArray();
                if(hints.Length>0)check.ToolTip=group.Key+"\n"+String.Join("\n",hints);
                var current=new SourceGroup{Check=check,Pieces=group.Select(x=>(GeometryModel3D)full.Children[x.index]).ToArray()};
                groups.Add(current);
                var solo=new Button{Content=en?"Solo":"Отдельно",Padding=new Thickness(6,3,6,3),FontSize=12,Margin=new Thickness(4,0,0,0)};
                AutomationProperties.SetName(check,group.Key);
                AutomationProperties.SetName(solo,solo.Content+" · "+group.Key);
                solo.Click+=delegate{
                    foreach(var g in groups)g.Check.IsChecked=g==current;
                    update();
                };
                check.Click+=delegate{update();};
                DockPanel.SetDock(solo,Dock.Right);
                line.Children.Add(solo);line.Children.Add(check);
                list.Children.Add(line);
            }
            resetSource=()=>{foreach(var g in groups)g.Check.IsChecked=true;update();};
            reset.IsEnabled=false;
            reset.Click+=ResetSourceParts;
            reset.Visibility=groups.Count>1?Visibility.Visible:Visibility.Collapsed;
            if(groups.Any(g=>g.Check.IsChecked!=true)){
                if(groups.Any(g=>g.Check.IsChecked==true))update();
                else resetSource();
            }
            if(groups.Count==1){
                list.Children.Clear();
                list.Children.Add(new TextBlock{Text=(en?"Single mesh · ":"Единая модель · ")+groups[0].Check.ToolTip,TextWrapping=TextWrapping.Wrap});
            }
            if(groups.Count>1 && scene.materialNotes!=null){
                foreach(string key in scene.materialNotes.Distinct()){
                    var note=SurfaceNote(key);
                    if(note==null)continue;
                    var names=parts.Where(p=>p.materialNote==key).Select(p=>p.sourcePart).Distinct().Take(2).ToArray();
                    if(names.Length==1)note=names[0]+"\n"+note;
                    list.Children.Add(new TextBlock{Text=note,TextWrapping=TextWrapping.Wrap,Margin=new Thickness(0,7,0,0)});
                }
            }
            if(reveal!=null){
                reveal.Click+=delegate{update();};
                list.Children.Add(reveal);
                if(reveal.IsChecked==true)update();
            }
            panel.Visibility=Visibility.Visible;
        }
    }
}

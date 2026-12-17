using System;
using System.Collections.Generic;
using System.Globalization;
using System.IO;
using System.Linq;
using System.Windows;
using System.Windows.Automation;
using System.Windows.Controls;
using System.Windows.Media.Media3D;
using Row = Svs.ModManager.DetailScene.Row;
using Zone = Svs.ModManager.DetailScene.Zone;

namespace Svs.ModManager
{
    internal sealed partial class ScenePlacement
    {
        public sealed class VolumeBounds {
            public double[] center,size;
            public double radius;
            public bool Valid(){
                return center!=null && size!=null && center.Length==3 && size.Length==3 &&
                    center.All(v=>Math.Abs(v)<=200000) && size.All(v=>v>=.001 && v<=200000) &&
                    radius>=.001 && radius<=200000;
            }
        }
        public sealed class VolumeSet {
            public string target,field;
            public int option;
            public bool passable;
            public VolumeBounds[] bounds;
        }
        private sealed class VolumeChoice {
            public Zone Source,Current;
            public string Key;
            public int Index;
            public override string ToString(){return "#"+(Index+1)+" · "+Source.name.Replace("collider_","").Trim('_');}
        }
        private ComboBox Volumes {get{return Element<ComboBox>("DetailVolumeChoice");}}
        private static bool HasVolume(Zone z){return z.trigger?(z.shape==1 || z.shape==2):z.shape==1 && (z.name=="collider_wall_" || z.name=="collider_blockade_");}
        private static string VolumeKey(Row owner,Zone source){
            return EditKey(owner)+"/"+source.option+"/"+source.name;
        }
        private IEnumerable<Zone> EffectiveZones(Row owner,Zone source){
            VolumeSet edit;
            if(draftMap==null || !draftMap.volumes.TryGetValue(VolumeKey(owner,source),out edit)){
                yield return source;yield break;
            }
            foreach(var value in edit.bounds){
                var z=source.Copy();z.passable=edit.passable;z.center=value.center;z.size=value.size;z.radius=value.radius;yield return z;
            }
        }
        private void ValidateVolumes(MapDraft draft){
            if(draft.passable==null || draft.passable.Any(pair=>!pair.Value || draft.removed.ContainsKey(pair.Key) ||
                !detail.Rows.Any(r=>MeshBarrier(r) && EditKey(r)==pair.Key)))throw new InvalidDataException("MeshCollider");
            if(draft.volumes==null)throw new InvalidDataException("Trigger data");
            foreach(var pair in draft.volumes){
                var v=pair.Value;
                if(v==null || v.target==null || pair.Key!=v.target+"/"+v.option+"/"+v.field ||
                   draft.removed.ContainsKey(v.target) || v.bounds==null || v.bounds.Length<1 || v.bounds.Length>64 ||
                   v.bounds.Any(b=>b==null || !b.Valid()))throw new InvalidDataException("Trigger · "+pair.Key);
                MapInstance a;
                var row=Native(draft.added.TryGetValue(v.target,out a)?a.template:v.target);
                if(row==null || row.Locator==null || !row.Locator.zones.Any(z=>HasVolume(z) && (!v.passable || !z.trigger) && z.name==v.field && z.option==v.option))
                    throw new InvalidDataException("Trigger reference · "+pair.Key);
            }
        }
        private static bool MeshBarrier(Row row){
            return row!=null && row.Layer=="collision" && row.Zone==null && row.Mesh!=0 && row.NativeId>0 && row.Group==0 && row.Instance==null;
        }
        private CheckBox Passable {get{return Element<CheckBox>("DetailPassable");}}
        private void ToggleBarrier(){
            if(!MeshBarrier(detailPick) || draftError!=null)return;
            try{
                var next=NextDraft();string key=EditKey(detailPick);
                if(!next.passable.Remove(key))next.passable[key]=true;
                CommitDraft(next,true,false);
            }catch(Exception e){Txt("MeshNotice").Text=e.GetBaseException().Message;}
        }
        private void InitVolumes(){
            Passable.Content=D("Разрешить проход","Allow passage");
            Btn("MeshToggle").Click+=delegate {ToggleBarrier();};
            Element<Expander>("DetailVolumes").Header=D("Границы триггера","Trigger bounds");
            Txt("VolumeCenter").Text=D("Центр относительно объекта · X, Y, Z","Local center · X, Y, Z");
            Btn("ZoneSave").Content=D("Сохранить","Save");
            Btn("ZoneAdd").Content=D("+ Зона","+ Area");
            Btn("ZoneAdd").ToolTip=D("Дополнительная область запускает то же действие.","Additional areas activate the same action.");
            Btn("ZoneDelete").Content=D("Удалить зону","Delete area");
            Btn("ZoneFocus").Content=D("В фокус","Focus");
            Btn("ZoneFocus").Click+=delegate {
                var choice=Volumes.SelectedItem as VolumeChoice;
                if(choice==null || detailPick==null)return;
                var z=choice.Current;
                var owner=TargetOf(detailPick);
                focus=owner.World.Transform(new Point3D(z.center[0],z.center[1],z.center[2]));
                double width=z.shape==1?z.size.Max():2*z.radius;
                zoom=Math.Max(3,width*2.35)/CameraDistance();
                pitch=32;Camera();
            };
            Btn("ZoneReset").Content=D("Сбросить","Reset");
            Btn("ZoneSave").Click+=delegate {SaveVolume("edit");};
            Btn("ZoneAdd").Click+=delegate {SaveVolume("add");};
            Btn("ZoneDelete").Click+=delegate {SaveVolume("remove");};
            Btn("ZoneReset").Click+=delegate {SaveVolume("reset");};
            Volumes.SelectionChanged+=delegate {FillVolume();};
            foreach(var axis in new[]{"X","Y","Z","W","H","D"})
                AutomationProperties.SetName(Input("Zone"+axis),axis);
        }
        private void ShowVolumes(Row row){
            var mesh=Element<StackPanel>("DetailMeshCollision");
            bool editable=MeshBarrier(row) && draftMap!=null;
            mesh.Visibility=editable?Visibility.Visible:Visibility.Collapsed;
            if(editable){
                bool open=draftMap.passable.ContainsKey(EditKey(row));
                Txt("MeshNotice").Text=open?D("Коллизия отключена. Модель остаётся в сцене.","Collision off. The model stays in the scene."):
                    D("Коллизия из игры. Отключение затронет всю сетку, включая пол или стены, если они объединены.","Original collision. Disabling affects the whole mesh, including any shared floors and walls.");
                Btn("MeshToggle").Content=open?D("Вернуть коллизию","Restore collision"):D("Отключить коллизию","Disable collision");
                Btn("MeshToggle").IsEnabled=draftError==null;
            }
            var box=Element<Expander>("DetailVolumes");
            var owner=TargetOf(row);
            var prior=Volumes.SelectedItem as VolumeChoice;
            var options=new List<VolumeChoice>();
            if(draftMap!=null && owner.Locator!=null){
                foreach(var source in owner.Locator.zones.Where(z=>HasVolume(z) && (row.Zone==null || z==row.Zone))){
                    int i=0;
                    foreach(var z in EffectiveZones(owner,source))
                        options.Add(new VolumeChoice{Key=VolumeKey(owner,source),Index=i++,Source=source,Current=z});
                }
            }
            box.Visibility=options.Count>0?Visibility.Visible:Visibility.Collapsed;
            box.IsEnabled=draftError==null;
            Volumes.ItemsSource=options;
            if(options.Count>0)Volumes.SelectedItem=options.FirstOrDefault(x=>prior!=null && x.Key==prior.Key && x.Index==prior.Index)??options[0];
        }
        private void FillVolume(){
            var item=Volumes.SelectedItem as VolumeChoice;
            if(item==null)return;
            var z=item.Current;
            Element<Expander>("DetailVolumes").Header=z.trigger?D("Границы триггера","Trigger bounds"):D("Преграда и проход","Barrier and passage");
            Passable.Visibility=z.trigger?Visibility.Collapsed:Visibility.Visible;
            Passable.IsChecked=z.passable;
            Btn("ZoneAdd").ToolTip=z.trigger?D("Та же логика для второй зоны.","Use the same action for another area."):D("Добавить часть преграды.","Add a barrier section.");
            bool box=z.shape==1;
            Txt("VolumeSize").Text=box?D("Размер · X, Y, Z","Size · X, Y, Z"):D("Радиус","Radius");
            for(int i=0;i<3;i++){
                Input("Zone"+"XYZ"[i]).Text=z.center[i].ToString("R",CultureInfo.InvariantCulture);
                var value=Input("Zone"+"WHD"[i]);
                value.Visibility=box || i==0?Visibility.Visible:Visibility.Collapsed;
                value.Text=(box?z.size[i]:z.radius).ToString("R",CultureInfo.InvariantCulture);
            }
            Btn("ZoneDelete").IsEnabled=item.Index!=0;
            Btn("ZoneReset").IsEnabled=draftMap.volumes.ContainsKey(item.Key);
            Btn("ZoneAdd").IsEnabled=Volumes.Items.Cast<VolumeChoice>().Count(x=>x.Key==item.Key)<64;
            Txt("VolumeMessage").Text="";
            if(detail!=null && detailPick!=null){DrawZones();QueueDetail();}
        }
        private double VolumeNumber(char axis){
            double v;
            if(!Double.TryParse(Input("Zone"+axis).Text.Trim().Replace(',','.'),NumberStyles.Float,CultureInfo.InvariantCulture,out v))
                throw new FormatException(D("Проверьте поле ","Check field ")+axis);
            return v;
        }
        private static VolumeBounds EditableBounds(Zone z){
            return new VolumeBounds{center=(double[])z.center.Clone(),
                size=z.shape==1?(double[])z.size.Clone():new double[]{1,1,1},radius=z.shape==2?z.radius:1};
        }
        private void SaveVolume(string operation){
            var item=Volumes.SelectedItem as VolumeChoice;
            if(item==null || draftError!=null)return;
            try{
                var next=NextDraft();
                var owner=TargetOf(detailPick);
                var source=item.Source;
                var entries=EffectiveZones(owner,source).Select(EditableBounds).ToList();
                int selected=item.Index;
                if(operation=="reset"){next.volumes.Remove(item.Key);selected=0;}
                else{
                    if(operation=="remove"){
                        if(selected==0)return;
                        entries.RemoveAt(selected);selected--;
                    }else{
                        var b=entries[selected];
                        b.center="XYZ".Select(VolumeNumber).ToArray();
                        if(source.shape==1)b.size="WHD".Select(VolumeNumber).ToArray();
                        else b.radius=VolumeNumber('W');
                        if(!b.Valid())throw new FormatException(D("Размер от 0,001 до 200000. Проверьте центр и размеры.","Size range 0.001 to 200000. Check center and dimensions."));
                        if(operation=="add"){
                            var extra=new VolumeBounds {size=b.size,radius=b.radius,center=(double[])b.center.Clone()};
                            extra.center[0]+=source.shape==1?b.size[0]+1:2*b.radius+1;
                            selected=entries.Count;entries.Add(extra);
                        }
                    }
                    next.volumes[item.Key]=new VolumeSet {target=EditKey(owner),option=source.option,field=source.name,passable=!source.trigger && Passable.IsChecked==true,bounds=entries.ToArray()};
                }
                CommitDraft(next,true,false);
                Volumes.SelectedItem=Volumes.Items.Cast<VolumeChoice>().First(x=>x.Key==item.Key && x.Index==selected);
                Txt("VolumeMessage").Text=D("Границы сохранены.","Bounds saved.");
            }catch(Exception e){Txt("VolumeMessage").Text=e.GetBaseException().Message;}
        }
    }
}

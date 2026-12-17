using System;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using System.Windows;
using System.Windows.Automation;
using System.Windows.Controls;
using System.Windows.Input;
using System.Windows.Media;
using System.Windows.Media.Media3D;
using Row = Svs.ModManager.DetailScene.Row;

namespace Svs.ModManager
{
    internal sealed partial class ScenePlacement
    {
        public sealed class MapInstance {
            public string template;
            public int id,slot;
            public double x,y,z;
            public double[] origin;
            public PropPhysics physics;
            public MapInstance WithPhysics(PropPhysics value){
                var item=(MapInstance)MemberwiseClone();item.physics=value;return item;
            }
        }
        private sealed class Prototype {
            public string Label {get;set;}
            public int Id;
            public Row Mesh;
        }
        private readonly Dictionary<string,Row[]> instanceRows=new Dictionary<string,Row[]>();
        private readonly HashSet<string> suppressed=new HashSet<string>();
        private int nextLod=-1,hiddenInstances;
        private Row placing;
        private List<Prototype> choices;
        private ListBox Prototypes {get{return Element<ListBox>("DetailPrototypes");}}
        private bool IsRemoved(string key){return suppressed.Contains(key);}
        private static bool Member(Row r) {
            return r!=null && r.Entry!=null && (r.Entry.kind=="field" || r.Entry.kind=="stock");
        }
        private static bool MeshObject(Row r) {
            return r!=null && r.Layer=="environment" && r.Mesh!=0 && r.Owner==null;
        }
        private static bool Npc(Row row) {
            return row!=null && row.Locator!=null && row.Entry!=null && row.Entry.subtype=="npc";
        }
        private static bool NpcTemplate(Row row) {
            return Npc(row) && row.Locator.npcIds!=null && row.Locator.npcIds.Length>0;
        }
        private int NextNpcNumber(){
            var used=new HashSet<int>(detailEntries.Values.Where(Npc).Select(r=>r.Locator.number));
            return Enumerable.Range(1,65535).First(i=>!used.Contains(i));
        }
        private void CreateNpc(string key,MapInstance a,Row source,Point3D position){
            var original=source.Entry;
            var actor=objects.Values.FirstOrDefault(o=>o.parent==original.key && o.kind=="resident" && VisibleVariant(o));
            var e=new MapObjectInfo {key=key,kind="locator",subtype="npc",id=a.id.ToString(),name="MapLocator_NPC_"+a.id,
                asset=original.asset,bundle=original.bundle,pathID=original.pathID,x=a.x,y=a.y,z=a.z};
            if(actor!=null && source.Locator.models.Length==0){
                e.sourceKind=actor.sourceKind;e.sourceId=actor.sourceId;e.yaw=actor.yaw;
            }
            var loc=source.Locator.CopyAt(e);
            var row=new Row {Title=D("Новый · ","New · ")+e.name,Id=e.id,Entry=e,Locator=loc,Layer="npc",
                Instance=key,Center=position,World=Anchor(loc,position),Search=key+" "+source.Search+" "+e.name};
            var parts=new List<Row>{row};
            foreach(var z in loc.zones) {
                var p=row.World.Transform(new Point3D(z.center[0],z.center[1],z.center[2]));
                parts.Add(new Row {Id=row.Id,Title=loc.name+" · "+z.name,Layer=z.trigger?"trigger":"collision",
                    Center=p,Owner=row,Zone=z,Locator=loc,World=row.World,Search=row.Search});
            }
            instanceRows[key]=parts.ToArray();objects.Add(key,e);detailEntries.Add(key,row);detail.Rows.InsertRange(0,parts);
        }
        private bool CanChangeInstance() {
            return CanTransform() && !studying && editTarget==null && toolDrag==null &&
                (Member(detailPick) || MeshObject(detailPick) || Npc(detailPick));
        }
        private Row MemberTemplate(Row r) {
            if(Member(r))return r;
            if(r==null || r.Entry==null)return null;
            return detailEntries.Values.FirstOrDefault(c=>Member(c) && c.Entry.parent==r.Entry.key && VisibleVariant(c.Entry));
        }
        private int FreeSlot(Row r) {
            var a=r.Entry;
            var used=detailEntries.Values.Where(c=>!c.Hidden && Member(c) && c.Entry.parent==a.parent &&
                c.Entry.variant==a.variant).Select(c=>c.Entry.slot).ToList();
            var deleted=detailEntries.Values.Where(c=>c.Hidden && Member(c) && c.Entry.parent==a.parent &&
                c.Entry.variant==a.variant).Select(c=>c.Entry.slot).ToList();
            return Enumerable.Range(0,6).Where(i=>!used.Contains(i)).OrderBy(i=>deleted.Contains(i)).DefaultIfEmpty(-1).First();
        }
        private void InitInstances() {
            InitBrush();
            var drag=new SceneDrag(surface,item=>placing!=null && item is Prototype && Prototypes.SelectedItem==item,
                (item,point)=>PlaceInstance(point));
            drag.Source(Prototypes,()=>Prototypes.SelectedItem);
            Prototypes.ToolTip=D("Перетащите прототип на поверхность карты.","Drag a prototype onto the map surface.");
            Btn("Add").Content=D("+ Создать","+ New");
            Btn("Duplicate").Content=D("Копия","Duplicate");
            Btn("Delete").Content=D("Удалить","Delete");
            Btn("Add").Click+=delegate {if(!CancelInstance())StartInstance();};
            Btn("Duplicate").Click+=delegate {DuplicateInstance();};
            Btn("Delete").Click+=delegate {DeleteInstance();};
            Btn("Removed").Click+=delegate {ShowRemoved();};
            Input("PrototypeSearch").TextChanged+=delegate {FilterPrototypes();};
            Input("PrototypeSearch").KeyDown+=delegate(object s,KeyEventArgs e) {
                if(e.Key==Key.Enter){surface.Focus();e.Handled=true;}
            };
        }
        private void InstanceButtons() {
            var member=MemberTemplate(detailPick);
            var mesh=MeshObject(detailPick);
            bool npc=Npc(detailPick);
            bool visible=CanTransform() && (mesh || npc || member!=null);
            Element<StackPanel>("DetailInstancePanel").Visibility=visible?Visibility.Visible:Visibility.Collapsed;
            if(!visible)return;
            int slot=mesh||npc?0:FreeSlot(member);
            Btn("Add").IsEnabled=!studying && editTarget==null && slot>=0;
            if(npc)Btn("Add").IsEnabled=Btn("Add").IsEnabled && detailEntries.Values.Any(NpcTemplate);
            Btn("Duplicate").IsEnabled=CanChangeInstance() && slot>=0 && (!npc || NpcTemplate(detailPick));
            Btn("Delete").IsEnabled=CanChangeInstance();
            Txt("InstanceHint").Text=studying?D("Верните сцену для расстановки.","Show the scene to place objects."):
                slot<0?D("Заняты все 6 слотов состава.","All 6 slots are in use."):
                npc?(NpcTemplate(detailPick)?D("NPC · Копия наследует условия появления и диалоги.","NPC · Copies inherit appearance conditions and dialogue."):
                    D("Точка NPC без записи DbNpcLayout. Для создания выберите шаблон карты.","No DbNpcLayout here. Choose a map template to create an NPC.")):
                mesh?D("Модель окружения · Ctrl+D / Del","Environment model · Ctrl+D / Del"):
                D("Группа ","Group ")+objects[member.Entry.parent].id+
                (member.Entry.variant>0?D(" · состав "," · variant ")+member.Entry.variant:"")+
                D(" · свободен слот "," · free slot ")+(slot+1);
            AutomationProperties.SetItemStatus(Btn("Duplicate"),EditKey(detailPick));
        }
        private void StartInstance() {
            if(!Btn("Add").IsEnabled)return;
            SetTool(0);
            placing=MeshObject(detailPick)||Npc(detailPick)?detailPick:MemberTemplate(detailPick);
            if(placing==null)return;
            bool mesh=MeshObject(placing);
            Element<StackPanel>("DetailBrushBox").Visibility=mesh?Visibility.Visible:Visibility.Collapsed;
            if(mesh)choices=detail.Rows.Where(r=>MeshObject(r) && r.Instance==null && r.Enabled)
                .GroupBy(r=>EditKey(r)).Select(g=>g.First()).OrderBy(r=>r.Title)
                .Select(r=>new Prototype {Mesh=r,Label=r.Title+"  #"+r.Id}).ToList();
            else if(Npc(placing))choices=detailEntries.Values.Where(r=>NpcTemplate(r) && r.Instance==null)
                .OrderBy(r=>r.Locator.number).Select(r=>new Prototype {Mesh=r,Id=r.Locator.number,
                    Label=r.Entry.name+" · DbNpc #"+String.Join(", ",r.Locator.npcIds)}).ToList();
            else choices=objectContext.MapEnemies.Select(r=>new Prototype {Id=r.id,Label=r.Name+"  #"+r.id}).ToList();
            Element<StackPanel>("DetailAddBox").Visibility=Visibility.Visible;
            Btn("Add").Content=D("Отмена","Cancel");
            Txt("PlaceHint").Text=D("Выберите модель и щёлкните по поверхности в 3D. Esc — отмена.",
                "Choose a model and click a surface in 3D. Esc cancels.");
            BrushHint();
            var field=Input("PrototypeSearch");field.Clear();FilterPrototypes();
            field.ToolTip=D("Имя или ID","Name or ID");
            var selected=choices.FirstOrDefault(v=>mesh||Npc(placing)?EditKey(v.Mesh)==TemplateKey(placing):v.Id==placing.Entry.sourceId);
            if(selected!=null){Prototypes.SelectedItem=selected;Prototypes.ScrollIntoView(selected);}
            field.Focus();
        }
        private void FilterPrototypes() {
            if(choices==null)return;
            string q=Input("PrototypeSearch").Text.Trim();
            int id;
            bool numeric=Int32.TryParse(q.TrimStart('#'),out id);
            Prototypes.ItemsSource=choices.Where(c=>numeric?(c.Mesh==null?c.Id==id:c.Mesh.Id==id.ToString() || (NpcTemplate(c.Mesh) && c.Mesh.Locator.npcIds.Contains(id))):
                c.Label.IndexOf(q,StringComparison.OrdinalIgnoreCase)>=0).ToArray();
            if(Prototypes.Items.Count>0)Prototypes.SelectedIndex=0;
        }
        private bool CancelInstance() {
            if(placing==null)return false;
            AbortStroke();
            placing=null;choices=null;Prototypes.ItemsSource=null;
            Element<StackPanel>("DetailAddBox").Visibility=Visibility.Collapsed;
            Btn("Add").Content=D("+ Создать","+ New");
            return true;
        }
        private Point3D? SupportAt(Point pt) {
            Point3D? position=null;
            VisualTreeHelper.HitTest(viewport,null,h=>{
                var hit=h as RayMeshGeometry3DHitTestResult;
                Row row;
                if(hit==null || !targets.TryGetValue(hit.VisualHit,out row) || !MeshObject(row) || row.Hidden)
                    return HitTestResultBehavior.Continue;
                var points=hit.MeshHit.Positions;
                var a=points[hit.VertexIndex1];var b=points[hit.VertexIndex2];var c=points[hit.VertexIndex3];
                var normal=Vector3D.CrossProduct(row.World.Transform(b-a),row.World.Transform(c-a));
                if(Math.Abs(normal.Y)<=normal.Length*.5)return HitTestResultBehavior.Continue;
                position=row.World.Transform(a+(b-a)*hit.VertexWeight2+(c-a)*hit.VertexWeight3);
                return HitTestResultBehavior.Stop;
            },new PointHitTestParameters(pt));
            return position;
        }
        private bool PlaceInstance(Point pt) {
            if(placing==null)return false;
            if(BrushMode)return BeginStroke(pt);
            var proto=Prototypes.SelectedItem as Prototype;
            if(proto==null){Txt("PlaceHint").Text=D("Выберите модель.","Choose a model.");return true;}
            Point3D? position=SupportAt(pt);
            if(!position.HasValue){Txt("PlaceHint").Text=D("Щёлкните по полу или другой опоре.","Click a floor or other support.");return true;}
            var p=position.Value;
            if(MeshObject(proto.Mesh)) {
                var r=proto.Mesh;
                var m=originals.ContainsKey(r)?originals[r].World:r.World;
                var mesh=detail.Meshes[r.Mesh];
                var lo=mesh.lo;var hi=mesh.hi;
                p.Y+=(Math.Abs(m.M12)*(hi[0]-lo[0])+Math.Abs(m.M22)*(hi[1]-lo[1])+Math.Abs(m.M32)*(hi[2]-lo[2]))*.5;
            }
            AddInstance(proto.Mesh??placing,proto.Id,p,false);
            return true;
        }
        private string TemplateKey(Row row) {
            var key=EditKey(row);
            return draftMap.added.ContainsKey(key)?draftMap.added[key].template:key;
        }
        private void DuplicateInstance() {
            if(!CanChangeInstance())return;
            var row=detailPick;
            var p=row.Center;
            do {p.X+=1.5;}
            while(instanceRows.Values.Any(parts=>(parts[0].Center-p).Length<.1));
            AddInstance(row,Member(row)?row.Entry.sourceId:0,p,true);
        }
        private void AddInstance(Row row,int id,Point3D point,bool duplicate) {
            try {
                var next=NextDraft();
                string key="new/"+Guid.NewGuid().ToString("N");
                if(Npc(row))id=NextNpcNumber();
                int slot=Member(row)?FreeSlot(row):0;
                if(slot<0)throw new InvalidOperationException(D("Заняты все 6 слотов.","All 6 slots are in use."));
                var inverse=ParentPose(row);inverse.Invert();var basePoint=inverse.Transform(point);
                var added=new MapInstance {template=TemplateKey(row),id=id,slot=slot,
                    x=basePoint.X+location.center["x"],y=basePoint.Y+location.center["y"],z=location.center["z"]-basePoint.Z};
                if(MeshObject(row)) {
                    if(duplicate && row.Instance!=null)added.physics=draftMap.added[row.Instance].physics;
                    var src=Original(Native(added.template)).Center;
                    added.origin=new[]{src.X+location.center["x"],src.Y+location.center["y"],location.center["z"]-src.Z};
                }
                next.added.Add(key,added);
                if(duplicate) {
                    var c=ChangeFor(row);
                    c.x=c.y=c.z=0;c.px=added.x;c.py=added.y;c.pz=added.z;
                    next.changes[key]=c;
                }
                CancelInstance();CommitDraft(next,true,false,key);SetTool(1);
                FocusDetail();
                Txt("ToolValue").Text=D("Создано · ","Created · ")+key.Substring(4,8);
            } catch(Exception e){ToolError(e.GetBaseException().Message);}
        }
        private void DeleteInstance() {
            if(!CanChangeInstance())return;
            try {
                CancelInstance();
                var next=NextDraft();
                string key=EditKey(detailPick);
                foreach(var field in next.volumes.Where(x=>x.Value.target==key).Select(x=>x.Key).ToList())next.volumes.Remove(field);
                RemoveFromGroups(next,key);
                if(next.added.Remove(key))next.changes.Remove(key);
                else next.removed.Add(key,detailPick.Title);
                string fallback=Member(detailPick)?detailPick.Entry.parent:null;
                CommitDraft(next,true,false,fallback);
                Txt("ToolValue").Text=D("Удалено · Ctrl+Z для отмены","Deleted · Ctrl+Z to undo");
                surface.Focus();
            } catch(Exception e){ToolError(e.GetBaseException().Message);}
        }
        private void ShowRemoved() {
            var menu=new ContextMenu();
            foreach(var pair in draftMap.removed) {
                string key=pair.Key;
                var item=new MenuItem {Header=D("Вернуть · ","Restore · ")+pair.Value+"  ·  "+key};
                item.Click+=delegate {
                    try {
                        var next=NextDraft();next.removed.Remove(key);
                        CommitDraft(next,true,false,key);FocusDetail();
                    } catch(Exception e){ToolError(e.GetBaseException().Message);}
                };
                menu.Items.Add(item);
            }
            menu.PlacementTarget=Btn("Removed");menu.IsOpen=true;
        }
        private void ClearInstances() {
            CancelInstance();
            meshTemplates=null;
            previousPath=null;Btn("BrushRepeat").IsEnabled=false;
            foreach(var key in instanceRows.Keys)objects.Remove(key);
            instanceRows.Clear();suppressed.Clear();hiddenInstances=0;nextLod=-1;
            Btn("Removed").Visibility=Visibility.Collapsed;
        }
        private void ReloadInstances() {
            var visible=objects.Values.Where(o=>o.sourceKind!=null && !IsRemoved(o.key) && VisibleVariant(o)).ToList();
            if(visible.Select(SourceRecord).Any(r=>r!=null && r.prefab!=null && !models.ContainsKey(r.prefab.asset))) {
                LoadInstanceAssets();return;
            }
            ShowActorStatus(visible.Count,actorRequest!=null);
        }
        private async void LoadInstanceAssets() {
            try {await LoadActorModels();}
            catch(Exception e){if(detailed && detail!=null)ToolError(e.GetBaseException().Message);}
        }
        private static string SlotKey(MapObjectInfo entry,int slot) {return entry.parent+"/"+entry.variant+"/"+slot;}
        private Dictionary<string,Row> meshTemplates;
        private Row Native(string key) {
            Row r;
            if(detailEntries.TryGetValue(key,out r) && r.Instance==null)return r;
            if(key.StartsWith("object/") || key.StartsWith("lod/")){
                if(meshTemplates==null){
                    meshTemplates=new Dictionary<string,Row>();
                    foreach(var item in detail.Rows)if(item.Instance==null && MeshObject(item)){
                        var k=EditKey(item);
                        if(!meshTemplates.ContainsKey(k))meshTemplates.Add(k,item);
                    }
                }
                return meshTemplates.TryGetValue(key,out r)?r:null;
            }
            return null;
        }
        private void ValidateInstances(MapDraft d) {
            ValidateBrush(d);
            if(d.added==null || d.removed==null)throw new InvalidDataException("Map instances");
            foreach(string k in d.removed.Keys) {
                var r=Native(k);
                if(!Member(r) && !MeshObject(r) && !Npc(r))throw new InvalidDataException(k);
            }
            var used=new HashSet<string>(detailEntries.Values.Where(r=>Member(r) && r.Instance==null &&
                !d.removed.ContainsKey(r.Entry.key)).Select(r=>SlotKey(r.Entry,r.Entry.slot)));
            var npcNumbers=new HashSet<int>(detailEntries.Values.Where(r=>Npc(r) && r.Instance==null).Select(r=>r.Locator.number));
            foreach(var pair in d.added) {
                var a=pair.Value;
                Guid guid;
                if(!pair.Key.StartsWith("new/") || !Guid.TryParseExact(pair.Key.Substring(4),"N",out guid) ||
                    a==null || a.template==null || !new[]{a.x,a.y,a.z}.All(v=>Math.Abs(v)<=200000))
                    throw new InvalidDataException(pair.Key);
                var r=Native(a.template);
                if(a.physics!=null && (!MeshObject(r) || !a.physics.Valid()))throw new InvalidDataException(a.template);
                if(MeshObject(r) && a.id==0 && a.origin!=null && a.origin.Length==3 && a.origin.All(v=>Math.Abs(v)<=200000))continue;
                if(NpcTemplate(r) && a.id>0 && a.id<=65535 && a.slot==0 && npcNumbers.Add(a.id))continue;
                if(!Member(r) || objectContext.FindRecord("enemy",a.id)==null || a.slot<0 || a.slot>=6)
                    throw new InvalidDataException(a.template);
                if(!used.Add(SlotKey(r.Entry,a.slot)))throw new InvalidDataException(
                    D("Слот уже занят. Сначала удалите замену.","Slot already occupied. Remove the replacement first."));
            }
            if(d.changes.Keys.Any(k=>k.StartsWith("new/") && !d.added.ContainsKey(k)))
                throw new InvalidDataException(D("Не найден новый объект.","Missing new object."));
        }
        private void SyncInstances() {
            if(!BrushMode || placing.Instance!=null || draftMap.removed.ContainsKey(EditKey(placing)))CancelInstance();
            detail.ChangeLayout(delegate {
                foreach(string key in instanceRows.Keys.Except(draftMap.added.Keys).ToArray()) {
                    var removed=new HashSet<Row>(instanceRows[key]);
                    foreach(var r in removed){r.Hidden=true;originals.Remove(r);adjustments.Remove(r);}
                    detail.RemoveMeshes(removed);
                    detailEntries.Remove(key);objects.Remove(key);instanceRows.Remove(key);
                }
                suppressed.Clear();
                foreach(string k in draftMap.removed.Keys)suppressed.Add(k);
                foreach(var pair in draftMap.added) {
                    var key=pair.Key;
                    if(instanceRows.ContainsKey(key))continue;
                    var a=pair.Value;var source=Native(a.template);
                    var p=new Point3D(a.x-location.center["x"],a.y-location.center["y"],location.center["z"]-a.z);
                    if(Npc(source))CreateNpc(key,a,source,p);
                    else if(Member(source)) {
                        var e=source.Entry;
                        var entry=new MapObjectInfo {key=key,parent=e.parent,kind=e.kind,variant=e.variant,
                            slot=a.slot,sourceKind="enemy",sourceId=a.id,id=a.id.ToString(),x=a.x,y=a.y,z=a.z,
                            asset=e.asset,bundle=e.bundle,pathID=e.pathID};
                        var row=new Row {Title=D("Новый · ","New · ")+RowLabel(entry),Id=entry.id,Layer=source.Layer,
                            Entry=entry,Instance=key,Center=p,World=Matrix3D.Identity,Search=key+" "+RowLabel(entry)};
                        instanceRows[key]=new[]{row};objects.Add(key,entry);detailEntries.Add(key,row);detail.Rows.Insert(0,row);
                    } else {
                        int group=source.Group==0?0:nextLod--;
                        var delta=p-Original(source).Center;
                        var copies=new List<Row>();
                        detail.TransformRows(source,part=>{
                            var original=Original(part);
                            var clone=part.CloneInstance(key,group);
                            clone.Title=D("Новый · ","New · ")+part.Title;
                            clone.Search=key+" "+part.Title;
                            clone.Center=original.Center+delta;
                            var moved=original.World;moved.Translate(delta);clone.World=moved;
                            clone.Radius=original.Radius;copies.Add(clone);
                        });
                        instanceRows[key]=copies.ToArray();detail.AddMeshes(instanceRows[key]);
                    }
                }
                foreach(var child in detailEntries.Values.Where(r=>r.Entry.kind=="resident" && suppressed.Contains(r.Entry.parent)))
                    suppressed.Add(child.Entry.key);
                zones=detail.Rows.Where(r=>r.Zone!=null).ToArray();
                hiddenInstances=0;
                foreach(var r in detail.Rows) {
                    r.Hidden=suppressed.Count>0 && suppressed.Contains(EditKey(TargetOf(r)));
                    if(r.Hidden)hiddenInstances++;
                }
            });
            var counts=detail.Rows.Where(r=>!r.Hidden).GroupBy(r=>r.Layer).ToDictionary(g=>g.Key,g=>g.Count());
            foreach(var pair in layers) {
                int count;counts.TryGetValue(pair.Key,out count);
                pair.Value.Content=LayerName(pair.Key)+"   "+count;
            }
            var tree=Element<TreeView>("DetailLayers");
            ((TreeViewItem)tree.Items[0]).Header=D("Все экземпляры","All instances")+"   "+(detail.Rows.Count-hiddenInstances);
            Btn("Removed").Content=D("Удалённые · ","Removed · ")+draftMap.removed.Count;
            Btn("Removed").Visibility=suppressed.Count>0?Visibility.Visible:Visibility.Collapsed;
            FilterDetail();
        }
        private void SelectInstance(string key) {
            additional.Clear();EndStudy();
            Row r=key==null?detailPick:instanceRows.ContainsKey(key)?instanceRows[key][0]:Native(key);
            if(r==null || r.Hidden)r=detailEntries.Values.FirstOrDefault(x=>!x.Hidden)??detail.Rows.FirstOrDefault(x=>!x.Hidden);
            detailPick=r;
            if(r==null){Element<Border>("DetailRight").Visibility=Visibility.Collapsed;FitDetail();UpdateToolButtons();return;}
            if(!table.Items.Contains(r)) {
                layerFilter=null;Element<TextBox>("DetailQuery").Clear();searchTimer.Stop();
                ((TreeViewItem)Element<TreeView>("DetailLayers").Items[0]).IsSelected=true;FilterDetail();
            }
            updatingRows=true;
            table.SelectedItem=r;table.ScrollIntoView(r);
            updatingRows=false;
        }
    }
}

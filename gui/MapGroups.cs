using System;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using System.Windows;
using System.Windows.Automation;
using System.Windows.Controls;
using System.Windows.Media.Media3D;
using Row = Svs.ModManager.DetailScene.Row;

namespace Svs.ModManager
{
    internal sealed partial class ScenePlacement
    {
        private ComboBox GroupList {get{return Element<ComboBox>("DetailGroupList");}}
        private int groupMap;
        private bool UseGroupPivot {get{return Element<CheckBox>("DetailGroupPivot").IsChecked==true;}}
        private void InitGroups(){
            var pivot=Element<CheckBox>("DetailGroupPivot");
            pivot.Content=D("Общий центр","Shared pivot");
            pivot.ToolTip=D("Поворот и масштабирование вокруг среднего положения выделенных объектов. Снимите флажок для отдельных центров.",
                "Rotate and scale about the mean position of the selection. Clear for individual pivots.");
            pivot.Click+=delegate {CancelDrag();RefreshHandles();};
            var box=Element<Expander>("DetailGroups");
            box.Header=D("Группы объектов","Object groups");
            Txt("GroupHelp").Text=D("Введите имя новой группы или выберите существующую. Ctrl + щелчок в режиме переноса выделяет несколько объектов.",
                "Enter a new group name or choose a saved group. Ctrl + click with the move tool to select multiple objects.");
            Txt("GroupOffset").Text=D("Сместить группу · X, Y, Z","Group offset · X, Y, Z");
            Txt("GroupTurn").Text=D("Поворот Y, °","Yaw, °");
            Txt("GroupSize").Text=D("Масштаб, ×","Scale, ×");
            AutomationProperties.SetName(GroupList,(string)box.Header);
            AutomationProperties.SetName(Input("GroupName"),D("Имя группы","Group name"));
            foreach(string k in new[]{"X","Y","Z","Angle","Scale"})AutomationProperties.SetName(Input("Group"+k),k);
            Btn("GroupJoin").Content=D("+ Выделенное","+ Selection");
            Btn("GroupSelect").Content=D("Выделить","Select");
            Btn("GroupDetach").Content=D("Исключить","Exclude");
            Btn("GroupRename").Content=D("Переименовать","Rename");
            Btn("GroupDrop").Content=D("Разгруппировать","Ungroup");
            Btn("GroupApply").Content=D("Изменить всю группу","Transform group");
            Btn("GroupApply").ToolTip=pivot.ToolTip;
            GroupList.SelectionChanged+=delegate {UpdateGroupName();};
            foreach(string action in new[]{"Join","Select","Detach","Rename","Drop","Apply"}){
                string op=action;
                Btn("Group"+op).Click+=delegate {GroupAction(op);};
            }
        }
        private void ResetGroupDelta(){
            foreach(var k in new[]{"X","Y","Z","Angle","Scale"})Input("Group"+k).Text=k=="Scale"?"1":"0";
        }
        private void UpdateGroupName(){
            string key=GroupList.SelectedItem as string;
            foreach(string op in new[]{"Select","Detach","Rename","Drop","Apply"})Btn("Group"+op).IsEnabled=key!=null;
            Input("GroupName").Text=key??"";
            string[] members;
            Txt("GroupMessage").Text=key!=null && draftMap!=null && draftMap.groups.TryGetValue(key,out members)?
                D("Объектов · ","Objects · ")+members.Length:"";
            GroupTemplate link;
            if(key!=null && draftMap!=null && draftMap.groupTemplates.TryGetValue(key,out link))
                Txt("GroupMessage").Text+=D("  ·  Шаблон · ","  ·  Template · ")+link.title;
        }
        private void ShowGroups(){
            var panel=Element<Expander>("DetailGroups");
            panel.Visibility=CanTransform()?Visibility.Visible:Visibility.Collapsed;
            if(!CanTransform())return;
            string name=GroupList.SelectedItem as string;
            if(groupMap!=draftMap.map){name=null;groupMap=draftMap.map;ResetGroupDelta();panel.IsExpanded=false;}
            var names=draftMap.groups.Keys.OrderBy(x=>x).ToArray();
            if(GroupList.Items.Cast<string>().SequenceEqual(names) && name!=null && names.Contains(name))return;
            GroupList.ItemsSource=names;
            GroupList.SelectedItem=name!=null && names.Contains(name)?name:names.FirstOrDefault();
            UpdateGroupName();
        }
        private static bool ValidName(string name){
            return !String.IsNullOrWhiteSpace(name) && name.Length<=80 && !name.Any(Char.IsControl);
        }
        private void ValidateGroups(MapDraft draft){
            if(draft.groupTemplates==null || draft.groupOrigins==null || draft.groups==null || draft.groups.Any(p=>!ValidName(p.Key) || p.Value==null || p.Value.Length<1 ||
               p.Value.Any(String.IsNullOrWhiteSpace) || p.Value.Distinct().Count()!=p.Value.Length))
                throw new InvalidDataException(D("Проверьте группы объектов.","Check object groups."));
            foreach(var pair in draft.groupTemplates){
                string[] members;
                if(pair.Value==null || !draft.groups.TryGetValue(pair.Key,out members) || pair.Value.members==null ||
                   !members.SequenceEqual(pair.Value.members))
                    throw new InvalidDataException(D("Сначала разорвите связь в «Проект мода → Группы карт» · ",
                        "Unlink first in Mod project → Map groups · ")+pair.Key);
            }
        }
        private static void RemoveFromGroups(MapDraft draft,string key){
            foreach(var group in draft.groups.ToArray()){
                if(!group.Value.Contains(key))continue;
                string[] remaining=group.Value.Where(k=>k!=key).ToArray();
                if(remaining.Length==0)draft.groups.Remove(group.Key);
                else draft.groups[group.Key]=remaining;
            }
        }
        private Row[] ResolveGroup(string[] keys){
            var rows=new Dictionary<string,Row>();
            foreach(string key in keys){
                Row row;Row[] copies;
                if(instanceRows.TryGetValue(key,out copies))row=copies.OrderBy(r=>r.Lod).First();
                else if(!detailEntries.TryGetValue(key,out row))continue;
                rows[key]=row;
            }
            if(rows.Count!=keys.Length){
                var missing=new HashSet<string>(keys.Except(rows.Keys));
                foreach(var row in detail.Rows){
                    if(!MeshObject(row) && !MeshBarrier(row))continue;
                    var key=EditKey(row);
                    if(missing.Remove(key))rows[key]=row;
                    if(missing.Count==0)break;
                }
            }
            foreach(string key in keys){
                Row row;
                if(!rows.TryGetValue(key,out row) || row.Hidden || row.Layer=="project" || row.Layer=="script" || row.Layer=="node")
                    throw new InvalidOperationException(D("Недоступен объект · ","Object unavailable · ")+key);
                if(row.Entry!=null && row.Entry.parent!=null && rows.ContainsKey(row.Entry.parent))
                    throw new InvalidOperationException(D("Выберите либо группу появления, либо её участника.","Choose a spawn group or its member."));
            }
            return keys.Select(k=>rows[k]).ToArray();
        }
        private Point3D PivotOf(Row row){
            MapChange c;
            if(row.Group==0 || !draftMap.changes.TryGetValue(EditKey(row),out c))return row.Center;
            return new Point3D(c.px+c.x-location.center["x"],c.py+c.y-location.center["y"],location.center["z"]-c.pz-c.z);
        }
        private static Point3D MeanPivot(IEnumerable<Point3D> points){
            var sum=new Vector3D();int n=0;
            foreach(var p in points){sum+=(Vector3D)p;n++;}
            return (Point3D)(sum/n);
        }
        private void TransformGroup(MapDraft next,Row[] rows){
            double x=ReadCoordinate("GroupX",-200000,200000),y=ReadCoordinate("GroupY",-200000,200000),z=ReadCoordinate("GroupZ",-200000,200000);
            double angle=ReadCoordinate("GroupAngle",-360,360),scale=ReadCoordinate("GroupScale",.01,100);
            var positions=rows.Select(PivotOf).ToArray();
            var center=MeanPivot(positions);
            var m=Matrix3D.Identity;
            m.ScaleAt(new Vector3D(scale,scale,scale),center);
            m.RotateAt(new Quaternion(new Vector3D(0,1,0),-angle),center);
            m.Translate(new Vector3D(x,y,-z));
            for(int i=0;i<rows.Length;i++){
                var c=ChangeFor(rows[i]);var p=positions[i];
                var shift=UseGroupPivot?m.Transform(p)-p:new Vector3D(x,y,-z);
                c.x+=shift.X;c.y+=shift.Y;c.z-=shift.Z;
                c.scale*=scale;c.angle=(c.angle+angle)%360;
                next.changes[EditKey(rows[i])]=c;
            }
        }
        private void GroupAction(string action){
            if(!CanTransform() || toolDrag!=null || studying)return;
            try{
                var next=NextDraft();
                string selected=GroupList.SelectedItem as string;
                string name=Input("GroupName").Text.Trim();
                if(action=="Join" || action=="Rename"){
                    if(!ValidName(name))throw new FormatException(D("Введите имя до 80 символов.","Enter a name up to 80 characters."));
                }else name=selected;
                var pick=new[]{TargetOf(detailPick)}.Concat(additional).Select(EditKey).Distinct().ToArray();
                if(action=="Join"){
                    string[] old;next.groups.TryGetValue(name,out old);
                    var keys=(old??new string[0]).Union(pick).ToArray();
                    foreach(var row in ResolveGroup(keys)){
                        var c=ChangeFor(row);
                        next.groupOrigins[EditKey(row)]=new MapChange{name=c.name,px=c.px,py=c.py,pz=c.pz};
                    }
                    next.groups[name]=keys;
                }else if(action=="Detach"){
                    var rest=next.groups[name].Except(pick).ToArray();
                    if(rest.Length==0)next.groups.Remove(name);
                    else next.groups[name]=rest;
                }else if(action=="Drop")next.groups.Remove(name);
                else if(action=="Rename"){
                    if(next.groups.ContainsKey(name))throw new FormatException(D("Имя уже занято.","Name already in use."));
                    next.groups[name]=next.groups[selected];next.groups.Remove(selected);
                }else{
                    var rows=ResolveGroup(next.groups[name]);
                    if(action=="Select"){
                        additional.Clear();keepSelection=true;
                        SelectDetail(rows[0]);additional.AddRange(rows.Skip(1));SetTool(1);RefreshHandles();
                        Txt("GroupMessage").Text=D("Выбрано · ","Selected · ")+rows.Length;return;
                    }
                    TransformGroup(next,rows);
                }
                var grouped=new HashSet<string>(next.groups.Values.SelectMany(keys=>keys));
                foreach(var k in next.groupOrigins.Keys.Where(key=>!grouped.Contains(key)).ToArray())next.groupOrigins.Remove(k);
                keepSelection=true;CommitDraft(next,true,false);
                if(next.groups.ContainsKey(name))GroupList.SelectedItem=name;
                if(action=="Apply")ResetGroupDelta();
                UpdateGroupName();
                if(action=="Apply")Txt("GroupMessage").Text=D("Изменено · ","Changed · ")+next.groups[name].Length;
            }catch(Exception e){Txt("GroupMessage").Text=e.GetBaseException().Message;}
            finally{keepSelection=false;}
        }
    }
}

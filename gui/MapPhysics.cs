using System;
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
        public sealed class PropPhysics {
            public int mode;
            public double mass;
            public bool gravity;
            public double[] size;
            public bool Valid(){
                return mode>=1 && mode<=2 && mass>=.01 && mass<=10000 &&
                    size!=null && size.Length==3 && size.All(x=>x>=.01 && x<=100);
            }
        }
        private ComboBox PropMode {get{return Element<ComboBox>("DetailPropMode");}}
        private CheckBox Gravity {get{return Element<CheckBox>("DetailPropGravity");}}
        private void InitPhysics(){
            var box=Element<Expander>("DetailPhysics");
            box.Header=D("Физика декорации","Decoration physics");
            AutomationProperties.SetName(PropMode,(string)box.Header);
            PropMode.ItemsSource=new[]{D("Без коллизии","Visual only"),D("Неподвижная преграда","Static obstacle"),D("Подвижное тело","Dynamic body")};
            PropMode.SelectionChanged+=delegate {
                Element<StackPanel>("DetailPropSettings").Visibility=PropMode.SelectedIndex>0?Visibility.Visible:Visibility.Collapsed;
                Element<StackPanel>("DetailPropDynamics").Visibility=PropMode.SelectedIndex==2?Visibility.Visible:Visibility.Collapsed;
            };
            Txt("PropSize").Text=D("Размер коллизии × X, Y, Z","Collision size × X, Y, Z");
            Txt("PropWeight").Text=D("Масса, кг","Mass, kg");
            Gravity.Content=D("Гравитация","Gravity");
            AutomationProperties.SetName(Input("PropMass"),Txt("PropWeight").Text);
            foreach(char axis in "XYZ")AutomationProperties.SetName(Input("Prop"+axis),axis.ToString());
            Btn("PropSave").Content=D("Сохранить физику","Save physics");
            Btn("PropSave").Click+=delegate {SavePhysics();};
        }
        private void ShowPhysics(Row r){
            var box=Element<Expander>("DetailPhysics");
            bool active=draftMap!=null && MeshObject(r) && r.Instance!=null && draftMap.added.ContainsKey(r.Instance);
            box.Visibility=active?Visibility.Visible:Visibility.Collapsed;
            if(!active)return;
            var p=draftMap.added[r.Instance].physics;
            PropMode.SelectedIndex=p==null?0:p.mode;
            Gravity.IsChecked=p==null || p.gravity;
            Input("PropMass").Text=ValueText(p==null?1:p.mass);
            for(int i=0;i<3;i++)Input("Prop"+"XYZ"[i]).Text=ValueText(p==null?1:p.size[i]);
            Txt("PropMessage").Text=D("В редакторе видны границы. Движение рассчитывает игра.","The editor shows collision bounds. Movement is simulated in game.");
            Btn("PropSave").IsEnabled=draftError==null;
        }
        private void SavePhysics(){
            var row=detailPick;
            if(!MeshObject(row) || row.Instance==null || draftError!=null)return;
            try{
                var next=NextDraft();int mode=PropMode.SelectedIndex;
                var physics=mode==0?null:new PropPhysics{mode=mode,gravity=mode==2 && Gravity.IsChecked==true,
                    mass=mode==2?ReadCoordinate("PropMass",.01,10000):1,
                    size="XYZ".Select(axis=>ReadCoordinate("Prop"+axis,.01,100)).ToArray()};
                if(physics!=null && !physics.Valid())throw new FormatException("Physics");
                next.added[row.Instance]=next.added[row.Instance].WithPhysics(physics);
                CommitDraft(next,true,false);
                Txt("PropMessage").Text=D("Сохранено · ","Saved · ")+PropMode.SelectedItem;
            }catch(Exception e){Txt("PropMessage").Text=e.GetBaseException().Message;}
        }
        private void DrawPhysics(Model3DGroup halo){
            var row=detailPick;
            MapInstance inst;Row[] parts;
            if(!MeshObject(row) || row.Instance==null || draftMap==null ||
                !draftMap.added.TryGetValue(row.Instance,out inst) || inst.physics==null ||
                !instanceRows.TryGetValue(row.Instance,out parts) || parts.Length==0)return;
            int lod=parts.Min(r=>r.Lod);
            foreach(var part in parts.Where(r=>r.Lod==lod)){
                DetailScene.Mesh mesh;
                if(!detail.Meshes.TryGetValue(part.Mesh,out mesh))continue;
                var size=Enumerable.Range(0,3).Select(i=>Math.Max(.001,(mesh.hi[i]-mesh.lo[i])*inst.physics.size[i])).ToArray();
                var shape=Volume(new DetailScene.Zone{shape=1,size=size},true);
                var m=Matrix3D.Identity;
                m.Translate(new Vector3D((mesh.lo[0]+mesh.hi[0])/2,(mesh.lo[1]+mesh.hi[1])/2,(mesh.lo[2]+mesh.hi[2])/2));
                m.Append(part.World);
                shape.Transform=new MatrixTransform3D(m);
                halo.Children.Add(shape);
            }
        }
    }
}

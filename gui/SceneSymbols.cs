using System;
using System.Collections.Generic;
using System.Linq;
using System.Windows.Media;
using System.Windows.Media.Media3D;
using Row = Svs.ModManager.DetailScene.Row;

namespace Svs.ModManager
{
    internal sealed partial class ScenePlacement
    {
        private void DrawSymbols() {
            ClearVisual("Symbols");
            if(detail==null)return;
            if(Signs || studying)foreach(var row in detailEntries.Values) {
                var o=row.Entry;
                if(!DetailVisible(o) || !VisibleVariant(o) || DetailHasModel(o.key) || actorViews.ContainsKey(o.key))continue;
                if((row.Layer=="npc" || studying) && detailEntries.Values.Any(c=>c.Entry.parent==o.key && actorViews.ContainsKey(c.Entry.key)))continue;
                if(!studying && row.Locator!=null && row.Locator.models.Length>0 && building!=null && prefabFailed.Count==0)continue;
                AddSymbol("Symbols",row);
            }
            CountLayerViews();RefreshLabels();
        }
        private void AddSymbol(string layer,Row row) {
            var matrix=Matrix3D.Identity;
            matrix.Translate((Vector3D)row.Center);
            ApplySymbolEdit(row,ref matrix);
            AddVisual(layer,row,SceneSymbol.For(row.Layer),matrix);
        }
        private string Representation(Row row) {
            if(row.Layer=="enemy" || row.Layer=="npc") {
                var names=detailEntries.Values.Where(c=>!c.Hidden && c.Entry.parent==row.Entry.key && VisibleVariant(c.Entry))
                    .Select(c=>SourceRecord(c.Entry)).Where(c=>c!=null).GroupBy(c=>c.Name)
                    .Select(g=>g.Key+" × "+g.Count()).ToArray();
                if(names.Length>0)return D("Активный состав","Active group")+" · "+String.Join(", ",names);
            }
            return D("Условная модель редактора. В данных точки нет собственной модели.","Editor model. The point has no linked mesh.");
        }
    }

    // Shared, pickable meshes. The base is the exact origin of the locator.
    internal sealed class SceneSymbol
    {
        private static readonly Dictionary<string,Model3DGroup> library=new Dictionary<string,Model3DGroup>();
        private readonly Model3DGroup group=new Model3DGroup();
        private readonly Dictionary<uint,MeshGeometry3D> meshes=new Dictionary<uint,MeshGeometry3D>();
        private const uint Ink=0x202447, White=0xf5f8ff, Gold=0xffc957;
        public static uint Accent(string kind) {
            switch(kind) {
                case "enemy":case "field":case "battle":case "destroy_object":return 0xff525c;
                case "treasure":case "order":case "switch":return Gold;
                case "npc":case "npc_walker":case "safe_area":return 0x41e6b3;
                case "script":case "trigger":case "collision":return 0xff943f;
                case "skit_event":case "project":case "photo_point":case "gimmick_camera":return 0xe899ff;
                default:return 0x68dafa;
            }
        }
        public static Model3DGroup For(string kind) {
            Model3DGroup cached;
            if(!library.TryGetValue(kind,out cached)) {
                cached=new SceneSymbol().Build(kind);
                library.Add(kind,cached);
            }
            return cached;
        }
        private void Quad(uint color,Point3D a,Point3D b,Point3D c,Point3D d) {
            MeshGeometry3D mesh;
            if(!meshes.TryGetValue(color,out mesh)) {
                mesh=new MeshGeometry3D();meshes.Add(color,mesh);
                var brush=new SolidColorBrush(Color.FromRgb((byte)(color>>16),(byte)(color>>8),(byte)color));
                Material mat=new DiffuseMaterial(brush);
                group.Children.Add(new GeometryModel3D(mesh,mat){BackMaterial=mat});
            }
            int i=mesh.Positions.Count;
            foreach(var p in new[]{a,b,c,d})mesh.Positions.Add(p);
            foreach(int k in new[]{0,1,2,0,2,3})mesh.TriangleIndices.Add(i+k);
        }
        private void Box(uint color,double x,double y,double z,double w,double h,double depth,double angle=0) {
            var p=new Point3D[8];
            double a=angle*Math.PI/180;
            for(int i=0;i<8;i++) {
                double dx=(i%2-.5)*w,dy=((i>>1)%2-.5)*h;
                p[i]=new Point3D(x+dx*Math.Cos(a)-dy*Math.Sin(a),y+dy*Math.Cos(a)+dx*Math.Sin(a),z+((i>>2)-.5)*depth);
            }
            foreach(var f in new[]{"0231","4576","0154","2673","0462","1375"})
                Quad(color,p[f[0]-48],p[f[1]-48],p[f[2]-48],p[f[3]-48]);
        }
        private void Tube(uint color,double y,double bottom,double top,double height,int sides=24) {
            for(int i=0;i<sides;i++) {
                double a=i*2*Math.PI/sides,b=(i+1)*2*Math.PI/sides;
                var p=new Point3D(bottom*Math.Cos(a),y,bottom*Math.Sin(a));
                var q=new Point3D(bottom*Math.Cos(b),y,bottom*Math.Sin(b));
                var u=new Point3D(top*Math.Cos(a),y+height,top*Math.Sin(a));
                var v=new Point3D(top*Math.Cos(b),y+height,top*Math.Sin(b));
                Quad(color,p,u,v,q);
                Quad(color,new Point3D(0,y+height,0),v,u,new Point3D(0,y+height,0));
                Quad(color,new Point3D(0,y,0),p,q,new Point3D(0,y,0));
            }
        }
        private void Ring(uint color,double y,double r,double width) {
            for(int i=0;i<32;i++) {
                double a=i*Math.PI/16,b=(i+1)*Math.PI/16;
                Quad(color,new Point3D(r*Math.Cos(a),y,r*Math.Sin(a)),new Point3D((r-width)*Math.Cos(a),y,(r-width)*Math.Sin(a)),
                    new Point3D((r-width)*Math.Cos(b),y,(r-width)*Math.Sin(b)),new Point3D(r*Math.Cos(b),y,r*Math.Sin(b)));
            }
        }
        private Model3DGroup Build(string kind) {
            uint tint=Accent(kind);
            switch(kind) {
                case "enemy":case "field":case "battle":case "project":
                    Ring(Ink,.035,.94,.16);Ring(tint,.042,.90,.075);Ring(tint,.045,.58,.025);
                    for(int i=0;i<4;i++) {
                        double a=i*Math.PI/2;
                        Box(Ink,.83*Math.Cos(a),.105,.83*Math.Sin(a),.21,.17,.21);
                        Box(tint,.83*Math.Cos(a),.21,.83*Math.Sin(a),.14,.065,.14);
                    }
                    Tube(tint,.04,.16,.12,.06,8);
                    break;
                case "treasure":
                    Box(0x754133,0,.32,0,1.18,.58,.76);
                    Box(0xae5a38,0,.71,0,1.2,.22,.78);
                    Box(Ink,0,.58,0,1.22,.045,.80);
                    foreach(double x in new[]{-.47,.47})Box(Gold,x,.44,0,.095,.85,.82);
                    foreach(double z in new[]{-.41,.41}) {
                        Box(Gold,0,.54,z,.23,.27,.055);
                        Box(Ink,0,.54,z*1.08,.055,.12,.025);
                    }
                    Box(Gold,0,.07,0,1.22,.08,.8);break;
                case "in":case "warp":
                    Ring(tint,.045,.88,.13);
                    foreach(double x in new[]{-.72,.72}) {
                        Box(Ink,x,1,0,.16,2,.25);Box(tint,x,1,0,.17,1.66,.14);
                    }
                    Box(Ink,0,2,0,1.62,.21,.26);Box(tint,0,2.1,0,1.16,.075,.29);
                    Box(White,0,1,0,.8,.09,.10);
                    Box(tint,.3,1.125,0,.42,.12,.14,-43);Box(tint,.3,.875,0,.42,.12,.14,43);break;
                case "npc":case "npc_walker":
                    Ring(tint,.025,.5,.055);
                    Tube(Ink,.06,.27,.19,.68,10);Tube(tint,.74,.19,.29,.45,10);
                    Tube(Ink,1.19,.12,.12,.12,10);
                    Tube(tint,1.30,.12,.22,.12,12);Tube(tint,1.42,.22,.205,.18,12);Tube(tint,1.60,.205,.08,.11,12);
                    foreach(double x in new[]{-.28,.28})Box(Ink,x,.94,0,.10,.46,.17,x*35);
                    break;
                case "gimmick_camera":case "photo_point":
                    Box(Ink,0,1,0,.86,.54,.42);Box(tint,-.2,1.32,0,.3,.14,.3);
                    Box(tint,0,1,.28,.39,.39,.22);Box(Ink,0,1,.41,.26,.26,.05);
                    foreach(int s in new[]{-1,1})Box(tint,s*.18,.4,0,.08,.84,.09,s*24);
                    break;
                case "trigger":
                    Ring(tint,.015,1,.035);Ring(tint,2,1,.035);
                    for(int i=0;i<8;i++)Box(tint,.98*Math.Sin(i*Math.PI/4),1,.98*Math.Cos(i*Math.PI/4),.024,2,.024);
                    break;
                case "skit_event":
                    Box(Ink,0,.77,0,1.16,.73,.14);Box(tint,0,1.15,0,1.18,.18,.16);
                    Box(Ink,0,1.38,0,1.18,.16,.15,13);
                    for(int i=-2;i<=2;i++) {
                        Box(White,.22*i,1.15,0,.09,.18,.17,-28);
                        Box(tint,.22*i,1.38+.05*i,0,.09,.15,.17,-18);
                    }
                    for(int i=-3;i<=3;i++)Box(tint,.05*i,.78,0,.055,.28-.036*(i+3),.17);
                    Ring(tint,.03,.5,.05);break;
                case "order":
                    Tube(Ink,.02,.36,.33,.13);Box(tint,0,.43,0,.19,.19,.19);Box(tint,0,1,0,.19,.72,.19);break;
                case "script":
                    foreach(int s in new[]{-1,1})foreach(int t in new[]{-1,1})
                        Box(tint,s*.17,.32+t*.075,0,.22,.054,.064,s*t*44);
                    Box(White,0,.32,0,.047,.37,.065,-17);break;
                case "node":
                    Box(0xff5247,.19,.02,0,.4,.035,.035);Box(0x38dc92,0,.19,0,.035,.4,.035);
                    Box(tint,0,.02,.19,.035,.035,.4);break;
                default:
                    Tube(Ink,.02,.34,.31,.10,8);
                    Box(tint,0,.41,0,.14,.14,.15);Box(tint,0,.7,0,.13,.22,.14);
                    Box(tint,.11,.84,0,.36,.13,.14,27);Box(tint,.23,1.05,0,.13,.31,.14);
                    Box(tint,0,1.21,0,.55,.13,.14);Box(tint,-.22,1.08,0,.13,.22,.14);break;
            }
            group.Freeze();return group;
        }
    }
}

using System;
using System.Collections.Generic;
using System.Linq;
using System.Windows.Controls;
using System.Windows.Media;
using System.Windows.Media.Media3D;
using Planeptune.Looks;

namespace Svs.ModManager {
    internal sealed partial class ModelPreview {
        private static readonly string[] LookBones={"Character1_Spine2","Character1_RightHand","Character1_LeftHand","Character1_Head"};
        private readonly Dictionary<string,Matrix3D> lookBonePoses=new Dictionary<string,Matrix3D>();
        private Button lookMirror;

        private static string KitName(string key,int side){
            string label;
            switch(key){
            case "LOC_T01":label=L("Головной модуль","Headpiece");break;
            case "LOC_T02":case "LOC_T03":label=L("Плечо","Shoulder");break;
            case "LOC_T04":case "LOC_T05":label=L("Броня бедра","Hip armour");break;
            case "LOC_T06":case "LOC_T07":label=L("Обувь","Boot");break;
            case "LOC_T08":case "LOC_T09":label=L("Крыло","Wing");break;
            case "gloveR":case "gloveL":label=L("Перчатка","Glove");break;
            default:return key;
            }
            return label+(side==0?"":side>0?L(" · справа"," · right"):L(" · слева"," · left"))+
                (key.StartsWith("LOC_")?"  "+key:"");
        }

        private void ApplyKit(bool prism){
            lookDoc.ru=lookRu.Text;lookDoc.en=lookEn.Text;
            lookDoc.parts.RemoveAll(e=>!prism || e.mode!="style");
            if(!prism)lookDoc.transition=null;
            if(prism) foreach(var s in lookSlots.Where(x=>x.bone!=null || x.slot.StartsWith("LOC_T")))
                lookDoc.parts.Add(new LookEdit{slot=s.slot,mode="replace",address="studio.prism",socket=s.slot,
                    offset=new double[3],rotation=new double[3],scale=new double[]{1,1,1}});
            CommitLook(SelectedLook.slot);
            LookNotice(prism?L("Призма · лицо и волосы сохранены","Prism · original face and hair"):L("Штатный вид","Original appearance"));
        }

        private void MirrorLook(){
            var slot=SelectedLook;
            if(slot.pair==null || !ApplyLook())return;
            var edit=lookDoc.parts.FirstOrDefault(e=>e.slot==slot.slot);
            if(edit!=null && (edit.sha!=null || (edit.address??"").StartsWith("svs.processor/"))){
                LookNotice(L("Для второй стороны выберите парную деталь.","Choose the corresponding part for the other side."));
                return;
            }
            LookEdit other=null;
            if(edit!=null){
                if(edit.glow!=null && edit.glow.mask=="native" && !StockMasks(slot.pair).Any(x=>x!=null)){
                    LookNotice(L("У парной детали нет такой маски.","The paired part has no matching mask."));return;
                }
                other=new LookEdit{slot=slot.pair,mode=edit.mode,address=edit.address,glow=edit.glow};
                if(edit.mode=="replace"){
                    var target=lookSlots.First(x=>x.slot==edit.socket);
                    if(target.pair==null){LookError(lookSocket,L("У крепления нет пары.","No paired mount."));return;}
                    other.socket=target.pair;
                    other.offset=new[]{-edit.offset[0],edit.offset[1],edit.offset[2]};
                    other.rotation=new[]{edit.rotation[0],-edit.rotation[1],-edit.rotation[2]};
                    other.scale=edit.scale.ToArray();
                }
            }
            lookDoc.parts.RemoveAll(e=>e.slot==slot.pair);
            if(other!=null)lookDoc.parts.Add(other);
            CommitLook(slot.pair);
            LookNotice(slot+"  →  "+SelectedLook);
        }

        private static Model3DGroup PrismModel(LookSlot slot,LookGlow glow){
            var kit=new Prism(slot.slot,slot.side);
            var positions=new Point3DCollection();
            for(int i=0;i<kit.xyz.Count;i+=3)positions.Add(new Point3D(-kit.xyz[i],kit.xyz[i+1],kit.xyz[i+2]));
            var batches=new Dictionary<uint,Int32Collection>();
            for(int i=0;i<kit.indices.Count;i+=3){
                int a=kit.indices[i],b=kit.indices[i+1],c=kit.indices[i+2];
                uint color=kit.colors[a];
                Int32Collection triangles;
                if(!batches.TryGetValue(color,out triangles))batches.Add(color,triangles=new Int32Collection());
                triangles.Add(a);triangles.Add(c);triangles.Add(b);
            }
            var part=new Model3DGroup();
            foreach(var pair in batches.OrderByDescending(b=>b.Key & 255)){
                uint color=pair.Key;
                var brush=new SolidColorBrush(Color.FromArgb((byte)color,(byte)(color>>24),(byte)(color>>16),(byte)(color>>8)));
                Material paint=new DiffuseMaterial(brush);
                if(glow!=null && Prism.Luminous(color,glow.mask)){
                    var tint=Color.FromArgb((byte)color,glow.Channel(0,255),glow.Channel(1,255),glow.Channel(2,255));
                    var finish=new MaterialGroup();
                    finish.Children.Add(new DiffuseMaterial(new SolidColorBrush(Color.FromArgb((byte)color,0,0,0))));
                    finish.Children.Add(new EmissiveMaterial(new SolidColorBrush(tint)));
                    paint=finish;
                }
                var mesh=new MeshGeometry3D{Positions=positions,TriangleIndices=pair.Value};
                part.Children.Add(new GeometryModel3D(mesh,paint){BackMaterial=paint});
            }
            part.Freeze();return part;
        }
        private void RenderBonePart(Model3DGroup output,Model3DGroup pose,LookEdit edit,LookSlot slot){
            var transform=new MatrixTransform3D();
            var group=new Model3DGroup{Transform=transform};
            if(edit.address=="studio.prism")group.Children.Add(PrismModel(slot,VisibleGlow(edit)));
            else if(edit.address=="marker.diamond")group.Children.Add(Crystal());
            else group.Children.Add(lookAssets.First(a=>a.sha==edit.sha && a.address==edit.address).geometry);
            var initial=SocketMatrix(new FittedPart{mountMatrix=slot.rest});
            var local=LocalLook(edit);
            lookUpdates.Add(delegate{
                Matrix3D anchor;
                if(pose!=animated || !lookBonePoses.TryGetValue(slot.bone,out anchor))anchor=initial;
                var m=local;m.Append(anchor);transform.Matrix=m;
            });
            output.Children.Add(group);
        }
    }
}

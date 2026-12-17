using System.Collections.Generic;
using UnityEngine;

namespace Svs.Heroes;

internal static class HeroModels
{
    private sealed class Mount
    {
        internal GameObject Root=null!, Ornament=null!;
        internal int Unit;
        internal bool Trans;
        internal readonly List<HeroPalette.Slot> Hair=new();
    }
    private static readonly Dictionary<int,Mount> mounts=new();
    private static readonly HashSet<int> seen=new();
    private static readonly List<int> expired=new();
    private static readonly Dictionary<(uint,bool),Mesh> shapes=new();
    private static Material? material;

    // Closed, faceted crystals. Bone positions are in the model's local coordinate system.
    private static Mesh Shape(HeroApi.Entry e,bool hdd)
    {
        if(shapes.TryGetValue((e.Id,hdd),out var mesh))return mesh;
        var v=new List<Vector3>();var c=new List<Color32>();var t=new List<int>();
        void Crystal(Vector3 a,Vector3 tip,float width,Color color){
            var axis=(tip-a).normalized;
            var side=Vector3.Cross(axis,Vector3.forward).normalized*width;
            var depth=Vector3.Cross(axis,side).normalized*width*.55f;
            var mid=Vector3.Lerp(a,tip,.30f);int first=v.Count;
            v.AddRange(new[]{a,mid+side,mid+depth,mid-side,mid-depth,tip});
            c.Add(e.Metal);c.Add(color);c.Add(Color.Lerp(color,Color.white,.65f));c.Add(color);c.Add(Color.Lerp(color,Color.black,.30f));c.Add(Color.white);
            for(int i=0;i<4;i++){int j=first+1+i,k=first+1+(i+1)%4;t.AddRange(new[]{first,j,k,first+5,k,j});}
        }
        if(hdd){
            foreach(int s in new[]{-1,1}){
                Crystal(new Vector3(s*.10f,.10f,-.15f),new Vector3(s*.86f,.75f,-.29f),.14f,e.Crystal);
                Crystal(new Vector3(s*.13f,.02f,-.16f),new Vector3(s*.68f,-.24f,-.30f),.095f,e.Metal);
            }
        }else{
            Crystal(new Vector3(.105f,.084f,.045f),new Vector3(.21f,.31f,-.012f),.044f,e.Metal);
            Crystal(new Vector3(.126f,.068f,.047f),new Vector3(.246f,.226f,.006f),.036f,e.Crystal);
        }
        mesh=new Mesh{name=hdd?"SVS.Hero.CrystalWings":"SVS.Hero.TwinPin",hideFlags=HideFlags.DontUnloadUnusedAsset};
        mesh.vertices=v.ToArray();mesh.colors32=c.ToArray();mesh.triangles=t.ToArray();mesh.RecalculateNormals();mesh.RecalculateBounds();
        shapes.Add((e.Id,hdd),mesh);return mesh;
    }

    internal static void Update(Dictionary<uint,HeroApi.Entry> heroes)
    {
        seen.Clear();
        void Visit(RpgUnit? unit){
            if(unit==null || !unit.gameObject.activeInHierarchy || unit.GetCharaData() is not {} row || !heroes.TryGetValue(row.IdNumber,out var e) || !e.DecorateModel)return;
            var root=unit.GetModelObject();
            if(root==null || !root.activeInHierarchy)return;
            int id=root.GetInstanceID(); bool hdd=unit.IsTrans();
            if(!seen.Add(id))return;
            if(mounts.TryGetValue(id,out var old)){
                if(old.Unit==unit.GetInstanceID() && old.Trans==hdd && old.Root==root && old.Ornament!=null){
                    HeroPalette.Ensure(root,e,hdd,old.Hair);return;
                }
                Unmount(id);
            }
            string bone=hdd?"Character1_Spine2":"Character1_Head";
            foreach(var tr in root.GetComponentsInChildren<Transform>(true)){
                if(tr.name!=bone)continue;
                if(material==null){
                    var shader=Shader.Find("Sprites/Default");if(shader==null)return;
                    material=new Material(shader){name="SVS.Hero.Crystal",hideFlags=HideFlags.DontUnloadUnusedAsset};
                }
                var obj=new GameObject("SVS.Hero."+row.IdNumber+(hdd?".HDD":".Normal")){layer=root.layer};
                obj.transform.SetParent(tr,false);
                var scale=tr.lossyScale;
                obj.transform.localScale=new Vector3(Inverse(scale.x),Inverse(scale.y),Inverse(scale.z));
                obj.AddComponent<MeshFilter>().sharedMesh=Shape(e,hdd);obj.AddComponent<MeshRenderer>().sharedMaterial=material;
                var mount=new Mount{Root=root,Ornament=obj,Unit=unit.GetInstanceID(),Trans=hdd};
                mounts[id]=mount;HeroPalette.Apply(root,e,hdd,mount.Hair);return;
            }
        }
        var field=DungeonMain.GetDungeonMain();
        if(field!=null){
            Visit(field.unit_control_?.GetRpgUnit());
            if(field.unit_party_list_ is {} list)foreach(var m in list)Visit(m?.GetRpgUnit());
        }
        if(BattleMain.Exists){
            Visit(BattleMain.Instance.MainPlayerProduction?.RpgUnit);
            if(RpgCore.Exists && RpgCore.GetListRpgUnitPlayer() is {} members)foreach(var unit in members)Visit(unit);
        }
        expired.Clear();foreach(int id in mounts.Keys)if(!seen.Contains(id))expired.Add(id);
        foreach(int id in expired)Unmount(id);
    }
    private static float Inverse(float s)=>Mathf.Abs(s)>.0001f?1f/Mathf.Abs(s):1f;
    private static void Unmount(int id){
        var m=mounts[id];HeroPalette.Restore(m.Hair);if(m.Ornament!=null)UnityEngine.Object.Destroy(m.Ornament);mounts.Remove(id);
    }
    internal static void Clear(){
        foreach(int id in new List<int>(mounts.Keys))Unmount(id);
        HeroPalette.Clear();foreach(var mesh in shapes.Values)UnityEngine.Object.Destroy(mesh);shapes.Clear();
        if(material!=null)UnityEngine.Object.Destroy(material);material=null;
    }
}

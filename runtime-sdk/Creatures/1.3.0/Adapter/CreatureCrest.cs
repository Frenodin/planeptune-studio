using System.Collections.Generic;
using UnityEngine;

namespace Svs.Creatures;

internal static class CreatureCrest
{
    private static readonly Dictionary<uint,Mesh> meshes=new();
    private static Material? material;
    private static Mesh Shape(uint id,Color color)
    {
        if(meshes.TryGetValue(id,out var previous))return previous;
        var points=new List<Vector3>();var colors=new List<Color32>();var faces=new List<int>();
        for(int i=-1;i<=1;i++){
            float x=i*.19f;float height=.49f-.13f*Mathf.Abs(i);
            int b=points.Count;
            points.AddRange(new[]{new Vector3(x,-.04f,0),new Vector3(x+.12f,.12f,0),new Vector3(x,.12f,.11f),
                new Vector3(x-.12f,.12f,0),new Vector3(x,.12f,-.11f),new Vector3(x+i*.09f,height,-.04f)});
            colors.AddRange(new Color32[]{Color.Lerp(color,Color.black,.45f),color,Color.Lerp(color,Color.white,.72f),
                color,Color.Lerp(color,Color.black,.2f),Color.white});
            for(int j=0;j<4;j++){int k=b+1+j,l=b+1+(j+1)%4;faces.AddRange(new[]{b,k,l,b+5,l,k});}
        }
        var mesh=new Mesh{name="SVS.Creature.Crest."+id,hideFlags=HideFlags.DontUnloadUnusedAsset};
        mesh.vertices=points.ToArray();mesh.colors32=colors.ToArray();mesh.triangles=faces.ToArray();
        mesh.RecalculateNormals();mesh.RecalculateBounds();meshes.Add(id,mesh);return mesh;
    }
    internal static void Attach(RpgUnit unit,uint id,string bone,Color color)
    {
        var root=unit.GetModelObject();
        if(root==null)return;
        foreach(var tr in root.GetComponentsInChildren<Transform>(true)){
            if(tr.name!=bone)continue;
            string name="SVS.Creature."+id+".Crest";
            if(tr.Find(name)!=null)return;
            if(material==null){
                var shader=Shader.Find("Sprites/Default");if(shader==null)return;
                material=new Material(shader){name="SVS.Creature.Crystal",hideFlags=HideFlags.DontUnloadUnusedAsset};
            }
            var crest=new GameObject(name){layer=root.layer};
            crest.transform.SetParent(tr,false);
            Vector3 scale=tr.lossyScale;
            float Inverse(float s)=>Mathf.Abs(s)>.0001f?1f/Mathf.Abs(s):1;
            crest.transform.localScale=new Vector3(Inverse(scale.x),Inverse(scale.y),Inverse(scale.z));
            crest.AddComponent<MeshFilter>().sharedMesh=Shape(id,color);
            crest.AddComponent<MeshRenderer>().sharedMaterial=material;
            return;
        }
    }
    internal static void Clear()
    {
        foreach(var m in meshes.Values)Object.Destroy(m);
        meshes.Clear();if(material!=null)Object.Destroy(material);material=null;
    }
}

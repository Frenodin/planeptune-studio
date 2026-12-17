using System;
using System.IO;
using System.Linq;
using System.Collections.Generic;
using UnityEngine;
using UnityEditor;
using UnityEngine.Playables;
using UnityEngine.Animations;
using Object=UnityEngine.Object;

public static class RebirthBuilder {
    [Serializable] public class Part {public string name;public int count;}
    [Serializable] public class Bone {public string name;public int parent;public float[] local;}
    [Serializable] public class Form {
        public string key;
        public int vertexCount,boneCount;
        public Bone[] bones;
        public Part[] parts;
        public string prefab,controller,prefabBundle,controllerBundle;
        public string[] bundles;
    }
    [Serializable] public class Report {
        public string clip;
        public int joints;
        public float seconds,handError,footError,vertexMotion,gripError,maxWeightError;
    }
    static string folder;
    static Vector3 Vec(BinaryReader r)=>new Vector3(r.ReadSingle(),r.ReadSingle(),r.ReadSingle());
    static Material Paint(string key,string name) {
        string path="Assets/"+key+"-"+name;
        File.Copy(Path.Combine(folder,key+"-"+name+".png"),path+".png",true);
        AssetDatabase.ImportAsset(path+".png",ImportAssetOptions.ForceSynchronousImport);
        var settings=(TextureImporter)AssetImporter.GetAtPath(path+".png");
        settings.sRGBTexture=true;
        settings.textureCompression=TextureImporterCompression.CompressedHQ;
        settings.mipmapEnabled=true;
        settings.alphaSource=TextureImporterAlphaSource.FromInput;
        settings.wrapMode=TextureWrapMode.Repeat;
        settings.SaveAndReimport();
        var shader=AssetDatabase.LoadAssetAtPath<Shader>("Assets/Rebirth.shader");
        if(!shader || ShaderUtil.ShaderHasError(shader))throw new InvalidDataException("shader");
        var paint=new Material(shader){name=name,mainTexture=AssetDatabase.LoadAssetAtPath<Texture2D>(path+".png")};
        if(!paint.mainTexture)throw new InvalidDataException("texture "+name);
        AssetDatabase.CreateAsset(paint,path+".mat");
        return paint;
    }
    static Mesh Geometry(Form f,Transform[] bones) {
        int n=f.vertexCount;
        var vertices=new Vector3[n];var normals=new Vector3[n];var uv=new Vector2[n];
        var weights=new BoneWeight[n];
        var m=new Mesh{name=f.key};
        if(n>65535)m.indexFormat=UnityEngine.Rendering.IndexFormat.UInt32;
        using(var r=new BinaryReader(File.OpenRead(Path.Combine(folder,f.key+".bin")))){
            for(int i=0;i<n;i++)vertices[i]=Vec(r);
            for(int i=0;i<n;i++)normals[i]=Vec(r);
            for(int i=0;i<n;i++)uv[i]=new Vector2(r.ReadSingle(),r.ReadSingle());
            for(int i=0;i<n;i++){
                weights[i].boneIndex0=r.ReadByte();weights[i].boneIndex1=r.ReadByte();
                weights[i].boneIndex2=r.ReadByte();weights[i].boneIndex3=r.ReadByte();
            }
            for(int i=0;i<n;i++){
                weights[i].weight0=r.ReadSingle();weights[i].weight1=r.ReadSingle();
                weights[i].weight2=r.ReadSingle();weights[i].weight3=r.ReadSingle();
            }
            m.vertices=vertices;m.normals=normals;m.uv=uv;m.boneWeights=weights;
            m.bindposes=bones.Select(t=>t.worldToLocalMatrix).ToArray();
            m.subMeshCount=f.parts.Length;
            for(int p=0;p<f.parts.Length;p++){
                int[] indices=new int[f.parts[p].count];
                for(int i=0;i<indices.Length;i++)indices[i]=r.ReadInt32();
                m.SetTriangles(indices,p,false);
            }
            if(r.BaseStream.Position!=r.BaseStream.Length)throw new InvalidDataException("mesh trailing bytes");
        }
        m.RecalculateBounds();
        AssetDatabase.CreateAsset(m,"Assets/"+f.key+".asset");
        return m;
    }
    static Dictionary<string,Transform> Nodes(GameObject root) {
        return root.GetComponentsInChildren<Transform>(true).GroupBy(t=>t.name).ToDictionary(g=>g.Key,g=>g.First());
    }
    static Report Verify(Form f,GameObject root,SkinnedMeshRenderer skin) {
        var bundles=f.bundles.ToDictionary(p=>p,p=>AssetBundle.LoadFromFile(p));
        var host=Object.Instantiate(bundles[f.prefabBundle].LoadAsset<GameObject>(f.prefab));
        var controller=bundles[f.controllerBundle].LoadAsset<RuntimeAnimatorController>(f.controller);
        var own=Nodes(root);var source=Nodes(host);
        var animator=host.GetComponentInChildren<Animator>(true);
        animator.runtimeAnimatorController=null;animator.fireEvents=false;animator.applyRootMotion=false;
        animator.cullingMode=AnimatorCullingMode.AlwaysAnimate;
        var joints=root.GetComponentsInChildren<Transform>(true).Where(t=>t.name.StartsWith("Character1_")).ToArray();
        var qa=new Report{joints=joints.Length};
        qa.maxWeightError=skin.sharedMesh.boneWeights.Max(x=>Math.Abs(x.weight0+x.weight1+x.weight2+x.weight3-1f));
        var baked=new Mesh();
        var clips=controller.animationClips.Where(c=>c && c.length>.25f).OrderBy(c=>c.name).ToArray();
        var graph=PlayableGraph.Create("RebirthCheck");
        try{
            var output=AnimationPlayableOutput.Create(graph,"Pose",animator);
            graph.SetTimeUpdateMode(DirectorUpdateMode.Manual);
            graph.Play();
            foreach(var clip in clips.Take(15)){
                var playable=AnimationClipPlayable.Create(graph,clip);
                playable.SetApplyFootIK(false);
                output.SetSourcePlayable(playable);
                Vector3[] start=null;
                for(int frame=0;frame<4;frame++){
                    float seconds=frame*.24f*clip.length;
                    playable.SetTime(seconds);graph.Evaluate(0);
                    foreach(var joint in joints)joint.rotation=source[joint.name].rotation;
                    root.transform.position+=source["Character1_Hips"].position-own["Character1_Hips"].position;
                    foreach(string node in new[]{"LOC_WL01","LOC_WR01"}){
                        own[node].localPosition=source[node].localPosition;
                        own[node].localRotation=source[node].localRotation;
                    }
                    float Error(string name)=>Vector3.Distance(own[name].position,source[name].position);
                    foreach(string side in new[]{"Left","Right"}){
                        qa.handError=Mathf.Max(qa.handError,Error("Character1_"+side+"Hand"));
                        qa.footError=Mathf.Max(qa.footError,Error("Character1_"+side+"Foot"));
                        qa.gripError=Mathf.Max(qa.gripError,Error(side=="Left"?"LOC_WL01":"LOC_WR01"));
                    }
                    skin.BakeMesh(baked);
                    var current=baked.vertices;
                    if(start==null)start=current;
                    else for(int i=0;i<current.Length;i++){
                        float delta=Vector3.Distance(start[i],current[i]);
                        if(float.IsNaN(delta)||delta>5)throw new InvalidDataException("skin");
                        if(delta>qa.vertexMotion){qa.vertexMotion=delta;qa.clip=clip.name;qa.seconds=seconds;}
                    }
                }
                graph.DestroyPlayable(playable);
                if(qa.vertexMotion>.04f)break;
            }
        }finally{
            graph.Destroy();Object.DestroyImmediate(host);Object.DestroyImmediate(baked);
            foreach(var bundle in bundles.Values)bundle.Unload(true);
        }
        return qa;
    }
    public static void Build(){
        folder=Environment.GetEnvironmentVariable("PLANEPTUNE_RB_INPUT");
        if(!Application.unityVersion.StartsWith("2021.2."))throw new InvalidOperationException(Application.unityVersion);
        var builds=new List<AssetBundleBuild>();
        foreach(string file in Directory.GetFiles(folder,"*.form.json").OrderBy(p=>p)){
            var f=JsonUtility.FromJson<Form>(File.ReadAllText(file));
            var root=new GameObject(f.key);
            var all=f.bones.Select(b=>new GameObject(b.name).transform).ToArray();
            for(int i=0;i<all.Length;i++){
                var b=f.bones[i];var node=all[i];
                node.SetParent(b.parent<0?root.transform:all[b.parent],false);
                var m=new Matrix4x4();
                for(int j=0;j<16;j++)m[j/4,j%4]=b.local[j];
                node.localPosition=m.GetColumn(3);node.localRotation=m.rotation;
            }
            var skin=root.AddComponent<SkinnedMeshRenderer>();
            skin.bones=all.Take(f.boneCount).ToArray();
            skin.rootBone=all.Single(t=>t.name=="Character1_Hips");
            skin.sharedMesh=Geometry(f,skin.bones);
            skin.sharedMaterials=f.parts.Select(p=>Paint(f.key,p.name)).ToArray();
            skin.localBounds=new Bounds(Vector3.zero,new Vector3(3,3,3));
            string path="Assets/"+f.key+".prefab";
            if(!PrefabUtility.SaveAsPrefabAsset(root,path))throw new InvalidOperationException(path);
            builds.Add(new AssetBundleBuild{assetBundleName=f.key+".bundle",assetNames=new[]{path}});
            var report=Verify(f,root,skin);
            File.WriteAllText(Path.Combine(folder,f.key+".qa.json"),JsonUtility.ToJson(report,true));
            Object.DestroyImmediate(root);
        }
        var dir=Path.Combine(folder,"Output");Directory.CreateDirectory(dir);
        AssetDatabase.SaveAssets();
        var manifest=BuildPipeline.BuildAssetBundles(dir,builds.ToArray(),BuildAssetBundleOptions.ChunkBasedCompression|
            BuildAssetBundleOptions.StrictMode|BuildAssetBundleOptions.DisableWriteTypeTree,BuildTarget.StandaloneWindows64);
        if(!manifest)throw new InvalidOperationException("UnityFS");
    }
}

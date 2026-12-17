using System.IO;
using UnityEditor;
using UnityEngine;

// Editor-only source for the blank 2021.2 particle template.
public static class FxSeed {
    public static void Build(){
        var root=new GameObject("StudioParticle");
        var ps=root.AddComponent<ParticleSystem>();
        var tex=new Texture2D(4,4,TextureFormat.RGBA32,false);
        tex.SetPixels(new Color[16]);tex.Apply();
        AssetDatabase.CreateAsset(tex,"Assets/White.asset");
        var mat=new Material(AssetDatabase.LoadAssetAtPath<Shader>("Assets/StudioParticle.shader"));
        mat.mainTexture=tex;
        AssetDatabase.CreateAsset(mat,"Assets/Particle.mat");
        var r=root.GetComponent<ParticleSystemRenderer>();
        r.sharedMaterial=mat;
        var mesh=new Mesh{vertices=new[]{Vector3.zero,Vector3.right,Vector3.up},triangles=new[]{0,1,2}};
        AssetDatabase.CreateAsset(mesh,"Assets/Shape.asset");
        r.renderMode=ParticleSystemRenderMode.Mesh;
        r.mesh=mesh;
        PrefabUtility.SaveAsPrefabAsset(root,"Assets/StudioParticle.prefab");
        AssetDatabase.SaveAssets();
        Directory.CreateDirectory("Output");
        var build=new AssetBundleBuild{assetBundleName="particle_template.bundle",assetNames=new[]{"Assets/StudioParticle.prefab"}};
        if(!BuildPipeline.BuildAssetBundles(Path.GetFullPath("Output"),new[]{build},BuildAssetBundleOptions.ChunkBasedCompression|BuildAssetBundleOptions.StrictMode|BuildAssetBundleOptions.DisableWriteTypeTree|BuildAssetBundleOptions.ForceRebuildAssetBundle,BuildTarget.StandaloneWindows64))
            throw new InvalidDataException("Effect seed");
    }
}

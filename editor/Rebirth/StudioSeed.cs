using System;
using System.IO;
using System.Linq;
using UnityEditor;
using UnityEngine;

// A geometry skeleton only. Does not read an installation, a donor or an existing model.
public static class StudioSeed {
    public static void Build() {
        const string key = "studio_template";
        const string white = "Assets/studio_template-white";
        var texture = new Texture2D(8,8,TextureFormat.RGBA32,false);
        texture.SetPixels(Enumerable.Repeat(Color.white,64).ToArray());
        texture.Apply();
        File.WriteAllBytes(white+".png",texture.EncodeToPNG());
        AssetDatabase.ImportAsset(white+".png",ImportAssetOptions.ForceSynchronousImport);
        var importer=(TextureImporter)AssetImporter.GetAtPath(white+".png");
        importer.textureCompression=TextureImporterCompression.CompressedHQ;
        importer.mipmapEnabled=true;
        importer.sRGBTexture=true;
        importer.alphaSource=TextureImporterAlphaSource.FromInput;
        importer.wrapMode=TextureWrapMode.Repeat;
        importer.SaveAndReimport();
        var shader=AssetDatabase.LoadAssetAtPath<Shader>("Assets/Rebirth.shader");
        if(!shader || ShaderUtil.ShaderHasError(shader))throw new InvalidDataException("Rebirth shader");
        var paint=new Material(shader){mainTexture=AssetDatabase.LoadAssetAtPath<Texture2D>(white+".png")};
        AssetDatabase.CreateAsset(paint,white+".mat");
        var root=new GameObject(key);
        var hips=new GameObject("Character1_Hips").transform;
        hips.SetParent(root.transform,false);
        var mesh=new Mesh{name=key};
        mesh.vertices=new[]{Vector3.right,Vector3.up,Vector3.forward};
        mesh.normals=Enumerable.Repeat(Vector3.forward,3).ToArray();
        mesh.uv=new[]{Vector2.zero,Vector2.right,Vector2.up};
        mesh.boneWeights=Enumerable.Repeat(new BoneWeight{weight0=1},3).ToArray();
        mesh.bindposes=new[]{Matrix4x4.identity};
        mesh.triangles=new[]{0,1,2};
        mesh.RecalculateBounds();
        AssetDatabase.CreateAsset(mesh,"Assets/"+key+".asset");
        var renderer=root.AddComponent<SkinnedMeshRenderer>();
        renderer.bones=new[]{hips};
        renderer.rootBone=hips;
        renderer.sharedMesh=mesh;
        renderer.sharedMaterial=paint;
        renderer.localBounds=new Bounds(Vector3.zero,new Vector3(3,3,3));
        var path="Assets/"+key+".prefab";
        if(!PrefabUtility.SaveAsPrefabAsset(root,path))throw new InvalidDataException(path);
        AssetDatabase.SaveAssets();
        Directory.CreateDirectory("Output");
        var build=new AssetBundleBuild{assetBundleName=key+".bundle",assetNames=new[]{path}};
        var options=BuildAssetBundleOptions.ChunkBasedCompression|BuildAssetBundleOptions.StrictMode|
            BuildAssetBundleOptions.DisableWriteTypeTree|BuildAssetBundleOptions.ForceRebuildAssetBundle;
        if(!BuildPipeline.BuildAssetBundles(Path.GetFullPath("Output"),new[]{build},options,BuildTarget.StandaloneWindows64))
            throw new InvalidDataException(key);
        BuildEasu.Build();
        Debug.Log("STUDIO_SEEDS_READY");
    }
}

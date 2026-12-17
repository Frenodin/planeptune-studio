using System;
using UnityEditor;
using UnityEngine;
public static class BuildEasu
{
    public static void Build(){
        const string path="Assets/StudioEasu.shader";
        var shader=AssetDatabase.LoadAssetAtPath<Shader>(path);
        if(!shader||ShaderUtil.ShaderHasError(shader))throw new Exception("Invalid EASU shader");
        var plan=new AssetBundleBuild{assetBundleName="studio-fsr.bundle",assetNames=new[]{path}};
        var result=BuildPipeline.BuildAssetBundles(Environment.GetEnvironmentVariable("SVS_FSR_OUT"),new[]{plan},
            BuildAssetBundleOptions.StrictMode|BuildAssetBundleOptions.ChunkBasedCompression|BuildAssetBundleOptions.ForceRebuildAssetBundle,BuildTarget.StandaloneWindows64);
        if(!result || ShaderUtil.ShaderHasError(shader))throw new Exception("EASU compilation failed");
        Debug.Log("STUDIO_EASU_OK RCAS");
    }
}

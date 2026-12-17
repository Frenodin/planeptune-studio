using System;
using UnityEditor;
using UnityEditor.Build.Reporting;
using UnityEditor.SceneManagement;

public static class MotionBuild
{
    public static void Build()
    {
        var scene = EditorSceneManager.NewScene(NewSceneSetup.EmptyScene);
        const string scenePath = "Assets/Preview.unity";
        if (!EditorSceneManager.SaveScene(scene, scenePath)) throw new Exception("Could not save preview scene");
        PlayerSettings.companyName = "Planeptune Studio";
        PlayerSettings.productName = "Studio Animation";
        PlayerSettings.runInBackground = true;
        PlayerSettings.SetScriptingBackend(BuildTargetGroup.Standalone, ScriptingImplementation.Mono2x);
        var report = BuildPipeline.BuildPlayer(new BuildPlayerOptions {
            scenes = new[] { scenePath }, target = BuildTarget.StandaloneWindows64,
            locationPathName = Environment.GetEnvironmentVariable("SVS_MOTION_OUTPUT"),
            options = BuildOptions.None
        });
        if (report.summary.result != BuildResult.Succeeded)
            throw new Exception("Animation player build failed: " + report.summary.result);
    }
}

using System;
using System.Collections.Generic;
using System.IO;
using System.IO.Pipes;
using System.Linq;
using System.Text;
using UnityEngine;
using UnityEngine.Animations;
using UnityEngine.Playables;

// Standalone headless Unity player. Only the editor's pipe supplies preview requests.
public static class MotionSampler
{
    [Serializable]
    private sealed class Source
    {
        public string[] bundles, meshes, joints, lookBones;
        public string bakeClip,rigClip;
        public string prefabBundle, prefab, controllerBundle, controller;
        public Mount[] mounts;
    }

    [Serializable]
    private sealed class Mount
    {
        public string asset, bundle, parent;
        public float[] position, rotation, scale;
    }

    private sealed class Surface
    {
        private readonly SkinnedMeshRenderer skin;
        private readonly Transform transform;
        private readonly Matrix4x4 initialInverse;
        private readonly Mesh baked;
        private readonly List<Vector3> vertices;
        private readonly float[] values;
        private readonly byte[] packed;

        // Extra rigid sockets are sampled from the same PlayableGraph as the skin.
        // Their matrices are absolute. No renderer or placeholder mesh is needed.
        public Surface(Transform bone)
        {
            transform=bone;
            initialInverse=Matrix4x4.identity;
            values=new float[12];
            packed=new byte[values.Length*sizeof(float)];
        }

        public Surface(Renderer renderer)
        {
            skin = renderer as SkinnedMeshRenderer;
            transform = renderer.transform;
            initialInverse = transform.worldToLocalMatrix;
            if (skin != null) {
                skin.updateWhenOffscreen = true;
                baked = new Mesh();
                vertices = new List<Vector3>(skin.sharedMesh.vertexCount);
            }
            values = new float[skin != null ? skin.sharedMesh.vertexCount * 3 : 12];
            packed = new byte[values.Length * sizeof(float)];
        }

        public void Sample()
        {
            var matrix = transform.localToWorldMatrix;
            if (skin != null) {
                skin.BakeMesh(baked);
                baked.GetVertices(vertices);
                if (vertices.Count * 3 != values.Length) throw new InvalidDataException("Animation changed mesh topology");
                for (int i = 0; i < vertices.Count; i++) {
                    var p = matrix.MultiplyPoint3x4(vertices[i]);
                    values[i*3] = -p.x; values[i*3+1] = p.y; values[i*3+2] = p.z;
                }
            } else {
                matrix *= initialInverse;
                for (int r = 0; r < 3; r++) for (int c = 0; c < 4; c++)
                    values[4*r+c] = matrix[r,c] * ((r==0) != (c==0) ? -1 : 1);
            }
            Buffer.BlockCopy(values,0,packed,0,packed.Length);
        }

        public void Write(BinaryWriter output)
        {
            output.Write(skin != null ? values.Length/3 : -1);
            output.Write(packed);
        }
    }

    private static string SurfaceKey(Transform root, Renderer renderer, string prefix)
    {
        var names = new Stack<string>();
        for (var t = renderer.transform; t != root; t = t.parent) names.Push(t.name);
        return (renderer is SkinnedMeshRenderer ? "s:" : "m:") + prefix + String.Join("/",names);
    }

    private static void IndexRenderers(GameObject root, string prefix, List<KeyValuePair<string,Renderer>> renderers)
    {
        foreach (var r in root.GetComponentsInChildren<Renderer>(false))
            if (r.enabled && (r is SkinnedMeshRenderer || r is MeshRenderer))
                renderers.Add(new KeyValuePair<string,Renderer>(SurfaceKey(root.transform,r,prefix),r));
    }

    private static void MountEquipment(GameObject actor, Source source, Dictionary<string,AssetBundle> bundles,
                                       List<KeyValuePair<string,Renderer>> renderers)
    {
        if (source.mounts == null) return;
        for (int i=0;i<source.mounts.Length;i++) {
            var mount=source.mounts[i];
            var parent=String.IsNullOrEmpty(mount.parent) ? actor.transform : actor.transform.Find(mount.parent);
            if (!parent) throw new InvalidDataException("Missing equipment anchor: "+mount.parent);
            if (mount.position != null && mount.position.Length>0) {
                var anchor=new GameObject("Studio equipment anchor").transform;
                anchor.SetParent(parent,false);
                anchor.localPosition=new Vector3(mount.position[0],mount.position[1],mount.position[2]);
                anchor.localRotation=new Quaternion(mount.rotation[0],mount.rotation[1],mount.rotation[2],mount.rotation[3]);
                anchor.localScale=new Vector3(mount.scale[0],mount.scale[1],mount.scale[2]);
                parent=anchor;
            }
            var prefab=bundles[mount.bundle].LoadAsset<GameObject>(mount.asset);
            if (!prefab) throw new InvalidDataException("Missing equipment prefab: "+mount.asset);
            var instance=UnityEngine.Object.Instantiate(prefab,parent,false);
            IndexRenderers(instance,"~"+i+"/",renderers);
        }
    }

    private static void Bake(GameObject instance, Animator animator, AnimationClip clip, string[] names, BinaryWriter output)
    {
        if (names == null || names.Length<16 || names.Length>128 || names.Distinct().Count()!=names.Length ||
            !clip || clip.length<=0 || clip.length>60) throw new InvalidDataException("Animation bounds");
        var all = instance.GetComponentsInChildren<Transform>(true);
        var joints = names.Select(name=>all.First(t=>t.name==name)).ToArray();
        var graph = PlayableGraph.Create("Studio retarget");
        try {
            graph.SetTimeUpdateMode(DirectorUpdateMode.Manual);
            var target = AnimationPlayableOutput.Create(graph,"Pose",animator);
            animator.Rebind();
            var playable = AnimationClipPlayable.Create(graph,clip);
            playable.SetApplyFootIK(false);
            playable.SetSpeed(0);
            target.SetSourcePlayable(playable);
            graph.Play();
            int frames=Mathf.Clamp(Mathf.RoundToInt(clip.length*Mathf.Clamp(clip.frameRate,1,60)),2,3600);
            float step=clip.length/frames;
            output.Write(Encoding.ASCII.GetBytes("SVM4"));
            output.Write((ushort)names.Length);
            output.Write((ushort)frames);
            output.Write(step);
            foreach(string name in names) {
                if(!name.StartsWith("Character1_",StringComparison.Ordinal) || name.Length>=64)
                    throw new InvalidDataException("Animation joint");
                output.Write(Encoding.ASCII.GetBytes(name.PadRight(64,'\0')));
            }
            for(int i=0;i<frames;i++) {
                playable.SetTime(i*step);
                graph.Evaluate(0);
                var inverse=Quaternion.Inverse(instance.transform.rotation);
                foreach(var t in joints) {
                    var q=(inverse*t.rotation).normalized;
                    for(int j=0;j<4;j++)output.Write((short)Mathf.RoundToInt(32767*Mathf.Clamp(q[j],-1,1)));
                }
            }
            // A second pass integrates the root delta at fixed time intervals without
            // changing the in-place rotations above or running animation events.
            graph.Stop();
            animator.applyRootMotion=true;
            animator.Rebind();
            playable.SetTime(0);
            playable.SetSpeed(1);
            graph.Play();
            graph.Evaluate(0);
            var origin=animator.transform.position;
            var axes=Quaternion.Inverse(animator.transform.rotation);
            for(int i=0;i<frames;i++) {
                if(i!=0)graph.Evaluate(step);
                Vector3 p=axes*(animator.transform.position-origin);
                output.Write(p.x);output.Write(p.y);output.Write(p.z);
            }
            output.Write((byte)0);
        } finally { graph.Destroy(); }
    }

    private static void Rig(Transform root,Animator animator,AnimationClip clip,Renderer[] surfaces,BinaryWriter output)
    {
        Transform[] nodes=root.GetComponentsInChildren<Transform>(true);
        int frames=Mathf.Clamp(Mathf.CeilToInt(clip.length*Mathf.Min(clip.frameRate,60))+1,2,3601);
        if(nodes.Length>2048 || nodes.Length*frames>2500000)throw new InvalidDataException("Animation size");
        var index=nodes.Select((v,i)=>new {v,i}).ToDictionary(p=>p.v,p=>p.i);
        output.Write(nodes.Length);output.Write(frames);output.Write(clip.length/(frames-1));output.Write(surfaces.Length);
        foreach(var t in nodes){
            var bytes=Encoding.UTF8.GetBytes(t.name);
            output.Write(bytes.Length);output.Write(bytes);
            output.Write(t==root?-1:index[t.parent]);
        }
        foreach(var renderer in surfaces){
            var skinned=renderer as SkinnedMeshRenderer;
            var joints=skinned!=null?skinned.bones:new[]{renderer.transform};
            output.Write(joints.Length);
            foreach(var t in joints)output.Write(index[t]);
        }
        Action pose=()=>{
            foreach(var t in nodes){
                var p=t.localPosition;var q=t.localRotation;var s=t.localScale;
                output.Write(p.x);output.Write(p.y);output.Write(p.z);
                output.Write(q.x);output.Write(q.y);output.Write(q.z);output.Write(q.w);
                output.Write(s.x);output.Write(s.y);output.Write(s.z);
            }
        };
        pose();
        var graph=PlayableGraph.Create("Studio exchange");
        try{
            graph.SetTimeUpdateMode(DirectorUpdateMode.Manual);
            var target=AnimationPlayableOutput.Create(graph,"Pose",animator);
            animator.Rebind();
            var playable=AnimationClipPlayable.Create(graph,clip);
            playable.SetApplyFootIK(false);playable.SetSpeed(0);
            target.SetSourcePlayable(playable);graph.Play();
            for(int i=0;i<frames;i++){
                playable.SetTime((double)i*clip.length/(frames-1));graph.Evaluate(0);pose();
            }
        }finally{graph.Destroy();}
    }

    private static void Serve(BinaryReader input, BinaryWriter output, Source request=null)
    {
        var source = request ?? JsonUtility.FromJson<Source>(input.ReadString());
        var loaded = new Dictionary<string,AssetBundle>(StringComparer.OrdinalIgnoreCase);
        foreach (var path in source.bundles) {
            var bundle = AssetBundle.LoadFromFile(path);
            if (!bundle) throw new InvalidDataException("AssetBundle: " + Path.GetFileName(path));
            loaded.Add(path,bundle);
        }
        var prefab = loaded[source.prefabBundle].LoadAsset<GameObject>(source.prefab);
        var controller = loaded[source.controllerBundle].LoadAsset<RuntimeAnimatorController>(source.controller);
        if (!prefab || !controller) throw new InvalidDataException("Missing prefab or animation controller");
        var instance = UnityEngine.Object.Instantiate(prefab);
        // Generic rigs can bind their curves directly to child transforms without an Avatar.
        var animator = instance.GetComponentInChildren<Animator>(true);
        if (!animator) throw new InvalidDataException("Model has no Animator");
        animator.runtimeAnimatorController = null;
        animator.cullingMode = AnimatorCullingMode.AlwaysAnimate;
        animator.fireEvents = false;
        animator.applyRootMotion = false;
        var overrides = controller as AnimatorOverrideController;
        IEnumerable<AnimationClip> clips = controller.animationClips;
        if (overrides != null) {
            var replacements = new List<KeyValuePair<AnimationClip,AnimationClip>>();
            overrides.GetOverrides(replacements);
            clips = replacements.Select(pair => pair.Value ? pair.Value : pair.Key);
        }
        var list = clips.Where(c => c && c.length > 0).Distinct().OrderBy(c => c.name,StringComparer.Ordinal).ToArray();
        if(request!=null && String.IsNullOrEmpty(source.rigClip)) {
            Bake(instance,animator,list.Single(c=>c.name==source.bakeClip),source.joints,output);
            return;
        }
        var renderers = new List<KeyValuePair<string,Renderer>>();
        IndexRenderers(instance,"",renderers);
        MountEquipment(instance,source,loaded,renderers);
        var indexed = renderers.ToLookup(entry => entry.Key,entry => entry.Value,StringComparer.Ordinal);
        if(request!=null){
            Rig(instance.transform,animator,list.Single(c=>c.name==source.rigClip),
                source.meshes.Select(key=>indexed[key].Single()).ToArray(),output);
            return;
        }
        var surfaces = source.meshes.Select(key => new Surface(indexed[key].Single())).ToArray();
        if (source.lookBones!=null && source.lookBones.Length!=0) {
            var bones=instance.GetComponentsInChildren<Transform>(true);
            surfaces=surfaces.Concat(source.lookBones.Select(name=>new Surface(bones.Single(t=>t.name==name)))).ToArray();
        }
        output.Write(""); output.Write(list.Length);
        foreach (var clip in list) {
            output.Write(clip.name); output.Write(clip.length); output.Write(clip.frameRate); output.Write(clip.isLooping);
        }
        output.Flush();
        var graph = PlayableGraph.Create("Studio animation");
        try {
            graph.SetTimeUpdateMode(DirectorUpdateMode.Manual);
            var target = AnimationPlayableOutput.Create(graph,"Pose",animator);
            var playable = default(AnimationClipPlayable);
            int current = -1;
            while (true) {
                int selected = input.ReadInt32();
                if (selected < 0) return;
                float seconds = input.ReadSingle();
                if (current != selected) {
                    if (playable.IsValid()) graph.DestroyPlayable(playable);
                    animator.Rebind();
                    playable = AnimationClipPlayable.Create(graph,list[selected]);
                    playable.SetApplyFootIK(false);
                    playable.SetSpeed(0);
                    target.SetSourcePlayable(playable);
                    graph.Play();
                    current = selected;
                }
                playable.SetTime(Mathf.Clamp(seconds,0,list[selected].length));
                graph.Evaluate(0);
                foreach (var surface in surfaces) surface.Sample();
                output.Write("");
                foreach (var surface in surfaces) surface.Write(output);
                output.Flush();
            }
        } finally { graph.Destroy(); }
    }

    [RuntimeInitializeOnLoadMethod(RuntimeInitializeLoadType.AfterSceneLoad)]
    private static void Run()
    {
        string pipe = Environment.GetEnvironmentVariable("PLANEPTUNE_MOTION_PIPE");
        int exit = 0;
        try {
            var bake=Environment.GetEnvironmentVariable("PLANEPTUNE_BAKE_REQUEST");
            if(!String.IsNullOrEmpty(bake)) {
                var source=JsonUtility.FromJson<Source>(File.ReadAllText(bake));
                using(var output = new BinaryWriter(new FileStream(bake+".svsanim",FileMode.CreateNew,FileAccess.Write)))
                    Serve(null,output,source);
                Application.Quit(0);
                return;
            }
            if (String.IsNullOrEmpty(pipe)) throw new ArgumentException("Launch from Planeptune Studio");
            using (var channel = new NamedPipeClientStream(".",pipe,PipeDirection.InOut)) {
                channel.Connect(15000);
                using (var input = new BinaryReader(channel,Encoding.UTF8,true))
                using (var output = new BinaryWriter(channel,Encoding.UTF8,true)) {
                    try { Serve(input,output); }
                    catch (EndOfStreamException) { }
                    catch (Exception e) { output.Write(e.Message); output.Flush(); throw; }
                }
            }
        } catch (Exception e) { Debug.LogException(e); exit = 1; }
        Application.Quit(exit);
    }
}

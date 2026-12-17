using System;
using System.IO;
using Il2CppInterop.Runtime;
using UnityEngine;

namespace Svs.Heroes;

// Field only. Approximate a 1.8 m actor in screen space, with hysteresis for
// small camera movements. Keep the donor and root motion live at every distance.
internal sealed class FieldSkinLod
{
    readonly SkinnedMeshRenderer[] skins;
    readonly SkinQuality[] original;
    float checkAt, poseAt;
    bool distant;

    internal FieldSkinLod(SkinnedMeshRenderer[] renderers)
    {
        skins=renderers;
        original=new SkinQuality[skins.Length];
        for(int i=0;i<skins.Length;i++)original[i]=skins[i].quality;
    }

    internal bool Sample(Vector3 position)
    {
        float now=Time.unscaledTime;
        if(now>=checkAt){
            checkAt=now+.08f;
            var camera=Camera.main;
            bool next=false;
            if(camera!=null && !camera.orthographic){
                float depth=Vector3.Dot(position-camera.transform.position,camera.transform.forward);
                float height=depth*MathF.Tan(camera.fieldOfView*(MathF.PI/360f));
                next=height>(distant?12f:15f);
            }
            if(next!=distant){
                distant=next;
                for(int i=0;i<skins.Length;i++)if(skins[i])
                    skins[i].quality=distant && original[i]!=SkinQuality.Bone1?SkinQuality.Bone2:original[i];
                poseAt=0;
            }
        }
        if(!distant)return true;
        if(now<poseAt)return false;
        poseAt=now+1f/30f;
        return true;
    }
}

// Compiled into each package. Unity requests and their consumers stay on the main thread.
internal sealed class HeroAssets
{
    readonly string file, path;
    readonly Action<GameObject> validate;
    readonly bool particles;
    AssetBundleCreateRequest? opening;
    AssetBundle? bundle;
    readonly System.Collections.Generic.Dictionary<string,GameObject> ready=new();
    readonly System.Collections.Generic.Dictionary<string,AssetBundleRequest?> pending=new();
    Exception? failure;

    internal HeroAssets(string file, string path, Action<GameObject> validate, bool particles=false)
    {
        if (!File.Exists(file)) throw new FileNotFoundException("Missing hero bundle", file);
        this.file=file;
        this.path=path;
        this.validate=validate;
        this.particles=particles;
    }

    // Only the active party needs templates during a field load. A reserve character
    // can still be requested directly from the formation preview.
    internal void Warm(uint id)
    {
        if (failure!=null || ready.ContainsKey(path) || pending.ContainsKey(path)) return;
        if (!RpgCore.Exists || TitleManager.GetTitleManager()!=null ||
            DbPlayerCore.GetPartySave()==null || DbPlayerCore.GetPartyLeader()==0) return;
        if (DbPlayerCore.GetBattleMemberID(0)==id || DbPlayerCore.GetBattleMemberID(1)==id ||
            DbPlayerCore.GetBattleMemberID(2)==id) Get();
    }

    internal GameObject? Get(string? alternate=null)
    {
        string key=alternate??path;
        if (ready.TryGetValue(key,out var model) && model!=null) return model;
        if (failure!=null || pending.ContainsKey(key)) return null;
        pending.Add(key,null);
        if (opening==null && bundle==null) opening=AssetBundle.LoadFromFileAsync(file);
        return null;
    }

    // Reading assetBundle or asset on an unfinished request can block the entire frame.
    // Keep the original visual until both operations finish; callers recheck actor identity.
    internal bool Poll()
    {
        if (pending.Count==0 || failure!=null) return false;
        try {
            if (opening!=null) {
                if (!opening.isDone) return false;
                bundle=opening.assetBundle;
                opening=null;
                if (bundle==null) throw new InvalidDataException("Unable to load "+file);
                bundle.hideFlags|=HideFlags.DontUnloadUnusedAsset;
            }
            foreach (var item in pending) {
                if (item.Value==null) {
                    pending[item.Key]=bundle!.LoadAssetAsync(item.Key,Il2CppType.Of<GameObject>());
                    break;
                }
                if (!item.Value.isDone) continue;
                var model=item.Value.asset?.TryCast<GameObject>();
                if (model==null || (particles ? model.GetComponentsInChildren<Renderer>(true).Length==0 : model.GetComponentsInChildren<SkinnedMeshRenderer>(true).Length==0))
                    throw new InvalidDataException("Missing source geometry: "+item.Key);
                validate(model);
                model.hideFlags|=HideFlags.DontUnloadUnusedAsset;
                ready[item.Key]=model;
                pending.Remove(item.Key);
                return true;
            }
        } catch(Exception e) {
            failure=e;
            Debug.LogError("[HeroAssets] "+file+" "+e);
        }
        return false;
    }

    internal void Unload()
    {
        // Unity does not support cancellation for an outstanding bundle open.
        // Drain it before releasing ownership so it cannot outlive this package.
        if (opening!=null) bundle=opening.assetBundle;
        opening=null;
        pending.Clear();
        ready.Clear();
        if (bundle!=null) bundle.Unload(true);
        bundle=null;
    }
}

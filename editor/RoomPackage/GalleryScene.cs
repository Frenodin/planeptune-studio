using System;
using System.Collections.Generic;
using System.Linq;
using UnityEngine;
using UnityEngine.AddressableAssets;
using UnityEngine.ResourceManagement.AsyncOperations;
using UnityEngine.Rendering.Universal;
using Object=UnityEngine.Object;

namespace Svs.Editor.Room;

internal sealed class Exhibit
{
    internal readonly string Asset,Label;
    internal readonly float Scale;
    internal readonly bool LooseWeapon;
    internal readonly List<(string Socket,string Asset)> Mounts=new();
    internal Exhibit(string asset,string label,float scale,bool looseWeapon=false) { Asset=asset; Label=label; Scale=scale; LooseWeapon=looseWeapon; }
}

internal sealed class GalleryScene : IDisposable
{
    private readonly Dictionary<string,AsyncOperationHandle<GameObject>> handles=new();
    private List<Exhibit> exhibits=new();
    private GameObject? root,display;
    private Camera? camera;
    private RenderTexture? image;
    private Mesh? floorMesh;
    private Material? floorMaterial;
    private Bounds bounds;
    private bool built,hasBounds;
    private float yaw=5,pitch=11,zoom=1;
    internal bool Ready => built;
    internal string Label { get; private set; }="";
    internal RenderTexture? Image => image;
    internal void Open(DungeonMain field)
    {
        root=Child("Planeptune Studio · Gallery",field.transform);
        root.transform.position=new Vector3(0,-150,0);
        camera=Child("Gallery Camera",root.transform).AddComponent<Camera>();
        camera.cullingMask=~(1<<5); camera.clearFlags=CameraClearFlags.SolidColor;
        camera.useOcclusionCulling=false;
        var data=camera.gameObject.AddComponent<UniversalAdditionalCameraData>();
        var fieldData=field.map_camera_collision_?.camera_?.GetComponent<UniversalAdditionalCameraData>();
        if (fieldData!=null) data.SetRenderer(fieldData.m_RendererIndex);
        data.renderPostProcessing=false; data.renderShadows=false;
        camera.backgroundColor=new Color(.27f,.25f,.31f); camera.fieldOfView=36;
        int width=Mathf.Clamp((int)(Screen.width*.72f),320,1600), height=Mathf.Clamp(Screen.height-188,180,1080);
        image=new RenderTexture(width,height,24); image.Create(); camera.targetTexture=image;
        foreach (var spec in new[]{(40f,-32f,1.35f),(26f,138f,.85f)}) {
            var light=Child("Exhibit light",root.transform).AddComponent<Light>();
            light.type=LightType.Directional; light.intensity=spec.Item3;
            light.transform.rotation=Quaternion.Euler(spec.Item1,spec.Item2,0);
        }
    }

    internal void Load(List<Exhibit> next)
    {
        ReleaseExhibits();
        exhibits=next;
        Label=string.Join("    /    ",next.Select(e=>e.Label));
        foreach (var asset in next.SelectMany(e=>e.Mounts.Select(p=>p.Asset).Prepend(e.Asset)).Distinct())
            handles.Add(asset,Addressables.LoadAssetAsync<GameObject>((Il2CppSystem.Object)asset));
        if (next.Count==0) built=true;
    }
    internal void Tick()
    {
        if (built || handles.Count==0) return;
        foreach (var pair in handles) {
            if (!pair.Value.IsDone) return;
            if (pair.Value.Status!=AsyncOperationStatus.Succeeded || pair.Value.Result==null)
                throw new InvalidOperationException("Addressables: "+pair.Key);
        }
        display=Child("Exhibits",root!.transform);
        float cursor=root.transform.position.x;
        foreach (var exhibit in exhibits) {
            var stand=Child(exhibit.Label,display.transform);
            stand.SetActive(false);
            var actor=Clone(exhibit.Asset,stand.transform);
            var sockets=new Dictionary<string,Transform>();
            foreach (var tr in actor.GetComponentsInChildren<Transform>(true))
                if (tr.name.StartsWith("LOC_",StringComparison.Ordinal)) sockets.TryAdd(tr.name,tr);
            foreach (var mount in exhibit.Mounts) {
                if (!sockets.TryGetValue(mount.Socket,out var socket)) throw new InvalidOperationException(exhibit.Label+" · "+mount.Socket);
                Clone(mount.Asset,socket);
            }
            if (exhibit.LooseWeapon)
                stand.transform.localRotation=Quaternion.AngleAxis(-18,Vector3.forward)*Quaternion.AngleAxis(-90,Vector3.right);
            else stand.transform.localRotation=Quaternion.AngleAxis(180,Vector3.up);
            stand.transform.localScale=Vector3.one*exhibit.Scale; stand.SetActive(true);
            var box=GetBounds(stand);
            var offset=new Vector3(cursor-box.min.x,root.transform.position.y-box.min.y,root.transform.position.z-box.center.z);
            stand.transform.position+=offset; box.center+=offset;
            if (hasBounds) bounds.Encapsulate(box); else { bounds=box; hasBounds=true; }
            cursor=box.max.x+Mathf.Max(.55f,box.size.y*.18f);
        }
        AddFloor();
        built=true; Reset();
    }
    private void AddFloor()
    {
        var floor=Child("Exhibit floor",display!.transform);
        floor.transform.position=new Vector3(bounds.center.x,bounds.min.y-.012f,bounds.center.z);
        float width=bounds.extents.x+.65f, depth=Mathf.Max(1,bounds.extents.z+.5f);
        const int rows=6;
        int cols=Mathf.Clamp(Mathf.RoundToInt(rows*width/depth),2,40);
        var vertices=new Vector3[cols*rows*4];
        var colors=new Color32[vertices.Length];
        var triangles=new int[cols*rows*6];
        for (int z=0;z<rows;z++) for (int x=0;x<cols;x++) {
            int tile=z*cols+x, v=tile*4, t=tile*6;
            float left=(2f*x/cols-1)*width, back=(2f*z/rows-1)*depth;
            float right=left+2*width/cols, front=back+2*depth/rows;
            vertices[v]=new Vector3(left,0,back); vertices[v+1]=new Vector3(left,0,front);
            vertices[v+2]=new Vector3(right,0,front); vertices[v+3]=new Vector3(right,0,back);
            var color=(x+z)%2==0?new Color32(95,94,113,255):new Color32(103,102,122,255);
            for (int k=0;k<4;k++) colors[v+k]=color;
            triangles[t]=v; triangles[t+1]=v+1; triangles[t+2]=v+2;
            triangles[t+3]=v; triangles[t+4]=v+2; triangles[t+5]=v+3;
        }
        floorMesh=new Mesh {name="Exhibit surface",vertices=vertices,colors32=colors,triangles=triangles};
        floorMesh.RecalculateBounds();
        floorMaterial??=new Material(Shader.Find("Sprites/Default"));
        floor.AddComponent<MeshFilter>().sharedMesh=floorMesh;
        floor.AddComponent<MeshRenderer>().sharedMaterial=floorMaterial;
    }
    private static GameObject Child(string name,Transform parent)
    {
        var obj=new GameObject(name); obj.transform.SetParent(parent,false);
        return obj;
    }
    private GameObject Clone(string asset,Transform parent)
    {
        var obj=Object.Instantiate(handles[asset].Result,parent,false);
        foreach (var behavior in obj.GetComponentsInChildren<Behaviour>(true)) behavior.enabled=false;
        foreach (var collider in obj.GetComponentsInChildren<Collider>(true)) collider.enabled=false;
        foreach (var body in obj.GetComponentsInChildren<Rigidbody>(true)) { body.isKinematic=true; body.detectCollisions=false; }
        foreach (var skin in obj.GetComponentsInChildren<SkinnedMeshRenderer>(true)) skin.updateWhenOffscreen=true;
        return obj;
    }
    private static Bounds GetBounds(GameObject obj)
    {
        bool first=true; Bounds box=new();
        foreach (var renderer in obj.GetComponentsInChildren<Renderer>(false)) {
            if (!renderer.enabled || renderer.bounds.size.sqrMagnitude<=0 ||
                (renderer.TryCast<MeshRenderer>()==null && renderer.TryCast<SkinnedMeshRenderer>()==null)) continue;
            if (first) { box=renderer.bounds; first=false; } else box.Encapsulate(renderer.bounds);
        }
        return first?throw new InvalidOperationException(obj.name+" · no renderers"):box;
    }
    internal void Orbit(float dx,float dy) { yaw+=dx; pitch=Mathf.Clamp(pitch+dy,-75,80); Frame(); }
    internal void Zoom(float factor) { zoom=Mathf.Clamp(zoom*factor,.25f,3.8f); Frame(); }
    internal void Reset() { yaw=5; pitch=11; zoom=1; Frame(); }
    private void Frame()
    {
        if (camera==null || !hasBounds || image==null) return;
        float rad=Mathf.Max(.12f,bounds.extents.magnitude);
        var rotation=Quaternion.Euler(pitch,yaw,0);
        var dir=rotation*Vector3.back;
        float tanY=Mathf.Tan(camera.fieldOfView*Mathf.Deg2Rad*.5f), tanX=tanY*image.width/image.height;
        float distance=.1f;
        for (int i=0;i<8;i++) {
            var signs=new Vector3((i&1)==0?-1:1,(i&2)==0?-1:1,(i&4)==0?-1:1);
            var corner=Quaternion.Inverse(rotation)*Vector3.Scale(signs,bounds.extents);
            distance=Mathf.Max(distance,Mathf.Max(Mathf.Abs(corner.x)/tanX,Mathf.Abs(corner.y)/tanY)-corner.z);
        }
        distance*=1.14f*zoom;
        camera.transform.position=bounds.center+dir*distance; camera.transform.LookAt(bounds.center);
        camera.nearClipPlane=Mathf.Max(.004f,rad*.003f); camera.farClipPlane=distance+rad*8+5;
    }
    private void ReleaseExhibits()
    {
        if (display!=null) { display.SetActive(false); Object.Destroy(display); display=null; }
        if (floorMesh!=null) { Object.Destroy(floorMesh); floorMesh=null; }
        foreach (var handle in handles.Values) if (handle.IsValid()) Addressables.Release(handle);
        handles.Clear(); built=false; hasBounds=false;
    }
    public void Dispose()
    {
        ReleaseExhibits();
        if (camera!=null) { camera.enabled=false; camera.targetTexture=null; }
        if (image!=null) { image.Release(); Object.Destroy(image); }
        if (floorMaterial!=null) Object.Destroy(floorMaterial);
        if (root!=null) { root.SetActive(false); Object.Destroy(root); root=null; }
    }
}

using System;
using System.Collections.Generic;
using System.IO;
using System.Security.Cryptography;
using System.Text.Json;
using UnityEngine;
using UnityEngine.AddressableAssets;
using UnityEngine.ResourceManagement.AsyncOperations;
using Object=UnityEngine.Object;

namespace Planeptune.Looks;

// Only files selected by the library transaction reach this directory.
// Multiple alternatives for the same hero must never be applied in file order.
internal static partial class LookSet {
    sealed class Skin {
        internal readonly JsonElement doc;
        internal readonly string assets;
        internal readonly Transition? cue;
        internal Skin(JsonElement value,string folder){
            doc=value;assets=folder;
            if(value.TryGetProperty("transition",out var transition))cue=TransitionPlayer.Read(transition);
        }
    }
    static readonly Dictionary<int,Skin> skins=new();
    static readonly Dictionary<string,AssetBundle> bundles=new();
    static readonly Dictionary<string,AsyncOperationHandle<GameObject>> processors=new();
    static readonly List<Renderer> hidden=new();
    static readonly List<GameObject> replacements=new();
    static readonly List<Object> generated=new();
    static GameObject? current;
    static int actor,retry,hero;
    static bool battle;
    internal static bool Enabled=>skins.Count!=0;
    internal static bool Read(string folder){
        Clear();
        foreach(var path in Directory.GetFiles(folder,"*.svslook.json",SearchOption.AllDirectories)){
            var file=new FileInfo(path);
            if(file.Length>16384 || file.Directory?.Parent?.FullName!=folder)
                throw new InvalidDataException("Look path or size");
            using var json=JsonDocument.Parse(File.ReadAllText(path));
            var v=json.RootElement;
            var target=v.GetProperty("target");
            int id=target.GetProperty("hero").GetInt32();
            if(id<1 || id>8 || v.GetProperty("format").GetInt32()!=1 ||
                v.GetProperty("build").GetString()!="11797782" || target.GetProperty("form").GetString()!="HDD" ||
                target.GetProperty("model").GetString()!=$"C0{id}10_001" ||
                target.GetProperty("attachment").GetInt32()!=250001+100*id ||
                v.GetProperty("parts").GetArrayLength()>14 ||
                (v.GetProperty("parts").GetArrayLength()==0 && !v.TryGetProperty("transition",out _)) || skins.ContainsKey(id))
                throw new InvalidDataException("Invalid or ambiguous look");
            skins.Add(id,new Skin(v.Clone(),Path.Combine(Directory.GetParent(folder)!.FullName,"Assets",file.Directory!.Name)));
        }
        return Enabled;
    }
    internal static bool Matches(int id,GameObject root){
        if(!skins.ContainsKey(id) || root.name!=$"C0{id}10_001(Clone)")return false;
        hero=id;return true;
    }
    internal static void Restore(){
        TransitionPlayer.Stop();
        for(int i=undoHead.Count-1;i>=0;i--)undoHead[i]();
        undoHead.Clear();
        foreach(var r in hidden)if(r!=null)r.forceRenderingOff=false;
        foreach(var obj in replacements)if(obj!=null){obj.SetActive(false);Object.Destroy(obj);}
        foreach(var obj in generated)if(obj!=null)Object.Destroy(obj);
        hidden.Clear();replacements.Clear();generated.Clear();
        actor=retry=0;current=null;
    }
    internal static void Clear(){
        TransitionPlayer.Forget();
        Restore();skins.Clear();
        foreach(var bundle in bundles.Values)if(bundle!=null)bundle.Unload(false);
        bundles.Clear();
        foreach(var handle in processors.Values)if(handle.IsValid())Addressables.Release(handle);
        processors.Clear();
    }
    static Transform? Socket(GameObject root,JsonElement bindings,string key){
        if(key.Length!=7 || !key.StartsWith("LOC_T0") || key[6]<'1' || key[6]>'9')return null;
        var binding=bindings.GetProperty(key);
        Transform? found=null;
        foreach(var t in root.GetComponentsInChildren<Transform>(true)){
            if(t.name!=key)continue;
            if(found!=null || t.parent==null || t.parent.name!=binding.GetProperty("parent").GetString())return null;
            found=t;
        }
        return found;
    }
    static Vector3 Vector(JsonElement v,float min,float max){
        var result=new Vector3();
        for(int i=0;i<3;i++){
            float n=v[i].GetSingle();
            if(!(n>=min && n<=max))throw new InvalidDataException("Local transform");
            result[i]=n;
        }
        return result;
    }
    static GameObject Crystal(){
        var shader=Shader.Find("Sprites/Default");
        if(shader==null || !shader.isSupported)throw new InvalidDataException("Crystal shader");
        var obj=new GameObject("StudioLooks.Diamond");replacements.Add(obj);
        obj.SetActive(false);
        var mesh=new Mesh{name="StudioLooks.Crest"};generated.Add(mesh);
        mesh.vertices=new[]{new Vector3(0,.09f,0),new Vector3(.055f,0,0),new Vector3(0,0,.055f),
            new Vector3(-.055f,0,0),new Vector3(0,0,-.055f),new Vector3(0,-.09f,0)};
        mesh.colors32=new[]{new Color32(246,255,255,255),new Color32(16,246,255,255),new Color32(0,147,255,255),
            new Color32(2,244,251,255),new Color32(0,163,238,255),new Color32(81,8,232,255)};
        mesh.triangles=new[]{0,2,1,0,3,2,0,4,3,0,1,4,5,1,2,5,2,3,5,3,4,5,4,1};
        mesh.RecalculateNormals();mesh.RecalculateBounds();
        var ink=new Material(shader);generated.Add(ink);
        obj.AddComponent<MeshFilter>().sharedMesh=mesh;
        obj.AddComponent<MeshRenderer>().sharedMaterial=ink;
        return obj;
    }
    static GameObject Imported(Skin skin,JsonElement edit,string address){
        string sha=edit.GetProperty("sha").GetString()!;
        if(sha.Length!=64 || !address.StartsWith("assets/") || !address.EndsWith(".prefab") || address.Contains(".."))
            throw new InvalidDataException("Resource");
        foreach(char c in sha)if(!"0123456789abcdef".Contains(c))throw new InvalidDataException("SHA-256");
        if(!bundles.TryGetValue(sha,out var bundle)){
            var path=Path.Combine(skin.assets,sha+".bundle");
            if(new FileInfo(path).Length>64*1024*1024)throw new InvalidDataException("AssetBundle size");
            using var src=File.OpenRead(path);
            using var hash=SHA256.Create();
            if(Convert.ToHexString(hash.ComputeHash(src)).ToLowerInvariant()!=sha)throw new InvalidDataException("SHA-256");
            bundle=AssetBundle.LoadFromFile(path);
            if(bundle==null)throw new InvalidDataException("AssetBundle");
            bundles.Add(sha,bundle);
        }
        var prefab=bundle.LoadAsset<GameObject>(address);
        if(prefab==null || prefab.GetComponentsInChildren<MonoBehaviour>(true).Length!=0)
            throw new InvalidDataException("Look prefab");
        return prefab;
    }
    static Color LightValue(JsonElement glow){
        string value=glow.GetProperty("color").GetString()!;
        float power=glow.GetProperty("power").GetSingle();
        if(value.Length!=6 || !(power>=0 && power<=8))throw new InvalidDataException("Glow");
        uint rgb=Convert.ToUInt32(value,16);
        return new Color((rgb>>16)*power/255f,((rgb>>8)&255)*power/255f,(rgb&255)*power/255f,1);
    }
    static void NativeGlow(GameObject clone,JsonElement glow){
        if(glow.GetProperty("mask").GetString()!="native")throw new InvalidDataException("Emission mask");
        Color color=LightValue(glow);
        bool any=false;
        foreach(var renderer in clone.GetComponentsInChildren<MeshRenderer>(true)){
            var mats=renderer.sharedMaterials;
            bool changed=false;
            for(int i=0;i<mats.Length;i++){
                var src=mats[i];
                if(src==null || !src.HasProperty("_Emissive_Color") || !src.HasProperty("_Emissive_Tex")
                   || src.GetTexture("_Emissive_Tex")==null)continue;
                var mat=new Material(src);generated.Add(mat);
                mat.SetColor("_Emissive_Color",color);
                mats[i]=mat;changed=any=true;
            }
            if(changed)renderer.sharedMaterials=mats;
        }
        if(!any)throw new InvalidDataException("Missing _Emissive_Tex");
    }
    static GameObject Kit(string slot,int side,JsonElement edit){
        var shape=new Prism(slot,side);
        var shader=Shader.Find("Sprites/Default");
        if(shader==null || !shader.isSupported)throw new InvalidDataException("Prism shader");
        var obj=new GameObject("StudioLooks.Prism."+slot);replacements.Add(obj);
        obj.SetActive(false);
        var mesh=new Mesh{name="StudioLooks.Prism."+slot};generated.Add(mesh);
        var vertices=new Vector3[shape.colors.Count];
        var colors=new Color32[vertices.Length];
        for(int i=0;i<vertices.Length;i++){
            vertices[i]=new Vector3(shape.xyz[i*3],shape.xyz[i*3+1],shape.xyz[i*3+2]);
            uint c=shape.colors[i];
            colors[i]=new Color32((byte)(c>>24),(byte)(c>>16),(byte)(c>>8),(byte)c);
        }
        var plain=new List<int>();
        if(edit.TryGetProperty("glow",out var glow)){
            var selected=new List<int>();
            string mask=glow.GetProperty("mask").GetString()!;
            for(int i=0;i<shape.indices.Count;i+=3){
                var group=Prism.Luminous(shape.colors[shape.indices[i]],mask)?selected:plain;
                for(int j=0;j<3;j++)group.Add(shape.indices[i+j]);
            }
            if(selected.Count==0)throw new InvalidDataException("Empty emission mask");
            var lit=new Mesh{name="StudioLooks.Neon."+slot};generated.Add(lit);
            var white=new Color32[colors.Length];
            for(int i=0;i<colors.Length;i++)white[i]=new Color32(255,255,255,colors[i].a);
            lit.vertices=vertices;lit.colors32=white;lit.triangles=selected.ToArray();
            lit.RecalculateNormals();lit.RecalculateBounds();
            var layer=new GameObject("StudioLooks.Neon."+slot);layer.transform.SetParent(obj.transform,false);
            var neon=new Material(shader);generated.Add(neon);
            neon.SetColor("_Color",LightValue(glow));
            layer.AddComponent<MeshFilter>().sharedMesh=lit;
            layer.AddComponent<MeshRenderer>().sharedMaterial=neon;
        }else plain=shape.indices;
        mesh.vertices=vertices;mesh.colors32=colors;mesh.triangles=plain.ToArray();
        mesh.RecalculateNormals();mesh.RecalculateBounds();
        var ink=new Material(shader);generated.Add(ink);
        obj.AddComponent<MeshFilter>().sharedMesh=mesh;
        obj.AddComponent<MeshRenderer>().sharedMaterial=ink;
        return obj;
    }
    static bool Body(GameObject root,JsonElement binding){
        SkinnedMeshRenderer? source=null;
        foreach(var r in root.GetComponentsInChildren<SkinnedMeshRenderer>(true)){
            if(!r.name.StartsWith("body") || r.name!=binding.GetProperty("node").GetString() ||
               r.transform.parent?.name!=binding.GetProperty("parent").GetString())continue;
            if(source!=null || r.forceRenderingOff || !r.enabled || r.sharedMesh==null)return false;
            source=r;
        }
        if(source==null)return false;
        // The fitted suit retains the original weights and joints. The separate
        // breastplate follows Spine2. Never clone the face, hair or actor scripts.
        var obj=new GameObject("StudioLooks.Suit");replacements.Add(obj);
        obj.SetActive(false);obj.layer=source.gameObject.layer;
        obj.transform.SetParent(source.transform.parent,false);
        obj.transform.localPosition=source.transform.localPosition;
        obj.transform.localRotation=source.transform.localRotation;
        obj.transform.localScale=source.transform.localScale;
        var suit=obj.AddComponent<SkinnedMeshRenderer>();
        suit.sharedMesh=source.sharedMesh;suit.bones=source.bones;suit.rootBone=source.rootBone;
        suit.localBounds=source.localBounds;suit.sharedMaterials=source.sharedMaterials;
        hidden.Add(source);
        return true;
    }
    static bool Prepare(GameObject root,Skin skin,JsonElement edit){
        var slot=edit.GetProperty("slot").GetString()!;
        var mode=edit.GetProperty("mode").GetString();
        var bindings=skin.doc.GetProperty("bindings");
        var binding=bindings.GetProperty(slot);
        if(slot=="face" || slot=="hair"){
            if(mode!="hide" && mode!="style")return false;
            Renderer? found=null;
            foreach(var renderer in root.GetComponentsInChildren<Renderer>(true)){
                if(renderer.name!=binding.GetProperty("node").GetString() || !renderer.name.StartsWith(slot) ||
                    renderer.transform.parent?.name!=binding.GetProperty("parent").GetString())continue;
                if(found!=null || (renderer.forceRenderingOff && !(slot=="hair" && mode=="style" &&
                    renderer.transform.Find("SVS hair surface")!=null)))return false;
                found=renderer;
            }
            if(found==null)return false;
            if(mode=="style")return Style(found,root,edit,slot=="hair");
            hidden.Add(found);return true;
        }
        if(slot=="body" || slot=="gloveR" || slot=="gloveL"){
            if(mode!="replace" || edit.GetProperty("socket").GetString()!=slot)return false;
            var bone=slot=="body"?"Character1_Spine2":slot=="gloveR"?"Character1_RightHand":"Character1_LeftHand";
            Transform? at=null;
            foreach(var t in root.GetComponentsInChildren<Transform>(true)){
                if(t.name!=bone)continue;
                if(at!=null)return false;
                at=t;
            }
            if(at==null)return false;
            if(slot=="body" && (edit.GetProperty("address").GetString()!="studio.prism" || !Body(root,binding)))return false;
            return Replace(skin,edit,at,null,root.layer);
        }
        var socket=Socket(root,bindings,slot);
        string name=binding.GetProperty("model").GetString()!;
        if(socket==null || !name.StartsWith("A") || name.Contains("/"))return false;
        var stock=socket.Find("ModelAttach/"+name+"(Clone)");
        if(stock==null || !stock.gameObject.activeInHierarchy)return false;
        int previous=hidden.Count;
        foreach(var r in stock.GetComponentsInChildren<Renderer>(true)){
            if(r.forceRenderingOff)return false;
            if(r.enabled)hidden.Add(r);
        }
        if(hidden.Count==previous)return false;
        if(mode=="hide")return true;
        if(mode!="replace")return false;
        var dest=Socket(root,bindings,edit.GetProperty("socket").GetString()!);
        if(dest==null)return false;
        return Replace(skin,edit,dest,stock,stock.gameObject.layer);
    }
    static bool Replace(Skin skin,JsonElement edit,Transform dest,Transform? stock,int layer){
        string address=edit.GetProperty("address").GetString()!;
        GameObject part;
        if(address=="studio.prism"){
            string key=edit.GetProperty("socket").GetString()!;
            var side=skin.doc.GetProperty("bindings").GetProperty(key).GetProperty("side").GetInt32();
            part=Kit(key,side,edit);
        }
        else if(address=="marker.diamond")part=Crystal();
        else{
            if(address=="stock" && stock==null)return false;
            GameObject prefab;
            if(address.StartsWith("svs.processor/",StringComparison.Ordinal)){
                if(stock==null || edit.GetProperty("slot").GetString()!=dest.name)return false;
                prefab=processors[address].Result;
            }else prefab=address=="stock"?stock!.gameObject:Imported(skin,edit,address);
            part=Object.Instantiate(prefab);replacements.Add(part);
            part.name="StudioLooks.Part";part.SetActive(false);
            if(edit.TryGetProperty("glow",out var glow))NativeGlow(part,glow);
            if(part.GetComponentsInChildren<Renderer>(true).Length==0)return false;
        }
        foreach(var t in part.GetComponentsInChildren<Transform>(true))t.gameObject.layer=layer;
        part.transform.SetParent(dest,false);
        part.transform.localPosition=Vector(edit.GetProperty("offset"),-5,5);
        part.transform.localEulerAngles=Vector(edit.GetProperty("rotation"),-360,360);
        part.transform.localScale=Vector(edit.GetProperty("scale"),.01f,10);
        return true;
    }
    // Load in parallel only for this actor. Do not hide any stock renderer while waiting.
    static bool ProcessorsReady(Skin skin){
        bool ready=true;
        foreach(var edit in skin.doc.GetProperty("parts").EnumerateArray()){
            if(!edit.TryGetProperty("address",out var field))continue;
            string address=field.GetString()!;
            if(!address.StartsWith("svs.processor/",StringComparison.Ordinal))continue;
            var fields=address.Split('/');
            if(fields.Length!=5 || fields[1].Length!=1 || fields[1][0]<'1' || fields[1][0]>'8' ||
               fields[1]==hero.ToString() || fields[4].Length!=64)throw new InvalidDataException("Processor source");
            string model=fields[3];
            if(model.Length!=9 || model[0]!='A' || !model.EndsWith("_001",StringComparison.Ordinal))
                throw new InvalidDataException("Processor model");
            for(int i=1;i<=4;i++)if(model[i]<'0' || model[i]>'9')throw new InvalidDataException("Processor ID");
            string path="Assets/Project/AppData/Game/Model/Attach/"+model.Substring(0,5)+"/Prefab/"+model+".prefab";
            if(!processors.TryGetValue(address,out var handle)){
                handle=Addressables.LoadAssetAsync<GameObject>((Il2CppSystem.Object)path);
                processors.Add(address,handle);
            }
            if(!handle.IsDone){ready=false;continue;}
            if(handle.Status!=AsyncOperationStatus.Succeeded || handle.Result==null || handle.Result.name!=model ||
                handle.Result.GetComponentsInChildren<MonoBehaviour>(true).Length!=0 ||
                handle.Result.GetComponentsInChildren<SkinnedMeshRenderer>(true).Length!=0)
                throw new InvalidDataException(path);
        }
        return ready;
    }
    internal static void Present(GameObject? root,int key,bool inBattle,bool ready){
        Draw(root,key,inBattle);
        if(current==null || !ready){TransitionPlayer.Stop();return;}
        var cue=skins[hero].cue;
        if(cue!=null)TransitionPlayer.Play(current,key,inBattle,cue);
    }
    static void Draw(GameObject? root,int key,bool inBattle){
        if(actor!=0){
            bool valid=current!=null && root==current && actor==key && battle==inBattle;
            if(valid){
                foreach(var obj in replacements)if(obj==null || !obj.activeInHierarchy)valid=false;
                foreach(var r in hidden)if(r==null || !r.gameObject.activeInHierarchy)valid=false;
            }
            if(valid){foreach(var r in hidden)if(!r.forceRenderingOff)r.forceRenderingOff=true;return;}
            Restore();
        }
        if(root==null || Time.frameCount<retry)return;
        var skin=skins[hero];
        if(!ProcessorsReady(skin)){retry=Time.frameCount+2;return;}
        foreach(var edit in skin.doc.GetProperty("parts").EnumerateArray()){
            if(!Prepare(root,skin,edit)){Restore();retry=Time.frameCount+24;return;}
        }
        foreach(var r in hidden)r.forceRenderingOff=true;
        foreach(var obj in replacements)obj.SetActive(true);
        current=root;actor=key;battle=inBattle;
    }
}

using System;
using System.Collections.Generic;
using UnityEngine;

namespace Svs.Heroes;

// Only this model's material slots receive the new diffuse and shade maps.
internal static class HeroPalette
{
    internal sealed class Slot
    {
        internal Renderer Renderer=null!;
        internal int Index;
        internal Material Previous=null!, Variant=null!;
    }
    private static readonly Dictionary<(int,uint,bool),Texture2D> variants=new();
    private static readonly Dictionary<(int,uint,bool),Material> materials=new();
    private static readonly int Main=Shader.PropertyToID("_MainTex"), Shade=Shader.PropertyToID("_1st_ShadeMap");

    private static Texture2D Recolor(Texture source,HeroApi.Entry hero,bool hdd)
    {
        var key=(source.GetInstanceID(),hero.Id,hdd);
        if(variants.TryGetValue(key,out var existing) && existing!=null)return existing;
        int w=Math.Min(512,source.width),h=Math.Max(1,w*source.height/source.width);
        var previous=RenderTexture.active;
        var rt=RenderTexture.GetTemporary(w,h,0,RenderTextureFormat.ARGB32,RenderTextureReadWrite.sRGB);
        var recolored=new Texture2D(w,h,TextureFormat.RGBA32,false);
        try {
            Graphics.Blit(source,rt);RenderTexture.active=rt;
            recolored.ReadPixels(new Rect(0,0,w,h),0,0,false);
            Color32[] pixels=recolored.GetPixels32();
            Color32 light=Color.Lerp(hero.Crystal,Color.white,hdd?.72f:.54f);
            Color32 dark=Color.Lerp(Color.black,hero.Crystal,hdd?.22f:.18f);
            for(int i=0;i<pixels.Length;i++){
                var p=pixels[i];
                float l=Mathf.Clamp01((p.r*.25f+p.g*.55f+p.b*.2f)/255f);
                pixels[i]=new Color32((byte)Mathf.Lerp(dark.r,light.r,l),(byte)Mathf.Lerp(dark.g,light.g,l),(byte)Mathf.Lerp(dark.b,light.b,l),p.a);
            }
            recolored.SetPixels32(pixels);recolored.Apply(false,true);
            recolored.name="SVS.Hero.Hair."+hero.Id+(hdd?".HDD.":".Normal.")+source.name;
            recolored.wrapMode=source.wrapMode;recolored.hideFlags=HideFlags.DontUnloadUnusedAsset;variants[key]=recolored;
            return recolored;
        }catch{UnityEngine.Object.Destroy(recolored);throw;}
        finally{RenderTexture.active=previous;RenderTexture.ReleaseTemporary(rt);}
    }

    internal static void Apply(GameObject root,HeroApi.Entry hero,bool hdd,List<Slot> slots)
    {
        foreach(var renderer in root.GetComponentsInChildren<SkinnedMeshRenderer>(true)){
            var mats=renderer.sharedMaterials;
            bool changed=false;
            for(int i=0;i<mats.Length;i++){
                var mat=mats[i];
                if(mat==null || !mat.name.Contains("_M_hair",StringComparison.OrdinalIgnoreCase) || !mat.HasProperty(Main) || mat.GetTexture(Main)==null)continue;
                var key=(mat.GetInstanceID(),hero.Id,hdd);
                if(!materials.TryGetValue(key,out var copy) || copy==null){
                    copy=new Material(mat){name="SVS.Hero.Hair."+hero.Id+(hdd?".HDD.":".Normal.")+mat.name,hideFlags=HideFlags.DontUnloadUnusedAsset};
                    var diffuse=Recolor(mat.GetTexture(Main),hero,hdd);
                    copy.SetTexture(Main,diffuse);copy.mainTexture=diffuse;
                    if(copy.HasProperty("_BaseMap"))copy.SetTexture("_BaseMap",diffuse);
                    if(mat.HasProperty(Shade) && mat.GetTexture(Shade) is {} shadow)copy.SetTexture(Shade,Recolor(shadow,hero,hdd));
                    materials[key]=copy;
                }
                slots.Add(new Slot{Renderer=renderer,Index=i,Previous=mat,Variant=copy});
                mats[i]=copy;changed=true;
            }
            if(changed)renderer.sharedMaterials=mats;
        }
    }
    internal static void Restore(List<Slot> slots)
    {
        foreach(var s in slots){
            if(s.Renderer==null)continue;
            var mats=s.Renderer.sharedMaterials;
            if(s.Index>=mats.Length || mats[s.Index]!=s.Variant)continue;
            mats[s.Index]=s.Previous;s.Renderer.sharedMaterials=mats;
        }
    }
    internal static void Ensure(GameObject root,HeroApi.Entry hero,bool hdd,List<Slot> slots)
    {
        bool ready=slots.Count>0;
        foreach(var s in slots){
            if(s.Renderer==null){ready=false;break;}
            var mats=s.Renderer.sharedMaterials;
            if(s.Index>=mats.Length || mats[s.Index]!=s.Variant){ready=false;break;}
        }
        if(ready)return;
        Restore(slots);slots.Clear();Apply(root,hero,hdd,slots);
    }
    internal static void Clear(){
        foreach(var mat in materials.Values)if(mat!=null)UnityEngine.Object.Destroy(mat);materials.Clear();
        foreach(var texture in variants.Values)if(texture!=null)UnityEngine.Object.Destroy(texture);variants.Clear();
    }
}

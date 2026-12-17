using System;
using System.Collections.Generic;
using System.IO;
using System.Runtime.InteropServices;
using System.Text.Json;
using UnityEngine;

namespace Planeptune.Looks;

internal static partial class LookSet {
    static readonly List<Action> undoHead=new();
    static Texture2D Paint(Texture source,bool hair,string tint,string symbol,string ink){
        int w=source.width,h=source.height;
        if(w<64 || h<64 || w>4096 || h>4096 || (!hair && w!=h))throw new InvalidDataException("HDD atlas");
        var prior=RenderTexture.active;
        var rt=RenderTexture.GetTemporary(w,h,0,RenderTextureFormat.ARGB32,RenderTextureReadWrite.sRGB);
        try{
            Graphics.Blit(source,rt);
            RenderTexture.active=rt;
            var copy=new Texture2D(w,h,TextureFormat.RGBA32,true,false);
            generated.Add(copy);
            copy.name="StudioLooks."+source.name;
            copy.wrapMode=source.wrapMode;copy.filterMode=source.filterMode;
            copy.ReadPixels(new Rect(0,0,w,h),0,0,false);
            // Only mip zero is needed. Avoid one interop call per byte of an IL2CPP array.
            int length=checked(w*h*4);
            var pixels=copy.GetWritableImageData(0);
            if(pixels==IntPtr.Zero || copy.GetRawImageDataSize()<length)throw new InvalidDataException("RGBA32 readback");
            var data=new byte[length];
            Marshal.Copy(pixels,data,0,length);
            HeadPaint.Apply(data,w,h,true,hair,tint,symbol,ink);
            Marshal.Copy(data,0,pixels,length);
            copy.Apply(true,true);
            return copy;
        }finally{
            RenderTexture.active=prior;
            RenderTexture.ReleaseTemporary(rt);
        }
    }
    static bool Style(Renderer r,GameObject root,JsonElement edit,bool hair){
        string tint=edit.GetProperty("tint").GetString()!;
        string symbol=hair?"stock":edit.GetProperty("symbol").GetString()!;
        string ink=hair?"FFFFFF":edit.GetProperty("ink").GetString()!;
        if(symbol is not ("stock" or "none" or "diamond" or "star" or "ring" or "cross"))return false;
        if(hair){
            float back=edit.GetProperty("back").GetSingle(),front=edit.GetProperty("front").GetSingle();
            if(!(back>=.5f && back<=1.30f && front>=.75f && front<=1.15f))return false;
            int groups=0;
            foreach(var t in root.GetComponentsInChildren<Transform>(true)){
                if(!t.name.StartsWith("FPB_") || t.parent==null || t.parent.name!="Character1_Head")continue;
                int group=t.name.Contains("_Back_")?1:t.name.Contains("_Front_")?2:0;
                if(group==0)continue;
                groups|=group;
                var before=t.localScale;
                undoHead.Add(()=>{if(t!=null)t.localScale=before;});
                t.localScale=before*(group==1?back:front);
            }
            if(groups!=3)return false;
        }
        if(tint=="" && symbol=="stock")return true;
        var old=r.sharedMaterials;
        var mats=r.sharedMaterials;
        var cache=new Dictionary<int,Texture2D>();
        bool painted=false;
        for(int i=0;i<mats.Length;i++){
            var src=mats[i];
            if(src==null)continue;
            Material? mat=null;
            foreach(var key in new[]{"_MainTex","_1st_ShadeMap"}){
                if(!src.HasProperty(key))continue;
                var texture=src.GetTexture(key);
                if(texture==null || !(hair?texture.name.EndsWith("_hair_c") || texture.name.EndsWith("_hair_s1"):
                    texture.name=="face_parts_c" || texture.name=="face_parts_s1"))continue;
                if(!cache.TryGetValue(texture.GetInstanceID(),out var copy)){
                    copy=Paint(texture,hair,tint,symbol,ink);
                    cache.Add(texture.GetInstanceID(),copy);
                }
                if(mat==null){mat=new Material(src);generated.Add(mat);mats[i]=mat;}
                mat.SetTexture(key,copy);
                if(key=="_MainTex")painted=true;
            }
        }
        if(!painted)throw new InvalidDataException("Missing HDD texture on "+r.name);
        undoHead.Add(()=>{if(r!=null)r.sharedMaterials=old;});
        r.sharedMaterials=mats;
        // SvsFix may route the animated hair through a separate collision-corrected mesh.
        // Never change its visibility or disable the physics component.
        if(hair){
            var surface=r.transform.Find("SVS hair surface")?.GetComponent<MeshRenderer>();
            var previous=surface==null?null:surface.sharedMaterials;
            if(surface!=null)surface.sharedMaterials=mats;
            undoHead.Add(()=>{
                // Physics may create or recreate the surface after the initial swap.
                // Release references to our temporary materials before destroying them.
                if(r==null)return;
                var now=r.transform.Find("SVS hair surface")?.GetComponent<MeshRenderer>();
                if(now==null)return;
                if(now==surface && previous!=null && previous.Length>0 && previous[0]!=null)
                    now.sharedMaterials=previous;
                else if(now.sharedMaterial==mats[0] || now.sharedMaterial==null)
                    now.sharedMaterials=old;
            });
        }
        return true;
    }
}

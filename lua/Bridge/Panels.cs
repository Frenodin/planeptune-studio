using System;
using System.Collections.Generic;
using System.Globalization;
using System.Linq;
using System.Reflection;
using System.Text.Json;
using HarmonyLib;
using UnityEngine;
using UnityEngine.InputSystem;

namespace Svs.LuaHost;

public sealed partial class ScriptPump {
    private sealed record Meter(string Owner,string Key,string Ru,string En,int Value,int Max,string ButtonRu,string ButtonEn);
    private static readonly List<Meter> meters=new();
    private static readonly string[] shortcuts={"F1","F2","F3","Insert"};
    private static Func<bool>? menuLanguage,menuOpen;
    private static Action<string>? tracePanel;
    private static Meter? pressed;
    private static int heldKeys,styleScale;
    private static GUIStyle? heading,caption,button;
    private static bool EnglishUI=>menuLanguage?.Invoke()??CultureInfo.CurrentUICulture.TwoLetterISOLanguageName!="ru";
    private static bool PanelVisible=>meters.Count>0 && field!=0 && !Starting && menuOpen?.Invoke()!=true;
    internal static void SetupPanels(Session owner,Harmony hooks,Action<string> logger){
        tracePanel=logger;
        var fix=AppDomain.CurrentDomain.GetAssemblies().FirstOrDefault(a=>a.GetName().Name=="SvsFix");
        Func<bool>? Access(string type,string property)=>fix?.GetType("SvsFix."+type)?.GetProperty(property,
            BindingFlags.Static|BindingFlags.NonPublic|BindingFlags.Public)?.GetGetMethod(true)?.CreateDelegate<Func<bool>>();
        menuLanguage=Access("ModMenuText","English");
        menuOpen=Access("ModMenu","IsOpen");
        // The stand console uses Ctrl+F11. Keep F11 alone for the SVS Fix menu.
        if(devFolder!=null && fix?.GetType("SvsFix.ModMenu") is {} menu &&
            AccessTools.Field(menu,"menuPressed")?.FieldType==typeof(bool) && AccessTools.DeclaredMethod(menu,"Update") is {} update){
            try{hooks.Patch(update,prefix:new HarmonyMethod(typeof(ScriptPump),nameof(MenuKey)));}
            catch(Exception e){logger("lua.menu|"+e.GetBaseException().Message);}
        }
        owner.Panel=PanelAction;
        owner.ClearPanels=ClearPanels;
    }
    private static void MenuKey(ref bool ___menuPressed){
        var k=Keyboard.current;
        if(k!=null && k.f11Key.isPressed && (k.leftCtrlKey.isPressed || k.rightCtrlKey.isPressed))___menuPressed=true;
    }
    private static void ClearPanels(string? owner){
        if(owner==null || pressed?.Owner==owner)pressed=null;
        if(meters.RemoveAll(m=>owner==null || m.Owner==owner)>0)tracePanel?.Invoke("lua.ui|removed|"+(owner??"*")+"|"+meters.Count);
    }
    private static bool PanelAction(string owner,string op,JsonElement args){
        string key=args[0].GetString()!;
        int index=meters.FindIndex(m=>m.Owner==owner && m.Key==key);
        if(op=="ui.close"){
            if(index>=0){if(pressed==meters[index])pressed=null;meters.RemoveAt(index);}
            return true;
        }
        if(field==0 || (index<0 && meters.Count>=4))return false;
        var item=new Meter(owner,key,args[1].GetString()!,args[2].GetString()!,args[3].GetInt32(),args[4].GetInt32(),args[5].GetString()!,args[6].GetString()!);
        if(index<0)meters.Add(item);else meters[index]=item;
        return true;
    }
    private static void ClickMeter(Session s,Meter item,int slot){
        if(!PanelVisible || !Application.isFocused)return;
        s.Emit("ui.click",new{key=item.Key,value=item.Value,maximum=item.Max,slot=slot+1,map=field,language=EnglishUI?"en":"ru"},item.Owner);
        tracePanel?.Invoke($"lua.ui|click|{item.Owner}|{item.Key}|{slot+1}");
    }
    private static void PollPanels(Session s){
        var k=Keyboard.current;
        if(k==null || !PanelVisible || !Application.isFocused){pressed=null;heldKeys=0;return;}
        int down=0;
        if(k.f1Key.isPressed)down|=1;
        if(k.f2Key.isPressed)down|=2;
        if(k.f3Key.isPressed)down|=4;
        if(k.insertKey.isPressed)down|=8;
        int first=down & ~heldKeys;heldKeys=down;
        for(int i=0;i<meters.Count;i++)if((first&(1<<i))!=0)ClickMeter(s,meters[i],i);
    }
    private static GUIStyle LabelStyle(int size,bool bold,TextAnchor anchor){
        var style=new GUIStyle(GUI.skin.label){fontSize=size,alignment=anchor,fontStyle=bold?FontStyle.Bold:FontStyle.Normal,
            richText=false,wordWrap=false,clipping=TextClipping.Clip,padding=new RectOffset(0,0,0,0)};
        style.normal.textColor=Color.white;
        return style;
    }
    private static void DrawPanels(){
        if(!PanelVisible)return;
        int depth=GUI.depth;
        var color=GUI.color;
        try{
            GUI.depth=-370;
            float scale=Mathf.Min(Mathf.Min(Screen.width/1600f,Screen.height/900f),1.8f);
            int size=Mathf.RoundToInt(16*scale);
            if(heading==null || styleScale!=size){
                heading=LabelStyle(size,true,TextAnchor.MiddleLeft);
                caption=LabelStyle(Mathf.Max(10,size-2),false,TextAnchor.MiddleRight);
                button=LabelStyle(Mathf.Max(10,size-2),true,TextAnchor.MiddleCenter);
                styleScale=size;
            }
            bool en=EnglishUI;
            var ev=Event.current;
            for(int i=0;i<meters.Count;i++){
                var m=meters[i];
                float x=Screen.width-348*scale,y=Screen.height*.36f+108*i*scale;
                Rect Area(float dx,float dy,float w,float h)=>new Rect(x+dx*scale,y+dy*scale,w*scale,h*scale);
                void Box(Rect r,Color fill,float radius){
                    GUI.color=Color.white;
                    GUI.DrawTexture(r,Texture2D.whiteTexture,ScaleMode.StretchToFill,true,0,fill,0f,radius*scale);
                }
                var action=Area(12,56,296,30);
                bool hover=ev!=null && action.Contains(ev.mousePosition) && Cursor.visible;
                if(ev!=null && ev.button==0 && hover && ev.type==EventType.MouseDown){
                    pressed=m;ev.Use();
                }else if(ev!=null && ev.button==0 && ev.type==EventType.MouseUp && pressed?.Owner==m.Owner && pressed.Key==m.Key){
                    pressed=null;
                    if(hover && S!=null)ClickMeter(S,m,i);
                    ev.Use();
                }
                if(ev?.type!=EventType.Repaint)continue;
                Box(Area(0,0,320,98),new Color(.066f,.078f,.17f,.96f),10);
                Box(Area(12,38,296,7),new Color(.23f,.27f,.41f,1),3);
                if(m.Value>0)Box(Area(12,38,296f*m.Value/m.Max,7),new Color(.3f,.89f,.83f,1),3);
                Box(action,hover?new Color(.42f,.37f,.87f,1):new Color(.27f,.24f,.68f,1),6);
                GUI.Label(Area(12,5,181,30),en?m.En:m.Ru,heading);
                GUI.Label(Area(195,5,113,30),m.Value+" / "+m.Max,caption);
                GUI.Label(action,(en?m.ButtonEn:m.ButtonRu)+"   ·   "+shortcuts[i],button);
            }
        }catch(Exception e){
            S?.Fault("panels",e);ClearPanels(null);
        }finally{GUI.color=color;GUI.depth=depth;}
    }
}

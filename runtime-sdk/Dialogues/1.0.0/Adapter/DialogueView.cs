using System;
using Il2CppInterop.Runtime;
using UnityEngine;
using UnityEngine.UI;

namespace Svs.Dialogues;

internal sealed class DialogueView : IDisposable
{
    private readonly GameObject root;
    private readonly Text title, speaker, line, optionA, optionB, hint;
    private readonly RectTransform first, second;
    private readonly Font font;
    private static readonly Color Ink=new Color(.97f,.96f,1f,1f);
    private static readonly Color Lilac=new Color(.83f,.73f,1f,1f);
    private static readonly Color Aqua=new Color(.47f,.96f,.96f,1f);

    internal DialogueView()
    {
        root=new GameObject("SVS.Dialogue.Field",new[]{Il2CppType.Of<RectTransform>()});
        root.SetActive(false);
        try {
            UnityEngine.Object.DontDestroyOnLoad(root);
            var canvas=root.AddComponent<Canvas>();
            canvas.renderMode=RenderMode.ScreenSpaceOverlay;
            canvas.sortingOrder=32000;
            var scaler=root.AddComponent<CanvasScaler>();
            scaler.uiScaleMode=CanvasScaler.ScaleMode.ScaleWithScreenSize;
            scaler.referenceResolution=new Vector2(1280,720);
            scaler.screenMatchMode=CanvasScaler.ScreenMatchMode.MatchWidthOrHeight;
            scaler.matchWidthOrHeight=.5f;
            font=Resources.GetBuiltinResource<Font>("Arial.ttf");
            if(font==null) throw new InvalidOperationException("The dialogue font could not be loaded");
            var panel=Box("Panel",root.transform,0,1,0,42,-42,16,278,new Color(.075f,.055f,.145f,.97f));
            Box("Rule",panel,0,1,1,0,0,-4,0,Lilac);
            title=Label("Title",panel,.52f,1,1,0,-26,-52,-12,21,Lilac,TextAnchor.MiddleRight);
            speaker=Label("Speaker",panel,0,.52f,1,26,0,-53,-9,30,Aqua,TextAnchor.MiddleLeft);
            line=Label("Line",panel,0,1,1,26,-26,-127,-57,25,Ink,TextAnchor.UpperLeft);
            first=Choice("First",panel,0,.5f,24,-8,"1","OptionA",out optionA);
            second=Choice("Second",panel,.5f,1,8,-24,"2","OptionB",out optionB);
            hint=Label("Hint",panel,0,1,0,24,-24,8,47,19,Lilac,TextAnchor.MiddleRight);
        } catch { UnityEngine.Object.Destroy(root); throw; }
    }

    // left/right are horizontal anchor fractions, y is 0 for bottom and 1 for top.
    private static RectTransform Rect(string name,Transform parent,float left,float right,float y,
                                      float xMin,float xMax,float yMin,float yMax)
    {
        var go=new GameObject(name,new[]{Il2CppType.Of<RectTransform>()});
        var rect=go.GetComponent<RectTransform>();
        rect.SetParent(parent,false);
        rect.anchorMin=new Vector2(left,y); rect.anchorMax=new Vector2(right,y);
        rect.offsetMin=new Vector2(xMin,yMin); rect.offsetMax=new Vector2(xMax,yMax);
        return rect;
    }
    private static RectTransform Box(string name,Transform parent,float l,float r,float y,float xMin,float xMax,
                                     float yMin,float yMax,Color tint)
    {
        var rect=Rect(name,parent,l,r,y,xMin,xMax,yMin,yMax);
        var image=rect.gameObject.AddComponent<Image>(); image.color=tint; image.raycastTarget=false;
        return rect;
    }
    private Text Label(string name,Transform parent,float l,float r,float y,float xMin,float xMax,float yMin,
                       float yMax,int size,Color tint,TextAnchor align)
    {
        var label=Rect(name,parent,l,r,y,xMin,xMax,yMin,yMax).gameObject.AddComponent<Text>();
        label.font=font; label.color=tint; label.fontSize=size; label.alignment=align;
        label.supportRichText=false; label.raycastTarget=false;
        label.resizeTextForBestFit=true; label.resizeTextMinSize=16; label.resizeTextMaxSize=size;
        return label;
    }
    private RectTransform Choice(string name,Transform parent,float l,float r,float left,float right,
                                 string key,string textName,out Text text)
    {
        var box=Box(name,parent,l,r,0,left,right,60,120,new Color(.22f,.17f,.34f,1));
        Label("Key",box,0,0,0,12,48,0,60,24,Aqua,TextAnchor.MiddleCenter).text=key;
        text=Label(textName,box,0,1,0,57,-12,0,60,23,Ink,TextAnchor.MiddleLeft);
        return box;
    }
    internal void Show(string name,Speech speech,string? a,string? b)
    {
        title.text=name; speaker.text=speech.Speaker; line.text=speech.Text;
        optionA.text=a??""; optionB.text=b??"";
        first.gameObject.SetActive(a!=null); second.gameObject.SetActive(b!=null);
        hint.text=a==null ? "Enter — дальше" : "1 или 2 — выбрать ответ";
        root.SetActive(true);
    }
    internal void Hide() => root.SetActive(false);
    public void Dispose() => UnityEngine.Object.Destroy(root);
}

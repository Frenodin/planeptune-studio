using System;
using System.Collections.Generic;
using System.Reflection;
using UnityEngine;
using UnityEngine.InputSystem;
using Rows=System.Collections.Generic.List<(int id,string name,string reason,bool current)>;

namespace Planeptune;

// Compiled into both optional adapters. One renderer owns the battle menu.
// The bridge uses only runtime/game types, so either adapter can run alone.
internal static class FormMenu {
    const string Owner="Planeptune.FormMenu.Owner.1",Extras="Planeptune.FormMenu.Extras.1";
    static readonly AppDomain domain=AppDomain.CurrentDomain;
    static Func<RpgUnit,int[]?>? rules;
    static Func<RpgUnit,int,bool,Rows,bool>? extra;
    static readonly Rows rows=new();
    static readonly PropertyInfo? language=Type.GetType("SvsFix.ModMenuText, SvsFix",false)?
        .GetProperty("English",BindingFlags.Static|BindingFlags.Public|BindingFlags.NonPublic);
    static bool english,shown,padMode,visible;
    static int retry;
    static int selected,points,maximum,fee,threshold,level;
    static IntPtr actor;
    static string T(string ru,string en)=>english?en:ru;
    internal static void Attach(Func<RpgUnit,int[]?> provider){
        rules=provider;domain.SetData(Owner,provider);
    }
    internal static void AttachExtras(Func<RpgUnit,int,bool,Rows,bool> provider){
        extra=provider;domain.SetData(Extras,provider);
    }
    internal static void Detach(){
        if(rules!=null && ReferenceEquals(domain.GetData(Owner),rules))domain.SetData(Owner,null);
        if(rules==null && extra!=null && ReferenceEquals(domain.GetData(Extras),extra))domain.SetData(Extras,null);
        extra=null;rules=null;Reset();
    }
    internal static void Reset(){visible=shown=false;retry=0;actor=IntPtr.Zero;rows.Clear();}
    static bool English(){
        try{return language?.GetValue(null) is true;}catch{return false;}
    }
    static string Reason(BattlePlayerProduction player,RpgUnit u,int minLevel){
        if(player.IsExecTransPerformance())return T("Идёт превращение","Transforming");
        if(u.GetNowHp()==0)return T("Герой выбыл","Knocked out");
        if(player.IsExecKnockbackAction())return T("Герой отброшен","Knocked back");
        if(minLevel>level)return T("Нужен уровень ","Requires level ")+minLevel;
        if(points<threshold)return T("Не хватает ","Need ")+(threshold-points)+T(" EXE"," more EXE");
        if(!u.IsUseTrans())return T("Игра запрещает HDD сейчас","HDD unavailable in this state");
        return "";
    }
    internal static void Tick(){
        if(rules==null && domain.GetData(Owner)!=null){if(visible)Reset();return;}
        if(!BattleMain.Exists || BattleMain.Instance is not {} battle || !battle.IsBattleStateMain() ||
           battle.MainPlayerProduction is not {} player || player.RpgUnit is not {} unit ||
           unit.chara_status_ is not {} s || unit.GetNowHp()==0 || player.IsExecTransPerformance() ||
           !Application.isFocused){if(visible)Reset();return;}
        if(actor!=unit.Pointer){
            Reset();actor=unit.Pointer;english=English();
        }
        var k=Keyboard.current;var g=Gamepad.current;
        bool kb=k?.f4Key.wasPressedThisFrame==true;
        // L3 + R3 belongs to SVS Fix's orbit camera, including in battle.
        bool chord=g!=null && !g.rightStickButton.isPressed && g.leftStickButton.isPressed &&
                   g.dpad.up.isPressed && (g.leftStickButton.wasPressedThisFrame || g.dpad.up.wasPressedThisFrame);
        if(!visible && !kb && !chord && Time.frameCount<retry)return;
        if(!visible || kb || chord || shown){
            var rule=rules?.Invoke(unit);
            rows.Clear();
            extra=domain.GetData(Extras) as Func<RpgUnit,int,bool,Rows,bool>;
            if(extra!=null)extra(unit,int.MinValue,english,rows);
            if(rule==null && rows.Count==0){visible=shown=false;retry=Time.frameCount+20;return;}
            visible=true;
            if(kb||chord){
                shown=!shown;padMode=chord;english=English();
                if(shown)selected=unit.IsTrans()?0:1;
                else return;
            }
            if(!shown)return;
            var hdd=unit.IsTrans();
            level=(int)s.GetLevel();maximum=(int)s.GetMaxExeDriveGauge();points=(int)s.GetNowExeDriveGauge();
            threshold=rule?[1]??s.GetExeDriveGaugeTransCost();fee=rule?[2]??0;
            bool special=rows.Exists(r=>r.current);
            string back=T("Сначала выйдите из доп. формы","Return from the extra form first");
            rows.Insert(0,(0,"HDD",special?back:hdd?"":Reason(player,unit,rule?[0]??1),hdd && !special));
            rows.Insert(0,(-1,T("Обычная форма","Normal form"),special?back:"",!hdd && !special));
            selected=Math.Clamp(selected,0,rows.Count-1);
            if(kb||chord)return;
            bool up=g?.dpad.up.wasPressedThisFrame==true,down=g?.dpad.down.wasPressedThisFrame==true;
            bool confirm=g?.rightStickButton.wasPressedThisFrame==true,cancel=g?.leftStickButton.wasPressedThisFrame==true;
            if(up||down||confirm||cancel)padMode=true;
            if(k?.upArrowKey.wasPressedThisFrame==true || k?.downArrowKey.wasPressedThisFrame==true ||
               k?.enterKey.wasPressedThisFrame==true || k?.backspaceKey.wasPressedThisFrame==true)padMode=false;
            if(cancel || k?.backspaceKey.wasPressedThisFrame==true){shown=false;return;}
            if(up || k?.upArrowKey.wasPressedThisFrame==true)selected=(selected+rows.Count-1)%rows.Count;
            if(down || k?.downArrowKey.wasPressedThisFrame==true)selected=(selected+1)%rows.Count;
            if(!confirm && k?.enterKey.wasPressedThisFrame!=true)return;
            var row=rows[selected];
            if(row.current || row.reason.Length>0)return;
            if(row.id==-1){
                if(!unit.SetTrans(false))return;
            }else if(row.id==0)player.TransStart(DefDatabase.TransLevel.Level_1);
            else if(extra==null || !extra(unit,row.id,english,rows))return;
            Debug.Log($"StudioForms menu {(padMode?"pad":"keyboard")} selected={row.id} hero={s.database_chara_?.IdNumber}");
            shown=false;
        }
    }

    static GUIStyle? style;
    static readonly Color bg=new(.062f,.071f,.17f,.96f),ink=new(.97f,.98f,1),
        muted=new(.75f,.8f,.96f),cyan=new(.37f,.94f,1),warning=new(1,.79f,.44f);
    internal static void Draw(){
        if(!visible || Event.current.type!=EventType.Repaint || !BattleMain.Exists)return;
        var old=GUI.color;int depth=GUI.depth;
        try{
            GUI.depth=-110;
            style??=new GUIStyle(GUI.skin.label);
            style.alignment=TextAnchor.MiddleLeft;
            float scale=Mathf.Clamp(Mathf.Min(Screen.width/1440f,Screen.height/900f),.65f,2.4f);
            float left=Screen.width-460*scale;
            int count=Math.Min(rows.Count,5);
            float height=shown?168+count*54:36;
            // Leave the entire circular radar and bottom action display clear.
            float top=shown?Mathf.Max(Screen.height*.326f,(Screen.height-height*scale)*.48f):Screen.height*.33f;
            Rect R(float x,float y,float w,float h)=>new(left+x*scale,top+y*scale,w*scale,h*scale);
            void Fill(float x,float y,float w,float h,Color color){
                GUI.color=color;GUI.DrawTexture(R(x,y,w,h),Texture2D.whiteTexture);
            }
            void Label(int x,int y,int size,string text,Color color){
                GUI.color=color;style.fontSize=Mathf.RoundToInt(size*scale);
                GUI.Label(R(x,y,420-x,size+9),text,style);
            }
            if(!shown){
                Fill(130,0,296,36,bg);Fill(130,0,3,36,cyan);
                Label(142,4,16,T("Формы    F4   /   L3 + вверх","Forms    F4   /   L3 + D-pad up"),ink);return;
            }
            Fill(0,0,426,height,bg);Fill(0,0,426,3,cyan);
            Label(18,13,22,T("Боевые формы","Battle forms"),ink);
            Label(322,14,17,"Lv. "+level,muted);
            Label(18,47,16,$"EXE    {points} / {maximum}",ink);
            Fill(20,78,386,5,new Color(.2f,.25f,.46f));
            float Ratio(int value)=>maximum<=0?0:Mathf.Clamp01((float)value/maximum);
            Fill(20,78,386*Ratio(points),5,cyan);Fill(19+386*Ratio(threshold),74,2,13,warning);
            Label(18,88,15,T("Порог ","Required ")+threshold+T("    Плата за вход ","    Entry cost ")+fee,muted);
            int first=Math.Clamp(selected-3,0,rows.Count-count);
            for(int i=0;i<count;i++){
                var row=rows[first+i];int y=120+54*i;
                if(selected==first+i){Fill(10,y,406,51,new Color(.27f,.25f,.63f));Fill(10,y,4,51,cyan);}
                Label(22,y+1,17,row.name,ink);
                Label(22,y+24,14,row.current?T("Активна","Active"):row.reason.Length>0?row.reason:T("Доступна","Available"),
                    row.current?cyan:row.reason.Length>0?warning:muted);
            }
            string legend=padMode?T("Крестовина    R3 выбрать    L3 назад","D-pad    R3 select    L3 back"):
                T("Вверх / вниз    Enter выбрать    Backspace назад","Up / down    Enter select    Backspace back");
            Label(17,(int)height-34,14,legend,ink);
            if(rows.Count>5)Label(364,(int)height-34,14,(selected+1)+"/"+rows.Count,muted);
        }finally{GUI.color=old;GUI.depth=depth;}
    }
}

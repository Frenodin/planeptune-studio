using System;
using System.Collections.Generic;
using UnityEngine;

namespace Planeptune.Characters;

public sealed partial class HeroSkins {
    static bool MenuExtras(RpgUnit unit,int selection,bool english,
                           List<(int id,string name,string reason,bool current)> rows){
        if(unit.GetCharaData() is not {} row || !nextForms.TryGetValue(row.IdNumber,out var models))return false;
        int actor=unit.GetInstanceID();
        int root=unit.IsTrans()?0:-1;
        if(root==0?!hddActors.Contains(actor):!baseActors.Contains(actor) && routes.ContainsKey(row.IdNumber))return false;
        routes.TryGetValue(row.IdNumber,out var graph);
        int Id(int i)=>graph?.Id(i)??(formsWithNext.Contains(row.IdNumber)?i+1:i+2);
        int current=nextActive.TryGetValue(actor,out int slot) && slot>=0 && slot<models.Count?Id(slot):root;
        string T(string ru,string en)=>english?en:ru;
        string Title(int id)=>id switch {
            -1=>T("Обычная форма","Normal form"),0=>"HDD",1=>"NEXT",
            _=>T("Форма ","Form ")+(id-1)
        };
        bool Ready(int id)=>!failed.Contains(models[graph?.Slot(id)??(id-(formsWithNext.Contains(row.IdNumber)?1:2))]) &&
            !(id==1 && charges.TryGetValue(actor,out var c) && c.Ready>Time.time);
        if(current>0){
            int back=graph?.Step(current,true,0,Ready)??root;
            if(selection==100)return ToggleNext(unit,true);
            if(selection==int.MinValue)rows.Add((100,T("Вернуться · ","Return · ")+Title(back),"",false));
        }
        for(int i=0;i<models.Count;i++){
            int id=Id(i);
            int from=graph?.Source(id)??0;
            string reason="";
            if(current!=id){
                if(failed.Contains(models[i]))reason=T("Ошибка модели","Model error");
                else if(graph==null?root!=0:from!=current)reason=T("Сначала нужна форма · ","Requires · ")+Title(from);
                else if(id==1 && charges.TryGetValue(actor,out var c) && c.Ready>Time.time)
                    reason=T("Восстановление · ","Recharging · ")+Mathf.CeilToInt(c.Ready-Time.time)+T(" с"," s");
            }
            if(selection==int.MinValue)rows.Add((id,Title(id),reason,id==current));
            else if(selection==id && current!=id && reason.Length==0){
                nextActive[actor]=i;return true;
            }
        }
        return false;
    }
    static readonly HashSet<uint> formsWithNext=new();
}

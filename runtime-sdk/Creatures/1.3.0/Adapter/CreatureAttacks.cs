using System;
using System.Collections.Generic;
using System.IO;
using Battle.BattleAI.AIBase.AiBattleBase;
using Battle.BattleAI.DataBase;
using AttackList = Il2CppSystem.Collections.Generic.List<Battle.BattleAI.AIBase.AiBattleBase.AttackElement>;

namespace Svs.Creatures;

internal static class CreatureAttacks
{
    private static IEnumerable<AttackList> Ranges(AIDataList data)
    {
        var attacks=data.AttackAction;
        yield return attacks.ShortRange;
        yield return attacks.MiddleRange;
        yield return attacks.LongRange;
        yield return attacks.CompulsoryAction;
        yield return attacks.SupportAction;
        var counters=data.ExceptionAction?.CountAttackList;
        for(int i=0;i<(counters?.Count??0);i++){
            var counter=counters![i];
            yield return counter.ShortRange;
            yield return counter.MiddleRange;
            yield return counter.LongRange;
            yield return counter.SupportAction;
        }
    }

    internal static void Apply(AIScriptableObject clone,AIScriptableObject source,int[] selected)
    {
        var allowed=new HashSet<int>(selected);
        var available=new HashSet<int>();
        for(int i=0;i<source.AIList.Count;i++){
            var original=new List<AttackList>(Ranges(source.AIList[i]));
            var copy=new List<AttackList>(Ranges(clone.AIList[i]));
            for(int j=0;j<original.Count;j++){
                var range=original[j];
                if(range==null || range.Count==0)continue;
                if(copy[j]==null || copy[j].Pointer==range.Pointer)throw new InvalidDataException("Shared attack range");
                FilterRange(copy[j],range,allowed,selected,available);
            }
        }
        if(!allowed.IsSubsetOf(available))throw new InvalidDataException("Selected attack missing from source AI");
    }

    private static void FilterRange(AttackList target,AttackList original,HashSet<int> allowed,int[] selected,HashSet<int> available)
    {
        var retained=new List<(AttackElement Element,int Weight)>();
        bool changed=false;
        for(int i=0;i<original.Count;i++){
            var entry=original[i];
            var combo=entry.ActionName;
            var keep=new List<DefDatabase.ActionNameType>();
            for(int j=0;j<combo.Count;j++){
                int id=(int)combo[j];
                available.Add(id);
                if(allowed.Contains(id))keep.Add(combo[j]);
            }
            if(keep.Count==combo.Count && keep.Count>0){
                // This copy already owns the original combo and its native target changes.
                if(target[i].Pointer==entry.Pointer)throw new InvalidDataException("Shared attack combo");
                retained.Add((target[i],entry.Probability));
            }else{
                changed=true;
                if(keep.Count>0)retained.Add((Combo(keep),entry.Probability));
            }
        }
        if(!changed)return;
        // Some distances use only a dash or a different attack in stock AI. Keep the
        // distance branch usable when the user has selected a different action.
        if(retained.Count==0){
            foreach(int id in selected)retained.Add((Combo(new[]{(DefDatabase.ActionNameType)id}),1));
        }
        long total=0;
        foreach(var entry in retained)total+=Math.Max(0,entry.Weight);
        bool equal=total==0;
        if(equal)total=retained.Count;
        long accumulated=0;
        int previous=0;
        target.Clear();
        foreach(var entry in retained){
            accumulated+=equal?1:Math.Max(0,entry.Weight);
            int upto=(int)(accumulated*100/total);
            entry.Element.probability_=upto-previous;
            previous=upto;
            target.Add(entry.Element);
        }
    }

    private static AttackElement Combo(IReadOnlyList<DefDatabase.ActionNameType> names)
    {
        var entry=new AttackElement(names[0],100);
        for(int i=1;i<names.Count;i++)entry.action_name_.Add(names[i]);
        return entry;
    }
}

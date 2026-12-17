"""Per-hero combat settings for build 11797782."""
from editor_text import tr
from hero_progression import native,require
from catalog_names import LOCALIZED,ORIGINAL

def attacks(a):
    ru={v["id_"]:v["jpText_"].strip() for v in a.rows(LOCALIZED[:-6])[1]}
    en={v["id_"]:v["enText_"].strip() for v in a.rows(ORIGINAL[:-6])[1]}
    levels={r["id_"]:r["key_level_"] for r in a.rows("DbUnlock")[1]}
    for owner in range(1,9):
        for k,(v,u) in native(a,owner).items():
            if v["skill_type_"] in range(3):
                key=v["name_id_"]
                yield dict(owner=owner,id=k,kind=v["skill_type_"],cost=v["cost_"],level=levels[u],
                           start=bool(v["flag_"]["flags_"][0]&1),name=tr(ru.get(key),en.get(key)) or v["extend"]["UniqueName_"])

def resolve(a,hero,c):
    require(isinstance(c,dict) and set(c)=={"correction","lines"},"Combo")
    values=c["correction"]
    require(isinstance(values,list) and len(values)==3 and all(type(x)==int and 1<=x<=500 for x in values),"1–500%")
    lines=c["lines"]
    require(isinstance(lines,list) and len(lines)==2,"Combo × 2")
    choices=native(a,hero["prototype"])
    seen=set()
    ids=[]
    for line in lines:
        require(isinstance(line,list) and 1<=len(line)<=4,"Combo · 1–4")
        for i,k in enumerate(line):
            require(type(k)==int and k in choices and k not in seen,tr("Чужая или повторная атака","Foreign or duplicate attack"))
            v,u=choices[k]
            require(u in hero["prototypeUnlocks"] and v["skill_type_"] in range(3) and
                    bool(v["flag_"]["flags_"][0]&1)==(i==0),"Combo #"+str(k))
            ids.append(hero["firstUnlock"]+u)
            seen.add(k)
        ids.extend([0]*(4-len(line)))
    return dict(c,unlocks=ids)

def tactics(a,p):
    require(isinstance(p,dict) and set(p)=={"id","search","heal","skill"} and
            all(type(x)==int for x in p.values()),"DbTactics")
    require(any(r["id_"]==p["id"] and r["type_"] in range(4) for r in a.rows("DbTactics")[1]),"DbTactics ID")
    require(1<=p["search"]<=3600 and 0<=p["heal"]<=100 and 0<=p["skill"]<=100,
            tr("Поиск 1–3600, лечение и навыки 0–100%","Search 1–3600, heal and skills 0–100%"))
    return p

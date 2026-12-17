"""Resolve Switch preview attachments by DbCharaPlayer -> DbItem -> DbAttach."""
from game_maker import check
from svs_switch import AA,DB,GEAR_DIGESTS


# DbAttach also describes optional parts absent from these releases.
OPTIONAL={(18,"a3411"),(18,"a3412"),(18,"a3611"),(18,"a3612"),(19,"a1205"),(19,"a1206")}


def tables(source):
    if hasattr(source,"preview_tables"):return source.preview_tables
    if source.game==18:
        env=source.open(DB)
        def rows(name):
            obj,=[o for k,o in env.container.items() if k.endswith("/"+name+".asset")]
            return obj.deref().read_typetree()["datas_"]
    else:
        def rows(name):return source.data(AA+"database_"+name.lower()+"__qual_high_assets_all.bundle",name)[1]
    source.preview_tables=[{r["id_"]:r for r in rows(name)} for name in ("DbCharaPlayer","DbItem","DbAttach")]
    return source.preview_tables


def socket(n,loc):
    mounts=["LOC_WR01","LOC_WL01"] if n==18 else ["LOC_WR01","LOC_WR02","LOC_WL01","LOC_WL02"]
    i=loc-10
    check(0<=i<len(mounts)+30,"unknown attachment point")
    if i<len(mounts):return mounts[i]
    i-=len(mounts)
    return f"LOC_A{i+1:02}" if i<15 else f"LOC_T{i-14:02}"


def outfit(source,pid,slot):
    players,items,attachments=tables(source)
    row=players[int(pid)]
    n=source.game
    result={}
    def add(kind,code,color,item):
        if not code:return
        entry=attachments[code]
        parts=[]
        for p in entry["parts_"]:
            if not p["model_"]:continue
            base=("a" if entry["category_"] else "w")+f'{p["model_"]:04}'
            path=AA+"attach_"+base+("_assets_all.bundle" if n==18 else "__qual_high_assets_all.bundle")
            if path not in source.files:
                if getattr(source,"loose",False) or (n,base) in OPTIONAL:continue
                raise ValueError("Missing "+path)
            if n==18:check(path in GEAR_DIGESTS,"unknown attachment bundle")
            parts.append(dict(mesh=path,prefab=base.upper()+f"_{color:03}",socket=socket(n,p["locate_"])))
        if parts:
            result[kind]=dict(id=item,name=" + ".join(p["prefab"] for p in parts),parts=parts)
    if slot=="normal" or n==18:
        weapon=row["equip_weapon_"]
        custom=items[weapon]["custom_"]
        i=0 if slot=="normal" else 2
        add("weapon",custom[i+1],custom[i+2],weapon)
    if slot=="normal":
        costume=row["equip_costume_"]
        custom=items[costume]["custom_"]
        add("accessory",custom[3],custom[4],costume)
    elif n==18:
        add("processor",row["trans_parts_attach_"],1,row["trans_parts_attach_"])
    else:
        for part in ("weapon","head","arm","leg","waist","back"):
            item=row["equip_processor_"+part+"_"]
            if not item:continue
            custom=items[item]["custom_"]
            add(part if part=="weapon" else "processor_"+part,custom[1],custom[2],item)
    return result


# Additional shared bundles referenced by the serialized external file IDs
# of the Unlimited attachments. Follow chains (a1002 -> a1001 -> a1061).
SHARED={
    "a1001":"a1061", "a1002":"a1001", "a1004":"a1003", "a1006":"a1005",
    "a1008":"a1007", "a1102":"a1101", "a1104":"a1103", "a1108":"a1107",
    "a1110":"a1109", "a1200":"a1260", "a1201":"a1241", "a1202":"a1201",
    "a1203":"a1223", "a1204":"a1203", "a1208":"a1207", "a1210":"a1209",
    "a1302":"a1301", "a1304":"a1303", "a1307":"a1267", "a1308":"a1307",
    "a1310":"a1309", "a2002":"a2001", "a2004":"a2003", "a2008":"a2007",
    "a2010":"a2009", "a2102":"a2101", "a2104":"a2103", "a2108":"a2107",
    "a2110":"a2109", "a2202":"a2201", "a2204":"a2203", "a2206":"a2205",
    "a2208":"a2207", "a2210":"a2209", "a2211":"a2209", "a2212":"a2209",
    "a2301":"a2341", "a2302":"a2301", "a2303":"a2343", "a2304":"a2303",
    "a2305":"a2325", "a2306":"a2305", "a2308":"a2307", "a2402":"a2401",
    "a2404":"a2403", "a2406":"a2405", "a2408":"a2407", "a2410":"a2409",
    "a2502":"a2501", "a2504":"a2503", "a2506":"a2505", "a2508":"a2507",
    "a2602":"a2601", "a2603":"a2600", "a2604":"a2603", "a2605":"a2600",
    "a2606":"a2605", "a2608":"a2607", "w0451":"w0401", "w0601":"w0604",
    "w0701":"w1101", "w0751":"w1101", "w0951":"w0901", "w2101":"w2103",
    "w2301":"w2101",
}


def prefab(source,part):
    path=part["mesh"]
    if source.game==18:
        env=source.open(path)
    else:
        from unlimited_switch import UnityPy
        keys=[path]
        code=path.split("attach_")[1].split("__")[0]
        while code:
            dep=AA+"attach_"+code+"_deps__qual_high_assets_all.bundle"
            if dep not in source.files:break
            check(dep not in keys,"cyclic attachment dependencies")
            keys.append(dep)
            code=SHARED.get(code)
        for key in keys:source.record(key)
        env=UnityPy.load(*(str(source.files[k]) for k in keys))
    obj,=[v for _,v in env.container.items() if v.type.name=="GameObject" and v.read().m_Name==part["prefab"]]
    return obj

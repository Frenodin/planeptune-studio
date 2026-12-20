"""Read the exact indexed legacy draw, its source maps and optional animation."""
import re


def check(ok,what):
    if not ok:raise ValueError("Legacy model · "+what)


def _records(source):
    index=getattr(source,"_legacy_records",None)
    if index is None:
        index={}
        for i,k,a,n,x,y in source.index():
            check(i not in index,"duplicate index")
            index[i]=(a,k,n,x)
        source._legacy_records=index
    return index


def _identity(source,archive,name,index):
    if source.game==14:
        actual,ordinal=name.rsplit("#",1)
        arc,=(k for k,p in source.archives.items() if p.name==archive)
        row=source.table(arc)[actual]
        check(row[:2]==(int(ordinal),index) and 0<row[-1]<=96<<20,"PSSG identity")
    else:
        entry=_records(source).get(index)
        check(entry is not None and entry[:2]==(archive,name),"archive / entry ID")


def node_files(source):
    """Recognise TMDs by actual signature, including UI and effect CAT records."""
    from donor_cat_model import candidate
    check(source.game in (8,9,10),"CAT game")
    entries={}
    for i,(arc,key,size,offset) in _records(source).items():
        if not arc.lower().endswith(".cat") or size<160:continue
        stem=key.partition("#")[0]
        if source.game in (8,9):
            if not stem.endswith(("/data",".tmd0")) and not candidate(source.game,key):continue
        elif not (stem.endswith(".cat/0") and arc.startswith("FxED/") or
                  stem.endswith("_mdl.cat/1") and arc.startswith("ui/")):continue
        entries.setdefault(arc,[]).append((i,int(offset)))
    result=set()
    if source.game==10:from donor_ninja_fx import nested
    for arc,rows in entries.items():
        with source.path(arc).open("rb") as stream:
            for i,offset in rows:
                stream.seek(offset)
                head=stream.read(12)
                if head[:4]==b"tmd0" or (source.game in (8,9) and head[:4]==b"BR3M") or (source.game==10 and nested(_records(source)[i][1])
                    and head[:8]==b"\1\0\0\0\1\0\0\0"):result.add((arc,i))
    return result


def link(game,archive,name,index,slot,role="colour",original=None):
    return dict(game=game,archive=archive,path=f"{name}@texture/{slot}.dds",
                index=index,role=role,original=original)


def _module(game):
    if game in (8,9,10):import donor_legacy_tmd as parser
    elif game==11:import donor_legacy_noire as parser
    elif game==14:import donor_legacy_pssg as parser
    else:raise ValueError("Legacy model game")
    return parser


def image(source,archive,name,index,level=0,info=None):
    file,marker,slot=name.rpartition("@texture/")
    check(marker and re.fullmatch(r"[0-9]{1,5}\.dds",slot) and 0<=level<16,"image reference")
    _identity(source,archive,file,index)
    if source.game in (8,9):
        import donor_cat_model as cat
        if cat.candidate(source.game,file):return cat.image(source,archive,file,index,int(slot[:-4]),level,info)
    if source.game==10:
        from donor_ninja_fx import nested,bank
        if nested(file):return bank(source,archive).images.read(int(slot[:-4]),level,info)
    return _module(source.game).image(source,archive,file,index,int(slot[:-4]),level,info)


def _scene(source,archive,name,index,render):
    if source.game==10:
        from donor_ninja_fx import nested,bank
        matched=nested(name)
        if matched:
            base=name.partition("@model/")[0]
            _identity(source,archive,base,index)
            ordinal=int(matched[1]) if matched[1] else None
            return bank(source,archive).model(base,index,render,ordinal)
    _identity(source,archive,name,index)
    if source.game in (8,9):
        import donor_cat_model as cat
        if cat.candidate(source.game,name):return cat.scene(source,archive,name,index,render)
    return _module(source.game).scene(source,archive,name,index,render)


def slots(source,archive,name,index):
    return _scene(source,archive,name,index,False)


def model(source,archive,name,index):
    return _scene(source,archive,name,index,True)


def data_rows(source,archive,name,index):
    check(source.game in (11,14),"data source")
    _identity(source,archive,name,index)
    if source.game==14:from donor_legacy_pssg import data_rows
    else:from donor_legacy_anm import data_rows
    return data_rows(source,archive,name,index)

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
    check(source.game in (8,9,10),"CAT game")
    entries={}
    for i,(arc,key,size,offset) in _records(source).items():
        if not arc.lower().endswith(".cat") or size<160:continue
        stem=key.partition("#")[0]
        if source.game in (8,9):
            if not stem.endswith(("/data",".tmd0")):continue
        elif not (stem.endswith(".cat/0") and arc.startswith("FxED/") or
                  stem.endswith("_mdl.cat/1") and arc.startswith("ui/")):continue
        entries.setdefault(arc,[]).append((i,int(offset)))
    result=set()
    for arc,rows in entries.items():
        with source.path(arc).open("rb") as stream:
            for i,offset in rows:
                stream.seek(offset)
                if stream.read(4)==b"tmd0":result.add((arc,i))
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
    return _module(source.game).image(source,archive,file,index,int(slot[:-4]),level,info)


def slots(source,archive,name,index):
    _identity(source,archive,name,index)
    return _module(source.game).scene(source,archive,name,index,False)


def model(source,archive,name,index):
    _identity(source,archive,name,index)
    return _module(source.game).scene(source,archive,name,index,True)


def data_rows(source,archive,name,index):
    check(source.game in (11,14),"data source")
    _identity(source,archive,name,index)
    if source.game==14:from donor_legacy_pssg import data_rows
    else:from donor_legacy_anm import data_rows
    return data_rows(source,archive,name,index)

"""Version 1 cooked UE4 AssetRegistry, with direct PAK links and indexed dependencies."""
from collections import Counter
from dataclasses import dataclass
import json
import re
from struct import unpack_from

from donor_gbin import require
from donor_structured import fields,record
from donor_ue_core import leaf,path_for,reference
from donor_ue_data import _payload,_string
from editor_text import tr
from four_go import ARCHIVE,TITLE

PATH = TITLE+"/AssetRegistry.bin"
_GUID = bytes.fromhex("e79e7f713a49b0e93291b3880781381b")
_PLUGINS = {"/Paper2D/":"Engine/Plugins/2D/Paper2D/Content/",
            "/CriWare/":"Engine/Plugins/Runtime/CriWare/Content/"}


def _reference(source,obj):
    for prefix,mount in _PLUGINS.items():
        if obj.startswith(prefix):
            key = mount+obj[len(prefix):].split(".",1)[0]+".uasset"
            return key if key in source.rows else None
    if obj.startswith(("/Game/","/Engine/")):
        return reference(source,obj)
    return None


@dataclass(slots=True)
class Asset:
    pos: int
    end: int
    obj: str
    kind: str
    label: str
    tags: list
    chunks: tuple
    flags: int
    link: str | None
    address: str
    dependencies: tuple = ()


def _array(raw,p,n):
    require(0<=n<=65536 and p+4*n<=len(raw),"AssetRegistry array")
    return unpack_from("<"+str(n)+"i",raw,p),p+4*n


def _asset(source,raw,p,index,ordinal):
    start = p
    values = []
    for _ in range(6):
        value,p = _string(raw,p,len(raw))
        values.append(value)
    obj,folder,kind,group,path,label = values
    require(path.startswith("/") and folder==path.rsplit("/",1)[0] and group=="None" and
            label and obj==path+"."+label and re.fullmatch(r"\w+",kind) and p+4<=len(raw),
            "AssetRegistry identity")
    n, = unpack_from("<i",raw,p)
    p += 4
    require(0<=n<=4096,"AssetRegistry tag count")
    tags = []
    for _ in range(n):
        pos = p
        key,p = _string(raw,p,len(raw))
        value,p = _string(raw,p,len(raw))
        require(key,"AssetRegistry tag")
        tags.append((pos,key,value))
    require(p+4<=len(raw),"AssetRegistry chunks")
    chunks,p = _array(raw,p+4,unpack_from("<i",raw,p)[0])
    require(p+4<=len(raw),"AssetRegistry flags")
    flags, = unpack_from("<I",raw,p)
    address = f"ue4/{index}/registry/{ordinal}/{leaf(label)}.asset"
    return Asset(start,p+4,obj,kind,label,tags,chunks,flags,_reference(source,obj),address)


class Registry:
    def __init__(self,source,raw,index):
        require(raw[:16]==_GUID and len(raw)>=24,"AssetRegistry header")
        version,n = unpack_from("<II",raw,16)
        require(version==1 and 0<n<50000,"AssetRegistry version")
        assets = []
        p = 24
        for i in range(n):
            asset = _asset(source,raw,p,index,i)
            assets.append(asset)
            p = asset.end
        require(len({o.obj for o in assets})==n,"AssetRegistry duplicate")
        self.dependency_start = p
        totals = Counter()
        for asset in assets:
            require(p+12<=len(raw),"AssetRegistry dependencies")
            amounts = unpack_from("<3i",raw,p)
            p += 12
            groups = []
            for key,amount in zip(("Hard","Soft","Referencer"),amounts):
                values,q = _array(raw,p,amount)
                require(all(0<=value<n for value in values),"AssetRegistry dependency index")
                totals[key] += len(values)
                groups.append((key,p,values))
                p = q
            asset.dependencies = tuple(groups)
        require(p==len(raw),"AssetRegistry extent")
        # Forward and reverse lists are stored independently. Never create an edge
        # on behalf of an absent reciprocal reference.
        direct = {(i,j) for i,a in enumerate(assets) for _,_,refs in a.dependencies[:2] for j in refs}
        reverse = {(j,i) for i,a in enumerate(assets) for j in a.dependencies[2][2]}
        self.unpaired = direct^reverse
        self.assets = assets
        self.index = index
        self.source = source
        self.version = version
        self.totals = totals
        self.classes = Counter("Registry_"+a.kind for a in assets)

    def summary(self):
        counts = dict(version=self.version,assets=len(self.assets),classes=self.classes,
                      dependencies=self.totals,missingReciprocal=len(self.unpaired),
                      links=sum(bool(a.link) for a in self.assets))
        yield record("AssetRegistry","Registry",0,"AssetRegistry",fields(counts))
        for i,a in enumerate(self.assets):
            counts = {key:len(refs) for key,_,refs in a.dependencies}
            info = dict(objectPath=a.obj,tags=len(a.tags),**counts)
            yield record(i,a.kind,a.pos,a.label,fields(info),a.address)

    def lookup(self,name):
        match = re.fullmatch(r"ue4/(\d+)/registry/(\d+)/[^/]+\.asset",name)
        require(match and int(match[1])==self.index,"AssetRegistry selection")
        number = int(match[2])
        require(number<len(self.assets) and self.assets[number].address==name,"AssetRegistry row")
        return number,self.assets[number]

    def rows(self,name):
        number,asset = self.lookup(name)
        path = asset.obj.rsplit(".",1)[0]
        details = dict(objectPath=asset.obj,packagePath=path.rsplit("/",1)[0],
                       assetClass=asset.kind,group="None",packageName=path,
                       assetName=asset.label,chunks=asset.chunks,packageFlags=asset.flags)
        yield record(number,asset.kind,asset.pos,asset.label,fields(details),asset.link)
        for pos,key,value in asset.tags:
            if key=="FiBData":
                from donor_ue_search import search_rows
                yield from search_rows(value,pos)
                continue
            link = _reference(self.source,value.split("'")[1] if value.count("'")==2 else value)
            text = key+"   ·   "+value if 0<len(value)<96 and "\n" not in value else key
            yield record(key,"RegistryTag",pos,text,fields(value),link)
        for key,pos,refs in asset.dependencies:
            for j,ident in enumerate(refs):
                other = self.assets[ident]
                edge = (ident,number) if key=="Referencer" else (number,ident)
                info = other.obj
                if edge in self.unpaired:
                    info += "\n"+tr("Нет обратной записи в исходном каталоге",
                                   "No reciprocal entry in the source registry")
                yield record(ident,key,pos+4*j,other.label,info,other.address)

    def entries(self,category=None):
        for a in self.assets:
            if category is None or category=="Registry_"+a.kind:
                yield self.index,a.address,ARCHIVE,a.end-a.pos,a.pos,0

    def serve(self,commands,output):
        for kind,n in sorted(self.classes.items()):
            print("#TYPE",kind,n,sep="\t",file=output)
        print("#END",file=output,flush=True)
        for command in commands:
            try:
                if isinstance(command,bytes):
                    command = command.decode("utf8")
                query = command.rstrip("\r\n")
                require(0<len(query)<=4096,"AssetRegistry request size")
                if query.startswith("#"):
                    op,_,name = query.partition("\t")
                    require(op in ("#DATA","#LOCATE"),"AssetRegistry request")
                    value = "Registry_"+self.lookup(name)[1].kind if op=="#LOCATE" else list(self.rows(name))
                    print(json.dumps(value,ensure_ascii=False,separators=(",",":"),allow_nan=False),file=output)
                else:
                    require(query in self.classes,"AssetRegistry class")
                    for row in self.entries(query):
                        print(*row,sep="\t",file=output)
            except Exception as error:
                print("#ERROR",leaf(str(error) or type(error).__name__),sep="\t",file=output)
            print("#END",file=output,flush=True)


def selected(source,archive,name,index):
    require(archive==ARCHIVE and path_for(source,index)==PATH and
            (name==f"{PATH}#{index}" or name.startswith(f"ue4/{index}/registry/")),
            "AssetRegistry identity")
    if not hasattr(source,"_ue_registry"):
        raw = _payload(source,archive,f"{PATH}#{index}",index)
        source._ue_registry = Registry(source,raw,index)
    item = source._ue_registry
    if name.startswith("ue4/"):
        item.lookup(name)
    return item

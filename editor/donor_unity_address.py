"""Read Addressables JSON tables, preserving aliases, provider types and dependency buckets."""
from collections import defaultdict
import base64
import json
from pathlib import PurePosixPath
from struct import iter_unpack,unpack_from

from donor_gbin import require
from donor_structured import fields,record


_ARRAYS = ("Key","Bucket","Entry","Extra")


def _block(data,offset,n):
    require(0<=offset<=len(data)-n and n>=0,"Addressables bounds")
    return memoryview(data)[offset:offset+n]


def _key(data,offset,end):
    require(0<=offset<=end-5 and end<=len(data),"Addressables key extent")
    kind = data[offset]
    n, = unpack_from("<i",data,offset+1)
    if kind==4:
        require(offset+5==end,"Addressables integer extent")
        return n
    require(kind in (0,1) and offset+5+n==end and n>=0,"Addressables string extent")
    return data[offset+5:end].decode("ascii" if kind==0 else "utf-16-le")


def _extra(data,offset,end):
    require(0<=offset<=end-7 and end<=len(data) and data[offset]==7,"Addressables options")
    p = offset+1
    names = []
    for _ in range(2):
        require(p<end and p+1+data[p]<=end,"Addressables provider name")
        names.append(data[p+1:p+1+data[p]].decode("utf8"))
        p += 1+data[p]
    require(p+4<=end,"Addressables request")
    length, = unpack_from("<i",data,p)
    require(p+4+length==end and length>0 and length%2==0,"Addressables request length")
    return dict(assembly=names[0],type=names[1],data=json.loads(data[p+4:end].decode("utf-16-le")))


class Locations:
    def __init__(self,doc):
        self.names = doc["m_InternalIds"]
        self.providers = doc["m_ProviderIds"]
        self.types = doc["m_resourceTypes"]
        require(0<len(self.names)<=1000000,"Addressables names")
        keys,buckets,entries,extra = (base64.b64decode(doc[f"m_{n}DataString"],validate=True)
                                      for n in _ARRAYS)
        require(len(keys)>=4 and len(buckets)>=4 and len(entries)>=4,"Addressables tables")
        count, = unpack_from("<i",buckets)
        amount, = unpack_from("<i",entries)
        require(unpack_from("<i",keys)==(count,) and 0<count<=1000000 and
                0<amount<=1000000 and len(entries)==4+28*amount,"Addressables entry count")
        self.rows = list(iter_unpack("<7i",memoryview(entries)[4:]))
        self.references = defaultdict(list)
        self.members = []
        self.aliases = defaultdict(list)
        self.keys = []
        self.key_offsets = []
        p = 4
        for i in range(count):
            off,n = unpack_from("<ii",_block(buckets,p,8))
            p += 8
            require(0<=n<=amount and off>=4,"Addressables bucket")
            values = [value for value, in iter_unpack("<i",_block(buckets,p,n*4))]
            p += n*4
            self.key_offsets.append(off)
            for k in values:
                require(0<=k<amount,"Addressables bucket row")
                self.aliases[k].append(i)
            self.members.append(values)
        require(p==len(buckets) and self.key_offsets[0]==4,"Addressables bucket size")
        ends = self.key_offsets[1:]+[len(keys)]
        self.keys = [_key(keys,start,end) for start,end in zip(self.key_offsets,ends)]
        offsets = sorted({row[4] for row in self.rows if row[4]>=0})
        require((offsets and offsets[0]==0) or not extra,"Addressables options region")
        self.options = {p:_extra(extra,p,end) for p,end in zip(offsets,offsets[1:]+[len(extra)])}
        for i,(ident,provider,dep,_,option,primary,kind) in enumerate(self.rows):
            require(0<=ident<len(self.names) and 0<=provider<len(self.providers) and
                    -1<=dep<count and 0<=primary<count and primary in self.aliases[i]
                    and -1<=option and 0<=kind<len(self.types), "Addressables reference")
            self.references[ident].append(i)
        require(len(self.references)==len(self.names), "Addressables location count")

    def details(self,i):
        ident,provider,dep,digest,option,primary,kind = self.rows[i]
        out = dict(internalId=ident,provider=provider,resourceType=kind,primaryKey=primary,
                   aliases=self.aliases[i],dependencyKey=dep,dependencyHash=digest)
        if dep>=0:
            out["dependencies"] = self.members[dep]
        if option>=0:
            out["extraOffset"] = option
            out["options"] = self.options[option]
        return out

    def full(self,i):
        out = self.details(i)
        out["key"] = self.keys[out["primaryKey"]]
        out["address"] = self.names[out["internalId"]]
        out["aliasNames"] = [self.keys[k] for k in out["aliases"]]
        out["providerName"] = self.providers[out["provider"]]
        out["resource"] = self.types[out["resourceType"]]
        return out


def pc_catalog(source):
    if not hasattr(source,"_unity_locations"):
        import hashlib
        path = source.path(source.aa/"catalog.json")
        require(path.stat().st_size<=128<<20,"Addressables catalog size")
        data = path.read_bytes()
        require(hashlib.sha256(data).hexdigest()==source.digest,"Addressables catalog changed")
        locations = Locations(json.loads(data))
        require([name.replace("\\","/") for name in locations.names]==source.internal,
                "Addressables catalog identity")
        source._unity_locations = locations
    return source._unity_locations


def catalog_rows(source,raw):
    """Expose the decoded binary directories and references from the Switch catalogue."""
    doc = json.loads(raw)
    loc = Locations(doc)
    skip = {f"m_{n}DataString" for n in _ARRAYS}|{"m_InternalIds","m_resourceTypes"}
    yield record(0,"Addressables",0,doc.get("m_LocatorId") or "Addressables",
                 fields({k:v for k,v in doc.items() if k not in skip}))
    for i,typ in enumerate(loc.types):
        yield record(i,"ResourceType",0,typ["m_ClassName"] or f"#{i}",fields(typ))
    bundles = defaultdict(list)
    for i,path in enumerate(source.files):
        if path.endswith(".bundle"):
            bundles[PurePosixPath(path).name].append(path+"#"+str(i))
    links = {}
    for i in range(0,len(loc.keys),64):
        lines = [f"#{j}   {loc.keys[j]}   {loc.members[j]}" for j in range(i,min(i+64,len(loc.keys)))]
        yield record(i,"AddressableKey",loc.key_offsets[i],f"Keys   [{i} … {i+len(lines)-1}]","\n".join(lines))
    for i,(ident,provider,dep,_,_,_,kind) in enumerate(loc.rows):
        name = loc.names[ident]
        if provider==0:
            matches = bundles.get(PurePosixPath(name.replace("\\","/")).name,[])
            if len(matches)==1:
                links[i] = matches[0]
    for i,(ident,provider,dep,_,_,primary,kind) in enumerate(loc.rows):
        name = loc.names[ident]
        label = loc.types[kind]["m_ClassName"].rsplit(".",1)[-1]
        link = links.get(i)
        if dep>=0 and loc.members[dep]:
            link = links.get(loc.members[dep][0])
        title = str(loc.keys[primary]) or name
        yield record(i,label or "Addressable",4+28*i,title,name+"\n"+fields(loc.details(i)),link)

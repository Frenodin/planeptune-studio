"""Read the ICU 53 locale resources in 4GO, including pooled keys and 16-bit tables."""
from pathlib import PurePosixPath
from struct import unpack_from

from donor_gbin import require
from donor_structured import fields,record
from editor_text import tr


def header(data):
    require(len(data)>=24 and data[2:4]==b"\xda\x27","ICU data header")
    size,_,info,_ = unpack_from("<4H",data)
    require(20<=info<=size-4 and size<len(data) and data[8:12]==b"\0\0\2\0",
            "ICU character format")
    return size,data[12:16].decode("ascii")


def _version(data):
    return ".".join(str(x) for x in data)


class Bundle:
    def __init__(self,data):
        self.base,kind = header(data)
        require(kind=="ResB" and data[16]==2 and len(data)>=self.base+32,"ICU resource version")
        self.raw = data[self.base:]
        raw = self.raw
        self.root,n = unpack_from("<II",raw)
        require(n in (7,8) and len(raw)>=4+4*n,"ICU indexes")
        self.idx = unpack_from("<"+str(n)+"I",raw,4)
        self.attributes = self.idx[5]
        self.keys = 4+4*n
        self.units = 4*self.idx[1]
        self.values = 4*self.idx[6]
        self.top = 4*self.idx[2]
        require(self.keys<=self.units<=self.values<=self.top==4*self.idx[3]<=len(raw)
                and len(raw)-self.top<16 and raw[self.top:]==b"\xaa"*(len(raw)-self.top)
                and self.attributes<=7 and not (self.attributes&6 and n!=8), "ICU resource sizes")
        self.local_limit = self.units if self.units>self.keys else 0
        self.pool = None
        self.count = 0

    def attach(self,pool):
        require((self.attributes&4) and (pool.attributes&2) and self.idx[7]==pool.idx[7],
                "ICU pool checksum")
        self.pool = pool

    def key(self,value,wide):
        if (wide and value<0) or (not wide and value>=self.local_limit):
            require(self.pool is not None,"ICU pool reference")
            off = ~value if wide else value-self.local_limit
            return self.pool._key(self.pool.keys+off)
        return self._key(value)

    def _key(self,p):
        require(self.keys<=p<self.units,"ICU key position")
        end = self.raw.find(b"\0",p,self.units)
        require(p<end<=p+4096,"ICU key terminator")
        return self.raw[p:end].decode("ascii")

    def pool_rows(self):
        p = self.keys
        while p<self.units:
            if self.raw[p]==0xaa:
                require(self.units-p<4 and self.raw[p:self.units]==b"\xaa"*(self.units-p),"ICU pool padding")
                break
            name = self._key(p)
            yield record(p-self.keys,"ResourceKey",self.base+p,name,f"#{p-self.keys}")
            p += len(name)+1

    def _v2(self,i):
        p = self.units+2*i
        require(p+2<=self.values,"ICU 16-bit string offset")
        first, = unpack_from("<H",self.raw,p)
        if not 0xdc00<=first<=0xdfff:
            q = p
            while q+2<=self.values and self.raw[q:q+2]!=b"\0\0":
                q += 2
            require(q+2<=self.values,"ICU string terminator")
            text = self.raw[p:q]
        else:
            start = p+2
            if first<0xdfef:
                length = first&1023
            elif first<0xdfff:
                require(start+2<=self.values,"ICU medium string")
                length = ((first-0xdfef)<<16)+unpack_from("<H",self.raw,start)[0]
                start += 2
            else:
                require(start+4<=self.values,"ICU long string")
                high,low = unpack_from("<HH",self.raw,start)
                length = high*65536+low
                start += 4
            require(start+2*length<=self.values,"ICU string size")
            text = self.raw[start:start+2*length]
        return text.decode("utf-16-le","backslashreplace"),p

    def _array(self,tag,off):
        table = tag in (2,4,5)
        short = tag in (5,9)
        p = self.units+2*off if short else 4*off
        bound = self.values if short else self.top
        require((self.units if short else self.values)<=p<bound,"ICU array position")
        start = p
        nsize = 2 if tag in (2,5,9) else 4
        require(p+nsize<=bound,"ICU array header")
        n, = unpack_from("<H" if nsize==2 else "<I",self.raw,p)
        p += nsize
        stride = 2 if short else 4
        require(n<=50000 and (not table or n<=self.idx[4]) and
                p+n*(stride+(nsize if table else 0))<=bound,"ICU array size")
        if table:
            indexes = unpack_from("<"+str(n)+("i" if tag==4 else "H"),self.raw,p)
            keys = [self.key(v,tag==4) for v in indexes]
            require(len(set(keys))==len(keys),"ICU duplicate key")
            p += n*nsize
            if tag==2:
                p = (p+3)&~3
        else:
            keys = [str(i) for i in range(n)]
        require(p+n*stride<=bound,"ICU item extent")
        values = unpack_from("<"+str(n)+("H" if short else "I"),self.raw,p)
        if short:
            values = [0x60000000|v for v in values]
        return start,table,list(zip(keys,values))

    def items(self,item,parts=(),parents=()):
        """Traverse every path, including references to shared string values."""
        self.count += 1
        require(self.count<=200000 and item not in parents and len(parents)<64,"ICU resource nesting")
        tag,off = item>>28,item&0x0fffffff
        if tag in (2,4,5,8,9):
            if off:
                p,table,children = self._array(tag,off)
            else:
                p,table,children = 0,tag in (2,4,5),[]
            yield parts,"Table" if table else "Array",p,len(children)
            for key,child in children:
                yield from self.items(child,parts+(key,),parents+(item,))
            return
        if tag==6:
            value,p = self._v2(off)
            yield parts,"String",p,value
            return
        if tag==7:
            value = off-(1<<28) if off&(1<<27) else off
            yield parts,"Int",0,value
            return
        require(tag in (0,1,3,14),"ICU resource type")
        p = off*4
        if off:
            require(self.values<=p<=self.top-4,"ICU value position")
            n, = unpack_from("<I",self.raw,p)
        else:
            n = 0
        if tag==1:
            require(p+4+n<=self.top,"ICU binary extent")
            yield parts,"Binary",p+4,self.raw[p+4:p+4+n]
        elif tag==14:
            require(p+4+n*4<=self.top,"ICU integers")
            yield parts,"IntVector",p,unpack_from("<"+str(n)+"i",self.raw,p+4)
        else:
            require(p+4+2*n<=self.top,"ICU string extent")
            value = self.raw[p+4:p+4+2*n].decode("utf-16-le","backslashreplace")
            yield parts,"String" if tag==0 else "Alias",p,value


def _link(source,path,parts,value):
    if not isinstance(value,str) or not parts or not value:
        return None
    key = None
    if parts[-1] in ("%%Parent","%%ALIAS") and "/" not in value:
        key = value+".res"
    elif "/" not in value and value.endswith((".brk",".res")):
        key = value
    if key:
        target = str(PurePosixPath(path).parent/key)
        if target in source.rows:
            return target
    return None


def _zone_rows(directory,parts,at,mapping):
    from datetime import datetime,timedelta
    zone = parts[:-1]
    require(len(zone)==2 and zone[0]=="Zones" and ("Names",zone[1]) in directory,
            "ICU time zone index")
    name = directory["Names",zone[1]]
    def wide(section):
        seq = directory.get((*zone,section),())
        require(len(seq)%2==0,"ICU transition width")
        return tuple((hi<<32)+(lo&0xffffffff) for hi,lo in zip(seq[::2],seq[1::2]))
    seconds = wide("transPre32")+directory.get((*zone,"trans"),())+wide("transPost32")
    offsets = directory.get((*zone,"typeOffsets"),())
    require(len(seconds)==len(mapping) and all(a<b for a,b in zip(seconds,seconds[1:]))
            and len(offsets)%2==0 and 2*max(mapping)<len(offsets),"ICU transition types")
    epoch = datetime(1970,1,1)
    for start in range(0,len(mapping),64):
        lines = []
        for i,typ in enumerate(mapping[start:start+64],start):
            utc = (epoch+timedelta(seconds=seconds[i])).isoformat()+"Z"
            raw,dst = offsets[typ*2:typ*2+2]
            lines.append(f"{utc}   #{typ}   UTC {raw:+d} s   DST {dst:+d} s")
        yield record(zone[1],"TimeZone",at+start,f"{name}   [{start} … {start+len(lines)-1}]",
                     "\n".join(lines))


def resource_rows(source,path,data,embedded):
    bundle = Bundle(data)
    pool = None
    if bundle.attributes&4:
        pool = str(PurePosixPath(path).with_name("pool.res"))
        require(pool in source.rows and pool!=path, "ICU pool file")
        if not hasattr(source,"_icu_pools"):
            source._icu_pools = {}
        if pool not in source._icu_pools:
            source._icu_pools[pool] = Bundle(source.read(pool))
        bundle.attach(source._icu_pools[pool])
    title = PurePosixPath(path).stem
    yield record(title,"ResourceBundle",bundle.base,title,fields(dict(indexes=bundle.idx,
                 noFallback=bool(bundle.attributes&1),isPool=bool(bundle.attributes&2),pool=pool)),pool)
    if bundle.attributes&2:
        yield from bundle.pool_rows()
        return
    items = bundle.items(bundle.root)
    zones = None
    if title=="zoneinfo64":
        items = list(items)
        zones = {k:v for k,_,_,v in items}
    for parts,kind,offset,value in items:
        label = "/".join(parts) or title
        pos = bundle.base+offset
        if kind=="Binary" and value:
            yield record(label,kind,pos,label,fields(dict(bytes=len(value))))
            if zones is not None and parts[-1:] == ("typeMap",):
                yield from _zone_rows(zones,parts,pos,value)
            else:
                yield from embedded(value,pos,label)
            continue
        if kind in ("Array","Table"):
            text = f"{label}   [{value}]"
            detail = tr("Элементов","Entries")+f"   {value}"
        else:
            text = label
            detail = fields(value)
            if isinstance(value,str) and value and len(value)<=192 and "\n" not in value:
                text += "   ·   "+value
        yield record(parts[-1] if parts else title,kind,pos,text,detail,_link(source,path,parts,value))


def icu_rows(source,path,data):
    base,kind = header(data)
    detail = dict(format=kind,formatVersion=_version(data[16:20]),dataVersion=_version(data[20:24]),
                  payload=len(data)-base)
    yield record(kind,"ICU",0,PurePosixPath(path).name,fields(detail))
    if kind=="ResB":
        def embedded(blob,pos,label):
            from donor_icu_tables import nested
            yield from nested(blob,pos,label)
        yield from resource_rows(source,path,data,embedded)
    else:
        from donor_icu_tables import tables
        yield from tables(kind,data[base:],base)

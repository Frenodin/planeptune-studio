"""Read the symbol directory and indexed metadata used by UE4's Find in Blueprints."""
import json
import re
from struct import unpack_from

from donor_gbin import require
from donor_structured import fields,record
from donor_ue_data import _string


def _text(data,p,end,depth=0):
    require(depth<=8 and p+5<=end,"FiB text")
    flags,history = unpack_from("<Ib",data,p)
    p += 5
    if history==-1:
        return "",p
    if history==0:
        # Only the display string belongs in the search viewer.
        for _ in range(3):
            display,p = _string(data,p,end)
        return display,p
    require(history==1,"FiB text history")
    pattern,p = _text(data,p,end,depth+1)
    require(p+4<=end,"FiB named argument")
    n, = unpack_from("<i",data,p)
    p += 4
    require(0<=n<=64,"FiB argument count")
    arguments = {}
    for _ in range(n):
        name,p = _string(data,p,end)
        require(p<end and data[p]==4 and name not in arguments,"FiB text argument")
        arguments[name],p = _text(data,p+1,end,depth+1)
    return re.sub(r"\{([^{}]+)\}",lambda m:arguments.get(m[1],m[0]),pattern),p


def _directory(value):
    # UE4 stores a byte string in a TCHAR array using byte+1 (no embedded NUL).
    # The following JSON uses unmodified Unicode characters and numeric string IDs.
    require(12<=len(value)<=1<<20,"FiB search size")
    version,length,count = unpack_from("<III",bytes(ord(x)-1 for x in value[:12]))
    end = 8+length
    require(version in (1,2) and 12<=end<len(value) and count<=50000,"FiB directory")
    data = bytes(ord(x)-1 for x in value[:end])
    p = 12
    names = []
    for i in range(count):
        require(p+4<=end and unpack_from("<I",data,p)[0]==i,"FiB text index")
        name,p = _text(data,p+4,end)
        names.append(name)
    require(p==end,"FiB directory size")
    return version,names,value[end:]


def _expand(text,names):
    def lookup(ref):
        require(ref.isdecimal() and len(ref)<=6 and int(ref)<len(names),"FiB symbol reference")
        return names[int(ref)]

    def pairs(items):
        result = {}
        for i,(ref,value) in enumerate(items):
            name = lookup(ref)
            if name in result:
                name += f"  [{i}]"
                require(name not in result,"FiB duplicate property")
            result[name] = value
        return result

    def resolve(value,depth):
        require(depth<=100,"FiB data nesting")
        if isinstance(value,dict):
            return {k:resolve(v,depth+1) for k,v in value.items()}
        if isinstance(value,list):
            return [resolve(v,depth+1) for v in value]
        if isinstance(value,str):
            return lookup(value)
        return value

    raw = json.loads(text,object_pairs_hook=pairs)
    require(isinstance(raw,dict),"FiB data")
    return resolve(raw,0)


def search_rows(value,position):
    version,names,text = _directory(value)
    data = _expand(text,names)
    groups = {k:len(v) if isinstance(v,list) else 1 for k,v in data.items()}
    yield record("FiBData","FindInBlueprints",position,"Find in Blueprints",
                 fields(dict(version=version,symbols=len(names),groups=groups)))
    for group,items in data.items():
        for i,entry in enumerate(items if isinstance(items,list) else [items]):
            title = entry.get("Name") if isinstance(entry,dict) else None
            yield record(i,"BlueprintIndex",position,f"{group}  ·  {title or i}",fields(entry))

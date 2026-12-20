"""ICU 53 Unicode trie readers. Both table formats map the entire scalar range."""
from struct import unpack_from

import numpy as np

from donor_gbin import require
from donor_structured import record


def _points():
    return np.arange(0x110000,dtype=np.int32)


def trie2(data):
    require(len(data)>=16,"ICU Trie2 header")
    sig,options,index_count,shifted,_,_,high = unpack_from("<I6H",data)
    width = 4 if options==1 else 2
    count = shifted<<2
    end = 16+2*index_count+width*count
    require(sig==0x54726932 and options in (0,1) and 2080<=index_count and count>=4 and
            high<=0x220 and end<=len(data) and len(data)-end<16, "ICU Trie2 size")
    table = np.frombuffer(data,"<u2",index_count,16)
    if width==4:
        values = np.frombuffer(data,"<u4",count,16+2*index_count)
    else:
        # In a 16-bit trie block offsets already include the index array.
        values = np.frombuffer(data,"<u2",index_count+count,16)
    high <<= 11
    cp = _points()[:max(high,0x10000)]
    index = cp>>5
    index[0xd800:0xdc00] += 2048-(0xd800>>5)
    extra = cp[0x10000:]
    if extra.size:
        level1 = 2080+(extra>>11)
        require(level1.max()<index_count,"ICU Trie2 supplementary index")
        index[0x10000:] = table[level1]+((extra>>5)&63)
    require(index.max()<index_count,"ICU Trie2 block index")
    pos = (table[index].astype(np.int32)<<2)+(cp&31)
    require(pos.max()<len(values) and (width==4 or pos.min()>=index_count), "ICU Trie2 block offset")
    result = np.full(0x110000,values[-4],values.dtype)
    result[:len(cp)] = values[pos]
    return result


def break_trie(data):
    require(len(data)>=16,"ICU break trie")
    sig,flags,n,m = unpack_from("<4I",data)
    require(sig==0x54726965 and flags==0x225 and n>=2080 and m and 16+2*(n+m)==len(data),
            "ICU break trie extent")
    values = np.frombuffer(data,"<u2",n+m,16)
    cp = _points()
    def sample(index,points):
        require(index.max()<n,"ICU break trie index")
        offset = (values[index].astype(np.int32)<<2)+(points&31)
        require(offset.min()>=n and offset.max()<len(values),"ICU break trie offset")
        return values[offset]
    out = np.full(len(cp),values[n],np.uint16)
    low = cp[:0x10000]
    index = low>>5
    index[0xd800:0xdc00] += 2048-(0xd800>>5)
    out[:0x10000] = sample(index,low)
    high = cp[0x10000:]
    lead = (high>>10)+0xd7c0
    folded = sample(lead>>5,lead)
    active = (folded&0x8000)!=0
    if active.any():
        start = (folded[active]&0x7fff)+((high[active]>>5)&31)
        out[high[active]] = sample(start,high[active])
    return out


def runs(data):
    require(data.ndim==1 and len(data)>0,"ICU codepoint run")
    start = 0
    for end in np.flatnonzero(data[1:]!=data[:-1]):
        yield start,int(end),int(data[start])
        start = int(end)+1
    yield start,len(data)-1,int(data[start])


def label(a,b):
    return f"U+{a:04X}" if a==b else f"U+{a:04X}–U+{b:04X}"


def range_rows(kind,at,data,decorate=str):
    group = []
    first = 0
    for a,b,v in runs(data):
        if not group:
            first = a
        group.append(label(a,b)+"   "+decorate(v))
        if len(group)==64:
            yield record(first,kind,at,label(first,b),"\n".join(group))
            group = []
    if group:
        yield record(first,kind,at,label(first,len(data)-1),"\n".join(group))

"""ICU converter aliases, round-trip single-byte character sets and Unicode names."""
from math import prod
from struct import unpack_from

from donor_gbin import require
from donor_icu_trie import label
from donor_structured import fields,record


def _ascii(t,p,end):
    q = t.find(b"\0",p,end)
    require(p>=0 and 0<=q-p<=1024,"ICU name offset")
    return t[p:q].decode("ascii"),q+1


def _aliases(t,base):
    require(len(t)>=40,"ICU aliases header")
    v = unpack_from("<10I",t)
    require(v[0]==9 and sum(v[1:])*2==len(t)-40 and v[3]==v[4] and v[5]==v[1]*v[2]
            and v[8]==v[9] and v[7]==2,"ICU aliases size")
    p = 40
    arrays = []
    for size in v[1:8]:
        arrays.append(unpack_from("<"+str(size)+"H",t,p))
        p += 2*size
    converters,tags,aliases,targets,refs,lists,options = arrays
    require(options==(1,1),"ICU alias options")
    def name(index,normalized=False):
        a = p+(v[8]*2 if normalized else 0)
        return _ascii(t,a+2*index,a+2*v[8])[0]
    names = [name(x) for x in converters]
    standards = [name(x) or "(default)" for x in tags]
    for i,title in enumerate(names):
        groups = {}
        for j,standard in enumerate(standards):
            ref = refs[j*len(names)+i]
            if not ref:
                continue
            require(ref<len(lists) and lists[ref]<len(lists)-ref,"ICU alias list")
            group = lists[ref+1:ref+1+lists[ref]]
            groups[standard] = [name(x) for x in group]
        yield record(i,"Converter",base+40+i*2,title,fields(groups))
    pos = base+40+2*(v[1]+v[2])
    for i,(ref,value) in enumerate(zip(aliases,targets)):
        target = value&0xfff
        require(target<len(names),"ICU alias converter")
        details = dict(converter=target,canonical=names[target],normalized=name(ref,True),
                       ambiguous=bool(value&0x8000),flags=value>>12)
        yield record(i,"ConverterAlias",pos+i*2,name(ref)+"   →   "+names[target],fields(details))


def _single_byte(t,base):
    require(len(t)>=132,"ICU SBCS header")
    p, = unpack_from("<I",t)
    name,_ = _ascii(t,4,64)
    codepage,platform,encoding,minimum,maximum = unpack_from("<IBBBB",t,64)
    require(p==100 and (encoding,minimum,maximum)==(2,1,1) and t[76]==1,"ICU converter format")
    v = unpack_from("<8I",t,p)
    require(t[p]==4 and v[1:5]==(1,0,1056,1056) and v[4]<v[5] and v[6]==0 and
            p+v[5]+v[7]==len(t) and v[5]%2==v[7]%2==0,"ICU SBCS tables")
    yield record(codepage,"Converter",base,name,
                 fields(dict(codepage=codepage,platform=platform,substitute=t[72],
                             toUnicodeFallback=bool(t[77]),fromUnicodeFallback=bool(t[78]))))
    forward = unpack_from("<256I",t,p+32)
    index = unpack_from("<"+str((v[5]-v[4])//2)+"H",t,p+v[4])
    values = unpack_from("<"+str(v[7]//2)+"H",t,p+v[5])
    require(len(index)>=64 and max(index[:64])+64<=len(index),"ICU SBCS first stage")
    reverse = {}
    for cp in range(65536):
        block = index[cp>>10]+((cp>>4)&63)
        ref = index[block]+(cp&15)
        require(ref<len(values),"ICU SBCS index")
        val = values[ref]
        if val:
            reverse[cp] = (val,base+p+v[5]+ref*2)
    for i,packed in enumerate(forward):
        cp = packed&65535
        require((packed>>16)==0x8000 and cp in reverse and reverse[cp][0]==0xf00+i,
                "ICU SBCS round trip")
        yield record(i,"ToUnicode",base+p+32+i*4,f"0x{i:02X}   →   U+{cp:04X}",fields(chr(cp)))
    for cp,(packed,at) in reverse.items():
        char = packed&255
        flags = packed>>8
        yield record(cp,"FromUnicode",at,f"U+{cp:04X}   →   0x{char:02X}",
                     fields(dict(character=chr(cp),flags=flags,roundTrip=flags==15)))


def _lengths(t,a,b,align=False):
    # The group starts with 32 nibble-coded compressed lengths, then the tokens.
    numbers = []
    high = None
    while len(numbers)<32:
        require(a<b,"ICU character name lengths")
        x = t[a]
        a += 1
        for digit in (x>>4,x&15):
            if high is not None:
                numbers.append(12+(high-12)*16+digit)
                high = None
            elif digit<12:
                numbers.append(digit)
            else:
                high = digit
            if len(numbers)==32:
                break
    end = a+sum(numbers)
    if align:
        require(b==(end+3)&~3 and t[end:b]==b"\xaa"*(b-end),"ICU character group padding")
    else:
        require(end==b,"ICU character name group")
    return a,numbers


def _expand(data,tokens):
    p = 0
    name = []
    while p<len(data):
        i = data[p]
        p += 1
        if tokens[i]==0xfffe:
            require(p<len(data),"ICU name token")
            i = i*256+data[p]
            p += 1
        require(i<len(tokens) and tokens[i]!=0xfffe,"ICU name dictionary")
        token = tokens[i]
        name.append(chr(i) if token==0xffff else token)
    return "".join(name)


def _algorithm(t,p,base):
    require(p+12<=len(t),"ICU name algorithm")
    first,last,kind,n,size = unpack_from("<IIBBH",t,p)
    a = p+12
    b = p+size
    require(a<=b<=len(t) and first<=last<=0x10ffff and kind in (0,1) and 1<=n<=8,
            "ICU algorithmic range")
    factors = []
    if kind==1:
        require(a+2*n<=b,"ICU name factors")
        factors = unpack_from("<"+str(n)+"H",t,a)
        require(prod(factors)==last-first+1,"ICU name factor count")
        a += 2*n
    prefix,a = _ascii(t,a,b)
    parts = []
    for length in factors:
        items = []
        for _ in range(length):
            item,a = _ascii(t,a,b)
            items.append(item)
        parts.append(items)
    def render(cp):
        if not parts:
            return prefix+f"{cp:0{n}X}"
        remainder = cp-first
        result = []
        for group in reversed(parts):
            remainder,index = divmod(remainder,len(group))
            result.append(group[index])
        return prefix+"".join(reversed(result))
    def rows():
        yield record(first,"NameAlgorithm",base+p,label(first,last),
                     fields(dict(prefix=prefix,variant=n,factors=factors,parts=parts)))
        for start in range(first,last+1,32):
            end = min(start+31,last)
            values = [f"U+{cp:04X}   "+render(cp) for cp in range(start,end+1)]
            yield record(start,"UnicodeName",base+p,label(start,end),"\n".join(values))
    return first,last,b,rows()


def _names(t,base):
    require(len(t)>=18,"ICU Unicode name header")
    a,b,c,d,n = unpack_from("<4IH",t)
    require(256<=n and 18+n*2==a and a<=b and b+2<=c<=d and d+4<=len(t),
            "ICU Unicode name table")
    keys = unpack_from("<"+str(n)+"H",t,18)
    tokens = [k if k>=0xfffe else _ascii(t,a+k,b)[0] for k in keys]
    count, = unpack_from("<H",t,b)
    require(c==b+2+6*count,"ICU Unicode groups")
    groups = []
    for i in range(count):
        group,hi,lo = unpack_from("<HHH",t,b+2+6*i)
        offset = c+hi*65536+lo
        require(c<=offset<d and group*32<=0x10ffff and (not groups or groups[-1][0]<group),
                "ICU Unicode group offset")
        groups.append((group,offset))
    for i,(group,start) in enumerate(groups):
        last = groups[i+1][1] if i+1<count else d
        p,sizes = _lengths(t,start,last,i+1==count)
        lines = []
        first = group*32
        for cp,length in enumerate(sizes,first):
            if length:
                text = _expand(t[p:p+length],tokens)
                lines.append(f"U+{cp:04X}   "+text)
            p += length
        yield record(first,"UnicodeName",base+start,label(first,first+31),"\n".join(lines))
    n, = unpack_from("<I",t,d)
    require(n<=256,"ICU name algorithms")
    end = -1
    p = d+4
    for _ in range(n):
        first,last,p,items = _algorithm(t,p,base)
        require(first>end,"ICU overlapping name ranges")
        end = last
        yield from items
    require(len(t)-p<16,"ICU name extent")


def name_rows(kind,t,base):
    yield from {"unam":_names,"cnvt":_single_byte,"CvAl":_aliases}[kind](t,base)

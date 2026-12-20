"""ICU break automata, normalization, collation and confusables in the 4GO PAK."""
from struct import unpack_from

from donor_gbin import require
from donor_icu_resources import header
from donor_icu_trie import break_trie,range_rows,trie2
from donor_structured import fields,record


def _numbers(kind,at,data,width):
    """Emit complete compact indexed arrays of numeric weights and flags."""
    require(len(data)%width==0,"ICU table width")
    count = len(data)//width
    fmt = {1:"B",2:"H",4:"I",8:"Q"}[width]
    for i in range(0,count,64):
        n = min(count-i,64)
        values = unpack_from("<"+str(n)+fmt,data,i*width)
        rows = "\n".join(f"#{j}   0x{value:0{width*2}X}" for j,value in enumerate(values,i))
        yield record(i,kind,at+i*width,f"{kind}   [{i} … {i+n-1}]",rows)


def _breaks(t,base):
    require(len(t)>=96,"ICU break header")
    v = unpack_from("<24I",t)
    cats = v[3]
    require(v[:3]==(45472,259,len(t)) and 2<cats<=4096 and not any(v[18:]),
            "ICU break version")
    end = 96
    for i in (4,6,8,10,12,16,14):
        off,n = v[i:i+2]
        require(off==end and off+n<=len(t),"ICU break section")
        end = off+n
    require(len(t)-end<8 and v[15]%2==0 and v[17]%4==0,"ICU break padding")
    source = t[v[14]:end].decode("utf-16-le")
    yield record(0,"BreakRules",base+v[14],f"BreakRules  ·  {cats}",source)
    codes = unpack_from("<"+str(v[17]//4)+"i",t,v[16])
    statuses = {}
    i = 0
    while i<len(codes):
        n = codes[i]
        if n==0 and i+1==len(codes):
            break
        require(0<n<len(codes)-i,"ICU break status")
        statuses[i] = codes[i+1:i+1+n]
        yield record(i,"BreakStatus",base+v[16]+i*4,f"Status  #{i}",fields(statuses[i]))
        i += n+1
    for j,key in enumerate(("Forward","Reverse","SafeForward","SafeReverse")):
        p,size = v[4+j*2:6+j*2]
        if not size:
            continue
        require(size>=16,"ICU state table")
        n,stride,flags,reserved = unpack_from("<4I",t,p)
        require(n and reserved==0 and stride==8+2*cats and 0<=size-16-n*stride<8,
                "ICU break states")
        for i in range(n):
            pos = p+16+i*stride
            accept,ahead,tag,zero = unpack_from("<hhhH",t,pos)
            steps = unpack_from("<"+str(cats)+"H",t,pos+8)
            require(not zero and tag in statuses and max(steps)<n,"ICU state reference")
            detail = dict(accepting=accept,lookAhead=ahead,tag=tag,status=statuses[tag],
                          flags=flags,nextState=steps)
            yield record(i,key,base+pos,f"{key}  #{i}",fields(detail))
    trie = break_trie(t[v[12]:v[12]+v[13]])
    require((trie&0xbfff).max()<cats,"ICU break category")
    yield from range_rows("BreakCategory",base+v[12],trie,
                          lambda x:str(x&0x3fff)+("  dictionary" if x&0x4000 else ""))


def _normalization(t,base):
    require(len(t)>=64,"ICU normalization header")
    v = unpack_from("<16I",t)
    require(v[0]==64 and v[0]<v[1]<=v[2] and v[3:8]==(v[2]+256,)*5 and
            0<=len(t)-v[3]<16 and v[10]<=v[14]<=v[11]<=v[12]<v[13]==65024
            and v[2]-v[1]==2*v[12],"ICU normalization indexes")
    keys = ("minDecompNoCP","minCompNoMaybeCP","minYesNo","minNoNo","limitNoNo",
            "minMaybeYes","minYesNoMappingsOnly")
    yield record(0,"Normalizer",base,"Normalizer2",fields(dict(zip(keys,v[8:15]))))
    norm = trie2(t[v[0]:v[1]])
    def describe(n):
        info = f"norm16={n}"
        if n==v[10]:
            return info+"  Hangul"
        if v[10]<n<v[12]:
            pos = v[1]+n*2
            first, = unpack_from("<H",t,pos)
            end = pos+2+2*(first&31)
            require(end<=v[2],"ICU normalization mapping")
            mapped = t[pos+2:end].decode("utf-16-le")
            return info+f"  tccc={first>>8}  → "+fields(mapped)
        if v[12]<=n<v[13]:
            return info+f"  Δ={n-(v[13]-65):+d}"
        if n>=0xfe00:
            return info+f"  ccc={n&255}"
        return info
    yield from range_rows("Normalization",base+v[0],norm,describe)
    yield from _numbers("NormalizationData",base+v[1],t[v[1]:v[2]],2)
    yield from _numbers("SmallFCD",base+v[2],t[v[2]:v[3]],1)


def _ce32(x):
    if (x&255)>=0xc0:
        return f"CE32=0x{x:08X}  tag={x&15}  index={x>>13}  len={(x>>8)&31}"
    return f"CE32=0x{x:08X}  primary={x>>16}  secondary={(x>>8)&255}  tertiary={x&255}"


def _collation(t,base):
    require(len(t)>=8,"ICU collation header")
    count, = unpack_from("<I",t)
    require(count in (2,17,20) and count*4<=len(t),"ICU collation indexes")
    v = unpack_from("<"+str(count)+"I",t)
    yield record(0,"Collation",base,"UCol",fields(dict(options=v[1],indexes=v)))
    if count==2:
        require(len(t)==8,"ICU collation settings")
        return
    require(4*count==v[5] and all(x<=y for x,y in zip(v[5:],v[6:])) and 0<=len(t)-v[-1]<16,
            "ICU collation extent")
    names = ("ReorderCodes","ReorderTable","CollationTrie","Reserved8","CE","Reserved10","CE32",
             "RootElements","Contexts","UnsafeBackward","FastLatin","Scripts","Compressible","Reserved18")
    widths = (4,1,0,1,8,1,4,4,2,2,2,2,1,1)
    for i in range(5,count-1):
        a,b = v[i:i+2]
        if a==b:
            continue
        kind = names[i-5]
        if i==7:
            yield from range_rows(kind,base+a,trie2(t[a:b]),_ce32)
        elif i==16:
            p = a
            while p<b:
                require(p+4<=b,"ICU script header")
                pair,n = unpack_from("<HH",t,p)
                require(n and p+4+2*n<=b,"ICU script range")
                scripts = unpack_from("<"+str(n)+"H",t,p+4)
                yield record(pair,kind,base+p,f"0x{pair>>8:02X} … 0x{pair&255:02X}",fields(scripts))
                p += 4+2*n
        else:
            yield from _numbers(kind,base+a,t[a:b],widths[i-5])


def nested(blob,pos,label):
    size,kind = header(blob)
    require(kind=="UCol" and label.endswith("/%%CollationBin"),"ICU embedded resource")
    yield from _collation(blob[size:],pos+size)


def _confusables(t,base):
    require(len(t)>=128,"ICU confusables header")
    v = unpack_from("<32I",t)
    require(v[:3]==(0x3845fdef,1,len(t)) and v[4]==v[6],"ICU confusables version")
    end = 128
    for i,stride in zip(range(3,17,2),(4,2,2,4,1,1,24)):
        require(end<=v[i] and v[i]+v[i+1]*stride<=len(t),"ICU confusable table")
        end = v[i]+v[i+1]*stride
    require(len(t)-end<16,"ICU confusable extent")
    lengths = [unpack_from("<HH",t,v[9]+4*i) for i in range(v[10])]
    for i in range(v[4]):
        pos = v[3]+4*i
        key, = unpack_from("<I",t,pos)
        value, = unpack_from("<H",t,v[5]+2*i)
        cp = key&0xffffff
        n = (key>>29)+1
        require(cp<=0x10ffff and n<=4,"ICU confusable key")
        if n==1:
            mapped = chr(value)
            require(not 0xd800<=value<=0xdfff,"ICU confusable character")
        else:
            if n==4:
                n = next((width for last,width in lengths if value<=last),0)
            require(2<=n and value+n<=v[8],"ICU confusable string")
            start = v[7]+2*value
            mapped = t[start:start+2*n].decode("utf-16-le")
        flags = [label for j,label in enumerate(("SL","SA","ML","MA")) if key&(1<<(24+j))]
        yield record(cp,"Confusable",base+pos,f"U+{cp:04X}   →   {mapped}",
                     fields(dict(replacement=mapped,tables=flags,multiple=bool(key&(1<<28)))))
    for i in range(v[16]):
        pos = v[15]+24*i
        words = unpack_from("<6I",t,pos)
        scripts = [j for j in range(192) if words[j//32]&(1<<(j%32))]
        yield record(i,"ScriptSet",base+pos,f"ScriptSet  #{i}",fields(scripts))
    for j,kind in ((11,"AnyCase"),(13,"LowerCase")):
        trie = trie2(t[v[j]:v[j]+v[j+1]])
        require(trie.max()<v[16],"ICU script set index")
        yield from range_rows(kind,base+v[j],trie,lambda x:f"ScriptSet  #{x}")


def tables(kind,raw,base):
    if kind in ("cnvt","CvAl","unam"):
        from donor_icu_names import name_rows
        yield from name_rows(kind,raw,base)
        return
    readers = {"Brk ":_breaks,"Nrm2":_normalization,"UCol":_collation,"Cfu ":_confusables}
    require(kind in readers,"ICU data format")
    yield from readers[kind](raw,base)

"""Read the Unity shader program directory, binding tables and compiled interface signatures."""
from collections import defaultdict
from struct import unpack_from

from donor_gbin import require
from donor_structured import fields,record
from editor_text import tr

class _Reader:
    def __init__(self,data):
        self.data = memoryview(data)
        self.at = 0

    def ints(self,n):
        end = self.at+4*n
        require(end<=len(self.data), "Shader array bounds")
        values = unpack_from("<"+str(n)+"i",self.data,self.at)
        self.at = end
        return values

    def size(self,limit=65535):
        n, = self.ints(1)
        require(0<=n<=limit,"Shader count")
        return n

    def name(self):
        n = self.size()
        start = self.at
        self.at = (start+n+3)&~3
        require(self.at<=len(self.data),"Shader name")
        return bytes(self.data[start:start+n]).decode("utf8")


def _parameters(reader):
    def constants():
        return [(reader.name(),*reader.ints(6)) for _ in range(reader.size())]
    blocks = []
    for _ in range(reader.size()):
        name = reader.name()
        size = reader.size(64<<20)
        params = constants()
        structs = []
        for _ in range(reader.size()):
            structs.append((reader.name(),*reader.ints(3),constants()))
        blocks.append((name,size,params,structs))
    bindings = []
    for _ in range(reader.size()):
        name = reader.name()
        kind, = reader.ints(1)
        args = reader.ints(3 if kind==0 else 2)
        bindings.append((name,kind,*args))
    require(reader.at==len(reader.data),"Shader binding extent")
    return blocks,bindings


def _signature(data):
    require(len(data)>=8, "Shader signature header")
    count,first = unpack_from("<II",data)
    require(first==8 and first+24*count<=len(data), "Shader signature count")
    result = []
    for i in range(count):
        name,index,system,kind,reg,mask,used,_ = unpack_from("<5IBBH",data,first+24*i)
        require(first+24*count<=name<len(data), "Shader signature name")
        raw = bytes(data[name:name+256])
        end = raw.find(b"\0")
        require(end>0, "Shader signature terminator")
        result.append((raw[:end].decode("ascii"),index,system,kind,reg,mask,used))
    return result


def dxbc(data):
    """Describe program sections, registers and semantics without executing any shader."""
    require(len(data)>=32 and data[:4]==b"DXBC", "DXBC header")
    version,size,count = unpack_from("<3I",data,20)
    start = 32+4*count
    require(version==1 and size==len(data) and 0<count<=256 and start<=size, "DXBC directory")
    result = []
    for i in range(count):
        at, = unpack_from("<I",data,32+4*i)
        require(at==start and at+8<=size, "DXBC offset")
        name = bytes(data[at:at+4]).decode("ascii")
        n, = unpack_from("<I",data,at+4)
        start = at+8+n
        require(start<=size, "DXBC block")
        part = dict(name=name,offset=at,bytes=n)
        if name in ("ISGN","OSGN","PCSG"):
            part["semantics"] = _signature(data[at+8:start])
        elif name in ("SHDR","SHEX"):
            require(n>=8, "Shader version token")
            token,words = unpack_from("<II",data,at+8)
            require(n==4*words, "Shader bytecode extent")
            part.update(stage=token>>16,model=f"{(token>>4)&15}.{token&15}")
        result.append(part)
    require(start==size, "DXBC trailing data")
    return result


def _program(reader,platform):
    gpu,mask,low,high,flags = reader.ints(5)
    keys = [reader.name() for _ in range(reader.size())]
    size = reader.size(64<<20)
    start = reader.at
    reader.at = (start+size+3)&~3
    require(reader.at<=len(reader.data),"Shader code size")
    info = dict(gpu=gpu,mask=mask,requirements=[low,high],flags=flags,keywords=keys,bytes=size)
    if platform==4:
        require(size>=38+32, "Direct3D program size")
        info["dxbc"] = dxbc(reader.data[start+38:start+size])
    else:
        info["platform"] = platform
    inputs, = reader.ints(1)
    channels = [reader.ints(2) for _ in range(reader.size())]
    require(reader.at==len(reader.data), "Shader channel extent")
    info.update(inputs=inputs,channels=channels)
    return info


_GPU = {4:set(range(15,23)),5:{5},9:{2,3,4},14:{23,24},15:{6,7,8},18:{25},
        19:set(range(26,31))}


def _dictionary(tree,pos):
    """Emit every shader property, pass, fixed-function setting and stage selection."""
    parsed = tree["m_ParsedForm"]
    names = parsed.get("m_KeywordNames",[])
    flags = parsed.get("m_KeywordFlags",[])
    require(len(names)==len(flags), "Shader keywords")
    label = parsed.get("m_Name") or tree.get("m_Name") or "Shader"
    top = {k:v for k,v in tree.items() if k not in ("m_ParsedForm","compressedBlob")}
    top["m_ParsedForm"] = {k:v for k,v in parsed.items() if k not in
                           ("m_PropInfo","m_SubShaders","m_KeywordNames","m_KeywordFlags")}
    yield record("Shader","Shader",pos,label,fields(top))
    for k,item in enumerate(parsed.get("m_PropInfo",{}).get("m_Props",[])):
        title = item["m_Name"]
        if item.get("m_Description") and title!=item["m_Description"]:
            title += "   ·   "+item["m_Description"]
        yield record(k,"Property",pos,title or f"#{k}",fields(item))
    for k,(name,flag) in enumerate(zip(names,flags)):
        yield record(k,"Keyword",pos,name or f"#{k}",f"m_KeywordFlags[{k}] = {flag}")
    programs = {}
    parameters = set()
    for i,sub in enumerate(parsed["m_SubShaders"]):
        yield record(i,"SubShader",pos,f"SubShader #{i}",fields({k:v for k,v in sub.items() if k!="m_Passes"}))
        for j,part in enumerate(sub["m_Passes"]):
            title = f"{i}.{j}   "+(part.get("m_Name") or part.get("m_UseName") or "Pass")
            state = {k:v for k,v in part.items() if not k.startswith("prog")}
            yield record(f"{i}.{j}","Pass",pos,title,fields(state))
            for stage,program in part.items():
                if not stage.startswith("prog"):
                    continue
                regular = {k:v for k,v in program.items() if k not in ("m_PlayerSubPrograms","m_ParameterBlobIndices")}
                yield record(stage,"ShaderStage",pos,title+"   "+stage,fields(regular))
                layers = program.get("m_PlayerSubPrograms",[])
                args = program.get("m_ParameterBlobIndices",[])
                require(len(layers)==len(args), "Shader tier count")
                for tier,(items,bind) in enumerate(zip(layers,args)):
                    require(len(items)==len(bind), "Shader parameters")
                    for page in range(0,len(items),64):
                        body = []
                        for n,item in enumerate(items[page:page+64],page):
                            ident = item["m_BlobIndex"]
                            gpu = item["m_GpuProgramType"]
                            keys = item.get("m_KeywordIndices",[])
                            require(all(0<=idx<len(names) for idx in keys), "Shader keyword index")
                            target = [p for p in tree["platforms"] if gpu in _GPU.get(p,())]
                            if not target and len(tree["platforms"])==1:
                                target = tree["platforms"]
                            require(len(target)==1,"Shader target platform")
                            token = target[0],ident
                            require(programs.setdefault(token,gpu)==gpu, "Shader program type")
                            parameters.add((target[0],bind[n]))
                            body.append(dict(**item,m_ParameterBlobIndex=bind[n],keywords=[names[idx] for idx in keys]))
                        heading = f"{title}   {stage} [{tier}]   {page}–{page+len(body)-1}"
                        yield record(page,"ShaderVariant",pos,heading,"\n".join(fields(row).replace("\n","   ") for row in body))
    return programs,parameters


def _parts(tree,platform,key,blob):
    import lz4.block
    offsets = tree["offsets"][key]
    sizes = tree["compressedLengths"][key]
    lengths = tree["decompressedLengths"][key]
    require(0<len(offsets)==len(sizes)==len(lengths)<=128 and sum(lengths)<=384<<20,
            "Shader block count")
    blocks = defaultdict(list)
    for k,(offset,size,n) in enumerate(zip(offsets,sizes,lengths)):
        require(size>0 and 0<=offset<=len(blob)-size and 0<n<=32<<20, "Shader block extent")
        data = lz4.block.decompress(blob[offset:offset+size],n)
        require(len(data)==n, "Shader decompression")
        start = 0
        if k==0:
            require(n>=4, "Shader directory")
            amount, = unpack_from("<I",data)
            start = 4+12*amount
            require(amount<=100000 and start<=len(data), "Shader program count")
            for i in range(amount):
                p,length,block = unpack_from("<3I",data,4+12*i)
                require(block<len(offsets), "Shader segment index")
                blocks[block].append((i,p,length))
        for i,p,length in blocks[k]:
            require(start==p and length>=24 and p+length<=n,"Shader program span")
            part = memoryview(data)[p:p+length]
            start += length
            yield i,dict(platform=platform,segment=k,offset=p,length=length),part
        require(start==n, "Shader segment extent")


def shader_rows(obj):
    tree = obj.read_typetree()
    pos = obj.byte_start
    programs,params = yield from _dictionary(tree,pos)
    blob = bytes(tree["compressedBlob"])
    require(len(tree["platforms"])==len(tree["offsets"])==len(tree["compressedLengths"])==
            len(tree["decompressedLengths"]),"Shader platforms")
    seen = set()
    for key,platform in enumerate(tree["platforms"]):
        for i,header,data in _parts(tree,platform,key,blob):
            token = platform,i
            seen.add(token)
            reader = _Reader(data)
            version, = reader.ints(1)
            require(version==202012090, "Shader program layout")
            header["version"] = version
            # Some stripped pipeline passes retain code with no public variant.
            candidate, = unpack_from("<i",data,4)
            standalone = token not in params and candidate in _GPU.get(platform,()) and (
                platform==4 and bytes(data).find(b"DXBC")>=0 or
                platform!=4 and any(unpack_from("<4I",data,8)))
            if token in programs or standalone:
                info = _program(reader,platform)
                require(info["gpu"]==programs.get(token,candidate), "Shader program reference")
                title = f"#{i}   GPU {info['gpu']}   "+" ".join(info["keywords"])
                yield record(i,"ShaderProgram",pos,title,fields({**header,**info}))
            else:
                blocks,bindings = _parameters(reader)
                names = [name for name,*_ in bindings]
                title = f"#{i}   "+("   ".join(names) or tr("Параметры","Parameters"))
                header.update(blocks=blocks,bindings=bindings)
                yield record(i,"ShaderParameters",pos,title,fields(header))
    require(seen.issuperset(programs) and seen.issuperset(params),"Missing shader program")


def compute_rows(obj):
    tree = obj.read_typetree()
    pos = obj.byte_start
    title = tree["m_Name"] or "ComputeShader"
    yield record(obj.path_id,"ComputeShader",pos,title,fields({k:v for k,v in tree.items() if k!="variants"}))
    for i,variant in enumerate(tree["variants"]):
        caption = f"{title}   [{i}]"
        yield record(i,"Variant",pos,caption,fields({k:v for k,v in variant.items() if k!="kernels"}))
        for j,kernel in enumerate(variant["kernels"]):
            name = kernel["name"] or f"Kernel {j}"
            yield record(j,"Kernel",pos,name,fields({k:v for k,v in kernel.items() if k!="variantMap"}))
            for key,program in kernel.get("variantMap",[]):
                info = {k:v for k,v in program.items() if k!="code"}
                raw = bytes(program.get("code",()))
                info["bytes"] = len(raw)
                if raw.startswith(b"DXBC"):
                    info["dxbc"] = dxbc(raw)
                yield record(key or j,"ComputeProgram",pos,(name+"   "+key).strip(),fields(info))

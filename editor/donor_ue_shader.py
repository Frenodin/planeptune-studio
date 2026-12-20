"""Read the interface and resource bindings of 4GO's global D3D shader caches."""
from struct import unpack_from

from donor_gbin import require
from donor_structured import fields,record
from donor_ue_data import _string
from donor_unity_shader import dxbc


_STAGES = {0:("Vertex",1),3:("Pixel",0),4:("Geometry",2),5:("Compute",5)}


def _geometry_signature(data):
    require(len(data)>=8,"UE4 geometry signature")
    count,first = unpack_from("<II",data)
    require(first==8 and first+28*count<=len(data),"UE4 geometry stream count")
    result = []
    for i in range(count):
        stream,name,index,system,kind,reg,mask,used,_ = unpack_from("<6IBBH",data,first+28*i)
        require(first+28*count<=name<len(data) and stream<=3,"UE4 geometry stream")
        end = data.find(b"\0",name,name+256)
        require(end>name,"UE4 geometry name")
        result.append((data[name:end].decode("ascii"),index,system,kind,reg,mask,used,stream))
    return result


def _resources(raw,p,end):
    require(p+4<=end,"UE4 resource table")
    mask, = unpack_from("<I",raw,p)
    p += 4
    tables = {"resourceTableBits":mask}
    for kind in ("shaderResourceViews","samplers","unorderedAccessViews","layouts","textures"):
        require(p+4<=end,"UE4 resource map")
        count, = unpack_from("<I",raw,p)
        p += 4
        require(count<=65536 and p+count*4<=end,"UE4 resource count")
        if kind=="layouts":
            tables["layoutCount"] = count
        elif count:
            values = unpack_from("<"+str(count)+"I",raw,p)
            n = mask.bit_length()
            require(count>n and values[-1]==0xffffffff,"UE4 resource terminator")
            records = []
            for slot,x in enumerate(values[:n]):
                if not x:
                    continue
                require(n<=x<count-1 and mask&(1<<slot) and values[x]>>24==slot,
                        "UE4 resource slot")
                while x<count-1 and values[x]>>24==slot:
                    records.append(dict(uniform=slot,resource=(values[x]>>8)&65535,bind=values[x]&255))
                    x += 1
            require(n+len(records)+1==count,"UE4 resource map extent")
            tables[kind] = records
        p += count*4
    return tables,p


def _packed(raw,p,end):
    require(p+15<=end and raw[p:p+2]==b"p\5" and raw[p+7]==117,"UE4 packed shader metadata")
    global_buffer,samplers,views,uniforms,uavs = raw[p+2:p+7]
    n, = unpack_from("<I",raw,p+9)
    q = p+13
    require(n<=256,"UE4 uniform buffers")
    buffers = []
    for _ in range(n):
        name,q = _string(raw,q,end)
        buffers.append(name)
    require(q+2==end and q==p+9+raw[p+8] and raw[q]==0 and raw[q+1]==end-p,
            "UE4 shader metadata extent")
    return dict(globalUniformBuffer=bool(global_buffer),samplers=samplers,shaderResourceViews=views,
                constantBuffers=uniforms,unorderedAccessViews=uavs,buffers=buffers)


def _shader(raw,start,end,name,platform):
    # The class-specific parameter block is followed by two None references,
    # their identifier and the exact duplicated shader type name.
    anchor = b"\5\0\0\0None\0"*2
    mark = raw.find(anchor,start,end)
    require(mark>=start and (mark-start)%2==0 and mark+42<end,"UE4 shader class")
    duplicate,p = _string(raw,mark+38,end)
    require(duplicate==name and p+32<=end,"UE4 shader name")
    frequency,target,n = unpack_from("<3I",raw,p+20)
    p += 32
    require(frequency in _STAGES and target==platform and n<=256,"UE4 shader target")
    uniforms = []
    for _ in range(n):
        title,p = _string(raw,p,end)
        require(p+6<=end,"UE4 uniform")
        index,bound = unpack_from("<HI",raw,p)
        p += 6
        require(bound==1,"UE4 uniform binding")
        uniforms.append(dict(name=title,index=index))
    factory,p = _string(raw,p,end)
    require(factory=="None" and p+12<=end,"UE4 vertex factory")
    freq,target,size = unpack_from("<3I",raw,p)
    p += 12
    require(frequency==freq and target==platform and p+size+28==end,"UE4 shader extent")
    resources,dx = _resources(raw,p,end-28)
    require(dx+32<=end-28,"UE4 Direct3D container")
    total, = unpack_from("<I",raw,dx+24)
    require(dx+total<=end-28,"UE4 Direct3D size")
    sections = dxbc(raw[dx:dx+total])
    stage,kind = _STAGES[frequency]
    expected = "5.0" if platform==0 else "4.0"
    models = [(s["stage"],s["model"]) for s in sections if "stage" in s]
    require(models==[(kind,expected)],"UE4 shader model")
    for section in sections:
        if section["name"]=="OSG5":
            a = dx+section["offset"]+8
            section["semantics"] = _geometry_signature(raw[a:a+section["bytes"]])
    packed = _packed(raw,dx+total,end-28)
    instructions,samplers = unpack_from("<II",raw,end-8)
    require(samplers==packed["samplers"],"UE4 shader samplers")
    details = dict(model=expected,frequency=frequency,stage=stage,classParameterBytes=mark-start,
                   uniforms=uniforms,resources=resources,packed=packed,instructions=instructions,
                   dxbc=dict(offset=dx,size=total,sections=sections))
    return stage,details


def shader_rows(raw,path):
    require(path in ("Engine/GlobalShaderCache-PCD3D_SM4.bin","Engine/GlobalShaderCache-PCD3D_SM5.bin")
            and len(raw)>=12 and raw[:4]==b"BMSG","UE4 global shader cache")
    platform = 0 if path.endswith("SM5.bin") else 5
    count, = unpack_from("<I",raw,4)
    require(0<count<=32768,"UE4 global shader count")
    yield record(0,"ShaderCache",0,path.rsplit("/",1)[1],fields(dict(platform=platform,shaders=count)))
    p = 8
    for i in range(count):
        name,q = _string(raw,p,len(raw))
        require(name and q+4<=len(raw),"UE4 global shader directory")
        end, = unpack_from("<I",raw,q)
        require(q+4<end<=len(raw)-4,"UE4 global shader offset")
        stage,details = _shader(raw,q+4,end,name,platform)
        yield record(i,stage+"Shader",p,name,fields(details))
        p = end
    require(raw[p:]==b"\0"*4,"UE4 global shader trailer")

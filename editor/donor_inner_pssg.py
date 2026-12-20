"""PS3 PSSG assets inside CL3 members and typed STCM2B global records."""
from pathlib import Path
import math
import re
from struct import unpack_from
from donor_gbin import require
from ps3_mesh import tree


_PARENT = re.compile(r"([^#@]+\.(?:dat|cl3))#(0|[1-9][0-9]{0,8})",re.I)
_ID = r"(0|[1-9][0-9]{0,8})"
_MODEL = re.compile(_ID+r"\.pssg(?:@motion/(0|[1-9][0-9]{0,3})\.pssg)?")
_IMAGE = re.compile(_ID+r"\."+_ID+r"\.dds")


def payload(raw,padded=False):
    require(16<=len(raw)<=96<<20 and raw[:4]==b"PSSG","Embedded PSSG header")
    size = 8+unpack_from(">I",raw,4)[0]
    # This STCM writer appends (size % 4) zero bytes inside the value,
    # even when the resulting length still needs outer alignment.
    padding = size%4 if padded else 0
    require(size>=16 and len(raw)==size+padding and not any(raw[size:]),"Embedded PSSG size")
    return raw[:size]


def rows(raw,number,title,offset,*,padded=False):
    data = payload(raw,padded)
    nodes = tree(data)
    def row(kind,key,heading,detail):
        return dict(kind=kind,key=str(key),offset=offset,text=heading,
                    fields=f"{title}   ·   PSSG   ·   0x{offset:X}   ·   {len(data)} B\n{detail}")
    summary = "   ·   ".join(f"{name} × {len(v)}" for name,v in nodes.items() if v)
    yield row("PSSG",number,title,summary)
    for slot,(_,a,_,children) in enumerate(nodes["TEXTURE"]):
        size = sum(len(d[2]) for c in children for d in c[3] if d[0]=="TEXTUREIMAGEBLOCKDATA")
        if not size:
            continue
        heading = f'{title}   ·   [{slot}]   {a["id"]}'
        yield row("PS3_IMAGE",f"{number}.{slot}",heading,
                  f'{a["id"]}   ·   {a["width"]} × {a["height"]}   ·   {a["texelFormat"]}'
                  f'   ·   {size} B   ·   mip × {1+a.get("numberMipMapLevels",0)}')
    if nodes["DATABLOCK"] and nodes["RENDERDATASOURCE"] and nodes["ROOTNODE"]:
        draws = []
        for _,attr,_,children in nodes["RENDERDATASOURCE"]:
            geometry = children[0][1]
            draws.append(f'{attr["id"]}   ·   {geometry["count"]//3} △   ·   {geometry["format"]}')
        for _,attr,_,children in nodes["SHADERINSTANCE"]:
            maps = "   ".join(c[1]["texture"] for c in children if "texture" in c[1])
            draws.append(f'{attr["id"]}   {maps}')
        yield row("PS3_MODEL",number,title,"\n".join(draws))
    if nodes["ANIMATION"]:
        clips = [f'{a["id"]}   ·   {len(c)}' for _,a,_,c in nodes["ANIMATION"]]
        yield row("PS3_MOTION",number,title,"\n".join(clips))
    for _,_,buf,_ in nodes["BINARYDATA"]:
        if buf[:4]==b"FOR4" and buf[8:12]==b"Maya":
            base = data.find(buf)
            require(base>=0,"Maya object")
            yield from maya(buf,offset+base,number)


def maya(buf,base,number):
    """Only scene transforms, cameras and locator nodes. Never read SCRP code."""
    def chunks(start,stop):
        pos = start
        while pos<stop:
            require(pos+8<=stop,"Maya header")
            key,size = unpack_from(">4sI",buf,pos)
            end = pos+8+size
            require(end<=stop,"Maya size")
            yield key,pos+8,end
            pos = (end+3)&~3
        require(pos==stop,"Maya alignment")

    require(len(buf)>=12 and buf[:4]==b"FOR4" and buf[8:12]==b"Maya"
            and unpack_from(">I",buf,4)[0]+8==len(buf),"Maya scene")
    for tag,start,end in chunks(12,len(buf)):
        if tag!=b"FOR4" or end-start<4 or buf[start:start+4] not in (b"XFRM",b"DCAM",b"LOCT"):
            continue
        group = buf[start:start+4].decode("ascii")
        fields = []
        name = ""
        for code,pos,stop in chunks(start+4,end):
            if code==b"CREA":
                require(2<stop-pos<=1024 and buf[stop-1]==0,"Maya name")
                names = buf[pos+1:stop-1].decode("cp932").split("\0")
                name = names[0]
                fields.append("   ←   ".join(names))
            elif code in (b"DBLE",b"DBL3"):
                sep = buf.find(b"\0",pos,stop)
                n = 1 if code==b"DBLE" else 3
                require(pos<sep and sep+2+n*8==stop,"Maya attribute")
                key = buf[pos:sep].decode("ascii")
                values = unpack_from(">"+str(n)+"d",buf,sep+2)
                require(all(math.isfinite(v) for v in values),"Maya numeric attribute")
                fields.append(key+"   "+"   ".join(f"{v:.12g}" for v in values))
        require(name,"Maya node")
        yield dict(key=f"{number}.{start-8}",kind="Maya",offset=base+start-8,
                   text=f"{group}   {name}",fields="\n".join(fields))


def entries(raw,ext):
    if ext=="cl3":
        from donor_cl3 import directory
        files,_ = directory(raw,14)
        for i,m in enumerate(files):
            if m.length>=16 and raw[m.offset:m.offset+4]==b"PSSG":
                yield i,m.name,m.offset,m.length
    else:
        from donor_stcm import Script
        require(ext=="dat" and raw[:6]==b"STCM2B","Embedded STCM source")
        script = Script(raw,"cp932")
        for pos,end,typed in script.global_ranges():
            if typed and raw[pos+16:pos+20]==b"PSSG":
                yield pos,script.symbol(pos),pos+16,end-pos-16


class Set:
    """Expose one object and its own named texture libraries, all in this CPK."""
    game = 14
    archives = {"inner":Path("embedded.cpk")}

    def __init__(self,source,archive,name,index,number):
        require(source.game==14,"Embedded PSSG game")
        match = _PARENT.fullmatch(name)
        require(match and index>=0,"Embedded PSSG parent")
        key,ordinal = match.groups()
        arc, = (k for k,p in source.archives.items() if p.name==archive)
        row = source.table(arc).get(key)
        require(row and row[:2]==(int(ordinal),index) and 0<row[-1]<=96<<20,"Embedded PSSG ID")
        raw = source.read(arc,key)
        require(len(raw)==row[-1],"Embedded PSSG source size")
        ext = key.rsplit(".",1)[-1].lower()
        assets = {k:(title,pos,size) for k,title,pos,size in entries(raw,ext)}
        require(number in assets,"Embedded PSSG member")
        self.table_rows = {}
        self.files = {}
        self.external = {}
        self.source = source
        self.arc = arc
        self.parent = name
        self.archive = archive
        self.index = index
        self.name = f"inner/model.pssg#{number}"
        self.start = assets[number][1]
        def add(path,member):
            title,pos,length = assets[member]
            data = payload(raw[pos:pos+length],ext=="dat")
            self.files[path] = data
            self.table_rows[path] = (member,index,0,len(data),len(data))
        add("inner/model.pssg",number)
        drop = re.fullmatch(r"(DUNGEON_DROP[0-9]{2})_MODEL[0-9]{2}",assets[number][0])
        if ext=="dat" and drop:
            matches = [i for i,a in assets.items() if a[0]==drop[1]+"_TEXTURE"]
            require(len(matches)<=1,"Embedded PSSG texture identity")
            if matches:
                add("inner/tex.pssg",matches[0])
        elif ext=="dat" and re.fullmatch(r"MAP_OBJECT_[A-Z]",assets[number][0]):
            # As for ordinary stage PSSGs, the exact texture ID takes its
            # colour map from the stage library before the local 16px icon.
            zone = re.fullmatch(r"(3D/(?:Battle|Dungeon|World)/[0-9]{4}/)Object/main\.DAT",key)
            if zone:
                for leaf in ("Tex.PSSG","Tex001.PSSG"):
                    path = zone[1]+leaf
                    entry = source.table(arc).get(path)
                    if entry and 0<entry[-1]<=96<<20:
                        alias = "inner/"+leaf.lower()
                        self.external[alias] = path
                        self.table_rows[alias] = entry

    def table(self,arc):
        require(arc=="inner","Embedded PSSG table")
        return self.table_rows

    def read(self,arc,key):
        require(arc=="inner" and key in self.table_rows,"Embedded PSSG file")
        if key in self.files:
            return self.files[key]
        data = self.source.read(self.arc,self.external[key])
        require(len(data)==self.table_rows[key][-1],"PSSG library size")
        return data

    def image_link(self,path):
        file,marker,label = path.rpartition("@texture/")
        key,number = file.rsplit("#",1)
        require(marker and key in self.table_rows and str(self.table_rows[key][0])==number
                and re.fullmatch(r"[0-9]{1,6}\.dds",label),"Embedded PSSG map")
        if key in self.external:
            return f"{self.external[key]}#{number}@texture/{label}",self.table_rows[key][1]
        return f"{self.parent}@image/{number}.{label}",self.index


def image(source,archive,name,index,level,info):
    from donor_legacy_pssg import image as render
    parent,marker,label = name.rpartition("@image/")
    match = _IMAGE.fullmatch(label)
    require(marker and match and 0<=level<16,"Embedded PSSG texture slot")
    group = Set(source,archive,parent,index,int(match[1]))
    return render(group,"embedded.cpk",group.name,index,int(match[2]),level,info)


def selected(source,archive,name,index):
    parent,marker,label = name.rpartition("@model/")
    match = _MODEL.fullmatch(label)
    require(marker and match,"Embedded PSSG model")
    return Set(source,archive,parent,index,int(match[1])), match[2]


def slots(source,archive,name,index):
    from donor_legacy_pssg import scene
    group,take = selected(source,archive,name,index)
    require(take is None,"Embedded PSSG material source")
    materials = scene(group,"embedded.cpk",group.name,index,False)
    for row in materials:
        row["images"] = [group.image_link(path)[0] for path in row["images"]]
    return materials


def model(source,archive,name,index):
    group,take = selected(source,archive,name,index)
    if take is None:
        from donor_legacy_pssg import scene
        result = scene(group,"embedded.cpk",group.name,index,True)
    else:
        from donor_pssg_channels import model as play
        result = play(group,"embedded.cpk",group.name+f"@motion/{take}.pssg",index)
    for mesh in result["meshes"]:
        for part in mesh["parts"]:
            for ref in part.get("sourceMaps",()):
                path,ident = group.image_link(ref["path"])
                ref.update(archive=archive,index=ident,path=path)
    return result


def describe(source,archive,name,index,member=None):
    from donor_pssg_channels import describe as inspect
    group,take = selected(source,archive,name,index)
    require(take is None,"Embedded PSSG animation source")
    result = inspect(group,"embedded.cpk",group.name,index,member)
    result["model"] = name+result["model"][len(group.name):]
    result["skeleton"] = name
    for channel in result["channels"]:
        channel["offset"] += group.start
        if "offsets" in channel:
            channel["offsets"] = [v+group.start for v in channel["offsets"]]
    return result

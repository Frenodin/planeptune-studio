"""Virtual Stars CSH identities for base files and individual Japanese patch archives."""
import re
import struct
from virtual_stars import check,inflate
from virtual_nodes import SIZES
from viir_names import key,model_name,tex_paths,clips


def namespace(i):
    return f"PATCH/JP/{100+i}/" if 1<=i<=14 else ""


def actor(code,face=0):
    base = f"C{code:03}"
    return f"MODEL/CHARA/{base}/"+(f"FA{face:03}/{base}_FA{face:03}" if face else base)


def image_names(name):
    yield name
    if "/TEXTURE/001/" in name:
        for n in range(2,13):
            yield name.replace("/TEXTURE/001/",f"/TEXTURE/{n:03}/")
    if "/MAP/" in name:
        yield re.sub(r"/TEXTURE/\d{3}/","/TEXTURE/",name)
    if name.startswith("RES/DUNGEON/EOD/BG/"):
        yield name.replace("RES/DUNGEON/EOD/BG/","GAME/RES/DUNGEON/EOD/BG/BG/")


def register(source,i):
    from gx_sequences import collect
    archive,rows = source.table(i)
    labels = source.labels
    sequences = {}
    ns = namespace(i)
    paths,actors,refs,sections = set(),set(),set(),set()
    active = None
    with source.path(archive).open("rb") as stream:
        def read(row):
            pos,length,kind,n,_,_ = row
            check(144<length<=32<<20 and n<=32<<20,"descriptor")
            stream.seek(pos)
            return inflate(stream.read(length),b"" if kind=="bin" else kind.encode(),n)

        for j,row in enumerate(rows):
            pos,length,typ,n,address,fmt = row
            if typ=="mdl" and n not in SIZES and j>=2 and rows[j-2][2]=="bin" and rows[j-2][4]==address:
                data = read(rows[j-2])
                stem = model_name(i,data)
                if stem:
                    paths.add(stem)
                    if stem.startswith("RES/DUNGEON/EOD/BG/"):
                        paths.add(stem.replace("RES/DUNGEON/EOD/BG/","GAME/RES/DUNGEON/EOD/BG/BG/"))
                refs.update(tex_paths(i,data))
            elif typ=="mdc":
                for m in re.finditer(rb"((?:PATCH/JP/1\d\d/)?(?:MODEL|GAME|SYSTEM)/[\w/ .-]+)\0",read(row)):
                    name = m[1].decode("ascii").removeprefix(ns)
                    if "/TEXTURE/" in name or "/LUT/" in name:
                        refs.add(name)
            elif typ=="csd" and i in (8,9,10,55,56):
                data = read(row)
                for m in re.finditer(rb"(?:PATCH/JP/1\d\d/)?(MODEL/(?:MAP|ROOM)/\d{4}/\d{3})/",data):
                    sections.add(m[1].decode("ascii"))
            elif typ=="msqp":
                collect(source,i,read(row),sequences)
            elif typ=="csh":
                active = None
                if n>1<<20:
                    continue
                try:
                    names = clips(read(row))
                except ValueError:
                    continue
                first = re.fullmatch(r"_(\w{1,32})_basepose",names[0])
                if first:
                    active = j,first[1],names
            elif typ=="mpk" and active:
                k,code,names = active
                if j-k<=5:
                    source.groups[i,j] = active
                    desc = re.sub(r"[^\w-]","_",names[1] if len(names)>1 else names[0])
                    stem = f"MOTION/{code}/{j:05}_{desc}"
                    labels[i,k] = stem+".csh"
                    labels[i,j] = stem+".mpk"
                active = None
    for name in paths|refs:
        if m:=re.search(r"/CHARA/C(\d{3})/",name):
            actors.add(int(m[1]))
    for (owner,_),(_,code,_) in source.groups.items():
        if owner==i and re.fullmatch(r"C\d{3}",code):
            actors.add(int(code[1:]))
    for code in actors:
        # A costume patch can name the base head in the DAE. Resolve the
        # costume's own key, even when the descriptor omits its exact name.
        paths.update(actor(code,f) for f in (0,1,2))
    if i==1:
        # Only the collision pair was replaced. Its scene remains in archive 055.
        sections.add("MODEL/MAP/1000/050")
    labels.update((pair,path) for pair,path in sequences.items() if path)
    for section in sections:
        j = source.find(i,"cms",key(ns+section+"/collision"))
        if j is not None:
            labels[i,j] = section+"/collision.cms"
            if j>0 and rows[j-1][2]=="bin" and rows[j-1][4]==rows[j][4]:
                labels[i,j-1] = section+"/collision.bin"
        paths.update(section+f"/model{n:03}" for n in range(1,33))
    for stem in sorted(paths):
        address = key(ns+stem)
        j = source.find(i,"mdl",address)
        if j is None or rows[j][3] in SIZES:
            continue
        labels[i,j] = stem+".mdl"
        for k,typ,suffix in ((j-1,"mdc","mdc"),(j-2,"bin","sskk")):
            if k>=0 and rows[k][2]==typ and rows[k][4]==address:
                labels[i,k] = stem+"."+suffix
    for ref in sorted(refs):
        if not ref.startswith(("MODEL/","GAME/","SYSTEM/","RES/")) or set(ref.split("/"))&{"",".",".."}:
            continue
        for path in image_names(ref):
            j = source.find(i,"tex",key(ns+path))
            if j is not None:
                labels[i,j] = path+".dds"
    if i==53:
        for code in (10,20,30,40,510,520,530,540,550,560,570,580):
            index = 1627+code//10-50 if code>=510 else 1623+code//10
            if index<len(rows) and rows[index][2]=="tex":
                labels[i,index] = f"Cards/C{code:03}.tex"

"""External soundtrack files, resolved by the original catalogue row and local ID."""
from collections import defaultdict
import math
from pathlib import PurePosixPath
from struct import unpack_from as read

from donor_gbin import require
from donor_legacy_media_data import _cri, _usm, _xact, _row


class Files:
    def __init__(self, source):
        self.root = source.root
        self.names = {}
        self._structured_paths = defaultdict(list)
        if source.game == 13:
            pairs = ((i,n) for i,n,a,*_ in source.index() if a==n)
        elif source.game == 12:
            pairs = enumerate(source.loose(),source.count)
        else:
            require(source.game == 21,"External media game")
            children = (p for p in (source.root/"finalizedWin64").rglob("*")
                        if p.suffix.lower() in (".usm",".xwb",".xsb",".xgs"))
            pairs = enumerate((p.relative_to(source.root).as_posix() for p in sorted(children)),source.count)
        for i,name in pairs:
            if name.lower().endswith((".usm",".acb",".acf",".awb",".xwb",".xsb",".xgs")):
                self.names[i] = name
                self._structured_paths[name.lower()].append(name)

    def path(self, name):
        require(name in self._structured_paths.get(name.lower(),()),"External media name")
        file = (self.root/name).resolve(strict=True)
        require(file.is_relative_to(self.root) and file.is_file(),"External media location")
        return file


def _xgs(data):
    require(77<=len(data)<=1<<20 and data[:4]==b"XGSF" and
            read("<HH",data,4)==(46,42),"XGS 46/42")
    nc,nv,hc,hv,nr,nd,np = read("<7H",data,19)
    cat,var,ht,ci,vt,vi,ct,nt,rpc,dsp,params = read("<11I",data,33)
    require(nd==np==0 and dsp==params==0xffffffff and cat>=77 and
            cat+10*nc==var and var+13*nv==rpc<=ht and ht+hc*2==ci and
            ci+6*nc==ct<=vt and vt+2*hv==vi and vi+6*nv==nt<=len(data),"XGS ranges")

    def labels(p, count, lo, hi):
        for i in range(count):
            start,following = read("<IH",data,p+6*i)
            require(lo<=start<hi and (following==0xffff or following<count),"XGS label")
            end=data.find(b"\0",start,hi)
            require(end>start,"XGS string")
            yield data[start:end].decode("cp932")

    categories=list(labels(ci,nc,ct,vt))
    variables=list(labels(vi,nv,nt,len(data)))
    yield _row("XGSF","XGS","XACT",0,dict(version=42,tool=46,categories=nc,variables=nv,curves=nr))
    for i,title in enumerate(categories):
        p=cat+10*i
        maximum,fadeIn,fadeOut,flags,parent,volume,state=read("<BHHBhBB",data,p)
        require(-1<=parent<nc,"XGS category")
        yield _row(i,"Category",title,p,dict(maximum=maximum,fadeIn=fadeIn,fadeOut=fadeOut,
                   flags=flags,parent=categories[parent] if parent>=0 else None,volumeCode=volume,state=state))
    for i,title in enumerate(variables):
        p=var+13*i
        flags,initial,low,high=read("<Bfff",data,p)
        require(all(math.isfinite(x) for x in (initial,low,high)) and low<=initial<=high,"XGS variable")
        yield _row(i,"Variable",title,p,dict(flags=flags,initial=initial,minimum=low,maximum=high))
    p=rpc
    for i in range(nr):
        require(p+5<=ht,"XGS curve")
        v,count,parameter=read("<HBH",data,p)
        require(v<nv and count>0 and p+5+9*count<=ht,"XGS control points")
        keys=[read("<ffB",data,p+5+9*j) for j in range(count)]
        require(all(math.isfinite(x) and math.isfinite(y) for x,y,_ in keys),"XGS curve value")
        yield _row(i,"RPC",variables[v],p,dict(parameter=parameter,keys=keys))
        p+=5+9*count
    require(p==ht,"XGS trailing data")


def _video(path):
    # Some releases label both Bink 2 and CRI movies .usm.
    with path.open("rb") as f:
        header=f.read(48)
        if header[:4]==b"CRID":
            return _usm(path)
        require(len(header)==48 and header[:4]==b"KB2j","Movie header")
        size,n,largest,allocated,w,h,num,den,flags,m,extra=read("<11I",header,4)
        require(size+8==path.stat().st_size and 0<n<=100000 and n==allocated and
                0<w<=16384 and 0<h<=16384 and num>0 and den>0 and m<=32,"KB2 dimensions")
        tracks=f.read(12*m)
        table=f.read(4*(n+1))
        require(len(tracks)==12*m and len(table)==4*(n+1),"KB2 index")
        offset=f.tell()
    index=read(f"<{n+1}I",table)
    positions=[v&~1 for v in index]
    lengths=[b-a for a,b in zip(positions,positions[1:])]
    require(positions[0]==offset and positions[-1]==size+8 and
            min(lengths)>0 and max(lengths)==largest,"KB2 boundaries")
    frames=[i for i in range(n) if index[i]&1]
    result=[_row("KB2j","Bink 2",f"{w} × {h} · {num/den:.4g} fps",0,dict(
        format="KB2j",width=w,height=h,frames=n,fps=[num,den],seconds=n*den/num,
        audio=m,largestFrame=largest,keyFrames=len(frames),flags=flags,extra=extra))]
    for i in range(m):
        rate,fmt=read("<HH",tracks,4*(m+i))
        code=read("<I",tracks,4*(2*m+i))[0]
        result.append(_row(code,"Audio",f"#{code} · {rate} Hz",48+4*(m+i),
                           dict(rate=rate,flags=fmt,track=code,buffer=read("<I",tracks,4*i)[0])))
    # A long video may contain more frames than the editor can display as rows.
    for i in range(0,n,64):
        end=min(i+64,n)
        result.append(_row(i,"Frames",f"{i}…{end-1}  ·  {i*den/num:.3f} s",positions[i],dict(
            firstFrame=i,offsets=positions[i:end],sizes=lengths[i:end],
            keyFrames=[j for j in range(i,end) if index[j]&1])))
    return result


def data_rows(source,archive,name,index):
    files=getattr(source,"_loose_media",None)
    if files is None:
        files=source._loose_media=Files(source)
    require(name==archive and files.names.get(index)==name,"External media identity")
    path=files.path(name)
    suffix=PurePosixPath(name).suffix.lower()
    if suffix==".usm":
        return _video(path)
    if suffix==".xgs":
        require(path.stat().st_size<=1<<20,"XGS size")
        return _xgs(path.read_bytes())
    if suffix in (".xsb",".xwb"):
        return _xact(files,path,name)
    return _cri(files,path,name)

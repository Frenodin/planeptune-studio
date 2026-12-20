"""PS3 CO3 sprite banks. Keep atlas, frame holds and polygon streams separately."""
from struct import unpack_from
import numpy as np
from PIL import Image
from donor_gbin import require


def label(data):
    return data.partition(b"\0")[0].decode("cp932")


class Sprite:
    def __init__(self,raw):
        require(88<=len(raw)<=64<<20,"CO3 size")
        head,magic,version,res,count,span,images,length,maximum = unpack_from(">I4s7I",raw)
        at = head+span
        require((head,magic,version,res,images)==(36,b"CO3C",1,0,1)
                and 0<count<=4096 and 3<=maximum<=65536 and at%16==0
                and length>=52 and at+length==len(raw),"CO3 header")
        tag = unpack_from(">I4s3I",raw,at)
        n,empty,fmt,w,h,colors,x,y = unpack_from(">8I",raw,at+20)
        require(tag==(20,b"COTR",0,1,0) and n+52==length and empty==x==y==0
                and (fmt,colors) in ((1,16),(2,256))
                and 0<w<=8192 and 0<h<=8192 and w*h<=16<<20 and
                2*(n-4*colors)==fmt*w*h,"COTR image")
        self.raw,self.at,self.w,self.h,self.colors = raw,at,w,h,colors
        self.banks = []
        self.frames = []
        self.polygons = 0
        pos = head
        for i in range(count):
            require(pos+36<=at,"CO3 bank")
            size,name,active,flag,m = unpack_from(">I20s3I",raw,pos)
            require(active==int(m>0) and flag in (0,1) and 36+32*m<=size<=at-pos
                    and len(self.frames)+m<4096,"CO3 sequences")
            cursor = pos+36
            bank = []
            for j in range(m):
                require(cursor+32<=pos+size,"CO3 frame")
                block,title,hold,mode,k = unpack_from(">I16s3I",raw,cursor)
                require(mode==0 and 0<hold<=65536 and 0<k<=4096 and
                        32+64*k<=block<=pos+size-cursor and self.polygons+k<=32768,"CO3 frame size")
                self.polygons += k
                draw = cursor+32
                shapes = []
                for _ in range(k):
                    require(draw+64<=cursor+block,"CO3 polygon")
                    extent,marker,part,a,b,c,kind,tri,stride,flags,v,zero = unpack_from(">II20s9I",raw,draw)
                    require((marker,a,b,c,stride,flags,zero)==(1,1,0,0,32,324,0)
                            and kind in (5,6) and 3<=v==tri+2<=maximum
                            and extent==64+32*v and draw+extent<=cursor+block,"CO3 vertices")
                    points = np.frombuffer(raw,">f4",8*v,draw+64).reshape(v,8)
                    require(np.isfinite(points).all() and np.abs(points[:,:6]).max()<=65536
                            and points[:,6:].min()>=0 and points[:,6:].max()<=1,"CO3 positions")
                    shapes.append((draw,label(part),kind,points))
                    draw += extent
                require(draw==cursor+block,"CO3 polygon end")
                bank.append(len(self.frames))
                self.frames.append((i,j,cursor,label(title),hold,shapes))
                cursor += block
            require(cursor==pos+size,"CO3 bank end")
            self.banks.append((pos,label(name),flag,bank))
            pos += size
        require((pos+15)&~15==at and not any(raw[pos:at]),"CO3 texture alignment")

    def atlas(self):
        palette = np.frombuffer(self.raw,"u1",self.colors*4,self.at+52).reshape(-1,4)
        indices = np.frombuffer(self.raw,"u1",offset=self.at+52+self.colors*4)
        if self.colors==16:
            indices = np.column_stack((indices>>4,indices&15))
        return palette[indices.reshape(self.h,self.w)]

    def rows(self):
        codec = "P4" if self.colors==16 else "P8"
        title = f"COTR   ·   {self.w} × {self.h}   ·   {codec}"
        yield dict(key="0",kind="CO3_ATLAS",page=0,offset=self.at,text=title,
                   fields=f"{title}\nRGBA × {self.colors}\nCO3C × {len(self.banks)}")
        for i,(pos,name,flag,bank) in enumerate(self.banks):
            title = f"[{i}]   {name}"
            total = sum(self.frames[v][4] for v in bank)
            yield dict(key=str(i),kind="CO3_BANK",offset=pos,text=title,
                       fields=f"{title}\n× {len(bank)}   ·   Σ {total}   ·   flag {flag}")
            start = 0
            for index in bank:
                _,j,at,sequence,hold,shapes = self.frames[index]
                caption = f"{title}   ·   [{j}]   {sequence}"
                timing = f"{start}…{start+hold-1}   ·   × {hold}"
                yield dict(key=f"{i}.{j}",kind="CO3_FRAME",offset=at,page=index+1,text=caption,
                           fields=f"{caption}\n{timing}\nPolygon × {len(shapes)}")
                for k,(off,label_,kind,points) in enumerate(shapes):
                    topology = "Strip" if kind==5 else "Fan"
                    values = "\n".join("   ".join(f"{v:.9g}" for v in point) for point in points)
                    yield dict(key=f"{i}.{j}.{k}",kind="CO3_POLYGON",offset=off,page=index+1,
                               text=f"{caption}   ·   [{k}]   {label_}",
                               fields=f"{timing}\n{topology}   ·   {len(points)-2} △\n"
                                      "X   Y   [2]   [3]   [4]   [5]   U   V\n"+values)
                start += hold

    def frame(self,index,atlas):
        bank,_,_,_,_,shapes = self.frames[index]
        # All frames of a bank use one canvas, preserving the original pivot.
        groups = [shape[3][:,:2] for v in self.banks[bank][3] for shape in self.frames[v][5]]
        low = np.floor(np.min([p.min(0) for p in groups],0)).astype(int)
        high = np.ceil(np.max([p.max(0) for p in groups],0)).astype(int)
        w,h = (int(v) for v in high-low)
        require(0<w<=4096 and 0<h<=4096 and w*h<=4<<20,"CO3 canvas")
        image = Image.new("RGBA",(w,h))
        work = 0
        for _,_,kind,points in shapes:
            xy = points[:,:2].astype(float)-low
            xmin,ymin = np.floor(xy.min(0)).astype(int)
            xmax,ymax = np.ceil(xy.max(0)).astype(int)
            work += (xmax-xmin)*(ymax-ymin)
            require(work<=32<<20,"CO3 layers")
            if xmin==xmax or ymin==ymax:
                continue
            pixels = np.zeros((ymax-ymin,xmax-xmin,4),dtype="u1")
            # Sample UV at pixel centres. Intrinsic palette alpha is preserved
            # across a shared edge by composing a polygon only once.
            for j in range(2,len(points)):
                face = [0 if kind==6 else j-2,j-1,j]
                tri = xy[face]
                a,b,c = tri
                d,e = b-a,c-a
                det = d[0]*e[1]-d[1]*e[0]
                if abs(det)<1.e-10:
                    continue
                x0,y0 = np.floor(tri.min(0)).astype(int)
                x1,y1 = np.ceil(tri.max(0)).astype(int)
                work += (x1-x0)*(y1-y0)
                require(work<=32<<20 and (x1-x0)*(y1-y0)<=1<<20,"CO3 draw")
                x = np.arange(x0,x1)[None,:]+.5-a[0]
                y = np.arange(y0,y1)[:,None]+.5-a[1]
                s,t = (x*e[1]-y*e[0])/det,(y*d[0]-x*d[1])/det
                rows,cols = np.nonzero((s>=-1.e-7)&(t>=-1.e-7)&(s+t<=1+1.e-7))
                s,t = s[rows,cols],t[rows,cols]
                uv = points[face,6:].astype(float)
                coords = uv[0]+s[:,None]*(uv[1]-uv[0])+t[:,None]*(uv[2]-uv[0])
                u,v = (coords*(self.w,self.h)).astype(int).T
                pixels[rows+y0-ymin,cols+x0-xmin] = atlas[v.clip(0,self.h-1),u.clip(0,self.w-1)]
            image.alpha_composite(Image.fromarray(pixels),(int(xmin),int(ymin)))
        return image

    def image(self,page,info):
        require(0<=page<=len(self.frames),"CO3 page")
        palette = "P4" if self.colors==16 else "P8"
        codec = f"CO3 · {palette} · RGBA"
        atlas = self.atlas()
        if page:
            i,j,_,title,hold,_ = self.frames[page-1]
            codec += f" · [{i}] {self.banks[i][1]} · [{j}] {title} × {hold}"
            image = self.frame(page-1,atlas)
        else:
            image = Image.fromarray(atlas)
        if info is not None:
            info.update(levels=1,layers=len(self.frames)+1,layer=page,codec=codec)
        return image


def image(source,archive,name,index,level,info,layer=0):
    from donor_model import ism_source
    require(source.game==14 and name.partition("#")[0].lower().endswith(".co3")
            and level==0,"CO3 source")
    file, = (p for p in source.archives.values() if p.name==archive)
    stat = file.stat()
    identity = archive,name,index,stat.st_size,stat.st_mtime_ns
    cached = getattr(source,"_co3",None)
    if cached is None or cached[0]!=identity:
        source._co3 = None
        cached = source._co3 = identity,Sprite(ism_source(source,archive,name,index)[0])
    return cached[1].image(layer,info)

"""VII and VIIR MPD world-map nodes, adjacency lists and piecewise cubic routes."""
import math
import struct
from donor_gbin import require
from editor_text import tr


def xy(point):
    return f"{point[0]:.9g}, {point[1]:.9g}"


def row(tag,key,offset,text,*lines):
    return dict(kind="MPD_"+tag,key=f"{tag}.{key}",offset=offset,text=text,
                fields="\n".join(lines)+f"\n0x{offset:X}")


class Map:
    def __init__(self,raw):
        require(36<=len(raw)<=4<<20,"MPD size")
        tag,version,w,h,n,m,edges,adj_bytes,curve_bytes=struct.unpack_from("<4sI2f5I",raw)
        require(tag==b"MPD\0" and version==0 and 64<=w<=4096 and 64<=h<=4096
                and w.is_integer() and h.is_integer(),"MPD header")
        self.size=int(w),int(h)
        self.node_start=p=36+16*n
        self.edge_start=q=p+28*m
        self.adj_start=r=q+12*edges
        pos=r+adj_bytes
        require(n<=4096 and 0<m<=4096 and 0<edges<=8192 and adj_bytes==8*edges
                and pos+curve_bytes==len(raw),"MPD sections")
        self.markers=list(struct.iter_unpack("<I3f",raw[36:p]))
        self.nodes=list(struct.iter_unpack("<IBBHBHB2f2I",raw[p:q]))
        self.edges=list(struct.iter_unpack("<4HI",raw[q:r]))
        self.adj=list(struct.iter_unpack("<HH",raw[r:pos]))
        for _,x,y,scale in self.markers:
            require(abs(x)<=w and abs(y)<=h and math.isfinite(scale),"MPD marker")
        seen=set()
        actual=[[] for _ in self.nodes]
        self.curves={}
        for i,(a,b,_,_,offset) in enumerate(self.edges):
            require(a<m and b<m and a!=b,"MPD edge")
            actual[a].append((b,i))
            actual[b].append((a,i))
            if offset:
                require(offset==pos and pos+4<=len(raw),"MPD spline offset")
                count,=struct.unpack_from("<I",raw,pos)
                stride=count+2
                pos+=4
                end=pos+36*stride
                require(1<=count<=256 and end<=len(raw),"MPD spline span")
                # Four arrays have the same allocated stride. Only n+1
                # points, n coefficients per power and n+1 lengths are used.
                coeff=[]
                for power in range(4):
                    total=count+(power==0)
                    values=list(struct.iter_unpack("<2f",raw[pos:pos+8*total]))
                    require(all(abs(x)<=65536 and abs(y)<=65536 for x,y in values),"MPD spline value")
                    coeff.append(values)
                    pos+=8*stride
                lengths=struct.unpack_from(f"<{count+1}f",raw,pos)
                require(all(0<x<=1e7 for x in lengths) and abs(lengths[0]-sum(lengths[1:]))<.01,
                        "MPD spline lengths")
                require(coeff[0][0]==self.nodes[a][7:9] and coeff[0][-1]==self.nodes[b][7:9],
                        "MPD endpoints")
                for k in range(count):
                    for axis in (0,1):
                        require(abs(sum(power[k][axis] for power in coeff)-coeff[0][k+1][axis])<.001,
                                "MPD spline knot")
                self.curves[i]=coeff,lengths
                pos=end
        require(pos==len(raw),"MPD end")
        pos=0
        for i,(ident,_,_,_,degree,start,_,x,y,_,_) in enumerate(self.nodes):
            require(ident not in seen and abs(x)<=w and abs(y)<=h,"MPD node")
            seen.add(ident)
            require(start==pos and degree==len(actual[i]) and
                    self.adj[start:start+degree]==actual[i],"MPD adjacency")
            pos+=degree
        require(pos==len(self.adj),"MPD adjacency count")

    def rows(self):
        yield row("MAP",0,0,"MPD   ·   %d × %d"%self.size,
                  f"{len(self.nodes)} nodes   ·   {len(self.edges)} edges",
                  f"{len(self.curves)} splines   ·   {len(self.markers)} markers")
        for i,(kind,x,y,scale) in enumerate(self.markers):
            yield row("MARKER",i,36+16*i,f"[{i}]   ·   F{kind:03}",f"XY   {xy((x,y))}",f"× {scale:.9g}")
        for i,(ident,typ,sub,target,degree,start,flag,x,y,a,b) in enumerate(self.nodes):
            links=[f"#{self.nodes[k][0]}   ·   E{edge}" for k,edge in self.adj[start:start+degree]]
            yield row("NODE",i,self.node_start+28*i,f"#{ident}   ·   {target}",f"XY   {xy((x,y))}",
                      f"[{i}]   ·   {typ}, {sub}, {target}   ·   {flag}, {a}, {b}",
                      f"0x{self.adj_start+4*start:X}   ·   {degree}",*links)
        for i,(a,b,f,g,p) in enumerate(self.edges):
            title=f"E{i}   ·   #{self.nodes[a][0]} ↔ #{self.nodes[b][0]}"
            curve=self.curves.get(i)
            lengths=curve[1] if curve else None
            yield row("EDGE",i,self.edge_start+12*i,title,f"[{a}] ↔ [{b}]   ·   {f}, {g}",
                      f"0x{p:X}   ·   {len(lengths)-1}   ·   Σ {lengths[0]:.9g}" if curve
                      else tr("Без сплайна","No spline"))
            if curve:
                coeff,_=curve
                for j,total in enumerate(lengths[1:]):
                    yield row("CUBIC",f"{i}.{j}",p+4+8*j,f"{title}   ·   [{j}]",
                              *(f"c{k}   {xy(v[j])}" for k,v in enumerate(coeff)),
                              f"→   {xy(coeff[0][j+1])}",f"Δ   {total:.9g}")

    def path(self,i):
        coeff,lengths=self.curves[i]
        for j in range(len(lengths)-1):
            a,b,c,d=(v[j] for v in coeff)
            for k in range(24):
                t=k/24
                yield tuple(a[u]+t*(b[u]+t*(c[u]+t*d[u])) for u in (0,1))
        yield coeff[0][-1]

    def render(self,background=None):
        """Draw true cubics and distinguish graph-only links with dashes."""
        from PIL import Image,ImageDraw,ImageFont
        w,h=self.size
        navy="#0c172d"
        cyan="#55dced"
        amber="#ffd173"
        if background is not None:
            require(background.size==self.size,"MPD artwork size")
            canvas=background.convert("RGBA")
        else:
            canvas=Image.new("RGBA",self.size,navy)
        draw=ImageDraw.Draw(canvas)
        font=ImageFont.load_default(size=42)

        def pos(p):
            return round(w/2+p[0]),round(h/2+p[1])

        for i,(a,b,_,_,_) in enumerate(self.edges):
            if i in self.curves:
                chain=[pos(v) for v in self.path(i)]
                draw.line(chain,navy,width=19,joint="curve")
                draw.line(chain,cyan,width=10,joint="curve")
            else:
                x,y=pos(self.nodes[a][7:9])
                u,v=pos(self.nodes[b][7:9])
                n=max(1,round(math.hypot(u-x,v-y)/39))
                for j in range(n):
                    dash=[(round(x+(u-x)*t/n),round(y+(v-y)*t/n)) for t in (j,j+.6)]
                    draw.line(dash,navy,width=19)
                    draw.line(dash,amber,width=10)
        for kind,x,y,_ in self.markers:
            a,b=pos((x,y))
            draw.ellipse((a-11,b-11,a+11,b+11),fill=amber,outline=navy,width=4)
        labels=[]
        for node in self.nodes:
            x,y=pos(node[7:9])
            label=str(node[0])
            r=max(33,math.ceil(draw.textlength(label,font=font)/2)+12)
            # Centre the label where possible. If two labels would overlap,
            # keep a dot at the true location and move only the second label.
            for dx,dy in ((0,0),(0,76),(0,-76),(116,0),(-116,0),(116,76),(-116,76),(0,152)):
                a,b=x+dx,y+dy
                box=a-r,b-31,a+r,b+31
                if all(box[0]>u+4 or box[2]<s-4 or box[1]>v+4 or box[3]<t-4 for s,t,u,v in labels):
                    break
            labels.append(box)
            if dx or dy:
                draw.line([(x,y),(a,b)],"white",width=4)
                draw.ellipse((x-6,y-6,x+6,y+6),fill="white")
            draw.rounded_rectangle(box,radius=23,fill=navy,outline=amber if node[1] else "white",width=5)
            draw.text((a,b),label,font=font,anchor="mm",fill="white")
        return canvas


def read(source,archive,name,index):
    if source.game==4:
        entry=source.choose(name,archive)
        require(entry.index==index and entry.name==name and entry.archive==archive
                and name.endswith(".mpd") and 0<entry.size<=4<<20,"VII MPD identity")
        obj=Map(source.read(entry))
        partner=name.rsplit("/",1)[0]+"/texture.tid"
        if not name.endswith("/data.mpd") or partner not in source.entries:
            return obj,None
        row=source.choose(partner,archive)
        if row.archive!=archive or not 0<row.size<=32<<20:
            return obj,None
        from megadimension import tid
        return obj,lambda:tid(source.read(row))
    require(source.game==21,"MPD source")
    i,j,k=source.resolve(archive,name,index,("mpd",))
    require(k is None,"VIIR MPD member")
    obj=Map(source.read(i,j,"mpd"))
    from viir_names import key
    path=source.entry(i,j)[1][-2]
    # Replace the known leaf 'data' in this CSH resource ID. Both the
    # minimap and full texture must exist in the same archive.
    def sibling(leaf):
        address=((path-key("data"))*37**(len(leaf)-4)+key(leaf))&0xffffffff
        return source.find(i,"tex",address)
    mini,picture=sibling("mini"),sibling("texture")
    if mini is None or picture is None:
        return obj,None
    from viir_image import texture
    return obj,lambda:texture(source.read(i,picture,"tex"))


def image(source,archive,name,index,level=0,info=None,layer=0):
    require(level==0 and layer in (0,1),"MPD level")
    obj,background=read(source,archive,name,index)
    require(not layer or background is not None,"MPD artwork")
    if info is not None:
        title=tr("Маршруты поверх карты","Map overlay") if layer else tr("Схема маршрутов","Route diagram")
        info.update(levels=1,layers=1+int(background is not None),layer=layer,codec=f"MPD · {title}")
    return obj.render(background() if layer else None)

"""Inspect serialized Super Neptunia RPG canvases without running UI scripts.

Root canvases are reflowed at their saved CanvasScaler reference size. Large
inactive submenu branches become separate cells to keep their controls visible.
Only text and pictures actually stored in the scene are reconstructed.
"""
from collections import defaultdict
import io
import re
from struct import unpack_from
import numpy as np
from PIL import Image,ImageDraw,ImageFont
from donor_legacy_layout import layout,add,markers
from super_rpg import check,sprite
from super_rpg_atlas import payload
from super_rpg_data import _class,_string
from super_rpg_world import nodes,_encode,_mesh,_spine


_GRAPHICS={"Image","Text","RawImage","SkeletonGraphic"}


def _xy(v):
    return np.array([v.x,v.y])


def _tint(data):
    return tuple(int(np.clip(round(x*255),0,255)) for x in unpack_from("<4f",data,12))


def _quad(size,pivot,border=None,fill=None):
    """Unity Image corners, including the fixed edges of sliced panels."""
    w,h=size
    x,y=[0.,w],[0.,h]
    u,v=[0.,1.],[1.,0.]
    if border is not None:
        tw,th,l,b,r,t=border
        sx=min(1.,w/max(1.,l+r))
        sy=min(1.,h/max(1.,b+t))
        x,y=[0.,l*sx,w-r*sx,w],[0.,b*sy,h-t*sy,h]
        u,v=[0.,l/tw,1.-r/tw,1.],[1.,1.-b/th,t/th,0.]
    elif fill is not None:
        mode,direction,amount=fill
        if mode==0:
            i=0 if direction else 1
            u[i]=1.-amount if direction else amount
            x[i]=u[i]*w
        if mode==1:
            i=0 if direction else 1
            v[i]=amount if direction else 1.-amount
            y[i]=(1.-v[i])*h
    p=np.asarray([[a,b,0.] for b in y for a in x])
    p[:,:2]-=pivot*size
    uv=np.asarray([[a,b] for b in v for a in u])
    n=len(x)
    triangles=[]
    for j in range(len(y)-1):
        for i in range(len(x)-1):
            k=i+j*n
            triangles.extend([[k,k+1,k+n+1],[k,k+n+1,k+n]])
    return _mesh(p,uv,{0:np.asarray(triangles)})


def _font(source,ref,em):
    if ref is not None:
        if not hasattr(source,"_ui_fonts"):source._ui_fonts={}
        if ref not in source._ui_fonts:
            obj=source.obj(*ref)
            check(obj.type.name=="Font" and obj.byte_size<=32<<20,"canvas font")
            source._ui_fonts[ref]=bytes(obj.read().m_FontData)
        raw=source._ui_fonts[ref]
        if raw:return ImageFont.truetype(io.BytesIO(raw),em)
    # Unity's default Arial is an engine resource, absent from the archives.
    try:return ImageFont.truetype("arial.ttf",em)
    except OSError:return ImageFont.load_default(size=em)


def _text(source,ref,raw,size):
    em,style,fit,lo,hi,align,_,rich,wrap,overflow,spacing=unpack_from("<10if",raw,176)
    _,value=_string(raw,220)
    if rich:value=re.sub(r"</?(?:color|b|i|size|material|quad)(?:=[^>]+)?>","",value,flags=re.I)
    if not value.strip():return
    check(0<=align<=8 and len(value)<=8192 and 0<=em<=1024,"canvas text")
    em=max(1,min(256,em or 14))
    font=_font(source,ref,em)
    width,height=np.maximum(1,np.rint(size)).astype(int)
    width=int(min(3072,width));height=int(min(2048,height))
    if fit and lo<hi:
        trial=min(256,max(1,hi))
        while trial>max(1,lo):
            font=_font(source,ref,trial)
            if trial<=height and max((font.getlength(line) for line in value.splitlines()),default=0)<=width:break
            trial-=max(1,trial//8)
        em=trial
        font=_font(source,ref,em)
    lines=[]
    for line in value.replace("\r","").split("\n"):
        if not wrap and font.getlength(line)>width:
            current=""
            for word in line.split(" "):
                next_line=(current+" "+word).strip()
                if current and font.getlength(next_line)>width:
                    lines.append(current)
                    current=word
                else:current=next_line
            lines.append(current)
        else:lines.append(line)
    layers="\n".join(lines)
    pic=Image.new("RGBA",(width,height))
    draw=ImageDraw.Draw(pic)
    opts=dict(font=font,align=("left","center","right")[align%3],spacing=max(0,round((spacing-1)*em)))
    l,t,r,b=draw.multiline_textbbox((0,0),layers,**opts)
    x=(width-r+l)*(align%3)/2-l
    y=(height-b+t)*(align//3)/2-t
    draw.multiline_text((x,y),layers,fill=_tint(raw),**opts)
    return pic


def _graphic(source,ref,raw):
    from super_rpg_model import skeleton
    data=payload(source.obj(*ref))
    n=unpack_from("<I",data)[0]
    check(1<=n<=16,"SkeletonGraphic atlas")
    scale,index,ident=unpack_from("<fiq",data,4+n*12)
    text=source.ref(ref[0],index,ident)
    pos,skin=_string(raw,176)
    _,clip=_string(raw,pos+8)
    rig=skeleton(source,source.by_id(*text))
    images={}
    picture=_spine(source,rig,scale*100,skin,clip,images)
    if picture:return *picture,images


def _image(source,ref,raw,size,pivot):
    kind,preserve,center,mode,amount,clockwise,direction=unpack_from("<4if2i",raw,176)
    tint=_tint(raw)
    if not tint[3]:return
    border=fill=None
    if ref:
        obj=source.obj(*ref)
        check(obj.type.name=="Sprite","canvas sprite")
        item=obj.read()
        if item.m_RD.texture.path_id:pic=sprite(source,ref[0],obj)
        else:pic=Image.new("RGBA",(2,2),"white")
        if kind==1:
            b=item.m_Border
            if b.x or b.y or b.z or b.w:border=(*pic.size,b.x,b.y,b.z,b.w)
        if preserve and kind in (0,3):
            size=np.asarray(pic.size)*min(size/np.asarray(pic.size))
    else:pic=Image.new("RGBA",(2,2),"white")
    if kind==3 and mode in (0,1):fill=mode,direction,float(np.clip(amount,0,1))
    return _quad(size,pivot,border,fill),_encode(pic.convert("RGBA"),tint)


class Canvas:
    def __init__(self,source,arc,name):
        from map_detail import matrices
        check(source.scenes.get(arc)==name and name.startswith("data/scenes/"),"canvas scene")
        self.source,self.arc,self.name=source,arc,name
        env=source.open(arc).assets[0]
        self.objects=env.objects
        self.world=nodes(env.objects)
        self.external=[arc]+[e.name for e in env.externals]
        self.labels={}
        self.ui=defaultdict(list)
        self.panels=defaultdict(list)
        self.parents={}
        self.positions={}
        self.sizes={}
        self.pivots={}
        self.transforms={}
        self.cameras=[]
        scales={}
        classes={}
        for obj in self.objects.values():
            kind=obj.type.name
            if kind=="Camera":
                self.cameras.append(obj.read().m_GameObject.path_id)
            elif kind in ("Transform","RectTransform"):
                t=obj.read()
                game=t.m_GameObject.path_id
                self.transforms[game]=t
                self.parents[game]=self.world[game][1]
            elif kind=="GameObject":
                item=obj.read()
                self.labels[obj.path_id]=item.m_Name,bool(item.m_IsActive)
            elif kind=="MonoBehaviour":
                item=obj.read(check_read=False)
                game=item.m_GameObject.path_id
                if not game:continue
                ptr=item.m_Script
                key=ptr.file_id,ptr.path_id
                if key not in classes:classes[key]=_class(source,arc,obj)
                tag=classes[key]
                if tag=="CanvasScaler":
                    mode,=unpack_from("<I",payload(obj))
                    dimensions=unpack_from("<2f",payload(obj),12)
                    scales[game]=np.array(dimensions if mode else (1920.,1080.))
                if tag=="CinemachineVirtualCamera":self.cameras.append(game)
                if tag in _GRAPHICS or tag in ("Button","Toggle","Slider","Dropdown","InputField"):
                    self.ui[game].append((tag,obj,bool(item.m_Enabled)))
        children={g:[self.objects[t.path_id].read().m_GameObject.path_id for t in transform.m_Children]
                  for g,transform in self.transforms.items()}
        count={}
        def measure(g):
            count[g]=sum(tag in _GRAPHICS for tag,_,_ in self.ui[g])+sum(measure(c) for c in children[g])
            return count[g]
        def place(g,group):
            parent=self.parents[g]
            t=self.transforms[g]
            pivot=_xy(t.m_Pivot) if hasattr(t,"m_Pivot") else np.array([.5,.5])
            self.pivots[g]=pivot
            label,on=self.labels[g]
            if g in scales:
                group=g
                size=scales[g]
                mat=np.eye(4)
                mat[:2,3]=(pivot-.5)*size
            elif parent and hasattr(t,"m_AnchorMin"):
                pl=self.sizes[parent]
                low=_xy(t.m_AnchorMin)
                spread=_xy(t.m_AnchorMax)-low
                size=_xy(t.m_SizeDelta)+spread*pl
                x,y=_xy(t.m_AnchoredPosition)+pl*(low+spread*pivot-self.pivots[parent])
                scale=t.m_LocalScale
                q=t.m_LocalRotation
                row=np.array([[q.x,q.y,q.z,q.w,x,y,0.,scale.x,scale.y,scale.z]])
                mat=self.positions[parent]@matrices(row)[0]
            else:
                size=np.zeros(2)
                mat=self.world[g][3].copy()
            check(np.isfinite(size).all() and np.isfinite(mat).all(),"canvas placement")
            self.sizes[g]=size
            self.positions[g]=mat
            # A hidden submenu can contain hundreds of independently authored
            # buttons. Split whole screens, not individual toggle states.
            if (not on and count[g]>=8) or (count[g]>=35 and parent and self.labels[parent][0]=="Screens"):
                group=g
            if self.ui[g]:self.panels[group].append(g)
            for child in children[g]:place(child,group)
        for g,p in self.parents.items():
            if not p:
                measure(g)
                place(g,g)
        self.panels={k:v for k,v in self.panels.items()
                     if any(tag in _GRAPHICS for g in v for tag,_,_ in self.ui[g])}
        if self.cameras or not self.panels:self.panels[0]=[]
        check(0<len(self.panels)<=128,"canvas pages")

    def ref(self,raw):
        file_id,path_id=unpack_from("<iq",raw,164)
        if not path_id:return
        check(0<=file_id<len(self.external),"canvas pointer")
        target=self.external[file_id]
        if target in self.source.archives:return target,path_id
        check(target=="unity default resources","canvas external")

    def page(self,group):
        title=self.labels[group][0] if group else "Nodes"
        data=layout(int(self.arc[5:]),self.name+"#"+str(group))
        meta=dict(app=self.source.app,source=self.name+" · "+title,missing=[],skipped=[],
                  _noVisualCollision=True,uiRoot=group)
        meta["titleRu"]=f"{group:04} · "+("Панель "+title if group else "Узлы сцены")
        meta["titleEn"]=f"{group:04} · "+("Panel "+title if group else "Scene nodes")
        objects=[]
        images={}
        def register(key,raw):
            if key not in images:images[key]=raw
            return key
        if not group:
            ids=list(self.cameras)
            ids.extend(g for g,p in self.parents.items()
                       if not p and (not self.cameras or self.labels[g][0].endswith("Controller")))
            for g,p in self.parents.items():
                if p and "Formation" in self.labels[p][0] and not hasattr(self.transforms[g],"m_Pivot"):
                    ids.append(g)
            for g in dict.fromkeys(ids):
                label=self.labels[g][0]
                add(data,20,g,label,self.world[g][3][:3,3],tag="Camera" if g in self.cameras else "Node")
        for game in self.panels[group]:
            label=self.labels[game][0]
            pivot=self.pivots[game]
            size=self.sizes[game].copy()
            mat=self.positions[game]
            for tag,obj,enabled in self.ui[game]:
                if tag not in _GRAPHICS:
                    add(data,20,obj.path_id,tag+" · "+label,mat[:3,3]*.01,tag=tag,
                        fields=dict(gameObject=game,enabled=enabled,active=self.world[game][2]))
                    continue
                raw=payload(obj)
                ref=self.ref(raw)
                if tag=="RawImage":
                    # A map RenderTexture has no stored pixels in this scene.
                    meta["skipped"].append([game,label+" · RenderTexture"])
                    continue
                if tag=="SkeletonGraphic":
                    if ref is None:
                        meta["skipped"].append([game,label+" · dynamic skeleton"])
                        continue
                    result=_graphic(self.source,ref,raw)
                    if not result:continue
                    view,bindings,textures=result
                    materials={k:register(f"spine_{r[0]}_{r[1]}.png",textures[r]) for k,r in bindings.items()}
                elif tag=="Text":
                    _,text=_string(raw,220)
                    if not text.strip():continue
                    em=unpack_from("<i",raw,176)[0]
                    if size[0]<=0:size[0]=min(1920,max(8,em)*len(text))
                    if size[1]<=0:size[1]=max(8,em)*1.5
                    pic=_text(self.source,ref,raw,size)
                    if pic is None or not pic.getbbox():continue
                    view=_quad(size,pivot)
                    materials={0:register(f"text_{obj.path_id}.png",_encode(pic))}
                else:
                    if (size<=0).any():
                        if ref is None:continue
                        rect=self.source.obj(*ref).read().m_Rect
                        size=np.where(size<=0,(rect.width,rect.height),size)
                    result=_image(self.source,ref,raw,size,pivot)
                    if result is None:continue
                    view,b=result
                    materials={0:register(f"image_{obj.path_id}.png",b)}
                # Preserve the hierarchy draw order, including disabled menu
                # controls whose visibility is set by the running game.
                xy=view["vertices"][:,:2]@mat[:2,:2].T+mat[:2,3]
                view["vertices"][:,:2]=xy*.01
                view["vertices"][:,2]+=len(objects)*.001
                objects.append((f"{label}#{game}",view,materials))
        if not objects:
            if not data["entries"]:
                add(data,20,group,title,self.positions[group][:3,3]*.01,tag="RectTransform")
            objects,images=markers(data)
            meta["nodeOnly"]=True
        if data["entries"]:meta["_logic"]=[data]
        return objects,images,meta

    def first(self):
        return next(iter(self.panels))


def location(source,arc,name):
    canvas=Canvas(source,arc,name)
    code=f"{int(arc[5:]):04}"
    return code,f"{canvas.first():04}",((f"{g:04}",canvas.page(g)) for g in canvas.panels)


def rows(source,arc,name):
    """Additional inspector rows for graphics, actions, and dynamic inputs."""
    from super_rpg_data import _row
    canvas=Canvas(source,arc,name)
    for page,controls in canvas.panels.items():
        heading=canvas.labels[page][0] if page else "Nodes"
        yield _row(f"Panel {page:04}","Canvas",0,heading,f"{len(controls)} · {name}")
        for game in controls:
            x,y=canvas.positions[game][:2,3]
            width,height=canvas.sizes[game]
            for tag,obj,enabled in canvas.ui[game]:
                label=canvas.labels[game][0]
                fields=[f"Panel {page:04}  ·  GameObject {game}",f"XY  {x:g}  {y:g}",
                        f"WH  {width:g}  {height:g}",f"Active = {canvas.world[game][2]}  ·  Enabled = {enabled}"]
                raw=payload(obj)
                if tag in _GRAPHICS:
                    ref=canvas.ref(raw)
                    if ref:
                        objref=source.obj(*ref)
                        fields.append(f"{objref.type.name}  ·  {ref[0]}  ·  {ref[1]}  ·  {objref.peek_name() or ''}")
                    if tag=="Text":
                        _,value=_string(raw,220)
                        if value:fields.append(value)
                yield _row(obj.path_id,tag,obj.byte_size-len(raw),label,"\n".join(fields))

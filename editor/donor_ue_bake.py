"""Static base-pass previews from the selected 4GO material, masks and mesh.

Preview coordinates may address a two-UV tile or a vertex colour lookup.
Always leave the mesh and the original source images intact.
"""
from dataclasses import replace

import numpy as np
from PIL import Image

from donor_gbin import require
from donor_ue_core import read_package
from donor_ue_texture import Texture


_FACE = ("guard","rim","weapon")
_COORDS = ("grid","gradient","vertex","circle")+_FACE


def _srgb(value):
    linear = np.clip(np.asarray(value,dtype=np.float32),0,1)
    return np.rint(255*np.where(linear<=.0031308,12.92*linear,1.055*linear**(1/2.4)-.055)).astype("u1")


def _texture(source,path):
    pkg = read_package(source,path)
    entries = [e for e in pkg.exports if e.kind=="Texture2D"]
    require(len(entries)==1,"UE4 material mask")
    return Texture(pkg,entries[0])


def _channel(tex,size,cycles,channel):
    """Sample one periodically wrapped linear channel from a suitable original mip."""
    level = tex.fit(max(1,size//cycles))
    image = tex.decode(level).getchannel(channel)
    w,h = image.size
    require(w==h and w<=2048,"UE4 grid mask")
    pos = (np.arange(size,dtype=np.float32)+.5)*(cycles*w/size)-.5
    i = np.floor(pos).astype(np.int32)
    frac = pos-i.astype(np.float32)
    a,b = i%w,(i+1)%w
    pixels = np.asarray(image,dtype=np.float32)/255
    rows = pixels[:,a]*(1-frac)+pixels[:,b]*frac
    return rows[a]*(1-frac[:,None])+rows[b]*frac[:,None]


def _grid(tex,size):
    # The local base pass samples R at 20*UV and G at 5*UV and 0.5*UV.
    # A two-unit tile keeps the slowest sample continuous. Use the near
    # camera branch, before the depth fade starts at 24 Unreal units.
    require(tex.properties.get("SRGB") is False,"UE4 linear grid")
    pattern = .4+.6*_channel(tex,size,40,"R")
    check = _channel(tex,size,10,"G")
    large = _channel(tex,size,1,"G")
    pattern += check*(1-2*pattern)
    brightness = .295+.365*(.25+.5*(check+large))
    return Image.fromarray(_srgb(.5*pattern*brightness)).convert("RGB")


def _mask(tex,high,low,shade,limit):
    image = tex.decode(tex.fit(limit))
    channels = np.asarray(image,dtype=np.float32)[:,:,:2]/255
    if tex.properties.get("SRGB",True):
        channels = np.where(channels<=.04045,channels/12.92,((channels+.055)/1.055)**2.4)
    base = np.asarray(low,dtype=np.float32)
    colour = base+channels[:,:,1:]*(np.asarray(high,dtype=np.float32)-base)
    if shade:
        colour *= channels[:,:,:1]
    return Image.fromarray(_srgb(colour))


def _lookup(red,opacity):
    image = np.empty((len(opacity),len(red),4),dtype="u1")
    image[:,:,:3] = _srgb(red)[None,:,None]
    image[:,:,3] = np.rint(255*np.clip(opacity[:,None],0,1)).astype("u1")
    return Image.fromarray(image)


def _circle(tex):
    # At t=0 the shipped mesh has V=1 exactly. Bilinear wrap at that seam
    # mixes the first and last row. Its vertex alpha supplies the other axis.
    require(tex.codec=="PF_G8" and tex.properties.get("SRGB") is False,"UE4 circle mask")
    rows = np.asarray(tex.decode(0),dtype=np.float32)[:,:,0]
    noise = (rows[0]+rows[-1])/510
    alpha = np.arange(256,dtype=np.float32)[:,None]*noise[None,:]
    image = Image.new("RGBA",(len(noise),256),"white")
    image.putalpha(Image.fromarray(np.rint(alpha).astype("u1")))
    return image


def preview(source,material,limit):
    kind = material.recipe
    size = min(1024,max(16,limit))
    if kind=="grid":
        return _grid(_texture(source,material.params[0]),size)
    if kind in ("top","shelf"):
        path,high,low = material.params
        return _mask(_texture(source,path),high,low,kind=="top",size)
    if kind=="gradient":
        # The map04 stripe uses V outside [0,1]. Represent [-4,4] once,
        # without wrapping the gradient at each integer boundary.
        v = (np.arange(size,dtype=np.float32)+.5)*(8/size)-4
        amount = np.clip(40*v-20,0,1)
        rgb = .25+amount[:,None]*np.asarray([.32,.083231,-.2158],dtype=np.float32)
        return Image.fromarray(_srgb(np.repeat(rgb[:,None,:],2,axis=1)))
    if kind=="hidden":
        return Image.new("RGBA",(2,2),(0,0,0,0))
    if kind=="circle":
        return _circle(_texture(source,material.params[0]))
    x = np.arange(256,dtype=np.float32)/255
    if kind=="vertex":
        return _lookup(x,x)
    if kind=="rim":
        f = .005+.995*(1-x)**2
        return _lookup(f*(40-39*f),np.ones(2))
    if kind in ("guard","weapon"):
        opacity = .03+.97*(1-x) if kind=="guard" else x**10
        return _lookup(np.ones(2),opacity)
    require(kind in ("constant","emissive","particle","boost") and len(material.colour)>=3,
            "UE4 material preview")
    return Image.new("RGB",(2,2),tuple(map(int,_srgb(material.colour[:3]))))


def compatible(mesh,materials):
    """Avoid applying a known effect to an incompatible override or UV layout."""
    for slot,mat in list(materials.items()):
        kind = mat.recipe
        if kind not in _COORDS:
            continue
        indices = mesh.view["parts"][slot].ravel()
        valid = True
        if kind in ("circle","vertex"):
            valid = mesh.colours is not None and mesh.colours.shape==(len(mesh.view["uv"]),4)
            if valid and kind=="circle":
                valid = np.all(mesh.view["uv"][indices,1]==1)
        if kind=="gradient":
            valid = np.max(np.abs(mesh.view["uv"][indices,1]))<4
        if valid and len(materials)>1:
            used = np.zeros(len(mesh.view["uv"]),bool)
            used[indices] = True
            valid = not any(used[mesh.view["parts"][other]].any() for other,m in materials.items()
                            if m.recipe!=kind)
        if not valid:
            materials[slot] = replace(mat,recipe="",params=(),colour=(),note="")
    return materials


def preview_view(mesh,materials):
    """Build per-draw UVs from original values. Do not modify shared LOD buffers."""
    source = mesh.view["uv"]
    uv = None
    for slot,mat in materials.items():
        kind = mat.recipe
        if kind not in _COORDS:
            continue
        if uv is None:
            uv = source.copy()
        ids = slice(None) if len(materials)==1 else np.unique(mesh.view["parts"][slot])
        if kind=="grid":
            uv[ids] = source[ids]*.5
        elif kind=="gradient":
            uv[ids,0] = .5
            uv[ids,1] = source[ids,1]/8+.5
        elif kind in ("circle","vertex"):
            if kind=="vertex":
                uv[ids,0] = (mesh.colours[ids,2].astype(np.float32)+.5)/256
            uv[ids,1] = (mesh.colours[ids,3].astype(np.float32)+.5)/256
        elif kind in _FACE:
            # Front orthographic reference, not an animated camera vector.
            norm = mesh.view["normals"][ids]
            facing = norm[:,2]/np.maximum(np.linalg.norm(norm,axis=1),1e-8)
            amount = np.abs(facing) if kind=="weapon" else np.clip(facing,0,1)
            uv[ids] = .5
            uv[ids,0 if kind=="rim" else 1] = (amount*255+.5)/256
    return mesh.view if uv is None else dict(mesh.view,uv=uv)

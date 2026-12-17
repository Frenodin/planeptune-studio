"""Card portraits and stats from the owner's PC assets, never part of the executable."""
import base64
import hashlib
import io
import json
from stand import RESOURCE_CACHE, DATA

HEROES = ("Nepu", "Noire", "Blanc", "Vert", "Nepgear", "Uni", "Rom", "Ram", "Shanghai", "Higurashi")
STATS = {"HP":"HP", "AP":"AP", "STR":"STR", "VIT":"VIT", "INT":"INT",
         "MEN":"MEN", "AGI":"AGE", "TEC":"DEX", "SPD":"SPD", "LUK":"LUK"}
ATLAS = {"interfaceglobal":"279de0820ee44b5ab30db5c0f3c97b3b03a516a13da61df6181b1d90587ff03a",
         "interfacecharamenu":"ec9d2090689c3961901ab8f4722cca5ac2b1895bb13bede5c0b14a3c09e23a1f"}
CACHE_HASH = "1ebcc19756b46b68f91075f88f291ba8e6bf56ef3d6e12522538027a470c1391"

def extract(assets):
    import UnityPy
    from PIL import Image
    def sprites(name):
        rel=f"{DATA}/StreamingAssets/aa/StandaloneWindows64/{name}_assets_all.bundle"
        path=assets.checked_bundle(rel,ATLAS[name])
        env=UnityPy.load(str(path))
        return {o.peek_name():o for o in env.objects if o.type.name=="Sprite"}
    def encode(sprite,size):
        image=sprite.convert("RGBA")
        image.thumbnail(size, Image.Resampling.LANCZOS)
        output=io.BytesIO()
        image.save(output,"PNG",optimize=True)
        return base64.b64encode(output.getvalue()).decode("ascii")
    icons=sprites("interfaceglobal")
    values={"Stat."+key:encode(icons["Icon_Status_"+native].read().image,(48,48))
            for key,native in STATS.items()}
    heroes=sprites("interfacecharamenu")
    for key in HEROES:
        image=heroes["Stand_"+key].read().image.convert("RGBA")
        top=max(0,image.getchannel("A").getbbox()[1]-22)
        values["Hero."+key]=encode(image.crop((0,top,image.width,min(image.height,top+900))),(300,264))
    return values

def payload(values):
    return json.dumps(values,sort_keys=True,separators=(",",":")).encode("ascii")

def load(assets, folder=RESOURCE_CACHE):
    from editor import atomic
    path=folder/("card-art-"+CACHE_HASH[:16]+".json")
    try:
        if path.stat().st_size <= 2*1024**2:
            raw=path.read_bytes()
            if hashlib.sha256(raw).hexdigest()==CACHE_HASH:
                return json.loads(raw)
    except OSError:
        pass
    try:
        values=extract(assets)
    except (OSError,ValueError,KeyError,AttributeError,IndexError):
        return {}
    raw=payload(values)
    if hashlib.sha256(raw).hexdigest()==CACHE_HASH:
        try:
            atomic(path,raw)
        except OSError:
            pass
    return values

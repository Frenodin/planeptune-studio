"""Game Maker R:Evolution PC (Microsoft) read-only Unity Addressables source."""
import base64
import hashlib
import json
import os
from pathlib import Path
import struct
import xml.etree.ElementTree as ET

TITLE = "Neptunia Game Maker REvolution"
APP = "IdeaFactoryInterntionalIn.NeptuniaGameMakerREvolut"
HIGH = "Assets/AppData/Patch/101/Resource/Quality/HIGH/"
DATABASE = HIGH+"Database/Data/Object/DbCharaPlayer.asset"
ICONS = "Assets/AppData/Resource/Quality/HIGH/Interface/Chara/Shared/Textures/Library/Status_"
PREFIX = "{UnityEngine.AddressableAssets.Addressables.RuntimePath}/StandaloneWindows64/"


def check(ok, field):
    if not ok:
        raise ValueError("Unity Addressables · "+str(field))


def dependencies(doc, addresses=None):
    names = doc["m_InternalIds"]
    check(not doc.get("m_InternalIdPrefixes") and len(set(names))==len(names), "InternalIds")
    b,e = [base64.b64decode(doc["m_"+key+"DataString"],validate=True) for key in ("Bucket","Entry")]
    number = struct.unpack_from("<i",e)[0]
    count = struct.unpack_from("<i",b)[0]
    check(0<number<=2000000 and len(e)==4+number*28 and 0<count<=len(b)//8, "catalog bounds")
    buckets = []
    offsets = []
    pos = 4
    for _ in range(count):
        off,n = struct.unpack_from("<ii",b,pos)
        pos += 8
        check(off>=0 and 0<=n<=number and pos+n*4<=len(b),"bucket size")
        loc = struct.unpack_from(f"<{n}i",b,pos)
        check(all(0<=idx<number for idx in loc),"bucket index")
        offsets.append(off)
        buckets.append(loc)
        pos += n*4
    check(pos==len(b),"trailing buckets")
    entries = list(struct.iter_unpack("<7i",memoryview(e)[4:]))
    result = {}
    if addresses is not None:
        keys = base64.b64decode(doc["m_KeyDataString"],validate=True)
        check(struct.unpack_from("<i",keys)[0]==count,"key count")
    for idx,provider,dep,_,_,pk,_ in entries:
        check(0<=idx<len(names) and -1<=dep<count,"entry index")
        if provider==1:
            if addresses is not None:
                check(0<=pk<count,"primary key")
                off = offsets[pk]
                check(4<=off<=len(keys)-5 and keys[off] in (0,1),"asset address")
                n = struct.unpack_from("<i",keys,off+1)[0]
                check(0<n<=len(keys)-off-5,"address size")
                addr = keys[off+5:off+5+n].decode("ascii" if keys[off]==0 else "utf-16-le")
                check(addresses.setdefault(idx,addr)==addr,"ambiguous address")
            check(dep>=0 and buckets[dep],"asset dependencies")
            links = tuple(entries[i][0] for i in buckets[dep])
            check(all(entries[i][1]==0 for i in buckets[dep]),"bundle provider")
            check(result.setdefault(idx,links)==links,"inconsistent asset dependencies")
        else:
            result.setdefault(idx,())
    check(len(result)==len(names),"unreferenced internal ID")
    return result, number


def forms(players):
    row, = [r for r in players if r["id_"]==1]
    result = {}
    for kind,prefix,expected,icon in (("normal","base",100,"Nepu"),("hdd","trans",110,"PurpleHeart")):
        code = row[prefix+"_model_num_"]
        color = row[prefix+"_color_num_"]
        check((code,color,row[prefix+"_icon_key_name_"])==(expected,1,icon), "Neptune "+kind)
        name = f"C{code:04}"
        result[kind] = dict(modelId=code,textureSet=color,portrait=ICONS+icon+".png",
                            itemId=row["equip_costume_" if kind=="normal" else "trans_parts_attach_"],
                            mesh=HIGH+f"Model/Chara/{name}/Prefab/{name}_{color:03}.prefab")
    return row,result


class GameMaker:
    game = 6
    app = APP
    title = TITLE
    guid_keys = False

    def __init__(self, root):
        self.root = Path(root).resolve(strict=True)
        self.data = self.root/(self.title+"_Data")
        self.aa = self.data/"StreamingAssets/aa"
        self.identify()
        check(self.path(self.data/"app.info").read_text("utf-8-sig").splitlines()[-1]==self.title,"app.info")
        catalog = self.path(self.aa/"catalog.json")
        check(catalog.stat().st_size<=128*1024**2,"catalog size")
        raw = catalog.read_bytes()
        self.digest = hashlib.sha256(raw).hexdigest()
        doc = json.loads(raw)
        addresses = {} if self.guid_keys else None
        self.links,self.locations = dependencies(doc, addresses)
        self.names = [n.replace(chr(92),"/") for n in doc["m_InternalIds"]]
        self.internal = self.names.copy()
        for i,addr in (addresses or {}).items():
            check(addr and not addr.startswith(PREFIX),addr)
            self.names[i] = addr
        check(len(set(self.names))==len(self.names),"duplicate address")
        self.ids = {n:i for i,n in enumerate(self.names)}
        folder = (self.aa/"StandaloneWindows64").resolve(strict=True)
        check(folder.is_relative_to(self.root),"bundle directory")
        with os.scandir(folder) as listing:
            self.sizes = {f.name:f.stat(follow_symlinks=False).st_size for f in listing
                          if f.name.endswith(".bundle") and f.is_file(follow_symlinks=False)}
        self.packs = {}
        self.sources = {}
        for i,name in enumerate(self.names):
            check(not any(c in name for c in "\t\r\n\0"),"invalid path")
            if name.startswith(PREFIX):
                leaf = name[len(PREFIX):]
                check("/" not in leaf and ":" not in leaf and leaf.endswith(".bundle"),leaf)
                check(leaf in self.sizes,leaf)
                self.packs[i] = folder/leaf
        check(all(k in self.packs for links in self.links.values() for k in links),"bundle lookup")
        self.extra = []
        for f in sorted((self.data/"StreamingAssets/Resource/CPK").glob("*.cpk")):
            self.extra.append((self.path(f),False,f.name))
        for f in sorted((self.root/"DLC").glob("*/main.json")):
            meta = json.loads(self.path(f).read_bytes())
            self.extra.append((f,True,"DLC #"+str(meta["id"])+" · "+meta["title_eng"]))

    def identify(self):
        info = ET.parse(self.path("MicrosoftGame.Config")).find("Identity")
        check(info is not None and info.get("Name")==APP,"MicrosoftGame.Config")
        self.version = info.get("Version")

    def container_key(self, asset):
        return self.internal[self.ids[asset]]

    def path(self, rel):
        path = (self.root/rel).resolve(strict=True)
        check(path.is_relative_to(self.root) and path.is_file(),rel)
        return path

    def index(self):
        for i,name in enumerate(self.names):
            keys = self.links[i]
            p = self.packs.get(i)
            if p is None and keys:
                p = self.packs[keys[0]]
            yield (i, name.removeprefix(PREFIX), p.name if p else "Unity", self.sizes[p.name] if p else "—",len(keys),0)
        for i,(p,dlc,title) in enumerate(self.extra,len(self.names)):
            yield (i,title,p.relative_to(self.root).as_posix(),p.stat().st_size,0,int(dlc))
        # Keep all Addressables and DLC ordinals stable. The startup bundle
        # also contains textures and sprites absent from catalog.json.
        for i,name in enumerate(("data.unity3d","Resources/unity default resources","Resources/unity_builtin_extra")):
            path = self.data/name
            if path.is_file():
                path = self.path(path)
                yield (len(self.names)+len(self.extra)+i,name,name,path.stat().st_size,0,0)

    def summary(self):
        return dict(app=self.app,version=self.version,catalogSha256=self.digest,locations=self.locations,
                    internalIds=len(self.names),bundles=len(self.packs),extra=[row[2] for row in self.index() if row[0]>=len(self.names)])

    def open(self, asset):
        import UnityPy
        env = UnityPy.Environment()
        key = self.ids[asset]
        check(self.links[key],asset)
        for idx in self.links[key]:
            p = self.path(self.packs[idx])
            if idx not in self.sources:
                with p.open("rb") as stream:
                    check(stream.read(8)==b"UnityFS\0",p.name)
                    stream.seek(0)
                    sha = hashlib.file_digest(stream,"sha256").hexdigest()
                self.sources[idx] = dict(id=idx,archive=p.name,sha256=sha,bytes=p.stat().st_size)
            if not p.name.startswith("shader_"):
                env.load_file(str(p))
        return env

    def profile(self, portraits=True):
        env = self.open(DATABASE)
        db, = (r for n,r in env.container.items() if n==DATABASE and r.type.name=="MonoBehaviour")
        row,specs = forms(db.read_typetree()["datas_"])
        pictures = {}
        if portraits:
            ui = self.open(specs["normal"]["portrait"])
        for kind,spec in specs.items():
            for field in ("mesh","portrait"):
                idx = self.ids[spec[field]]
                spec[field+"Id"] = idx
                spec[field+"Dependencies"] = list(self.links[idx])
            if portraits:
                image, = (r for n,r in ui.container.items() if n==spec["portrait"] and r.type.name=="Texture2D")
                pic = image.read().image.convert("RGBA")
                pixels = pic.getchannel("A").getbbox()
                check(pixels,"portrait")
                pictures[kind] = pic.crop(pixels)
                spec["portraitPathId"] = image.path_id
        profile = dict(format=1,app=self.app,game=self.game,version=self.version,playerId=row["id_"],
                       player=row["base_icon_key_name_"],nameId=row["name_id_"],database=DATABASE,
                       databasePathId=db.path_id,catalogSha256=self.digest,forms=specs)
        return profile,pictures


if __name__=="__main__":
    import sys
    for row in GameMaker(sys.argv[1]).index():
        print(*row,sep="\t")


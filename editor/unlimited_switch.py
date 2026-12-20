"""Hyperdimension Neptunia Unlimited, extracted Switch RomFS, versioned Addressables."""
import hashlib
import re
from pathlib import Path
from game_maker import check
import sys
from stand import TOOLS
sys.path.insert(0,str(TOOLS))
import UnityPy
import numpy as np
from game_maker_mesh import CORE,SOCKETS,convert,geometry

APP="01005A901EE3E000"
AA="Data/StreamingAssets/aa/Switch/"
DB=AA+"database_dbcharaplayer__qual_high_assets_all.bundle"
STR=AA+"database_strdatabase__qual_high_assets_all.bundle"
ICONS=AA+"interface_icon_charabustshot__qual_high_assets_all.bundle"


HIGH = re.compile(re.escape(AA)+r"chara_c\d{4}__qual_high_assets_all\.bundle")
HIGH_DEPS = re.compile(re.escape(AA)+r"chara_c\d{4}_deps__qual_high_assets_all\.bundle")


def render_refs(env):
    """Use only the external Mesh/Material pointers referenced by renderer components."""
    refs = set()
    for item in env.objects:
        if item.type.name not in ("SkinnedMeshRenderer", "MeshRenderer", "MeshFilter"):
            continue
        obj = item.read()
        for ptr in (getattr(obj, "m_Mesh", None), *getattr(obj, "m_Materials", [])):
            if ptr is None or not ptr.m_PathID or not ptr.m_FileID:
                continue
            external = item.assets_file.externals
            check(1 <= ptr.m_FileID <= len(external), "Unlimited · external file ID")
            name = external[ptr.m_FileID-1].path.rsplit("/", 1)[-1].lower()
            check(re.fullmatch(r"cab-[0-9a-f]{32}", name), "Unlimited · dependency name")
            refs.add(name)
    return refs


def data_kind(env, actor):
    types = {obj.type.name for obj in env.objects}
    if types.intersection(("Mesh", "SkinnedMeshRenderer", "MeshRenderer")):
        return None
    if "GameObject" in types:
        if "CapsuleCollider" in types and any(obj.type.name == "GameObject" and
                obj.peek_name() == actor+"_001" for obj in env.objects):
            return "colliderNodes"
        return None
    objects = [obj for obj in env.objects if obj.type.name == "MonoBehaviour"]
    # Several installed tables share their internal actor label with a different
    # character. Validate the actual table inside this bundle, not a sibling file.
    if len(objects) == 1 and re.fullmatch(r"C\d{4}", objects[0].peek_name() or ""):
        tree = objects[0].read_typetree()
        if tree.get("morphNames") and tree.get("datas"):
            return "morphTable"
    return None


def data_files(source):
    """Some HIGH character bundles contain expressions or collision nodes only."""
    for key, path in source.files.items():
        if not HIGH.fullmatch(key) or path.stat().st_size > 16*1024**2:
            continue
        try:
            kind = data_kind(UnityPy.load(str(path)), Path(key).name.split("_")[1].upper())
        except (ValueError, KeyError, OSError, IndexError, EOFError):
            continue
        if kind:
            yield dict(kind=kind, path=key+"#"+str(source.ids[key]))


def morph_rows(tree):
    from editor_text import tr
    names, rows = tree["morphNames"], tree["datas"]
    check(0 < len(names) <= 1024 and 0 < len(rows) <= 4096, "Unlimited · morph table")
    check(all(isinstance(n, str) and len(n) <= 512 for n in names), "Unlimited · morph name")
    for i, row in enumerate(rows):
        check(isinstance(row["name"], str) and len(row["name"]) <= 512 and
              len(row["parts"]) <= 256, "Unlimited · expression")
        lines = []
        zeros = 0
        for part, entry in enumerate(row["parts"]):
            check(len(entry["weight"]) <= len(names), "Unlimited · weight count")
            for item in entry["weight"]:
                k, value = item["index"], item["value"]
                check(0 <= k < len(names) and np.isfinite(value), "Unlimited · morph weight")
                if value:
                    lines.append(f"[{part}]   #{k}   {names[k]}   {value:.6g}")
                else:
                    zeros += 1
        title = row["name"] or tr("Без имени", "Unnamed")
        header = tr("Таблица", "Table")+" · "+tree["m_Name"]+"\n"+tr("Часть · ID · морф · вес", "Part · ID · morph · weight")
        footer = tr("Нулевые веса", "Zero weights")+f" · {zeros}"
        yield dict(key=str(i), kind="morph", text=title, offset=i,
                   fields="\n".join([header, *lines, "", footer]))


def collider_rows(env):
    from editor_text import tr
    def xyz(v):
        values = (v.x, v.y, v.z)
        check(np.isfinite(values).all(), "Unlimited · coordinates")
        return "   ".join(f"{axis} {x:.6g}" for axis, x in zip("XYZ", values))
    nodes = [o.read() for o in env.objects if o.type.name == "GameObject"]
    check(0 < len(nodes) <= 4096, "Unlimited · nodes")
    for i, node in enumerate(nodes):
        parts = {p.component.type.name: p.component for p in node.m_Component if p.component.path_id}
        transform = parts["Transform"].read()
        lines = [tr("Локальная позиция", "Local position"), xyz(transform.m_LocalPosition)]
        kind = "node"
        if "CapsuleCollider" in parts:
            kind = "collider"
            capsule = parts["CapsuleCollider"].read()
            check(0 <= capsule.m_Direction < 3 and np.isfinite([capsule.m_Radius, capsule.m_Height]).all(),
                  "Unlimited · capsule")
            lines += ["", "CapsuleCollider", tr("Центр", "Center"), xyz(capsule.m_Center),
                      tr("Радиус", "Radius")+f"   {capsule.m_Radius:.6g}",
                      tr("Высота", "Height")+f"   {capsule.m_Height:.6g}",
                      tr("Ось", "Axis")+"   "+"XYZ"[capsule.m_Direction]]
        yield dict(key=str(i), kind=kind, text=node.m_Name, offset=i, fields="\n".join(lines))


def data_rows(source, archive, name, index):
    key, _, suffix = name.rpartition("#")
    check(HIGH.fullmatch(key) and source.ids.get(key) == index and suffix == str(index)
          and source.label(key) == archive, "Unlimited · data ID")
    source.record(key)
    env = UnityPy.load(str(source.files[key]))
    kind = data_kind(env, Path(key).name.split("_")[1].upper())
    if kind == "morphTable":
        obj, = [obj for obj in env.objects if obj.type.name == "MonoBehaviour"]
        yield from morph_rows(obj.read_typetree())
    elif kind == "colliderNodes":
        yield from collider_rows(env)
    else:
        raise ValueError("Unlimited · no standalone data")


def layers(root, high_deps=None):
    base=root/"Data/StreamingAssets"
    version=base/"MASTER_VERSION"
    check(version.resolve().is_relative_to(root),"MASTER_VERSION")
    text=version.read_text("utf-8-sig").strip() if version.is_file() else "1.00"
    check(re.fullmatch(r"1\.0[0-3]",text),"Unlimited "+text)
    number=int(text.replace(".",""))
    result={}
    for i in range(100,number+1):
        layer=base/"aa"/("Switch" if i==100 else f"Switch{i}")
        check(layer.resolve().is_relative_to(root) and layer.is_dir(),layer.name)
        files=sorted(layer.glob("*.bundle"))
        check(bool(files),layer.name)
        for p in files:
            check(p.is_file() and p.resolve().is_relative_to(root) and p.stat().st_size>0,p.name)
            if i>100 and "__patch_" in p.name:
                # Some layers refresh a previous layer's dependencies under its original suffix.
                suffix=re.search(r"__patch_(\d+)_",p.name)
                check(suffix and 100<int(suffix[1])<=i,p.name)
            key=AA+p.name.replace(f"__patch_{i}_","_")
            check(key not in result or result[key][1]<i,key)
            result[key]=(p,i)
            if high_deps is not None and HIGH_DEPS.fullmatch(key):
                high_deps.append((key,p,i))
    return text,result


class Unlimited:
    game=19
    app=APP
    def __init__(self,root):
        self.root=Path(root).resolve(strict=True)
        self.sources={}
        self._high_deps=[]
        self.version,active=layers(self.root,self._high_deps)
        self.files={k:p for k,(p,i) in active.items()}
        self.layers={k:i for k,(p,i) in active.items()}
        check({DB,STR,ICONS}<=self.files.keys(),"Unlimited · RomFS")
        # Optional player resources come after the complete Addressables
        # catalog so every existing bundle keeps its original ordinal.
        for path in sorted((self.root/"Data").glob("*.assets")):
            if not re.fullmatch(r"(?:globalgamemanagers|resources|sharedassets\d+)\.assets",path.name):
                continue
            check(path.is_file() and path.resolve().is_relative_to(self.root),path.name)
            key="Data/"+path.name
            self.files[key]=path
            self.layers[key]=100
        # Append independent media archives only after all existing IDs.
        for path in sorted((self.root/"Data/StreamingAssets/Resource/CPK").glob("*")):
            if path.suffix.lower()!=".cpk" or not path.is_file():continue
            check(path.resolve().is_relative_to(self.root),path.name)
            key=path.relative_to(self.root).as_posix()
            self.files[key]=path
            self.layers[key]=100
        self.ids={name:i for i,name in enumerate(self.files)}

    def index(self):
        for key,p in self.files.items():
            n=p.stat().st_size
            i=self.ids[key]
            yield i,key+"#"+str(i),self.label(key),n,0,n

    def label(self,key):
        return "RomFS "+self.version+" / Switch"+(str(self.layers[key]) if self.layers[key]>100 else "")

    def record(self,name):
        p=self.files[name]
        check(p.stat().st_size<=256*1024**2,"bundle size")
        with p.open("rb") as stream:digest=hashlib.file_digest(stream,"sha256").hexdigest()
        self.sources[name]=dict(path=p.relative_to(self.root).as_posix(),logical=name,
            archive=self.label(name),offset=0,bytes=p.stat().st_size,index=self.ids[name],sha256=digest)

    def high_dependencies(self, refs):
        # A patch can replace the active bundle while a different prefab still
        # refers to the previous CAB. The public index still lists the active layer only.
        if not hasattr(self, "_cab_index"):
            cabs = {}
            for key, path, layer in self._high_deps:
                check(path.stat().st_size <= 256*1024**2, "bundle size")
                for cab in UnityPy.load(str(path)).cabs:
                    if re.fullmatch(r"cab-[0-9a-f]{32}", cab.lower()):
                        cabs[cab.lower()] = (key, path, layer)
            self._cab_index = cabs
        paths = []
        for cab in sorted(refs):
            check(cab in self._cab_index, "Unlimited · missing "+cab)
            key, path, layer = self._cab_index[cab]
            if path in paths:
                continue
            if path == self.files[key]:
                self.record(key)
            else:
                with path.open("rb") as stream:
                    digest = hashlib.file_digest(stream, "sha256").hexdigest()
                self.sources[cab] = dict(path=path.relative_to(self.root).as_posix(), logical=key,
                    archive="RomFS "+self.version+" / Switch"+(str(layer) if layer>100 else ""),
                    bytes=path.stat().st_size, offset=0, sha256=digest, cab=cab)
            paths.append(path)
        return paths

    def open(self,key):
        self.record(key)
        paths=[self.files[key]]
        if HIGH.fullmatch(key):
            env=UnityPy.load(str(paths[0]))
            refs=render_refs(env)
            if refs:
                paths.extend(self.high_dependencies(refs))
                env=UnityPy.load(*(str(path) for path in paths))
                check(refs.issubset({name.lower() for name in env.cabs}), "Unlimited · dependency mismatch")
        else:
            if key.startswith(AA+"chara_c"):
                dep=key.replace("__qual_","_deps__qual_")
                self.record(dep)
                paths.append(self.files[dep])
            env=UnityPy.load(*(str(path) for path in paths))
        if key.startswith(AA+"chara_c"):
            actor=Path(key).name.split("_")[1].upper()+"_001"
            matches=[k for k,o in env.container.items() if o.type.name=="GameObject" and o.read().m_Name==actor]
            check(len(matches)==1,"Unlimited · prefab "+actor)
            self.key=matches[0]
        return env

    def container_key(self,key):
        return self.key

    def data(self,file,name):
        env=self.open(file)
        obj,=[o for o in env.objects if o.type.name=="MonoBehaviour" and o.peek_name()==name]
        return obj.path_id,obj.read_typetree()["datas_"]

    def characters(self):
        names={r["id_"]:r["jp_text_"] for r in self.data(STR,"StrDatabase")[1]}
        link,rows=self.data(DB,"DbCharaPlayer")
        check(rows[0]["base_model_num_"]==100 and rows[0]["trans_model_num_"]==190,"Unlimited")
        for r in rows:
            forms={}
            for kind,tag in (("normal","base"),("hdd","trans")):
                num=r[tag+"_model_num_"]
                key=AA+f"chara_c{num:04}__qual_low_assets_all.bundle"
                check(r[tag+"_color_num_"]==1 and key in self.files,key)
                forms[kind]=dict(modelId=num,itemId=1,mesh=key,scale=1,linkOffset=link,
                                 entries=[self.ids[key]],portrait=f"IconBS_C{num:04}_01")
            yield dict(format=1,app=APP,game=19,version=self.version,database=DB,
                       playerId=r["id_"],player=names[r["base_english_name_id_"]].title(),forms=forms)

    def person_profile(self,person,pictures=True):
        profile,=[p for p in self.characters() if p["playerId"]==int(person)]
        icons={}
        if pictures:
            env=self.open(ICONS)
            pool={o.peek_name():o for o in env.objects if o.type.name=="Texture2D"}
            for slot,f in profile["forms"].items():
                key=f["portrait"]
                if key in pool:icons[slot]=pool[key].read().image.convert("RGBA")
                else:f["portrait"]=None
        return profile,icons

    def profile(self,portraits=True):
        return self.person_profile(1,portraits)


def palette(image,mask,colors):
    from PIL import Image
    factors=[]
    for i in range(4):
        c=colors["_PartsColor"+str(i)]
        factors.append((c.r,c.g,c.b))
    # Each channel is an independent weight. RGBA resize premultiplies by
    # alpha and discards the first three palettes where the fourth is zero.
    weights=np.stack([np.asarray(ch.resize(image.size),dtype=np.float32)
                      for ch in mask.convert("RGBA").split()],axis=-1)/255
    rgb=np.asarray(image.convert("RGB"),dtype=np.float32)
    coverage=weights.sum(axis=2,keepdims=True)
    tint=(weights@np.array(factors,dtype=np.float32))/np.maximum(1,coverage)+np.maximum(0,1-coverage)
    image.paste(Image.fromarray(np.clip(rgb*tint,0,255).round().astype("uint8")))


def bind(view,target,form):
    # Fill only unweighted attachment nodes needed by the SvS animation controller.
    def add(name):
        if name in view["names"]:return view["names"].index(name)
        parent,frame=target[name]
        p=add(parent)
        world=view["rest"][p]@np.linalg.inv(target[parent][1])@frame
        view["names"].append(name)
        view["parents"].append(p)
        view["rest"]=np.concatenate((view["rest"],world[None]))
        return len(view["names"])-1
    form["supplementalNodes"]=sorted(CORE.union(SOCKETS)-set(view["names"]))
    for name in form["supplementalNodes"]:add(name)
    return convert(view,target)

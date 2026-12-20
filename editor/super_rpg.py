"""Read the PC build's Unity scenes, serialized resources and Spine bundles in place."""
from collections import OrderedDict, defaultdict
from dataclasses import dataclass
import gc
import hashlib
from pathlib import Path
import re
from struct import unpack_from
import sys

DATA = "SuperNeptuniaRPG_Data"
TITLE = "Super Neptunia™ RPG"
SKIN = "StreamingAssets/skinned/"
ASSETS = "resources.assets"
MANAGER = "globalgamemanagers"
TYPES = {"Texture2D", "Sprite", "Material", "AnimationClip", "TextAsset", "MonoBehaviour", "AudioClip", "Mesh"}
# These are CharacterDefinition records in GameDefinitions/CharacterProfiles. Each has
# a battle portrait pointer. Only the first four have a corresponding Goddess record.
PLAYERS = (
    ("Neptune", "neptune", "purpleheart"), ("Vert", "vert", "greenheart"),
    ("Noire", "noire", "blackheart"), ("Blanc", "blanc", "whiteheart"),
    ("Artisan", "artisan_chan", None), ("Chrome", "chrome", None),
    ("IF", "if", None), ("Compa", "compa", None),
)
HEROES = {key for _, normal, hdd in PLAYERS for key in (normal, hdd) if key}


def check(ok, field):
    if not ok:
        raise ValueError("Super Neptunia RPG · "+str(field))


def label(value):
    return re.sub(r'[\x00-\x1f\\/:*?"<>|#]+', "_", value).strip(" .")[:160] or "_"


def script(o):
    """Unity TextAsset also stores arbitrary binary data, including Spine skeletons."""
    check(o.type.name == "TextAsset" and 8 <= o.byte_size <= 48 << 20, "TextAsset")
    raw = o.get_raw_data()
    n, = unpack_from("<I", raw)
    off = 4+((n+3) & ~3)
    check(off+4 <= len(raw), "TextAsset name")
    length, = unpack_from("<I", raw, off)
    check(length <= len(raw)-off-4, "TextAsset data")
    return raw[off+4:off+4+length]


@dataclass(frozen=True)
class Resource:
    archive: str
    index: int
    name: str
    size: int
    kind: str
    path_id: int = 0


class SuperRPG:
    game = 20
    app = "SuperNeptuniaRPG"
    title = TITLE

    def __init__(self, root):
        self.root = Path(root).resolve(strict=True)
        self.data = (self.root/DATA).resolve(strict=True)
        check(self.data.is_relative_to(self.root) and self.data.is_dir(), DATA)
        info = self.path("app.info")
        check(info.stat().st_size <= 1024 and info.read_text("utf-8-sig").splitlines() ==
              ["Artisan Studios", TITLE], "app.info")
        self.path(ASSETS)
        self.path(SKIN+"neptune.default")
        self._envs = OrderedDict()
        self._tables = {}
        self._by_id = {}
        self._textures = OrderedDict()
        self._rig = None
        self.sources = {}
        self.archives = {MANAGER}
        self.archives.update(p.name for p in self.data.glob("*.assets")
                             if re.fullmatch(r"(?:resources|sharedassets\d+|globalgamemanagers)\.assets", p.name))
        for sub, pattern in [(SKIN, "*.default"), ("StreamingAssets/", "voices.*"),
                             ("StreamingAssets/", "platform.*"), ("StreamingAssets/", "debug")]:
            folder = (self.data/sub).resolve()
            check(folder.is_relative_to(self.data), sub)
            for p in folder.glob(pattern):
                if re.fullmatch(r"[\w-]+\.default|voices\.(?:jp|en)|platform\.(?:steam|steam_asia|ps4|ps4asia|switch)|debug", p.name):
                    self.archives.add(sub+p.name)
        env = self.open(MANAGER)
        build, = [o.read() for o in env.objects if o.type.name == "BuildSettings"]
        self.version = build.m_Version
        check(self.version.startswith("2017.") and 1 <= len(build.scenes) <= 1024, "BuildSettings")
        self.scenes = {}
        for i, path in enumerate(build.scenes):
            if (self.data/f"level{i}").is_file():
                folder, ext = ("levels", ".unity") if "/Level Scene/" in path else ("data/scenes", ".asset")
                self.scenes[f"level{i}"] = f"{folder}/{i:03}/"+label(Path(path).stem)+ext
        self.archives.update(self.scenes)
        self.locations = defaultdict(dict)
        manager, = [o.read() for o in env.objects if o.type.name == "ResourceManager"]
        for key, pointer in manager.m_Container:
            if pointer.file_id and pointer.path_id:
                arc = env.assets[0].externals[pointer.file_id-1].name
                if arc in self.archives:
                    self.locations[arc][pointer.path_id] = "/".join(label(v) for v in key.split("/"))
        self.loose = {}
        stream = self.data/"StreamingAssets"
        for p in [stream/"PS4SessionImage.jpg", stream/"SaveIcon.png",
                  *(stream/"videos").glob("*.mp4"), *(stream/"videos/logo").glob("*.mp4")]:
            if p.is_file():
                arc = p.relative_to(self.data).as_posix()
                self.loose[arc] = "video" if p.suffix.lower() == ".mp4" else "image"

    def path(self, rel):
        path = (self.data/rel).resolve(strict=True)
        check(path.is_relative_to(self.data) and path.is_file(), rel)
        return path

    def open(self, archive):
        import UnityPy
        check(archive in self.archives, "archive")
        if archive not in self._envs:
            p = self.path(archive)
            check(0 < p.stat().st_size <= 512 << 20, "archive size")
            if archive.startswith("StreamingAssets/"):
                with p.open("rb") as f:
                    check(f.read(8) == b"UnityFS\0", archive)
            # Do not keep whole voice banks or dozens of decompressed Spine atlases alive.
            for old in list(self._envs):
                if old.startswith("StreamingAssets/voices.") or len(self._envs) >= 5:
                    del self._envs[old]
                    if old.startswith("StreamingAssets/voices.") or old == ASSETS:
                        gc.collect()
            env = UnityPy.load(str(p))
            check(len(env.assets) == 1 and len(env.assets[0].objects) <= 200000, archive)
            self._envs[archive] = env
        self._envs.move_to_end(archive)
        return self._envs[archive]

    def record(self, archive):
        if archive not in self.sources:
            p = self.path(archive)
            with p.open("rb") as stream:
                sha = hashlib.file_digest(stream, "sha256").hexdigest()
            self.sources[archive] = dict(archive=archive, sha256=sha, bytes=p.stat().st_size)

    def obj(self, archive, path_id):
        return self.open(archive).assets[0].objects[path_id]

    def ref(self, archive, file_id, path_id):
        if file_id:
            links = self.open(archive).assets[0].externals
            check(1 <= file_id <= len(links), "file ID")
            archive = links[file_id-1].name
        check(archive in self.archives and path_id, "object reference")
        return archive, path_id

    def blob(self, archive, name, offset, length, suffix):
        check(0 < length <= 128 << 20 and offset >= 0, "stream length")
        if archive.startswith("StreamingAssets/"):
            env = self.open(archive)
            ident = env.assets[0].name
            check(name == f"archive:/{ident}/{ident}{suffix}", "stream name")
            stream = next(iter(env.files.values())).files[ident+suffix]
            check(offset+length <= stream.Length, "bundle stream bounds")
            stream.Position = offset
            raw = stream.read(length)
        else:
            expected = (archive.removesuffix(".assets") if suffix == ".resource" else archive)+suffix
            check(name == expected, "external stream")
            path = self.path(expected)
            check(offset+length <= path.stat().st_size, "stream bounds")
            with path.open("rb") as f:
                f.seek(offset)
                raw = f.read(length)
        check(len(raw) == length, "stream truncated")
        return raw

    def _entries(self, archive):
        if archive in self.loose:
            kind = self.loose[archive]
            key = archive.removeprefix("StreamingAssets/")
            yield Resource(archive, 0, key if kind == "video" else "textures/"+key,
                           self.path(archive).stat().st_size, kind)
            return
        if archive in self.scenes:
            yield Resource(archive, 0, self.scenes[archive], self.path(archive).stat().st_size, "scene")
            return
        env = self.open(archive)
        tag = Path(archive).stem if archive.endswith(".default") else Path(archive).name
        paths = self.locations.get(archive, {})
        if archive.startswith("StreamingAssets/voices."):
            paths = {v.path_id: k.removeprefix("assets/gameasset/") for k, v in env.container.items()}
        if archive == ASSETS:
            paths = paths.copy()
            for path_id in [k for k, v in paths.items() if v.lower() == "i2languages"]:
                for component in self.obj(archive, path_id).read().m_Component:
                    obj = self.obj(archive, component.component.path_id)
                    if obj.type.name == "MonoBehaviour":
                        pointer = obj.read(check_read=False).m_Script
                        ref = self.ref(archive, pointer.file_id, pointer.path_id)
                        if self.obj(*ref).read().m_ClassName == "LanguageSource":
                            paths[obj.path_id] = "I2Languages"
        used = set()
        # Positive local ordinals keep signed Unity path IDs out of the WPF int field.
        for index, obj in enumerate(env.assets[0].objects.values(), 1):
            t = obj.type.name
            if t not in TYPES:
                continue
            original = obj.peek_name()
            if not original and t == "MonoBehaviour" and obj.path_id not in paths:
                continue
            base = label(original or t)
            size = obj.byte_size
            loc = paths.get(obj.path_id, "")
            # Keep even the bundled initial-save templates outside the viewer.
            if archive == ASSETS and t == "MonoBehaviour" and (
                    base.lower().startswith("newgamedata") or loc == "settings/gameend"):
                continue
            if t == "Texture2D":
                tex = obj.read()
                if not tex.m_Width and not tex.m_Height:
                    # Dynamic font atlases are empty until Unity draws a glyph.
                    continue
                if tex.m_StreamData and tex.m_StreamData.size:
                    size = tex.m_StreamData.size
                key = "textures/"+tag+"/"+(loc or base)+".png"
            elif t == "Sprite":
                key = "sprites/"+tag+"/"+(loc or base)+".png"
            elif t == "AudioClip":
                clip = obj.read()
                size = clip.m_Resource.m_Size
                key = loc if loc.startswith("voices/") else "sounds/"+tag+"/"+base+".wav"
            elif t == "TextAsset":
                if base.endswith("FXskel"):
                    base += ".skel"
                if base.endswith(".skel"):
                    if archive.startswith(SKIN) and "fx" not in base.lower() and not base.startswith("Break_attack"):
                        group = "characters" if tag in HEROES else "npc" if tag == "trainer" else "enemies"
                        key = f"fighters/{group}/{tag}/"+base.lower()
                    else:
                        key = "effects/"+tag+"/"+base
                elif base.endswith(".atlas"):
                    key = "materials/"+tag+"/"+base+".txt"
                elif base in ("COPYING", "LICENSE"):
                    key = "data/"+tag+"/"+base+".txt"
                else:
                    key = "effects/"+tag+"/"+base+".json"
            elif t == "Material":
                key = "materials/"+tag+"/"+base+".mat"
            elif t == "AnimationClip":
                key = "animation/"+tag+"/"+base+".anim"
            elif t == "Mesh":
                key = "meshes/"+tag+"/"+base+".mesh"
            else:
                key = "data/"+tag+"/"+(loc or base)+".asset"
            if key.casefold() in used:
                stem, ext = key.rsplit(".", 1)
                key = f"{stem}_{index}.{ext}"
            check(not set(key) & set("\r\n\t\0:\\") and
                  not {"", ".", ".."}.intersection(key.split("/")) and key.casefold() not in used, "asset name")
            used.add(key.casefold())
            yield Resource(archive, index, key, size, t, obj.path_id)

    def table(self, archive):
        if archive not in self._tables:
            items = {r.index: r for r in self._entries(archive)}
            self._tables[archive] = items
            self._by_id[archive] = {r.path_id:r for r in items.values()}
        return self._tables[archive]

    def by_id(self, archive, path_id):
        self.table(archive)
        return self._by_id[archive][path_id]

    def choose(self, archive, name, index):
        entry = self.table(archive).get(index)
        check(entry is not None and entry.name == name, "asset ID")
        return entry

    def index(self):
        for archive in sorted((self.archives-{MANAGER}) | set(self.loose)):
            for r in self.table(archive).values():
                yield r.index, r.name, r.archive, r.size, 0, 0

    def characters(self):
        for i, (name, normal, hdd) in enumerate(PLAYERS, 1):
            forms = {}
            for slot, code in (("normal", normal), ("hdd", hdd)):
                arc = SKIN+str(code)+".default"
                if not code or arc not in self.archives:
                    continue
                mesh, = [r for r in self.table(arc).values() if r.name.startswith("fighters/characters/")]
                key = ("character" if slot == "normal" else "goddess")+f"_{i:02}"
                db = next(k for k, v in self.locations[ASSETS].items() if v == "gamedefinitions/characterprofiles/"+key)
                raw = self.obj(ASSETS, db).get_raw_data()
                off = 32+((unpack_from("<I", raw, 28)[0]+3) & ~3)
                pic = self.by_id(*self.ref(ASSETS, *unpack_from("<iq", raw, off+32)))
                check(pic.kind == "Sprite" and "battle_portrait" in pic.name.lower(), key)
                forms[slot] = dict(mesh=mesh.name, meshId=mesh.index, meshArchive=arc, modelId=code,
                                   label=Path(mesh.name).stem, itemId=code, portrait=pic.name,
                                   portraitId=pic.index, portraitArchive=pic.archive, databasePathId=db,
                                   entries=[mesh.path_id, pic.path_id], linkOffset=off+32, scale=1.)
            if forms:
                yield dict(format=1, app=self.app, game=self.game, version=self.version, playerId=i, player=name,
                           database="gamedefinitions/characterprofiles", forms=forms)

    def person_profile(self, person, pictures=True):
        row, = [p for p in self.characters() if p["playerId"] == int(person)]
        portraits = {}
        if pictures:
            for slot, form in row["forms"].items():
                pic = image(self, form["portraitArchive"], form["portrait"], form["portraitId"])
                check(pic.getbbox(), "portrait")
                portraits[slot] = pic.crop(pic.getbbox())
            self.record(ASSETS)
        row.update(portraits={k: v["portrait"] for k, v in row["forms"].items()}, sources=list(self.sources.values()))
        return row, portraits

    def profile(self, portraits=True):
        return self.person_profile(1, portraits)


def media(source, only=None):
    from donor_streams import Entry
    archives = {k for k in source.archives if k.startswith("StreamingAssets/voices.") or
                k.endswith(".assets") and (source.data/(k[:-7]+".resource")).is_file()}
    archives.update(k for k, v in source.loose.items() if v == "video")
    for arc in sorted(archives):
        if only is not None and only != arc:
            continue
        for r in source.table(arc).values():
            if r.kind == "AudioClip":
                yield Entry(arc, r.name, r.index, r.size, None, method="rpg")
            elif r.kind == "video":
                yield Entry(arc, r.name, r.index, r.size, source.path(arc))


def audio(source, entry):
    from super_rpg_audio import decode
    r = source.choose(entry.archive, entry.name, entry.index)
    check(r.kind == "AudioClip" and r.size == entry.size, "AudioClip")
    clip = source.obj(r.archive, r.path_id).read()
    loc = clip.m_Resource
    raw = source.blob(r.archive, loc.m_Source, loc.m_Offset, loc.m_Size, ".resource")
    return decode(raw, clip.m_Channels, clip.m_Frequency, clip.m_Length)


def texture(source, archive, path_id, level=0, info=None):
    from UnityPy.enums import TextureFormat
    from UnityPy.export.Texture2DConverter import parse_image_data
    obj = source.obj(archive, path_id)
    check(obj.type.name == "Texture2D", "Texture2D")
    tex = obj.read()
    w, h = tex.m_Width, tex.m_Height
    levels = tex.m_MipCount or 1
    check(0 < w <= 8192 and 0 < h <= 8192 and 0 <= level < levels <= 14, "texture level")
    kind = tex.m_TextureFormat
    raw = tex.image_data
    if not raw:
        loc = tex.m_StreamData
        raw = source.blob(archive, loc.path, loc.offset, loc.size, ".resS")
    def size(width, height):
        if kind in (TextureFormat.DXT1, TextureFormat.DXT5, TextureFormat.BC6H, TextureFormat.BC7):
            return ((width+3)//4)*((height+3)//4)*(8 if kind == TextureFormat.DXT1 else 16)
        return width*height*{TextureFormat.Alpha8:1, TextureFormat.RGB24:3, TextureFormat.RGBA32:4}[kind]
    start = 0
    for _ in range(level):
        start += size(w, h)
        w, h = max(1, w//2), max(1, h//2)
    if info is not None:
        info.update(levels=levels, codec=TextureFormat(kind).name)
    n = size(w, h)
    check(start+n <= len(raw), "texture bounds")
    pic = parse_image_data(raw[start:start+n], w, h, kind, obj.version, obj.platform)
    return pic if pic.mode == "RGBA" else pic.convert("RGBA")


def cached_texture(source, arc, path_id):
    cache = source._textures
    key = arc, path_id
    if key in cache:
        cache.move_to_end(key)
        return cache[key]
    pic = texture(source, arc, path_id)
    cache[key] = pic
    while len(cache) > 1 and (len(cache) > 16 or sum(i.width*i.height for i in cache.values()) > 68 << 20):
        cache.popitem(last=False)
    return pic


def sprite(source, arc, obj):
    t = obj.read()
    rd = t.m_RD
    ref = source.ref(arc, rd.texture.file_id, rd.texture.path_id)
    atlas = cached_texture(source, *ref)
    rect = rd.textureRect
    # A packed sprite at a half-pixel origin already includes the padded edge.
    x, y, w, h = [int(v) for v in (rect.x, rect.y, rect.width, rect.height)]
    check(0 <= x < x+w <= atlas.width and 0 <= y < y+h <= atlas.height and
          not rd.settingsRaw & 1, "sprite rectangle")
    return atlas.crop((x, atlas.height-y-h, x+w, atlas.height-y))


def material_texture(source, archive, obj):
    refs = {k:v.m_Texture for k,v in obj.read().m_SavedProperties.m_TexEnvs if v.m_Texture.path_id}
    for key in ("_MainTex", "_BaseMap", *refs):
        if key in refs:
            ref = refs[key]
            return source.ref(archive, ref.file_id, ref.path_id)
    raise ValueError("Material · no texture")


def image(source, archive, name, index, level=0, info=None):
    from PIL import Image
    r = source.choose(archive, name, index)
    if info is not None:
        info.update(levels=1, codec=r.kind)
    if r.kind == "Texture2D":
        return texture(source, archive, r.path_id, level, info)
    check(level == 0, "image level")
    if r.kind == "Sprite":
        return sprite(source, archive, source.obj(archive, r.path_id))
    if r.kind == "Material":
        return texture(source, *material_texture(source, archive, source.obj(archive, r.path_id)), info=info)
    if r.kind == "image":
        with Image.open(source.path(archive), formats=("PNG", "JPEG")) as img:
            check(max(img.size) <= 8192, "image size")
            return img.convert("RGBA")
    raise ValueError("Unsupported image")


def data_rows(source, archive, name, index):
    from super_rpg_data import rows
    return rows(source, source.choose(archive, name, index))


def cells(source, asset):
    from super_rpg_world import location
    return location(source, asset)


def preview(source, archive, name, index):
    asset, sep, suffix = name.partition(".mesh@use/")
    if sep:
        check(suffix.isascii() and suffix.isdigit() and 0 < len(suffix) < 20, "stage renderer")
        r = source.choose(archive, asset+".mesh", index)
        check(r.kind == "Mesh", "stage placement")
        from super_rpg_surface import stage
        return stage(source, r, int(suffix))
    r = source.choose(archive, name, index)
    if r.kind == "scene":
        from super_rpg_world import preview as scene
        return scene(source, r)
    from super_rpg_model import preview as model
    return model(source, r)


def slots(source, archive, name, index):
    from super_rpg_model import slots as describe
    return describe(source, source.choose(archive, name, index))


def geometry(source, form):
    from super_rpg_model import geometry as load
    return load(source, source.choose(form["meshArchive"], form["mesh"], form["meshId"]))


def bind(view, target, form):
    from super_rpg_model import bind as convert
    return convert(view, target, form)


def choices(source, rows):
    from super_rpg_model import choices as available
    return available(source, rows)


def build_motion(source, form, view, target, selection):
    from super_rpg_model import build_motion as sample
    return sample(source, form, view, target, selection)


def playback(source, archive, name, index, clip=None, start=0, count=30, skin=None):
    from super_rpg_model import playback as render
    return render(source, source.choose(archive, name, index), clip, start, count, skin)


if __name__ == "__main__":
    for row in SuperRPG(sys.argv[1]).index():
        print(*row, sep="\t")

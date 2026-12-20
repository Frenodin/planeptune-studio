"""Detailed Unity object properties and stripped startup component metadata."""
from struct import unpack_from
from types import SimpleNamespace

from donor_gbin import require
from donor_structured import fields,record
from editor_text import tr


def _node(source,obj,kind):
    """Reuse a shipped schema only when both the script ID and layout hash match."""
    if source.game not in (6,7):
        return None
    if not hasattr(source,"_unity_nodes"):
        source._unity_nodes = {}
        source._unity_schemas = set()
    h = obj.serialized_type
    token = h.script_id,h.old_type_hash
    if token in source._unity_nodes:
        return source._unity_nodes[token]
    if kind in ("TMPro.TMP_FontAsset","TMPro.TMP_SpriteAsset"):
        names = ("interface_shared_font_compensate","interface_shared_font_sprite_standard")
    elif kind.startswith("UnityEngine.UI.") or kind=="TMPro.TextMeshProUGUI":
        names = ("interface_title_parts","interface_battle_escape","interface_battle_hitdamage",
                 "interface_battle_arenatime","interface_investment_info","interface_tips_tipsui",
                 "interface_startup_information","interface_global_background","interface_battle_parts",
                 "interface_global_information","photomode_interface_prefab_frame","photomode_interface_prefab_preset",
                 "photomode_interface_prefab_slinuselect","photomode_interface_prefab_characteredit",
                 "photomode_interface_prefab_worldspaceeffectselect")
    else:
        return None
    from donor_unity_data import _pc_bundle
    for i,pack in source.packs.items():
        if i in source._unity_schemas or pack.name.partition("__")[0] not in names:
            continue
        env = _pc_bundle(source,i)
        for f in env.assets:
            for entry in f.types:
                if entry.node is not None and entry.script_id:
                    source._unity_nodes[entry.script_id,entry.old_type_hash] = entry.node
        source._unity_schemas.add(i)
        if token in source._unity_nodes:
            return source._unity_nodes[token]
    return None


class _Data:
    def __init__(self,data):
        self.data = data
        self.at = 28
        self.name = self.string()

    def take(self,fmt):
        from struct import calcsize
        n = calcsize("<"+fmt)
        require(self.at+n<=len(self.data),"Unity component length")
        v = unpack_from("<"+fmt,self.data,self.at)
        self.at += n
        return v

    def integer(self):
        return self.take("i")[0]

    def count(self):
        n = self.integer()
        require(0<=n<=100000,"Unity component count")
        return n

    def string(self):
        n = self.count()
        start = self.at
        self.at = (start+n+3)&~3
        require(self.at<=len(self.data),"Unity component string")
        return self.data[start:start+n].decode("utf8")

    def ptr(self):
        f,k = self.take("iq")
        return dict(m_FileID=f,m_PathID=k)

    def done(self):
        require(self.at==len(self.data),"Unity component extent")


def _style_sheet(data):
    values = []
    for _ in range(data.count()):
        name = data.string()
        key = data.integer()
        start,end = data.string(),data.string()
        codes = [data.take(str(data.count())+"I") for _ in range(4)]
        require(all("".join(chr(c) for c in seq)==text for seq,text in
                    zip(codes,(start,end,start,end))),"TMP style tags")
        values.append(dict(name=name,hashCode=key,openingDefinition=start,closingDefinition=end))
    data.done()
    return dict(styles=values)


def _settings(data):
    # The first nine options are preserved in serialized order. Several fields
    # are switches whose original member names were stripped by Unity.
    settings = dict(options=data.take("9i"),defaultFontAsset=data.ptr(),defaultFontAssetPath=data.string(),
                    defaultFontSize=data.take("f")[0],autoSizeRange=data.take("2f"),
                    textContainerSize=data.take("2f"),textMeshProUGUISize=data.take("2f"))
    settings.update(autoSizeTextContainer=data.integer(),staticScale=data.integer(),
                    fallbackFonts=[data.ptr() for _ in range(data.count())],
                    matchMaterialPreset=data.integer(),defaultSpriteAsset=data.ptr(),
                    defaultSpriteAssetPath=data.string(),spriteOptions=data.take("2i"),
                    colorGradientPresetsPath=data.string(),defaultStyleSheet=data.ptr(),styleSheetsPath=data.string(),
                    leadingCharacters=data.ptr(),followingCharacters=data.ptr(),lineBreaking=data.integer())
    data.done()
    return settings


def component(catalog,obj):
    base = obj.read_typetree(check_read=False)
    ptr = base["m_Script"]
    target = catalog.resolve(obj,SimpleNamespace(file_id=ptr["m_FileID"],path_id=ptr["m_PathID"]))
    kind = ""
    if target is not None:
        require(target.type.name=="MonoScript","Unity component script")
        script = target.read_typetree()
        kind = ".".join(filter(None,(script.get("m_Namespace"),script["m_ClassName"])))
        base["script"] = kind
    node = _node(catalog.source,obj,kind)
    if node is not None:
        return dict(obj.read_typetree(nodes=node),script=kind)
    data = _Data(obj.get_raw_data())
    require(data.name==base["m_Name"],"Unity component name")
    if kind=="TMPro.TMP_StyleSheet":
        base.update(_style_sheet(data))
    elif kind=="TMPro.TMP_Settings":
        base.update(_settings(data))
    elif kind=="Live2D.Cubism.Rendering.Masking.CubismMaskTexture":
        base["maskSetting"] = data.integer()
        data.done()
    elif data.at<obj.byte_size:
        # Keep the actual script identity and bounds when this Unity build
        # omits a managed class layout. Never guess a different type's fields.
        base[tr("Нет схемы полей компонента","Component fields have no schema")] = dict(
            offset=obj.byte_start+data.at,bytes=obj.byte_size-data.at)
    return base


def field_rows(key,typ,pos,value):
    """Split long text fields without losing any property, array element or string suffix."""
    if isinstance(value,list) and len(value)>32:
        for i in range(0,len(value),32):
            seq = value[i:i+32]
            title = f"{key}  [{i}…{i+len(seq)-1}] / {len(value)}"
            text = "\n".join(f"[{i+j}]   "+fields(v) for j,v in enumerate(seq))
            yield from _segments(i,typ,pos,title,text)
    else:
        yield from _segments(key,typ,pos,str(key),fields(value))


def _segments(key,typ,pos,title,text):
    if len(text)<=65536:
        yield record(key,typ,pos,title,text)
        return
    for p in range(0,len(text),65536):
        end = min(len(text),p+65536)
        yield record(key,typ,pos,f"{title}   [{p}…{end-1}]",text[p:end])


def properties(catalog,obj,index):
    from donor_unity_preview import _relation
    typ = obj.type.name
    if typ=="MonoBehaviour" and not obj.serialized_type.node:
        tree = component(catalog,obj)
    else:
        tree = obj.read_typetree()
    for key,value in tree.items():
        if isinstance(value,dict) and set(value)=={"m_FileID","m_PathID"}:
            ptr = SimpleNamespace(file_id=value["m_FileID"],path_id=value["m_PathID"])
            if ptr.path_id:
                yield from _relation(catalog,obj,ptr,index,key)
        yield from field_rows(key,typ,obj.byte_start,value)

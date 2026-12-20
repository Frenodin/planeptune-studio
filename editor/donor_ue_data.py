"""Read cooked and editor UE4 packages and localizations from 4 Goddesses Online."""
from dataclasses import dataclass
import re
from struct import calcsize, unpack_from

from donor_gbin import require
from donor_structured import fields, record
from editor_text import tr
from four_go import ARCHIVE, CONTENT


def _payload(source, archive, name, index):
    if archive == ARCHIVE:
        path, _, tag = name.rpartition("#")
        require(path in source.rows and tag == str(index) and source.rows[path][0] == index, "PAK identity")
        return source.read(path)
    require(name == archive and name.startswith(CONTENT) and name.lower().endswith(".uasset"), "4GO content")
    if not hasattr(source, "_loose_data"):
        source._loose_data = {i:(n, size) for i,n,a,size,*_ in source.index() if a == n}
    key, n = source._loose_data[index]
    path = (source.root/key).resolve(strict=True)
    require(key == name and path.is_relative_to(source.root/CONTENT) and 0 < n <= 32 << 20
            and path.stat().st_size == n, "4GO loose file")
    return path.read_bytes()


def _string(raw, p, end):
    require(p+4 <= end, "FString")
    n, = unpack_from("<i", raw, p)
    p += 4
    if n == 0:
        return "", p
    finish = p+(n if n > 0 else -2*n)
    require(abs(n) <= 1 << 20 and p < finish <= end, "FString size")
    text = raw[p:finish].decode("utf-8" if n > 0 else "utf-16-le")
    require(text.endswith("\0"), "FString terminator")
    return text[:-1], finish


@dataclass
class Entry:
    name: str
    kind: str
    outer: int
    position: int
    owner: str = ""
    class_id: int = 0
    super_id: int = 0
    offset: int = 0
    size: int = 0
    flags: int = 0
    dependencies: tuple = ()


class Package:
    def __init__(self, raw):
        require(len(raw) >= 189 and raw[:8] == b"\xc1\x83\x2a\x9e\xfa\xff\xff\xff" and raw[-4:] == raw[:4], "UE4")
        self.raw = raw
        self.version, _, custom = unpack_from("<iii", raw, 12)
        require(self.version in (0, 482, 498, 504, 505) and 0 <= custom <= 16, "UE4 version")
        shift = 20*custom
        require(shift+185 <= len(raw), "UE4 versions")
        self.start, = unpack_from("<i", raw, shift+24)
        require(raw[shift+28:shift+37] == b"\5\0\0\0None\0", "UE4 package group")
        n, at, _, _, ne, exp, ni, imp, deps = unpack_from("<9i", raw, shift+41)
        require(shift+185 <= at <= len(raw), "UE4 name offset")
        levels, = unpack_from("<i", raw, shift+157)
        require(0 <= levels <= 1024, "UE4 level count")
        self.levels, self.level_offsets = [], []
        p = shift+161
        for _ in range(levels):
            self.level_offsets.append(p)
            label, p = _string(raw, p, at-24)
            self.levels.append(label)
        require(p+24 == at, "UE4 level list")
        self.bulk, = unpack_from("<q", raw, at-16)
        stride = 68 if self.version == 482 else 72
        require(0 < n <= 65536 and 0 <= ni <= 65536 and 0 < ne <= 65536
                and 185+shift <= at <= imp and imp+ni*28 == exp and exp+ne*stride == deps
                and deps+ne*4 <= self.start <= self.bulk <= len(raw)-4, "UE4 directory")
        self.names, self.name_offsets = [], []
        for _ in range(n):
            self.name_offsets.append(at)
            label, at = _string(raw, at, imp)
            require(label and len(label) <= 4096 and "\0" not in label, "FName string")
            self.names.append(label)
            if self.version == 0 or self.version >= 504:
                at += 4
        require(at <= imp, "FName table")
        self.imports, self.exports = [], []
        for i in range(ni):
            p = imp+28*i
            outer, = unpack_from("<i", raw, p+16)
            self.imports.append(Entry(self.fname(p+20), self.fname(p+8), outer, p, self.fname(p)))
        for i in range(ne):
            p = exp+stride*i
            cls, parent, outer, _, _, flags, size, offset = unpack_from("<5iIii", raw, p)
            require(self.start <= offset <= offset+size <= self.bulk, "Export span")
            self.exports.append(Entry(self.fname(p+12), "", outer, p, class_id=cls, super_id=parent,
                                      flags=flags, offset=offset, size=size))
        for obj in self.imports+self.exports:
            self.entry(obj.outer)
        for obj in self.exports:
            cls = self.entry(obj.class_id)
            obj.kind = cls.name if cls else "Class"
            self.entry(obj.super_id)
            require(deps+4 <= self.start, "Dependencies")
            count, = unpack_from("<i", raw, deps)
            deps += 4
            require(0 <= count <= ne+ni and deps+4*count <= self.start, "Dependency count")
            obj.dependencies = unpack_from(f"<{count}i", raw, deps)
            deps += 4*count
            for target in obj.dependencies:
                self.entry(target)

    def fname(self, p):
        index, number = unpack_from("<ii", self.raw, p)
        require(0 <= index < len(self.names) and number >= 0, "FName")
        return self.names[index]+(f"_{number-1}" if number else "")

    def entry(self, index):
        require(-len(self.imports) <= index <= len(self.exports), "Package index")
        if index:
            return self.imports[-index-1] if index < 0 else self.exports[index-1]

    def path(self, index):
        parts = []
        while index:
            require(len(parts) < 64, "Outer reference cycle")
            obj = self.entry(index)
            parts.append(obj.name)
            index = obj.outer
        return ".".join(reversed(parts)) or "None"

    def link(self, index, source):
        path = self.path(index).split(".")[0]
        if path.startswith("/Game/"):
            path = path[6:]
        elif path.startswith("/Engine/"):
            path = "Engine/Content/"+path[8:]
        else:
            return None
        for ext in (".uasset", ".umap"):
            if path+ext in source.rows:
                return path+ext
        return None


def package(source, archive, name, index):
    return Package(_payload(source, archive, name, index))


NATIVE = {
    "Vector2D":"2f", "Vector":"3f", "Rotator":"3f", "Quat":"4f", "LinearColor":"4f", "Vector4":"4f",
    "IntPoint":"2i", "Color":"4B", "Box":"6fB", "Guid":"16s", "DateTime":"q",
    "RichCurveKey":"3B6f", "FontCharacter":"4iBi",
}


class Properties:
    """Bounded UE4 tagged property stream for DataTables and exported objects."""
    def __init__(self, pkg):
        self.pkg = pkg
        self.raw = pkg.raw
        self.remaining = 1000000
        self.refs = []

    def tag(self, p, end):
        require(p+8 <= end, "Property name")
        key = self.pkg.fname(p)
        p += 8
        if key == "None":
            return "", "", "", p, p
        require(p+16 <= end and self.remaining > 0, "Property header")
        self.remaining -= 1
        typ = self.pkg.fname(p)
        size, index = unpack_from("<ii", self.raw, p+8)
        p += 16
        require(size >= 0 and index >= 0 and typ.endswith("Property"), "Property layout")
        if index:
            key += f"[{index}]"
        sub = ""
        if typ == "StructProperty":
            require(p+24 <= end, "Struct type")
            sub = self.pkg.fname(p)
            p += 24
        elif typ in ("ArrayProperty", "ByteProperty", "EnumProperty", "SetProperty"):
            require(p+8 <= end, "Element type")
            sub = self.pkg.fname(p)
            p += 8
        elif typ == "MapProperty":
            require(p+16 <= end, "Map types")
            sub = self.pkg.fname(p)+","+self.pkg.fname(p+8)
            p += 16
        elif typ == "BoolProperty":
            require(p < end and self.raw[p] in (0, 1) and not size, "BoolProperty")
            sub = bool(self.raw[p])
            p += 1
        if not self.pkg.version or self.pkg.version >= 503:
            require(p < end and self.raw[p] in (0, 1), "Property GUID")
            p += 1+self.raw[p]*16
        require(p+size <= end, "Property span")
        return key, typ, sub, p, p+size

    def parse(self, p, end, depth=0):
        require(depth <= 32, "Property depth")
        values = {}
        while True:
            key, typ, sub, start, p = self.tag(p, end)
            if not key:
                break
            # UE4 user-defined structs append a field number and GUID.
            short = re.sub(r"_\d+_[0-9A-Fa-f]{32}$", "", key)
            if short not in values:
                key = short
            require(key not in values, "Duplicate property")
            values[key] = self.value(typ, sub, start, p, depth+1)
        return values, p

    def array(self, sub, p, end, depth):
        require(p+4 <= end, "Array length")
        count, = unpack_from("<i", self.raw, p)
        require(0 <= count <= 262144 and depth <= 32, "Array count")
        p += 4
        if sub == "StructProperty":
            label = ""
            if self.pkg.version == 0 or self.pkg.version >= 500:
                key, typ, label, p, after = self.tag(p, end)
                require(key and typ == sub and after == end, "Struct array bounds")
            if label in NATIVE:
                stride = calcsize("<"+NATIVE[label])
                require(p+count*stride == end, "Native array size")
                return {label:[self.native(label, start, start+stride) for start in range(p,end,stride)]}
            values = []
            for _ in range(count):
                value, p = self.parse(p, end, depth)
                values.append(value)
            require(p == end, "Struct array length")
            return {label:values} if label else values
        if sub == "TextProperty":
            values = []
            for _ in range(count):
                value, p = self.text(p, end)
                values.append(value)
            require(p == end, "Text array length")
            return values
        if sub == "StrProperty":
            values = []
            for _ in range(count):
                value, p = _string(self.raw, p, end)
                values.append(value)
            require(p == end, "String array length")
            return values
        if count == 0:
            require(p == end, "Empty array")
            return []
        step, extra = divmod(end-p, count)
        require(not extra and step > 0, "Array stride")
        return [self.value(sub, "", off, off+step, depth+1) for off in range(p, end, step)]


    def text(self, p, end):
        require(p+5 <= end, "FText")
        flags, history = unpack_from("<Ib", self.raw, p)
        if history == -1:
            return dict(flags=flags, text=""), p+5
        require(history == 0, "FText history")
        namespace, p = _string(self.raw, p+5, end)
        key, p = _string(self.raw, p, end)
        text, p = _string(self.raw, p, end)
        return dict(flags=flags, namespace=namespace, key=key, text=text), p

    def material(self, sub, p, end):
        require(p+36 <= end, "Material input")
        output, = unpack_from("<i", self.raw, p)
        name, p = _string(self.raw, p+4, end)
        require(p+28 <= end, "Material masks")
        mask = unpack_from("<5i", self.raw, p)
        details = dict(output=output, input=name, masks=mask, expression=self.pkg.fname(p+20))
        p += 28
        if p < end:
            fmt = {"VectorMaterialInput":"3f", "Vector2MaterialInput":"2f", "ScalarMaterialInput":"f",
                   "ColorMaterialInput":"4B"}.get(sub)
            require(fmt is not None and p+4+calcsize("<"+fmt) == end, "Material constant")
            details["useConstant"], = unpack_from("<I", self.raw, p)
            details["constant"] = unpack_from("<"+fmt, self.raw, p+4)
        return {sub:details}

    def native(self, sub, p, end):
        fmt = "<"+NATIVE[sub]
        require(p+calcsize(fmt) == end, "Native width "+sub)
        value = unpack_from(fmt, self.raw, p)
        return value[0].hex() if sub == "Guid" else value

    def value(self, typ, sub, p, end, depth):
        raw = self.raw
        n = end-p
        if typ == "BoolProperty":
            return sub
        if typ == "ByteProperty" and n == 1:
            return raw[p]
        if typ in ("ByteProperty", "NameProperty", "EnumProperty"):
            require(n == 8, "Name width")
            return self.pkg.fname(p)
        if typ in ("ObjectProperty", "ClassProperty", "WeakObjectProperty", "InterfaceProperty"):
            require(n == 4, "Object width")
            ident, = unpack_from("<i", raw, p)
            if ident:
                self.refs.append(ident)
            return self.pkg.path(ident)
        if typ == "LazyObjectProperty":
            require(n == 16, "Lazy object ID")
            return {"Guid":raw[p:end].hex()}
        if typ == "MulticastDelegateProperty":
            require(n >= 4, "Delegate")
            count, = unpack_from("<i", raw, p)
            require(n == 4+count*12 and count >= 0, "Delegate entries")
            return [(self.pkg.path(unpack_from("<i",raw,q)[0]),self.pkg.fname(q+4)) for q in range(p+4,end,12)]
        if typ in ("StrProperty", "TextProperty", "AssetObjectProperty"):
            if typ != "TextProperty":
                value, cur = _string(raw, p, end)
                require(cur == end, "FString width")
                return value
            value, cur = self.text(p, end)
            require(cur == end, "FText size")
            return value
        if typ == "StructProperty":
            if sub in NATIVE:
                return {sub:self.native(sub,p,end)}
            if sub == "SmartName":
                require(n == 10, "SmartName")
                return {sub:self.pkg.fname(p), "uid":unpack_from("<H",raw,p+8)[0]}
            if sub == "EdGraphPinType":
                category, p = _string(raw, p, end)
                subtype, p = _string(raw, p, end)
                require(p+48 == end, "Pin type")
                target, a, b, c, owner = unpack_from("<5i", raw, p)
                return {sub:dict(category=category, subtype=subtype, target=self.pkg.path(target),
                                 flags=[a,b,c], owner=self.pkg.path(owner), member=self.pkg.fname(p+20),
                                 guid=raw[p+28:p+44].hex(), const=unpack_from("<i",raw,p+44)[0])}
            if sub in ("ExpressionInput", "MaterialAttributesInput") or sub.endswith("MaterialInput"):
                return self.material(sub,p,end)
            item, cur = self.parse(p, end, depth)
            require(cur == end, "Struct length")
            return {sub:item}
        if typ == "ArrayProperty":
            return self.array(sub, p, end, depth)
        sizes = {"IntProperty":"i", "FloatProperty":"f", "UInt32Property":"I", "Int64Property":"q",
                 "DoubleProperty":"d", "Int16Property":"h", "UInt16Property":"H", "UInt64Property":"Q"}
        require(typ in sizes and n == calcsize("<"+sizes[typ]), "Property type "+typ)
        return unpack_from("<"+sizes[typ], raw, p)[0]

    def rows(self, obj):
        end = obj.offset+obj.size
        props, p = self.parse(obj.offset, end)
        require("RowStruct" in props and p+8 <= end, "DataTable schema")
        guid, = unpack_from("<i", self.raw, p)
        require(guid in (0, 1) and p+8+16*guid <= end, "Object GUID")
        p += 4+guid*16
        n, = unpack_from("<i", self.raw, p)
        require(0 <= n <= 50000, "DataTable rows")
        p += 4
        keys = set()
        for _ in range(n):
            require(p+8 <= end, "DataTable key")
            key = self.pkg.fname(p)
            require(key not in keys, "DataTable duplicate")
            keys.add(key)
            pos = p
            self.refs.clear()
            values, p = self.parse(p+8, end)
            yield key, pos, values, self.refs.copy()
        require(p == end, "DataTable end")


def _locres(raw):
    require(len(raw) >= 4, "LocRes header")
    namespaces, = unpack_from("<i", raw)
    require(0 < namespaces <= 50000, "LocRes namespaces")
    pos, total = 4, 0
    for _ in range(namespaces):
        group, pos = _string(raw, pos, len(raw))
        require(pos+4 <= len(raw), "LocRes group")
        count, = unpack_from("<i", raw, pos)
        pos += 4
        require(0 <= count <= 50000-total, "LocRes entries")
        total += count
        for _ in range(count):
            at = pos
            key, pos = _string(raw, pos, len(raw))
            require(pos+4 <= len(raw), "LocRes hash")
            stamp, = unpack_from("<I",raw,pos)
            text, pos = _string(raw, pos+4, len(raw))
            yield record(key, "LocRes", at, text or key or group, f"{group}\n{key}\n0x{stamp:08X}")
    require(pos == len(raw) and total > 0, "LocRes end")


class _Labels:
    def __init__(self, source):
        self.source = source
        self.cache = {}

    def text(self, table, key):
        path = f"BluePrint/Text/{table}.uasset"
        if path not in self.source.rows or not key or key == "None":
            return "", None
        if path not in self.cache:
            pkg = Package(self.source.read(path))
            obj, = [e for e in pkg.exports if e.kind == "DataTable"]
            self.cache[path] = {k:v for k,_,v,_ in Properties(pkg).rows(obj)}
        values = self.cache[path].get(key)
        if values:
            return "\n".join(f"{k}  {v}" for k,v in values.items() if v), path
        return "", None


def _data_rows(source, pkg, obj):
    labels = _Labels(source)
    for key, pos, data, refs in Properties(pkg).rows(obj):
        kind, caption, extra, link = "DataTable", key, [], None

        def lookup(table, ident):
            nonlocal link
            title, path = labels.text(table, ident)
            if title:
                extra.append(f"{table}   #{ident}\n{title}")
                link = link or path
            return title

        if "コマンド" in data and "引数１" in data:
            kind = "OP"
            caption = f"{data['コマンド']}   "+"   ".join(str(v) for v in list(data.values())[1:] if v)
            if data["コマンド"] == 19 and data.get("引数３"):
                dialogue = lookup("AdvTextTable", data["引数３"])
                if dialogue:
                    caption = f"{data.get('引数１','')}   {dialogue}"
                    kind = "dialogue"
        elif "QuestID" in data:
            kind = "quest"
            caption = lookup("QuestMissionText", key) or data.get("name") or key
            lookup("QuestMissionText", key+"_mission")
            lookup("QuestMissionText", key+"_descript")
        elif "アイテム名ID" in data:
            kind = "item"
            caption = lookup("itemNametable", key) or key
            lookup("ItemInfoTable", key+"_info")
        elif "名前" in data and "SP" in data:
            kind = "skill"
            caption = lookup("skillInfoTable", data["名前"]) or data["名前"] or key
            lookup("skillInfoTable", data["名前"]+"_info")
        elif obj.name == "CharaDataTable":
            caption = lookup("CharaNameTable", key) or key
        elif "日本語" in data:
            kind = "GSTR"
            caption = data["日本語"] or data.get("英語") or key
        if not link:
            for ref in refs:
                link = pkg.link(ref, source)
                if link:
                    break
        details = f"{obj.name}   #{key}\n"+fields(data)
        if extra:
            details += "\n\n"+"\n\n".join(extra)
        yield record(key, kind, pos, caption, details, link)


def _properties(pkg, obj):
    """Show tagged values where present, and identify any native payload by span."""
    p, end = obj.offset, obj.offset+obj.size
    result = []
    # Native classes with non-property prefixes (e.g. AssetImportData) do not
    # start with FPropertyTag. Only try a valid key and type at the export start.
    if p+16 <= end:
        key, number, typ, zero = unpack_from("<4i", pkg.raw, p)
        if (0 <= key < len(pkg.names) and number >= 0 and not zero and 0 <= typ < len(pkg.names)
                and pkg.names[typ].endswith("Property")):
            try:
                props, p = Properties(pkg).parse(p, end)
                result.append(fields(props))
            except ValueError as ex:
                result.append(tr("Неразобранные свойства", "Unparsed properties")+"   "+str(ex))
    if p < end:
        result.append(tr("Данные класса", "Class data")+f"  0x{p:X}   {end-p} B")
    return result


def ue_rows(source, archive, name, index):
    if name.startswith(f"ue4/{index}/registry/") or name.partition("#")[0].endswith("/AssetRegistry.bin"):
        from donor_ue_registry import selected
        registry = selected(source,archive,name,index)
        if name.startswith("ue4/"):
            yield from registry.rows(name)
        else:
            yield from registry.summary()
        return
    if name.split("#")[0].lower().endswith(".locres"):
        yield from _locres(_payload(source, archive, name, index))
        return
    path = name.partition("#")[0]
    if not path.lower().endswith((".uasset",".umap")):
        from donor_ue_resources import resource_rows
        yield from resource_rows(source,path,_payload(source,archive,name,index))
        return
    pkg = package(source, archive, name, index)
    if name.partition("#")[0].endswith(".umap"):
        from donor_ue_locations import summary_links
        yield from summary_links(source,pkg,name.partition("#")[0],index)
    for obj in pkg.exports:
        if obj.kind == "DataTable":
            yield from _data_rows(source, pkg, obj)
    for i, obj in enumerate(pkg.exports, 1):
        info = [f"Export #{i}   0x{obj.position:X}   ·   {obj.size} B   ·   0x{obj.flags:X}",
                pkg.path(i), "Class   "+pkg.path(obj.class_id), "Super   "+pkg.path(obj.super_id)]
        if obj.dependencies:
            info.append(tr("Зависимости","Dependencies"))
            info.extend(f"#{j}   {pkg.path(j)}" for j in obj.dependencies)
        if obj.kind != "DataTable":
            info.extend(_properties(pkg, obj))
        yield record(i, obj.kind, obj.offset, obj.name, "\n".join(info), pkg.link(obj.class_id, source))
    for j, obj in enumerate(pkg.imports, 1):
        title = pkg.path(-j)
        details = f"Import #{-j}\n{obj.owner}  {obj.kind}\nOuter   #{obj.outer}   {pkg.path(obj.outer)}"
        yield record(-j, "Import", obj.position, title, details, pkg.link(-j,source))
    for i, level in enumerate(pkg.levels):
        key = level.removeprefix("/Game/")+".umap"
        yield record(i, "Level", pkg.level_offsets[i], level, level, key if key in source.rows else None)
    for i in range(0, len(pkg.names), 64):
        part = pkg.names[i:i+64]
        text = "\n".join(f"#{k}   0x{pkg.name_offsets[k]:X}   {v}" for k,v in enumerate(part,i))
        yield record(i, "FName", pkg.name_offsets[i], f"FName  [{i} … {i+len(part)-1}]", text)

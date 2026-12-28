"""GBIN/GSTR column descriptors and edition-specific record identities."""
from pathlib import PurePosixPath
import re
from struct import Struct, unpack_from

from editor_text import tr


def require(ok, part):
    if not ok:
        raise ValueError(part)


def label(buf, encoding="cp932"):
    raw = buf.partition(b"\0")[0]
    # Some localized archives contain both the original and the new encoding.
    for codec in (encoding, "cp932" if encoding != "cp932" else "utf-8"):
        try:
            return raw.decode(codec)
        except UnicodeDecodeError:
            pass
    return raw.decode(encoding, "backslashreplace")


def encoding_for(game, path, archive=""):
    if "/ko/" in path:
        return "cp949"
    if game in (12, 21) or (game == 4 and not path.startswith("database/")):
        return "utf-8"
    if game == 5 and "_cn" in archive.lower():
        return "utf-8"
    return "cp932"


class Gbin:
    """Reject malformed pointers before emitting the first record."""

    def __init__(self, data, encoding="cp932"):
        self.data = data
        self.encoding = encoding
        head = data[:4] in (b"GSTL", b"GSTB")
        base = 0 if head else len(data)-64
        require(base >= 0 and len(data) >= 64, "GBIN header")
        sig = data[base:base+4]
        require(sig in (b"GBNL", b"GBNB", b"GSTL", b"GSTB"), "GBIN / GSTR")
        self.kind = sig.decode()
        self.order = order = "<" if sig.endswith(b"L") else ">"
        start, count, stride, n, schema, nstrings, strings, pointer = unpack_from(order+"8I", data, base+20)
        end = len(data) if head else base
        require((64 if head else 0) <= start and 0 < stride <= 1 << 20 and start+count*stride <= schema
                and 0 < n <= 4096 and 0 < count <= 50000 and count*n <= 1000000
                and schema+n*4 <= end and pointer in (0, 4, 8)
                and (not strings or schema+n*4 <= strings <= end), "GBIN layout")
        self.start, self.count, self.stride = start, count, stride
        self.strings = strings
        cols = [unpack_from(order+"HH", data, schema+i*4) for i in range(n)]
        self.types = {off: t for t, off in cols}
        self.layout = {}
        formats = {0:"I", 1:"B", 2:"H", 3:"f", 5:"Q" if pointer == 8 else "I", 6:"Q"}
        for i, (t, off) in enumerate(cols):
            after = cols[i+1][1] if i+1 < n else stride
            require(off < after <= stride, "GBIN field")
            fmt = Struct(order+formats[t]) if t in formats else None
            if fmt:
                require(off+fmt.size <= after, "GBIN width")
            self.layout[off] = (t, after, fmt)

        references = set()
        for off, (t, _, fmt) in self.layout.items():
            if t == 5:
                references.update(fmt.unpack_from(data, pos+off)[0] for pos in self.positions())
        self.labels = {0xffffffff: None, 0xffffffffffffffff: None}
        references.difference_update(self.labels)
        require(nstrings == len(references) and bool(strings) == bool(nstrings), "GBIN string count")
        previous = strings-1
        for off in sorted(references):
            at = strings+off
            require(previous < at < end and (off == 0 or data[at-1] == 0), "GBIN string pointer")
            previous = data.find(b"\0", at, end)
            require(previous >= at, "GBIN string terminator")
            self.labels[off] = label(data[at:previous], encoding)

    def positions(self):
        return range(self.start, self.start+self.count*self.stride, self.stride)

    def value(self, pos, off):
        t, after, fmt = self.layout[off]
        if not fmt or t == 1 and after-off >= 8:
            raw = self.data[pos+off:pos+after]
            if t == 1:
                return label(raw, self.encoding)
            return raw.hex(" ")
        return fmt.unpack_from(self.data, pos+off)[0]

    def names(self, id_at, title_at):
        """Only resolve a title when the source table identifies one record."""
        require(self.types.get(id_at) in (0, 2) and self.types.get(title_at) in (1, 5), "GBIN names")
        result = {}
        for pos in self.positions():
            ident = self.value(pos, id_at)
            name = self.value(pos, title_at)
            if self.types[title_at] == 5:
                name = self.labels[name]
            result[ident] = None if ident in result else name
        return {k:v for k,v in result.items() if k and v}

    def fields(self, pos, names):
        texts, lines = [], []
        if min(self.layout):
            lines.append("+000   HEX   "+self.data[pos:pos+min(self.layout)].hex(" "))
        for off, (t, after, fmt) in self.layout.items():
            value = self.value(pos, off)
            used = fmt.size if fmt else after-off
            if t == 5:
                text = self.labels[value]
                if text:
                    texts.append(text)
                value = ("—" if text is None else text)+f"   [0x{value:08X}]"
            elif t == 1 and isinstance(value, str):
                if value:
                    texts.append(value)
                raw = self.data[pos+off:pos+after]
                used = len(raw.partition(b"\0")[0])
            elif t in (0, 2, 6) and value >= (1 << (used*8-1)):
                value = f"{value}   ({value-(1 << (used*8))})"
            if off+used < after:
                tail = self.data[pos+off+used:pos+after]
                if any(tail):
                    value = f"{value}   +{off+used:03} HEX {tail.hex(' ')}"
            suffix = "   ·   "+names[off] if off in names else ""
            lines.append(f"+{off:03}   T{t}   {value}{suffix}")
        return texts, lines


# Offsets differ between the three PC games, Sega Hard Girls and the console editions.
# (stride, ID, title, model). Never assume an actor's battle ID is its portrait ID.
ACTORS = {
    1:(1288, 4, 8, 50), 2:(1288, 4, 8, 50), 3:(1308, 8, 12, 54),
    4:(208, 4, 8, 16), 5:(1528, 8, 14, 62), 12:(360, 4, 336, 6),
    15:(1128, 4, 8, 50), 16:(1288, 4, 8, 50), 17:(1288, 4, 8, 50),
}
ITEMS = {1:292, 2:292, 3:292, 4:128, 5:296, 15:408, 16:292, 17:420}
# (stride, script ID). SHG adds a word after the script number.
SKILLS = {1:(240,232), 2:(240,232), 3:(244,236), 4:(136,120), 5:(272,260),
          15:(232,224), 16:(240,232), 17:(240,232)}


def profile(db, path, game):
    """Return kind, key offset and verified field labels. Fall back to the row ordinal."""
    stem = PurePosixPath(path.split("#")[0]).stem
    t, width = db.types, db.stride
    if db.kind.startswith("GST"):
        mid = 8 if width == 24 else 4
        if t == {0:5, mid:0, mid*2:5}:
            return "GSTR", mid, {0:tr("Ключ", "Key"), mid:"ID", mid*2:tr("Текст", "Text")}
    title = tr("Название", "Name")
    desc = tr("Описание", "Description")
    model = tr("Модель", "Model")
    if game in ACTORS:
        stride, ident, text, mesh = ACTORS[game]
        actor = re.fullmatch(r"(stcharamonster|stcharaplayer|dbcharaenemy|dbcharaplayer)\d*", stem)
        stars = game == 12 and re.fullmatch(r"001/[^#]+\.gbin#691[678]", path)
        if ((actor or stars) and width == stride and t.get(ident) == 2 and t.get(mesh) == 2
                and t.get(text) in (1, 5)):
            player = "player" in stem or path.endswith("#6918")
            labels = {ident:"ID", text:title, mesh:model}
            if player and game == 12:
                labels.update({10:model, 12:model+" HDD"})
            return "player" if player else "enemy", ident, labels
    if re.fullmatch(r"(st|db)item\d*", stem) and width == ITEMS.get(game) and t.get(8) == 5:
        ident = 2 if game == 4 else 4
        if t.get(ident) in (0, 2):
            labels = {ident:"ID", 8:title, width-(8 if game == 4 else 4):desc}
            if game in (1, 2, 3, 5, 16, 17):
                labels.update({12:model, 14:tr("Расцветка", "Colour")})
            if game in (1, 2, 3):
                labels.update({156:tr("Маска героев", "Owner mask"), 160:tr("Категория", "Category"),
                               164:tr("Значок", "Icon"), 166:tr("Лимит", "Limit"),
                               168:tr("Покупка", "Buy"), 172:tr("Продажа", "Sell")})
            if game == 4:
                labels.update({44:model, 46:model+" HDD", 50:tr("Расцветка", "Colour"),
                               51:tr("Расцветка HDD", "HDD colour")})
            return "item", ident, labels
    if re.fullmatch(r"(st|db)skill\d*", stem) and game in SKILLS:
        stride, script = SKILLS[game]
        if width == stride and t.get(0) == 2 and t.get(2) == 2 and t.get(script) == 0:
            return "skill", 0, {0:"ID", 8 if game == 4 else 4:title,
                                script:tr("Сценарий", "Script"), width-(8 if game == 4 else 4):desc}
    if re.fullmatch(r"stquest(?:\d*|_)", stem) and width == 204 and t.get(4) == 5 and all(
            t.get(p) == 0 for p in (0, *range(8, 76, 4))):
        return "quest", 0, {0:"ID", 4:title, 192:tr("Регион", "Region"),
                            196:tr("Заказчик", "Client"), 200:desc}
    if stem == "dbquest" and width == 136 and t.get(0) == 2 and t.get(8) == 5:
        return "quest", 0, {0:"ID", 8:title, 128:desc}
    if (re.sub(r"\d+$", "", stem), width) in (("stmotionportrait",36), ("dbmotionportrait",40)):
        pose = 6 if width == 36 else 4
        if t.get(0) == t.get(pose) == 2:
            return "portrait", 0, {0:tr("Портрет", "Portrait"), pose:tr("Выражение", "Expression")}
    from donor_gbin_profiles import profile as extended_profile
    return extended_profile(db, path, game) or (db.kind, None, {})


def quest_names(path, game, related, encoding):
    result = {}
    if related is None or game not in ACTORS or game == 4:
        return result
    for table, stride, ident, title in (("stitem", ITEMS[game], 4, 8),
                                       ("stcharamonster", *ACTORS[game][:3])):
        try:
            lookup = Gbin(related(path+table+".gbin"), encoding)
            if lookup.stride == stride:
                result[table] = lookup.names(ident, title)
        except (KeyError, ValueError, OSError):
            # Missing or ambiguous companions must never hide the selected table.
            continue
    return result


def table(data, name, game, *, related=None, paths=None, archive=""):
    path = name.replace("\\", "/").lower()
    folder = path.rpartition("/")[0]+"/" if "/" in path else "database/"
    encoding = encoding_for(game, path, archive)
    db = Gbin(data, encoding)
    kind, id_at, names = profile(db, path, game)
    if kind.startswith("GBIN_"):
        from donor_gbin_profiles import rows
        yield from rows(db, path, game, kind, id_at, names, folder, archive, paths, related)
        return
    references = quest_names(folder, game, related, encoding) if kind == "quest" and db.stride == 204 else {}
    equipment = None
    if (game == 1 and kind == "player" and db.stride == 1288 and
            all(db.types.get(k) == 0 for k in (172, 184, 188, 192))):
        from donor_gbin_links import Companions
        equipment = Companions(game, folder, archive, paths, related, encoding)
    for ordinal, pos in enumerate(db.positions()):
        ident = db.value(pos, id_at) if id_at is not None else ordinal
        group, link = kind, ""
        texts, lines = db.fields(pos, names)
        info = []
        if equipment is not None:
            for off, label in ((172, tr("Оружие", "Weapon")), (184, tr("Костюм", "Costume")),
                               (188, tr("Аксессуар", "Accessory")), (192, "HDD")):
                code = db.value(pos, off)
                if code:
                    item, dest = equipment.item(code)
                    if dest:
                        info.append(f"+{off:03}   →   {label}   #{code}   {item}")
                        link = link or dest
        elif kind == "skill":
            if game != 4:
                pair = db.value(pos, 2)
                if pair:
                    info.append(f"+002   →   #{pair}")
            if game == 2 and db.data[pos+25] == 6:
                group = "EXE"
            script = db.value(pos, SKILLS[game][1])
            if script:
                link = f"skill/{script:05}/main.cl3"
                if paths is not None and link not in paths and link[:-3]+"dat" in paths:
                    link = link[:-3]+"dat"
                info.append("→ "+link)
        elif kind == "quest" and db.stride == 204:
            mode = db.value(pos, 8) & 3
            for off in (*range(12, 44, 8), *range(52, 76, 8)):
                target, qty = db.value(pos, off), db.value(pos, off+4)
                reward = off >= 52
                if not target or not qty or not reward and mode not in (1, 2):
                    continue
                dest = "stitem" if reward or mode == 1 else "stcharamonster"
                title = references.get(dest, {}).get(target)
                if not reward:
                    link = folder+dest+".gbin"
                what = tr("Награда", "Reward") if reward else tr("Цель", "Target")
                note = f"#{target}   × {qty}"+("   "+title if title else "")
                info.append(f"+{off:03}   →   {note}   ·   {what}   ·   {dest}")
                if title:
                    texts.append(what+"   "+note)
        elif kind == "portrait":
            pose_at = 6 if db.stride == 36 else 4
            texts.append(f"{names[0]} #{ident}   ·   {names[pose_at]} #{db.value(pos, pose_at)}")
            base = "event/mp/" if db.stride == 36 else "event/chara/mp/"
            picture = f"{base}{ident:03}1/tex_all.tid"
            if paths is not None and picture in paths:
                link = picture
        elif kind == "item" and game in (1, 2, 3) and paths is not None:
            model, variant = db.value(pos, 12), db.value(pos, 14)
            if model and variant:
                for folder_name, part in {0:(("weapon","r_weapon"),("weapon","l_weapon")),
                        3:(("chara","002"),), 4:(("accessory","head"),("accessory","equip_06"))}.get(
                            db.value(pos, 160), ()):
                    mesh = f"model/{folder_name}/{model:03}/{part}.ism2"
                    if mesh in paths:
                        link = mesh
                        break
        if not texts:
            texts.append("   ·   ".join(lines[:3]))
        info.append(f"{db.kind}   ·   {tr('Строка', 'Row')} {ordinal}   ·   {db.stride} B   ·   {len(db.layout)} T")
        yield dict(key=str(ident), kind=group, offset=pos, text="\n".join(texts),
                   fields="\n".join(info+lines), link=link)

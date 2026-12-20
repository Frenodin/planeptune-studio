"""Ninja Wars GameData text tables, scenario instructions and file references."""
import re
from struct import iter_unpack, unpack_from

from action_u import words
from donor_gbin import label, require
from donor_structured import fields, record
from editor_text import tr


class TextTable:
    """TTB0 stores a key-sorted directory and parallel locale arrays in row order."""
    def __init__(self, raw):
        require(raw[:4] == b"TTB0", "TTB0")
        head, groups, locales, n, mask, catalog, entries, table, strings = words(raw,4,9)
        require(0 < n <= 50000 and 0 < groups <= n and 0 < locales == mask.bit_count()
                and head == catalog == 176 and catalog+groups*16 == entries
                and entries+n*8 == table and table+locales*(4+n*16) == strings <= len(raw), "TTB layout")
        self.raw = raw
        self.entries = [None]*n
        self.by_id = {}
        index = 0
        for g in range(groups):
            group, flags, count, off = words(raw,catalog+g*16,4)
            require(index*8 == off and index+count <= n and not (flags & ~mask), "TTB group")
            for j in range(index, index+count):
                p = entries+8*j
                key, pos = words(raw,p,2)
                require(0 <= pos < n and self.entries[pos] is None, "TTB key")
                self.entries[pos] = (key, p, group, flags)
                self.by_id.setdefault(key,[]).append(pos)
            index += count
        require(index == n, "TTB entries")
        self.languages = {}
        cursor = table
        expected = 0
        for slot in range(32):
            if not (mask >> slot & 1):
                continue
            offset, = words(raw,48+slot*4)
            require(cursor == table+offset, "TTB language offset")
            code = raw[cursor:cursor+4].decode("ascii")
            require(re.fullmatch("[a-z]{2}[A-Z]{2}",code) and code not in self.languages, "TTB language")
            rows = []
            cursor += 4
            for _ in range(n):
                off, size, arg, status = words(raw,cursor,4)
                cursor += 16
                p = strings+off
                require(off == expected and p+size <= len(raw), "TTB string offset")
                text = ""
                if size:
                    require(raw[p+size-1] == 0 and b"\0" not in raw[p:p+size-1], "TTB string")
                    text = raw[p:p+size-1].decode("utf-8")
                rows.append((p,size,arg,status,text))
                expected += size
            self.languages[code] = rows
        require(cursor == strings and expected+strings == len(raw), "TTB end")

    def labels(self, key):
        indices = self.by_id.get(key,())
        if key and len(indices) == 1:
            return [f"{lang}   {rows[indices[0]][4]}" for lang, rows in self.languages.items() if rows[indices[0]][4]]
        return []

    def records(self):
        for i,(key,pos,group,flags) in enumerate(self.entries):
            info = [f"TTB0   [{i}]   {key:08X}   ·   {group:08X}   ·   0x{flags:X}"]
            captions = []
            for lang, rows in self.languages.items():
                p, size, a, b, text = rows[i]
                info.append(f"{lang}   0x{p:X}   {size} B   {a}   {b}\n{text}")
                if text:
                    captions.append(f"{lang}   {text}")
            yield record(key, lang_kind(captions), pos, "\n".join(captions[:2]) or f"TTB0   [{i}]","\n".join(info))


def lang_kind(values):
    return "GSTR" if values else tr("Пустая строка", "Empty text")


# Width in 32-bit words, including the opcode. These are the observed a001
# instructions. The three early scripts use the preceding opcode numbering.
WIDTHS = {
    0:3, 1:7, 2:8, 3:5, 4:3, 5:3, 6:4, 7:6, 8:6, 9:7, 10:4, 11:2, 12:3, 13:2,
    14:8, 15:3, 16:2, 17:2, 18:2, 19:2, 20:2, 23:4, 24:6, 25:5, 26:6, 27:2, 29:4,
    30:4, 31:2, 32:3, 33:1, 34:1, 38:3, 39:1, 40:3, 41:6, 42:1, 43:1, 44:5, 45:2, 46:3,
}


def scenario(raw, name):
    require(raw[:4] == b"a001" and len(raw) >= 64, "TSC header")
    version, variant, n, pool, head, start, code = words(raw,4,7)
    require((version,variant,head,start,code) == (1,0,32,64,64) and 0 < n <= 50000
            and start+n*4 <= pool <= len(raw) and pool%16 == 0, "TSC bounds")
    strings = []
    if pool < len(raw):
        first, = words(raw,pool)
        require(pool < first <= len(raw) and first%16 == 0, "TSC string directory")
        ptrs = list(words(raw,pool,(first-pool)//4))
        while ptrs and not ptrs[-1]:
            ptrs.pop()
        for p,q in zip(ptrs,ptrs[1:]+[len(raw)]):
            require(first <= p < q <= len(raw) and raw[q-1] == 0 and b"\0" not in raw[p:q-1], "TSC string")
            strings.append((p,label(raw[p:q-1],"utf-8")))
    early = name.lower().rsplit("/",1)[-1] in ("main0000.tsc","main0010.tsc","s0115.tsc")
    used = set()
    p = start
    for i in range(n):
        op, = words(raw,p)
        kind = op+1 if early and op >= 22 else op
        stride = 4*WIDTHS.get(kind,0)
        require(0 < stride <= pool-p, "TSC opcode")
        args = unpack_from(f"<{stride//4-1}i",raw,p+4)
        caption = f"OP {op}   "+"   ".join(str(a) for a in args)
        info = [f"a001   [{i}]   OP {op}", fields(dict(args=args))]
        key, role = str(i), "OP"
        if kind in (32,38):
            idx = args[-1]
            require(0 <= idx < len(strings), "TSC string index")
            used.add(idx)
            off, value = strings[idx]
            info.append(f"#{idx}   0x{off:X}   {value}")
            if value:
                key, caption = value, f"{value}   ·   {caption}"
                if kind == 32:
                    role = tr("ID реплики", "Line ID")
        yield record(key, role, p, caption.rstrip(), "\n".join(info))
        p += stride
    require(0 <= pool-p < 16 and not any(raw[p:pool]) and len(used) == len(strings), "TSC end")


def _link(source, key):
    options = source._structured_paths.get(key.lower(),())
    return options[0] if len(options) == 1 else None


def catalog(raw, source):
    n, groups = words(raw,0,2)
    require(0 < groups <= n <= 50000, "ADF header")
    byid = {}
    p = 8
    for i in range(n):
        key, mode, size = words(raw,p,3)
        require(0 < size <= 512 and p+12+size <= len(raw), "ADF name")
        path = raw[p+12:p+12+size].decode("ascii")
        byid.setdefault(key,set()).add(path)
        yield record(key, "ADF", p, path, f"[{i}]   {key:08X}   {mode:08X}",_link(source,path))
        p += 12+size
    for i in range(groups):
        key,count = words(raw,p,2)
        require(0 < count <= 1024 and p+8+count*8 <= len(raw), "ADF group")
        detail = []
        for mode, ident in iter_unpack("<II", raw[p+8:p+8+count*8]):
            require(ident in byid, "ADF reference")
            detail.append(f"{mode:08X}   {ident:08X}   "+", ".join(sorted(byid[ident])))
        yield record(key, "ADF GROUP", p, f"#{i}   {key:08X}", "\n".join(detail))
        p += 8+count*8
    require(p == len(raw), "ADF end")


def ninja_rows(raw, base, name, source):
    from donor_ninja_fx import supported,bank,external
    if supported(name):return bank(source,name.partition("/0#")[0]).rows(int(name[-1]))
    key = name.lower()
    if key.startswith("fxed/") and (key.endswith(".fbin") or ".cat/0#" in key):
        return external(source,name.rsplit(".",1)[0]).data_rows(raw,base,name)
    if key.endswith(".ttb"):
        return TextTable(raw).records()
    if key.endswith(".tsc"):
        return scenario(raw,name)
    if key.endswith(".adf"):
        return catalog(raw,source)
    if key.endswith(".bin"):
        from donor_ninja_tables import table_rows
        return table_rows(raw,name,source)
    if ".cat/5#" in key:
        from donor_ninja_ui import cat_rows
        return cat_rows(raw,base,name)
    if key.startswith("binary/") and ".cat/0#" in key and not key.startswith("binary/texture.cat/"):
        from donor_ninja_binary import data_rows
        return data_rows(raw, base, name, source)
    from donor_ninja_assets import data_rows
    return data_rows(raw, base, name, source)

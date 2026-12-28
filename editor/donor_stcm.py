"""Read the code, symbols, global records and embedded event tables of STCM2."""
from collections import defaultdict
from math import isfinite
import re
from struct import unpack_from

from donor_gbin import Gbin, encoding_for, label, require
from editor_text import tr


def value_text(data, order, encoding, strings=True, short=False):
    """The value header gives element dimensions. It has no string type tag."""
    raw, sep, padding = data.partition(b"\0")
    msg = ""
    if strings and raw and sep and not any(padding):
        text = label(raw, encoding)
        if all(c.isprintable() or c in "\r\n\t" for c in text) and (
                len(data) > 4 or len(raw) >= 2 or short):
            if len(data) != 4:
                return text, repr(text)
            msg = text
    if len(data) == 4:
        number, = unpack_from(order+"i", data)
        real, = unpack_from(order+"f", data)
        value = f"{number}   ·   0x{number & 0xffffffff:08X}"
        if isfinite(real) and 1e-8 <= abs(real) <= 1e10:
            value += f"   ·   f32 {real}"
        return msg, value+("   ·   "+repr(msg) if msg else "")
    return "", data.hex(" ")


def speakers(related, game, encoding):
    if related is None or game not in (1, 2, 3, 5, 16, 17):
        return {}
    path = ("database_en/" if game == 16 else "database/")+"strevent.gstr"
    result = {}
    try:
        db = Gbin(related(path), encoding)
        if db.types != {0:5, 4:0, 8:5}:
            return {}
        for pos in db.positions():
            key = db.labels[db.value(pos, 0)] or ""
            match = re.fullmatch(r"IDS_EVT_TITLE_NAME_SUB_(\d+)", key)
            if match:
                code = int(match[1])
                name = db.labels[db.value(pos, 8)]
                if db.value(pos, 4) == 7100+code:
                    result[code] = None if code in result else (name, path)
    except (ValueError, KeyError, OSError):
        return {}
    return result


def event_table(raw, start, game, related, encoding, title):
    db = Gbin(raw, encoding)
    classic = db.stride == 36 and db.types == {i:5 if i == 32 else 0 for i in range(0, 36, 4)}
    pair = {392:(368,384), 3712:(3680,3704)}.get(db.stride)
    if pair and (db.types.get(0) != 0 or any(db.types.get(k) != 5 for k in pair)):
        pair = None
    talk = classic or pair or title == "GBIN_EVENT_TALK" and db.types.get(0) == 0
    lookup = speakers(related, game, encoding) if classic else {}
    names = {0:"ID"} if talk else {}
    if classic:
        names.update({20:tr("Имя", "Name"), 32:tr("Текст", "Text")})
        if game == 1:
            names[28] = tr("Голос", "Voice ID")
    elif pair:
        names.update({pair[0]:tr("Имя", "Name"), pair[1]:tr("Текст", "Text")})
    for i, pos in enumerate(db.positions()):
        ident = db.value(pos, 0) if talk else i
        link = ""
        texts, lines = db.fields(pos, names)
        if classic:
            speaker, link = lookup.get(db.value(pos, 20)) or ("", "")
            if speaker:
                texts.insert(0, speaker)
        lines.insert(0, f"{title}   ·   {db.kind}   [{i}]   ·   {db.stride} B")
        row = dict(key=str(ident), kind="dialogue" if talk else db.kind,
                   offset=start+pos, text="\n".join(texts) or f"{db.kind}   #{ident}",
                   fields="\n".join(lines), link=link)
        if game == 1 and classic:
            row["voiceId"] = db.value(pos, 28)
        yield row


class Script:
    def __init__(self, data, encoding):
        require(len(data) >= 64 and data[:6] in (b"STCM2L", b"STCM2B"), "STCM2")
        self.data, self.encoding = data, encoding
        self.order = "<" if data[5:6] == b"L" else ">"
        end, exports, version, collection = self.words(32)
        marker = data.find(b"CODE_START_\0", 64, end)
        limit = end-12
        require(marker >= 0 and marker+12 <= limit and exports <= 50000
                and end+exports*40 <= len(data) and data[limit:end] == b"EXPORT_DATA\0",
                "STCM2 sections")
        self.start = data.find(b"GLOBAL_DATA\0", 64, marker)+12
        self.marker = marker
        self.ops = {}
        self.names = defaultdict(list)
        self.globals = set()
        self.references = []
        self.dependencies = []
        self.debug = {}
        self.symbols = []
        ids, = unpack_from(self.order+"I", data, 60)
        if version == 2 and ids:
            require(end+40*exports+136 <= ids <= len(data) and data[ids-136:ids-128] == b"ID_TEXT\0",
                    "STCM2 ID_TEXT")
            count = self.words(ids-128)[0]
            require(count <= 50000 and ids+4*count <= len(data), "STCM2 symbol count")
            for ptr in range(ids, ids+count*4, 4):
                off, = unpack_from(self.order+"I", data, ptr)
                require(ids+count*4 <= off < len(data), "STCM2 symbol offset")
                stop = data.find(b"\0", off)
                require(stop != -1, "STCM2 symbol name")
                self.symbols.append(label(data[off:stop], encoding))
        pos = marker+12
        while pos < limit:
            require(pos+16 <= limit and len(self.ops) < 50000, "STCM2 command")
            flag, op, count, size = self.words(pos)
            require(flag in (0, 1) and 16+count*12 <= size <= limit-pos and count <= 1024, "STCM2 size")
            self.ops[pos] = (flag, op, count, size)
            if flag:
                self.references.append(op)
            boundary = pos+16+count*12
            local = set()
            for arg in range(pos+16, boundary, 12):
                at, x, _ = unpack_from(self.order+"3I", data, arg)
                if at < 0x40000000:
                    if boundary <= at <= pos+size-16:
                        local.add(at)
                    else:
                        self.global_ref(at)
                elif at == 0xffffff41:
                    self.references.append(x)
            if version == 2 and boundary+16 <= min(local, default=pos+size):
                symbol, source, line, length = self.words(boundary)
                if length == 16:
                    require(not ids or max(symbol, source) < len(self.symbols), "STCM2 symbol")
                    self.debug[pos] = (symbol, source, line)
                    boundary += 16
            for at in sorted(local):
                require(boundary <= at and not any(data[boundary:at]), "STCM2 value overlap")
                boundary = self.value_end(at, pos+size)
            require(not any(data[boundary:pos+size]), "STCM2 unreferenced value")
            pos += size
        require(all(p in self.ops for p in self.references), "STCM2 code reference")
        for ptr in range(end, end+exports*40, 40):
            flag, key, addr = unpack_from(self.order+"I32sI", data, ptr)
            require(flag in (0, 1) and (flag or addr in self.ops), "STCM2 export")
            if flag:
                self.global_ref(addr)
            self.names[addr].append(label(key, encoding))
        if collection:
            require(collection == end+exports*40+16 and collection+64 <= len(data)
                    and data[collection-16:collection] == b"COLLECTION_LINK\0", "STCM2 collection")
            _, start, n, _ = self.words(collection)
            require(n <= 50000 and collection+64 <= start and start+n*32 <= len(data),
                    "STCM2 link table")
            for pos in range(start, start+32*n, 32):
                path, key, _, _ = self.words(pos)
                names = []
                for off in (path, key):
                    if not off and names:
                        names.append("")
                        continue
                    require(start+32*n <= off < len(data), "STCM2 link offset")
                    stop = data.find(b"\0", off)
                    require(stop != -1, "STCM2 link name")
                    names.append(label(data[off:stop], encoding))
                self.dependencies.append((pos, *names))

    def words(self, pos):
        return unpack_from(self.order+"4I", self.data, pos)

    def global_ref(self, at):
        require(self.start >= 76 and self.start <= at <= self.marker-16 and not at % 4, "STCM2 global")
        self.globals.add(at)

    def value_end(self, at, limit):
        _, width, count, size = self.words(at)
        require(width and count and size and at+16+size <= limit, "STCM2 value")
        return at+16+size

    def symbol(self, addr):
        return " / ".join(self.names.get(addr, ()))

    def code(self):
        for pos, (flag, op, count, size) in self.ops.items():
            notes = list(self.names.get(pos, ()))
            fields = [f"0x{op:08X}   ·   {size} B   ·   {count} args"]
            if pos in self.debug:
                symbol, source, line = self.debug[pos]
                if self.symbols:
                    notes.append(self.symbols[symbol])
                    fields.append(f"ID_TEXT   #{symbol}   {self.symbols[symbol]}\n"
                                  f"#{source}   {self.symbols[source]}   ·   {line}")
                else:
                    fields.append(f"ID_TEXT   #{symbol}   #{source}   ·   {line}")
            if flag:
                notes.append("→ "+(self.symbol(op) or f"0x{op:06X}"))
            for i in range(count):
                at, x, y = unpack_from(self.order+"3I", self.data, pos+16+i*12)
                arg = f"[{i}]   0x{at:08X}   0x{x:08X}   0x{y:08X}"
                if at in self.globals:
                    arg += f"   → GLOBAL 0x{at:06X} "+self.symbol(at)
                elif at < 0x40000000:
                    kind, width, n, length = self.words(at)
                    value = self.data[at+16:at+16+length]
                    msg, display = value_text(value, self.order, self.encoding, not kind, op == 1551)
                    if msg:
                        notes.append(msg)
                    arg += f"   = {display}   [{kind} · {width} × {n} · {length} B]"
                elif at == 0xffffff41:
                    arg += f"   → 0x{x:06X} "+self.symbol(x)
                fields.append(arg)
            yield dict(key=str(op), kind="CALL" if flag else "OP", offset=pos,
                       text="\n".join(notes) or f"OP {op}   ·   {count} args", fields="\n".join(fields))

    def global_ranges(self):
        if self.start < 76:
            return
        pos = self.start
        # Explicit references bound the gaps, which can include unreferenced
        # values followed by alignment padding. Never scan inside a payload.
        for anchor in sorted(self.globals)+[self.marker]:
            require(pos <= anchor, "STCM2 global overlap")
            while pos < anchor:
                if pos+16 <= anchor:
                    kind, width, count, size = self.words(pos)
                    if (kind in (0, 1, 2) and 0 < size <= anchor-pos-16 and
                            (size == width*count*(8 if kind == 2 else 4)
                             or kind == 0 and width == count == 1 and size > 4)):
                        yield pos, pos+16+size, True
                        pos += 16+size
                        continue
                next_word = min(anchor, (pos+4) & ~3)
                if any(self.data[pos:next_word]):
                    yield pos, anchor, False
                    pos = anchor
                else:
                    pos = next_word
            if anchor < self.marker:
                pos = self.value_end(anchor, self.marker)
                yield anchor, pos, True

    def records(self, game, related):
        titles = None
        for pos, end, typed in self.global_ranges():
            name = self.symbol(pos)
            title = name or f"GLOBAL   0x{pos:06X}"
            start = pos+16 if typed else pos
            raw = self.data[start:end]
            if game == 14 and typed and raw[:4] == b"PSSG":
                from donor_inner_pssg import rows
                yield from rows(raw, pos, title, start, padded=True)
                continue
            if raw[-64:-60] in (b"GBNL", b"GBNB") or raw[:4] in (b"GSTL", b"GSTB"):
                yield from event_table(raw, start, game, related, self.encoding, title)
                continue
            if game == 14 and name.startswith(("TEXT_", "GD_ROOT_")):
                from donor_ps3_tables import WIDTH, records, text_rows, title_index
                if name.startswith("TEXT_") and re.search(rb"(?m)^[ \t]*\d{8}:", raw):
                    yield from text_rows(raw, start, name, self.encoding)
                    continue
                if name.removeprefix("GD_ROOT_") in WIDTH:
                    if titles is None:
                        titles = title_index(related)
                    yield from records(raw, start, name, titles)
                    continue
            info = f"{title}   ·   {len(raw)} B"
            if typed:
                kind, width, count, _ = self.words(pos)
                info += f"   ·   {kind}   ·   {width} × {count}"
            if len(raw) <= 4096:
                msg, display = value_text(raw, self.order, self.encoding, typed and not kind)
                yield dict(key=str(pos), kind="GLOBAL", offset=pos, text=msg or title,
                           fields=info+"\n"+display)
            else:
                # Keep binary blocks searchable and below WPF's per-control cost.
                # Offsets are in the same DAT as the code and global declarations.
                for i in range(0, len(raw), 32768):
                    block = raw[i:i+32768]
                    lines = [block[j:j+64].hex() for j in range(0, len(block), 64)]
                    yield dict(key=str(pos), kind="GLOBAL", offset=start+i,
                               text=f"{title}   +{i}", fields=info+"\n"+"\n".join(lines))


def commands(data, *, path="", game=None, related=None, archive=""):
    script = Script(data, encoding_for(game, path.lower(), archive))
    yield from script.code()
    yield from script.records(game, related)
    for i, (pos, name, key) in enumerate(script.dependencies):
        yield dict(key=str(i), kind="COLLECTION", offset=pos, text=name, fields=key)

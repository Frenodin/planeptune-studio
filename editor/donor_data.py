"""Read selected game tables and scripts as data only. No command execution."""
import json
from pathlib import Path
import re
from struct import unpack_from
import sys


def require(ok, part):
    if not ok:
        raise ValueError(part)


def label(buf):
    return buf.partition(b"\0")[0].decode("cp932", "replace").strip()


def table(data, name, game):
    head = data[:4] in (b"GSTL", b"GSTB")
    base = 0 if head else len(data)-64
    require(base >= 0 and len(data) >= 64, "GBIN header")
    sig = data[base:base+4]
    require(sig in (b"GBNL", b"GBNB", b"GSTL", b"GSTB"), "GBIN / GSTR")
    order = "<" if sig.endswith(b"L") else ">"
    start, count, stride, n, schema, _, strings = unpack_from(order+"7I", data, base+20)
    end = len(data) if head else base
    require((64 if head else 0) <= start and 0 < stride and start+count*stride <= schema
            and 0 < n <= 4096 and count*n <= 1000000 and schema+n*4 <= end
            and (not strings or schema+n*4 <= strings <= end), "GBIN layout")
    cols = [unpack_from(order+"HH", data, schema+i*4) for i in range(n)]
    kind = sig.decode()
    if game == 2:
        if stride == 240 and re.fullmatch(r"stskill\d*", name):
            kind = "skill"
        elif stride == 204 and re.fullmatch(r"stquest\d*", name):
            kind = "quest"
    layout = []
    for i, (t, off) in enumerate(cols):
        after = cols[i+1][1] if i+1 < n else stride
        fmt = {0:"I", 1:"B", 2:"H", 3:"f", 5:"I"}.get(t)
        require(off < after <= stride, "GBIN field")
        if fmt:
            require(off+dict(I=4,B=1,H=2,f=4)[fmt] <= after, "GBIN width")
        layout.append((t, off, after, fmt))
    for i in range(count):
        pos = start+i*stride
        notes, fields = [], []
        ident, link, group = i, "", kind
        for t, off, after, fmt in layout:
            raw = data[pos+off:pos+after]
            if t == 1 and len(raw) >= 8 and 0 in raw:
                value = label(raw)
                if value.isprintable() and value:
                    notes.append(value)
            elif fmt:
                value = unpack_from(order+fmt, raw)[0]
                if t == 5:
                    if value == 0xffffffff:
                        value = "—"
                    elif strings and value < end-strings:
                        value = label(data[strings+value:min(end, strings+value+4096)])
                        if value:
                            notes.append(value)
                    else:
                        value = "？ @"+str(value)
            else:
                value = raw[:64].hex(" ")
            fields.append(f"+{off:03}   T{t}   {value}")
        if kind == "skill":
            ident, pair = unpack_from("<HH", data, pos)
            mode = data[pos+25]
            if mode == 6:
                group = "EXE"
            if pair:
                fields.insert(0, f"+002   →   #{pair}")
            script = unpack_from("<I", data, pos+232)[0]
            if script:
                link = f"skill/{script:05}/main.cl3"
        if kind == "quest":
            ident, _, mode, target, total = unpack_from("<5I", data, pos)
            if target and total and mode & 3 in (1, 2):
                link = "database/stitem.gbin" if mode & 3 == 1 else "database/stcharamonster.gbin"
                fields.insert(0, f"+012   →   #{target}   × {total}")
        if game == 2 and name == "stcharamonster" and stride == 1288:
            ident = unpack_from("<H", data, pos+4)[0]
        if game == 2 and name == "stitem" and stride == 292:
            ident = unpack_from("<I", data, pos+4)[0]
        yield dict(key=str(ident), kind=group, offset=pos, text="\n".join(notes),
                   fields="\n".join(fields), link=link)


def commands(data):
    require(data[:6] in (b"STCM2L", b"STCM2B") and len(data)>=64, "STCM2")
    order = "<" if data[5:6] == b"L" else ">"
    end, exports = unpack_from(order+"II", data, 32)
    marker = data.find(b"CODE_START_\0", 64, end)
    require(marker >= 0 and end+exports*40 <= len(data) and data[end-12:end] == b"EXPORT_DATA\0", "STCM2 sections")
    pos, limit = marker+12, end-12
    names = {}
    for ptr in range(end, end+exports*40, 40):
        flag, = unpack_from(order+"I", data, ptr)
        if flag == 0:
            addr, = unpack_from(order+"I", data, ptr+36)
            names[addr] = label(data[ptr+4:ptr+36])
    while pos < limit:
        require(pos+16 <= limit, "STCM2 command")
        flag, op, count, size = unpack_from(order+"4I", data, pos)
        require(flag in (0, 1) and 16+count*12 <= size <= limit-pos and count <= 1024, "STCM2 size")
        args, notes = [], []
        if pos in names:
            notes.append(names[pos])
        for i in range(count):
            at, x, y = unpack_from(order+"3I", data, pos+16+i*12)
            arg = f"[{i}]   0x{at:08X}   0x{x:08X}   0x{y:08X}"
            if pos+16+count*12 <= at <= pos+size-16:
                _, typ, _, n = unpack_from(order+"4I", data, at)
                require(n <= pos+size-at-16, "STCM2 value")
                if typ == 5:
                    msg = label(data[at+16:at+16+min(n,4096)])
                    if msg:
                        notes.append(msg)
                elif typ == 1 and n == 4:
                    arg += "   = "+str(unpack_from(order+"i", data, at+16)[0])
            args.append(arg)
        if flag and op in names:
            notes.append("→ "+names[op])
        yield dict(key=str(op), kind="CALL" if flag else "OP", offset=pos,
                   text="\n".join(notes), fields=f"0x{op:08X}   ·   {size} B\n"+"\n".join(args))
        pos += size


def decode(raw, path, game):
    stem = Path(path.split("#")[0]).stem.lower()
    if raw[:4] in (b"CL3L", b"CL3B"):
        from rebirth_motion import byte_order, collection
        order = byte_order(raw)
        files = collection(raw, order, only="main.DAT")
        if not files and game == 4:
            # VII uses the numeric directory ID as a prefix for its entry point.
            code = Path(path).parent.name
            if re.fullmatch(r"[0-9]{5}", code):
                files = collection(raw, order, only=code+"_main.DAT")
                # Some enemy skills share VII's generic script name.
                if not files and path.lower().startswith("skill/"):
                    files = collection(raw, order, only="99999_main.DAT")
        require(len(files) == 1, "CL3 · main.DAT")
        raw = bytes(next(iter(files.values())))
    if raw.startswith(b"STCM2"):
        return commands(raw)
    return table(raw, stem, game)


def read(root, cli, game, archive, name, index):
    from donor_model import ism_source
    from rebirth_build import open_donor
    require(game in (1,2,3,4,5,11,12,15,16,17,19), "Source")
    source = open_donor(dict(game=game, folder=root), Path(cli).parent)
    if game == 11:
        from noire_mdl import node_rows
        lines = node_rows(source, archive, name)
    elif game == 12:
        from virtual_nodes import node_rows
        lines = node_rows(source, archive, name)
    elif game == 19:
        from unlimited_switch import data_rows
        lines = data_rows(source, archive, name, index)
    elif game in (3,17) and name.lower().split("#")[0].endswith(".ism2"):
        from donor_static import node_rows
        lines = node_rows(ism_source(source, archive, name, index)[0])
    else:
        raw, _, _ = ism_source(source, archive, name, index)
        lines = decode(raw, name, game)
    size = 0
    records = []
    for row in lines:
        size += len(row["fields"])+len(row["text"])+128
        require(size <= 10_000_000 and len(records)<50000, "Preview limit")
        records.append(row)
    require(records, "0")
    return records


if __name__ == "__main__":
    root, cli, game, archive, name, index = sys.argv[1:]
    print(json.dumps(read(root, cli, int(game), archive, name, int(index)),ensure_ascii=False))

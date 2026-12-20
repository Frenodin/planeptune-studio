"""Read the CRI @UTF metadata trees embedded in Unity TextAssets."""
from struct import Struct, unpack_from

from donor_gbin import label, require
from donor_structured import fields, record


TYPES = tuple(Struct(">"+fmt) for fmt in ("B","b","H","h","I","i","Q","q","f","d","I","II"))


def bank_rows(raw, base=0):
    """Report all metadata rows. Wave payloads are referenced by location and size."""
    visited = set()
    budget = 1000000

    def visit(start, length, path, depth):
        nonlocal budget
        require(depth <= 8 and length >= 32 and raw[start:start+4] == b"@UTF", "@UTF header")
        size, version, rows, strings, blobs, title, columns, stride, count = unpack_from(">IHHIIIHHI", raw, start+4)
        head = start+8
        rows, strings, blobs, end = (head+x for x in (rows, strings, blobs, size))
        require(version in (0, 1) and 0 < columns <= 1024 and count <= 50000
                and start+32+5*columns <= rows <= strings <= blobs <= end <= start+length, "@UTF offsets")
        budget -= columns*(count+1)
        require(budget >= 0, "@UTF fields")
        nested = {}
        visited.add((start, length))

        def string(offset):
            at = strings+offset
            stop = raw.find(b"\0", at, blobs)
            require(strings <= at <= stop and stop-at <= 65536, "@UTF string")
            return label(raw[at:stop], "utf-8")

        def read(at, name, kind):
            data = TYPES[kind].unpack_from(raw, at)
            if kind == 10:
                return string(data[0])
            if kind != 11:
                return data[0]
            offset, n = data
            if not n:
                return ""
            pos = blobs+offset
            require(blobs <= pos < pos+n <= end, "@UTF binary")
            if raw[pos:pos+4] == b"@UTF":
                nested[pos, n] = name
            elif n <= 256:
                return raw[pos:pos+n].hex(" ")
            return dict(offset=f"0x{base+pos:X}", bytes=n)

        fixed, variable = {}, {}
        cur, width = start+32, 0
        for _ in range(columns):
            require(cur+5 <= rows, "@UTF column")
            flag, offset = unpack_from(">BI", raw, cur)
            cur += 5
            mode, kind = divmod(flag, 16)
            name = string(offset)
            require(name and name not in fixed and name not in variable and kind < len(TYPES), "@UTF type")
            if mode == 1:
                fixed[name] = "" if kind in (10, 11) else 0
            elif mode in (3, 7):
                require(cur+TYPES[kind].size <= rows, "@UTF constant")
                fixed[name] = read(cur, name, kind)
                cur += TYPES[kind].size
            elif mode == 5:
                variable[name] = (kind, width)
                width += TYPES[kind].size
            else:
                raise ValueError("@UTF storage")
        # ACF and Riders ACB Header understate the size of the single row.
        # Require the known schema and an exact match to the string boundary.
        if (depth == 0 and count == 1 and string(title) == "Header" and rows+width == strings
                and (columns, width-stride) in ((64,8), (96,24))):
            stride = width
        require(width <= stride and rows+stride*count <= strings, "@UTF stride")
        table = string(title)
        caption = path or table
        if not count:
            yield record(0, caption, base+start, caption, fields(dict(columns=columns, rows=count)))
        for i in range(count):
            at = rows+i*stride
            data = {**fixed, **{k:read(at+p, k, t) for k,(t,p) in variable.items()}}
            key = next((data[k] for k in ("CueId", "CueIndex", "MemoryAwbId", "Id") if k in data), i)
            title = next((data[k] for k in ("CueName", "Name", "StringValue", "CategoryName")
                          if isinstance(data.get(k), str) and data[k]), f"{caption}  #{i}")
            yield record(key, caption, base+at, title, f"@UTF  {table}   [{i}/{count}]\n"+fields(data))
        for (pos, n), child in sorted(nested.items()):
            if (pos, n) not in visited:
                yield from visit(pos, n, child, depth+1)

    yield from visit(0, len(raw), "", 0)

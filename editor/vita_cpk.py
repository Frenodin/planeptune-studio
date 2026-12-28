"""Read plain CRI UTF directories and CRILAYLA-compressed resources. No extraction."""
import re
from struct import unpack_from

LIMIT = 64 << 20
COUNT = 150000


def need(ok, what):
    if not ok:
        raise ValueError("CPK " + what)


def number(n):
    need(type(n) is int and n >= 0, "integer")
    return n


def table(data, limit=COUNT):
    from sound_banks import utf
    need(len(data) >= 32 and data[:4] == b"@UTF", "plain UTF")
    end, rows, strings, binary, _, cols, stride, count = unpack_from(">5IHHI", data, 4)
    need(0 < cols <= 256 and count <= limit and count * cols <= 2000000
         and 24+5*cols <= rows <= rows + stride*count <= strings <= binary <= end <= len(data)-8,
         "UTF limits")
    # Limit repeated indirect data in directory tables before constructing dictionaries.
    need(count <= 1 or binary == end, "unexpected binary column")
    if count > 1:
        need(binary-strings <= 16 << 20 and stride, "strings")
        pos = 32
        for _ in range(cols):
            flags = data[pos]
            mode, kind = divmod(flags, 16)
            need(kind <= 10, "directory column")
            pos += 5
            if mode in (3, 7):
                pos += (1,1,2,2,4,4,8,8,4,8,4)[kind]
            need(pos <= rows+8, "UTF columns")
        need(not re.search(rb"[^\0]{1025}", data[strings+8:binary+8]), "string length")
    try:
        return utf(data)
    except UnicodeDecodeError:
        return utf(data, encoding="cp932")


def directory(stream, extent):
    """Emit (table, ID, logical name, absolute offset, stored size, decoded size)."""
    def chunk(pos, label, limit):
        need(0 <= pos <= extent-16, "table offset")
        stream.seek(pos)
        header = stream.read(16)
        need(len(header) == 16 and header[:4] == label, "table tag")
        length, = unpack_from("<Q", header, 8)
        need(32 <= length <= min(24 << 20, extent-pos-16), "table size")
        return table(stream.read(length), limit)

    header, = chunk(0, b"CPK ", 1)
    content = number(header["ContentOffset"])
    need(16 <= content <= extent, "content offset")
    toc = header.get("TocOffset")
    if toc not in (None, 0, 0xffffffff, 0xffffffffffffffff):
        base = min(content, number(toc))
        rows = chunk(toc, b"TOC ", COUNT)
        for i, row in enumerate(rows):
            name = "/".join(s for s in (row.get("DirName"), row["FileName"]) if s).replace("\\", "/")
            need(0 < len(name) <= 1024 and all(s not in ("", ".", "..") for s in name.split("/"))
                 and ":" not in name and name.isprintable(), "member path")
            stored = number(row["FileSize"])
            pos = base + number(row["FileOffset"])
            need(content <= pos <= extent-stored, "entry bounds")
            yield "TOC", number(row.get("ID", i)), name, pos, stored, number(row.get("ExtractSize", stored))
    else:
        pos = content
        align = number(header.get("Align", 1))
        need(1 <= align <= 65536, "alignment")
        index, = chunk(number(header["ItocOffset"]), b"ITOC", 1)
        entries = {}
        for key in ("L", "H"):
            raw = index.get("Data"+key)
            rows = table(raw) if raw else []
            need(len(rows) == index.get("Files"+key, len(rows)), "ITOC count")
            for row in rows:
                ident = number(row["ID"])
                need(ident not in entries and len(entries) < COUNT, "ITOC ID")
                entries[ident] = row
        need(entries, "empty ITOC")
        for ident, row in sorted(entries.items()):
            stored = number(row["FileSize"])
            need(pos <= extent-stored, "ITOC bounds")
            yield "ITOC", ident, f"id/{ident:06d}", pos, stored, number(row.get("ExtractSize", stored))
            pos += (stored+align-1)//align*align


def decompress(blob, expected):
    """CRILAYLA is an LZ stream read from the end, following a verbatim 256-byte prefix."""
    need(len(blob) >= 272 and blob[:8] == b"CRILAYLA", "compression")
    length, packed = unpack_from("<II", blob, 8)
    need(length+256 == expected <= LIMIT and 272+packed <= len(blob), "compression size")
    cursor, pool, remain = 16+packed, 0, 0
    output = bytearray(expected)
    output[:256] = blob[cursor:cursor+256]

    def bits(width):
        nonlocal cursor, pool, remain
        while remain < width:
            need(cursor > 16, "truncated bits")
            cursor -= 1
            pool = (pool << 8) | blob[cursor]
            remain += 8
        remain -= width
        result = pool >> remain
        pool &= (1 << remain)-1
        return result

    end = expected
    while end > 256:
        if not bits(1):
            end -= 1
            output[end] = bits(8)
            continue
        distance = 3 + bits(13)
        need(end+distance <= expected, "match origin")
        size = 3
        width = 2
        while True:
            extra = bits(width)
            size += extra
            need(size <= end-256, "match length")
            if extra != (1 << width)-1:
                break
            width = {2:3, 3:5, 5:8, 8:8}[width]
        while size:
            n = min(distance, size)
            output[end-n:end] = output[end+distance-n:end+distance]
            end -= n
            size -= n
    return bytes(output)

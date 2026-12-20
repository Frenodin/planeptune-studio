"""Read CRI @UTF tables and the named entries of CPK archives in the two games."""
import struct
from pathlib import Path


def utf(data, *, encoding="utf-8"):
    if data[:4] != b"@UTF":
        raise ValueError(f"Expected @UTF, found {data[:4]!r}")
    _, rows_at, strings_at, binary_at, table_name, cols, row_size, count = struct.unpack_from(">IIIIIHHI", data, 4)
    rows_at += 8
    strings_at += 8
    binary_at += 8

    def string(offset):
        begin = strings_at + offset
        return data[begin:data.index(b"\0", begin, binary_at)].decode(encoding)

    types = ("B", "b", "H", "h", "I", "i", "Q", "q", "f", "d", "I", "II")
    def read_at(pos, kind):
        fmt = ">" + types[kind]
        value = struct.unpack_from(fmt, data, pos)
        if kind == 10:
            result = string(value[0])
        elif kind == 11:
            result = data[binary_at + value[0]:binary_at + value[0] + value[1]]
        else:
            result = value[0]
        return result, pos + struct.calcsize(fmt)

    pos = 32
    fixed = {}
    variable = []
    for _ in range(cols):
        flag, name = struct.unpack_from(">BI", data, pos)
        pos += 5
        key = string(name)
        store, kind = divmod(flag, 16)
        if store == 1:
            fixed[key] = b"" if kind == 11 else ("" if kind == 10 else 0)
        elif store in (3, 7):
            # Some ACB synth/track tables set both storage bits. The value
            # lives inline in the column descriptor and takes no row bytes.
            fixed[key], pos = read_at(pos, kind)
        elif store == 5:
            variable.append((key, kind))
        else:
            raise ValueError(f"Unknown @UTF column mode {flag:x}")
    if pos > rows_at or sum(struct.calcsize(">"+types[k]) for _, k in variable) > row_size:
        raise ValueError("Invalid @UTF column layout")
    if not (32 <= rows_at <= rows_at+count*row_size <= strings_at <= binary_at <= len(data)):
        raise ValueError("Invalid @UTF table offsets")
    result = []
    for row in range(count):
        pos = rows_at + row * row_size
        values = fixed.copy()
        for key, kind in variable:
            values[key], pos = read_at(pos, kind)
        result.append(values)
    return result


class Cpk:
    def __init__(self, path):
        self.path = Path(path)
        with self.path.open("rb") as stream:
            def chunk(at):
                stream.seek(at)
                ident, _, size = struct.unpack("<4sIQ", stream.read(16))
                buf = stream.read(size)
                return ident, utf(buf)
            magic, (header,) = chunk(0)
            assert magic == b"CPK "
            magic, entries = chunk(header["TocOffset"])
            assert magic == b"TOC "
            base = min(header["ContentOffset"], header["TocOffset"])
        self.entries = {}
        for row in entries:
            name = "/".join(x for x in (row.get("DirName"), row["FileName"]) if x)
            self.entries[name] = (base + row["FileOffset"], row["FileSize"], row["ExtractSize"])

    def read(self, name):
        offset, length, uncompressed = self.entries[name]
        with self.path.open("rb") as stream:
            stream.seek(offset)
            data = stream.read(length)
        if len(data) != uncompressed:
            raise ValueError(f"Archive entry {name} is compressed")
        return data


def build_cpk(destination, entries, template):
    """Write the sorted, filename-based CPK variant used by both supplied games."""
    align = 2048
    names = sorted(entries, key=str.casefold)
    def rounded(length):
        return (length + align - 1) & -align
    def block(tag, payload):
        return struct.pack("<4sIQ", tag, 255, len(payload)) + payload

    def toc(content_offset):
        strings = bytearray()
        offsets = {}
        def sid(text):
            if text not in offsets:
                offsets[text] = len(strings)
                strings.extend(text.encode("utf-8") + b"\0")
            return offsets[text]
        sid("<NULL>")
        table_name = sid("CpkTocInfo")
        columns = [(10, "DirName"), (10, "FileName"), (4, "FileSize"), (4, "ExtractSize"),
                   (6, "FileOffset"), (4, "ID")]
        schema = bytearray()
        for kind, field in columns:
            schema.extend(struct.pack(">BI", 0x50 + kind, sid(field)))
        schema.extend(struct.pack(">BII", 0x3a, sid("UserString"), sid("<NULL>")))
        rows = bytearray()
        offset = content_offset - align
        for i, name in enumerate(names):
            dirname, filename = name.rsplit("/", 1)
            length = len(entries[name])
            rows.extend(struct.pack(">IIIIQI", sid(dirname), sid(filename), length, length, offset, i))
            offset += rounded(length)
        row_offset = 32 + len(schema)
        string_offset = row_offset + len(rows)
        data_offset = (string_offset + len(strings) + 7) & ~7
        hdr = b"@UTF" + struct.pack(">IIIIIHHI", data_offset - 8, row_offset - 8, string_offset - 8,
              data_offset - 8, table_name, 7, 28, len(names))
        return block(b"TOC ", (hdr + schema + rows + strings).ljust(data_offset, b"\0"))

    content_offset = rounded(align + len(toc(align)))
    toc_chunk = toc(content_offset)
    with Path(template).open("rb") as stream:
        header = bytearray(stream.read(align))
    data = header[16:]
    _, row, strings, _, _, cols, _, _ = struct.unpack_from(">IIIIIHHI", data, 4)
    pos, row = 32, row + 8
    sizes = [1,1,2,2,4,4,8,8,4,8,4,8]
    packed = sum(map(len, entries.values()))
    updates = {"TocOffset":align, "TocSize":len(toc_chunk), "ContentOffset":content_offset,
               "ContentSize":sum(rounded(len(v)) for v in entries.values()), "Files":len(entries),
               "EnabledPackedSize":packed, "EnabledDataSize":packed}
    for _ in range(cols):
        flag, name = struct.unpack_from(">BI", data, pos)
        begin = strings + 8 + name
        field = data[begin:data.index(0,begin)].decode()
        pos += 5
        storage, kind = divmod(flag,16)
        if storage == 3:
            pos += sizes[kind]
        elif storage == 5:
            if field in updates:
                header[16+row:16+row+sizes[kind]] = updates.pop(field).to_bytes(sizes[kind],"big")
            row += sizes[kind]
    assert not updates
    with Path(destination).open("wb") as stream:
        stream.write(header)
        stream.write(toc_chunk)
        stream.write(bytes(content_offset-stream.tell()))
        for name in names:
            payload = entries[name]
            stream.write(payload)
            stream.write(bytes(rounded(len(payload))-len(payload)))

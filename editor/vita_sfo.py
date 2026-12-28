"""Read the PSF 1.01 parameter table in PS Vita application and DLC metadata."""
from struct import Struct


_HEADER = Struct("<4sIIII")
_ENTRY = Struct("<HHIII")


def parse_sfo(data: bytes) -> dict[str, int | str | bytes]:
    """Return original names and values, including line breaks in localized titles."""
    if len(data) < _HEADER.size:
        raise ValueError("PARAM.SFO: incomplete header")
    magic, version, keys, values, count = _HEADER.unpack_from(data)
    if magic != b"\0PSF" or version != 0x101:
        raise ValueError("PARAM.SFO: expected PSF 1.01")
    if not (_HEADER.size + count * _ENTRY.size <= keys <= values <= len(data)):
        raise ValueError("PARAM.SFO: invalid table offsets")

    entries = {}
    ranges = []
    for i in range(count):
        name, kind, size, capacity, offset = _ENTRY.unpack_from(data, _HEADER.size + i * _ENTRY.size)
        start = keys + name
        if start >= values or (name and data[start - 1]):
            raise ValueError(f"PARAM.SFO: invalid key offset at entry {i}")
        end = data.find(b"\0", start, values)
        if end <= start:
            raise ValueError(f"PARAM.SFO: empty or unterminated key at entry {i}")
        key = data[start:end].decode("ascii")
        if not key.isprintable() or key in entries:
            raise ValueError(f"PARAM.SFO: invalid or duplicate key at entry {i}")

        # The reserved slot can be larger than the live value, especially for titles.
        pos = values + offset
        if size > capacity or pos + capacity > len(data):
            raise ValueError(f"PARAM.SFO: invalid value bounds for {key}")
        if capacity:
            ranges.append((pos, pos + capacity))
        entries[key] = kind, pos, size

    # Reject aliases before copying any untrusted, potentially large values.
    ranges.sort()
    if any(b > c for (_, b), (c, _) in zip(ranges, ranges[1:])):
        raise ValueError("PARAM.SFO: overlapping value slots")

    fields = {}
    for key, (kind, pos, size) in entries.items():
        if kind == 0x404 and size == 4:
            fields[key] = int.from_bytes(data[pos:pos + 4], "little")
        elif kind == 0x204:
            if not size or data.find(b"\0", pos, pos + size) != pos + size - 1:
                raise ValueError(f"PARAM.SFO: invalid string terminator for {key}")
            fields[key] = data[pos:pos + size - 1].decode("utf-8")
        elif kind == 0x004:
            fields[key] = data[pos:pos + size]
        else:
            raise ValueError(f"PARAM.SFO: invalid format or size for {key}")

    return fields

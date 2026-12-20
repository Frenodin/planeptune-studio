"""VII DLC manifests, SD_H event records and MotionPortrait point sets."""
import math
import re
import struct
from donor_gbin import require


def tables(raw, name):
    from viir_data import anm_rows, dlc_text
    name = name.lower()
    if name.endswith(".mpd"):
        from donor_mpd import Map
        return Map(raw).rows()
    if name in ("main.inf", "main.txt"):
        return dlc_text(raw)
    if re.fullmatch(r"system/database_en[0-9]{3}\.txt", name):
        return manifest(raw, name[7:-4])
    if re.fullmatch(r"model/chara2?/[^/]+/motion/(?:[^/]+/)*[^/]+\.bin", name):
        return events(raw)
    if name.endswith(".anm"):
        return anm_rows(raw)
    if name.endswith(".mpb"):
        return itom(raw)
    return None


def manifest(raw, stem):
    require(len(raw) <= 65536, "DLC manifest size")
    lines = raw.splitlines(keepends=True)
    require(4 <= len(lines) <= 1024 and lines[0].strip().lower() == f"#{stem}.cl3".encode("ascii")
            and lines[1].strip() == b"{" and lines[-1].strip() == b"}", "DLC manifest")
    pos = len(lines[0]) + len(lines[1])
    for key, line in enumerate(lines[2:-1]):
        match = re.fullmatch(rb'\s*"([a-z0-9_]+/[a-z0-9_]+\.gbin)"\s*', line, re.I)
        require(match and match[1].lower().startswith(stem.encode("ascii") + b"/"), "DLC GBIN")
        path = match[1].decode("ascii")
        yield dict(key=str(key), kind="DLC", offset=pos + match.start(1), text=path,
                   fields=f"{stem}.cl3\nsystem/{path.lower()}")
        pos += len(line)


# Records are packed. The declared section order varies, even for one actor.
_LAYOUT = {1:"HH", 2:"HHf", 3:"HH", 5:"HH16s16s", 6:"HH", 7:"HHff", 10:"H"}


def events(raw):
    require(len(raw) >= 12 and raw[:8] == b"SD_H1.00", "SD_H")
    order = ">" if raw[8] == 0 else "<"
    count, = struct.unpack_from(order + "I", raw, 8)
    start = 12 + count * 8
    require(0 < count <= len(_LAYOUT) and start <= len(raw), "SD_H sections")
    headers = list(struct.iter_unpack(order + "II", raw[12:start]))
    require(headers[0][1] == start and len({kind for kind, _ in headers}) == count, "SD_H directory")
    for section, (kind, pos) in enumerate(headers):
        end = headers[section+1][1] if section+1 < count else len(raw)
        require(kind in _LAYOUT and pos + 4 <= end <= len(raw), "SD_H section")
        n, = struct.unpack_from(order + "I", raw, pos)
        pos += 4
        layout = struct.Struct(order + _LAYOUT[kind])
        require(n <= 50000 and pos + n*layout.size == end, "SD_H records")
        for i in range(n):
            values = []
            for v in layout.unpack_from(raw, pos):
                if isinstance(v, bytes):
                    v = v.split(b"\0", 1)[0].decode("ascii")
                    require(v.isprintable(), "SD_H name")
                if isinstance(v, float):
                    require(math.isfinite(v), "SD_H number")
                values.append(str(v))
            key = f"{kind}.{i}"
            yield dict(key=key, kind="SD_H", offset=pos, text="   ".join(values),
                       fields=f"SD_H 1.00   ·   #{key}   ·   {layout.format}\n"
                       + "\n".join(f"[{j}]   {v}" for j, v in enumerate(values)))
            pos += layout.size


def itom(raw):
    """MotionPortrait control points and optional surface directories."""
    require(len(raw) >= 128 and len(raw)%4 == 0 and raw[:4] in (b"ITOM", b"MOTI"), "ITOM")
    order = ">" if raw[:4] == b"MOTI" else "<"
    header = struct.unpack_from(order+"32I", raw)
    version = header[4]
    if version == 19 and order == ">":
        start,groups = 48,18
    else:
        require((version,header[12]) in ((37,13416),(39,13424)) and header[28] in (0, 1), "ITOM version")
        start,groups = 128,20
    require(len(raw)>=start+groups*260 and all(v == 0 for i,v in enumerate(header[:start//4]) if i%4),
            "ITOM directory")
    for group in range(groups):
        pos = start + group*260
        n, = struct.unpack_from(order+"I", raw, pos)
        require(1 <= n <= 32, "ITOM points")
        for i in range(n):
            at = pos + 4 + i*8
            x,y = struct.unpack_from(order+"ff", raw, at)
            require(math.isfinite(x) and math.isfinite(y), "ITOM point")
            key = f"{group}.{i}"
            yield dict(key=key, kind="ITOM", offset=at, text=f"X  {x:.7g}   Y  {y:.7g}",
                       fields=f"ITOM {version}   ·   #{group}   ·   {i+1}/{n}\nX   {x}\nY   {y}")
    if len(raw) > start + groups*260 + 4:
        from donor_motion_portrait import data_rows
        yield from data_rows(raw)

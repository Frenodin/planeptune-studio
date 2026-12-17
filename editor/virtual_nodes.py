"""Virtual Stars scene controls. Their sole draw is a microscopic helper quad."""
import math
import re
import struct
from virtual_stars import MASTER, check


# Restrict index reads to the two observed node tables. Check the actual contents too.
LAYOUTS = {(496, 52), (1888, 94)}
SIZES = {52 + text + 192 * nodes + 384 + 56 + 224 + 12 + 48 for text, nodes in LAYOUTS}


def controls(raw):
    check(len(raw) in SIZES, "MDL controls size")
    text, pal, n, *header = struct.unpack_from("<13I", raw)
    start = 52 + text
    draw = start + 192 * n + 384
    check((text, n) in LAYOUTS and not pal and header == [1, 0, 1, 1, 1, 224, 12, 48, 0, 0]
          and draw + 56 + 224 + 12 + 48 == len(raw), "MDL controls layout")
    check(struct.unpack_from("<14I", raw, draw) == (0, 1, 0, 224, 56, 0, 12, 1, 0, 0, 0, 0, 0, 0)
          and struct.unpack_from("<6H", raw, draw + 56 + 224) == (0, 1, 2, 2, 1, 3),
          "MDL control quad")
    for i in range(4):
        x, y, z = struct.unpack_from("<3f", raw, draw + 56 + 56 * i)
        check(abs(x) < 1e-5 and y == 0 and abs(z) < 1e-5, "MDL visible geometry")
    labels = raw[52:start].rstrip(b"\0").split(b"\0")
    check(len(labels) == len(set(labels)) == n and labels[:5] ==
          [b"jointroot_000", b"FOVY", b"ROT_Z", b"LOOK", b"EYE"], "MDL camera nodes")
    result = []
    cursor = 0
    for i, label in enumerate(labels):
        offset = start + 64 * i
        at, parent = struct.unpack_from("<Ih", raw, offset + 4)
        xyz = struct.unpack_from("<3f", raw, offset + 32)
        check(at == cursor and re.fullmatch(rb"\w{1,64}", label)
              and parent == (0 if i else -1) and all(map(math.isfinite, xyz)), "MDL control")
        result.append((label.decode("ascii"), parent, xyz, offset))
        cursor += len(label) + 1
    return result


def node_files(source):
    for file in sorted((source.root / MASTER).glob("GxArchivedFile???.dat")):
        if not file.stem[-3:].isdigit():
            continue
        i = int(file.stem[-3:])
        _, rows = source.table(i)
        for j, (_, _, kind, size, key, fmt) in enumerate(rows):
            if kind != "mdl" or size not in SIZES:
                continue
            try:
                controls(source.read(i, j, "mdl"))
            except (OSError, ValueError):
                continue
            yield dict(kind="starsNodes", path=f"{i:03}/{key:08x}-{fmt:08x}.mdl#{j}")


def node_rows(source, archive, path):
    match = re.fullmatch(r"(\d{3})/([0-9a-f]{8})-([0-9a-f]{8})\.mdl#(0|[1-9]\d*)", path)
    check(match, "MDL control path")
    i, j = int(match[1]), int(match[4])
    name, rows = source.table(i)
    check(name == archive and 0 <= j < len(rows) and rows[j][2] == "mdl" and rows[j][3] in SIZES
          and rows[j][4:] == (int(match[2], 16), int(match[3], 16)), "MDL control identity")
    for index, (text, parent, xyz, offset) in enumerate(controls(source.read(i, j, "mdl"))):
        yield dict(key=str(index), text=text, parent=parent, offset=offset, kind="node",
                   fields="\n".join(f"{axis}   {v:.6g}" for axis, v in zip("XYZ", xyz)))

"""Bounded PC Tamsoft layout adapters for the open-resource Vita inspector."""
import struct
from action_u import require, words


def bank_header(head, size):
    if len(head) < 16:
        return False
    base, count, extent, first = struct.unpack_from("<4I", head)
    return 0 < count <= 4096 and base == 12+4*count and extent == size and base+128 <= size and first == 0


def bank_info(raw):
    from donor_legacy_image import bank_entries
    entries = bank_entries(raw, validate=True)
    layers = sum(h[5]*h[6] for _, h in entries)
    require(layers <= 4096, "DDS layers")
    _, w, h, codec, levels, _, _ = entries[0][1]
    info = dict(Layout="DDS bank", layers=str(layers), Slots=str(len(entries)),
                width=str(w), height=str(h), codec=codec, levels=str(levels))
    if any(header[1]*header[2] > 24<<20 for _, header in entries):
        info["Large atlas"] = "1"
    return info


def bank_image(raw, level, info, layer):
    from donor_legacy_image import bank, bank_entries
    entries = bank_entries(raw, validate=True)
    index = layer
    for chunk, (start, width, height, codec, _, faces, depth) in entries:
        if index >= faces*depth:
            index -= faces*depth
            continue
        if width*height <= 24<<20:
            break
        require(level == index == 0, "BC7 atlas selection")
        if info is not None:
            info.update(levels=1, codec=codec+" · 1/2", layer=layer,
                        layers=sum(header[5]*header[6] for _, header in entries))
        return _half_bc7(chunk[start:], width, height)
    return bank(raw, level, info, layer)


def _half_bc7(data, width, height):
    """Read block-aligned strips. A 12000×3072 atlas would occupy 141 MiB in RGBA."""
    from PIL import Image
    image = Image.new("RGBA", (width//2, height//2))
    for y in range(0, height, 128):
        stop = min(y+128, height)
        strip = Image.frombytes("RGBA", (width, stop-y), bytes(data[y*width:stop*width]),
                                "bcn", (7, "BC7"))
        image.paste(strip.reduce(2), (0,y//2))
    return image


def mesh(raw):
    import numpy as np
    require(raw[:4] == b"tmd0" and len(raw) >= 160, "TMD header")
    w = words(raw, 0, 40)
    fmt = w[1] >> 16
    ninja = (w[2] in (0x02040000, 0x02050000) or
             w[2] in (0x02020010, 0x02040010, 0x02040020) and fmt in (0x97, 0x9f)) and w[3] & 65535 == 40
    if ninja:
        require(0 < w[35] <= 600000 and 0 < w[39] <= 300000 and 0 < w[29] <= 65536,
                "TMD2 limits")
    try:
        if ninja and w[10] == 208 and fmt in (0x3497, 0x34b7, 0x359f, 0x35bf, 0xb59f, 0x35ff):
            from ninja_mesh import decode
            view = decode(raw, preview=True)
        elif w[2] == 0x01000020 and w[10] == 160 and w[1] in (0x08e70000, 0x08ef0000, 0x08410000):
            require(0 < w[24] <= 250000 and 0 < w[23] <= 600000 and 0 < w[34] <= 512,
                    "TMD rig limits")
            stride = {0x8e7:32, 0x8ef:36, 0x841:20}[fmt]
            require(w[25]+stride*w[24] == max(w[26:33])+4 <= w[33], "TMD vertex fields")
            view = _geometry(raw, w, False, rig=True)
        elif w[2] == 32 and w[1] == 0x08e70000:
            view = _character(raw, w)
        else:
            require((ninja and (w[10] == 160 or w[10] == 208 and fmt in (0x2497, 0x97, 0x9f))) or
                    (w[2] == 0x01000020 and w[10] == 160 and fmt in (0x65, 0xe7, 0xd65, 0x61)
                     and (not w[34] or fmt == 0xd65) and 0 < w[24] <= 300000 and 0 < w[23] <= 600000), "TMD variant")
            view = _geometry(raw, w, ninja)
            if fmt in (0xd65, 0x2497):
                view["geometryOnly"] = True
    except np.linalg.LinAlgError as error:
        raise ValueError("TMD bind") from error
    require(len(set(view["ids"])) == len(view["ids"]) and
            (not view["ids"] or np.isfinite(view["rest"]).all()) and
            np.abs(view["vertices"]).max() < 1e6 and np.isfinite(view["uv"]).all()
            and np.isfinite(view["normals"]).all() and 0 < len(view["parts"]) <= 256, "TMD geometry")
    view["layout"] = "TMD2" if ninja else "TMD0"
    return view


def _character(raw, w):
    from action_u_mesh import decode
    idx, draws, _, faces, vertices = w[20:25]
    require(0 < w[13] <= 65536 and 0 < draws <= 4096 and 0 < faces <= 600000
            and 0 < vertices <= 300000 and idx + draws*8 <= len(raw), "TMD0 limits")
    require(sum(words(raw, idx + i*8)[0] & 65535 for i in range(draws)) == faces, "TMD0 ranges")
    return decode(raw)


def _geometry(raw, w, ninja, *, rig=False):
    import numpy as np
    from donor_legacy_tmd import _draws, _geometry
    n, faces, parts, materials = _draws(raw, w, ninja)
    view = _geometry(raw, w, ninja, n, faces)
    if rig:
        from donor_legacy_rig import bind_bytes
        require(w[35]+24*w[34] <= len(raw), "TMD joint table")
        ids = tuple(words(raw, w[35]+24*j)[0] for j in range(w[34]))
        bind, _, parents, indices, weights, expansion = bind_bytes(raw, ninja, ids)
        if expansion is not None:
            order, draws = expansion
            view = {key:values[order] for key, values in view.items()}
            parts = dict(zip(parts, draws, strict=True))
        view.update(ids=list(ids), rest=bind, parents=parents, joints=indices, weights=weights)
    else:
        view["ids"] = []
    groups = {}
    for material, indices in parts.items():
        slots = materials[material][1]
        groups.setdefault(slots[0] if slots else -1, []).append(indices)
    view.update(parts={slot:np.concatenate(runs) for slot, runs in groups.items()})
    return view


def unkeyed(raw):
    """No transform data: report the directory, never invent a rest animation."""
    if raw[:4] not in (b"tmo0", b"tmo1") or len(raw) < 64:
        return None
    h = words(raw, 0, 16)
    delta = int(raw[:4] == b"tmo1")
    if h[1] == 96 or h[12+delta]:
        return None
    require(h[1] == 12+delta*4 and h[2] in (0, 1) and h[3+delta] == 1, "TMO version")
    frame, aux, extra, events, samples, ids, axes, table, keys, payload = h[4+delta:14+delta]
    require(not payload and 64 <= frame <= len(raw)-4, "TMO empty frames")
    last, joints = struct.unpack_from("<HH", raw, frame)
    require(axes == joints*9 and joints <= 512 and
            (not joints or 64 <= ids <= frame-joints*4 and frame+4 <= table <= len(raw)-axes*12
             and all(start == count == 0 for start, count, _ in
                     struct.iter_unpack("<III", raw[table:table+axes*12]))), "TMO empty directory")
    if events:
        require(64 <= aux <= extra-events*12 and extra+4*samples <= len(raw), "TMO events")
    return dict(Layout=raw[:4].decode().upper(), Frames=str(0 if last == 65535 else last+1),
                Tracks=str(joints), Keys="0", Events=str(events))

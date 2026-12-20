"""Indexed FORM/EXI2 effect banks and their adjacent PCK texture members."""
from collections import defaultdict
from math import isqrt
from struct import unpack_from

import numpy as np

from donor_gbin import require
from donor_legacy_data import indexed
from donor_structured import fields, record


_TAGS = ("VTXS", "KFMS", "OBJS", "EMTS", "SEQS", "RSQS", "CBSQ", "EFCS", "TNAM", "ENAM")
_NO_MAP = 0x7fff


def _chunks(raw):
    require(len(raw) >= 16 and unpack_from("<4sI4sI", raw) == (b"FORM", len(raw), b"EXI2", 1), "EXI2 header")
    sections = {}
    p = 16
    for tag in _TAGS:
        require(p+8 <= len(raw), "EXI2 directory")
        kind, length = unpack_from("<4sI", raw, p)
        require(kind == tag.encode("ascii") and 8 <= length <= len(raw)-p and not length%4, "EXI2 "+tag)
        sections[tag] = (p+8, p+length)
        p += length
    require(p == len(raw), "EXI2 trailing data")
    return sections


def _names(raw, span, limit):
    p, end = span
    require(p+4 <= end, "EXI2 name count")
    count, = unpack_from("<I", raw, p)
    require(0 < count <= limit, "EXI2 name count")
    p += 4
    names = []
    for _ in range(count):
        stop = raw.find(b"\0", p, min(p+256, end))
        require(stop > p, "EXI2 name")
        names.append((p, raw[p:stop].decode("cp932")))
        p = (stop+4) & ~3
        require(p <= end and not any(raw[stop:p]), "EXI2 name padding")
    require(p == end, "EXI2 name extent")
    return names


def _tracks(rows, first, total):
    """Seventeen (mode, count, first key) descriptors in both record types."""
    data = rows[:, first:]
    mode, count, start = data[:, ::2] & 65535, data[:, ::2] >> 16, data[:, 1::2]
    require((mode <= 3).all() and (count > 0).all() and
            (start.astype(np.int64)+count <= total).all(), "EXI2 key range")
    return np.stack((mode, count, start), axis=2)


def _texture_entries(source, archive, names):
    entries = {}
    for index, name, group, *_ in source._structured_catalog:
        if group != archive or not name.partition("#")[0].lower().endswith(".tex"):
            continue
        path, _, suffix = name.rpartition("#")
        slot = int(suffix)
        require(0 <= slot < len(names) and slot not in entries, "EXI2 TEX slot")
        # Two TNAM labels add a trailing 1 to the member stem. Keep both
        # names and always open the verified PCK ordinal, never a fuzzy match.
        stem = path.rsplit("/", 1)[-1][:-4].casefold()
        require(names[slot][1].casefold() in (stem, stem+"1"), "EXI2 TEX identity")
        entries[slot] = (name, index)
    require(len(entries) == len(names), "EXI2 TEX directory")
    return entries


class Bank:
    def __init__(self, source, archive, raw, base):
        self.source = source
        self.archive = archive
        self.base = base
        self.sections = _chunks(raw)
        self.texture_names = _names(raw, self.sections["TNAM"], 255)
        self.effect_names = _names(raw, self.sections["ENAM"], 4096)

        def table(tag, stride, limit, dtype="<u4"):
            start, end = self.sections[tag]
            count, rest = divmod(end-start, stride)
            require(not rest and count <= limit, "EXI2 "+tag+" size")
            return np.frombuffer(raw, dtype, (end-start)//4, start).reshape(count, stride//4)

        self.vectors = table("VTXS", 16, 300000, "<f4")
        self.keys = table("KFMS", 8, 120000)
        self.objects = table("OBJS", 180, 12000)
        self.emitters = table("EMTS", 172, 6000)
        self.sequences = table("SEQS", 80, 80000)
        self.rsqs = table("RSQS", 8, 4096)
        self.effects = table("EFCS", 48, 4096)
        require(self.sections["CBSQ"][0] == self.sections["CBSQ"][1], "EXI2 non-empty CBSQ")
        require(len(self.effects) == len(self.effect_names) and len(self.objects), "EXI2 counts")
        require(np.isfinite(self.vectors).all() and np.isfinite(self.keys[:, 0].view("<f4")).all() and
                np.isfinite(self.emitters[:, 3:9].view("<f4")).all() and
                np.isfinite(self.sequences[:, :16].view("<f4")).all() and
                np.isfinite(self.sequences[:, 18].view("<f4")).all(), "EXI2 non-finite value")
        self.object_tracks = _tracks(self.objects, 11, len(self.keys))
        self.emitter_tracks = _tracks(self.emitters, 9, len(self.keys))
        self.labels = [row[:6].tobytes().partition(b"\0")[0].decode("cp932") for row in self.effects]
        self._validate()
        self.textures = _texture_entries(source, archive, self.texture_names)
        self._png = {}

    def _validate(self):
        obj = self.objects
        count = (obj[:, 1] & 65535).astype(np.int64)
        maps = obj[:, 3] >> 16
        require((count >= 3).all() and count.sum() <= 1000000, "EXI2 vertex count")
        require(((maps == _NO_MAP) | (maps < len(self.texture_names))).all() and
                ((maps == _NO_MAP) == (obj[:, 10] == 0)).all(), "EXI2 texture slot")
        for column in (7, 8, 9, 10):
            require((obj[:, column]+count <= len(self.vectors)).all(), "EXI2 vector range")
        for row, n in zip(obj, count):
            pos, normal, color, uv = map(int, row[7:11])
            points = self.vectors[pos:pos+n]
            colors = self.vectors[color:color+n]
            require((points[:, 3] == 1).all() and np.abs(points[:, :3]).max() < 1.e6 and
                    colors.min() >= 0 and colors.max() <= 255, "EXI2 vertex streams")
            if normal:
                require((self.vectors[normal:normal+n, 3] == 0).all(), "EXI2 normals")
            if uv:
                require((self.vectors[uv:uv+n, 2:] == 1).all(), "EXI2 UV")
        require((self.emitters[:, 1] < len(obj)).all(), "EXI2 emitter object")
        targets = self.sequences[:, 16]
        require(((targets < len(obj)) | ((targets >= 0x8000) &
                (targets < 0x8000+len(self.emitters)))).all(), "EXI2 sequence target")
        fx = self.effects
        for first, sizes, limit in ((fx[:, 7], fx[:, 6] >> 16, len(self.sequences)),
                                    (fx[:, 9], fx[:, 8], len(self.rsqs))):
            require((first.astype(np.int64)+sizes <= limit).all(), "EXI2 effect range")

    def _at(self, tag, delta=0):
        return self.base+self.sections[tag][0]+delta

    def _effect_rows(self):
        for i, row in enumerate(self.effects):
            label = self.labels[i]
            pos, name = self.effect_names[i]
            first, count = int(row[7]), int(row[6] >> 16)
            values = dict(name=name, label=label, nameOffset=self.base+pos, duration=int(row[6] & 65535),
                          firstSequence=first, sequences=count, firstRSQS=int(row[9]), rsqs=int(row[8]),
                          words40_44=row[10:].tolist())
            # Some adjacent effects share a boundary sequence. Honour both
            # explicit ranges instead of inferring counts from the next offset.
            if i+1 < len(self.effects) and first+count > self.effects[i+1, 7]:
                values["overlapWithNext"] = first+count-int(self.effects[i+1, 7])
            yield record(i, "EFCS", self._at("EFCS", i*48), f"{name}   ·   {label}", fields(values))

    def _sequence_rows(self):
        # Page the complete stream once, independently of overlapping EFCS ranges.
        for first in range(0, len(self.sequences), 16):
            block = self.sequences[first:first+16]
            items = {}
            for i, row in enumerate(block, first):
                target = int(row[16])
                kind = "emitter" if target & 0x8000 else "object"
                items[f"#{i}"] = {kind:target & 0x7fff, "start":int(row[17] & 65535),
                                  "duration":int(row[17] >> 16), "float72":float(row.view("<f4")[18]),
                                  "word76":int(row[19]), "matrix":row[:16].view("<f4").reshape(4,4).tolist()}
            yield record(first, "SEQS", self._at("SEQS", first*80), f"#{first}–{first+len(block)-1}", fields(items))

    def rows(self):
        summary = {tag:dict(offset=self.base+p, bytes=end-p) for tag,(p,end) in self.sections.items()}
        yield record(0, "EXI2", self.base, f"FORM EXI2   ·   {len(self.effects)} EFCS   ·   {len(self.objects)} OBJS",
                     fields(summary))
        yield from self._effect_rows()
        for i, (pos, label) in enumerate(self.texture_names):
            path, index = self.textures[i]
            yield record(i, "TNAM", self.base+pos, label, fields(dict(slot=i, name=label, file=path, index=index)), path)
        for i, row in enumerate(self.objects):
            head = row.view("<u2")
            slot = int(head[7])
            title = self.texture_names[slot][1] if slot != _NO_MAP else "—"
            data = dict(word0=int(head[0]), duration=int(head[1]), vertices=int(head[2]), flags=int(head[3]),
                        words8_12=head[4:7].tolist(), texture=slot, words16_26=head[8:14].tolist(),
                        positions=int(row[7]), normals=int(row[8]) or None, colors=int(row[9]), uv=int(row[10]) or None,
                        tracks_mode_count_first=self.object_tracks[i].tolist())
            if slot in self.textures:
                data["textureFile"] = self.textures[slot][0]
            yield record(i, "EXI_MODEL", self._at("OBJS", 180*i), f"OBJS #{i}   ·   {head[2]} V   ·   {title}", fields(data))
        for i, row in enumerate(self.emitters):
            obj = int(row[1])
            data = dict(words0_2=row.view("<u2")[:2].tolist(), object=obj, word8=int(row[2]),
                        floats12_32=row[3:9].view("<f4").tolist(), tracks_mode_count_first=self.emitter_tracks[i].tolist())
            yield record(i, "EMTS", self._at("EMTS", 172*i), f"#{i}   →   OBJS #{obj}", fields(data))
        yield from self._sequence_rows()
        for i, row in enumerate(self.rsqs):
            yield record(i, "RSQS", self._at("RSQS", 8*i), f"RSQS #{i}", fields(dict(words=row.view("<u2").tolist())))
        for tag, table, stride in (("KFMS", self.keys, 8), ("VTXS", self.vectors, 16)):
            for first in range(0, len(table), 64):
                block = table[first:first+64]
                if tag == "KFMS":
                    data = {f"#{j}":[float(row.view("<f4")[0]), int(row[1])] for j,row in enumerate(block, first)}
                else:
                    data = {f"#{j}":row.tolist() for j,row in enumerate(block, first)}
                yield record(first, tag, self._at(tag, first*stride), f"#{first}–{first+len(block)-1}", fields(data))

    def image(self, slot, level=0, info=None):
        from donor_legacy_image import noire
        require(0 <= slot < len(self.textures) and level == 0, "EXI2 texture layer")
        path, index = self.textures[slot]
        raw, _ = indexed(self.source, self.archive, path, index)
        img = noire(raw, level, info)
        if info is not None:
            info.update(layers=len(self.textures), layer=slot)
        return img

    def _material(self, slot):
        from classic_world import png
        from PIL import Image
        if slot not in self._png:
            # The untextured strip deliberately has no source map. The model
            # viewer has no per-vertex colour channel, so keep its surface neutral.
            img = Image.new("RGB", (2,2), (200,204,217)) if slot == _NO_MAP else self.image(slot)
            data = png(img)
            require(sum(map(len, self._png.values()))+len(data) <= 32 << 20, "EXI2 texture budget")
            self._png[slot] = data
        return self._png[slot]

    def _maps(self, slot):
        if slot == _NO_MAP:
            return []
        path, index = self.textures[slot]
        return [dict(game=11, archive=self.archive, path=path, index=index,
                     role="colour", original=self.texture_names[slot][1])]

    def _geometry(self, i):
        row = self.objects[i]
        n = int(row[1] & 65535)
        pos, normal, _, uv = map(int, row[7:11])
        points = self.vectors[pos:pos+n, :3].astype(float)
        coords = self.vectors[uv:uv+n, :2] if uv else np.zeros((n,2))
        # Alternating strip winding, including repeated positions at restarts.
        faces = np.arange(n-2, dtype=np.int32)[:, None]+np.array([0,1,2], dtype=np.int32)
        faces[1::2, :2] = faces[1::2, 1::-1]
        edges = np.diff(points, axis=0)
        areas = np.linalg.norm(np.cross(edges[:-1], edges[1:]), axis=1)
        faces = faces[areas > 1.e-10]
        require(len(faces), "EXI2 empty triangle strip")
        return points, coords, faces, normal

    def scene(self, ordinal, render):
        from classic_world import normals
        from donor_model import pack
        indices = range(len(self.objects)) if ordinal is None else [ordinal]
        columns = isqrt(len(indices)-1)+1
        grouped = defaultdict(list)
        for i in indices:
            grouped[int(self.objects[i, 3] >> 16)].append(i)
        objects, images, maps, slots = [], {}, [], []
        for slot, ids in grouped.items():
            links = self._maps(slot)
            label = f"TNAM #{slot} · {links[0]['original']}" if links else "OBJS #"+str(ids[0])
            if ordinal is not None and links:
                label = f"OBJS #{ordinal} · {label}"
            points, coords, triangles, original_normals = [], [], [], []
            offset = total = 0
            for i in ids:
                p, uv, faces, normal = self._geometry(i)
                total += len(faces)
                if not render:
                    continue
                if ordinal is None:
                    # The bank is a library, not a simultaneous effect. Keep
                    # original positions in the individual object preview.
                    p -= (p.min(axis=0)+p.max(axis=0))*.5
                    p /= max(float(np.ptp(p, axis=0).max()), 1.e-6)
                    p += [1.25*(i%columns), -1.25*(i//columns), 0.]
                if normal:
                    original_normals.append((offset, self.vectors[normal:normal+len(p), :3]))
                points.append(p)
                coords.append(uv)
                triangles.append(faces+offset)
                offset += len(p)
            if not render:
                slots.append(dict(name=label, triangles=total, images=[m["path"] for m in links]))
                continue
            vertices, indices_ = np.concatenate(points), np.concatenate(triangles)
            surface = normals(vertices, indices_)
            for at, vectors in original_normals:
                surface[at:at+len(vectors)] = vectors
            mesh = dict(vertices=vertices, uv=np.concatenate(coords), normals=surface, parts={label:indices_})
            images[slot] = self._material(slot)
            maps.append(links)
            objects.append((label, mesh, {label:slot}))
        if not render:
            return slots
        result = pack(objects, images)
        result["particleMeshes"] = True
        for mesh, links in zip(result["meshes"], maps, strict=True):
            mesh["parts"][0]["sourceMaps"] = links
        return result


def bank(source, archive, name, index):
    identity = (archive, name, index)
    def fingerprint():
        stat = source.path(archive).stat()
        return (stat.st_size, stat.st_mtime_ns, stat.st_ino)

    previous = getattr(source, "_noire_exi_bank", None)
    if previous is not None and previous[0] == identity and previous[1] == fingerprint():
        return previous[2]
    # Validate an unfamiliar archive via the catalog before looking up its path.
    raw, base = indexed(source, archive, name, index)
    current = Bank(source, archive, raw, base)
    source._noire_exi_bank = (identity, fingerprint(), current)
    return current

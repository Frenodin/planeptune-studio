"""Convert the JSON Spine 3.6 effects to the same timelines as .skel characters."""
import json
import numpy as np
from super_rpg_spine import Attachment, Clip, check


def _xy(data, keys):
    return tuple(data.get(k, 1. if k in ("scaleX", "scaleY", "rotateMix", "translateMix") else 0.)
                 for k in keys.split())


def _colour(row):
    return int(row.get("color", row.get("light", "ffffffff")), 16)


def _vertices(data, count, joint, bone_count):
    raw = data["vertices"]
    check(0 < count <= 65536, "vertices")
    if len(raw) == count*2:
        return None, joint, np.asarray(raw, float).reshape(count, 2), None
    ids, bones, points, weights = [], [], [], []
    pos = 0
    for i in range(count):
        size = raw[pos]
        pos += 1
        check(0 < size <= 256, "influences")
        for _ in range(size):
            j,x,y,w = raw[pos:pos+4]
            check(0 <= j < bone_count and 0 <= w <= 1.001, "weights")
            pos += 4
            ids.append(i)
            bones.append(j)
            points.append((x,y))
            weights.append(w)
    check(pos == len(raw), "vertices length")
    return np.asarray(ids, np.int32), np.asarray(bones, np.int32), np.asarray(points, float), np.asarray(weights)


def _attachment(item, key, joint, bone_count):
    kind = item.get("type", "region")
    name = item.get("path", item.get("name", key))
    if kind == "region":
        params = _xy(item, "rotation x y scaleX scaleY width height")
        return Attachment(name, 0, params, colour=_colour(item))
    if kind == "mesh":
        uv = np.asarray(item["uvs"], float).reshape(-1, 2)
        faces = np.asarray(item["triangles"], np.int32).reshape(-1, 3)
        check(len(faces) and faces.min() >= 0 and faces.max() < len(uv), "triangles")
        vertices = _vertices(item, len(uv), joint, bone_count)
        return Attachment(name, 2, uv=uv, vertices=vertices, faces=faces, colour=_colour(item))
    check(kind in ("path", "boundingbox"), "attachment "+kind)
    vertices = _vertices(item, item["vertexCount"], joint, bone_count)
    return Attachment(name, 4 if kind == "path" else 1, vertices=vertices)


class JsonRig:
    def __init__(self, data):
        check(16 <= len(data) <= 48 << 20, "JSON size")
        doc = json.loads(data)
        head = doc["skeleton"]
        self.version = head["spine"]
        check(self.version.startswith("3.6."), self.version)
        self.width, self.height = _xy(head, "width height")
        check(0 < len(doc["bones"]) <= 4096 and len(doc["slots"]) <= 8192, "rig size")
        self.bones = [b["name"] for b in doc["bones"]]
        self._bones = {k:i for i,k in enumerate(self.bones)}
        self.parents = [self._bones[b["parent"]] if i else -1 for i,b in enumerate(doc["bones"])]
        check(all(j < i for i,j in enumerate(self.parents)), "parents")
        self.modes = [0]*len(self.parents)
        self.base = np.asarray([_xy(b, "rotation x y scaleX scaleY shearX shearY length")
                                for b in doc["bones"]], float)
        check(np.isfinite(self.base).all(), "setup pose")
        blends = ("normal", "additive", "multiply", "screen")
        self.slots = [(s["name"], self._bones[s["bone"]], _colour(s), s.get("attachment"),
                       blends.index(s.get("blend", "normal"))) for s in doc["slots"]]
        self._slots = {item[0]:i for i,item in enumerate(self.slots)}
        self.skins = {}
        for skin, slots in doc["skins"].items():
            items = {}
            for name, entries in slots.items():
                slot = self._slots[name]
                for key, entry in entries.items():
                    items[slot,key] = _attachment(entry, key, self.slots[slot][1], len(self.bones))
            self.skins[skin] = items
        self.ik, self.transforms, self.paths = [], [], []
        for p in doc.get("path", ()):
            params = (("fixed", "percent").index(p.get("positionMode", "percent")),
                      ("length", "fixed", "percent").index(p.get("spacingMode", "length")),
                      ("tangent", "chain", "chainScale").index(p.get("rotateMode", "tangent")),
                      *_xy(p, "rotation position spacing rotateMix translateMix"))
            ids = [self._bones[k] for k in p["bones"]]
            self.paths.append((p["name"], p.get("order", 0), ids, self._slots[p["target"]], params))
        self.raw = bytearray()
        self.clips = {}
        for name, track in doc["animations"].items():
            clip = self._clip(track)
            self.clips[name] = clip, clip.duration
        self.raw = bytes(self.raw)

    def selected(self, name):
        return self.clips[name][0]

    def _clip(self, track):
        timelines = []
        end = 0.
        def timeline(kind, key, values, read):
            nonlocal end
            frames = []
            for item in values:
                t = item.get("time", 0.)
                check(0 <= t <= 1800 and (not frames or t >= frames[-1][0]), "frame time")
                control = item.get("curve")
                curve = 1 if control == "stepped" else tuple(control) if control else 0
                check(curve in (0, 1) or len(curve) == 4, "curve")
                frames.append((t, read(item), curve))
            if frames:
                end = max(end, frames[-1][0])
                timelines.append((kind, key, frames))

        def sparse(frame):
            vs = frame.get("vertices")
            if vs:
                pos = len(self.raw)
                self.raw.extend(np.asarray(vs, ">f4").tobytes())
                return frame.get("offset", 0), pos, len(vs)

        def order(frame):
            offsets = [(self._slots[v["slot"]], v["offset"]) for v in frame.get("offsets", ())]
            check(all(0 <= i+n < len(self.slots) for i,n in offsets), "draw order")
            return offsets

        for name, tracks in track.get("slots", {}).items():
            for kind, frames in tracks.items():
                if kind == "attachment":
                    timeline(kind, self._slots[name], frames, lambda x:x.get("name"))
                elif kind in ("color", "twoColor"):
                    timeline("colour", self._slots[name], frames, _colour)
        for name, tracks in track.get("bones", {}).items():
            for kind, frames in tracks.items():
                idx = ("rotate", "translate", "scale", "shear").index(kind)
                if kind == "scale":
                    read = lambda x:(x.get("x", 1.), x.get("y", 1.))
                else:
                    read = lambda x, keys="angle" if idx == 0 else "x y":_xy(x, keys)
                timeline(idx, self._bones[name], frames, read)
        for name, tracks in track.get("paths", {}).items():
            path = next(i for i,v in enumerate(self.paths) if v[0] == name)
            for kind, frames in tracks.items():
                idx = ("position", "spacing", "mix").index(kind)
                keys = "rotateMix translateMix" if idx == 2 else kind
                timeline("path", (path, idx), frames, lambda x:_xy(x, keys))
        for skin, slots in track.get("deform", {}).items():
            for name, attachments in slots.items():
                for key, frames in attachments.items():
                    timeline("deform", (list(self.skins).index(skin), self._slots[name], key), frames, sparse)
        timeline("order", 0, track.get("drawOrder", ()), order)
        for event in track.get("events", ()):
            end = max(end, event.get("time", 0.))
        check(end <= 1800, "duration")
        return Clip(end, timelines)

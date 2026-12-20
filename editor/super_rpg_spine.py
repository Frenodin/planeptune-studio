"""Read the Spine 3.6 skeletons in Super Neptunia RPG, without loading game code."""
from dataclasses import dataclass
import math
from struct import Struct
import numpy as np


def check(ok, field):
    if not ok:
        raise ValueError("Spine 3.6 · "+str(field))


FLOAT = Struct(">f")
VALUES = [Struct(">"+str(n)+"f") for n in range(12)]
COLOR = Struct(">I")


@dataclass
class Attachment:
    path: str
    kind: int
    # Regions have seven local parameters. Meshes have weighted positions and UV.
    local: object = None
    uv: object = None
    faces: object = None
    vertices: object = None
    colour: int = 0xffffffff


@dataclass
class Clip:
    duration: float
    tracks: list


class Reader:
    def __init__(self, data):
        check(16 <= len(data) <= 48 << 20, "skeleton size")
        self.raw = data
        self.pos = 0

    def byte(self):
        i = self.pos
        self.pos = i+1
        return self.raw[i]

    def var(self):
        a = self.raw
        i = self.pos
        n = a[i]
        i += 1
        if n >= 128:
            n &= 127
            for shift in (7, 14, 21, 28):
                b = a[i]
                i += 1
                n |= (b & 127) << shift
                if b < 128:
                    break
            else:
                raise ValueError("Spine · invalid varint")
        self.pos = i
        return n

    def count(self, limit=65536):
        n = self.var()
        check(n <= limit, f"count {n} @ {self.pos}")
        return range(n)

    def text(self):
        n = self.var()-1
        if n < 0:
            return None
        i = self.pos
        self.pos += n
        check(n <= 65536 and self.pos <= len(self.raw), "string")
        return self.raw[i:self.pos].decode("utf8")

    def colour(self):
        c, = COLOR.unpack_from(self.raw, self.pos)
        self.pos += 4
        return c

    def floats(self, n):
        value = VALUES[n].unpack_from(self.raw, self.pos)
        self.pos += 4*n
        return value

    def array(self, n, dtype=">f4"):
        check(0 <= n <= 2000000, "array")
        values = np.frombuffer(self.raw, dtype, n, self.pos)
        self.pos += values.nbytes
        return values

    def vertices(self, n, joint):
        check(n <= 65536, "vertices")
        if not self.byte():
            return (None, joint, self.array(2*n).astype(float).reshape(-1, 2), None)
        v, bones, points, weights = [], [], [], []
        for i in range(n):
            for _ in self.count(256):
                j = self.var()
                x, y, w = self.floats(3)
                check(j < len(self.bones) and 0 <= w <= 1.001, "weights")
                v.append(i)
                bones.append(j)
                points.append((x, y))
                weights.append(w)
        check(len(weights) >= n, "weighted vertices")
        return (np.asarray(v, dtype=np.int32), np.asarray(bones, dtype=np.int32),
                np.asarray(points, dtype=float), np.asarray(weights, dtype=float))

    def attachment(self, slot, key):
        name = self.text() or key
        kind = self.byte()
        joint = self.slots[slot][1]
        if kind == 0:  # region
            return Attachment(self.text() or name, kind, self.floats(7), colour=self.colour())
        if kind in (2, 3):  # mesh or linked mesh
            path = self.text() or name
            colour = self.colour()
            if kind == 2:
                n = self.var()
                uv = self.array(n*2).astype(float).reshape(-1, 2)
                faces = self.array(self.var(), ">u2").astype(np.int32).reshape(-1, 3)
                vertices = self.vertices(n, joint)
                self.var()  # convex hull length
                if self.extra:
                    self.array(self.var(), ">u2")
                check(len(faces) and faces.max() < n, "triangles")
                a = Attachment(path, kind, uv=uv, faces=faces, vertices=vertices, colour=colour)
            else:
                a = Attachment(path, kind, (self.text() or "default", self.text(), self.byte()), colour=colour)
            if self.extra:
                self.floats(2)
            return a
        if kind == 4:
            self.byte()
            self.byte()
        if kind in (1, 4, 6):
            end = self.var() if kind == 6 else None
            n = self.var()
            vertices = self.vertices(n, joint)
            if kind == 4:
                self.array(n//3)
            a = Attachment(name, kind, end, vertices=vertices)
        elif kind == 5:
            a = Attachment(name, kind, self.floats(3))
        else:
            raise ValueError(f"Spine · attachment {kind} @ {self.pos}")
        if self.extra:
            self.colour()
        return a

    def skin(self, name):
        items = {}
        for _ in self.count():
            slot = self.var()
            check(slot < len(self.slots), "slot")
            for _ in self.count():
                key = self.text()
                items[slot, key] = self.attachment(slot, key)
        if items or name != "default":
            self.skins[name] = items

    def curve(self):
        k = self.byte()
        if k == 2:
            return self.floats(4)
        if k > 1:
            raise ValueError(f"Spine · curve {k} @ {self.pos}")
        return k

    def animation(self, read):
        tracks = []
        end = 0.
        def timed(kind, idx, dim, n, mode=0):
            nonlocal end
            frames = [] if read else None
            check(0 < n <= 65536, "timeline")
            for i in range(n):
                vals = self.floats(dim+1)
                if mode == 1:  # slot attachment
                    val = self.text()
                elif mode in (2, 3):  # slot colours
                    val = self.colour()
                    if mode == 3:
                        self.pos += 4
                elif mode == 4:  # IK mix and bend
                    val = (vals[1], 1 if self.byte() == 1 else -1)
                elif mode == 5:  # deformation is sparse, indexed by influence
                    count = self.var()
                    if count:
                        start = self.var()
                        check(count <= 2000000 and start <= 2000000, "deformation")
                        val = (start, self.pos, count)
                        self.pos += count*4
                    else:
                        val = None
                else:
                    val = vals[1:] if read else None
                curve = 0 if i == n-1 or mode == 1 else self.curve()
                if read:
                    frames.append((vals[0], val, curve))
            check(0 <= vals[0] <= 1800, "timeline duration")
            end = max(end, vals[0])
            if read:
                tracks.append((kind, idx, frames))
        for _ in self.count():
            slot = self.var()
            for _ in self.count():
                typ = self.byte()
                check(typ < 3, "slot key")
                timed("attachment" if typ == 0 else "colour", slot, 0, self.var(), typ+1)
        for _ in self.count():
            bone = self.var()
            for _ in self.count():
                typ = self.byte()
                check(typ < 4 and bone < len(self.bones), "bone key")
                timed(typ, bone, 1 if not typ else 2, self.var())
        for _ in self.count():
            timed("ik", self.var(), 1, self.var(), 4)
        for _ in self.count():
            timed("transform", self.var(), 4, self.var())
        for _ in self.count():
            ident = self.var()
            for _ in self.count():
                typ = self.byte()
                timed("path", (ident, typ), 2 if typ == 2 else 1, self.var())
        for _ in self.count():
            skin = self.var()
            for _ in self.count():
                slot = self.var()
                for _ in self.count():
                    key = self.text()
                    timed("deform", (skin, slot, key), 0, self.var(), 5)
        order = []
        for _ in self.count():
            tm, = self.floats(1)
            offsets = []
            for _ in self.count(len(self.slots)):
                slot, offset = self.var(), self.var()
                if offset >= (1 << 31):
                    offset -= 1 << 32
                check(0 <= slot+offset < len(self.slots), f"draw order {slot} {offset} @ {self.pos}")
                offsets.append((slot, offset))
            end = max(end, tm)
            if read:
                order.append((tm, offsets, 0))
        if order:
            tracks.append(("order", 0, order))
        for _ in self.count():
            tm, = self.floats(1)
            self.var()
            self.var()
            self.pos += 4
            if self.byte():
                self.text()
            end = max(end, tm)
        return Clip(end, tracks)


    def setup(self):
        self.text()  # hash
        self.version = self.text()
        check(self.version in ("3.6.52", "3.6.53"), self.version)
        self.width, self.height = self.floats(2)
        self.extra = self.byte()
        if self.extra:
            self.floats(1)
            self.text()
        self.bones, self.parents, self.modes, pose = [], [], [], []
        for i in self.count(4096):
            name = self.text()
            parent = self.var() if i else -1
            check(name and parent < i, "bone")
            self.bones.append(name)
            self.parents.append(parent)
            pose.append(self.floats(8))
            self.modes.append(self.var())
            if self.extra:
                self.colour()
        self.base = np.asarray(pose)
        check(len(self.bones) and np.isfinite(self.base).all(), "setup pose")
        self.slots = []
        for _ in self.count(8192):
            name, bone = self.text(), self.var()
            tint = self.colour()
            self.colour()  # secondary colour
            self.slots.append((name, bone, tint, self.text(), self.var()))
            check(bone < len(self.bones), "slot bone")
        self.ik, self.transforms, self.paths = [], [], []
        for dest in (self.ik, self.transforms, self.paths):
            for _ in self.count(4096):
                name, order = self.text(), self.var()
                bones = [self.var() for _ in self.count(4096)]
                target = self.var()
                if dest is self.ik:
                    params = (self.floats(1)[0], 1 if self.byte() == 1 else -1)
                elif dest is self.transforms:
                    params = (self.byte(), self.byte(), *self.floats(10))
                else:
                    params = (self.var(), self.var(), self.var(), *self.floats(5))
                dest.append((name, order, bones, target, params))
        self.skins = {}
        self.skin("default")
        for _ in self.count(4096):
            self.skin(self.text())
        for skin in self.skins.values():
            for (slot, _), a in skin.items():
                if a.kind == 3:
                    parent, name, inherit = a.local
                    base = self.skins[parent][slot, name]
                    a.uv, a.faces, a.vertices = base.uv, base.faces, base.vertices
        self.events = []
        for _ in self.count():
            self.events.append((self.text(), self.var(), self.floats(1)[0], self.text()))
        self.first = self.pos
        self.clips = {}
        return self

    def scan(self):
        self.pos = self.first
        for _ in self.count(4096):
            name = self.text()
            pos = self.pos
            clip = self.animation(False)
            check(name and name not in self.clips and 0 <= clip.duration <= 1800, "clip")
            self.clips[name] = (pos, clip.duration)
        check(self.pos == len(self.raw), f"trailing {len(self.raw)-self.pos}")
        return self

    def selected(self, name):
        self.pos = self.clips[name][0]
        return self.animation(True)

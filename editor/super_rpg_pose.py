"""Evaluate the original Spine timelines in the game's 2D coordinate system."""
from bisect import bisect_right
from functools import lru_cache
import math
import numpy as np
from super_rpg_spine import check


@lru_cache(maxsize=4096)
def curve_table(control):
    # The 3.6 curve evaluator samples the cubic at ten equal intervals.
    x, y, z, w = control
    out = []
    for i in range(11):
        t = i*.1
        a, b = 3*t*(1-t)**2, 3*t*t*(1-t)
        out.append((a*x+b*z+t**3, a*y+b*w+t**3))
    return out


def interpolate(a, b, t):
    curve = a[2]
    if curve == 1 or t == a[0]:
        return 0.
    f = (t-a[0])/(b[0]-a[0])
    if not curve:
        return f
    pts = curve_table(curve)
    i = max(1, min(10, bisect_right(pts, (f, float("inf")))))
    x1, y1 = pts[i-1]
    x2, y2 = pts[i]
    return y1+(y2-y1)*(f-x1)/max(1e-8, x2-x1)


def order_slots(size, offsets):
    result = [None]*size
    used = set()
    for slot, delta in offsets:
        result[slot+delta] = slot
        used.add(slot)
    left = iter(i for i in range(size) if i not in used)
    return [next(left) if i is None else i for i in result]


def rgba(n):
    return (n >> 24, (n >> 16) & 255, (n >> 8) & 255, n & 255)


def delta(x):
    return (x+math.pi) % math.tau-math.pi


def turn(mat, a):
    c, s = math.cos(a), math.sin(a)
    mat[:2, :2] = ((c, -s), (s, c)) @ mat[:2, :2]


def angle(m):
    return math.atan2(m[1, 0], m[0, 0])


def axis(m):
    return math.hypot(m[0, 0], m[1, 0])


def sign(m):
    return 1 if m[0, 0]*m[1, 1] >= m[1, 0]*m[0, 1] else -1


class Pose:
    def __init__(self, rig, clip=None, t=0., skin=None):
        self.rig = rig
        self.local = rig.base.copy()
        self.slots = [a[3] for a in rig.slots]
        self.tint = [rgba(a[2]) for a in rig.slots]
        self.order = range(len(self.slots))
        self.ik = [v[-1] for v in rig.ik]
        self.transforms = [v[-1][-4:] for v in rig.transforms]
        self.paths = [list(v[-1]) for v in rig.paths]
        self.deform = {}
        self.skin = skin or ("normal" if "normal" in rig.skins else
                             next((n for n in rig.skins if n != "default"), "default"))
        self.active = rig.skins.get(self.skin, {})
        self.default = rig.skins.get("default", {})
        if clip is not None:
            self.apply(clip, t)
        self.solve()

    def apply(self, clip, t):
        skin_names = list(self.rig.skins)
        for typ, key, frames in clip.tracks:
            i = bisect_right(frames, (t,))  # equal-time frames must be applied too
            while i < len(frames) and frames[i][0] == t:
                i += 1
            if not i:
                continue
            current = frames[i-1]
            v = current[1]
            if typ == "attachment":
                self.slots[key] = v
                continue
            if typ == "order":
                self.order = order_slots(len(self.slots), v)
                continue
            nxt = frames[i] if i < len(frames) else None
            f = interpolate(current, nxt, t) if nxt else 0.
            if typ == "deform":
                layer, slot, name = key
                if layer < len(skin_names) and skin_names[layer] in ("default", self.skin):
                    self.deform[slot, name] = (v, nxt[1] if f else None, f)
                continue
            if typ == "colour":
                c = rgba(v)
                self.tint[key] = tuple(x+(y-x)*f for x,y in zip(c, rgba(nxt[1]))) if f else c
                continue
            if typ == 0:
                x = v[0]
                if f:
                    x += ((nxt[1][0]-x+180) % 360-180)*f
                self.local[key, 0] += x
                continue
            if typ == "ik":
                self.ik[key] = (v[0]+(nxt[1][0]-v[0])*f if f else v[0], v[1])
                continue
            if f:
                v = tuple(x+(y-x)*f for x,y in zip(v,nxt[1]))
            if typ == 1:
                self.local[key, 1] += v[0]
                self.local[key, 2] += v[1]
            elif typ == 2:
                self.local[key, 3] *= v[0]
                self.local[key, 4] *= v[1]
            elif typ == 3:
                self.local[key, 5] += v[0]
                self.local[key, 6] += v[1]
            elif typ == "transform":
                self.transforms[key] = v
            elif typ == "path":
                idx, channel = key
                self.paths[idx][4+channel:4+channel+len(v)] = v

    def solve(self):
        r = self.rig
        if not hasattr(r, "children"):
            r.children = [[] for _ in r.parents]
            for i, p in enumerate(r.parents):
                if p >= 0:
                    r.children[p].append(i)
            r.constraints = sorted((order, kind, i, joints, dst, args) for kind, group in
                                   enumerate((r.ik, r.transforms, r.paths)) for i, (_, order, joints, dst, args)
                                   in enumerate(group))
        a = self.local
        rad = np.radians(a[:, :1]+a[:, 5:7]+(0., 90.))
        local = np.zeros((len(a), 3, 3))
        local[:, 0, :2] = np.cos(rad)*a[:, 3:5]
        local[:, 1, :2] = np.sin(rad)*a[:, 3:5]
        local[:, :2, 2] = a[:, 1:3]
        local[:, 2, 2] = 1.
        self.matrices = local
        self.world = np.empty_like(local)
        for i in range(len(a)):
            self.update(i)
        for _, typ, i, ids, dst, args in r.constraints:
            if typ == 0:
                mix, bend = self.ik[i]
                if mix:
                    self.aim(ids, dst, mix, bend)
            elif typ == 1:
                v = self.transforms[i]
                if any(v):
                    self.follow(ids, dst, args, v)
            elif typ == 2 and any(self.paths[i][-2:]):
                self.path(ids, dst, self.paths[i])
        check(np.isfinite(self.world).all(), "joint matrices")

    def update(self, i):
        p = self.rig.parents[i]
        m = self.matrices[i]
        if p < 0:
            self.world[i] = m
            return
        a = self.world[p]
        w = self.world[i]
        w[:] = a @ m
        mode = self.rig.modes[i]
        if mode == 0:
            return
        if mode == 1:  # translation only
            w[:2, :2] = m[:2, :2]
        elif mode == 2:  # no rotation or reflection
            l = axis(a)
            if l > 1e-6:
                q = abs(a[0, 0]*a[1, 1]-a[1, 0]*a[0, 1])/(l*l)
                c, s = a[0, 0]/l, a[1, 0]/l
                basis = np.array(((l*c, -l*q*s), (l*s, l*q*c)))
                w[:2, :2] = basis @ ((c, s), (-s, c)) @ m[:2, :2]
        else:  # no scale, optionally no reflection
            rot = math.radians(self.local[i, 0])
            c, s = math.cos(rot), math.sin(rot)
            x, y = a[0, 0]*c+a[0, 1]*s, a[1, 0]*c+a[1, 1]*s
            length = max(math.hypot(x, y), 1e-8)
            x, y = x/length, y/length
            h = sign(a) if mode == 3 else 1
            basis = np.array(((x, -h*y), (y, h*x)))
            w[:2, :2] = basis @ ((c, s), (-s, c)) @ m[:2, :2]

    def children(self, i, skip=()):
        for j in self.rig.children[i]:
            if j not in skip:
                self.update(j)
                self.children(j, skip)

    def aim(self, ids, dst, mix, bend):
        w = self.world
        a = w[ids[0]]
        target = w[dst, :2, 2]
        dx, dy = target-a[:2, 2]
        theta = math.atan2(dy, dx)
        if len(ids) == 1:
            turn(a, mix*delta(theta-angle(a)))
        elif len(ids) == 2:
            b = w[ids[1]]
            x, y = b[:2, 2]-a[:2, 2]
            l = math.hypot(x, y)
            h = axis(b)*self.local[ids[1], 7]
            radius = math.hypot(dx, dy)
            if radius*l > 1e-7:
                elbow = math.acos(max(-1., min(1., (radius*radius+l*l-h*h)/(2*radius*l))))
                turn(a, mix*delta(theta-sign(a)*bend*elbow-math.atan2(y, x)))
                self.update(ids[1])
                dx, dy = target-b[:2, 2]
                turn(b, mix*delta(math.atan2(dy, dx)-angle(b)))
        self.children(ids[0], ids)
        if len(ids) > 1:
            self.children(ids[1])

    def follow(self, ids, dst, args, mix):
        local, relative, rot, x, y, sx, sy, sh = args[:8]
        m = self.matrices if local else self.world
        a = m[dst]
        for j in ids:
            b = m[j]
            if mix[0]:
                diff = angle(a)+sign(a)*math.radians(rot)-(0 if relative else angle(b))
                turn(b, delta(diff)*mix[0])
            if mix[1]:
                p = a[:2] @ (x, y, 1.)
                b[:2, 2] += (p-(0 if relative else b[:2, 2]))*mix[1]
            if mix[2]:
                for axis_id, off in enumerate((sx, sy)):
                    prev = math.hypot(*b[:2, axis_id])
                    if prev > 1e-7:
                        target = math.hypot(*a[:2, axis_id])+off
                        b[:2, axis_id] *= 1+(target/(1 if relative else prev)-1)*mix[2]
            if mix[3]:
                ay = math.atan2(a[1, 1], a[0, 1])
                by = math.atan2(b[1, 1], b[0, 1])
                target = ay-angle(a)-(math.pi/2 if relative else by-angle(b))+math.radians(sh)
                tilt = by+mix[3]*delta(target)
                b[:2, 1] = np.array((math.cos(tilt), math.sin(tilt)))*math.hypot(*b[:2, 1])
            if local:
                self.update(j)
            self.children(j)

    def attachment(self, slot):
        key = slot, self.slots[slot]
        return self.active.get(key) or self.default.get(key)

    def coordinates(self, slot, item):
        indices, joints, points, weights = item.vertices
        offsets = self.deform.get((slot, self.slots[slot]))
        if offsets:
            left, right, f = offsets
            points = points.copy()
            flat = points.reshape(-1)
            for span, part in ((left, 1-f), (right, f)):
                if span and part:
                    start, p, n = span
                    check(start+n <= len(flat), "deform bounds")
                    flat[start:start+n] += np.frombuffer(self.rig.raw, ">f4", n, p)*part
        m = self.world[joints]
        if indices is None:
            return points @ m[:2, :2].T+m[:2, 2]
        p = (np.einsum("nij,nj->ni", m[:, :2, :2], points)+m[:, :2, 2])*weights[:, None]
        return np.stack((np.bincount(indices, p[:, 0]), np.bincount(indices, p[:, 1])), axis=1)

    def path(self, ids, slot, params):
        line = self.attachment(slot)
        if not line or line.kind != 4:
            return
        pm, sm, rm, rot, start, gap, rotate, move = params
        pts = self.coordinates(slot, line)
        curves = [pts[j:j+4] for j in range(1, len(pts)-3, 3)]
        if not curves:
            return
        # Sample each cubic by arc length. Tracks include flexible tails, ribbons and props.
        t = np.linspace(0, 1, 17)
        basis = np.stack(((1-t)**3, 3*t*(1-t)**2, 3*t*t*(1-t), t**3), axis=1)
        path = np.concatenate([basis[:-1] @ curve for curve in curves]+[curves[-1][-1:]])
        along = np.r_[0., np.linalg.norm(np.diff(path, axis=0), axis=1).cumsum()]
        length = along[-1]
        if length < 1e-6:
            return
        s = start*length if pm else start
        def at(pos):
            idx = np.clip(np.searchsorted(along, pos), 1, len(path)-1)
            return path[idx-1]+(path[idx]-path[idx-1])*((pos-along[idx-1])/max(along[idx]-along[idx-1], 1e-6))
        here = at(s)
        for j in ids:
            m = self.world[j]
            l = self.local[j, 7]*axis(m)
            s += max(0., l+gap) if sm == 0 else gap*(length if sm == 2 else 1)
            to = at(s)
            m[:2, 2] += (here-m[:2, 2])*move
            dx, dy = to-here
            if abs(dx)+abs(dy) > 1e-7:
                turn(m, rotate*delta(math.atan2(dy, dx)-angle(m)+math.radians(rot)))
                if rm == 2 and l > 1e-6:
                    m[:2, 0] *= 1+rotate*(math.hypot(dx, dy)/l-1)
            self.children(j)
            here = to

    def visible(self):
        for slot in self.order:
            colour = self.tint[slot]
            a = self.attachment(slot)
            if not a or not hasattr(a, "page") or not colour[3] or not (a.colour & 255):
                continue
            p = self.coordinates(slot, a)
            check(len(p) == len(a.uv) and np.isfinite(p).all(), "mesh positions")
            tint = np.asarray(colour)*rgba(a.colour)/65025.
            yield slot, a, p, tint

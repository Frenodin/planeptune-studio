"""SpriteStudio SSAD records, native key times and a bounded frame sampler."""
import struct

import numpy as np

from donor_gbin import require
from donor_legacy_tables import label, sprite_parts
from donor_sample_channels import floats


def supported(game, name):
    key = name.partition("#")[0].lower()
    return (game in (1, 2, 3, 5, 11, 15, 16, 17) and key.endswith(".ssa") or
            game == 3 and key.endswith(".ssa.bak"))


def read(source, archive, name, index):
    if source.game == 11:
        from donor_legacy_data import indexed
        return indexed(source, archive, name, index)[0]
    from donor_model import ism_source
    return ism_source(source, archive, name, index)[0]


def events(buf, last):
    """UDAT is a sequence of nested UKEYs. Keep scripts as strings."""
    pos = 0
    while pos < len(buf):
        require(pos + 20 <= len(buf), "SSA event header")
        tag, size, key, width, frame = struct.unpack_from("<4sI4sII", buf, pos)
        end = pos + 8 + size
        require(tag == b"UKEY" and key == b"KEYT" and width == 4 and
                12 <= size and end <= len(buf) and frame <= last, "SSA event")
        text = ""
        if size > 12:
            require(size >= 20, "SSA event label")
            key, n = struct.unpack_from("<4sI", buf, pos + 20)
            require(key == b"KEYS" and n == size - 20, "SSA event span")
            text = label(buf[pos + 28:end])
        yield frame, text
        pos = end


def _curve(t, a, b, c, d):
    s = 1 - t
    return a*s**3 + 3*b*t*s*s + 3*c*t*t*s + d*t**3


def _sample(frames, time, values, controls, scale):
    """Hold, linear, Hermite and parametric cubic segments in SSAD order."""
    out = np.empty((frames, values.shape[1]), dtype=np.float32)
    out[:time[0]] = values[0]
    out[time[-1]:] = values[-1]
    for i, (start, end) in enumerate(zip(time, time[1:])):
        how = 0 if controls is None else controls[i, 0]
        if how == 0 or end - start == 1:
            out[start:end] = values[i]
            continue
        lo, hi = values[i], values[i + 1]
        span = end - start
        t = np.arange(span, dtype=np.float64)[:, None] / span
        if how == 1:
            out[start:end] = lo + t*(hi - lo)
        else:
            dx, dy, ex, ey = controls[i, 1:].astype(np.float64) / scale
            if how == 2:
                # The two scalar controls represent the end slopes.
                dy, ey = dy/3, ey/3
            else:
                # Each outgoing key holds BOTH handles, in frame and value units.
                lower, upper = np.zeros_like(t), np.ones_like(t)
                target = t*span
                for _ in range(22):
                    t = (lower + upper)*.5
                    left = _curve(t, 0, dx, span + ex, span) < target
                    lower, upper = np.where(left, t, lower), np.where(left, upper, t)
            out[start:end] = _curve(t, lo, lo + dy, hi + ey, hi)
            out[start] = lo
    return out


class Part:
    def __init__(self):
        self.name = ""
        self.meta = {}
        self.samples = {}
        self.events = []


_FLAGS = ("HIDE", "FLPH", "FLPV")
_VALUES = ("POSX", "POSY", "ANGL", "SCAX", "SCAY", "PRIO", "TRAN",
           "IMGX", "IMGY", "IMGW", "IMGH", "ORFX", "ORFY")


def _channels(tag, buf, last, scale):
    """Yield named value vectors. Original flags and packed colours stay in Data."""
    width = 2 if tag in _FLAGS else 7 if tag in _VALUES else 12 if tag == "PCOL" else 14 if tag == "VERT" else 0
    require(len(buf) >= 4 and len(buf) % 4 == 0, "SSA value array")
    n, = struct.unpack_from("<I", buf)
    if n == 0:
        require(len(buf) == 4, "SSA empty track")
        return
    require(width and n <= last+1 and len(buf) == 4 + 4*width*n, "SSA track size")
    keys = np.frombuffer(buf, "<i4", offset=4).reshape(n, width)
    at = keys[:, 0]
    require(0 <= at[0] <= at[-1] <= last and (at[1:] > at[:-1]).all(), "SSA key order")
    if tag in _FLAGS:
        require(((keys[:, 1] == 0) | (keys[:, 1] == 1)).all(), "SSA switch")
        yield tag, at, keys[:, 1:2], None
        return
    field = 3 if tag == "PCOL" else 9 if tag == "VERT" else 2
    mode = keys[:, field:field+5]
    require(((0 <= mode[:, 0]) & (mode[:, 0] <= 3)).all(), "SSA interpolation")
    if tag == "PCOL":
        yield "PCOL mode", at, keys[:, 1:3], None
        for corner in range(4 if (keys[:, 1] == 2).any() else 1):
            # SpriteStudio packs R in the low byte, then G, B and blend amount.
            packed = keys[:, 8 + corner].astype(np.uint32)
            rgba = (packed[:, None] >> np.array([0,8,16,24], dtype=np.uint32)) & 255
            yield f"PCOL[{corner}] RGBA", at, rgba.astype(np.float64), mode
    elif tag == "VERT":
        for corner in range(4):
            yield f"VERT[{corner}] XY", at, keys[:, 1+2*corner:3+2*corner].astype(np.float64), mode
    else:
        yield tag, at, keys[:, 1:2] / scale, mode


class Timeline:
    def __init__(self, raw, *, curves=False):
        require(32 <= len(raw) <= 4 << 20, "SSA size")
        self.version, _, last, _, count, self.fps, scale = struct.unpack_from("<7I", raw, 4)
        self.frames = last + 1
        require(self.frames <= 65536 and count <= 4096 and 0 < scale <= 1000000, "SSA limits")
        self.parts, self.channels = [], []
        budget = 0
        for j, pos, tag, params, buf in sprite_parts(raw):
            if j == len(self.parts):
                self.parts.append(Part())
            part = self.parts[j]
            if tag == "NAME":
                require(len(buf) <= 256, "SSA name")
                part.name = label(buf)
                continue
            if not params:
                if tag in ("PART", "AREA", "MYID", "PAID", "PCID", "ORGX", "ORGY", "TBDT", "SUCD"):
                    require(tag not in part.meta and len(buf) == (16 if tag == "AREA" else 4), "SSA field")
                    part.meta[tag] = struct.unpack("<4i", buf) if tag == "AREA" else struct.unpack("<i", buf)[0]
                continue
            if tag == "UDAT":
                if buf:
                    part.meta["_udat"] = pos + 16
                    part.events.extend(events(buf, last))
                continue
            for key, times, values, control in _channels(tag, buf, last, scale):
                budget += self.frames*values.shape[1]
                require(budget <= 3000000 and key not in part.samples and len(self.channels) < 8192, "SSA samples")
                samples = _sample(self.frames, times, values, control, scale)
                part.samples[key] = samples
                if curves:
                    self._add(j, key, pos + 20, times, values, control, samples)
        for j, part in enumerate(self.parts):
            meta = part.meta
            require(meta.get("PART") in ((1,) if j == 0 else (0, 2)) and
                    (j == 0 or meta.get("MYID") == j-1 and -1 <= meta.get("PAID", j) < j-1), "SSA hierarchy")
            if meta["PART"] == 0:
                # Re;Birth3 includes empty and reversed rectangles. Keep
                # their tracks, even if a part has no surface to draw.
                require("AREA" in meta and all(abs(v) <= 16384 for v in meta["AREA"]) and
                        0 <= meta.get("PCID", 0) < 4096, "SSA region")
            if part.events and curves:
                budget += self.frames
                require(budget <= 3000000, "SSA markers")
                at = np.array([t for t, _ in part.events], dtype=int)
                values = np.zeros((self.frames, 1), dtype=np.float32)
                values[at, 0] = 1
                self._add(j, "UDAT", part.meta["_udat"],
                          at, values[at], None, values)

    def _add(self, j, key, offset, times, values, mode, samples):
        keys = np.column_stack((times/self.fps, values))
        storage = "SSAD   ·   " + key
        if mode is not None:
            storage += "   ·   t, " + key + ", mode, Δx1, Δy1, Δx2, Δy2"
            keys = np.column_stack((keys, mode))
        elif key == "UDAT":
            storage += "\n" + "\n".join(f"#{t}   {s}" for t, s in self.parts[j].events)
        self.channels.append(dict(track=len(self.channels), name=f"#{j} {self.parts[j].name} · {key}",
                                  axis=12, offset=offset, components=values.shape[1],
                                  keyStride=keys.shape[1], discrete=key in _FLAGS or key=="UDAT",
                                  storage=storage, keys=floats(keys), values=floats(samples),
                                  variation=float(np.ptp(samples, axis=0).max())))


def describe(raw, member=None):
    require(member in (None, "SSA"), "SSA clip")
    track = Timeline(raw, curves=True)
    require(track.channels, "SSA channels")
    return dict(member="SSA", members=["SSA"], coordinates="SSAD · XY (px) · ANGL (rad)",
                frames=track.frames, tracks=len(track.parts), step=1/track.fps, seconds=track.frames/track.fps,
                channels=track.channels)

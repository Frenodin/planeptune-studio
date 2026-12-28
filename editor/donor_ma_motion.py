"""Native MA key directories. Times are integer sample indices, without a clock."""
from collections import defaultdict
from struct import unpack_from

import numpy as np

from donor_gbin import require
from donor_legacy_tables import record
from donor_sample_channels import floats


# This is a preview speed, not an asserted frame rate for the MA stream.
PREVIEW_RATE = 30
_NODE = {0: ("XYZ", 3), 1: ("R XYZ", 3), 2: ("S XYZ", 3)}
_MESH = {0: ("α", 1), 2: ("ΔXY", 2), 3: ("ΔUV", 2)}


class Track:
    def __init__(self, raw, order, start, n, section, label, channel, header):
        self.section = section
        self.channel = channel
        self.offset = start
        self.header = header
        self.frames = header[3]
        desc, width = (_NODE if section.startswith("N") else _MESH)[channel]
        self.name = f"{section}   {label}   ·   {channel} {desc}"
        data = np.ndarray((n, 16), order+"i4", raw, offset=start, strides=(64, 4))
        self.at = data[:, 0]
        self.modes = data[:, 5]
        self.values = data[:, 1:1+width].view(order+"f4")
        require(0 <= self.at[0] <= self.at[-1] < self.frames and
                np.all(self.at[1:] > self.at[:-1]) and np.all((0 <= self.modes) & (self.modes <= 2)) and
                np.isfinite(self.values).all() and np.abs(self.values).max() < 1e6, "MA keys")

    def sample(self, frames):
        # Keep the authored keys exact. Mode 2 switches regions immediately
        # (e.g. eye tiles), other controls are interpolated between samples.
        times = np.arange(frames)
        out = np.stack([np.interp(times, self.at, v) for v in self.values.T], axis=1)
        if (self.modes == 2).any():
            left = np.searchsorted(self.at, times, side="right").clip(1)-1
            hold = self.modes[left] == 2
            out[hold] = self.values[left[hold]]
        return out

    def graph(self, number, frames):
        data = self.sample(frames)
        keys = np.column_stack((self.at, self.values, self.modes))
        return dict(track=number, name=self.name, axis=12, offset=self.offset,
                    storage=f"MA   ·   {self.section}   ·   #{self.channel}   ·   f32 × {self.values.shape[1]} + mode",
                    components=self.values.shape[1], keyStride=keys.shape[1], keys=floats(keys),
                    values=floats(data), variation=float(np.ptp(data, axis=0).max()),
                    stepped=bool((self.modes == 2).all()))


def _tracks(raw, order, lo, end, section, label):
    require(0 <= lo < lo+128 <= end <= len(raw), "MA controls")
    dirs, count, base, size, *strides = unpack_from(order+"8I", raw, lo)
    # Earlier writers omitted the stride declaration. The physical stride
    # of each of the four tables is unchanged in these MAL/MAB revisions.
    require(base == 128 and strides in ([0]*4, [256,64,128,64]) and
            0 < size <= 8 and lo+base+size*256 <= end, "MA channel directory")
    if not count:
        return
    require(0 < count <= 128 and base+size*256 <= dirs and
            lo+dirs+128*count <= end, "MA clip directory")
    fields = _NODE if section.startswith("N") else _MESH
    for j in range(count):
        pos = lo+dirs+128*j
        first, active, a, b, flags, span = unpack_from(order+"6i", raw, pos)
        if not active:
            continue
        require(0 < active <= size and dirs+128*count <= first and lo+first+64*active <= end and
                0 < span <= 16384, "MA channel slots")
        for channel in range(active):
            offset, n = unpack_from(order+"2I", raw, lo+first+64*channel)
            if not n:
                continue
            require(channel in fields and n <= span and offset >= first+64*active and
                    lo+offset+n*64 <= end, "MA keys span")
            yield j, Track(raw, order, lo+offset, n, section, label, channel, (a,b,flags,span))


class Motions:
    def __init__(self, raw, order, sections):
        grouped = defaultdict(list)
        count = keys = 0
        for start, end, key, label in sections:
            for j, track in _tracks(raw, order, start, end, key, label):
                count += 1
                keys += len(track.at)
                require(count <= 4096 and keys <= 200000, "MA key budget")
                grouped[f"MA {j}"].append(track)
        self.clips = dict(sorted(grouped.items()))
        self.frames = {name:max(t.frames for t in items) for name, items in self.clips.items()}
        for name, items in self.clips.items():
            require(self.frames[name]*sum(t.values.shape[1] for t in items) <= 3000000, "MA samples")

    def rows(self):
        for name, tracks in self.clips.items():
            text = f"{name}   ·   {len(tracks)}   ×   {self.frames[name]}"
            fields = []
            for t in tracks:
                fields.append(f"{t.name}   ·   0x{t.offset:X}   ·   {t.header}")
                for at, values, mode in zip(t.at, t.values, t.modes):
                    values = "   ".join(f"{n:.8g}" for n in values)
                    fields.append(f"[{at}]   {values}   ·   {mode}")
            yield record("MA_TRACK", name, tracks[0].offset, text, "\n".join(fields))

    def describe(self, member=None):
        require(self.clips, "MA tracks")
        member = member or max(self.clips, key=lambda k: self.frames[k])
        require(member in self.clips, "MA selection")
        items, frames = self.clips[member], self.frames[member]
        channels = [track.graph(i,frames) for i, track in enumerate(items)]
        return dict(member=member, members=list(self.clips), tracks=len({t.section for t in items}),
                    frames=frames, channels=channels, frameTime=True, step=1/PREVIEW_RATE, seconds=frames/PREVIEW_RATE)


def describe(source, archive, name, index, member=None):
    from donor_ma import Scene
    from donor_sprite_timeline import read
    return Scene(read(source,archive,name,index),source,archive,name).motions.describe(member)

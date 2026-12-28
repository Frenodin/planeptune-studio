"""Preview bounded, readable GXT v3 textures without opening any external paths.

Header and bit fields: https://docs.vitasdk.org/group__SceGxtUser.html
Pixel tags and layouts: https://docs.vitasdk.org/gxm_8h.html
Palette ordering: https://www.psdevwiki.com/vita/index.php?title=GXT
"""
from struct import Struct
from typing import NamedTuple

_HEADER = Struct("<4s7I")
_TEXTURE = Struct("<6IHHB3x")
_LINEAR = 0x60000000
_LAYOUTS = {0: "Swizzled", _LINEAR: "Linear"}

# Each unit is one texel or one complete 4 x 4 BC block. GXM names packed
# colours from the most significant bits, Pillow consumes little-endian bytes.
_FORMATS = {
    0x85000000: ("BC1", 8), 0x85004000: ("BC1 opaque", 8),
    0x86000000: ("BC2", 16), 0x86004000: ("BC2 opaque", 16),
    0x87000000: ("BC3", 16), 0x87004000: ("BC3 opaque", 16),
    0x98000000: ("RGB", 3), 0x98001000: ("BGR", 3),
    0x05000000: ("RGB;16", 2), 0x05001000: ("BGR;16", 2),
    0x00005000: ("L8", 1), 0x00007000: ("A8", 1),
    0x07002000: ("LA", 2), 0x07003000: ("AL", 2),
}

# The first four swizzles specify byte order in memory. The other four
# share these permutations and force an opaque alpha channel.
_ORDERS = ("RGBA", "BGRA", "ABGR", "ARGB")
for _swizzle in range(8):
    _tag = _swizzle << 12
    _order = _ORDERS[_swizzle % 4]
    _suffix = " opaque" if _swizzle >= 4 else ""
    _FORMATS[0x0C000000 | _tag] = (_order + _suffix, 4)
    _FORMATS[0x02000000 | _tag] = ("4444 " + _order + _suffix, 2)
    _FORMATS[0x04000000 | _tag] = ("1555 " + _order + _suffix, 2)
    _FORMATS[0x94000000 | _tag] = ("P4 " + _order + _suffix, 0)
    _FORMATS[0x95000000 | _tag] = ("P8 " + _order + _suffix, 1)


class UnsupportedGXT(ValueError):
    """Recognized GXT container with a layout or encoding outside this subset."""


class _Level(NamedTuple):
    start: int
    width: int
    height: int
    pitch: int
    rows: int


class _Texture(NamedTuple):
    codec: str
    layout: int
    unit: int
    levels: tuple
    palette: int
    palette_index: int


def _span(pitch, rows, unit):
    # unit == 0 denotes two 4-bit palette indices per byte.
    return pitch * rows * unit if unit else (pitch * rows + 1) // 2


def _levels(start, width, height, count, block, unit, align):
    for _ in range(count):
        pitch = ((width + align - 1) // align * align + block - 1) // block
        rows = (height + block - 1) // block
        yield _Level(start, width, height, pitch, rows)
        start += _span(pitch, rows, unit)
        width, height = max(1, width >> 1), max(1, height >> 1)


def _parse(raw):
    if not _HEADER.size <= len(raw) <= 64 << 20:
        raise ValueError("GXT file size")
    magic, version, count, base, size, p4, p8, _ = _HEADER.unpack_from(raw)
    if magic != b"GXT\0":
        raise ValueError("GXT signature")
    if version != 0x10000003:
        raise UnsupportedGXT(f"GXT version {version:#x}")
    if not 1 <= count <= 4096 or _HEADER.size + count * _TEXTURE.size > base or base + size != len(raw):
        raise ValueError("GXT directory extent")
    # Both palette banks are counted in the header's data size. Each bank
    # has its own zero-based indices, and may serve multiple surfaces.
    p8_start = base + size - 1024 * p8
    p4_start = p8_start - 64 * p4
    if p4_start <= base:
        raise UnsupportedGXT("GXT palette extent")
    textures = []
    spans = []
    for i in range(count):
        pos = _HEADER.size + i * _TEXTURE.size
        start, length, index, flags, layout, fmt, w, h, mips = _TEXTURE.unpack_from(raw, pos)
        if not base <= start < start + length <= p4_start:
            raise ValueError("GXT texture extent")
        if not 1 <= w <= 4096 or not 1 <= h <= 4096 or not 1 <= mips <= max(w, h).bit_length():
            raise ValueError("GXT dimensions or mip count")
        if flags or layout not in _LAYOUTS or fmt not in _FORMATS:
            raise UnsupportedGXT(f"GXT flags {flags:#x}, layout {layout:#x}, format {fmt:#x}")
        if layout == 0 and ((w & (w - 1)) or (h & (h - 1))):
            raise ValueError("GXT swizzled dimensions")
        codec, unit = _FORMATS[fmt]
        palette = 0
        if codec.startswith(("P4 ", "P8 ")):
            begin, palettes, stride = (p8_start, p8, 1024) if unit else (p4_start, p4, 64)
            if index >= palettes:
                raise ValueError("GXT palette index")
            palette = begin + index * stride
        block = 4 if codec.startswith("BC") else 1
        # Accept tightly packed data or the Vita linear stride rounded to
        # eight texels, only when it accounts for the complete mip chain.
        alignments = (1 if unit else 2, 8) if layout == _LINEAR else (1,)
        for alignment in alignments:
            levels = tuple(_levels(start, w, h, mips, block, unit, alignment))
            end = levels[-1]
            if end.start + _span(end.pitch, end.rows, unit) == start + length:
                break
        else:
            raise ValueError("GXT mip chain size")
        spans.append((start, start + length))
        textures.append(_Texture(codec, layout, unit, levels, palette, index))
    spans.sort()
    if any(right > left for (_, right), (left, _) in zip(spans, spans[1:])):
        raise ValueError("GXT overlapping textures")
    return textures


def _metadata(texture):
    meta = dict(levels=len(texture.levels), codec="GXT · " + texture.codec,
                layout=_LAYOUTS[texture.layout])
    if texture.palette:
        meta["palette"] = texture.palette_index
    return meta


def probe(raw):
    """Validate all descriptors and describe the first surface without decoding."""
    textures = _parse(raw)
    first = textures[0].levels[0]
    return dict(_metadata(textures[0]), width=first.width, height=first.height, layers=len(textures))


def _unswizzle(data, width, height, unit):
    # Interleave Y before X within each square, retaining high bits of the
    # longer axis. Limit index arrays to 64 rows even for a 4096² texture.
    import numpy as np
    bits = min(width, height).bit_length() - 1

    def axis(length, shift):
        n = np.arange(length, dtype=np.uint32)
        result = (n >> bits) << (bits * 2)
        for j in range(bits):
            result |= ((n >> j) & 1) << (j * 2 + shift)
        return result

    x, y = axis(width, 1), axis(height, 0)
    src = np.frombuffer(data, dtype=f"V{unit}")
    dest = np.empty((height, width), dtype=src.dtype)
    for row in range(0, height, 64):
        dest[row:row+64] = src[y[row:row+64, None] | x]
    return dest.tobytes()


def _packed16(data, w, h, pitch, codec):
    """Expand little-endian 4444 or 1555 channels, keeping row padding out."""
    import numpy as np
    from PIL import Image
    kind, order = codec.split()
    pixels = np.frombuffer(data, dtype="<u2").reshape(h, pitch)[:, :w]
    rgba = np.empty((h, w, 4), dtype=np.uint8)
    shift = 0
    for channel in order:
        bits = 4 if kind == "4444" else (1 if channel == "A" else 5)
        mask = (1 << bits) - 1
        for y in range(0, h, 64):
            sample = (pixels[y:y+64] >> shift) & mask
            rgba[y:y+64, :, "RGBA".index(channel)] = (sample * 255 + mask // 2) // mask
        shift += bits
    return Image.fromarray(rgba)


def _unpack_p4(data, count):
    import numpy as np
    pairs = np.frombuffer(data, dtype=np.uint8)
    indices = np.empty(2 * len(pairs), dtype=np.uint8)
    np.bitwise_and(pairs, 15, out=indices[::2])
    np.right_shift(pairs, 4, out=indices[1::2])
    return indices[:count]


def decode(raw, level=0, info=None, layer=0):
    """Decode one texture and mip to RGBA. Layer indexes the GXT directory."""
    from PIL import Image

    textures = _parse(raw)
    if not isinstance(layer, int) or not 0 <= layer < len(textures):
        raise ValueError("GXT layer")
    texture = textures[layer]
    if not isinstance(level, int) or not 0 <= level < len(texture.levels):
        raise ValueError("GXT mip level")
    codec, layout, unit, levels, palette, _ = texture
    start, w, h, pitch, rows = levels[level]
    data = memoryview(raw)[start:start + _span(pitch, rows, unit)]
    if not unit:
        data = _unpack_p4(data, pitch * rows)
    if layout == 0:
        data = _unswizzle(data, pitch, rows, unit or 1)
    opaque = codec.endswith(" opaque")
    codec = codec.removesuffix(" opaque")
    if palette:
        colors = 256 if unit else 16
        entries = raw[palette:palette+colors*4]
        rgba = Image.frombytes("RGBA", (colors, 1), entries, "raw", codec.split()[1])
        image = Image.frombytes("P", (w, h), data, "raw", "P", pitch)
        image.putpalette(rgba.tobytes(), rawmode="RGBA")
        image = image.convert("RGBA")
    elif codec.startswith(("4444 ", "1555 ")):
        image = _packed16(data, w, h, pitch, codec)
    elif codec in ("LA", "AL"):
        image = Image.frombytes("LA", (w, h), data, "raw", "LA", pitch * unit)
        if codec != "LA":
            image = Image.merge("LA", image.split()[::-1])
        image = image.convert("RGBA")
    elif codec.startswith("BC"):
        # The Pillow BC decoder expects exactly ceil(width/4) blocks per row.
        used = ((w + 3) // 4) * unit
        if used != pitch * unit:
            data = b"".join(data[p:p+used] for p in range(0, len(data), pitch * unit))
        image = Image.frombytes("RGBA", (w, h), data, "bcn", int(codec[2]))
    elif unit == 1:
        image = Image.frombytes("L", (w, h), data, "raw", "L", pitch)
        if codec == "A8":
            mask, image = image, Image.new("RGBA", (w, h), "white")
            image.putalpha(mask)
        else:
            image = image.convert("RGBA")
    else:
        mode = "RGBA" if unit == 4 else "RGB"
        image = Image.frombytes(mode, (w, h), data, "raw", codec, pitch * unit)
        if mode == "RGB":
            image = image.convert("RGBA")
    if opaque:
        image.putalpha(255)
    if info is not None:
        info.update(_metadata(texture))
        if len(textures) > 1:
            info.update(layers=len(textures), layer=layer)
    return image

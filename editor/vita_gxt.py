"""Preview bounded, readable GXT v3 textures without opening any external paths.

Header and bit fields: https://docs.vitasdk.org/group__SceGxtUser.html
Pixel tags and layouts: https://docs.vitasdk.org/gxm_8h.html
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
    0x0C000000: ("RGBA", 4), 0x0C001000: ("BGRA", 4),
    0x0C002000: ("ABGR", 4), 0x0C003000: ("ARGB", 4),
    0x98000000: ("RGB", 3), 0x98001000: ("BGR", 3),
    0x05000000: ("RGB;16", 2), 0x05001000: ("BGR;16", 2),
    0x00005000: ("L8", 1), 0x00007000: ("A8", 1),
}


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


def _levels(start, width, height, count, block, unit, align):
    for _ in range(count):
        pitch = ((width + align - 1) // align * align + block - 1) // block
        rows = (height + block - 1) // block
        yield _Level(start, width, height, pitch, rows)
        start += pitch * rows * unit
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
    if p4 or p8:
        raise UnsupportedGXT("GXT indexed palettes")
    textures = []
    spans = []
    for i in range(count):
        pos = _HEADER.size + i * _TEXTURE.size
        start, length, _, flags, layout, fmt, w, h, mips = _TEXTURE.unpack_from(raw, pos)
        if not base <= start < start + length <= base + size:
            raise ValueError("GXT texture extent")
        if not 1 <= w <= 4096 or not 1 <= h <= 4096 or not 1 <= mips <= max(w, h).bit_length():
            raise ValueError("GXT dimensions or mip count")
        if flags or layout not in _LAYOUTS or fmt not in _FORMATS:
            raise UnsupportedGXT(f"GXT flags {flags:#x}, layout {layout:#x}, format {fmt:#x}")
        if layout == 0 and ((w & (w - 1)) or (h & (h - 1))):
            raise ValueError("GXT swizzled dimensions")
        codec, unit = _FORMATS[fmt]
        block = 4 if codec.startswith("BC") else 1
        # Accept tightly packed data or the Vita linear stride rounded to
        # eight texels, only when it accounts for the complete mip chain.
        for alignment in ((1, 8) if layout == _LINEAR else (1,)):
            levels = tuple(_levels(start, w, h, mips, block, unit, alignment))
            end = levels[-1]
            if end.start + end.pitch * end.rows * unit == start + length:
                break
        else:
            raise ValueError("GXT mip chain size")
        spans.append((start, start + length))
        textures.append(_Texture(codec, layout, unit, levels))
    spans.sort()
    if any(right > left for (_, right), (left, _) in zip(spans, spans[1:])):
        raise ValueError("GXT overlapping textures")
    return textures


def _metadata(texture):
    return dict(levels=len(texture.levels), codec="GXT · " + texture.codec,
                layout=_LAYOUTS[texture.layout])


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


def decode(raw, level=0, info=None, layer=0):
    """Decode one texture and mip to RGBA. Layer indexes the GXT directory."""
    from PIL import Image

    textures = _parse(raw)
    if not isinstance(layer, int) or not 0 <= layer < len(textures):
        raise ValueError("GXT layer")
    texture = textures[layer]
    if not isinstance(level, int) or not 0 <= level < len(texture.levels):
        raise ValueError("GXT mip level")
    codec, layout, unit, levels = texture
    start, w, h, pitch, rows = levels[level]
    data = memoryview(raw)[start:start + pitch * rows * unit]
    if layout == 0:
        data = _unswizzle(data, pitch, rows, unit)
    if codec.startswith("BC"):
        # The Pillow BC decoder expects exactly ceil(width/4) blocks per row.
        used = ((w + 3) // 4) * unit
        if used != pitch * unit:
            data = b"".join(data[p:p+used] for p in range(0, len(data), pitch * unit))
        image = Image.frombytes("RGBA", (w, h), data, "bcn", int(codec[2]))
        if codec.endswith("opaque"):
            image.putalpha(255)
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
    if info is not None:
        info.update(_metadata(texture))
        if len(textures) > 1:
            info.update(layers=len(textures), layer=layer)
    return image

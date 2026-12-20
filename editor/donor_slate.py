"""Direct Slate PNGs and Unicode font pages from 4GO's indexed package."""
from collections import defaultdict
from io import BytesIO
from struct import unpack_from
import unicodedata

from PIL import Image, ImageFont
from donor_gbin import require


def subtable(data, index):
    count = unpack_from(">H", data, 4)[0]
    require(1 <= count <= 512 and len(data) >= 12 + count*16, "TTF directory")
    for pos in range(12, 12 + count*16, 16):
        tag, start, size = unpack_from(">4s4xII", data, pos)
        if tag == index:
            require(start >= 12 + count*16 and start + size <= len(data), "TTF table bounds")
            return memoryview(data)[start:start+size]
    raise ValueError("TTF "+index.decode("ascii"))


def unicode_pairs(cmap):
    version, count = unpack_from(">HH", cmap)
    require(version == 0 and 1 <= count <= 256 and len(cmap) >= 4 + 8*count, "cmap")
    choices = []
    for pos in range(4, 4 + 8*count, 8):
        platform, encoding, offset = unpack_from(">HHI", cmap, pos)
        require(offset+2 <= len(cmap), "cmap offset")
        fmt = unpack_from(">H", cmap, offset)[0]
        if (platform == 0 or platform == 3 and encoding in (1, 10)) and fmt in (4, 12):
            choices.append((fmt, platform, encoding, offset))
    require(choices, "Unicode cmap")
    fmt, _, _, offset = max(choices)
    table = cmap[offset:]
    if fmt == 12:
        size, groups = unpack_from(">I4xI", table, 4)
        require(0 < groups <= 0x110000 and 16 + groups*12 <= size <= len(table), "cmap 12")
        last = -1
        for pos in range(16, 16+groups*12, 12):
            lo, hi, first = unpack_from(">III", table, pos)
            require(last < lo <= hi <= 0x10ffff and first + hi-lo < 65536, "cmap group")
            for char in range(lo, hi+1):
                yield char, first+char-lo
            last = hi
        return
    size, twice = unpack_from(">H2xH", table, 2)
    require(twice and not twice%2 and 16 + 4*twice <= size <= len(table), "cmap 4")
    last = -1
    for i in range(0, twice, 2):
        hi = unpack_from(">H", table, 14+i)[0]
        lo = unpack_from(">H", table, 16+twice+i)[0]
        delta = unpack_from(">h", table, 16+2*twice+i)[0]
        start = 16+3*twice+i
        relative = unpack_from(">H", table, start)[0]
        require(last < lo <= hi and not relative%2, "cmap segment")
        if relative:
            require(start+relative >= 16+4*twice and start+relative+2*(hi-lo+1) <= size, "cmap glyph array")
        for char in range(lo, hi+1):
            glyph = char
            if relative:
                glyph = unpack_from(">H", table, start+relative+2*(char-lo))[0]
                if not glyph:
                    continue
            yield char, (glyph+delta) & 65535
        last = hi


def code_ranges(codes):
    first = last = codes[0]
    for code in codes[1:]:
        if code != last+1:
            yield f"U+{first:04X}" if first == last else f"U+{first:04X}…U+{last:04X}"
            first = code
        last = code
    yield f"U+{first:04X}" if first == last else f"U+{first:04X}…U+{last:04X}"


def glyph_offsets(data, limit):
    mode = unpack_from(">h",subtable(data,b"head"),50)[0]
    directory = subtable(data,b"loca")
    require(mode in (0,1) and len(directory) >= (limit+1)*(4 if mode else 2), "TTF loca size")
    offsets = unpack_from(">"+str(limit+1)+("I" if mode else "H"),directory)
    if not mode:
        offsets = [i*2 for i in offsets]
    gl = subtable(data,b"glyf")
    require(offsets[-1] <= len(gl) and all(a<=b for a,b in zip(offsets,offsets[1:])), "TTF loca")
    count = unpack_from(">H", data, 4)[0]
    base = next(unpack_from(">I",data,pos+8)[0] for pos in range(12,12+16*count,16) if data[pos:pos+4]==b"glyf")
    return [base+offset for offset in offsets]


class Face:
    def __init__(self, raw):
        require(64 <= len(raw) <= 16 << 20 and raw[:4] == b"\0\1\0\0", "TrueType")
        limit = unpack_from(">H", subtable(raw, b"maxp"), 4)[0]
        chars = defaultdict(list)
        for code, glyph in unicode_pairs(subtable(raw, b"cmap")):
            require(glyph < limit, "TTF glyph ID")
            if glyph and not 0xd800 <= code <= 0xdfff:
                chars[glyph].append(code)
        # One cell per mapped glyph. LastResort uses a shared symbol for each
        # Unicode range. Every code that maps to it stays searchable in fields.
        require(0 < len(chars) <= 50000, "TTF mapped glyphs")
        self.offsets = glyph_offsets(raw,limit)
        self.symbols = list(chars.items())
        self.pages = (len(chars)+63)//64
        self.font = ImageFont.truetype(BytesIO(raw), 36, layout_engine=ImageFont.Layout.BASIC)
        self.label = " ".join(self.font.getname())

    def rows(self):
        for i, (glyph, codes) in enumerate(self.symbols):
            first = chr(codes[0])
            desc = unicodedata.name(first, "")
            symbol = first if first.isprintable() else ""
            label = f"U+{codes[0]:04X}   {symbol}   {desc}".rstrip()
            page, cell = divmod(i, 64)
            fields = f"{self.label}\nID {glyph}   ·   {page+1}/{self.pages}   ·   [{cell//8+1}, {cell%8+1}]\n"
            fields += " ".join(code_ranges(codes))
            yield dict(key=str(glyph), kind="TTF", offset=self.offsets[glyph], text=label, fields=fields, page=page)

    def image(self, page, info):
        require(0 <= page < self.pages, "TTF page")
        sheet = Image.new("RGBA", (448, 448), (0,0,0,0))
        for i, (_, codes) in enumerate(self.symbols[page*64:page*64+64]):
            char = chr(codes[0])
            left, top, right, bottom = self.font.getbbox(char)
            w, h = right-left, bottom-top
            if not w or not h:
                continue
            require(0 < w*h <= 1 << 20, "TTF glyph size")
            mask = self.font.getmask(char,mode="L")
            layer = Image.frombytes("L",mask.size,bytes(mask))
            layer.thumbnail((52,52), Image.Resampling.LANCZOS)
            x, y = 56*(i%8)+(56-layer.width)//2, 56*(i//8)+(56-layer.height)//2
            sheet.paste((100,104,144,255),(x,y,x+layer.width,y+layer.height),layer)
        if info is not None:
            info.update(levels=1,layers=self.pages,layer=page,codec="TTF "+self.label)
        return sheet


def checked(source,archive,name,index):
    from donor_ue_core import path_for
    from four_go import ARCHIVE
    path = path_for(source,index)
    require(source.game == 13 and archive == ARCHIVE and name == f"{path}#{index}" and
            path.lower().endswith((".png",".ttf")), "4GO Slate asset")
    return path


def face(source,archive,name,index):
    path = checked(source,archive,name,index)
    cached = getattr(source,"_slate_face",None)
    if not cached or cached[0] != path:
        cached = source._slate_face = path,Face(source.read(path))
    return cached[1]


def image(source,archive,name,index,level,info,layer=0):
    require(level == 0, "Slate image level")
    if name.partition("#")[0].lower().endswith(".ttf"):
        return face(source,archive,name,index).image(layer,info)
    require(layer == 0, "Slate image layer")
    path = checked(source,archive,name,index)
    with Image.open(BytesIO(source.read(path)),formats=["PNG"]) as img:
        require(img.width*img.height <= 67108864, "Slate PNG size")
        if info is not None:
            info.update(levels=1,layers=1,layer=0,codec="PNG")
        return img.convert("RGBA")

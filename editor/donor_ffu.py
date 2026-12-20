"""Read FFU code ranges and draw the original packed glyphs in 8 × 8 pages."""
import struct
from donor_gbin import require


GAMES = (1, 2, 3, 4, 5, 12, 14, 15, 16, 17, 21)


def supported(game, name):
    return game in GAMES and name.partition("#")[0].lower().endswith(".ffu")


class Font:
    def __init__(self, raw):
        require(32 <= len(raw) <= 96 << 20 and raw[:2] in (b"UF", b"FU"), "FFU")
        order = ">" if raw[:2] == b"FU" else "<"
        (ranges, n, fmt, width, height, endian, mode, _, _, palette,
         end, start, table, pixels) = struct.unpack_from(order+"HI8B4I", raw, 2)
        require(endian == (2 if order == ">" else 1) and fmt in (1, 3) and mode in (0, 1)
                and palette in (0, 1) and width and height, "FFU header")
        require(0 < ranges <= n <= 50000 and start == 32 + 1032*palette
                and table == start + 12*ranges and pixels == table + 8*n
                and pixels <= end <= len(raw), "FFU directory")
        self.raw = raw
        self.width, self.height = width, height
        self.bits = 1 if fmt == 1 else 4
        self.pages = (n+63)//64
        self.encoding = "utf-8" if mode else "cp932"
        self.palette = None
        if palette:
            require(self.bits == 4 and raw[32:36] == b"\x03\x10\x01\0", "FFU palette")
            self.palette = raw[40:104]
        self.codes = []
        last = 0
        for lo,hi,index in struct.iter_unpack(order+"III", raw[start:table]):
            require(last <= lo < hi and index == len(self.codes) and hi-lo <= n-index, "FFU range")
            self.codes.extend(range(lo,hi))
            last = hi
        require(len(self.codes) == n, "FFU count")
        self.records = []
        cursor = pixels
        for w,h,size,offset in struct.iter_unpack(order+"BBHI",raw[table:pixels]):
            stride = (w+7)//8*self.bits
            # A few exports include a trailing 16-bit value. It belongs to
            # the record, outside the byte range containing scan lines.
            require(0 < w <= width and 0 < h <= height and pixels+offset == cursor
                    and size - h*stride in (0,2) and cursor+size <= end, "FFU glyph")
            self.records.append((w,h,stride,cursor,size))
            cursor += size
        require(cursor == end, "FFU pixels")

    def character(self, key):
        code = self.codes[key]
        # The PS3 message font also has standalone CP932 lead-byte slots.
        # Keep their original numeric codes. No Unicode value is inferred.
        if self.encoding == "cp932" and 0xe0 <= code <= 0xfc:
            return None
        text = code.to_bytes(max(1, (code.bit_length()+7)//8), "big").decode(self.encoding)
        require(len(text) == 1, "FFU character")
        return text

    def rows(self):
        for i,(w,h,stride,offset,size) in enumerate(self.records):
            char = self.character(i)
            page, cell = divmod(i,64)
            row, column = divmod(cell,8)
            text = f"{char}   U+{ord(char):04X}" if char is not None else f"0x{self.codes[i]:X}"
            fields = (f"{text}   ·   {self.encoding.upper()} 0x{self.codes[i]:X}\n"
                      f"▦   {page+1}/{self.pages}   ·   X {column+1}   Y {row+1}\n"
                      f"{w} × {h}   ·   {self.bits} bpp   ·   0x{offset:X}   ·   {size} B")
            if size > stride*h:
                fields += "\n+2 B   " + self.raw[offset+size-2:offset+size].hex()
            yield dict(key=str(i),kind="FFU",text=text,offset=offset,fields=fields,
                       page=page,column=column,row=row)

    def image(self, page, info):
        from PIL import Image
        require(0 <= page < self.pages, "FFU page")
        dx,dy = self.width+2, self.height+2
        sheet = Image.new("P",(dx*8,dy*8))
        for cell,(w,h,stride,pos,_) in enumerate(self.records[page*64:(page+1)*64]):
            glyph = Image.frombytes("P",(w,h), self.raw[pos:pos+stride*h],
                                    "raw",f"P;{self.bits}",stride,1)
            row,col = divmod(cell,8)
            sheet.paste(glyph,(col*dx+(dx-w)//2,row*dy+(dy-h)//2))
        # Fonts with no colour table store a coverage mask.
        if self.palette is None:
            palette = bytes(c for v in range(1 << self.bits)
                            for c in (255,255,255,v*255//((1<<self.bits)-1)))
        else:
            palette = self.palette
        sheet.putpalette(palette,"RGBA")
        info.update(levels=1,layers=self.pages,faces=1,codec=f"FFU {self.bits} bpp",
                    glyphCount=len(self.codes),cellWidth=dx,cellHeight=dy)
        return sheet.convert("RGBA")


def font(source,archive,name,index):
    from pathlib import Path
    game = source.game
    require(supported(game,name), "FFU source")
    if game in (12,21):
        i,j,_ = source.resolve(archive,name,index,("ffu",))
        file = source.path(archive)
        def read():
            return source.read(i,j,"ffu")
    else:
        from donor_model import ism_source
        if game <= 5:
            entry = source.choose(name,archive)
            require(entry.index == index, "FFU ID")
            file = Path(source.root)/entry.archive
        else:
            file, = (p for p in source.archives.values() if p.name == archive)
        def read():
            return ism_source(source,archive,name,index)[0]
    # The inspector keeps one source open while switching pages. Retain at
    # most one validated font, invalidating it if the archive changes.
    stat = file.stat()
    key = archive,name,index,stat.st_size,stat.st_mtime_ns
    cached = getattr(source,"_ffu",None)
    if cached is None or cached[0] != key:
        source._ffu = None
        cached = source._ffu = key,Font(read())
    return cached[1]


def image(source,archive,name,index,level,info,layer=0):
    require(level == 0, "FFU level")
    return font(source,archive,name,index).image(layer,info)

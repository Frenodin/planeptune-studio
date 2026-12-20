"""U and MegaTagmension touch hitboxes, character maps and linked shop entries."""
import math
import re
from struct import unpack_from

from action_u import words
from donor_gbin import require
from donor_structured import fields, record


_FONTS = {8:"font/main_font.cat", 9:"bootstrap/main_font.cat"}
_HIT = {8:"steam/TouchUiRectData.cat", 9:"touch/TouchUiRectData.cat"}
_SHOP = {"WEAPON", "ITEM", "ACC", "UPD_PROG", "UPD_BASE", "UPD_FUSION"}


def _glyph_slot(index):
    require(0 <= index < 3744, "Glyph index")
    # Page 0 contains 160 single-byte glyphs. The rest starts on a new page.
    return divmod(index if index < 160 else index+96, 256)


def image(source, archive, name, index, level=0, info=None, layer=0):
    from donor_legacy_model import _identity, _records
    from donor_legacy_tmd import _Atlas
    key, marker, selector = name.rpartition("@glyph/")
    require(archive == _FONTS.get(source.game) and key in (archive+"/9#0", archive+"/9#3")
            and marker and re.fullmatch(r"[0-9]{1,4}\.dds", selector) and level == layer == 0,
            "Font source")
    _identity(source, archive, key, index)
    _, _, n, pos = _records(source)[index]
    number = int(selector[:-4])
    icon = key.endswith("#3")
    if icon:
        require(number < 29, "Button icon")
        page, tile = number, 0
    else:
        page, tile = _glyph_slot(number)
    current = getattr(source, "_action_font_page", None)
    if current is None or current[:2] != (key, page):
        bank = _Atlas(source.path(archive), pos, n, key)
        page_image = bank.read(page)
        source._action_font_page = key, page, page_image
    else:
        page_image = current[2]
    if info is not None:
        info.update(levels=1, codec="CAT · Button" if icon else f"CAT · Glyph {number} · #{page}")
    if icon:
        return page_image.copy()
    side = page_image.width//16
    require(page_image.width == page_image.height == side*16 and side in (64,128), "Glyph dimensions")
    x, y = tile % 16 * side, tile // 16 * side
    return page_image.crop((x, y, x+side, y+side))


def _companion(source, archive, target):
    from donor_legacy_data import indexed
    key = f"{archive}/9#{target}"
    i, = (i for i,k,a,*_ in source._structured_catalog if k == key and a == archive)
    return indexed(source, archive, key, i)


def _mapping(data):
    all_text = data.decode("cp932")
    grid = all_text.split("\r\n")
    require(len(grid) == 234 and all(len(row) == 16 for row in grid), "Character map")
    offset = 0
    for row in grid:
        for glyph in row:
            yield offset, glyph
            offset += len(glyph.encode("cp932"))
        offset += 2
    require(offset-2 == len(data), "Glyph table length")


def _pages(raw, base, slot, name):
    from donor_legacy_image import _header
    header, count, size = words(raw, 0, 3)
    require(count == (15 if slot == 0 else 29) and header == 12+4*count and size == len(raw),
            "Bitmap font bank")
    starts = words(raw, 12, count)+(size-header,)
    for i, (start, end) in enumerate(zip(starts, starts[1:])):
        p = header+start
        require(0 <= start < end <= size-header, "Font page range")
        data, w, h, codec, levels, faces, depth = _header(raw[p:p+148])
        desc = dict(layer=i, codec=codec, levels=levels, width=w, height=h, pixels=base+p+data, length=end-start)
        if slot == 0:
            desc.update(first=0 if not i else 256*i-96, count=160 if not i else 256)
        kind = "CAT_GLYPH" if slot else "FONT_PAGE"
        yield record(i, kind, base+p, f"#{i}   ·   {w} × {h}   ·   {codec}", fields(desc), name)


def _font(raw, base, slot, archive, name, source):
    if slot in (0, 3):
        yield from _pages(raw, base, slot, name)
        return
    charset, data_pos = (raw, base) if slot == 2 else _companion(source, archive, 2)
    widths, width_pos = (raw, base) if slot == 1 else _companion(source, archive, 1)
    require(len(widths) == 165, "Character advance widths")
    size = 128 if source.game == 8 else 64
    target = archive+"/9#0"
    if slot == 1:
        yield record("H", "FONT_WIDTH", base, f"160   ·   {size} px", fields(dict(header=list(widths[:5]))))
    for j, (address, glyph) in enumerate(_mapping(charset)):
        if slot == 1 and j >= 160:
            break
        page, tile = _glyph_slot(j)
        x, y = tile % 16 * size, tile // 16 * size
        desc = dict(glyph=glyph, code=f"U+{ord(glyph):04X}", page=page, cell=tile, rectangle=(x,y,size,size),
                    mapOffset=data_pos+address)
        if j < 160:
            desc.update(width=widths[5+j], widthOffset=width_pos+5+j)
        offset = data_pos+address if slot == 2 else width_pos+5+j
        yield record(j, "CAT_GLYPH", offset, f"{glyph}   ·   {desc['code']}   ·   #{page} ({x}, {y})",
                     fields(desc), target)


def _touch(raw, base):
    n = words(raw, 0)[0]
    pos = 4+24*n
    require(0 < n <= 20000 and pos < len(raw), "Touch zones")
    for j in range(n):
        p = 4+24*j
        start, x, y, w, h, flags = unpack_from("<I4fI", raw, p)
        require(start == pos and all(math.isfinite(v) for v in (x,y,w,h)), "Touch rectangle")
        end = raw.index(0, pos)
        title = raw[pos:end].decode("cp932")
        desc = dict(name=title, x=x, y=y, width=w, height=h, flags=flags, string=base+pos)
        yield record(j, "TOUCH_RECT", base+p, f"{title}   ·   ({x:g}, {y:g})   {w:g} × {h:g}", fields(desc))
        pos = end+1
    require(pos == len(raw), "Touch names")


def _shop(raw, base, role, source, archive):
    from donor_action_data import _labels, _identifiers
    lookup = _labels(source)
    n = words(raw, 0)[0]
    fusion = role == "UPD_FUSION"
    width = 48 if fusion else 12
    require(0 < n <= 4000 and 4+(n+1)*width == len(raw) and not any(raw[-width:]), "Shop table")
    for i in range(n):
        p = 4+i*width
        if fusion:
            item, cost, *args = words(raw, p, 12)
            desc = dict(id=f"{item:08X}", price=cost)
            recipe = []
            for material, qty in zip(args[:5], args[5:]):
                if not material and not qty:
                    continue
                recipe.append(dict(material=f"{material:08X}", quantity=qty,
                                   names=_identifiers([material], lookup)))
            desc["recipe"] = recipe
        else:
            buy, sell, item = unpack_from("<iiI", raw, p)
            desc = dict(id=f"{item:08X}", buy=buy, sell=sell)
        names = _identifiers([item], lookup)
        desc["names"] = names
        title = names[0] if names else f"{item:08X}"
        link = archive+"/9#3" if fusion else None
        yield record(i, role, base+p, title, fields(desc), link)


def data_rows(raw, base, role, name, source):
    archive, slot = name.split(".cat/", 1)
    archive += ".cat"
    if archive == _HIT[source.game]:
        return _touch(raw, base)
    if archive == _FONTS[source.game]:
        return _font(raw, base, int(slot.split("#")[1]), archive, name, source)
    if role in _SHOP:
        return _shop(raw, base, role, source, archive)
    raise ValueError("CAT UI")

"""Read the flat, version-3 CFB texture caches in selected PAC and CPK files."""
from io import BytesIO
from struct import unpack_from

from PIL import Image

from donor_gbin import require
from donor_structured import fields, record


_FREE, _END, _FAT = 0xffffffff, 0xfffffffe, 0xfffffffd


def _chain(head, table, used, limit, length=None):
    result = []
    while head != _END:
        require(head < min(len(table), limit) and head not in used and
                (length is None or len(result) < length), "CFB sector chain")
        used.add(head)
        result.append(head)
        head = table[head]
    require(length is None or len(result) == length, "CFB chain length")
    return result


class _Compound:
    def __init__(self, raw):
        require(1536 <= len(raw) <= 4 << 20 and not len(raw)%512 and
                raw[:8] == bytes.fromhex("d0cf11e0a1b11ae1") and
                unpack_from("<4H", raw, 26) == (3, 0xfffe, 9, 6), "CFB v3 header")
        self.raw = raw
        self.count = len(raw)//512-1
        n_dir, n_fat, first, _, cutoff, mini, n_mini, difat, n_difat = unpack_from("<9I", raw, 40)
        require(not n_dir and 0 < n_fat <= 109 and n_fat*128 >= self.count and cutoff == 4096
                and n_mini <= self.count and (difat, n_difat) == (_END, 0), "CFB header counts")
        ids = unpack_from("<109I", raw, 76)
        self.used = set(ids[:n_fat])
        require(len(self.used) == n_fat and max(self.used) < self.count and
                all(i == _FREE for i in ids[n_fat:]), "CFB allocation table")
        self.fat = unpack_from(f"<{n_fat*128}I", self._join(ids[:n_fat]))
        require(all(self.fat[i] == _FAT for i in self.used), "CFB FAT tags")
        directory = self._normal(first)
        require(0 < len(directory) <= 64, "CFB directory length")
        self.entries = self._directory(directory)
        sectors = self._normal(mini, n_mini)
        self.mini_fat = unpack_from(f"<{n_mini*128}I", self._join(sectors))
        self.mini_used = set()
        _, _, start, size = self.entries.pop(0)
        require(not size%64 and size <= len(raw), "CFB root stream")
        self.mini = self._normal(start, (size+511)//512)
        self.mini_count = size//64

    def _normal(self, first, length=None):
        return _chain(first, self.fat, self.used, self.count, length)

    def _join(self, sectors):
        return b"".join(self.raw[(i+1)*512:(i+2)*512] for i in sectors)

    def _directory(self, sectors):
        entries, edges = {}, {}
        for i, sector in enumerate(sectors):
            for j in range(4):
                number = 4*i+j
                pos = (sector+1)*512+128*j
                length, kind = unpack_from("<HB", self.raw, pos+64)
                if not kind:
                    continue
                require(kind == (5 if not number else 2) and 4 <= length <= 64 and not length%2 and
                        self.raw[pos+length-2:pos+length] == b"\0\0", "CFB directory entry")
                name = self.raw[pos:pos+length-2].decode("utf-16le")
                require(name.isprintable() and "/" not in name and "\\" not in name, "CFB stream name")
                left, right, child = unpack_from("<3I", self.raw, pos+68)
                if not number:
                    require(name == "Root Entry" and left == right == _FREE, "CFB root")
                    edges[number] = [child]
                else:
                    require(child == _FREE, "CFB stream child")
                    edges[number] = [left, right]
                entries[number] = (name, pos, *unpack_from("<IQ", self.raw, pos+116))
        pending, seen, names = [0], set(), set()
        while pending:
            i = pending.pop()
            require(i in entries and i not in seen, "CFB directory tree")
            name = entries[i][0].casefold()
            require(name not in names, "CFB duplicate stream")
            names.add(name)
            seen.add(i)
            pending.extend(n for n in edges[i] if n != _FREE)
        require(len(seen) == len(entries), "CFB unreachable stream")
        return entries

    def streams(self):
        for number, (name, directory, first, size) in self.entries.items():
            require(0 < size <= len(self.raw), "CFB stream size")
            if size < 4096:
                chain = _chain(first, self.mini_fat, self.mini_used, self.mini_count, (size+63)//64)
                offsets = [(self.mini[i//8]+1)*512+64*(i%8) for i in chain]
                block = 64
            else:
                offsets = [(i+1)*512 for i in self._normal(first, (size+511)//512)]
                block = 512
            data = b"".join(self.raw[p:p+block] for p in offsets)[:size]
            meta = dict(stream=name, entry=number, directoryOffset=directory, bytes=size,
                        firstSector=first, sectorSize=block, sectors=len(offsets))
            yield meta, data, offsets


def _catalog(raw, meta, offsets):
    require(len(raw) >= 16, "Thumbs catalog")
    header, version, count, a, b = unpack_from("<HHIII", raw)
    require(header == 16 and version == 7 and 0 < count <= 255, "Thumbs catalog header")
    meta.update(version=version, count=count, word8=a, word12=b)
    yield record("C", "THUMB_CATALOG", offsets[0], "Catalog", fields(meta))
    pos = header
    for _ in range(count):
        require(pos+16 <= len(raw), "Thumbs catalog entry")
        length, key, time = unpack_from("<IIQ", raw, pos)
        end = pos+length
        require(length >= 20 and not length%2 and end <= len(raw) and raw[end-2:end] == b"\0\0",
                "Thumbs catalog name")
        text = raw[pos+16:end].decode("utf-16le").rstrip("\0")
        require(text and text.isprintable(), "Thumbs catalog text")
        at, delta = divmod(pos, meta["sectorSize"])
        yield record(key, "THUMB_NAME", offsets[at]+delta, text, fields(dict(id=key, time=time, name=text)))
        pos = end
    require(pos == len(raw), "Thumbs catalog end")


def _picture(data, codec, load):
    try:
        with Image.open(BytesIO(data), formats=[codec]) as img:
            require(0 < img.width <= 1024 and 0 < img.height <= 1024 and
                    getattr(img, "n_frames", 1) == 1, "Thumbs dimensions")
            if load:
                img.load()
                return img.convert("RGBA")
            size = img.size
            img.verify()
            return size
    except (OSError, SyntaxError, Image.DecompressionBombError) as exc:
        raise ValueError("Thumbs picture") from exc


class Thumbnails:
    def __init__(self, raw):
        doc = _Compound(raw)
        self.catalog = []
        self.layers = []
        for meta, stream, offsets in doc.streams():
            if meta["stream"] == "Catalog":
                self.catalog.extend(_catalog(stream, meta, offsets))
                continue
            require(len(stream) >= 12, "Thumbs stream")
            header, kind, size = unpack_from("<III", stream)
            require((header, kind) in ((12, 1), (24, 3)) and header+size == len(stream), "Thumbs payload")
            payload = stream[header:]
            codec = "JPEG" if kind == 1 else "PNG"
            if kind == 3:
                meta.update(word12=unpack_from("<I", stream, 12)[0], bytes16=stream[16:24].hex())
            require((kind == 1 and payload.endswith(b"\xff\xd9")) or
                    (kind == 3 and payload.endswith(b"IEND\xaeB\x60\x82")), "Thumbs image end")
            width, height = _picture(payload, codec, False)
            meta.update(layer=len(self.layers), codec=codec, width=width, height=height,
                        headerBytes=header, imageBytes=size, streamOffset=offsets[0])
            self.layers.append((meta, payload))
        require(self.layers, "No Thumbs.db layers")
        self.summary = dict(version=3, bytes=len(raw), sectorBytes=512, miniSectorBytes=64,
                            streams=len(doc.entries), layers=len(self.layers))

    def rows(self):
        yield record("H", "CFB", 0, f"Thumbs.db   ·   {len(self.layers)}", fields(self.summary))
        yield from self.catalog
        for meta, _ in self.layers:
            text = f"{meta['stream']}   ·   {meta['codec']}   ·   {meta['width']} × {meta['height']}"
            yield record(meta["layer"], "THUMB", meta["streamOffset"]+meta["headerBytes"], text, fields(meta))

    def image(self, layer, info):
        require(0 <= layer < len(self.layers), "Thumbs.db layer")
        meta, payload = self.layers[layer]
        img = _picture(payload, meta["codec"], True)
        if info is not None:
            info.update(levels=1, layers=len(self.layers), layer=layer, codec=meta["codec"])
        return img

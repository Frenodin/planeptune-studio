"""Read the indexed record from a Tamsoft CAT, Noire PCK or loose file."""
import zlib

from donor_gbin import require


def _catalog(source):
    if not hasattr(source, "_structured_catalog"):
        source._structured_catalog = list(source.index())
        by_path = {}
        for i, name, archive, *_ in source._structured_catalog:
            by_path.setdefault(archive.lower(), []).append(name)
        source._structured_paths = by_path
        if not hasattr(source,"_legacy_records") and source.game in (8,9,10):
            source._legacy_records={i:(a,k,n,p) for i,k,a,n,p,_ in source._structured_catalog}
            require(len(source._legacy_records)==len(source._structured_catalog),"Duplicate record")
    return source._structured_catalog


def indexed(source, archive, name, index):
    items = _catalog(source)
    require(0 <= index < len(items), "Record number")
    actual, title, group, size, pos, _ = items[index]
    require((actual, title, group) == (index, name, archive), "Record identity")
    path = source.path(archive)
    length = path.stat().st_size
    require(0 < size <= 64 << 20, "Selected size")
    with path.open("rb") as stream:
        if str(pos).startswith("ZLIB+"):
            from struct import unpack
            magic, raw, packed = unpack("<4sII",stream.read(12))
            start = int(pos[5:])
            require(magic == b"ZLIB" and 0 <= start < start+size <= raw <= 128 << 20
                    and packed == length-12 and packed <= 128 << 20, "ZLIB extent")
            decoder = zlib.decompressobj()
            data = decoder.decompress(stream.read(packed), raw+1)
            require(decoder.eof and len(data) == raw and not decoder.unused_data, "ZLIB size")
            return data[start:start+size], start
        start = int(pos)
        require(0 <= start < start+size <= length, "Record extent")
        stream.seek(start)
        data = stream.read(size)
        require(len(data) == size, "Record size")
        return data, start


def legacy_rows(source, archive, name, index):
    from donor_legacy_media_data import KINDS, data_rows
    if name.partition("#")[0].lower().endswith(KINDS):
        return data_rows(source,archive,name,index)
    raw, start = indexed(source, archive, name, index)
    if source.game == 11:
        from donor_noire_data import noire_rows
        return noire_rows(raw, start, name, source)
    if source.game == 10:
        from donor_ninja_data import ninja_rows
        return ninja_rows(raw, start, name, source)
    from donor_action_data import action_rows
    return action_rows(raw, start, name, source)

"""Indexed KEY vectors and byte ranges of the fixed VIIR system resources."""
import struct

from donor_gbin import require
from donor_structured import fields, record
from editor_text import tr


# These are compiled game resources. Only the known GDAT 051 entries
# have the layouts below. Do not select external files by extension.
TABLE_IDS = (0xe2493aa0, 0xe2493aa8)
BLOB_ID = 0x11ce7bb0


def layout(archive_id, kind, address, fmt):
    if archive_id == 51:
        if kind == "key" and fmt == 0x121783d5 and address in TABLE_IDS:
            return "KEY"
        if kind == "olf" and fmt == 0x42ee97bd and address == BLOB_ID:
            return "OLF"


def vectors(raw):
    require(len(raw) >= 16, "KEY header")
    version, tracks, extent, count = struct.unpack_from("<4I", raw)
    require((version, tracks) == (0, 1) and 0 < count <= extent <= 65536
            and len(raw) == 16 + 32*count, "KEY count")
    rows = list(struct.iter_unpack("<I6iI", raw[16:]))
    last = -1
    for index,*_,tail in rows:
        require(last < index < extent and (tail >> 16) == 0xcdcd, "KEY row")
        last = index
    return extent, rows


def data_rows(raw, kind):
    if kind == "KEY":
        extent, rows = vectors(raw)
        yield record("KEY","KEY_HEADER",0,f"KEY   ·   {len(rows)} / {extent}",fields(dict(
            version=0, tracks=1, extent=extent, count=len(rows), stride=32)))
        for k, (index,*values,tail) in enumerate(rows):
            yield record(index,"KEY_SAMPLE",16+k*32,
                         f"#{index}   ·   "+", ".join(map(str,values)),
                         fields(dict(index=index,values=values,trailer=f"0x{tail:08X}")))
        return
    require(kind == "OLF" and len(raw) == 4800, "OLF size")
    # 16 bytes is the display width, not an assertion about the format.
    yield record("OLF","OLF_HEADER",0,f"OLF   ·   {len(raw)} B",
                 tr("Показаны исходные байты после распаковки BILZ. Длина строки для просмотра — 16 байт.",
                    "Original bytes after BILZ decompression. Each display row contains 16 bytes."))
    for offset in range(0,len(raw),16):
        block = raw[offset:offset+16]
        yield record(offset,"OLF_BYTES",offset,f"0x{offset:04X}   ·   "+block.hex(" ").upper(),
                     "\n".join(f"0x{offset+k:04X}   0x{b:02X}   {b}" for k,b in enumerate(block)))


def describe(source, archive, name, index, member=None):
    """Use authored sample indices. There is no frame rate in this record."""
    import numpy as np
    from donor_sample_channels import floats

    require(source.game == 21 and member in (None,"KEY"), "KEY selection")
    i,j,k = source.resolve(archive,name,index,("key",))
    address,fmt = source.table(i)[1][j][-2:]
    require(k is None and layout(i,"key",address,fmt) == "KEY", "KEY source")
    extent, rows = vectors(source.read(i,j,"key"))
    channels=[]
    for channel in range(6):
        keys = np.asarray([(r[0],r[1+channel]) for r in rows],dtype="<f4")
        values = keys[:,1]
        channels.append(dict(track=channel,name=f"KEY [{channel+1}]",axis=12,
            components=1,keyStride=2,offset=20+channel*4,storage="s32 LE   ·   +32 B",
            values=floats(values),keys=floats(keys),variation=float(np.ptp(values))))
    return dict(members=["KEY"],member="KEY",tracks=1,step=0,seconds=0,
                frames=len(rows),sampleIndices=[r[0] for r in rows],channels=channels)

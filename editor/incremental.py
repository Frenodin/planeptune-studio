"""Streaming deterministic ZIP_STORED for Studio exports, identical to pack75."""
import os
import struct
import tempfile
import zlib
from pathlib import Path


def segments(entries):
    # The manager accepts ordinary ZIP32 entries without extra fields or descriptors.
    central=bytearray()
    position=0
    if not 0<len(entries)<65535:raise ValueError("ZIP32 entry count")
    for path,data in entries:
        name=path.encode("utf8")
        flags=0 if name.isascii() else 0x800
        size=len(data)
        if not name or len(name)>65535 or b"\0" in name or position+size>=2**31:
            raise ValueError("ZIP32 path or size")
        crc=zlib.crc32(data)
        fields=(20,flags,0,0,33,crc,size,size,len(name),0)
        head=struct.pack("<I5H3I2H",0x04034b50,*fields)+name
        central.extend(struct.pack("<I6H3I5H2I",0x02014b50,20,*fields,0,0,0,32,position))
        central.extend(name)
        yield head
        yield data
        position+=len(head)+size
    if position+len(central)>=2**31:raise ValueError("ZIP32 size")
    yield central
    yield struct.pack("<I4H2IH",0x06054b50,0,0,len(entries),len(entries),len(central),position,0)


def identical(path,parts):
    if not path.is_file() or path.is_symlink() or path.stat().st_size!=sum(map(len,parts)):return False
    with path.open("rb") as stream:
        for part in parts:
            view=memoryview(part)
            for i in range(0,len(view),1024**2):
                block=view[i:i+1024**2]
                if stream.read(len(block))!=block:return False
        return not stream.read(1)


def publish(path,parts):
    # Verify bytes, including ZIP directory, even when timestamps have not changed.
    parts=list(parts)
    if identical(path,parts):return False
    path.parent.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory(dir=path.parent) as tmp:
        pending=Path(tmp)/path.name
        with pending.open("xb") as stream:
            for part in parts:stream.write(part)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(pending,path)
    return True

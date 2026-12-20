"""Small, disposable directory cache for the known packed SvS Switch v0 release.

Only the original, fully verified block offsets and file names are cached.
The selected content still comes directly from the user's file. Stricter
identity checks are intentional. A different layout always takes the normal
scanner, even if a stale cache happens to exist on the machine.
"""
from hashlib import sha256
import json
import os
from pathlib import Path
import struct
import tempfile
import zlib

ROWS=163497
ENTRY=struct.Struct("<QQII")
LENGTH=8+ROWS*ENTRY.size+241925
DIRECTORY_SHA256="67e868253124a9f26b06ec055d88af5b4aa0e200644f707df5fde46f318c9888"
MAGIC=b"SVSINDEX\x01"
MAX_FILE=2 << 20


def location():
    from stand import USER_DATA, PORTABLE
    if not (PORTABLE or os.environ.get("SVS_STUDIO_INSTALL_DATA")):
        return None
    return USER_DATA/"Cache"/"Import"/"svs-switch-v0.idx"


def identity(path,position):
    # Read a few spans of the compressed data. Do not retain any file bytes.
    st=path.stat()
    if not 0<=position<=st.st_size-65536:
        raise ValueError("Stream")
    tag=sha256(str(path.resolve()).encode("utf-8"))
    tag.update(f"{st.st_dev} {st.st_ino} {st.st_size} {st.st_mtime_ns} {position}".encode("ascii"))
    with path.open("rb") as f:
        for i in range(5):
            f.seek(position+(st.st_size-position-65536)*i//4)
            chunk=f.read(65536)
            if len(chunk)!=65536:
                raise ValueError("Stream length")
            tag.update(chunk)
    return MAGIC+tag.digest()


def unpack(blob):
    decoder=zlib.decompressobj()
    raw=decoder.decompress(blob,LENGTH+1)
    if (len(raw)!=LENGTH or not decoder.eof or decoder.unused_data or
            decoder.unconsumed_tail or sha256(raw).hexdigest()!=DIRECTORY_SHA256):
        raise ValueError("Index data")
    end=8+ROWS*ENTRY.size
    blocks=list(ENTRY.iter_unpack(memoryview(raw)[8:end]))
    files={k:tuple(v) for k,v in json.loads(raw[end:])}
    limit,=struct.unpack_from("<Q",raw)
    return blocks,[x[0] for x in blocks]+[limit],files


def load(source):
    try:
        index=location()
        if index is None or not index.is_file() or index.stat().st_size>MAX_FILE:
            return False
        header=identity(source.path,source.pos)
        with index.open("rb") as f:
            if f.read(len(header))!=header:
                return False
            body=f.read(MAX_FILE+1)
        source.blocks,source.keys,source.files=unpack(body)
        return True
    except (OSError,ValueError,zlib.error):
        return False


def save(source):
    temporary=None
    try:
        index=location()
        if index is None or len(source.blocks)!=ROWS:
            return
        raw=bytearray(struct.pack("<Q",source.keys[-1]))
        for row in source.blocks:
            raw.extend(ENTRY.pack(*row))
        raw.extend(json.dumps(list(source.files.items()),ensure_ascii=False,separators=(",",":")).encode("utf-8"))
        if len(raw)!=LENGTH or sha256(raw).hexdigest()!=DIRECTORY_SHA256:
            return
        header=identity(source.path,source.pos)
        index.parent.mkdir(parents=True,exist_ok=True)
        with tempfile.NamedTemporaryFile(dir=index.parent,prefix="svs-index-",delete=False) as f:
            temporary=Path(f.name)
            f.write(header)
            f.write(zlib.compress(raw,1))
        temporary.replace(index)
    except (OSError,ValueError):
        pass
    finally:
        if temporary is not None:
            try:temporary.unlink(missing_ok=True)
            except OSError:pass

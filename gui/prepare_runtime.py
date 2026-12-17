"""Prepare a private Studio build interpreter from pinned offline downloads.
Run with the existing build Python (zstandard is supplied in unlimited-tools).
Only the new output directory is written. No global installation or network use.
"""
import argparse
import csv
import base64
import hashlib
import io
import json
from pathlib import Path, PurePosixPath
import sys
import tarfile
import zipfile

PYTHON = "cpython-3.12.16+20261215-x86_64-pc-windows-msvc-pgo-full.tar.zst"
NUMPY = "numpy-2.3.5-cp312-cp312-win_amd64.whl"
PINS = {
    PYTHON: "87475d9bc1e8ede9fb01ccca6682302bc57ef2a8ea8e63cc489303a36b8f0e58",
    NUMPY: "86945f2ee6d10cdfd67bcb4069c1662dd711f7e2a4343db5cecec06b87cf31aa",
}
NOTICES = {"cpython","bzip2","libffi","liblzma","libuuid","openssl-3","sqlite","mpdecimal","expat","zlib"}
ORIGINS = {
    PYTHON: "https://github.com/astral-sh/python-build-standalone/releases/download/20261215/"+PYTHON.replace("+","%2B"),
    NUMPY: "https://pypi.org/project/numpy/2.3.5/#files",
}


def save(root, name, data):
    path = PurePosixPath(name)
    if not name or path.is_absolute() or "\\" in name or ":" in name or ".." in path.parts:
        raise ValueError(name)
    target = root.joinpath(*path.parts)
    target.parent.mkdir(parents=True, exist_ok=True)
    with target.open("xb") as f:
        f.write(data)


def unpack_interpreter(path, output):
    sys.path.insert(0,str(Path(__file__).resolve().parents[4]/"Мод SVS/build/unlimited-tools"))
    import zstandard
    remaining={"licenses/LICENSE."+n+".txt" for n in NOTICES}
    docs = {}
    meta = None
    with path.open("rb") as stream, zstandard.ZstdDecompressor().stream_reader(stream) as reader, \
            tarfile.open(fileobj=reader,mode="r|") as archive:
        for entry in archive:
            if not entry.isfile():
                continue
            key = entry.name.removeprefix("python/")
            if key=="PYTHON.json":
                meta=json.load(archive.extractfile(entry))
            elif key in remaining:
                data=archive.extractfile(entry).read()
                save(output,"StudioNotices/"+key,data)
                docs[key]=hashlib.sha256(data).hexdigest()
                remaining.remove(key)
            elif key.startswith("install/"):
                name=key.removeprefix("install/")
                if name.startswith("Lib/"):
                    if set(PurePosixPath(name).parts)&{"site-packages","__pycache__","test","tests","tkinter","idlelib","turtledemo","ensurepip"}:
                        continue
                elif name.startswith("DLLs/"):
                    if not name.endswith((".dll",".pyd")) or name.startswith(("DLLs/_test","DLLs/_ctypes_test","DLLs/_tkinter","DLLs/tcl","DLLs/tk")):
                        continue
                elif name not in ("python.exe","python3.dll","python312.dll","LICENSE.txt","vcruntime140.dll","vcruntime140_1.dll"):
                    continue
                save(output,name,archive.extractfile(entry).read())
    if remaining or not meta or meta["python_version"]!="3.12.16" or meta["target_triple"]!="x86_64-pc-windows-msvc":
        raise ValueError(f"Unverified runtime or missing notices: {remaining}")
    links={ext:sorted({k for item in rows for k in item.get("license_paths",[])})
           for ext,rows in meta["build_info"]["extensions"].items() if ext!="_tkinter"}
    links={k:v for k,v in links.items() if v}
    if not all(name in docs for values in links.values() for name in values):
        raise ValueError("Missing extension notices")
    return dict(archives=PINS,urls=ORIGINS,notices=docs,extensions=links,crt=meta["crt_features"])


def unpack_numpy(path, output):
    root=output/"Lib/site-packages"
    record="numpy-2.3.5.dist-info/RECORD"
    with zipfile.ZipFile(path) as z:
        count=0
        for name,checksum,size in csv.reader(io.StringIO(z.read(record).decode("utf8"))):
            if name==record:
                continue
            data=z.read(name)
            actual=base64.urlsafe_b64encode(hashlib.sha256(data).digest()).decode().rstrip("=")
            if checksum!="sha256="+actual or len(data)!=int(size):
                raise ValueError(name)
            parts=PurePosixPath(name).parts
            if parts[0] not in ("numpy","numpy.libs","numpy-2.3.5.dist-info") or {"test","tests"} & set(parts):
                continue
            save(root,name,data)
            count+=name.endswith((".pyd",".dll"))
        if count!=21:
            raise ValueError("Unexpected NumPy native library count")
        save(root,record,z.read(record))


def prepare(downloads,output):
    for name,pin in PINS.items():
        with (downloads/name).open("rb") as f:
            if hashlib.file_digest(f,"sha256").hexdigest()!=pin:
                raise ValueError("Unexpected SHA-256 for "+name)
    output.mkdir(parents=True,exist_ok=False)
    info=unpack_interpreter(downloads/PYTHON,output)
    unpack_numpy(downloads/NUMPY,output)
    save(output,"StudioNotices/sources.json",(json.dumps(info,indent=2,sort_keys=True)+"\n").encode())
    print("Verified",len(info["notices"]),"notices and 21 NumPy binaries")


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("downloads",type=Path)
    parser.add_argument("output",type=Path)
    args=parser.parse_args()
    prepare(args.downloads,args.output)

"""Share immutable SHA-named resources between editor projects, never game files."""
import hashlib
import os
from pathlib import Path
import re
import tempfile


def checksum(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f,"sha256").hexdigest()


def folders(dest):
    project=dest.parents[2]
    base=Path(os.environ.get("SVS_STUDIO_ROOT") or project).absolute()
    if project==base:
        pass
    elif project.parent!=base/"Studio" or not re.fullmatch("[0-9a-f]{32}",project.name):
        return
    if base.resolve()!=base:return
    yield base
    studio=base/"Studio"
    if studio.is_dir() and studio.resolve()==studio:
        for directory in studio.iterdir():
            if re.fullmatch("[0-9a-f]{32}",directory.name) and directory.is_dir() and directory.resolve()==directory:
                yield directory


def publish(dest,source):
    from editor import atomic
    dest=Path(dest).absolute()
    key=dest.stem
    if (dest.parent.name!="Assets" or dest.parents[1].name not in ("Heroes","Media","Looks") or
        not re.fullmatch("[a-f0-9]{64}\\.(?:bundle|wav|png|usm|hca|svsanim)",dest.name)):
        raise ValueError("Invalid asset path")
    data=isinstance(source,bytes)
    if (hashlib.sha256(source).hexdigest() if data else checksum(source))!=key:
        raise ValueError("Asset SHA-256")
    dest.parent.mkdir(parents=True,exist_ok=True)
    if dest.resolve()!=dest:raise ValueError("Indirect asset path")
    if dest.is_file() and checksum(dest)==key:return 0
    # Links are confined to generated objects addressed by content. Never link
    # to the import source. All replacements use a fresh inode and os.replace.
    try:
        for root in folders(dest):
            candidate=root/dest.parents[1].name/"Assets"/dest.name
            if candidate==dest or not candidate.is_file() or candidate.resolve()!=candidate:continue
            if checksum(candidate)!=key:continue
            with tempfile.TemporaryDirectory(dir=dest.parent) as tmp:
                pending=Path(tmp)/"asset"
                os.link(candidate,pending)
                if pending.is_symlink() or checksum(pending)!=key:continue
                os.replace(pending,dest)
                return 0
    except OSError:
        pass  # Filesystems without hard links retain a regular project copy.
    if data:
        atomic(dest,source)
        return len(source)
    import shutil
    with tempfile.TemporaryDirectory(dir=dest.parent) as tmp:
        pending=Path(tmp)/"asset"
        shutil.copyfile(source,pending)
        if checksum(pending)!=key:raise ValueError("Asset SHA-256")
        size=pending.stat().st_size
        os.replace(pending,dest)
        return size

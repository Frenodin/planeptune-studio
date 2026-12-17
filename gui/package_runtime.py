"""Package the Windows CPython and NumPy used by the editor's local Unity tools."""
import hashlib
import json
import shutil
import subprocess
import sys
import sysconfig
import tempfile
import time
from importlib.metadata import distribution
from pathlib import Path


MARKER = ".planeptune-runtime"
CHECK = """
import ctypes, hashlib, lzma, sqlite3, ssl, sys, sysconfig, xml.etree.ElementTree, zlib
from pathlib import Path
import numpy
root = Path(sys.executable).resolve().parent
assert Path(sys.prefix).resolve() == root and Path(numpy.__file__).resolve().is_relative_to(root)
assert sys.version_info[:2] == (3, 12) and sysconfig.get_platform() == 'win-amd64'
assert sqlite3.connect(':memory:').execute('select 1').fetchone() == (1,)
assert numpy.linalg.det(numpy.eye(2)) == 1
"""


def check_runtime(directory):
    subprocess.run([directory / "python.exe", "-I", "-B", "-c", CHECK], check=True,
                   stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=180)


def tree_inputs(base, numpy):
    """Select the same inputs for copying and for cache validation."""
    paths = {}
    def add(source, name):
        if source.is_symlink() or source.is_junction() or not source.is_file():
            raise ValueError(f"Unexpected runtime file: {source}")
        if name in paths:
            raise ValueError(f"Duplicate runtime file: {name}")
        paths[name] = source

    def walk(directory, relative, ignore):
        if directory.is_symlink() or directory.is_junction():
            raise ValueError(f"Unexpected runtime link: {directory}")
        entries = list(directory.iterdir())
        excluded = ignore(directory, [f.name for f in entries])
        for file in entries:
            if file.name in excluded:
                continue
            key = relative + "/" + file.name
            if file.is_dir():
                walk(file, key, ignore)
            else:
                add(file, key)

    for name in ("python.exe", "python3.dll", "python312.dll", "LICENSE.txt"):
        add(base / name, name)
    for file in base.glob("vcruntime*.dll"):
        add(file, file.name)
    if (base / "StudioNotices").is_dir():
        walk(base / "StudioNotices", "StudioNotices", shutil.ignore_patterns("__pycache__", "*.pyc"))
    walk(base / "DLLs", "DLLs", shutil.ignore_patterns(
        "_test*", "_ctypes_test*", "_tkinter*", "tk*.dll", "tcl*.dll", "*.pdb"))
    ignore = shutil.ignore_patterns("__pycache__", "*.pyc", "*.pdb", "tests", "test", "site-packages",
                                    "idlelib", "tkinter", "turtledemo", "ensurepip")
    walk(base / "Lib", "Lib", ignore)
    metadata = next(path.parent for path in numpy.files if path.name == "METADATA" and path.parent.suffix == ".dist-info")
    for name in ("numpy", "numpy.libs", metadata):
        walk(numpy.locate_file(name), "Lib/site-packages/" + str(name), ignore)
    return paths


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def inventory(folder):
    result = {}
    for path in folder.rglob("*"):
        if path.is_symlink() or path.is_junction():
            raise ValueError(f"Unexpected runtime link: {path}")
        name = path.relative_to(folder).as_posix()
        if path.is_file() and name != MARKER and "__pycache__" not in path.parts:
            result[name] = digest(path)
    return result


def signature(files, python_version, numpy_version):
    body = json.dumps(files, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return f"2\nPython {python_version}\nNumPy {numpy_version}\n{body}\n"


def rename_runtime(source, target):
    # The interpreter has just exited. Windows may still hold its image open.
    for delay in (.05, .2, .5, 1, 2, 4, None):
        try:
            source.rename(target)
            return
        except PermissionError:
            if delay is None:
                raise
            time.sleep(delay)


def install(destination, inputs, python_version, numpy_version):
    expected = {key: digest(path) for key, path in inputs.items()}
    content = signature(expected, python_version, numpy_version)
    marker = destination / MARKER
    if destination.exists():
        if not marker.is_file() or marker.is_symlink():
            raise ValueError(f"Unmanaged runtime directory: {destination}")
        previous_marker = marker.read_text("utf-8")
        actual = inventory(destination)
        if previous_marker == content and actual == expected:
            check_runtime(destination)
            return "reused"
        # The running interpreter may be the fallback source for offline builds.
        # Do not replace it or bless a modified v2 installation in place.
        if destination.samefile(sys.base_prefix):
            if previous_marker.splitlines()[:1] == ["1"] and actual == expected:
                check_runtime(destination)
                with tempfile.NamedTemporaryFile(dir=destination.parent, delete=False) as handle:
                    handle.write(content.encode("utf-8"))
                Path(handle.name).replace(marker)
                return "indexed"
            raise ValueError("Rebuild the embedded runtime with a separate Python installation")
        # A previous export may also contain media or user data. Never erase it.
        old = previous_marker.splitlines()
        if not old or old[0] not in ("1", "2"):
            raise ValueError(f"Unknown runtime marker: {marker}")
        managed = set(json.loads(old[3])) if old[0] == "2" else set(expected)
        extra = set(actual) - managed
        if extra:
            raise ValueError("Unmanaged runtime file: " + sorted(extra)[0])
    with tempfile.TemporaryDirectory(prefix=".svs-python-", dir=destination.parent) as temp:
        stage = Path(temp) / "runtime"
        stage.mkdir()
        for key, source in inputs.items():
            dest = stage / key
            dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(source, dest)
        if inventory(stage) != expected:
            raise ValueError("Runtime source changed while copying")
        check_runtime(stage)
        (stage / MARKER).write_bytes(content.encode("utf-8"))
        # Keep the backup outside auto-cleaned staging until the swap succeeds.
        previous = None
        if destination.exists():
            backup = Path(tempfile.mkdtemp(prefix=".svs-previous-", dir=destination.parent))
            previous = backup / "runtime"
            try:
                rename_runtime(destination, previous)
            except OSError:
                backup.rmdir()
                raise
        try:
            rename_runtime(stage, destination)
        except OSError:
            if previous is not None:
                try:
                    rename_runtime(previous, destination)
                except OSError as exc:
                    raise RuntimeError(f"Previous runtime preserved in {previous}") from exc
                backup.rmdir()
            raise
        if previous is not None:
            if (previous.resolve().parent != backup or backup.parent != destination.parent
                    or not (previous / MARKER).is_file() or previous.is_junction()):
                raise ValueError(f"Unexpected runtime backup: {previous}")
            shutil.rmtree(previous)
            backup.rmdir()
    return "built"


def package(destination):
    if destination.resolve() != destination or destination.is_junction():
        raise ValueError(f"Unexpected runtime directory: {destination}")
    if sys.version_info[:2] != (3, 12) or sysconfig.get_platform() != "win-amd64":
        raise ValueError("The editor requires 64-bit Windows CPython 3.12.")
    numpy = distribution("numpy")
    inputs = tree_inputs(Path(sys.base_prefix), numpy)
    status = install(destination, inputs, sys.version.split()[0], numpy.version)
    print(f"Python runtime: {status}, {len(inputs)} files")


if __name__ == "__main__":
    try:
        package(Path(sys.argv[1]).resolve() / "EditorRuntime")
    except subprocess.CalledProcessError as error:
        raise SystemExit(error.stderr.decode("utf-8", errors="replace")) from error

"""Copy work into a fresh portable Planeptune Studio installation on Windows.
Run from the *new* copy using its own Python with -I -B. No writes without --apply.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import stat
import sys
import tempfile
import time

BUILD = "11797782"
SETTINGS = Path("manager-settings.json")
EXPERIMENTS = Path("Эксперименты") / BUILD
DEFAULTS = {
    "Projects": EXPERIMENTS / "Редактор Нептун/Проекты",
    "Library": Path("Библиотека модов") / BUILD,
    "Export": Path("Экспорт модов"),
    "Profiles": EXPERIMENTS / "Порядок загрузки Двух сигналов/profiles",
}
CLIENTS = {"Stand": EXPERIMENTS / "client", "Shared": EXPERIMENTS / "Редактор Нептун/client"}
def workspace_path(old, key, legacy):
    """Match the editor's personal workspace and previous portable layouts."""
    current = old / "UserData" / "Workspace" / key
    if key in CLIENTS:
        current /= "client"
    return current if current.is_dir() else old / legacy


FORBIDDEN = {"neptunia-sisters-vs-sisters.exe", "gameassembly.dll", "unityplayer.dll",
             ".svs-editor-client", ".svs-test-stand", ".svs-audit-clone", "planeptune.portable"}


def require(ok, message):
    if not ok:
        raise ValueError(message)


def plain(path):
    try:
        info = path.lstat()
    except FileNotFoundError:
        return False
    require(not info.st_file_attributes & stat.FILE_ATTRIBUTE_REPARSE_POINT, f"Link / Ссылка: {path}")
    return True


def absolute(path):
    path = Path(path)
    require(path.is_absolute() and not path.drive.startswith("\\\\") and ":" not in str(path)[2:],
            f"Local absolute path required / Нужен локальный путь: {path}")
    path = Path(os.path.abspath(path))
    for part in reversed((path, *path.parents)):
        plain(part)
    return path


def overlaps(a, b):
    return a.is_relative_to(b) or b.is_relative_to(a)


def digest(file):
    with file.open('rb') as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def read_settings(file):
    require(plain(file) and file.is_file(), f"Missing settings / Нет настроек: {file}")
    raw = file.read_bytes()
    def unique(pairs):
        require(len(dict(pairs)) == len(pairs), "Duplicate setting / Повтор ключа настроек")
        return dict(pairs)
    doc = json.loads(raw.decode("utf-8-sig"), object_pairs_hook=unique)
    require(isinstance(doc, dict) and doc.get("format") == "1" and doc.get("language") in ("ru", "en")
            and all(isinstance(v, str) or v is None for v in doc.values()), "Invalid settings / Ошибка настроек")
    return doc, hashlib.sha256(raw).hexdigest()


def plan(old, new, external=False):
    old, new = absolute(old), absolute(new)
    require(not overlaps(old, new), "Separate folders required / Нужны отдельные папки")
    for folder in (old, new):
        marker = folder / "Planeptune.portable"
        require(plain(marker) and marker.read_text("ascii").strip() == BUILD
                and (folder/"Planeptune Studio.exe").is_file()
                and not (folder.parent/"active-version.txt").exists(),
                f"Expected a portable copy / Нужна переносная версия: {folder}")
    target = new / "UserData"
    for path in [target, *(new/v for v in DEFAULTS.values())]:
        require(not plain(path), f"Use a fresh extraction / Распакуйте в чистую папку: {path}")
    user = absolute(old / "UserData")
    data, original = read_settings(user / SETTINGS)
    # Never carry a reference to old bundled executables across versions.
    if data.get("Media") and absolute(data["Media"]).is_relative_to(old):
        data.pop("Media")
    sources, shared = {}, {}
    for key, rel in CLIENTS.items():
        path = absolute(data.get(key) or workspace_path(old, key, rel))
        if path.exists():
            shared[key] = path
            data[key] = str(path)
        else:
            data.pop(key, None)
    for key, rel in DEFAULTS.items():
        source = absolute(data.get(key) or workspace_path(old, key, rel))
        require(source.parent != source and not overlaps(source,new) and not user.is_relative_to(source)
                and not any(overlaps(source, v) for v in shared.values())
                and not any(overlaps(source, v) for v in sources.values()),
                f"Overlapping folders / Пересечение папок: {source}")
        require(source.is_relative_to(old) or external,
                f"External / Внешняя папка {key}: {source}. Review first / Проверьте путь: --include-external")
        if data.get(key) and source != old / rel and not source.exists():
            require(source == user/"Workspace"/key, f"Unavailable / Папка недоступна: {source}")
        # A custom path is validated on every settings save. Do not pin absent
        # defaults (including empty placeholders left by older transfers).
        if not source.exists() or (key == "Profiles" and source.is_dir() and not any(source.iterdir())):
            data.pop(key, None)
            continue
        if key == "Profiles":
            marker = source / "profiles.json"
            require(plain(marker) and marker.is_file(), f"Missing / Отсутствует: {marker}")
            catalog = json.loads(marker.read_bytes())
            require(isinstance(catalog,dict) and catalog.get("format")==1 and isinstance(catalog.get("profiles"),list),
                    f"Invalid profile catalog / Ошибка каталога профилей: {marker}")
        sources[key] = source
        data[key] = str(target / "Workspace" / key)
    paths = {}
    folders = set()
    def scan(directory, destination, preferences=False):
        require(plain(directory) and directory.is_dir(), str(directory))
        folders.add(destination)
        for file in directory.iterdir():
            if preferences and (file == user/"Cache" or file in sources.values() or file in shared.values()):
                continue
            require(plain(file) and file.name.lower() not in FORBIDDEN,
                    f"Unexpected game or application / Найдены файлы игры или программы: {file}")
            rel = destination/file.name
            if preferences and rel == SETTINGS:
                continue
            if preferences and rel == Path("Workspace/Profiles") and file.is_dir() and not any(file.iterdir()):
                continue
            if preferences and rel in (Path("Workspace")/k for k in DEFAULTS):
                raise ValueError(f"Destination conflict / Совпадение папок: {file}")
            if file.is_dir():
                scan(file, rel, preferences)
            else:
                require(file.is_file() and rel not in paths, str(file))
                paths[rel] = (file, file.stat().st_size, digest(file))
    scan(user, Path(), True)
    for key, source in sources.items():
        scan(source, Path("Workspace") / key)
    require(digest(user / SETTINGS) == original, "Settings changed / Настройки изменились")
    payload = (json.dumps(data, ensure_ascii=False, indent=2)+"\n").encode("utf-8")
    return target, sources, shared, paths, folders, payload, original


def transfer(old, new, apply=False, external=False):
    expected = plan(old, new, external)
    target, sources, shared, files, folders, payload, _ = expected
    size = len(payload)+sum(entry[1] for entry in files.values())
    for key, folder in sources.items():
        print(key,folder,"->",target/"Workspace"/key)
    for key, folder in shared.items():
        print("Shared, not copied / Общий стенд без копирования:",key,folder)
    print("Files / Файлы:",len(files)+1,"Bytes / Байт:",size)
    if not apply:
        print("Preview only / Предпросмотр. Для переноса добавьте --apply.")
        return
    require(os.name == "nt" and shutil.disk_usage(target.parent).free >= size, "Check Windows disk space / Проверьте место на диске")
    with tempfile.TemporaryDirectory(prefix=".studio-import-",dir=target.parent) as temp:
        stage = Path(temp)/"UserData"
        stage.mkdir()
        for folder in folders:
            (stage/folder).mkdir(parents=True,exist_ok=True)
        for rel,(src,_,checksum) in files.items():
            dest=stage/rel
            require(plain(src) and not dest.exists(),str(src))
            shutil.copy2(src,dest)
            require(digest(dest)==checksum,f"SHA-256: {rel}")
        with (stage/SETTINGS).open("xb") as out:
            out.write(payload)
        require((stage/SETTINGS).read_bytes()==payload and plan(old,new,external)==expected,
                "Source changed / Исходные данные изменились")
        # On Windows rename fails if the destination appeared during preparation.
        for delay in (.2, .5, 1, 2, None):
            try:
                stage.rename(target)
                break
            except PermissionError:
                if delay is None or plain(target):
                    raise
                time.sleep(delay)
    print("Verified / Перенос проверен:",target)


if __name__ == "__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("previous",type=Path,help="Previous portable folder / Прежняя папка Planeptune Studio")
    parser.add_argument("--apply",action="store_true",help="Copy after review / Выполнить перенос")
    parser.add_argument("--include-external",action="store_true",help="Also copy configured external data folders / Включить внешние папки данных")
    args=parser.parse_args()
    try:
        transfer(args.previous,Path(__file__).absolute().parent,args.apply,args.include_external)
    except (ValueError,OSError) as exc:
        sys.exit("Stopped / Перенос остановлен. "+str(exc))

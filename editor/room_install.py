"""Install the room and its shared SDK in the game selected by the editor."""
import msvcrt
import zipfile
from pathlib import Path

from editor_text import tr


FILES = {
    "local.svs.extender": ("SvsExtender/supported-build.json", "SvsExtender/SvsExtender.dll"),
    "local.svs.editor.devroom": ("SvsDeveloperRoom/Resources/room.json", "SvsDeveloperRoom/SvsDeveloperRoom.dll"),
}


def install(game, archives, bin_dir):
    from editor import atomic, cli, digest
    game = game.resolve(strict=True)
    if not (game/"BepInEx/core/BepInEx.Unity.IL2CPP.dll").is_file():
        raise ValueError(tr("В выбранной игре отсутствует BepInEx IL2CPP.", "BepInEx IL2CPP is missing from the selected game."))
    plugins = game/"BepInEx/plugins"
    archives = [Path(p) for p in archives]
    legacy = sorted(p for p in archives[-1].parent.glob("local.svs.editor.devroom-*.svsmod") if p not in archives)
    verified = cli(bin_dir,"verify",*archives)
    old = cli(bin_dir,"verify",*legacy) if legacy else []
    historical = {}
    for package in old:
        manifest = package["manifest"]
        if manifest["id"] == "local.svs.editor.devroom":
            for f in manifest["files"]:
                historical.setdefault(f["path"],set()).add(f["sha256"])
    changed = []
    with (archives[-1].parent.parent/".room-install.lock").open("a+b") as lock:
        lock.seek(0)
        try:
            msvcrt.locking(lock.fileno(),msvcrt.LK_NBLCK,1)
        except OSError as exc:
            raise ValueError(tr("Установка комнаты уже выполняется.", "Room installation is already in progress.")) from exc
        pending = []
        for (package_id, names), path, record in zip(FILES.items(),archives,verified,strict=True):
            manifest = record["manifest"]
            hashes = {f["path"]:f["sha256"] for f in manifest["files"]}
            if manifest["id"]!=package_id or set(hashes)!={"BepInEx/plugins/"+n for n in names}:
                raise ValueError(tr("Неожиданный состав пакета комнаты.", "Unexpected room package contents."))
            dll = plugins/names[-1]
            if any(other.resolve()!=dll.resolve() for other in plugins.rglob(dll.name)):
                raise ValueError(tr("Найдена вторая копия плагина ", "Another copy of the plugin was found: ")+dll.name)
            with zipfile.ZipFile(path) as archive:
                for name in names:
                    rel = "BepInEx/plugins/"+name
                    target = game/rel
                    if target.resolve()!=target or not target.resolve().is_relative_to(game):
                        raise ValueError(tr("Путь плагина перенаправлен: ", "Redirected plugin path: ")+str(target))
                    data = archive.read("payload/"+rel)
                    if digest(data)!=hashes[rel]:
                        raise ValueError(tr("Пакет изменился во время установки.", "The package changed during installation."))
                    before = target.read_bytes() if target.exists() else None
                    if before==data: continue
                    if before is not None and digest(before) not in historical.get(rel,()):
                        raise ValueError(tr("Существующий файл отличается от поставляемой версии: ",
                                            "The existing file differs from the distributed version: ")+str(target))
                    pending.append((target,before,data))
        try:
            for target,before,data in pending:
                atomic(target,data)
                changed.append((target,before))
                if target.read_bytes()!=data: raise OSError(str(target))
        except BaseException:
            for target,before in reversed(changed):
                if before is None: target.unlink()
                else: atomic(target,before)
            raise
    return dict(path=str(plugins/FILES["local.svs.editor.devroom"][-1]),changed=[str(p) for p,_ in changed])

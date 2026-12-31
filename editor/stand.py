"""Private battle client for the editor. Only the marked copy receives packages and test saves."""
import os
import shutil
import tempfile
from pathlib import Path


MANAGER = Path(__file__).resolve().parents[1]
MOD = MANAGER.parents[1]
BUILD = "11797782"
PORTABLE=(MOD/"Planeptune.portable").is_file()
USER_DATA = Path(os.environ.get("SVS_STUDIO_INSTALL_DATA") or MOD / "UserData")
RESOURCE_CACHE = (USER_DATA / "Cache" if PORTABLE else MOD / "Распаковка") / BUILD
TOOLS=MOD/"EditorRuntime/Lib/site-packages" if PORTABLE else MOD.parent/"Мод SVS/build/unlimited-tools"
EXPERIMENTS = MOD / "Эксперименты" / BUILD
def workspace_folder(key, legacy, client=False):
    if not PORTABLE:
        return legacy
    current = USER_DATA / "Workspace" / key
    if client:
        current /= "client"
    old = (USER_DATA if os.environ.get("SVS_STUDIO_INSTALL_DATA") else MOD) / legacy.relative_to(MOD)
    return old if not current.is_dir() and old.is_dir() else current


SOURCE = workspace_folder("Stand", EXPERIMENTS / "client", True)
DEFAULT_WORK = EXPERIMENTS / "Редактор Нептун"
PROJECTS = Path(os.environ.get("SVS_EDITOR_PROJECTS") or workspace_folder("Projects", DEFAULT_WORK / "Проекты"))
CLIENT = Path(os.environ.get("SVS_EDITOR_SHARED_STAND") or workspace_folder("Shared", DEFAULT_WORK / "client", True))
WORK = CLIENT.parent
FIXTURE = EXPERIMENTS / "Первое существо SDK" / "20261202T180404327Z"
if (CLIENT/".studio-fixture/Sources/stock-slot.json").is_file():
    FIXTURE=CLIENT/".studio-fixture"
DATA = "neptunia-sisters-vs-sisters_Data"
GAME_EXE = "neptunia-sisters-vs-sisters.exe"
MARKER = ".svs-editor-client"


def project_document(root, name, legacy, suffix):
    # Keep editing an existing legacy document in place. Never translate
    # user-authored names, move files, or detach a project from its history.
    old = root / legacy / (legacy + suffix)
    current = root / name / (name + suffix)
    return old if not PORTABLE or (old.is_file() and not current.is_file()) else current


def export_folder(default, name):
    root = os.environ.get("SVS_EDITOR_EXPORTS")
    if PORTABLE and not root:
        root = workspace_folder("Export", MOD / "Экспорт модов")
    return Path(root) / name if root else default


def check_character_session():
    if (WORK / "character-session").exists():
        raise ValueError("Стенд занят проверкой персонажа. После прерванного запуска используйте "
                         "Инструменты/ModManager/CharacterStand.ps1 -RecoverSharedStand.")


def prepare():
    check_character_session()
    if CLIENT.exists():
        if (CLIENT / MARKER).read_text("ascii") != BUILD:
            raise ValueError(f"Папка занята другим клиентом: {CLIENT}")
        return
    if CLIENT != DEFAULT_WORK / "client":
        raise FileNotFoundError(CLIENT)
    if (SOURCE / ".svs-audit-clone").read_text().strip() != BUILD:
        raise ValueError("Исходный тестовый клиент относится к другой сборке")
    WORK.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=WORK, prefix="prepare-") as tmp:
        stage = Path(tmp) / "client"
        stage.mkdir()
        for folder in (DATA, "dlc", "dotnet", "BepInEx/core", "BepInEx/interop",
                       "BepInEx/patchers", "BepInEx/unity-libs", "BepInEx/config"):
            shutil.copytree(SOURCE / folder, stage / folder)
        for name in (GAME_EXE, "baselib.dll", "GameAssembly.dll", "UnityPlayer.dll",
                     "UnityCrashHandler64.exe", "doorstop_config.ini", "winhttp.dll",
                     "steam_appid.txt", ".svs-audit-clone", ".svs-test-stand",
                     "BepInEx/plugins/SvsFix.dll", "BepInEx/svs-native/svs_floor.dll", "BepInEx/plugins/SvsStandSaves.dll"):
            (stage / name).parent.mkdir(exist_ok=True, parents=True)
            shutil.copy2(SOURCE / name, stage / name)
        (stage / MARKER).write_text(BUILD, encoding="ascii")
        try:
            stage.rename(CLIENT)
        except FileExistsError:
            if (CLIENT / MARKER).read_text("ascii") != BUILD:
                raise


if __name__ == "__main__":
    prepare()
    print(CLIENT)

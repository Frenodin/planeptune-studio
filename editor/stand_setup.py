"""Create one private editor client from a local game and an explicitly chosen save."""
import json,shutil,sys,os,uuid
from pathlib import Path
from stand import MOD,BUILD,DATA,GAME_EXE,MARKER,MANAGER,PORTABLE
from catalog import sha
from editor_text import tr

REDIRECT="7289802385aa957004885e135aec0ce2aff0090e5e5729135e7a7f5e33e760bd"
def plugin():
    base=MOD if PORTABLE else MANAGER/"gui/bin"
    file=base/"Editor/SvsStandSaves.dll"
    if sha(file)!=REDIRECT:raise ValueError("SvsStandSaves.dll · SHA-256")
    return file

# Same verified binaries as installer/FixRequirement.cs. Keep user configuration separate.
FIX_PLUGIN = "BepInEx/plugins/SvsFix/SvsFix.dll"
FIX_FLAT = "BepInEx/plugins/SvsFix.dll"
FIX_NATIVE = "BepInEx/svs-native/svs_floor.dll"
FIX_HASH = "750367f9da2cae488f28547f8d92181f00ec51e292f2f70d9737694c4c417bce"
FIX_COMPONENTS = {
    "winhttp.dll": "0f39399eba05dea9419781187ae2a6b0555afcdf1859f1319b6213be7729013b",
    "dotnet/coreclr.dll": "fe0ae2120e2b298e1c40f8fda3845aa44d3da6afe3037af4f982b0dd63e4356e",
    "BepInEx/core/BepInEx.Unity.IL2CPP.dll": "e46b8d51d34f09317897ad0797302055e193c5fdad7dd2cac8710c41c28a76b7",
    "BepInEx/core/BepInEx.Core.dll": "8c3ff9591881426eb4a271cdd1969eec5b7e3f29f164ee070fbddaed18a465af",
    "BepInEx/core/Il2CppInterop.Runtime.dll": "7603cb8859c78492266cc10a80b6c47d580f6fb61131f50b2d0b3a3caa771491",
    "BepInEx/core/Il2CppInterop.HarmonySupport.dll": "05f6d8bc198a42dd3b35986ec39106fa1e820db4566105f3557b585675cb3953",
    "BepInEx/core/0Harmony.dll": "6c898933b52149e8bcf6722305c7e4d94add47c9e53b364096f91721624c0877",
    "BepInEx/core/BepInEx.Preloader.Core.dll": "fb95e1cd0204f7d3335eab98af516f87383fb2aca9ed2c637465ed1c967c1774",
    "BepInEx/svs-native/svs_floor.dll": "85dd3c838f51446c5fc73aa2600115d0ec873eadd551111f0518aa6273cc0265"
}


def fix_source(root):
    candidates = [root / name for name in (FIX_PLUGIN, FIX_FLAT) if (root / name).is_file()]
    if len(candidates) != 1:
        raise ValueError("SVS Fix 1.0.3 · SvsFix.dll × " + str(len(candidates)))
    plugin_path = candidates[0]
    for path, expected in [(plugin_path, FIX_HASH)] + [(root / rel, pin) for rel, pin in FIX_COMPONENTS.items()]:
        if not path.is_file() or not path.resolve().is_relative_to(root.resolve()) or sha(path).lower() != expected:
            raise ValueError("SVS Fix 1.0.3 · " + str(path.relative_to(root)) + " · " +
                             tr("Проверьте версию. Для старого стенда выберите новую пустую папку.",
                                "Check the version. For an older stand, choose a new empty folder."))
    return plugin_path


def checked(source):
    fix_source(source)
    build=json.loads((MOD/"SDK/1.0.0/Core/supported-build.json").read_text("utf-8-sig"))
    if sha(source/"GameAssembly.dll")!=build["gameAssembly"] or sha(source/DATA/"il2cpp_data/Metadata/global-metadata.dat")!=build["metadata"]:
        raise ValueError("Steam "+BUILD)
    for name in (GAME_EXE,"BepInEx/core/BepInEx.Unity.IL2CPP.dll","BepInEx/interop/Assembly-CSharp.dll",
                 "winhttp.dll","doorstop_config.ini","dotnet/coreclr.dll"):
        if not (source/name).is_file():
            raise ValueError(tr("Для стенда нужна локальная установка SvS с BepInEx IL2CPP","A local SvS installation with BepInEx IL2CPP is required")+" · "+name)
    import configparser
    config=configparser.ConfigParser(interpolation=None)
    config.read(source/"doorstop_config.ini",encoding="utf-8-sig")
    required={("General","enabled"):"true",("General","target_assembly"):"bepinex/core/bepinex.unity.il2cpp.dll",
              ("Il2Cpp","coreclr_path"):"dotnet/coreclr.dll",("Il2Cpp","corlib_dir"):"dotnet"}
    for (section,key),expected in required.items():
        name=next((x for x in config.sections() if x.lower()==section.lower()),section)
        if config.get(name,key,fallback="").strip().lower().replace(chr(92),"/").removeprefix("./")!=expected:
            raise ValueError("doorstop_config.ini · "+key)

def save_fixture(root,selected,game):
    import re
    user=selected.parent.parent
    if not (re.fullmatch(r"[0-9]{17}",user.name) and selected.parent.name=="SAVELIST"
            and re.fullmatch(r"SAVE[0-9]{3}\.sav",selected.name) and selected.stat().st_size>0):
        raise ValueError("Steam ID / SAVELIST / SAVE001.sav")
    seed=[]
    for src,rel in [(selected,"SAVELIST/SAVE001.sav"),(user/"SYSTEMSAVE/SAVE000.sav","SYSTEMSAVE/SAVE000.sav"),
                    (user/"SAVELISTAUTO/SAVE000.sav","SAVELISTAUTO/SAVE000.sav")]:
        if not src.is_file() and rel.startswith("SAVELISTAUTO"):continue
        if not src.resolve().is_relative_to(user):raise ValueError(src)
        key=user.name+"/"+rel
        target=root/"Seed"/key
        target.parent.mkdir(parents=True,exist_ok=True)
        copy_one(src,target,root.parent)
        if sha(target)!=sha(src):raise ValueError(src)
        seed.append(dict(file=key,sha256=sha(target)))
    steam=game.parents[2]
    try:
        import winreg
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER,r"Software\Valve\Steam") as handle:
            steam=Path(winreg.QueryValueEx(handle,"SteamPath")[0])
    except OSError:pass
    remote=steam/"userdata"/str(int(user.name)&0xffffffff)/"1932160/remotecache.vdf"
    fixture=dict(story_source=seed,plugins=[dict(file="SvsStandSaves.dll",sha256=REDIRECT)],
        remote_path=str(remote),real_root=str(user),environment=dict(SVS_STAND_SINGLE_SAVE="benchmark",SVS_STAND_EXPLORE_SLOT="1",
        SVS_STAND_FIELD_HDD_PROBE="ForestFlight",SVS_STAND_CAMERA_SAMPLE="after",SVS_STAND_EXPLORE_PROBE="Inventory",SVS_STAND_FOREST_TASK="camera"))
    (root/"Sources").mkdir(exist_ok=True)
    (root/"Sources/stock-slot.json").write_text(json.dumps(fixture),"utf8")

def copy_one(source,target,root):
    if target.is_symlink() or target.is_junction() or not target.resolve().is_relative_to(root):raise ValueError(target)
    if target.exists() and target.stat().st_size==source.stat().st_size and sha(target)==sha(source):return
    temp=target.with_name(".copy-"+uuid.uuid4().hex)
    try:
        shutil.copyfile(source,temp)
        if temp.stat().st_size!=source.stat().st_size:raise IOError(source)
        os.replace(temp,target)
    finally:temp.unlink(missing_ok=True)

def setup(game,dest,selected=None):
    if not game.is_absolute() or not dest.is_absolute() or dest.is_symlink() or dest.is_junction():raise ValueError(dest)
    game=game.resolve(strict=True)
    dest=dest.resolve()
    if dest.is_relative_to(game) or game.is_relative_to(dest) or dest==MOD.resolve():raise ValueError(dest)
    pending=dest/".studio-installing"
    marker=BUILD+"\n"+str(game)
    resume=pending.is_file() and not pending.is_symlink() and pending.read_text("utf8")==marker and not (dest/MARKER).exists()
    if dest.exists() and any(dest.iterdir()) and not resume:
        if not (dest/MARKER).is_file() or (dest/MARKER).read_text().strip()!=BUILD:raise FileExistsError(dest)
        checked(dest)
        if sha(dest/"BepInEx/plugins/SvsStandSaves.dll") not in (REDIRECT,"295ad80926bb0257c093e881e0ad3b010479ec7f691336b8332602b86f7cc2c0"):raise ValueError("SvsStandSaves.dll")
        from stand import FIXTURE,CLIENT
        ready=(dest/".studio-fixture/Sources/stock-slot.json").is_file() or (CLIENT.resolve()==dest and (FIXTURE/"Sources/stock-slot.json").is_file())
        return dict(reused=True,bytes=0,ready=ready)
    checked(game)
    files={}
    for name in (DATA,"dlc","BepInEx/core","BepInEx/interop","BepInEx/unity-libs","dotnet"):
        for f in (game/name).rglob("*"):
            if f.is_file() and f.suffix.lower() not in (".log",".sav",".tmp"):
                if not f.resolve().is_relative_to(game):raise ValueError(f)
                files[f.relative_to(game)]=f
    for name in (GAME_EXE,"GameAssembly.dll","UnityPlayer.dll","UnityCrashHandler64.exe","baselib.dll","doorstop_config.ini",
                 "winhttp.dll","BepInEx/config/BepInEx.cfg","BepInEx/config/local.svsfix.cfg"):
        f=game/name
        if not f.is_file() and name.startswith("BepInEx/config"):continue
        if not f.resolve(strict=True).is_relative_to(game):raise ValueError(f)
        files[Path(name)]=f
    files[Path(FIX_FLAT)] = fix_source(game)
    files[Path(FIX_NATIVE)] = game / FIX_NATIVE
    files[Path("BepInEx/plugins/SvsStandSaves.dll")]=plugin()
    size=sum(p.stat().st_size for k,p in files.items() if not resume or not (dest/k).is_file() or (dest/k).stat().st_size!=p.stat().st_size)
    dest.parent.mkdir(parents=True,exist_ok=True)
    free=shutil.disk_usage(dest.parent).free
    if free<size+256*1024**2:raise OSError(tr("Недостаточно места","Not enough space")+f" · {size/2**30:.2f} GiB")
    if selected is None:return dict(reused=False,bytes=size,ready=False)
    # Publish only the readiness marker after the verified copy. No directory rename is required.
    dest.mkdir(exist_ok=True)
    if not resume:
        with pending.open("x",encoding="utf8") as f:f.write(marker)
    elif any(p.is_symlink() or p.is_junction() for p in dest.rglob("*")):raise ValueError(dest)
    save_fixture(dest/".studio-fixture",selected.resolve(strict=True),game)
    for rel,f in files.items():
        copy=dest/rel
        copy.parent.mkdir(parents=True,exist_ok=True)
        copy_one(f,copy,dest)
    checked(dest)
    if sha(dest/"BepInEx/plugins/SvsStandSaves.dll")!=REDIRECT:raise ValueError("SvsStandSaves.dll")
    (dest/"BepInEx/patchers").mkdir(exist_ok=True)
    (dest/"steam_appid.txt").write_text("1932160","ascii")
    (dest/".svs-test-stand").touch()
    (dest/".svs-audit-clone").write_text(BUILD,"ascii")
    (dest/MARKER).write_text(BUILD,"ascii")
    pending.unlink()
    return dict(reused=False,bytes=size,ready=True)

if __name__=="__main__":
    try:print(json.dumps(setup(*map(Path,sys.argv[1:]))))
    except Exception as e:sys.exit(str(e))

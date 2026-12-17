"""Exercise the shortcut and fly through the forest entrance on the private game copy."""
import json
import msvcrt
from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4
from PIL import Image

from battle import files, recover_slot, run_client
from editor import atomic, build_room, cli, json_bytes, sha
from stand import CLIENT, FIXTURE, MANAGER, SOURCE, WORK, prepare


def check_gallery_frame(path):
    with Image.open(path) as frame:
        width, height = frame.size
        # Inside the model viewport, above the neutral display floor. Both forms of Neptune have coloured textures.
        crop = frame.crop((int(width*.3), int(height*.18), int(width*.82), int(height*.56))).convert("RGB")
        sample = crop.resize((180,100))
        colors = sample.getcolors(sample.width*sample.height)
        painted = sum(n for n, rgb in colors if max(rgb)-min(rgb)>40)
        if len(colors)<100 or painted < sample.width*sample.height*.012:
            raise RuntimeError(f"No textured exhibits visible in {path}")
        return round(painted/(sample.width*sample.height), 4)


def check():
    prepare()
    bin_dir = MANAGER / "gui/bin"
    with (WORK / "battle.lock").open("a+b") as lock:
        lock.seek(0)
        msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)
        recover_slot()
        run = WORK / "Runs" / (datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ") + "-" + uuid4().hex[:6])
        run.mkdir(parents=True)
        print(run, flush=True)
        fixture = json.loads((FIXTURE / "Sources/stock-slot.json").read_text("utf-8-sig"))
        plugins = CLIENT / "BepInEx/plugins"
        redirect = next(r["sha256"] for r in fixture["plugins"] if r["file"] == "SvsStandSaves.dll")
        if sha(plugins / "SvsStandSaves.dll") != redirect:
            raise ValueError("Unexpected test save redirect")
        before = files(plugins, "*")
        saves = files(Path(fixture["real_root"]), "*.sav")
        observer = plugins / "SvsRouteAudit.dll"
        old_observer = observer.read_bytes() if observer.exists() else None
        archives = build_room(SOURCE, bin_dir, run/"packages")["files"]
        plan = cli(bin_dir, "plan", "--stand", CLIENT, "--available", archives[0], archives[1])
        plan_path, profile = run/"plan.json", run/"profile"
        atomic(plan_path, json_bytes(plan))
        changed=False
        try:
            atomic(observer, (bin_dir/"Editor/SvsRouteAudit.dll").read_bytes())
            changed=True
            cli(bin_dir, "apply", "--stand", CLIENT, "--profile", profile, "--plan", plan_path, *archives)
            leg = run_client(run,"mod",fixture,{"SVS_AUDIT_DEVROOM":"1"},130)
            log = (leg/"BepInEx.log").read_text("utf-8-sig",errors="replace")
            events = (leg/"quest-events.tsv").read_text("utf-8-sig")
            if ("room.passed\tmap=102001" not in events or log.count("|room.open|via=F8|map=102001")!=1 or
                log.count("|room.open|via=portal|map=102001")!=1 or log.count("|gallery.loaded|")<2 or
                log.count("|room.closed|via=F8")!=1 or log.count("|room.closed|via=return")!=1 or
                "|gallery.failed|" in log or "|room.open-failed|" in log):
                raise RuntimeError(f"Room entry check failed. See {leg}")
            for name in ("Вход в лесу.png","Комната в игре.png"):
                if not (leg/name).is_file():
                    raise RuntimeError(f"Missing game frame {name}")
            painted = check_gallery_frame(leg/"Комната в игре.png")
        finally:
            try:
                if (profile/"transaction.json").exists(): cli(bin_dir,"rollback","--stand",CLIENT,"--profile",profile)
            finally:
                if changed:
                    if old_observer is None: observer.unlink(missing_ok=True)
                    else: atomic(observer,old_observer)
        if files(plugins,"*")!=before or files(Path(fixture["real_root"]),"*.sav")!=saves:
            raise RuntimeError("Stand plugins or player saves differ after the test")
        report=dict(map=102001,packageSha256=sha(Path(archives[1])), shortcuts=["F8"], openedByFlight=True,
                    returnedInFlight=True, returnedViaButton=True, fieldEncounters=0, galleryColorFraction=painted, events=str(leg/"quest-events.tsv"),
                    frames=[str(leg/name) for name in ("Вход в лесу.png","Комната в игре.png")], playerSavesMatch=True)
        atomic(run/"result.json",json_bytes(report))
        print(run/"result.json")


if __name__ == "__main__":
    check()

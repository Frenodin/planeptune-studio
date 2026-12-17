"""Verify one authored encounter using archived saves from before and after quest 1150."""
import json
import shutil
import tempfile
from pathlib import Path
from unittest.mock import patch

import battle
from editor import atomic, json_bytes, sha
from stand import FIXTURE, MANAGER, SOURCE, WORK


def main():
    project = json.loads((Path(__file__).parent / "Слайну после события.svsproject.json").read_text("utf-8"))
    manifest = json.loads((FIXTURE / "Sources/stock-slot.json").read_text("utf-8-sig"))
    history = Path(manifest["checkpoint"])
    before = json.loads((history / "before.json").read_text("utf-8-sig"))["fixture"]
    with tempfile.TemporaryDirectory(dir=WORK, prefix="story-slot-") as path:
        fixture = Path(path)
        for record in before:
            relative = Path(record["file"])
            destination = fixture / "Seed" / relative
            if not destination.resolve().is_relative_to((fixture/"Seed").resolve()):
                raise ValueError(f"Unexpected checkpoint path: {relative}")
            source = history / ("seed-system.sav" if relative.parent.name=="SYSTEMSAVE" else "seed.sav")
            if sha(source)!=record["sha256"]:
                raise ValueError(f"Checkpoint differs from its capture: {source}")
            destination.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(source, destination)
        atomic(fixture / "Sources/stock-slot.json", json_bytes(dict(manifest, story_source=before)))
        with patch.object(battle, "FIXTURE", fixture):
            locked = battle.run(project, SOURCE, MANAGER/"gui/bin")
    if locked["mod"]["condition"]["count"]!=0 or locked["mod"]["condition"]["available"] or locked["mod"]["enemies"]:
        raise ValueError("The pre-event save should leave the encounter locked")
    print(locked["report"], flush=True)
    opened = battle.run(project, SOURCE, MANAGER/"gui/bin")
    if not opened["mod"]["condition"]["available"] or opened["mod"]["condition"]["count"]!=1 or opened["mod"]["enemies"]!=["7302"]:
        raise ValueError("Expected one Dogoo after completing the event")
    def package_hash(result):
        packages = Path(result["report"]).parent / "Packages"
        archive, = packages.glob("local.svs.editor.encounter-*.svsmod")
        return sha(archive)
    checksum = package_hash(locked)
    if package_hash(opened)!=checksum:
        raise ValueError("The two saves were checked with different encounter packages")
    report = Path(opened["report"]).parent / "Сверка условия.json"
    atomic(report, json_bytes(dict(questId=1150, sceneId=10150, before=locked["report"], after=opened["report"],
                                   packageSHA256=checksum, battleEntries=1, position=opened["mod"]["copies"][0]["bodyWorld"])))
    print(report)


if __name__=="__main__":
    main()

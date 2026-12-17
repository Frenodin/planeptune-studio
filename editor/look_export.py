"""Compile look documents into one independently selectable data package."""
import json
import re
from pathlib import Path
from zipfile import ZipFile

from editor import package, cli, incremental
from editor_text import tr
from look_editor import target_for, checked, resource
from stand import MOD
import workspace as ws


def compile_set(a, bin_dir, root, paths, output, version="1.0.0"):
    if not isinstance(version, str) or not re.fullmatch(r"(?:0|[1-9][0-9]{0,5})(?:\.(?:0|[1-9][0-9]{0,5})){2}", version):
        raise ValueError("version")
    output.mkdir(exist_ok=True, parents=True)
    identity = root.name if (root/ws.FILE).is_file() else ws.fingerprint(
        "\n".join(sorted(p.name for p in paths)).encode())[:32]
    if not re.fullmatch("[a-f0-9]{32}", identity):
        raise ValueError("Project ID")
    owner = "local.looks." + identity
    payload, heroes = {}, set()
    for path in sorted(paths):
        data = json.loads(path.read_bytes())
        t = data["target"]
        target, slots = target_for(a, t["hero"], t["form"], t["prefab"])
        resources = checked(root, path, data, target, slots, a)
        if not data["parts"] and "transition" not in data:
            continue
        if t["hero"] in heroes:
            raise ValueError(tr("В одном наборе нужен один облик на героя.", "One look per hero in a set.") + f' #{t["hero"]}')
        heroes.add(t["hero"])
        # Keep review notes and camera state in the project only.
        data.pop("marks")
        # Pin the exact stock node and socket parents for the runtime as well.
        used = {p["slot"] for p in data["parts"]} | {p["socket"] for p in data["parts"] if "socket" in p}
        data["bindings"] = {s["slot"]: dict(node=s["parent"].split("/")[-1],
            parent=s["parent"].split("/")[-2], model=Path(s["asset"]).stem, side=s.get("side",0))
            for s in slots if s["slot"] in used}
        raw = json.dumps(data, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()
        if len(raw) > 16384:
            raise ValueError(path.name + " · 16 KB")
        payload[f'StudioLooks/Looks/{owner}/{data["id"]}.svslook.json'] = raw
        for item in resources:
            digest = item["sha"]
            blob = resource(root, digest).read_bytes()
            if ws.fingerprint(blob) != digest:
                raise ValueError("SHA-256 · " + digest)
            payload[f"StudioLooks/Assets/{owner}/{digest}.bundle"] = blob
    if not payload:
        raise ValueError(tr("Облики без изменений.", "No look edits."))
    core = MOD/"SDK/Runtime/local.svs.extender-1.0.0.svsmod"
    incremental.publish(output/core.name, [core.read_bytes()])
    adapter_id = "local.svs.studio.looks"
    adapter = package(output, adapter_id, "1.6.0", [("local.svs.extender", ">=1.0.0 <2.0.0")],
                      {"StudioLooks/StudioLooks.dll": (bin_dir/"Editor/StudioLooks.dll").read_bytes()})
    archive = package(output, owner, version, [(adapter_id, ">=1.6.0 <2.0.0")], payload)
    cli(bin_dir, "verify", output/core.name, adapter, archive)
    with ZipFile(archive) as z:
        for path, data in payload.items():
            if z.read("payload/BepInEx/plugins/" + path) != data:
                raise ValueError(path)
    return [output/core.name, adapter, archive]

"""Battle-only normal and HDD loadouts, deliberately independent of visual looks."""
import json
from pathlib import Path
from catalog import game_assets
from catalog_names import LOCALIZED, ORIGINAL
from editor_text import tr
from skill_editor import skill_rows, UnlockTable
from stand import BUILD
import workspace as ws

FILE = "Combat.svsforms.json"
STATS = ("STR", "VIT", "INT", "MEN", "AGI", "TEC", "SPD", "LUK")
SLOTS = ("start", "chain", "chain", "chain") * 2 + ("sp", "sp", "sp", "exe")


def stock():
    return dict(rates=[100]*len(STATS), skills=[0]*len(SLOTS))


def choices(assets):
    rows = skill_rows(assets)
    table = UnlockTable(assets)
    ru = {r["id_"]: r["jpText_"].strip() for r in assets.rows(LOCALIZED[:-6])[1]}
    en = {r["id_"]: r.get("enText_", "").strip() for r in assets.rows(ORIGINAL[:-6])[1]}
    for number, owners in sorted(table.by_skill.items()):
        row = rows.get(number)
        if not row or not row["action_name_"] or row["skill_type_"] not in range(5):
            continue
        category = ("exe" if row["skill_type_"] == 4 else "sp" if row["skill_type_"] == 3 else
                    "start" if "_ATK_First" in row["action_name_"] else "chain")
        name = row["name_id_"]
        yield dict(id=number, kind=category, ru=ru.get(name) or en.get(name) or row["action_name_"],
                   en=en.get(name) or row["action_name_"], owners=sorted(owners), action=row["action_name_"])


def validate(data, options):
    if (not isinstance(data, dict) or set(data) != {"format", "build", "forms"}
            or type(data["format"]) is not int or data["format"] != 1 or data["build"] != BUILD
            or not isinstance(data["forms"], dict)):
        raise ValueError("Combat.svsforms.json")
    for key, pair in data["forms"].items():
        if key not in tuple("12345678") or not isinstance(pair, dict) or set(pair)-{"entry"} != {"normal", "hdd"}:
            raise ValueError("HDD · #"+str(key))
        if "entry" in pair:
            gate = pair["entry"]
            if (not isinstance(gate, dict) or set(gate) != {"level","threshold","fee"}
                    or any(type(v) is not int for v in gate.values())
                    or not 1 <= gate["level"] <= 99 or not 1 <= gate["threshold"] <= 100
                    or not 0 <= gate["fee"] < gate["threshold"]):
                raise ValueError(f"HDD · #{key} · Lv 1–99 · 0 ≤ EXE fee < threshold ≤ 100")
        allowed = {o["action"] for o in options if int(key) in o["owners"]}
        kinds = {o["id"]:o["kind"] for o in options if o["action"] in allowed}
        for mode in ("normal", "hdd"):
            preset = pair[mode]
            label = f"#{key} · {mode}"
            if not isinstance(preset, dict) or set(preset) != {"rates", "skills"}:
                raise ValueError(label)
            rates, ids = preset["rates"], preset["skills"]
            if (not isinstance(rates, list) or len(rates) != len(STATS)
                    or any(type(v) is not int or not 1 <= v <= 300 for v in rates)):
                raise ValueError(label+" · 1–300%")
            if not isinstance(ids, list) or len(ids) != len(SLOTS):
                raise ValueError(label+" · 12")
            for i, (n, kind) in enumerate(zip(ids, SLOTS)):
                if type(n) is not int or (n != 0 and kinds.get(n) != kind):
                    raise ValueError(f"{label} · {kind} [{i+1}] · #{n}")


def command(game, root, project, req):
    hero = req["hero"]
    if type(hero) is not int or hero not in range(1,9):
        raise ValueError("HDD")
    path = ws.safe(root, FILE)
    revision = ws.current(path)
    data = json.loads(path.read_bytes()) if revision else dict(format=1, build=BUILD, forms={})
    with game_assets(game) as assets:
        options = list(choices(assets))
    validate(data, options)
    key = str(hero)
    if req["cmd"] == "form-save":
        if req.get("expected") != revision or ws.current(path) != revision:
            raise ValueError(tr("Файл изменился. Откройте боевые формы заново.", "File changed. Reopen battle forms."))
        pair = req["pair"]
        if isinstance(pair, dict) and pair.get("entry") is None:
            pair = {k:v for k,v in pair.items() if k != "entry"}
        data["forms"][key] = pair
        validate(data, options)
        if "entry" not in pair and all(v == stock() for v in pair.values()):
            del data["forms"][key]
        if revision or data["forms"]:
            ws.save(path, data)
            if project is not None:
                ws.snapshot(root, project)
            revision = ws.current(path)
    elif req["cmd"] != "form-open":
        raise ValueError("Battle forms")
    allowed = {o["action"] for o in options if hero in o["owners"]}
    return dict(pair=data["forms"].get(key, dict(normal=stock(), hdd=stock())), revision=revision,
                options=[o for o in options if o["action"] in allowed], stats=STATS, slots=SLOTS)


def export(assets, bin_dir, data, folder):
    from editor import package, cli
    validate(data, list(choices(assets)))
    if not data["forms"]:
        raise ValueError("Empty battle forms")
    adapter = "local.svs.studio.combatforms"
    module = package(folder, adapter, "1.2.0", [], {
        "StudioCombatForms/StudioCombatForms.dll": (Path(bin_dir)/"Editor/StudioCombatForms.dll").read_bytes()})
    config = json.dumps(data, sort_keys=True, separators=(",", ":")).encode()
    rules = package(folder, "local.svs.battleforms", "1.2.0", [(adapter, ">=1.2.0 <2.0.0")],
                    {"StudioCombatForms/forms.json": config})
    cli(bin_dir, "verify", module, rules)
    return module, rules

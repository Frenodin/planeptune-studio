"""Source-native processor catalogue. A donor socket is not a promise of SvS compatibility."""
from collections import defaultdict
from pathlib import Path
from editor_text import tr

ISM = {1, 2, 3, 5, 15, 16, 17}
SWITCH = {18, 19}
KINDS = {6: "head", 7: "arm", 8: "hip", 9: "wing", 10: "foot"}


def entry(pid, player, ident, kind, side, socket, mesh, texture="", archive="", node=""):
    from donor_people import display
    return dict(hero=int(pid), name=display(player), alias=player, item=ident, kind=kind,
                side=side, socket=socket, mesh=mesh, texture=texture, archive=archive, node=node)


def stock(game, issues):
    from catalog import game_assets
    from look_editor import target_for
    from fitting import socket_name
    names = ("Neptune", "Noire", "Blanc", "Vert", "Nepgear", "Uni", "Rom", "Ram")
    with game_assets(game) as assets:
        attaches = {a["id_"]: a for a in assets.rows("DbAttach")[1]}
        for h in assets.rows("DbCharaPlayer")[1]:
            pid = h["id_"]
            if pid not in range(1, 9):
                continue
            model = f"C{h['trans_model_num_']:04}_{h['trans_color_num_']:03}"
            prefab, = assets.character_prefabs[model]
            target, slots = target_for(assets, pid, "HDD", prefab["asset"])
            slots = {s["slot"]: s for s in slots}
            ident = target["attachment"]
            for part in attaches[ident]["parts_"]:
                if not part["model_"]:
                    continue
                key = socket_name(part["locate_"])
                slot = slots.get(key)
                if slot is None or key != "LOC_T01" and not slot.get("side"):
                    issues.append(f"#{pid} · {key} · " + tr("Нет префаба или однозначной стороны.", "No prefab or ambiguous side."))
                    continue
                yield entry(pid, names[pid-1], ident, unity_kind(key), slot.get("side", 0),
                            key, slot["asset"], archive="DbAttach", node=slot["parent"])


def unity_kind(key):
    return {"LOC_T01":"head", "LOC_T02":"arm", "LOC_T03":"arm",
            "LOC_T04":"hip", "LOC_T05":"hip", "LOC_T06":"foot",
            "LOC_T07":"foot", "LOC_T08":"wing", "LOC_T09":"wing"}.get(key)


def unity(source, person, issues):
    from switch_gear import outfit
    from model_preview import np, local_matrix
    form = person["forms"]["hdd"]
    slots = defaultdict(list)

    def visit(t, parent):
        obj = t.m_GameObject.read()
        if not obj.m_IsActive:
            return
        name = obj.m_Name
        matrix = parent @ local_matrix(t)
        if name.startswith("LOC_T"):
            slots[name].append(matrix[0, 3])
        for child in t.m_Children:
            visit(child.read(), matrix)

    pid = person["playerId"]
    env = source.open(form["mesh"])
    prefab, = (r for k,r in env.container.items() if k == source.container_key(form["mesh"]) and r.type.name == "GameObject")
    root, = (c.component.read() for c in prefab.read().m_Component if c.component.type.name == "Transform")
    visit(root, np.eye(4))
    for group, item in outfit(source, pid, "hdd").items():
        if not group.startswith("processor"):
            continue
        for part in item["parts"]:
            key = part["socket"]
            kind = unity_kind(key) if source.game == 18 else {
                "processor_head":"head", "processor_arm":"arm", "processor_leg":"foot",
                "processor_waist":"hip", "processor_back":"wing"}.get(group)
            if not kind or len(slots[key]) != 1 or (kind != "head" and abs(slots[key][0]) < 1e-6):
                issues.append(f"#{pid} · {key} · " + tr("Крепление или сторона не подтверждены.", "Unconfirmed mount or side."))
                continue
            side = 0 if kind == "head" else (1 if slots[key][0] > 0 else -1)
            yield entry(pid, person["player"], item["id"], kind, side, key, part["mesh"],
                        archive="DbAttach", node=part["prefab"])


def ism(source, person, issues, table):
    from donor_sets import PROCESSOR
    from rebirth_ism import parse
    n = source.game
    pid = person["playerId"]
    form = person["forms"]["hdd"]
    archive = "GAME2" if n == 17 else "game"
    records = person.get("processor", form.get("modules", []))

    def resolve(path):
        if table is None:
            row = source.choose(path, form.get("meshArchive"))
            if row.size <= 100:
                raise ValueError(path)
            return row.archive, row.name
        original, size = table[path.lower()]
        if size <= 100:
            raise ValueError(path)
        return archive, original

    if table is None:
        raw = source.read(source.choose(form["mesh"], form.get("meshArchive")))
    else:
        raw = source.read(archive, table[form["mesh"].lower()][0])
    bones = parse(raw, ps3=n if n in (15, 16) else 0, reverse=n == 17)["bones"]
    for item in records:
        code = item["kind"]
        if code not in KINDS:
            continue
        stem, parts = PROCESSOR[code]
        for file, mount in parts:
            path = item["folder"] + file + ".ism2"
            texture = item["textureRoot"] + stem + "_c.tid"
            if mount not in bones and mount in ("L_elbow", "R_elbow"):
                mount = mount[0] + "_arm_02"
            if bones.count(mount) != 1:
                issues.append(f"#{pid} · {mount} · " + tr("Нет единственного крепления.", "Missing or ambiguous mount."))
                continue
            try:
                pack, mesh = resolve(path)
                tex_pack, tex = resolve(texture)
            except (ValueError, KeyError) as exc:
                issues.append(f"#{pid} · " + tr("Нет однозначной модели или текстуры · ", "Missing or ambiguous mesh or texture · ") + str(exc).split(":")[0].strip("'"))
                continue
            side = 0 if code == 6 else (-1 if file.startswith("l_") or file.endswith("_l") else 1)
            yield entry(pid, person["player"], item["id"], KINDS[code], side, mount, mesh,
                        tex if pack == tex_pack else tex_pack + "/" + tex, pack, item["name"])


def catalogue(game, bin_dir, req):
    n = req["source"]
    issues, rows = [], []
    if n == 0:
        rows.extend(stock(game, issues))
    elif n not in ISM | SWITCH:
        issues.append(tr("Связи отдельных деталей HDD с креплениями в этой игре пока не подтверждены.",
                         "Individual HDD parts and their sockets have not been verified for this game."))
    elif not req.get("folder") or not Path(req["folder"]).is_dir():
        issues.append(tr("Укажите папку этой игры в настройках импорта.", "Set this game's folder in import settings."))
    else:
        from rebirth_build import open_donor
        from donor_sets import players
        source = open_donor(dict(game=n, folder=req["folder"]), bin_dir)
        table = None
        if n in (15,16,17):
            files = source.table("GAME2" if n == 17 else "game")
            table = {k.lower():(k,v[-1]) for k,v in files.items()}
        for p in players(source):
            if "hdd" not in p["forms"]:
                continue
            try:
                batch = list(unity(source, p, issues) if n in SWITCH else ism(source, p, issues, table))
            except (KeyError, ValueError, OSError) as exc:
                issues.append(f'#{p["playerId"]} · {exc}')
                continue
            rows.extend(batch)
            if not batch:
                issues.append(f'#{p["playerId"]} · ' + tr("Нет подтверждённых деталей.", "No verified parts."))
    return dict(processors=rows, issues=issues, resources=[])

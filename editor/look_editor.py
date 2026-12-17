"""Versioned HDD looks. Persist references and local edits, never stock meshes."""
from collections import defaultdict
import json
import math
from pathlib import Path
import re

from catalog import game_assets
from editor_text import tr
from fitting import attachment_parts
from stand import BUILD
import workspace as ws


def path_for(root, key):
    if (not isinstance(key, str) or not re.fullmatch(r"[a-z][a-z0-9_-]{0,47}", key)
            or re.fullmatch(r"con|aux|nul|prn|(?:com|lpt)[0-9]", key)):
        raise ValueError(tr("Ключ облика · 1–48 символов a–z, 0–9, _ и -, начните с буквы.",
                            "Look ID · 1–48 characters a–z, 0–9, _ and -, start with a letter."))
    return ws.safe(root, f"Looks/{key}.svslook.json")


def target_for(a, hero, form, prefab):
    from model_preview import prefab_transform, local_matrix
    if type(hero) is not int or form != "HDD":
        raise ValueError(tr("Для NEXT нужен отдельный префаб и собственные крепления. Штатная HDD не подходит.",
                            "NEXT requires a separate prefab and its own mounts. Stock HDD cannot be used."))
    h = next((h for h in a.rows("DbCharaPlayer")[1] if h["id_"] == hero), None)
    if not h or (h["trans_model_num_"], h["trans_color_num_"]) == (h["base_model_num_"], h["base_color_num_"]):
        raise ValueError(tr("У героя нет отдельной формы HDD.", "This hero has no separate HDD form."))
    model = f"C{h['trans_model_num_']:04}_{h['trans_color_num_']:03}"
    if prefab not in [p["asset"] for p in a.character_prefabs.get(model, ())]:
        raise ValueError(tr("Префаб не соответствует герою и форме.", "Prefab does not match the hero and form."))
    nodes, paths, renderers, matrices = [], defaultdict(list), set(), {}

    def visit(t, parent):
        obj = t.m_GameObject.read()
        if not obj.m_IsActive:
            return
        path = (parent + "/" + obj.m_Name).strip("/") if parent is not None else ""
        paths[obj.m_Name].append(path)
        local = local_matrix(t)
        matrices[path] = matrices[parent] @ local if parent is not None else local
        nodes.append((path, local_matrix(t).round(7).reshape(-1).tolist()))
        if any(c.component.type.name in ("SkinnedMeshRenderer", "MeshRenderer") for c in obj.m_Component):
            renderers.add(obj.m_Name)
        for link in t.m_Children:
            visit(link.read(), path)
    visit(prefab_transform(a, prefab), None)
    attach = h["trans_parts_attach_"]
    target = dict(hero=hero, form=form, model=model, prefab=prefab, attachment=attach,
                  skeleton=ws.fingerprint(json.dumps(sorted(nodes), allow_nan=False).encode()))
    slots = []
    for k in ("body", "face", "hair"):
        names = renderers.intersection({k, k+"_model", k+"_model_"+k+"_model"})
        if len(names) == 1:
            name = names.pop()
            if len(paths[name]) == 1:
                slots.append(dict(slot=k, parent=paths[name][0], asset=prefab))
    fittings = {r["id_"]: r for r in a.rows("DbAttach")[1]}
    for part in attachment_parts(fittings, a.equipment_models, attach, h["trans_parts_color_"]):
        slot = part["socket"]
        if not paths[slot] and slot in ("LOC_T10", "LOC_T11", "LOC_T12"):
            continue
        if len(paths[slot]) != 1 or any(s["slot"] == slot for s in slots):
            raise ValueError(f"{model} · {slot} · " + tr("Нет однозначной привязки.", "Ambiguous or missing binding."))
        slots.append(dict(slot=slot, parent=paths[slot][0], asset=part["asset"]))
    for key, bone in (("body","Character1_Spine2"), ("gloveR","Character1_RightHand"), ("gloveL","Character1_LeftHand")):
        if len(paths[bone]) != 1:
            continue
        if key == "body":
            slot = next((s for s in slots if s["slot"] == "body"), None)
            if not slot:
                continue
        else:
            slot = dict(slot=key, parent=paths[bone][0], asset=prefab)
            slots.append(slot)
        slot.update(bone=bone, rest=matrices[paths[bone][0]].reshape(-1).tolist())
    by_id = {s["slot"]: s for s in slots}
    for left, right in (("LOC_T02","LOC_T03"),("LOC_T04","LOC_T05"),("LOC_T06","LOC_T07"),
                        ("LOC_T08","LOC_T09"),("gloveR","gloveL")):
        if left in by_id and right in by_id:
            a1, a2 = by_id[left], by_id[right]
            x1, x2 = (matrices[s["parent"]][0,3] for s in (a1, a2))
            if x1*x2 < 0:
                a1.update(pair=right,side=1 if x1>0 else -1)
                a2.update(pair=left,side=1 if x2>0 else -1)
    return target, slots


def inspect_part(raw, address=None):
    """Only self-contained rigid decorations are mounted directly on processor sockets."""
    from model_preview import assembled, prefab_transform
    import UnityPy
    if not raw.startswith(b"UnityFS\0") or len(raw) > 64*1024**2:
        raise ValueError(tr("Нужен пакет UnityFS до 64 МБ.", "Expected a UnityFS bundle up to 64 MB."))
    env = UnityPy.load(raw)
    kinds = [o.type.name for o in env.objects]
    if kinds.count("AssetBundle") != 1 or {"MonoScript", "MonoBehaviour"} & set(kinds):
        raise ValueError(tr("Нужен один пакет без скриптов.", "Supply one script-free bundle."))
    choices = sorted(k for k in env.container if k.endswith(".prefab"))
    if address is None and len(choices) == 1:
        address = choices[0]
    if address not in choices or not address.startswith("assets/") or ".." in address or "\\" in address:
        raise ValueError(tr("Укажите адрес префаба из пакета", "Choose a prefab address") + " · " + ", ".join(choices[:12]))
    ptr = env.container[address]
    if int(ptr.assetsfile.target_platform) != 19 or not str(ptr.assetsfile.unity_version).startswith("2021.2."):
        raise ValueError("Unity 2021.2 · Windows x64")

    class Library:
        def asset(self, name, kind):
            return {}, env.container[name]

    library = Library()
    stack, seen = [prefab_transform(library, address)], set()
    while stack:
        node = stack.pop()
        if node.m_GameObject.path_id in seen or len(seen) > 2048:
            raise ValueError("Transform")
        seen.add(node.m_GameObject.path_id)
        for c in node.m_GameObject.read().m_Component:
            if c.component.type.name not in ("Transform", "MeshRenderer", "MeshFilter", "SkinnedMeshRenderer"):
                raise ValueError(address + " · " + c.component.type.name)
            if c.component.type.name == "SkinnedMeshRenderer":
                # The Studio single-bone seed is rigid only for an identity child and bind pose.
                from model_preview import local_matrix, np
                skin = c.component.read()
                if len(skin.m_Bones) != 1 or skin.m_Bones[0].file_id:
                    raise ValueError(address + " · rigid")
                bone = skin.m_Bones[0].read()
                binds = skin.m_Mesh.read().m_BindPose
                if (bone.m_Father.file_id or not bone.m_Father.path_id
                        or bone.m_Father.read().m_GameObject.path_id != node.m_GameObject.path_id
                        or len(binds) != 1 or not np.allclose(local_matrix(bone), np.eye(4))
                        or not np.allclose([[getattr(binds[0], f"e{i}{j}") for j in range(4)] for i in range(4)], np.eye(4))):
                    raise ValueError(address + " · bind pose")
            if c.component.type.name in ("MeshRenderer", "SkinnedMeshRenderer"):
                materials = c.component.read().m_Materials
                if not materials or any(not ref.path_id or ref.file_id for ref in materials):
                    raise ValueError(address + " · Material")
        stack.extend(child.read() for child in node.m_Children)
    scene = assembled(library, address, [])
    return dict(sha=ws.fingerprint(raw), address=address, size=len(raw), scene=scene,
                materials=kinds.count("Material"), textures=kinds.count("Texture2D"))


def resource(root, digest):
    if not isinstance(digest, str) or not ws.HEX.fullmatch(digest):
        raise ValueError("SHA-256")
    return ws.safe(root, "Looks/Assets/" + digest + ".bundle")


def vector(value, n, low, high):
    return isinstance(value, list) and len(value) == n and all(
        type(x) in (float, int) and low <= x <= high and math.isfinite(x) for x in value)


def resolve_processor(assets, target, slots, donor, key, cache):
    """Match the rigid processor on the same anatomical side of a compatible rig."""
    from processor_library import unity_kind
    from model_preview import prefab_transform
    if type(donor) is not int or donor not in range(1,9) or donor == target["hero"] or not unity_kind(key):
        raise ValueError(tr("Выберите процессор другой героини SvS.", "Choose another SvS hero's processor."))
    if donor not in cache:
        prefab, = assets.character_prefabs[f"C0{donor}10_001"]
        cache[donor] = target_for(assets, donor, "HDD", prefab["asset"])
    origin, parts = cache[donor]
    src, = (s for s in parts if s["slot"] == key)
    side = src.get("side", 0)
    match = [s for s in slots if unity_kind(s["slot"]) == unity_kind(key) and s.get("side",0) == side]
    if len(match) != 1 or (not side and key != "LOC_T01"):
        raise ValueError(tr("Не удалось определить сторону крепления.", "Ambiguous mount side."))
    dest = match[0]
    source_chain = src["parent"].split("/")[1:-1]
    target_chain = dest["parent"].split("/")[1:-1]
    if not source_chain or source_chain != target_chain:
        raise ValueError(tr("Разные цепочки костей", "Different bone chains") + " · " +
                         "/".join(source_chain) + " → " + "/".join(target_chain))
    mesh = src["asset"]
    model = Path(mesh).stem
    if not re.fullmatch(r"A[0-9]{4}_001", model) or mesh != f"Assets/Project/AppData/Game/Model/Attach/{model[:5]}/Prefab/{model}.prefab":
        raise ValueError("DbAttach · " + mesh)
    stack, count = [prefab_transform(assets, mesh)], 0
    while stack:
        node = stack.pop()
        obj = node.m_GameObject.read()
        for link in obj.m_Component:
            kind = link.component.type.name
            if kind not in ("Transform", "MeshRenderer", "MeshFilter"):
                raise ValueError(mesh + " · " + kind)
            if kind == "MeshRenderer" and link.component.read().m_Enabled:
                count += 1
        stack.extend(child.read() for child in node.m_Children)
    if not count:
        raise ValueError("MeshRenderer · " + mesh)
    address = f"svs.processor/{donor}/{key}/{model}/{origin['skeleton']}"
    return dest["slot"], address, mesh


def processor_preview(assets, address, mesh):
    from model_preview import assembled
    return dict(address=address, scene=assembled(assets,mesh,[],processor=True), size=0, materials=0, textures=0)


def check_transition(t):
    def bounded(x, lo, hi):
        return type(x) is int and lo <= x <= hi
    if (not isinstance(t, dict) or set(t) != {"ms", "count", "color", "shape", "keys"}
            or not bounded(t["ms"], 400, 3000) or not bounded(t["count"], 4, 24)
            or not isinstance(t["color"], str) or not re.fullmatch(r"[a-fA-F0-9]{6}", t["color"])
            or t["shape"] not in ("halo", "petals", "nova", "none")
            or not isinstance(t["keys"], list) or not 1 <= len(t["keys"]) <= 12):
        raise ValueError(tr("Проверьте параметры превращения HDD.", "Check HDD transition settings."))
    last = 0
    for i, key in enumerate(t["keys"], 1):
        limits = [(last+1, 99), (0, 65), (-180, 180), (40, 180), (0, 230), (-720, 720)]
        if (not isinstance(key, list) or len(key) != len(limits)
                or not all(bounded(x, lo, hi) for x, (lo, hi) in zip(key, limits))):
            raise ValueError(tr("Проверьте кадр превращения №", "Check transition key #")+str(i))
        last = key[0]


def checked(root, path, data, target, slots, assets=None, *, preview=False):
    if (not isinstance(data, dict) or type(data.get("format")) is not int or data["format"] != 1
            or data.get("build") != BUILD or path != path_for(root, data["id"])
            or data.get("target") != target or type(data["target"]["hero"]) is not int
            or type(data["target"]["attachment"]) is not int
            or set(data) - {"transition"} != {"format", "build", "target", "id", "ru", "en", "parts", "marks"}):
        raise ValueError(tr("Проверьте версию, героя, форму, DbAttach и скелет.",
                            "Check version, hero, form, DbAttach and skeleton."))
    if "transition" in data:
        check_transition(data["transition"])
    for name in (data["ru"], data["en"]):
        if not isinstance(name, str) or not 1 <= len(name.strip()) <= len(name) <= 80:
            raise ValueError(tr("Введите названия RU и EN до 80 символов.", "Enter RU and EN names up to 80 characters."))
    if not isinstance(data["parts"], list) or not isinstance(data["marks"], list) or len(data["marks"]) > 256:
        raise ValueError("Parts / 256 marks")
    known = {s["slot"]: s for s in slots}
    resources, used, donors = {}, set(), {}
    for part in data["parts"]:
        slot = part["slot"]
        if slot not in known or slot in used:
            raise ValueError(str(slot) + " · " + tr("Нельзя менять эту деталь.", "Cannot edit this part."))
        used.add(slot)
        if part["mode"] == "style":
            from look_head import validate
            validate(part)
            continue
        extra = slot in ("body", "gloveR", "gloveL")
        if extra and (not known[slot].get("bone") or part["mode"] != "replace" or part.get("socket") != slot
                      or (slot == "body" and part.get("address") != "studio.prism")):
            raise ValueError(slot + " · " + tr("Нужна совместимая замена.", "Compatible replacement required."))
        if part["mode"] == "hide":
            if set(part) != {"mode", "slot"}:
                raise ValueError(slot)
            continue
        if not extra and (part["mode"] != "replace" or not slot.startswith("LOC_T") or part.get("socket") not in known or not part["socket"].startswith("LOC_T")):
            raise ValueError(slot + " · " + str(part.get("socket")) + " · " + tr("Проверьте крепление.", "Check socket."))
        if (not vector(part["offset"], 3, -5, 5) or not vector(part["rotation"], 3, -360, 360)
                or not vector(part["scale"], 3, .01, 10)):
            raise ValueError(slot + " · " + tr("Смещение ±5 м, поворот ±360°, масштаб 0,01–10.",
                                                "Offset ±5 m, rotation ±360°, scale 0.01–10."))
        fields = {"mode", "slot", "socket", "offset", "rotation", "scale", "address"}
        if extra and part["address"] == "stock":
            raise ValueError(slot)
        glow_mesh = known[slot]["asset"] if part["address"] == "stock" else None
        if part["address"].startswith("svs.processor/"):
            pieces = part["address"].split("/")
            if len(pieces) != 5 or pieces[1] not in tuple("12345678") or assets is None:
                raise ValueError("SvS · DbAttach")
            dest, expected, mesh = resolve_processor(assets, target, slots, int(pieces[1]), pieces[2], donors)
            glow_mesh = mesh
            if part["address"] != expected or dest != slot or part["socket"] != dest:
                raise ValueError(tr("Проверьте исходную модель, скелет и сторону детали.",
                                    "Check source model, skeleton and part side."))
            if preview:
                resources[expected] = processor_preview(assets, expected, mesh)
        elif part["address"] not in ("marker.diamond", "stock", "studio.prism"):
            fields.add("sha")
            digest = part["sha"]
            ref = (digest, part["address"])
            if ref not in resources:
                file = resource(root, digest)
                if file.stat().st_size > 64*1024**2:
                    raise ValueError(slot + " · 64 MB")
                raw = file.read_bytes()
                if ws.fingerprint(raw) != digest:
                    raise ValueError(slot + " · SHA-256")
                resources[ref] = inspect_part(raw, part["address"])
        if "glow" in part:
            from look_glow import check
            check(assets, part, glow_mesh)
            fields.add("glow")
        if set(part) != fields:
            raise ValueError(slot + " · " + tr("Лишние поля.", "Unexpected fields."))
    for mark in data["marks"]:
        if (set(mark) != {"slot", "clip", "seconds", "camera", "note"}
                or mark["slot"] not in known or not isinstance(mark["clip"], str) or len(mark["clip"]) > 512
                or not isinstance(mark["note"], str) or not 1 <= len(mark["note"].strip()) <= len(mark["note"]) <= 200
                or not vector([mark["seconds"]], 1, 0, 36000) or not vector(mark["camera"], 4, -180, 180)
                or not -85 <= mark["camera"][1] <= 85 or not .45 <= mark["camera"][2] <= 3
                or mark["camera"][3] not in (0, 1, 2)):
            raise ValueError(tr("Некорректная метка кадра.", "Invalid frame marker."))
    return list(resources.values())


def check_next(root, target, slots, number):
    """Inspect the chosen hero project's actual NEXT payload, independently of stock HDD."""
    from hero_assets import load_rig, derived
    from model_preview import prefab_transform
    if type(number) is not int or not 1 <= number <= 99999:
        raise ValueError("ID")
    file = ws.safe(root, f"Heroes/{number}.svshero.json")
    if not file.is_file():
        raise ValueError(tr("Сначала сохраните героя NEXT в этом проекте.", "Save a NEXT hero in this project first."))
    hero = json.loads(file.read_bytes())
    if (hero.get("id") != number or hero.get("build") != BUILD or hero.get("prototype") != target["hero"]
            or not hero.get("nextRig") or not hero.get("hddRig")):
        raise ValueError(tr("Проверьте прототип, сборку и наличие двух отдельных форм HDD и NEXT.",
                            "Check the prototype, build and separate HDD and NEXT forms."))
    nxt, hdd = hero["nextRig"], hero["hddRig"]
    if (nxt["sha"], nxt["address"]) == (hdd["sha"], hdd["address"]):
        raise ValueError(tr("NEXT повторяет префаб HDD.", "NEXT duplicates the HDD prefab."))
    for form in (hdd, nxt):
        if not ws.HEX.fullmatch(form["sha"]):
            raise ValueError("SHA-256")
        src = ws.safe(root, "Heroes/Assets/" + form["sha"] + ".bundle")
        if ws.current(src) != form["sha"]:
            raise ValueError("SHA-256 · " + src.name)
    if any(nxt.get(k) for k in ("joints", "painted", "shape", "colors")):
        _, (library, report) = derived(file.parent, nxt)
    else:
        library, report = load_rig(file.parent, nxt["sha"])
    if nxt["address"] not in report["compatibility"]:
        raise ValueError("NEXT · prefab")
    paths = defaultdict(list)

    def scan(t, parent):
        obj = t.m_GameObject.read()
        if not obj.m_IsActive:
            return
        path = (parent + "/" + obj.m_Name).strip("/") if parent is not None else ""
        paths[obj.m_Name].append(path)
        for child in t.m_Children:
            scan(child.read(), path)
    scan(prefab_transform(library, nxt["address"]), None)
    expected = [s for s in slots if s["slot"].startswith("LOC_T")]
    missing = [s["slot"] for s in expected if paths[s["slot"]] != [s["parent"]]]
    return dict(address=nxt["address"], missing=missing, total=len(expected), sha=nxt["sha"])


def command(game, root, project, req):
    cmd = req["cmd"]
    if cmd == "look-import":
        from resource_pool import publish
        source = Path(req["path"])
        if not source.is_file() or source.stat().st_size > 64*1024**2:
            raise ValueError("64 MB")
        raw = source.read_bytes()
        part = inspect_part(raw, req.get("address") or None)
        added = publish(resource(root, part["sha"]), raw)
        return dict(resources=[part], added=added)
    if cmd not in ("look-open", "look-save", "look-check", "look-next", "look-borrow"):
        raise ValueError(cmd)
    path = path_for(root, req["id"])
    with game_assets(game) as a:
        target, slots = target_for(a, req["hero"], req["form"], req["prefab"])
        if cmd == "look-borrow":
            dest, address, mesh = resolve_processor(a, target, slots, req["donor"], req["socket"], {})
            if mesh != req["mesh"] or req["skeleton"] != target["skeleton"]:
                raise ValueError(tr("Обновите библиотеку.", "Refresh the library."))
            return dict(destination=dest, resources=[processor_preview(a, address, mesh)])
        return document(a, root, project, req, target, slots, path)


def document(assets, root, project, req, target, slots, path):
    cmd = req["cmd"]
    if cmd == "look-next":
        return dict(probe=check_next(root, target, slots, req["number"]), resources=[])
    revision = ws.current(path)
    if cmd == "look-open":
        if revision is None:
            data = dict(format=1, build=BUILD, id=req["id"], target=target, parts=[], marks=[],
                        ru="Облик HDD №" + str(target["hero"]), en="HDD look #" + str(target["hero"]))
        else:
            raw = path.read_bytes()
            if ws.fingerprint(raw) != revision:
                raise ValueError(tr("Откройте облик заново.", "Reopen the look."))
            data = json.loads(raw)
    else:
        data = req["data"]
    resources = checked(root, path, data, target, slots, assets, preview=cmd != "look-save")
    if cmd == "look-save":
        if "expected" not in req or revision != req["expected"] or ws.current(path) != revision:
            raise ValueError(tr("Облик изменён в другом окне. Откройте его заново.",
                                "Look changed in another window. Reopen it."))
        if project is not None:
            ws.snapshot(root, project)
        ws.save(path, data)
        if project is not None:
            ws.snapshot(root, project)
        revision = ws.current(path)
    candidates = []
    for file in sorted((root/"Heroes").glob("*.svshero.json")):
        if not re.fullmatch(r"[1-9][0-9]{0,4}", file.name.split(".")[0]):
            continue
        try:
            h = json.loads(ws.safe(root, "Heroes/" + file.name).read_bytes())
            if (isinstance(h, dict) and h.get("prototype") == target["hero"] and h.get("nextRig")
                    and str(h.get("id")) == file.name.split(".")[0]):
                candidates.append(int(h["id"]))
        except (ValueError, OSError):
            continue
    result = dict(data=data, slots=slots, resources=resources, revision=revision, path=str(path), candidates=candidates)
    if cmd == "look-open" and any(s["slot"]=="hair" for s in slots):
        from look_head import hair_rig
        result["hairRig"] = hair_rig(assets, target, slots)
    return result

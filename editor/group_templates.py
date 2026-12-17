"""Shared transforms for named groups in the current project's map drafts."""
import json
import math
import re
import uuid

import workspace as ws
from editor_text import tr
from map_export import read_pose, unique

FIELDS = ("x", "y", "z", "angle", "scale")
DEFAULT = dict(x=0, y=0, z=0, angle=0, scale=1)


def parameters(values):
    result = {k: values[k] for k in FIELDS}
    read_pose("XYZ", dict(result, px=0, py=0, pz=0))
    return result


def same(a, b):
    return math.isclose(a, b, rel_tol=1e-12, abs_tol=1e-9)


def placed(link, values):
    """Always use the original pivot and transforms, never accumulate rounding."""
    starts = link["starts"]
    cx, cy, cz = (math.fsum(r["p"+k]+r[k] for r in starts)/len(starts) for k in "xyz")
    angle, scale = values["angle"], values["scale"]
    a = math.radians(angle)
    c, s = math.cos(a), math.sin(a)
    for r in starts:
        x, y, z = (r["p"+k]+r[k]-center for k, center in zip("xyz", (cx, cy, cz)))
        yaw = math.fmod(r["angle"]+angle, 360)
        yield dict(x=r["x"]+values["x"]+scale*(x*c+z*s)-x,
                   y=r["y"]+values["y"]+(scale-1)*y,
                   z=r["z"]+values["z"]+scale*(z*c-x*s)-z,
                   angle=yaw, scale=r["scale"]*scale)


def inventory(root, doc):
    maps, rows, patterns = {}, {}, {}
    for key, path in ws.documents(root):
        if not re.fullmatch(r"Maps/[0-9]+\.svsmap\.json", key):
            continue
        raw = path.read_bytes()
        if ws.fingerprint(raw) != doc["files"].get(key):
            raise ValueError(tr("Карта изменилась. Обновите проект.", "Map changed. Refresh the project."))
        data = json.loads(raw, object_pairs_hook=unique)
        if (data.get("format") != 1 or data.get("build") != ws.BUILD
                or key != f'Maps/{data["map"]}.svsmap.json' or not isinstance(data.get("changes"), dict)):
            raise ValueError(key)
        maps[key] = data
        links = data.get("groupTemplates", {})
        groups = data.get("groups", {})
        for name in sorted(groups.keys() | links.keys()):
            members = groups.get(name, [])
            if len(set(members)) != len(members) or not all(isinstance(k, str) and k for k in members):
                raise ValueError(name)
            link = links.get(name)
            pattern = None
            if link is not None:
                pattern = link["id"]
                if not re.fullmatch("[0-9a-f]{32}", pattern):
                    raise ValueError(name)
                info = dict(id=pattern, title=link["title"], **parameters(link))
                if pattern not in patterns:
                    patterns[pattern] = info
                elif patterns[pattern] != info:
                    patterns[pattern]["conflict"] = True
            ref = str(data["map"])+"/"+name
            title = f'#{data["map"]}  ·  {name}  ({len(members)})'
            if link:
                title += "   →   "+link["title"]
            rows[ref] = dict(ref=ref, title=title, template=pattern, path=key, name=name, members=members)
    if any(k not in maps for k in doc["files"] if re.fullmatch(r"Maps/[0-9]+\.svsmap\.json", k)):
        raise ValueError(tr("Карта недоступна. Обновите список.", "Map missing. Refresh groups."))
    return maps, rows, patterns


def original(data, key):
    pose = data["changes"].get(key)
    if pose is None:
        origin = data.get("groupOrigins", {}).get(key)
        if not origin:
            raise ValueError(tr("Откройте группу в 3D и нажмите «Выделить», затем «+ Выделенное». ",
                                "Open this group in 3D, click Select and then + Selection. ")+key)
        pose = dict(DEFAULT, **{k: origin[k] for k in ("px","py","pz","name")})
    read_pose(key, pose)
    return pose.copy()


def caption(field):
    return {"angle": tr("поворот", "yaw"), "scale": tr("масштаб", "scale")}.get(field, field.upper())


def transform(data, row, values, lines):
    link = data["groupTemplates"][row["name"]]
    keys = row["members"]
    if not keys or keys != link["members"] or len(keys) != len(link["starts"]):
        raise ValueError(tr("Состав изменился. Разорвите связь. ", "Group changed. Unlink it first. ")+row["title"])
    for key, start in zip(keys, link["starts"]):
        read_pose(key, start)
        if key in data.get("removed", {}):
            raise ValueError(key)
    lines.append(row["title"])
    overrides = link.setdefault("overrides", {})
    for key, old, new, start in zip(keys, placed(link, link), placed(link, values), link["starts"]):
        pose = data["changes"].get(key)
        if pose is None:
            pose = dict(DEFAULT, **{k: start[k] for k in ("px","py","pz","name")})
        read_pose(key, pose)
        edits, keep = [], []
        # Coinciding with a later template value must not erase a local edit.
        fields = set(overrides.get(key, []))
        for field in FIELDS:
            if field in fields or not same(pose[field], old[field]):
                fields.add(field)
                keep.append(f'{caption(field)}={pose[field]:.7g}')
            elif not same(pose[field], new[field]):
                edits.append(f'{caption(field)} {pose[field]:.7g} → {new[field]:.7g}')
                pose[field] = new[field]
        read_pose(key, pose)
        if fields:
            overrides[key] = sorted(fields)
        if edits:
            data["changes"][key] = pose
        tag = key[:12] if key.startswith("new/") else key
        lines.append("    "+(pose.get("name") or key)+("  ·  "+tag if pose.get("name") else ""))
        if edits:
            lines.append("       "+", ".join(edits))
        if keep:
            lines.append(tr("       Сохранить местные правки · ", "       Keep local edits · ")+", ".join(keep))
    link.update(values)


def plan(maps, rows, patterns, req):
    action = req["action"]
    lines, paths = [], set()
    if action == "update":
        template = patterns[req["pattern"]]
        values = parameters(req["values"])
        if values == parameters(template):
            raise ValueError(tr("Параметры не изменились.", "No parameter changes."))
        if template.get("conflict"):
            raise ValueError(tr("Разные версии шаблона. Разорвите лишние связи.", "Template versions differ. Unlink conflicting groups."))
        for row in rows.values():
            if row["template"] == template["id"]:
                transform(maps[row["path"]], row, values, lines)
                paths.add(row["path"])
    else:
        row = rows[req["group"]]
        name, keys = row["name"], row["members"]
        data = maps[row["path"]]
        paths.add(row["path"])
        links = data.setdefault("groupTemplates", {})
        if action == "unlink":
            del links[name]
            lines.append(tr("Разорвать связь и оставить объекты на месте · ", "Unlink and keep transforms · ")+row["title"])
        elif action in ("create", "bind"):
            if not keys or name in links or any(set(keys).intersection(v["members"]) for v in links.values()):
                raise ValueError(tr("Участник уже связан с шаблоном.", "A member is already linked."))
            if action == "create":
                title = req["title"].strip()
                if not 1 <= len(title) <= 80 or not title.isprintable() or any(
                        title.casefold()==r["title"].casefold() for r in patterns.values()):
                    raise ValueError(tr("Укажите уникальное имя шаблона.", "Enter a unique template name."))
                template = dict(DEFAULT, id=uuid.uuid5(uuid.UUID(req["key"]), req["revision"]+title).hex, title=title)
            else:
                template = patterns[req["pattern"]]
                if template.get("conflict"):
                    raise ValueError(template["title"])
            links[name] = dict(DEFAULT, id=template["id"], title=template["title"], members=keys,
                               starts=[original(data, k) for k in keys])
            lines.append(tr("Связать с шаблоном · ", "Link to template · ")+template["title"])
            transform(data, row, parameters(template), lines)
        else:
            raise ValueError(action)
    changes = {k: json.dumps(maps[k], ensure_ascii=False, allow_nan=False, separators=(",",":")).encode()
               for k in sorted(paths)}
    if any(len(raw.decode("utf8").encode("utf-16-le")) > 2*2097152 for raw in changes.values()):
        raise ValueError(tr("Карта превышает лимит 3D-редактора.", "Map exceeds the 3D editor limit."))
    return lines, changes


def run(root, doc, request):
    maps, rows, patterns = inventory(root, doc)
    result = {}
    if request["cmd"] != "groups-list":
        if request.get("key") != doc["id"] or request.get("revision") != ws.revision(doc):
            raise ValueError(tr("Обновите список групп.", "Refresh groups."))
        lines, changes = plan(maps, rows, patterns, request)
        ticket = ws.fingerprint(json.dumps([doc["id"], ws.revision(doc),
                    {k: ws.fingerprint(v) for k,v in changes.items()}], sort_keys=True).encode())
        if request["cmd"] == "groups-preview":
            result.update(groupTicket=ticket, groupPlan=lines)
        elif request["cmd"] == "groups-apply" and ticket == request.get("groupTicket"):
            ws.publish_batch(root, doc, changes, "groups")
            maps, rows, patterns = inventory(root, doc)
            result.update(groupPlan=[tr("Сохранено. Карт · ", "Saved. Maps · ")+str(len(changes))]+lines)
        else:
            raise ValueError(tr("Повторите просмотр изменений.", "Preview changes again."))
    return dict(result, mapGroups=list(rows.values()), patterns=list(patterns.values()))

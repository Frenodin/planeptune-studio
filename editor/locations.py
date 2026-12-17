"""Editable native encounters, their locators and the surfaces used by the 3D editor."""
import math
import re
from pathlib import PurePosixPath

from catalog import sha
from catalog_names import LOCALIZED, ORIGINAL
from editor_text import tr


def encounters(assets, map_id=None):
    source, battles = assets.rows("DbBattle")
    maps = {d["id_"]: d for d in assets.rows("DbDungeon")[1] if map_id is None or d["id_"] == map_id}
    prefix = "*/Game/Model/Map/"
    paths = {"/".join(PurePosixPath(path).parts[-4:-2]): path for path, in assets.db.execute(
        "select distinct asset from aliases where asset glob ?", (prefix + "*/*/Locator/Locator.asset",))}
    result, locators = [], {}
    for battle in battles:
        dungeon = maps.get(battle["dungeon_id_"])
        if dungeon is None:
            continue
        folder = f"{dungeon['map_category_num_']:04}/{dungeon['map_model_num_']:03}"
        rows = battle["enemy_table_"]["enemy_"]
        stock = [r for r in rows if r["enemy_id_"]]
        if not stock or len(stock) == len(rows) or rows[:len(stock)] != stock or folder not in paths:
            continue
        if folder not in locators:
            _, asset = assets.asset(paths[folder], "MonoBehaviour")
            groups = asset.read_typetree()["map_locator_"]["locator_type_list_"]
            locators[folder] = {r["number_"]: r for group in groups for r in group["locator_type_"] if r["type_enemy_"]}
        loc = locators[folder].get(battle["locate_num_"])
        if loc is None:
            continue
        radius = loc["type_enemy_"][0]["battle_area_radius_"]
        if not math.isfinite(radius) or radius <= 0:
            continue
        result.append(dict(map=dungeon["id_"], battle=battle["id_"], locator=loc["number_"],
                           locatorName=loc["name_"], center=loc["position_"], radius=radius, folder=folder,
                           encounter=source, stock=stock[0], stockRows=stock, slot=len(stock),
                           slots=list(range(len(stock), len(rows))), fieldText=dungeon["field_name_id_"],
                           areaText=dungeon["area_name_id_"]))
    return sorted(result, key=lambda e: (e["map"], e["battle"]))


def named_locations(assets, choices):
    ids = {e[k] for e in choices for k in ("fieldText", "areaText")}
    def labels(path, key):
        _, obj = assets.asset(path, "MonoBehaviour")
        return {r["id_"]: r[key].strip() for r in obj.read_typetree()["datas_"] if r["id_"] in ids}
    ru, en = labels(LOCALIZED, "jpText_"), labels(ORIGINAL, "enText_")
    for e in choices:
        for field, strings in (("name", ru), ("en", en)):
            parts = (strings.get(e["fieldText"]), strings.get(e["areaText"]))
            e[field] = " · ".join(dict.fromkeys(x for x in parts if x)) or str(e["map"])
    return choices


def location_choices(assets):
    return named_locations(assets, encounters(assets))


def editable_maps(assets):
    folders = {"/".join(PurePosixPath(p).parts[-4:-2]) for p, in assets.db.execute(
        "select distinct asset from aliases where asset glob '*/Game/Model/Map/*/*/GuideMap/GuideMapData.asset'")}
    maps = []
    for row in assets.rows("DbDungeon")[1]:
        folder = f"{row['map_category_num_']:04}/{row['map_model_num_']:03}"
        if folder in folders:
            # DbDungeon carries separate themes for regular, special and boss battles.
            maps.append(dict(map=row["id_"], folder=folder, fieldText=row["field_name_id_"],
                             areaText=row["area_name_id_"], bgm=row["battle_bgm_num_"][0]))
    return named_locations(assets, sorted(maps, key=lambda e: e["map"]))


def custom_map(assets, map_id):
    for entry in editable_maps(assets):
        if type(map_id) is int and map_id == entry["map"]:
            return entry
    raise ValueError(tr("У этой локации нет карты расстановки.", "This location has no placement map."))


def patch_revision(asset):
    match = re.search(r"/Patch/(\d+)/", asset)
    return int(match[1]) if match else 0


def source_fields(info):
    return {k: info[k] for k in ("asset", "bundle", "pathID")}


def field_creatures(row, anchor, source):
    pos, q = row["position_"], row["quaternion_"]
    for data in row["type_enemy_"]:
        for variant, (table, layout) in enumerate(zip(data["db_battle_locates_"], data["enemy_set_"], strict=True), 1):
            if not table["ratio_"]:
                continue
            for slot, member in enumerate(table["enemy_"]):
                enemy, pin = member["chara_id_"], member["pin_point_"]
                if not enemy or not 1 <= pin <= len(layout["pin_list_"]):
                    continue
                offset = layout["pin_list_"][pin-1]["position_"]
                # Rotate the locator-local pin into the map's frame (Unity quaternion * vector).
                x, y, z = (offset[k] for k in "xyz")
                a, b, c, w = (q[k] for k in "xyzw")
                tx, ty, tz = 2*(b*z-c*y), 2*(c*x-a*z), 2*(a*y-b*x)
                yield dict(key=f"{anchor}/set/{variant}/{slot}", parent=anchor, kind="field", variant=variant,
                           id=str(enemy), slot=slot, sourceKind="enemy", sourceId=enemy,
                           x=pos["x"]+x+w*tx+b*tz-c*ty, y=pos["y"]+y+w*ty+c*tx-a*tz,
                           z=pos["z"]+z+w*tz+a*ty-b*tx, **source_fields(source))


def map_objects(assets, folder, map_id):
    paths = [row[0] for row in assets.db.execute(
        "select distinct asset from aliases where asset glob ?", ("*/Game/Model/Map/"+folder+"/Locator/Locator.asset",))]
    if not paths:
        return []
    info, asset = assets.asset(max(paths, key=patch_revision), "MonoBehaviour")
    objects, enemy_centers = [], {}
    npc_anchors = {}
    for gi, group in enumerate(asset.read_typetree()["map_locator_"]["locator_type_list_"]):
        for ri, row in enumerate(group["locator_type_"]):
            subtype = next((k[5:-1] for k, v in row.items() if k.startswith("type_") and v), str(group["type_id_"]))
            number, pos = row["number_"], row["position_"]
            options = row.get("type_"+subtype+"_", [])
            model = next((v["model_path_"] for v in options if v.get("model_path_")), None)
            objects.append(dict(key=f"locator/{gi}/{ri}", kind="locator", subtype=subtype, id=str(number),
                                name=row["name_"], model=model, **pos, **source_fields(info)))
            if subtype == "enemy":
                enemy_centers[number] = row
                objects.extend(field_creatures(row, f"locator/{gi}/{ri}", info))
            elif subtype == "npc":
                npc_anchors[number] = (f"locator/{gi}/{ri}", row)
    if npc_anchors:
        layouts, rows = assets.rows("DbNpcLayout")
        npc = {r["id_"]: r for r in assets.rows("DbNpc")[1]}
        chara = {r["id_"]: kind for table, kind in (("DbCharaEnemy", "enemy"), ("DbCharaPlayer", "hero"))
                 for r in assets.rows(table)[1]}
        variants = {}
        for layout in rows:
            if layout["dungeon_id_"] != map_id or layout["locate_"] not in npc_anchors:
                continue
            original = npc.get(layout["npc_id_"], {}).get("database_chara_id_")
            if original not in chara:
                continue
            parent, anchor = npc_anchors[layout["locate_"]]
            variant = variants[parent] = variants.get(parent, 0) + 1
            q = anchor["quaternion_"]
            yaw = math.degrees(math.atan2(2*(q["w"]*q["y"]+q["x"]*q["z"]), 1-2*(q["y"]**2+q["x"]**2))) % 360
            objects.append(dict(key=f"{parent}/npc/{layout['id_']}", kind="resident", parent=parent, variant=variant,
                                id=str(layout["npc_id_"]), sourceId=original, sourceKind=chara[original], yaw=yaw,
                                **anchor["position_"], **source_fields(layouts)))
    table, battles = assets.rows("DbBattle")
    for battle in battles:
        loc = enemy_centers.get(battle["locate_num_"])
        if battle["dungeon_id_"] != map_id or loc is None:
            continue
        identifier, pos = battle["id_"], loc["position_"]
        parent = f"battle/{identifier}"
        objects.append(dict(key=parent, kind="battle", id=str(identifier), name=loc["name_"],
                            radius=loc["type_enemy_"][0]["battle_area_radius_"], **pos, **source_fields(table)))
        for slot, member in enumerate(battle["enemy_table_"]["enemy_"]):
            enemy = member["enemy_id_"]
            if enemy:
                objects.append(dict(key=f"{parent}/{slot}", parent=parent, kind="stock", id=str(enemy), slot=slot,
                                    sourceKind="enemy", sourceId=enemy, x=pos["x"]+member["position_x_"], y=pos["y"],
                                    z=pos["z"]+member["position_z_"], **source_fields(table)))
    return objects


def guide_geometry(assets, folder):
    from model_preview import MeshHandler, np
    if folder in assets.guides:
        return assets.guides[folder]
    source, data = assets.asset(folder + "/GuideMap/GuideMapData.asset", "MonoBehaviour")
    meta = data.read_typetree()
    meshes = []
    for i in range(meta["mesh_count_"]):
        mesh_info, obj = assets.asset(folder + f"/GuideMap/GuideMapMesh{i}.asset", "Mesh")
        mesh = MeshHandler(obj.read())
        mesh.process()
        faces = [t for t in mesh.get_triangles() if len(t)]
        if faces:
            meshes.append((mesh_info, np.asarray(mesh.m_Vertices)[:, [0, 2, 1]], np.vstack(faces)))
    if not meshes:
        raise ValueError(tr("В игровой карте нет поверхности.", "The game map has no ground geometry."))
    assets.guides[folder] = source, meshes
    return assets.guides[folder]


def overview(assets, map_id):
    from model_preview import binary, np
    entry = custom_map(assets, map_id)
    _, meshes = guide_geometry(assets, entry["folder"])
    points = np.vstack([v for _, v, _ in meshes])
    center = (points.min(0) + points.max(0)) / 2
    return dict(map=map_id, battle=0, locator=0, textures={}, center=dict(zip("xyz", center)),
                radius=max(4., max(np.ptp(points, axis=0)[[0, 2]])/2),
                objects=map_objects(assets,entry["folder"],map_id),
                surfaces=[dict(kind="floor", positions=binary(v-center, "<f4"), indices=binary(f, "<i4"),
                               owner=guide_object(info)) for info, v, f in meshes])


def guide_object(info):
    return dict(key="guide/"+info["pathID"], kind="geometry", id=info["pathID"],
                name=PurePosixPath(info["asset"]).stem, **source_fields(info))


def on_ground(meshes, x, y, z, tolerance):
    import numpy as np
    for _, vertices, faces in meshes:
        a, b, c = vertices[faces].transpose(1, 0, 2)
        ab, ac = b-a, c-a
        det = ab[:,0]*ac[:,2] - ab[:,2]*ac[:,0]
        with np.errstate(divide="ignore", invalid="ignore"):
            u = ((x-a[:,0])*ac[:,2] - (z-a[:,2])*ac[:,0])/det
            v = (ab[:,0]*(z-a[:,2]) - ab[:,2]*(x-a[:,0]))/det
            height = a[:,1]+u*ab[:,1]+v*ac[:,1]
            if np.any((abs(det)>1e-8) & (u>=-1e-5) & (v>=-1e-5) & (u+v<=1.00001) & (abs(height-y)<=tolerance)):
                return True
    return False


def custom_encounter(assets, p, check_members=False):
    entry = custom_map(assets, p.get("map"))
    battle, locator, area = (p.get(k) for k in ("battle", "locator", "custom"))
    if (type(battle) is not int or not 1000000 <= battle < 2000000 or type(locator) is not int or
            not 100000 <= locator < 1100000 or any(r["id_"] == battle for r in assets.rows("DbBattle")[1])):
        raise ValueError(tr("ID собственной встречи или локатора недоступен.", "Custom encounter or locator ID is unavailable."))
    folder = entry["folder"]
    if assets.db.execute("select 1 from aliases where asset glob ? limit 1", ("*/"+folder+"/Locator/Locator.asset",)).fetchone():
        _, loc = assets.asset(folder+"/Locator/Locator.asset", "MonoBehaviour")
        if any(r["number_"] == locator for group in loc.read_typetree()["map_locator_"]["locator_type_list_"] for r in group["locator_type_"]):
            raise ValueError(tr("ID локатора занят.", "Locator ID is already in use."))
    def numeric(v):
        return type(v) in (float, int) and math.isfinite(v)
    if not isinstance(area, dict) or area.keys() - {"condition"} != {"center", "radius"}:
        raise ValueError(tr("Не задана область встречи.", "Encounter area is missing."))
    if "condition" in area:
        rule = area["condition"]
        if (not isinstance(rule, dict) or rule.keys() != {"state", "questId"} or
                rule["state"] not in ("completed", "incomplete") or type(rule["questId"]) is not int or
                rule["questId"] not in assets.story_events):
            raise ValueError(tr("Выберите сюжетное событие из игры и условие его завершения.",
                                "Select a story event from the game and its completion condition."))
    center, radius = area["center"], area["radius"]
    if (not numeric(radius) or not 3 <= radius <= 30 or not isinstance(center, dict) or
            set(center) != set("xyz") or not all(numeric(v) for v in center.values())):
        raise ValueError(tr("Проверьте координаты центра и радиус (3–30 м).", "Check the center coordinates and radius (3–30 m)."))
    source, meshes = guide_geometry(assets, folder)
    if not on_ground(meshes, **center, tolerance=.55):
        raise ValueError(tr("Центр встречи должен находиться на полу карты.", "The encounter center must be on the map floor."))
    if check_members:
        for enemy in p["enemies"]:
            if not on_ground(meshes, center["x"]+enemy["x"], center["y"], center["z"]+enemy["z"], 1.5+math.hypot(enemy["x"],enemy["z"])*.65):
                raise ValueError(tr("Точка противника вне проходимой поверхности.", "An enemy is outside walkable ground."))
    return dict(entry, battle=battle, locator=locator, locatorName=tr("Своя встреча", "Custom encounter"),
                center=center, radius=radius, custom=area, slot=0, slots=list(range(6)), stock=None, stockRows=[], encounter=source)


def find_encounter(assets, map_id, battle_id, locator=None):
    if type(map_id) is int and type(battle_id) is int:
        for e in encounters(assets, map_id):
            if e["battle"] == battle_id and (locator is None or e["locator"] == locator):
                return e
    raise ValueError(tr("На этой карте нет такой редактируемой встречи или локатора.",
                        "This map has no editable encounter with that ID and locator."))


def scene_surface(assets, encounter):
    import numpy as np
    import UnityPy
    from UnityPy.helpers.MeshHelper import MeshHandler
    from model_preview import binary, local_matrix, texture_png

    center = np.array([encounter["center"][axis] for axis in "xyz"])
    extent = encounter["radius"] * 2 + 12
    surfaces, textures = [], {}

    def append_faces(vertices, faces, kind, owner, uv=None, texture=None):
        vertices = vertices - center
        tri = vertices[faces]
        within = ((tri.min(1)[:, [0, 2]] <= extent) & (tri.max(1)[:, [0, 2]] >= -extent)).all(1)
        if kind in ("wall", "art"):
            normals = np.cross(tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0])
            length = np.linalg.norm(normals, axis=1)
            if kind == "wall":
                # Camera collision also includes ceilings. Leave the room open in the editor.
                within &= np.abs(normals[:, 1]) < .7 * length
            else:
                within &= (normals[:, 1] > .55 * length) & (np.abs(tri[:, :, 1].mean(1)) < 2.5)
        faces = faces[within]
        if not len(faces):
            return
        used, indices = np.unique(faces, return_inverse=True)
        part = dict(kind=kind, owner=owner, positions=binary(vertices[used], "<f4"), indices=binary(indices, "<i4"))
        if uv is not None:
            part.update(uv=binary(uv[used], "<f4"), texture=texture)
        surfaces.append(part)

    def append(mesh, matrix, kind, owner, guide=False):
        handler = MeshHandler(mesh)
        handler.process()
        vertices = np.asarray(handler.m_Vertices)
        parts = [np.asarray(t) for t in handler.get_triangles() if len(t)]
        if parts and vertices.size:
            vertices = vertices[:, [0, 2, 1]] if guide else vertices @ matrix[:3, :3].T + matrix[:3, 3]
            append_faces(vertices, np.vstack(parts), kind, owner)

    matrices = {}
    def world_matrix(ref):
        key = (ref.assetsfile.name, ref.path_id)
        if key not in matrices:
            transform = ref.read()
            local = local_matrix(transform)
            matrices[key] = world_matrix(transform.m_Father) @ local if transform.m_Father.path_id else local
        return matrices[key]

    folder = encounter["folder"]
    scenes = assets.db.execute(
        "select distinct a.asset,c.path,c.sha256 from aliases a join containers c on a.c=c.id "
        "where a.asset glob ? and c.path like '%/high_map_%'", ("*/Game/Model/Map/" + folder + "/Division/FinalizeScene.unity",)).fetchall()
    if scenes:
        scene_asset, file, checksum = max(scenes, key=lambda row: patch_revision(row[0]))
        scene = assets.game / file
        if sha(scene) != checksum:
            raise ValueError(tr("Геометрия сцены отличается от индекса игры.", "Scene geometry differs from the indexed game."))
        env = UnityPy.load(str(scene))
        def geometry_owner(ref, name):
            return dict(key=f"geometry/{ref.assetsfile.name}/{ref.path_id}", kind="geometry", name=name,
                        id=str(ref.path_id), pathID=str(ref.path_id), asset=scene_asset, bundle=file)
        for obj in env.objects:
            if obj.type.name != "MeshCollider":
                continue
            collider = obj.read()
            if not collider.m_Enabled or collider.m_IsTrigger or not collider.m_Mesh.path_id:
                continue
            go = collider.m_GameObject.read()
            tag = go.m_Name.lower()
            kind = "floor" if any(k in tag for k in ("ground", "slope", "floor", "stair")) else "wall"
            transform = next(c.component for c in go.m_Component if c.component.type.name == "Transform")
            append(collider.m_Mesh.read(), world_matrix(transform), kind, geometry_owner(collider.m_GameObject, go.m_Name))

        # Native rendered floor submeshes add landmarks; the collider remains the pick surface.
        mesh_cache = {}
        for obj in env.objects:
            if obj.type.name != "MeshRenderer":
                continue
            renderer = obj.read()
            go = renderer.m_GameObject.read()
            if (not renderer.m_Enabled or not go.m_IsActive or
                    not re.search("floor|ground|road|terrain", go.m_Name, re.I) or re.search("lod[1-9]", go.m_Name, re.I)):
                continue
            parts = {c.component.type.name: c.component for c in go.m_Component}
            if "MeshFilter" not in parts:
                continue
            ref = parts["MeshFilter"].read().m_Mesh
            if not ref.path_id:
                continue
            key = (ref.assetsfile.name, ref.file_id, ref.path_id)
            if key not in mesh_cache:
                handler = MeshHandler(ref.read())
                handler.process()
                mesh_cache[key] = np.asarray(handler.m_Vertices), np.asarray(handler.m_UV0), handler.get_triangles()
            vertices, coords, triangles = mesh_cache[key]
            if not vertices.size or coords.ndim != 2 or len(coords) != len(vertices):
                continue
            batch = renderer.m_StaticBatchInfo
            root = renderer.m_StaticBatchRoot
            matrix = ((world_matrix(root) if root and root.path_id else np.eye(4)) if batch.subMeshCount
                      else world_matrix(parts["Transform"]))
            pos = vertices @ matrix[:3, :3].T + matrix[:3, 3]
            start = batch.firstSubMesh if batch.subMeshCount else 0
            for i, material in enumerate(renderer.m_Materials):
                if not material.path_id or start + i >= len(triangles) or not len(triangles[start + i]):
                    continue
                props = dict(material.read().m_SavedProperties.m_TexEnvs)
                prop = next((props[k] for k in ("_BaseColorMap", "_MainTex", "_BaseMap")
                             if k in props and props[k].m_Texture.path_id), None)
                if prop is None:
                    continue
                texture = prop.m_Texture
                tex_key = f"{texture.assetsfile.name}/{texture.file_id}/{texture.path_id}"
                uv = coords[:, :2] * (prop.m_Scale.x, prop.m_Scale.y) + (prop.m_Offset.x, prop.m_Offset.y)
                uv[:, 1] = 1 - uv[:, 1]
                count = len(surfaces)
                append_faces(pos, np.asarray(triangles[start+i]), "art", geometry_owner(renderer.m_GameObject, go.m_Name), uv, tex_key)
                if len(surfaces) != count and tex_key not in textures:
                    textures[tex_key] = texture_png(texture, 512)
    if not any(s["kind"] == "floor" for s in surfaces):
        _, data = assets.asset(folder + "/GuideMap/GuideMapData.asset", "MonoBehaviour")
        for i in range(data.read_typetree()["mesh_count_"]):
            mesh_info, mesh = assets.asset(folder + f"/GuideMap/GuideMapMesh{i}.asset", "Mesh")
            append(mesh.read(), None, "floor", guide_object(mesh_info), guide=True)
    if not any(s["kind"] == "floor" for s in surfaces):
        raise ValueError(tr("У локатора не найдена поверхность для расстановки.", "No placement surface was found at this locator."))
    objects = map_objects(assets, folder, encounter["map"])
    nearby = {o["key"] for o in objects if abs(o["x"]-center[0]) <= extent and abs(o["z"]-center[2]) <= extent}
    nearby.update(o["parent"] for o in objects if o["key"] in nearby and o.get("parent"))
    return dict(map=encounter["map"], battle=encounter["battle"], locator=encounter["locator"], extent=extent, surfaces=surfaces,
                textures=textures, objects=[o for o in objects if o["key"] in nearby])

"""Resolve the selected model's native controller and its serialized bundle dependencies."""
from pathlib import PurePosixPath

from editor_text import tr


def controller_for(assets, prefab):
    model = PurePosixPath(prefab).stem.split("_")[0]
    language = prefab.split("/Language/")[1].split("/")[0] if "/Language/" in prefab else None
    parent = f"*/Model/Chara/{model}/Animation/Base/{model}"
    # A model variant may inherit a controller and replace just a few of its clips.
    for kind, extension in (("AnimatorOverrideController", ".overrideController"), ("AnimatorController", ".controller")):
        rows = list(assets.db.execute(assets.query + "a.asset glob ?", (kind, parent + extension)))
        matching = [r for r in rows if language and f"/Language/{language}/" in r[0]]
        candidates = [r for r in (matching or [r for r in rows if "/Language/" not in r[0]])
                      if (assets.game / r[1]).is_file()]
        if candidates:
            # The DLC costumes have both their original controller and an updated patch controller.
            row = max(candidates, key=lambda r: ("/Patch/" in r[0], r[0].split("/Model/")[0] == prefab.split("/Model/")[0], r[0]))
            return assets.info(row)
    return None


def bundle_paths(assets, sources):
    visited, paths = set(), []

    def include(relative, checksum):
        if relative in visited:
            return
        visited.add(relative)
        path = assets.checked_bundle(relative, checksum)
        for external, in assets.db.execute(
                "select distinct e.path from externals e join containers c on c.id=e.c "
                "where c.path=? and e.path like 'archive:/%'", (relative,)):
            member = PurePosixPath(external).name
            dependency = assets.db.execute(
                "select c.path,c.sha256 from members m join containers c on c.id=m.c where m.name=?", (member,)).fetchone()
            if dependency is None:
                raise ValueError(tr("Нет связанного контейнера", "Missing dependent bundle") + ": " + member)
            include(*dependency)
        paths.append(str(path.resolve()))

    for source in sources:
        include(source["bundle"], source["sha256"])
    return paths


def animation_source(assets, prefab, mesh_keys, mounts=()):
    controller = controller_for(assets, prefab)
    if controller is None:
        return None
    model, obj = assets.asset(prefab, "GameObject")
    root = next(part.component.read() for part in obj.read().m_Component if part.component.type.name == "Transform")
    sources = [model, controller]
    bindings = []
    for mount in mounts:
        source = assets.asset(mount["asset"], "GameObject", decode=False)
        sources.append(source)
        bindings.append(dict(mount, bundle=str((assets.game / source["bundle"]).resolve())))
    return dict(prefab=prefab, controller=controller["asset"], meshes=mesh_keys, floorY=root.m_LocalPosition.y, mounts=bindings,
                prefabBundle=str((assets.game / model["bundle"]).resolve()),
                controllerBundle=str((assets.game / controller["bundle"]).resolve()),
                bundles=bundle_paths(assets,sources))

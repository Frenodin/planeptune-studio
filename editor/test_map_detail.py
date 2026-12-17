"""Audit the read-only scene index and all dungeon-specific locators without starting Unity."""
from collections import Counter
import gc
import json
from pathlib import Path
import sys
import tempfile
from catalog import game_assets
from locations import editable_maps, map_objects
from map_detail import detail, semantic, np
from stand import SOURCE


def audit(game, output):
    scenes, maps, failures = {}, {}, {}
    with game_assets(game) as assets, tempfile.TemporaryDirectory(prefix="svs-geometry-") as work:
        for m in editable_maps(assets):
            folder, key = m["folder"], m["map"]
            try:
                if folder not in scenes:
                    path = Path(work)/str(key)
                    data = detail(assets,key,path)
                    packed = np.fromfile(path,dtype="<i4",count=data["count"]*25).reshape(-1,25)
                    path.unlink()
                    render = packed[packed[:,12]!=0]
                    ids = {x["id"] for x in data["meshes"]}
                    missing = sorted(set(map(int,render[:,4]))-ids)
                    counts = dict(assets.db.execute("select type,count(*) from objects where c=(select id from containers where path=?) and member=2 group by type",(data["bundle"],)))
                    assert len(render)==counts.get("MeshRenderer",0)+counts.get("SkinnedMeshRenderer",0)
                    assert data["count"]==counts["GameObject"]
                    assert data["components"]==counts.get("MonoBehaviour",0), (data["components"],counts.get("MonoBehaviour"))
                    assert np.isfinite(packed[:,13:].view("<f4")).all(), "transform"
                    scenes[folder] = dict(source=data["asset"],objects=counts,meshes=len(ids),missing=missing,
                        errors=data["errors"],materials=len(data["materials"]),textures=len({x.get("offset") for x in data["materials"] if x.get("length")}))
                    print(folder, len(render), "missing", missing, "errors",len(data["errors"]),flush=True)
                    del packed, render, data
                    gc.collect()
                semantic_rows = semantic(assets,folder,key)
                records = map_objects(assets,folder,key)
                assert {r["key"] for r in semantic_rows}=={r["key"] for r in records if r["kind"]=="locator"}
                by_type = Counter(r["subtype"] for r in semantic_rows)
                zones = sum(len(r["zones"]) for r in semantic_rows)
                maps[key] = dict(folder=folder,title=m["name"],locators=by_type,placements=Counter(r["kind"] for r in records),zones=zones,
                    listCount=len(records)+zones+scenes[folder]["objects"]["GameObject"]+scenes[folder]["objects"].get("MonoBehaviour",0))
                if key==102001:
                    assert [by_type[k] for k in ("enemy","treasure","destroy_object","switch","skit_event")]==[19,6,32,2,3]
                    links={r["name"]:r for r in semantic_rows}
                    chest=links["MapLocator_TREASURE_1"]
                    assert chest["treasure"]==2401 and chest["items"]==[dict(id=100014,count=2)]
                    event=links["MapLocator_EVENT_1"]
                    box=event["zones"][0]
                    assert box["size"]==[240,6,3] and 20101 in event["quests"]
                    assert np.allclose(np.array(event["pos"])+box["center"],[-5.45,3,6.93])
            except Exception as e:
                failures[key]=repr(e)
                print("ERROR",key,repr(e),flush=True)
            output.write_text(json.dumps(dict(scenes=scenes,maps=maps,failures=failures),ensure_ascii=False,indent=2),"utf-8")
    print(len(scenes),len(maps),len(failures))
    assert not failures and not any(s["missing"] or s["errors"] for s in scenes.values())


if __name__=="__main__":
    audit(Path(sys.argv[2]) if len(sys.argv)>2 else SOURCE,Path(sys.argv[1]))

"""Audit placed models and semantic representations for every dungeon, offline."""
from collections import Counter
import json
from pathlib import Path
import sys
from catalog import game_assets
from locations import editable_maps, map_objects
from map_detail import semantic
from model_preview import assembled

def audit(game, target):
    maps, assets, actors, errors = {}, set(), {}, {}
    counts = Counter()
    with game_assets(game) as a:
        for kind, table in (("enemy", "DbCharaEnemy"), ("hero", "DbCharaPlayer")):
            source, rows = a.rows(table)
            for i, row in enumerate(rows):
                record = a.character(kind,source,i,row)
                actors[kind,record["id"]] = record["prefab"]
        for m in editable_maps(a):
            mid, folder = m["map"], m["folder"]
            records = map_objects(a,folder,mid)
            locators = semantic(a,folder,mid)
            assert {r["key"] for r in locators} == {r["key"] for r in records if r["kind"]=="locator"}
            children = set()
            for r in records:
                if r.get("sourceKind"):
                    actor = actors.get((r["sourceKind"],r["sourceId"]))
                    if actor:
                        assets.add(actor["asset"])
                        children.add(r["parent"])
                    else:
                        errors[str((r["sourceKind"],r["sourceId"]))]="missing actor model"
            summary = Counter()
            for loc in locators:
                assets.update(loc["models"])
                kind = loc["subtype"]
                category = ("byType" if loc.get("inferred") else "linked" if loc["models"] else
                            "group" if loc["key"] in children else "editor")
                if category=="editor":
                    assert kind in ("enemy","npc","in","skit_event","treasure","gimmick_camera",
                                    "order","photo_point","npc_walker","unknown"),kind
                summary[kind+"/"+category]+=1
                if mid==103001 and loc["name"]=="MapLocator_ENEMY_3":
                    assert [r["sourceId"] for r in records if r.get("parent")==loc["key"] and r["variant"]==1]==[120,120]
            counts.update(summary)
            maps[mid]=dict(title=m["name"],points=len(locators),parts=sum(len(r["parts"]) for r in locators),summary=summary)
        print(len(maps),sum(counts.values()),len(assets),flush=True)
        for path in sorted(assets):
            try:
                assert assembled(a,path,[],saved_appearance=True)["meshes"]
            except Exception as exc:
                errors[path]=str(exc)
                print(path,exc,flush=True)
    target.parent.mkdir(parents=True,exist_ok=True)
    target.write_text(json.dumps(dict(maps=maps,counts=counts,models=sorted(assets),errors=errors),ensure_ascii=False,indent=2),"utf-8")
    print("errors",len(errors))
    assert not errors

if __name__=="__main__":
    audit(Path(sys.argv[1]),Path(sys.argv[2]))

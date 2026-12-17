"""Resumable model viewer audit, one SQLite checkpoint per installation."""
import argparse
import gc
import hashlib
import json
from pathlib import Path
import sqlite3
import time

from donor_audit import inventory, preview, preview_metrics


def fingerprint(root, index, cli):
    tag = hashlib.sha256(index.encode())
    for path in (cli, *sorted(Path(__file__).parent.glob("*.py"))):
        tag.update(path.name.encode())
        tag.update(hashlib.sha256(path.read_bytes()).digest())
    tag.update(str(root.resolve()).encode())
    for path in sorted(root.rglob("*")):
        stat = path.stat()
        tag.update(f"{path.relative_to(root)}\0{stat.st_size}\0{stat.st_mtime_ns}\n".encode())
    return tag.hexdigest()


def inspect(source, row):
    _, archive, index, name, size = row
    if size == 0:
        return "skip", "empty", {}
    if source.game in (3,17) and 100<size<=4096 and name.lower().startswith("model/dungeon/map/"):
        from donor_categories import ism_node_files
        if not hasattr(source, "_audit_nodes"):
            source._audit_nodes = {(item["archive"],item["path"]) for item in ism_node_files(source)}
        if (archive,name) in source._audit_nodes:
            return "skip", "ISM2 nodes only, use data viewer", {}
    if source.game in (11,12):
        if source.game == 11:
            from noire_mdl import node_files, node_rows
        else:
            from virtual_nodes import node_files, node_rows
        if not hasattr(source, "_audit_nodes"):
            source._audit_nodes = {item["path"] for item in node_files(source)}
        if name in source._audit_nodes:
            nodes = list(node_rows(source, archive, name))
            return "skip", f"MDL nodes only ({len(nodes)}), use data viewer", {}
    if source.game == 19:
        from unlimited_switch import data_files, data_rows
        if not hasattr(source, "_audit_nodes"):
            source._audit_nodes = {item["path"] for item in data_files(source)}
        if name in source._audit_nodes:
            nodes = list(data_rows(source, archive, name, index))
            return "skip", f"Unity data only ({len(nodes)}), use data viewer", {}
    if size == 100 and name.split("#")[0].lower().endswith(".ism2"):
        from donor_model import ism_source
        raw, _, _ = ism_source(source, archive, name, index)
        if (raw[:4] == b"ISM2" and raw[32:48] == bytes.fromhex("21000000300000000300000050000000")
                and raw[88:92] == bytes(4)):
            return "skip", "empty ISM2 nodes", {}
    data = preview_metrics(preview(source, row))
    if data.get("skippedTriangles"):
        return "partial", "invalid triangles skipped", data
    return ("partial", "missing diffuse", data) if data["missing"] else ("ok", "", data)


def audit(db, source, rows, key, limit=None):
    db.execute("""CREATE TABLE IF NOT EXISTS models(
        stamp TEXT, game INTEGER, archive TEXT, id INTEGER, path TEXT,
        status TEXT, detail TEXT, vertices INTEGER, triangles INTEGER, missing INTEGER,
        PRIMARY KEY(stamp,game,archive,id,path)) WITHOUT ROWID""")
    done = set(db.execute("SELECT archive,id,path FROM models WHERE stamp=? AND game=?", (key,source.game)))
    wanted = {tuple(r[1:4]) for r in rows}
    if len(wanted)!=len(rows) or not done <= wanted:
        raise ValueError("Duplicate or incompatible model keys")
    print(source.game, "resumed",len(done),"/",len(rows),flush=True)
    count = 0
    start = time.monotonic()
    try:
        for row in rows:
            _, archive, index, name, size = row
            if (archive,index,name) in done:
                continue
            if limit is not None and count >= limit:
                break
            try:
                status, detail, data = inspect(source,row)
            except MemoryError:
                raise
            except Exception as exc:
                status, detail, data = "error", (type(exc).__name__+" "+str(exc))[:512], {}
            db.execute("INSERT INTO models VALUES (?,?,?,?,?,?,?,?,?,?)",
                       (key,source.game,archive,index,name,status,detail,
                        data.get("vertices"),data.get("triangles"),data.get("missing")))
            count += 1
            if count % 16 == 0:
                db.commit()
                if source.game in (6,7,18,19):
                    gc.collect()
            if count % 250 == 0:
                print(source.game, len(done)+count, "/",len(rows),round(time.monotonic()-start,1),"s",flush=True)
    finally:
        db.commit()
    result = dict(db.execute("SELECT status,count(*) FROM models WHERE stamp=? AND game=? GROUP BY status",
                             (key,source.game)))
    if sum(result.values())!=len(done)+count:
        raise ValueError("Unexpected checkpoint size")
    print(source.game, "added", count, "results", result,flush=True)
    return result


def run(cli, root, index, dest, limit):
    from rebirth_build import open_donor
    record = json.loads(index.read_bytes())
    game = record["game"]
    source = open_donor(dict(game=game,folder=root), cli.parent)
    current = inventory(source)
    if current["index_sha256"] != record["index_sha256"] or current["samples"] != record["samples"]:
        raise ValueError("Index changed. Rebuild the donor inventory first.")
    rows = [r for r in current["samples"] if r[0]=="model"]
    stamp = fingerprint(root,current["index_sha256"],cli)
    dest.mkdir(exist_ok=True,parents=True)
    db = sqlite3.connect(dest / f"game-{game:02}.sqlite")
    try:
        # A closed checkpoint is a single portable file, including after a
        # read-only progress report from a separate process.
        db.execute("PRAGMA journal_mode=DELETE")
        db.execute("CREATE TABLE IF NOT EXISTS current(stamp TEXT PRIMARY KEY, digest TEXT, total INTEGER)")
        with db:
            db.execute("DELETE FROM current")
            db.execute("INSERT INTO current VALUES(?,?,?)",(stamp, current["index_sha256"], len(rows)))
        return audit(db,source,rows,stamp,limit)
    finally:
        db.close()


if __name__=="__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("index",type=Path)
    parser.add_argument("root",type=Path)
    parser.add_argument("bin",type=Path)
    parser.add_argument("dest",type=Path)
    parser.add_argument("--limit",type=int)
    args = parser.parse_args()
    run(args.bin/"svs-mod-manager.exe",args.root,args.index,args.dest,args.limit)

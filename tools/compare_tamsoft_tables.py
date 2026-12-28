"""Audit CAT, FNM and IFO layouts from the three local PC installations.

Run python -B tools/compare_tamsoft_tables.py "path/to/PC Games" --out report.json
The chart counts directory entries, not decoded assets. No payloads are exported.
"""
import argparse
from collections import Counter
import json
import os
from pathlib import Path
import stat
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "editor"))
from action_u import words
from tamsoft_tables import cat_directory, read_labels, table

GAMES = {
    "Action Unleashed": "Hyperdimension Neptunia U Action Unleashed",
    "MegaTagmension": "MegaTagmension Blanc + Neptune VS Zombies/data",
    "Ninja Wars": "Neptunia x SENRAN KAGURA Ninja Wars/GameData",
}


def regular(p):
    return not p.is_symlink() and not (getattr(p.lstat(), "st_file_attributes", 0)
                                        & stat.FILE_ATTRIBUTE_REPARSE_POINT)


def assets(root):
    # No links out of the installation. Names are used only for comparing FNM references.
    def fail(error):
        raise error
    for folder, dirs, files in os.walk(root, onerror=fail):
        here = Path(folder)
        dirs[:] = [d for d in dirs if regular(here / d)]
        for name in files:
            path = here / name
            if regular(path) and path.is_file():
                yield path.relative_to(root).as_posix()


def compare(root):
    files = sorted(assets(root))
    result = {ext: dict(files=0, read=0, records=0, examples=[]) for ext in ("cat","fnm","ifo")}
    problems = []
    versions, kinds, comments, shapes, info = (Counter() for _ in range(5))
    names = Counter()
    for path in files:
        file = root / path
        ext = file.suffix[1:].lower()
        if ext not in result:
            continue
        block = result[ext]
        block["files"] += 1
        try:
            if ext == "cat":
                with file.open("rb") as f:
                    version, = words(f.read(4), 0)
                    members = cat_directory(f, file.stat().st_size)
                    labels = read_labels(f, members)
                versions[version] += 1
                kinds.update(tag for tag, *_ in members)
                if not members:
                    names["placeholders"] += 1
                if any(tag == 11 for tag, *_ in members):
                    names["section_11"] += 1
                if labels:
                    names["validated_tables"] += 1
                    names["slots"] += len(labels)
                    names["nonempty_names"] += sum(bool(name) for name, note in labels.values())
                    names["nonempty_notes"] += sum(bool(note) for name, note in labels.values())
                    comments[(members[-1][3]-16)//len(labels)-32] += 1
                    models = Counter(name for (tag, _), (name, note) in labels.items() if tag == 0 and name)
                    banks = Counter(name for (tag, _), (name, note) in labels.items() if tag == 1 and name)
                    names["unique_0_1_pairs"] += sum(n == 1 and banks[name] == 1 for name, n in models.items())
                count = len(members)
            else:
                if file.stat().st_size > (12 << 20 if ext == "fnm" else 2 << 20):
                    raise ValueError("table limit")
                raw = file.read_bytes()
                rows = table(raw, "."+ext, files)
                count = len(rows)
                if ext == "fnm":
                    shapes[words(raw, 0)[0]] += 1
                    block["unique_path_links"] = block.get("unique_path_links", 0) + sum("link" in r for r in rows)
                else:
                    info[len(raw)] += 1
            block["read"] += 1
            block["records"] += count
            if len(block["examples"]) < 2:
                block["examples"].append(dict(path=path, records=count))
        except (ValueError, OSError) as exc:
            problems.append(dict(path=path, issue=type(exc).__name__ if isinstance(exc, OSError) else str(exc)))
    result["cat"].update(versions=versions, tags=kinds, names=names, note_width=comments)
    result["fnm"]["groups_per_file"] = shapes
    result["ifo"]["file_sizes"] = info
    result["errors"] = problems
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("pc", type=Path)
    parser.add_argument("--out", type=Path)
    for game in GAMES:
        parser.add_argument("--"+game.lower().replace(" ", "-"), type=Path, help="Override data root")
    args = parser.parse_args()
    roots = {game: (getattr(args, game.lower().replace(" ", "_")) or args.pc / rel).resolve(strict=True)
             for game, rel in GAMES.items()}
    if args.out and any(args.out.resolve().is_relative_to(root) for root in roots.values()):
        parser.error("Choose an output path outside game directories.")
    result = {name: compare(root) for name, root in roots.items()}
    report = json.dumps(result, indent=2, ensure_ascii=False, sort_keys=True)
    if args.out:
        args.out.write_text(report+"\n", encoding="utf-8")
    else:
        print(report)
    return int(any(g["errors"] or not g["cat"]["files"] for g in result.values()))


if __name__ == "__main__":
    raise SystemExit(main())

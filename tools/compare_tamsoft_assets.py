"""Read-only comparison of local Tamsoft PC files against the PP preview adapters.

Run with Studio Python and its SDK on sys.path. Outputs counts, relative
sample filenames and structural test results only. Never extracts payloads.
"""
import argparse
from collections import Counter
import json
from pathlib import Path
import sys
from compare_tamsoft_tables import GAMES, assets
from tamsoft_tables import cat_directory
from tamsoft_assets import bank_header, bank_info, mesh, unkeyed
from donor_legacy_image import native_gxt
from vita_cpk import LIMIT
from producing_perfection import FORMAT_ERRORS
SAMPLES = (
    ("cos/n00c00.cat", "chara/n00h00.cat", "cos/g00c00.cat", "bg/bg00_00.cat",
     "bootstrap/bootstrap_act.cat", "enemy0/en00_00.cat", "enemy0/en00_mot.cat",
     "ui/action/act_gauge_win_00.gxt", "ui/action/act_num_00.gxt"),
    ("data/chara/00/n00Cos02_00.cat", "data/chara/00/g00Cos00_00.cat",
     "data/chara/00/n00head00_00.cat", "data/bg/bg00_00.cat", "data/enemy3/en33_00.cat", "data/enemy3/en33_mot.cat"),
    ("GameData/mdl/tmd/pl000_cos00_00.tmd2", "GameData/mdl/tex/pl000_cos00_00.lds",
     "GameData/mdl/tmd/pl000_face00_00.tmd2", "GameData/mdl/tex/pl000_face00_00.lds",
     "GameData/mot/facial/pl000_face.tmo2", "GameData/mdl/tmd/bg00_05.tmd2",
     "GameData/mdl/tex/bg00_05.lds", "GameData/adv/mdl/tex/M2_cha06.lds",
     "GameData/adv/mdl/tex/M2_cha06_mouth.lds"),
)
from producing_perfection import ProducingPerfection, Asset
import vita_bindings, vita_tamsoft, vita_catalog

def sample(root, names):
    s = ProducingPerfection.__new__(ProducingPerfection)
    s.root, s.assets, s.budget = root, [], 512 << 20
    for name in names:
        path = root / name
        row = Asset(Path(name).parent.as_posix(), name, path.stat().st_size, path, "file", {})
        s.assets.append(row)
        with path.open("rb") as stream:
            s.inspect(row, stream.read(16))
    vita_tamsoft.link(s.assets)
    vita_catalog.catalogue(s.assets)
    vita_bindings.prepare(s.assets)
    return s


def survey(root):
    counts, passed, errors, examples = Counter(), Counter(), Counter(), {}

    def visit(f, start, size, key):
        f.seek(start)
        head = f.read(min(size, 16))
        variant = head[:4]
        if variant in (b"tmd0", b"tmo0", b"tmo1"):
            kind = variant.decode()
        elif bank_header(head, size):
            f.seek(start + int.from_bytes(head[:4], "little"))
            if f.read(4) != b"DDS ":
                return
            kind = "DDS bank"
        elif variant == b"GXT\0":
            kind = "GXT"
        else:
            return
        counts[kind] += 1
        if size > LIMIT:
            errors["over 64 MiB"] += 1
            return
        f.seek(start)
        raw = f.read(size)
        try:
            if kind == "tmd0":
                view = mesh(raw)
                group = view["layout"] + (" rig" if view["ids"] else " static")
            elif kind in ("tmo0", "tmo1"):
                if unkeyed(raw):
                    group = kind + " metadata"
                else:
                    clip = vita_tamsoft.clip(raw)
                    group = kind + (" camera" if clip.camera else " graph only" if clip.graph_only else " joints")
            elif kind == "DDS bank":
                bank_info(raw)
                group = kind
            else:
                import vita_gxt
                vita_gxt.probe(raw)
                group = kind
            passed[group] += 1
        except FORMAT_ERRORS as exc:
            reason = kind + " / " + str(exc)[:96]
            errors[reason] += 1
            examples.setdefault(reason, key)

    for name in sorted(assets(root)):
        p = root/name
        if p.suffix.lower() not in (".cat", ".gxt", ".lds", ".tmo2", ".tmd2"):
            continue
        size = p.stat().st_size
        with p.open("rb") as f:
            if p.suffix.lower() == ".cat":
                for tag, slot, pos, n in cat_directory(f, size):
                    visit(f, pos, n, f"{name}/{tag}#{slot}")
            else:
                visit(f, 0, size, name)
    return dict(signatures=counts, validated=passed, rejected=errors, examples=examples)


def preview(root, names):
    s = sample(root, names)
    results = []
    for i, row in enumerate(s.assets):
        args = (s, row.archive, row.name, i)
        if row.status in ("invalid", "limit", "unsupported", "io", "unreadable"):
            raise ValueError(f"{row.name} / {row.status}")
        item = dict(name=row.name, kind=row.status)
        if row.status == "model":
            data = vita_tamsoft.model(*args)
            item.update(bones=len(row.ids), vertices=int(row.details["Vertices"]),
                        slots=len(row.slots), missing=data["missingDiffuse"],
                        reduced=int(row.details.get("Reduced weights",0)))
            if data["missingDiffuse"] != sum(k in (-1, 0xffffffff) for k in row.slots):
                raise ValueError("unresolved texture " + row.name)
        elif row.status == "motion":
            data = vita_tamsoft.describe(*args)
            item.update(camera="Camera" in row.details, channels=len(data["channels"]), frames=data["frames"])
            if "Rig" in row.details:
                model = vita_tamsoft.model(*args)
                frame = model["animation"]["imported"]
                if frame["frames"] != data["frames"] or frame["bones"] != len(row.ids)+1:  # extra identity slot
                    raise ValueError("animation " + row.name)
                item.update(rig=data["skeleton"], bones=len(row.ids))
        elif row.status == "image":
            layers = int(row.details["layers"])
            for layer in range(layers):
                image = s.image(*args[1:], 0, {}, layer)
                if row.name.endswith(".gxt"):
                    other = native_gxt(s.payload(row), layer=layer)
                    if image.size != other.size or image.tobytes() != other.tobytes():
                        raise ValueError("GXT mismatch " + row.name)
                    item["pixelMatch"] = True
            item.update(layers=layers, lastSize=image.size)
            if row.details.get("Large atlas") and image.size != (6000, 1536):
                raise ValueError("atlas " + row.name)
        else:
            continue
        results.append(item)
    return results


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("pc", type=Path)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--samples-only", action="store_true")
    args = parser.parse_args()
    reports = {}
    for (title, folder), names in zip(GAMES.items(), SAMPLES, strict=True):
        root = args.pc / Path(folder).parts[0]
        if not root.is_dir():
            raise FileNotFoundError(title)
        report = reports[title] = {}
        report["previews"] = preview(root, names)
        print(title, len(report["previews"]), "previews", flush=True)
        if not args.samples_only:
            report.update(survey(args.pc / folder))
            print(report["validated"], flush=True)
    args.out.write_text(json.dumps(reports, indent=2, ensure_ascii=False)+"\n", encoding="utf-8")


if __name__ == "__main__":
    main()

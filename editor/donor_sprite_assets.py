"""Address sprite pages by the game's indexed archives. No authoring paths."""
from collections import defaultdict, namedtuple
import re

from donor_gbin import require


class Page(namedtuple("Page", "archive name index page", defaults=(0,))):
    __slots__ = ()

    @property
    def leaf(self):
        return self.name.partition("#")[0].rsplit("/", 1)[-1]

    @property
    def stem(self):
        return self.leaf.rsplit(".", 1)[0].lower()

    def image(self, source):
        from donor_image import level_image
        return level_image(source, source.game, self.archive, self.name, self.index, 0, self.page)[1]

    def attach(self, row):
        row.update(link=self.name, mediaArchive=self.archive, mediaIndex=self.index, page=self.page)
        row["fields"] += f"\n{self.archive}   ·   #{self.index}\n{self.name}   ·   [{self.page}]"
        return row


def _volume(name):
    # Part numbers can change within ONE directory. Preserve language and DLC.
    return re.sub(r"\d{5}\.pac$", ".pac", name.lower())


def _index(source, archive):
    game = source.game
    group = "" if game <= 5 or game == 11 else archive
    if not hasattr(source, "_sprite_directories"):
        source._sprite_directories = {}
    if group not in source._sprite_directories:
        dirs = defaultdict(list)

        def add(a, name, i):
            folder, _, leaf = name.partition("#")[0].lower().rpartition("/")
            if leaf.endswith((".tid", ".tex", ".pssg")):
                dirs[folder].append(Page(a, name, i))

        if game <= 5:
            for path, records in source.entries.items():
                if path.endswith(".tid"):
                    for r in records:
                        if r.size:
                            add(r.archive, r.name, r.index)
        elif game == 11:
            from donor_legacy_data import _catalog
            for i, name, group_name, size, *_ in _catalog(source):
                if size:
                    add(group_name, name, i)
        else:
            arc, = (key for key, path in source.archives.items() if path.name == archive)
            for path, (number, i, offset, stored, size) in source.table(arc).items():
                if size:
                    add(archive, f"{path}#{number}", i)
        source._sprite_directories[group] = dirs
    return source._sprite_directories[group]


def directory(source, archive, folder):
    candidates = _index(source, archive).get(folder.lower(), ())
    if source.game <= 5:
        chosen = defaultdict(list)
        for page in candidates:
            if _volume(page.archive) == _volume(archive):
                chosen[page.stem].append(page)
        pages = []
        for items in chosen.values():
            local = [p for p in items if p.archive == archive] or items
            if len(local) == 1:
                pages.extend(local)
        candidates = sorted(pages, key=lambda p: (p.archive, p.index))
    elif source.game == 11:
        # Loose Noire files have their own archive ID. Packed ones share the PCK.
        candidates = [p for p in candidates if p.archive == archive or ".pck/" not in p.name.lower()]
    require(len(candidates) <= 4096, "Sprite directory")
    return candidates


def ma_pages(source, archive, name, files):
    folder, _, leaf = name.lower().partition("#")[0].rpartition("/")
    candidates = directory(source, archive, folder)
    if source.game == 14:
        from donor_model import ism_source
        from ps3_mesh import tree
        candidates = [p for p in candidates if p.stem == leaf.rsplit(".", 1)[0]]
        if len(candidates) != 1:
            return [None]*len(files)
        p, = candidates
        nodes = tree(ism_source(source, p.archive, p.name, p.index)[0])["TEXTURE"]
        # CG0007, for example, stores TEX2, TEX1, TEX3 in this order.
        ids = [node[1].get("id") for node in nodes]
        result = []
        for file in files:
            part = re.fullmatch(r"CG-\d+-(\d{1,3})\.png", file, re.I)
            key = "TEX" + str(int(part[1])) if part else None
            result.append(p._replace(page=ids.index(key)) if key and ids.count(key) == 1 else None)
        return result
    by_stem = defaultdict(list)
    for p in candidates:
        by_stem[p.stem].append(p)
    result = []
    for file in files:
        found = by_stem[file.rsplit(".", 1)[0].lower()]
        result.append(found[0] if len(found) == 1 else None)
    return result


def sprite_pages(source, archive, name, slots):
    """Return possible page sets. SSAD stores PCID, not a filename.

    A single page may have several interchangeable images (portraits,
    chapters, title languages). Preserve the PCK member order for Noire.
    """
    folder, _, leaf = name.lower().partition("#")[0].rpartition("/")
    stem = leaf.split(".ssa", 1)[0].lstrip("_")
    if folder in ("symbol/motion", "town/avatar/motion"):
        folder = folder.rsplit("/", 1)[0] + "/texture"
    options = directory(source, archive, folder)
    if len(options) <= 1:
        return [options] if options else []
    if len(slots) > 1:
        if folder == "data/test":
            # Loose test resources use named pages instead of PCK order.
            order = ("chu_c", "chu_h", "chu_u", "chu_heart", "chu_balloon")
            options = sorted(options, key=lambda p: order.index(p.stem) if p.stem in order else len(order))
        if folder.startswith("event/telop/"):
            options = [p for p in options if not p.stem.startswith("_")]
        return [options]

    def prefer(*names):
        return [p for p in options if p.stem in names]

    if folder.endswith("/texture") or folder == "event/chapter" or folder == "world/cursor":
        if stem == "motion_2":
            options = sorted(options, key=lambda p: not p.stem.startswith("tex_v"))
        selected = options
    elif folder == "data/battle/kisscutin/char/main":
        selected = [p for p in options if p.stem.startswith("kiss_main_b" if stem == "kiss_main2" else "kiss_main_a")]
    elif folder == "battle/parts/vs/assist":
        selected = [p for p in options if p.stem.startswith("chara") == stem.startswith("cutin_chara")]
    elif folder == "battle/parts/vs/fever":
        selected = prefer("tex01", "tex00")
        selected.reverse()
    elif folder == "title/parts" and source.game == 5:
        if stem.startswith("title_chara"):
            selected = prefer("tex03", "tex01")[::-1]
        elif stem.startswith("title_logo"):
            selected = prefer("tex04")
        elif stem.startswith("title_wa"):
            selected = prefer("tex01")
        else:
            selected = prefer("tex02", "tex02_e", "tex02_e2")
    elif folder == "gameover":
        selected = prefer("tex02" if stem == "gameover02" else "tex01")
    elif folder == "mission":
        selected = prefer("tex01")
    elif folder == "global/loading":
        selected = prefer("tex" if stem == "anm" else "tex01")
    elif folder == "global/cursor" and stem == "a00":
        selected = prefer("t00")
    elif stem.startswith("menu") and folder == "title/parts":
        selected = prefer("menu", "menu_e", "menu_e2")
    elif stem.startswith("cursor") and folder == "title/parts":
        selected = prefer("cursor")
    elif stem.startswith("anm") or stem.startswith("battle_"):
        selected = prefer(re.sub(r"^.*?(\d+)$", r"tex\1", stem))
    elif stem.startswith("talkwin_"):
        selected = prefer("talkwin")
    else:
        selected = prefer(stem)
    return [[p] for p in selected or options]


def image_rows(source, archive, name, slots):
    from donor_legacy_tables import record
    for i, pages in enumerate(sprite_pages(source, archive, name, slots)):
        for slot, p in enumerate(pages):
            if slot in slots:
                text = f"PCID {slot}   ·   {p.leaf}"
                yield p.attach(record("SSA_IMAGE", f"{i}.{slot}", 0, text, f"SSAD   ·   {text}"))

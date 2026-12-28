"""Resolve references in the selected database without changing edition or language."""
import re

from donor_gbin import ACTORS, ITEMS, Gbin
from donor_gbin_growth import class_table


class Companions:
    def __init__(self, game, folder, archive, paths, related, encoding):
        self.game = game
        self.folder = folder
        self.archive = archive
        self.paths = paths or {}
        self.related = related
        self.encoding = encoding
        self.cache = {}
        self.indexes = {}

    def _priority(self, path):
        if path not in self.paths:
            return 0
        # The console reader exposes paths only from this archive. On PC
        # the same internal name may occur in multiple DLCs or languages.
        records = self.paths.get(path) if isinstance(self.paths, dict) else None
        if not isinstance(records, (list, tuple)):
            return 2
        local = [r for r in records if r.archive == self.archive]
        if local:
            return 2 if len(local) == 1 else 0
        primary = [r for r in records if not r.dlc]
        return 1 if len(primary) == 1 else 0

    def file(self, filename):
        path = self.folder + filename
        if self._priority(path):
            return path
        if self.game == 4 and path.startswith("system/database_"):
            path = path.removeprefix("system/")
            if self._priority(path):
                return path
        return ""

    def read(self, path):
        if not path or not self.related or not self._priority(path):
            return None
        if path not in self.cache:
            try:
                self.cache[path] = Gbin(self.related(path), self.encoding)
            except (KeyError, ValueError, OSError):
                self.cache[path] = None
        return self.cache[path]

    def _lookup(self, basename, unique, valid, ident, title):
        if basename not in self.indexes:
            root = self.folder + basename
            paths = [k for k in self.paths if k.startswith(root)
                     and re.fullmatch(r"[0-9]{0,2}\.gbin", k[len(root):])]
            if self.game == 4 and root.startswith("system/database_"):
                paths.append(root.removeprefix("system/") + ".gbin")
            choices = {}
            # Never enumerate arbitrary archive contents or follow an open-ended
            # set of user-supplied tables. Only the local supplements are relevant.
            candidates = [(self._priority(path), path) for path in paths]
            for rank, path in candidates:
                if not rank or rank == 1 and not path.endswith("/" + basename + ".gbin"):
                    continue
                db = self.read(path)
                if db is None or not valid(db):
                    continue
                try:
                    names = db.names(ident, title)
                except ValueError:
                    continue
                for key, name in names.items():
                    if isinstance(name, str) and name.strip():
                        choices.setdefault(key, {}).setdefault(rank, []).append((name, path))
            self.indexes[basename] = {key: rows[0] for key, groups in choices.items()
                                      if len(rows := groups[max(groups)]) == 1}
        return self.indexes[basename].get(unique, ("", ""))

    def actor(self, basename, code):
        width, ident, title, _ = ACTORS[self.game]
        name, path = self._lookup(basename, code, lambda d: d.stride == width, ident, title)
        return (f"#{code} {name}" if name else ""), path

    def class_name(self, code):
        name, path = self._lookup("stclassheader", code, class_table, 0, 4)
        return (f"#{code} {name}" if name else ""), path

    def item(self, code):
        if self.game not in ITEMS:
            return "", ""
        stem = "dbitem" if self.game == 4 else "stitem"
        offset = 2 if self.game == 4 else 4
        return self._lookup(stem, code, lambda d: d.stride == ITEMS[self.game], offset, 8)

    def scenario(self, code):
        return self._lookup("stscenariotitle", code, lambda d: d.stride == 12 and d.types == {0: 0, 4: 5, 8: 5}, 0, 4)

    def scene(self, number):
        path = self.file("liboldscenariotitle.gbin")
        db = self.read(path)
        if db and db.stride == 12 and db.types == {0: 0, 4: 5, 8: 5}:
            found = [p for p in db.positions() if db.value(p, 0) == number]
            if len(found) == 1:
                parts = (db.labels[db.value(found[0], off)] for off in (4, 8))
                title = " ".join(s for s in parts if s)
                if title:
                    return title, path

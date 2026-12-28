"""Synthetic Tamsoft tables and CAT directories, independent of protected content."""
from pathlib import Path
from struct import pack, pack_into
import tempfile
import unittest

from producing_perfection import ProducingPerfection, TITLE_ID
from test_producing_perfection import write_sfo
from vita_tamsoft import cat, cat_labels, data_rows, table


def grouped(*groups):
    raw = bytearray(pack("<4I", len(groups), 0, 32, 64))
    for name, entries in groups:
        raw.extend(pack("<32sI", name, len(entries)))
        for key, path in entries:
            raw.extend(pack("<32s96x64s64s64sI", key, path, b"Alias", b"Description", 42))
    return raw


def addon(ids, descriptions):
    header = pack("<4I", len(ids), 32, len(descriptions), 128)
    return (header + b"".join(pack("<32s", key) for key in ids)
            + b"".join(pack("<128s", text) for text in descriptions))


def archive(version=3, align=32, key=5):
    """Two sections. Offsets and lengths occupy separate arrays."""
    first = pack("<9I", 0, 2, 1, align, 0, 256, 512, 3, 5)
    second = pack("<7I", 1, 1, key, align, 0, 256, 4)
    head = pack("<11I", version, 2, 0, 256, 1024, 517, 260, 1, key, 2, 1)
    return (head.ljust(256, b"\0") + first.ljust(256, b"\0")
            + b"one".ljust(256, b"\0") + b"three".ljust(256, b"\0")
            + second.ljust(256, b"\0") + b"last")


def named_archive(extra=64):
    names = (pack("<4I", 2, 0, 32, extra) + pack("<32s32s", b"", b"SECOND")
             + (pack("<64s64s", b"first note", b"second note") if extra else b""))
    raw = bytearray(archive(key=11)[:-4] + names)
    pack_into("<I", raw, 24, 256 + len(names))
    pack_into("<I", raw, 1024 + 24, len(names))
    return raw


class VitaTableTests(unittest.TestCase):
    def test_multiple_filename_groups(self):
        names = grouped((b"Empty", []),
                        (b"Actors", [(b"hero", b"test/a.cat"), (b"guest", b"test/b.cat")]),
                        (b"Stages", [(b"stage", b"test/c.cat")]))
        rows = table(names, ".fnm")
        self.assertEqual([(r["kind"], r["key"]) for r in rows],
                         [("Actors", "hero"), ("Actors", "guest"), ("Stages", "stage")])
        self.assertEqual(rows[2]["offset"], 16 + 3*36 + 2*324)
        self.assertIn("test/c.cat", rows[2]["fields"])
        self.assertEqual(len(grouped((b"Cpk", [(b"k", b"one")]))), 376)

    def test_invalid_filenames(self):
        valid = grouped((b"A", [(b"test", b"one")]), (b"B", [(b"other", b"two")]))
        for off, value in ((0, 65), (4, 1), (12, 32), (48, 0xffffffff), (408, 2)):
            bad = valid.copy()
            pack_into("<I", bad, off, value)
            with self.subTest(offset=off), self.assertRaises(ValueError):
                table(bad, ".fnm")
        for bad in (valid[:-1], valid + b"\0", grouped((b"A", []))):
            with self.assertRaises(ValueError):
                table(bad, ".fnm")

    def test_addon_ids_and_descriptions(self):
        for keys, size in (([b"flag"], 176), ([b"top", b"bottom"], 208)):
            raw = addon(keys, [b"Example"])
            self.assertEqual(len(raw), size)
            row, = table(raw, ".ifo")
            self.assertEqual(row["offset"], size - 128)
            self.assertEqual(row["text"], "Example")
            for key in keys:
                self.assertIn(key.decode(), row["fields"])
        rows = table(addon([b"ID"], [b"First", b"Second"]), ".ifo")
        self.assertEqual([r["text"] for r in rows], ["First", "Second"])
        self.assertEqual([r["offset"] for r in rows], [48, 176])

    def test_addon_limits(self):
        valid = addon([b"one"], [b"sample"])
        for bad in (valid[:-1], valid + b"\0", valid[:8], addon([b"id"], []),
                    addon([b"x"]*257, [b"test"]*256)):
            with self.assertRaises(ValueError):
                table(bad, ".ifo")

    def test_multisection_cat(self):
        for version in (1, 3):
            for align in (16, 32, 64, 256):
                with self.subTest(version=version, align=align):
                    raw = archive(version, align)
                    rows = cat(raw)
                    self.assertEqual(rows, [(1, 0, 512, 3), (1, 1, 768, 5), (5, 0, 1280, 4)])
                    self.assertEqual([raw[p:p+n] for _, _, p, n in rows], [b"one", b"three", b"last"])

    def test_invalid_cat(self):
        for bad in (archive(version=2), archive(align=33), archive(key=1), archive()[:-1]):
            with self.assertRaises(ValueError):
                cat(bad)
        for off, value in ((16, 256), (36, 1), (264, 0), (280, 258), (284, 0xfffffffe)):
            bad = bytearray(archive())
            pack_into("<I", bad, off, value)
            with self.subTest(offset=off), self.assertRaises(ValueError):
                cat(bad)

    def test_ninja_placeholder(self):
        for tag in (1, 3, 5):
            raw = bytearray(pack("<7I", 1, 1, 0, 256, 256, tag, 1).ljust(256, b"\0")
                            + pack("<7I", 0, 1, tag, 256, 0, 256, 0))
            self.assertEqual(cat(raw), [])
            for offset in (8, 28, 255, 264, 280):
                bad = raw.copy()
                bad[offset] ^= 1
                with self.assertRaises(ValueError):
                    cat(bad)

    def test_parallel_labels(self):
        for width in (0, 64):
            raw = named_archive(width)
            result = cat_labels(raw, cat(raw))
            self.assertEqual(result[(1, 0)], ("", "first note" if width else ""))
            self.assertEqual(result[(1, 1)], ("SECOND", "second note" if width else ""))
            self.assertEqual(len(result), 2)
            for offset in (1280, 1284, 1288, 1292):
                bad = raw.copy()
                bad[offset] ^= 1
                self.assertEqual(cat_labels(bad, cat(bad)), {})
        self.assertEqual(cat_labels(archive(), cat(archive())), {})

    def test_unique_catalogue_paths(self):
        data = grouped((b"Assets", [(b"one", b"cos/File.cat")]))
        name = "romdata/cos/file.cat"
        self.assertEqual(table(data, ".fnm", [name])[0]["link"], name)
        for paths in ([name, "cos/File.cat"], [name, name], ["File.cat"], ["../cos/File.cat"]):
            self.assertNotIn("link", table(data, ".fnm", paths)[0])

    def test_named_cat_records(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            app = root / "app" / TITLE_ID
            write_sfo(app)
            rom = app / "romdata"
            rom.mkdir()
            (rom / "map.cat").write_bytes(named_archive())
            source = ProducingPerfection(root)
            values = list(data_rows(source, "romdata", "romdata/map.cat", 1))
            self.assertEqual(values[0]["text"], "first note")
            self.assertEqual(values[1]["text"], "SECOND")
            self.assertIn("second note", values[1]["fields"])
            self.assertEqual(values[1]["link"], "romdata/map.cat/1#1")
            source.assets.append(source.assets[3])
            self.assertNotIn("link",list(data_rows(source, "romdata", "romdata/map.cat", 1))[1])

    def test_browsing_and_companion_isolation(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            app = root / "app" / TITLE_ID
            write_sfo(app)
            rom = app / "romdata"
            rom.mkdir()
            (rom / "scene.cat").write_bytes(archive(align=256))
            (rom / "bad.cat").write_bytes(archive(align=4))
            (rom / "list.fnm").write_bytes(grouped((b"Files", [(b"scene", b"scene.cat")])))
            for n in (1, 3):
                code = f"NEPPCOS{n:09d}"
                dlc = root / "addcont" / TITLE_ID / code
                write_sfo(dlc, code, "ac")
                raw = addon([b"hat", b"shoes"], [b"Example"])
                (dlc / (code + ".ifo")).write_bytes(raw if n == 1 else raw[:-1])
            source = ProducingPerfection(root)
            found = {}
            for i, row in enumerate(source.assets):
                if row.status in ("cat", "table") or "IFO rows" in row.details:
                    found[row.name if not row.dlc else row.archive] = list(
                        data_rows(source, row.archive, row.name, i))
            self.assertEqual(len(found["romdata/scene.cat"]), 3)
            self.assertEqual(found["romdata/list.fnm"][0]["key"], "scene")
            self.assertEqual(found["romdata/list.fnm"][0]["link"], "romdata/scene.cat")
            self.assertEqual(found["NEPPCOS000000001"][0]["text"], "Example")
            self.assertEqual(next(r for r in source.assets if r.name.endswith("bad.cat")).status,
                             "unsupported")
            self.assertEqual(next(r for r in source.assets if r.archive == "NEPPCOS000000003")
                             .details["IFO status"], "unsupported")


if __name__ == "__main__":
    unittest.main()

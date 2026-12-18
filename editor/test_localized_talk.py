import unittest
from unittest.mock import patch
from pathlib import Path
import catalog
import local_cache


class TalkChecks(unittest.TestCase):
    def test_steam_variants_are_bound_to_build_path_and_index(self):
        self.assertEqual(len(catalog.STOCK),347)
        for path,(indexed,stock) in catalog.STOCK.items():
            with self.subTest(path=path):
                self.assertTrue(catalog.supported_variant(path,indexed,stock))
                self.assertFalse(catalog.supported_variant("dlc/"+path,indexed,stock))
                self.assertFalse(catalog.supported_variant(path,"0"*64,stock))
                self.assertFalse(catalog.supported_variant(path,indexed,"0"*64))
                with patch.object(catalog,"BUILD","other"):
                    self.assertFalse(catalog.supported_variant(path,indexed,stock))

    def test_stock_talk_and_unknown_file_before_indexing(self):
        path=next(p for p in catalog.STOCK if p.endswith("/event_talk__platform_pc_assets_all.bundle"))
        indexed,stock=catalog.STOCK[path]
        def plan():
            return local_cache._reuse_plan(Path("."),[(path,indexed)],{path:[1]}, {}, None)
        for digest in (stock,catalog.LOCALIZED_TALK[path][1]):
            with patch.object(catalog,"sha",return_value=digest):
                self.assertEqual(plan(),({},{path:digest}))
        with patch.object(catalog,"sha",return_value="f"*64):
            with self.assertRaisesRegex(ValueError,"f"*64):
                plan()
            with self.assertRaisesRegex(ValueError,"f"*64):
                local_cache._read_container((1,path,indexed,Path(path)))

    def test_exact_hashes_and_paths_only(self):
        for path, (indexed, translated) in catalog.LOCALIZED_TALK.items():
            for actual, expected, key, valid in (
                (translated, indexed, path, True), (indexed, indexed, path, True),
                ("0"*64, indexed, path, False), (translated, "1"*64, path, False),
                (translated, indexed, "dlc/"+path, False)):
                with self.subTest(path=key, actual=actual), patch.object(catalog, "sha", return_value=actual):
                    assets = catalog.GameAssets(Path("."), None)
                    if valid:
                        self.assertEqual(assets.checked_bundle(key, expected), Path(key))
                    else:
                        with self.assertRaises(ValueError):
                            assets.checked_bundle(key, expected)

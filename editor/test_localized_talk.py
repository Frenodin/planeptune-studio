import unittest
from unittest.mock import patch
from pathlib import Path
import catalog


class TalkChecks(unittest.TestCase):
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

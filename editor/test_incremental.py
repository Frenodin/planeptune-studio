import tempfile
import unittest
from pathlib import Path
import incremental
from editor import stored_zip


class Incremental(unittest.TestCase):
    def test_signed_sdk_export_uses_manifest_version(self):
        import json
        with tempfile.TemporaryDirectory() as work:
            root = Path(work)
            id = "local.svs.extender"
            source = root / "SDK/Runtime/local.svs.extender-1.0.0.svsmod"
            source.parent.mkdir(parents=True)
            output = root / "out"
            def put(key, version):
                manifest = json.dumps(dict(id=key,version=version)).encode()
                source.write_bytes(stored_zip([("manifest.json",manifest),("signature",b"signed data")]))
            put(id, "1.0.1")
            dst = incremental.publish_sdk(root, output, id)
            self.assertEqual(dst.name, "local.svs.extender-1.0.1.svsmod")
            self.assertEqual(dst.read_bytes(), source.read_bytes())
            stamp = dst.stat().st_mtime_ns
            self.assertEqual(incremental.publish_sdk(root,output,id).stat().st_mtime_ns, stamp)
            dst.rename(output / source.name)
            self.assertEqual(incremental.publish_sdk(root,output,id), output / source.name)
            self.assertEqual(len(list(output.glob("*.svsmod"))), 1)
            for key, version in [(id, "../../file"), (id, True), (id, "01.0.0"), ("local.svs.heroes","1.2.1")]:
                put(key,version)
                with self.assertRaises(ValueError):
                    incremental.publish_sdk(root, output, id)

    def test_reference(self):
        for entries in [[("manifest.json",b"")],[("a",b"123"),("русский/путь",bytes(range(256))*5000)]]:
            self.assertEqual(stored_zip(entries),b"".join(incremental.segments(entries)))

    def test_repair(self):
        with tempfile.TemporaryDirectory() as work:
            path=Path(work)/"check.svsmod"
            entries=[("a",b"abc")]
            def publish():return incremental.publish(path,incremental.segments(entries))
            self.assertTrue(publish())
            self.assertFalse(publish())
            path.write_bytes(path.read_bytes()[:-1]+b"1")
            self.assertTrue(publish())
            self.assertEqual(path.read_bytes(),stored_zip(entries))

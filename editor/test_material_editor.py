import base64
import io
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from catalog import game_assets, sha
from material_editor import MaterialReader, document, export_bundles, revision, save_changes
from model_preview import assembled
from stand import SOURCE


class MaterialEditing(unittest.TestCase):
    def test_native_roundtrip_and_shared_texture(self):
        from PIL import Image
        import UnityPy
        with tempfile.TemporaryDirectory() as tmp, game_assets(SOURCE) as assets:
            path = Path(tmp) / "materials.json"
            models = []
            for name in ("C5001_001", "C0100_001", "C0110_001", "W0101_001"):
                asset = assets.asset(name + ".prefab", "GameObject", False)["asset"]
                data = assembled(assets, asset, (), materials=True)
                keys = {m["key"] for m in data["materials"]}
                self.assertEqual(keys, {p["material"] for mesh in data["meshes"] for p in mesh["parts"]})
                self.assertTrue(all(m["uses"] and m["shader"] for m in data["materials"]))
                models.append(data["materials"])
            self.assertEqual([len(x) for x in models], [1, 9, 9, 1])
            body, sword = models[0][0], models[3][0]
            png = io.BytesIO()
            image = Image.new("RGBA", (16, 8), (190, 33, 155, 237))
            image.putpixel((0, 0), (7, 100, 25, 30))
            image.save(png, "PNG")
            texture = dict(name="Lily.png", png=base64.b64encode(png.getvalue()).decode())
            changes = {body["key"]: {"_MainTex": texture, "_BaseColor": {"values": [0.25, 0.5, 0.75, 1]},
                                      "_Outline_Width": {"values": [0.03]}},
                       sword["key"]: {"_BaseColor": {"values": [0.5, 1, 0.25, 1]}}}
            versions = {k: revision({}) for k in changes}
            originals = {m["bundle"]: sha(SOURCE / m["bundle"]) for m in (body, sword)}
            saved = save_changes(assets, path, dict(changes=changes, expected=versions))
            self.assertEqual(saved["total"], 2)
            self.assertEqual(document(path)["materials"], changes)
            with patch.dict("os.environ", SVS_EDITOR_MATERIAL_PROJECT=str(path)):
                slime = assets.asset("C5001_001.prefab", "GameObject", False)["asset"]
                scene = assembled(assets, slime, (), saved_appearance=True)
                painted = scene["meshes"][0]["parts"][0]["texture"]
                rgba = Image.open(io.BytesIO(base64.b64decode(scene["textures"][painted]))).getpixel((0, 0))
                self.assertEqual(rgba, (2, 50, 19, 30))
            with self.assertRaises(ValueError):
                save_changes(assets, path, dict(changes={body["key"]: {}}, expected=versions))
            with self.assertRaises(ValueError):
                save_changes(assets, path, dict(changes={body["key"]: {"_BumpScale": {"values": [99]}}},
                                                expected=saved["revisions"]))
            source, _ = MaterialReader(assets).resolve(body["key"])
            native = source.read()
            tex_id = dict(native.m_SavedProperties.m_TexEnvs)["_MainTex"].m_Texture.path_id
            tex_bytes = source.assets_file.objects[tex_id].get_raw_data()
            original_ids = set(source.assets_file.objects)
            output = export_bundles(assets, path)
            self.assertEqual(set(output["bundles"]), set(originals))
            for relative, digest in originals.items():
                self.assertEqual(sha(SOURCE / relative), digest)
            result = UnityPy.load((Path(output["path"]) / body["bundle"]).read_bytes())
            member = next(m for m in result.assets if m.name == body["member"])
            modified = member.objects[int(body["pathID"])].read().m_SavedProperties
            color = dict(modified.m_Colors)["_BaseColor"]
            self.assertEqual([color.r, color.g, color.b, color.a], [0.25, 0.5, 0.75, 1])
            self.assertAlmostEqual(dict(modified.m_Floats)["_Outline_Width"], 0.03)
            ptr = dict(modified.m_TexEnvs)["_MainTex"].m_Texture
            self.assertNotEqual(ptr.path_id, tex_id)
            self.assertEqual(ptr.read().image.convert("RGBA").tobytes(), image.tobytes())
            self.assertEqual(member.objects[tex_id].get_raw_data(), tex_bytes)
            self.assertEqual(set(member.objects) - original_ids, {ptr.path_id})
            header = next(o.read() for o in member.objects.values() if o.type.name == "AssetBundle")
            self.assertIn(ptr.path_id, [p.path_id for p in header.m_PreloadTable])
            saved = save_changes(assets, path, dict(changes={body["key"]: {}}, expected=saved["revisions"]))
            self.assertEqual(saved["total"], 1)
            self.assertEqual(list(document(path)["materials"]), [sword["key"]])

    def test_variant_layers_and_concurrent_save(self):
        from copy import deepcopy
        from material_editor import compose, material_revision
        with tempfile.TemporaryDirectory() as tmp, game_assets(SOURCE) as assets:
            path = Path(tmp) / "materials.json"
            asset = assets.asset("C5001_001.prefab", "GameObject", False)["asset"]
            body = assembled(assets, asset, (), materials=True)["materials"][0]
            key = body["key"]
            red = {"values": [1, 0, 0, 1]}
            green = {"values": [0, 1, 0, 1]}
            base = {"field": "_BaseColor", "enabled": True, "edit": red}
            stack = {"active": 0, "items": [
                {"name": "A", "layers": [base, dict(base, edit=green, enabled=False)]},
                {"name": "B", "layers": [dict(base), dict(base, edit=None)]}]}
            legacy = save_changes(assets, path, dict(changes={key: {"_BaseColor": red}}, expected={key: revision({})}))

            def commit(expected):
                return save_changes(assets, path, dict(changes={key: compose(stack)}, expected=expected,
                                                        variants={key: deepcopy(stack)}))["revisions"]

            v1 = commit(legacy["revisions"])
            self.assertEqual(document(path)["materials"][key]["_BaseColor"], red)
            self.assertEqual(material_revision(document(path), key), v1[key])
            stack["items"][1]["name"] = "B2"
            v2 = commit(v1)
            self.assertNotEqual(v1, v2)
            before = path.read_bytes()
            with self.assertRaises(ValueError):
                commit(v1)
            with self.assertRaises(ValueError):
                export_bundles(assets, path, v1)
            with self.assertRaises(ValueError):
                save_changes(assets, path, dict(changes={key: {}}, expected=v2))
            stack["items"][0]["layers"][1]["field"] = "unknown"
            with self.assertRaises(ValueError):
                commit(v2)
            self.assertEqual(path.read_bytes(), before)
            stack["items"][0]["layers"][1]["field"] = "_BaseColor"
            stack["active"] = 1
            v3 = commit(v2)
            self.assertEqual(document(path)["materials"], {})
            with self.assertRaises(ValueError):
                export_bundles(assets, path)
            stack["items"][1]["layers"][1]["enabled"] = False
            commit(v3)
            self.assertEqual(document(path)["materials"][key]["_BaseColor"], red)
            stack["active"] = -1
            with self.assertRaises(ValueError):
                compose(stack)


if __name__ == "__main__":
    unittest.main()

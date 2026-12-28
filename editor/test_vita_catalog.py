"""Exercise Preview 3 using isolated fixtures, optionally a read-only PCSE00400 folder."""
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from producing_perfection import ProducingPerfection
from test_vita_support import fixture, gxt, tmd
from test_producing_perfection import write_sfo
import vita_bindings
import vita_catalog


class Catalogue(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)/"source"
        self.history = self.root.parent/"checks"
        self.rom = fixture(self.root)

    def scan(self):
        game = ProducingPerfection(self.root)
        vita_catalog.remember(game, self.history)
        return game

    def test_compare_after_change(self):
        first = self.scan()
        self.assertEqual(first.assets[0].details["Scan"],"first")
        (self.rom/"unknown.png").unlink()
        (self.rom/"test.gxt").write_bytes(b"bad")
        second = self.scan()
        self.assertEqual(second.assets[0].details["Removed"],"1")
        self.assertFalse(any("Gained" in r.details for r in second.assets))
        (self.rom/"test.gxt").write_bytes(gxt())
        (self.rom/"a.gxt").write_bytes(gxt())
        third = self.scan()
        updates = {r.name:r.details["Change"] for r in third.assets if "Gained" in r.details}
        self.assertEqual(updates,{"romdata/test.gxt":"changed","romdata/a.gxt":"added"})
        self.assertFalse(any("Change" in r.details for r in self.scan().assets))
        self.assertNotIn(str(self.root),next(self.history.glob("*.json")).read_text())

    def test_corrupt_baseline_and_wrong_edition(self):
        game = self.scan()
        next(self.history.glob("*.json")).write_text("{")
        self.assertEqual(self.scan().assets[0].details["Scan"], "reset")
        with self.assertRaises(ValueError):
            vita_catalog.compare({"title":"Other","entries":[]},game.report())
        vita_catalog.remember(game,self.rom/"cache")
        self.assertFalse((self.rom/"cache").exists())

    def test_reordered_records_and_earlier_schema(self):
        before = self.scan().report()
        after = self.scan().report()
        before["entries"].reverse()
        for row in before["entries"]:
            row["details"].pop("Groups")
        self.assertEqual(vita_catalog.compare(before,after),[])

    def test_addon_and_voices(self):
        for lang in ("sound","sound/en"):
            folder = self.rom/lang
            folder.mkdir()
            for ext in (".awb",".acb"):
                (folder/("vo_live"+ext)).write_bytes(b"invalid")
        (folder/"se_adv.acb").write_bytes(b"invalid")
        pack = self.root/"addcont/PCSE00400/NEPPOBJ000000001"
        write_sfo(pack,pack.name,"ac")
        game = self.scan()
        self.assertEqual(game.report()["groups"]["concert"],5)
        self.assertEqual(game.report()["audio_pairs"],2)
        self.assertEqual(game.assets[1].details["Owner"],"Neptune")
        self.assertEqual(game.assets[2].status,"missing")
        for i,row in enumerate(game.assets):
            if "Peer" in row.details:
                other = game.assets[int(row.details["Peer"])]
                self.assertEqual(other.details["Peer"], str(i))
                self.assertEqual(other.archive,row.archive)
                self.assertEqual(row.status,"unreadable")
            if row.name.endswith("se_adv.acb"):
                self.assertEqual(row.details["Pair status"],"absent")

    def test_material_slot_and_animation_fallback(self):
        import vita_tamsoft
        (self.rom/"actor.tmd").write_bytes(tmd())
        (self.rom/"actor.slot0.gxt").write_bytes(gxt())
        game = self.scan()
        i,row = next((i,r) for i,r in enumerate(game.assets) if r.name.endswith("actor.tmd"))
        self.assertEqual(row.details["Diffuse"],"1 / 1")
        self.assertEqual(vita_tamsoft.model(game,row.archive,row.name,i)["missingDiffuse"],0)
        (self.rom/"actor.slot0.gxt").unlink()
        self.assertEqual(vita_tamsoft.model(game,row.archive,row.name,i)["missingDiffuse"],1)

    def test_ambiguity_and_missing_bones(self):
        from PIL import Image
        (self.rom/"actor.tmd").write_bytes(tmd())
        (self.rom/"actor.gxt").write_bytes(gxt())
        Image.new("RGB",(4,4)).save(self.rom/"actor.png")
        actor = next(r for r in self.scan().assets if r.name.endswith("actor.tmd"))
        self.assertEqual(actor.details["Ambiguous slots"],"0")
        self.assertFalse(actor.bindings)
        self.assertIn("Character1_Hips",actor.details["SvS missing"])

    def test_svs_id_map(self):
        from action_u_mesh import joint_labels
        ids = list(joint_labels())
        targets,missing = vita_bindings.skeleton(ids)
        self.assertFalse(missing)
        self.assertEqual(targets[3502629220],"Character1_Hips")
        self.assertEqual(targets[165002967],"Character1_Head")
        subset, missing = vita_bindings.skeleton(ids+ids[:1],["Character1_Hips","Character1_Head","Character1_Head"])
        self.assertFalse(subset)
        self.assertIn("Character1_Head",missing)
        self.assertIn("Character1_Hips",missing)

    @unittest.skipUnless(os.environ.get("PP_ROOT"),"local PCSE00400 copy")
    def test_local_links(self):
        source=ProducingPerfection(os.environ["PP_ROOT"])
        for i,row in enumerate(source.assets):
            if "Peer" in row.details:
                self.assertEqual(source.assets[int(row.details["Peer"])].details["Peer"],str(i))
            self.assertIn("Groups",row.details)
        self.assertEqual(vita_catalog.compare(source.report(),json.loads(json.dumps(source.report()))),[])


if __name__ == "__main__":
    unittest.main()

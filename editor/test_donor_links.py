import unittest
from unittest.mock import patch

from donor_links import slots, read
from donor_sets import catalogue


class LinkTests(unittest.TestCase):
    def test_explicit_and_unmapped_surfaces(self):
        view = dict(parts=dict(body=[0, 1], hair=[0], detail=[0]),
                    surfaces=dict(body=["body_c.png", "body_c.png"], hair=["hair_c.dds"]))
        self.assertEqual(slots(view), [
            dict(name="body", triangles=2, images=["body_c.png"]),
            dict(name="hair", triangles=1, images=["hair_c.dds"]),
            dict(name="detail", triangles=1, images=[])])

    def test_different_sets_and_same_mesh(self):
        actor = dict(playerId=1, player="Example", defaults=dict(costume=1929),
                     forms=dict(normal=dict(mesh="same.ism2", portrait="p.tid", textureRoot="001/",
                                            item="First", itemId=1929)),
                     gear=dict(costume=[dict(id=1930, name="Second", mesh="same.ism2", textureRoot="002/")]))
        with patch("donor_sets.players", return_value=[actor]):
            items = catalogue(type("TestGame", (), dict(game=2))())
        self.assertEqual([(v["id"], v["textureRoot"]) for v in items], [(1929, "001/"), (1930, "002/")])
        self.assertEqual(items[0]["portrait"], "p.tid")
        self.assertNotIn("portrait", items[1])

    def test_rejects_mismatched_entry(self):
        with patch("rebirth_build.open_donor") as factory:
            source = factory.return_value
            source.game = 2
            source.choose.return_value.index = 123
            with self.assertRaisesRegex(ValueError, "ID / size"):
                read("root", "reader", 2, "data/base.pac", "body.ism2", 7)
            source.read.assert_not_called()

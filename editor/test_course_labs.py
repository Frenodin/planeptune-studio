import unittest

from course_labs import command, costumes, scene_lab


class CourseLabTest(unittest.TestCase):
    def test_requires_matching_outfit_not_only_shared_mesh(self):
        item = dict(id=1930, name="Dress", mesh="body", textureSet=2, textureRoot="texture/002/")
        other = dict(item, id=1929, textureSet=1, textureRoot="texture/001/")
        hero = dict(id="1", forms=dict(normal="body"), gear=dict(costume=[item, other]))
        self.assertEqual([r["target"] for r in costumes([hero])["rows"]], [True, False])
        for bad in (dict(item, mesh="wrong"), dict(item, textureSet=1), dict(item, textureRoot="texture/001/")):
            with self.assertRaises(ValueError):
                costumes([dict(hero, gear=dict(costume=[bad]))])

    def test_wrong_line_or_command(self):
        scene = dict(id=10230, delimiter=",", lines=[dict(line=13, speaker="Ram", text="A", voice="000010230080001")],
                     blocks=[dict(anchor=13, text="")])
        for key, text in [(12, "eWAIT_TIME,0.5,\neRUN,"), (13, "eWAIT_TIME,5,\neRUN,"), (13, "eWAIT_TIME,0.5,")]:
            self.assertFalse(scene_lab(scene, False, dict(anchor=key, pause=text))["ok"])
        with self.assertRaises(ValueError):
            scene_lab(dict(scene, id=10231), False, {})

    def test_cannot_save(self):
        with self.assertRaises(ValueError):
            command(None, None, dict(lab="save"))

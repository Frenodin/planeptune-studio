from pathlib import Path
import tempfile
import unittest

from catalog import game_assets
from dialogue_editor import load_scene, save_scene
from dialogue_layout import control_issues, font_metrics, inspect_layout, measure, pair_lines, widths
from stand import SOURCE


class DialogueLayoutTests(unittest.TestCase):
    def test_control_markers(self):
        for marker in ("{0}", "{2:D2}", "{hero}", "<color=#2FA4C1>", "</color>", "#NAME", "%2$s", r"\key[Start]", "\n"):
            self.assertTrue(control_issues("a"+marker+"b", "ab"), marker)
        self.assertTrue(control_issues("{0} {0} %s", "{0} %s"))
        self.assertTrue(control_issues("<b>{0}</b>", "<b></b>{0}"))
        self.assertTrue(control_issues("text", "text #NAME"))
        self.assertFalse(control_issues("<b>A</b>\n{0}", "<b>Б</b>\n{0}"))

    def test_distinct_voices_and_unvoiced_lines(self):
        def row(n, voice, op="eTALK_SET_ALL"):
            return dict(line=n, voice=voice, op=op)
        ru = [row(1, "A"), row(2, "A"), row(3, "B"), row(4, "0")]
        en = [row(1, "C"), row(2, "A"), row(4, "0"), row(5, "A"), row(6, "B", "WIPE_TALK")]
        result = [(x and x["line"], y and y["line"]) for x, y in pair_lines(ru, en)]
        self.assertEqual(result, [(1, 2), (2, 5), (3, None), (4, 4), (None, 1), (None, 6)])

    def test_width_height_name_and_fallback(self):
        def check(value, name="", op="eTALK_SET_ALL"):
            return measure(dict(line=1, scriptLine=1, voice="0", speaker=name, original=value,
                                op=op), value, False, 0, {"i": .22, "W": 1})
        self.assertFalse(check("i"*26)["issues"])
        self.assertTrue(check("W"*26)["issues"])
        self.assertFalse(check("i\n"*3+"i")["issues"])
        self.assertTrue(check("i\n"*4+"i")["issues"])
        self.assertTrue(check("i", "W"*13)["issues"])
        self.assertTrue(check("i\ni\ni", op="WIPE_TALK")["issues"])
        self.assertTrue(check("iЯ")["warnings"])
        self.assertTrue(check("")["issues"])
        self.assertEqual(check("<b>i</b><br>i")["plain"], "i\ni")
        with self.assertRaises((ValueError, IndexError)):
            font_metrics(b"invalid")

    def test_saved_peer_and_unsaved_draft(self):
        with tempfile.TemporaryDirectory() as d, game_assets(SOURCE) as assets:
            path = Path(d)/"review.svsdialogue.json"
            ru = load_scene(assets, path, 1230, False)
            en = load_scene(assets, path, 1230, True)
            first = en["lines"][0]
            text = first["text"]+" "+"W"*100
            save_scene(assets, path, 1230, True, dict(asset=en["source"]["asset"],sha256=en["source"]["sha256"],
                       changes={str(first["line"]):dict(text=text,expected=first["text"])}))
            saved = path.read_bytes()
            drafts = {str(r["line"]): r["text"] for r in ru["lines"]}
            drafts[str(ru["lines"][0]["line"])] = "i"
            request = dict(asset=ru["source"]["asset"],script=ru["script"],style=0,drafts=drafts)
            review = inspect_layout(assets, path, 1230, False, request)
            pair = review["rows"][0]
            self.assertEqual((len(review["rows"]),pair["bg"]),(10,116))
            self.assertTrue(any("LEN" in issue for issue in pair["en"]["issues"]))
            self.assertEqual((pair["ru"]["text"],pair["en"]["text"]),("i",text))
            self.assertEqual(pair["ru"]["voice"],pair["en"]["voice"])
            self.assertGreater(review["ruGlyphs"], 100)
            self.assertGreater(review["enGlyphs"], 90)
            self.assertGreater(widths(assets,True)["W"],widths(assets,True)["i"])
            with self.assertRaises(ValueError):
                inspect_layout(assets, path, 1230, False, dict(request, script="stale"))
            self.assertEqual(path.read_bytes(),saved)

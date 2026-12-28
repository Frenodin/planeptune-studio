from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from donor_sound_names import dialogue_waves


class DialogueLinks(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()
        self.row = dict(kind="dialogue", key="12345679", voiceId=12345678,
                        link="speaker", offset=10)

    def resolve(self, cues):
        (self.root / "data").mkdir()
        for ext in ("xsb", "xwb"):
            (self.root / f"data/SOUND.{ext}").touch()
        mono = (44100, (44100 << 5) | 4, 0, 100)
        stereo = (44100, (44100 << 5) | 8, 0, 200)
        with patch("donor_media.bank", return_value=[mono, mono, stereo]), \
                patch("donor_sound_names.cues", return_value=cues):
            return list(dialogue_waves(self.root, [self.row]))

    def test_voice_field_takes_precedence_over_line_number(self):
        rows = self.resolve([("sound", 1, "12345678"), ("sound", 0, "12345678e"),
                             ("sound", 0, "12345679")])
        self.assertIs(rows[0], self.row)
        self.assertEqual(rows[0]["link"], "speaker")
        self.assertEqual([(r["kind"], r["key"], r["offset"]) for r in rows[1:]],
                         [("SE_WAVE", "1", 38), ("SE_WAVE", "0", 38)])

    def test_no_guess_on_ambiguous_or_non_voice_tracks(self):
        rows = self.resolve([("sound", 0, "12345678"), ("sound", 1, "12345678"),
                             ("sound", 2, "12345678e"), ("other", 0, "12345678e")])
        self.assertEqual(rows, [self.row])

    def test_missing_bank_keeps_dialogue(self):
        self.assertEqual(list(dialogue_waves(self.root, [self.row])), [self.row])

    def test_unvoiced_line_does_not_use_its_own_number(self):
        self.row["voiceId"] = 0
        self.assertEqual(self.resolve([("sound", 1, self.row["key"])]), [self.row])

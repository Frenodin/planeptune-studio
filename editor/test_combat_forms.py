"""Battle forms workspaces and compatibility checks without launching the game."""
from copy import deepcopy
import os
from pathlib import Path
import tempfile
import unittest

import combat_forms as forms
import workspace as ws


class BattleForms(unittest.TestCase):
    def test_entry_rule(self):
        pair = dict(normal=forms.stock(), hdd=forms.stock())
        doc = dict(format=1, build=ws.BUILD, forms={"1":pair})
        forms.validate(doc, [])
        for level,threshold,fee in [(1,1,0),(99,100,99),(30,65,15)]:
            pair["entry"] = dict(level=level,threshold=threshold,fee=fee)
            forms.validate(doc, [])
        for key, value in (("level",0),("level",100),("level",True),("threshold",101),
                           ("threshold",0),("fee",-1),("fee",65),("fee",1.5),("other",1)):
            bad = deepcopy(doc)
            bad["forms"]["1"]["entry"][key] = value
            with self.assertRaises(ValueError):
                forms.validate(bad, [])

    def test_strict_slot_types(self):
        opts = [dict(id=1011, owners=[1], action="combo", kind="chain"),
                dict(id=2041, owners=[2], action="other", kind="sp")]
        normal = forms.stock()
        normal["skills"][1] = 1011
        doc = dict(format=1, build=ws.BUILD, forms={"1": dict(normal=normal, hdd=forms.stock())})
        forms.validate(doc, opts)
        for field, i, value in (("skills", 0, 1011), ("skills", 8, 2041), ("skills", 10, True),
                                ("skills", 11, 9999), ("rates", 0, 0), ("rates", 5, 301), ("rates", 7, 1.1)):
            bad = deepcopy(doc)
            bad["forms"]["1"]["normal"][field][i] = value
            with self.assertRaises(ValueError):
                forms.validate(bad, opts)

    @unittest.skipUnless(os.environ.get("SVS_LOOK_GAME"), "SVS_LOOK_GAME")
    def test_project(self):
        game = Path(os.environ["SVS_LOOK_GAME"])
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            info = ws.command(game,None,dict(cmd="create",name="Battle"),base)
            path = Path(info["folder"])/forms.FILE
            def command(cmd, hero, **kwargs):
                return ws.command(game,None,dict(cmd=cmd,key=info["key"],hero=hero,**kwargs),base)
            first = command("form-open",1)
            self.assertNotIn("entry",first["pair"])
            self.assertFalse(path.exists())
            self.assertEqual(len(first["options"]),240)
            pair = deepcopy(first["pair"])
            pair["hdd"]["skills"][11] = 2051
            pair["normal"]["rates"][0] = 150
            saved = command("form-save",1,expected=None,pair=pair)
            self.assertEqual(saved["pair"], pair)
            before = path.read_bytes()
            with self.assertRaises(ValueError):
                command("form-save",2,expected=None,pair=pair)
            self.assertEqual(path.read_bytes(), before)
            command("form-save",2,expected=saved["revision"],pair=pair)
            self.assertEqual(command("form-open",1)["pair"],pair)
            both = path.read_bytes()
            self.assertNotEqual(both, before)
            for cmd, expected in (("undo", before), ("redo", both)):
                info = ws.command(game,None,dict(cmd="list",key=info["key"]),base)
                info = ws.command(game,None,dict(cmd=cmd,key=info["key"],cursor=info["cursor"],revision=info["revision"]),base)
                self.assertEqual(path.read_bytes(),expected)
            with self.assertRaises(ValueError):
                command("form-open",9)
            pair = dict(normal=forms.stock(), hdd=forms.stock(),entry=dict(level=30,threshold=65,fee=15))
            saved = command("form-save",1,expected=command("form-open",1)["revision"],pair=pair)
            self.assertEqual(command("form-open",1)["pair"],pair)
            pair["entry"] = None
            command("form-save",1,expected=saved["revision"],pair=pair)
            self.assertEqual(command("form-open",1)["pair"],first["pair"])

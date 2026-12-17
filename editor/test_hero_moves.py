import unittest
from unittest.mock import patch
import hero_moves


class MoveSets(unittest.TestCase):
    def setUp(self):
        self.rows=[dict(skill=1001,code=30021,available=True),dict(skill=1051,code=50000,available=True)]
        self.selected=dict(skill=1001,code=30021,clip="021",percent=35)
        self.draft=dict(prototype=1)

    def test_require_exact_action_and_form(self):
        with patch.object(hero_moves,"targets",return_value=self.rows):
            def plan(items,kind="normal",battle=False):
                return hero_moves.plan(None,self.draft,dict(moves={kind:items},battle=battle),dict(forms={"normal":{}}))
            self.assertEqual(plan([self.selected]),dict(normal=[self.selected]))
            for edit in (dict(skill=1002),dict(code=50000),dict(clip=""),dict(percent=-1),dict(percent=100)):
                with self.assertRaises(ValueError):plan([dict(self.selected,**edit)])
            with self.assertRaises(ValueError):plan([self.selected]*2)
            with self.assertRaises(ValueError):plan([self.selected],"hdd")
            with self.assertRaises(ValueError):plan([self.selected],battle=True)

    def test_mapped_and_template(self):
        ref=dict(sha="test",address="normal")
        rows=[dict(r,game=2) for r in self.rows]
        rows[0].update(motion="x",clip="021",fx=dict(code=30021,percent=34))
        rows[1]["power"]=[-10]
        self.draft["normalRig"]=dict(ref,moves=rows)
        output=dict(normalRig=ref)
        with patch.object(hero_moves,"targets",return_value=self.rows),patch("donor_motion.read",return_value=([],[],0)),patch("import_checks.motion"):
            def verify():hero_moves.verify(None,None,self.draft,output,{"test":{}})
            verify()
            self.assertEqual(ref["moves"][0]["fx"]["percent"],34)
            self.assertNotIn("motion",ref["moves"][1])
            self.assertNotIn("power",ref["moves"][1])
            rows[0]["fx"]["code"]=30031
            with self.assertRaises(ValueError):verify()
            rows[0]["fx"]["code"]=30021
            rows[1]["clip"]="012"
            with self.assertRaises(ValueError):verify()
            rows.pop()
            with self.assertRaises(ValueError):verify()

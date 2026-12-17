import json
from pathlib import Path
import tempfile
import unittest

import workspace as ws
from group_templates import DEFAULT


class GroupTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.base = Path(tmp.name)
        self.info = ws.command(None, None, dict(cmd="create", name="Group test"), self.base)
        self.root = Path(self.info["folder"])
        folder = self.root/"Maps"
        folder.mkdir()
        self.paths = [folder/f"{n}.svsmap.json" for n in (1, 2)]
        for n, path in enumerate(self.paths, 1):
            ws.save(path, dict(format=1, map=n, build=ws.BUILD, source="fixture", changes={},
                    groups={"pair":["a","b"], "other":["a"]},
                    groupOrigins={k:dict(name=k, px=n*20+dx, py=n, pz=0) for k,dx in (("a",-1),("b",1))}))
        self.call("groups-list")
        self.action("create", group="1/pair", title="pair")
        self.pid = self.info["patterns"][0]["id"]
        self.action("bind", group="2/pair", pattern=self.pid)

    def call(self, cmd, **args):
        self.info = ws.command(None, None, dict(cmd=cmd, key=self.info["key"], cursor=self.info["cursor"],
                                                revision=self.info["revision"], **args), self.base)

    def action(self, action, **args):
        self.call("groups-preview", action=action, **args)
        self.call("groups-apply", groupTicket=self.info["groupTicket"], action=action, **args)

    def update(self, **args):
        self.action("update", pattern=self.pid, values=dict(DEFAULT, **args))

    def local(self):
        return json.loads(self.paths[1].read_bytes())

    def test_pivot_and_history(self):
        before = [f.read_bytes() for f in self.paths]
        self.update(angle=90, scale=2, x=3)
        after = [f.read_bytes() for f in self.paths]
        for raw in after:
            a, b = json.loads(raw)["changes"].values()
            self.assertAlmostEqual(a["z"], 2)
            self.assertAlmostEqual(b["z"], -2)
            self.assertAlmostEqual(a["x"], 4)
            self.assertAlmostEqual(b["x"], 2)
        self.call("undo")
        self.assertEqual(before, [f.read_bytes() for f in self.paths])
        self.call("redo")
        self.assertEqual(after, [f.read_bytes() for f in self.paths])

    def test_coinciding_override_and_unlink(self):
        self.update(scale=1.2)
        local = self.local()
        local["changes"]["a"].update(scale=1.4, tiltX=7)
        ws.save(self.paths[1], local)
        self.call("groups-list")
        self.update(scale=1.4)
        self.update(scale=1.8, y=2)
        changed = self.local()["changes"]
        self.assertEqual(changed["a"]["scale"], 1.4)
        self.assertEqual(changed["a"]["tiltX"], 7)
        self.assertEqual(changed["a"]["y"], 2)
        self.assertEqual(changed["b"]["scale"], 1.8)
        self.action("unlink", group="2/pair")
        self.update(scale=1.6)
        self.assertEqual(changed, self.local()["changes"])

    def test_overlap_stale_and_invalid(self):
        with self.assertRaises(ValueError):
            self.action("bind", group="1/other", pattern=self.pid)
        with self.assertRaises(ValueError):
            self.update(scale=0)
        params = dict(action="update", pattern=self.pid, values=dict(DEFAULT, y=1))
        self.call("groups-preview", **params)
        ticket = self.info["groupTicket"]
        pristine = self.paths[0].read_bytes()
        ws.save(self.paths[1], dict(self.local(), changes={"a":dict(DEFAULT, px=0, py=2, pz=0, name="a")}))
        with self.assertRaises(ValueError):
            self.call("groups-apply", groupTicket=ticket, **params)
        self.assertEqual(pristine, self.paths[0].read_bytes())

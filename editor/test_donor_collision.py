"""CMS and its neighboring collision file must agree before the preview opens."""
from types import SimpleNamespace
import struct
import unittest

import donor_collision as collision


def preset(records):
    out = struct.pack("<4I", 110, 0x150964AA, len(records)+1, len(records))
    for label, slot, mask in records:
        out += struct.pack("<6I", 0x86608BFF, slot+1, 110, slot, 0, len(label))
        out += label+struct.pack("<3I", 0, mask, 0)
    return out


def section(game, labels, records):
    points = struct.pack("<16f", 0,0,0,0, 1,0,0,0, 1,1,0,0, 0,1,0,0)
    faces = struct.pack("<6I", 0,1,2, 0,2,3)
    header = struct.pack("<14I", 56,120,144,152,160,160,176,4,6,0,192,2,200,200+sum(map(len,labels)))
    data = header+points+faces+bytes(48)+struct.pack("<2I",3,3)+b"".join(labels)+struct.pack("<2I",*map(len,labels))
    kind = "bin" if game==12 else "collision"
    names = ("001/MAP/collision."+kind+"#0", "001/MAP/collision.cms#1")
    return SimpleNamespace(game=game, resolve=lambda a,n,i,k:(1,i,k[0]),
        table=lambda i:(None,[(0,0,kind,0x150964AA),(0,0,"cms",0)]),
        name=lambda i,j:names[j], read=lambda i,j,k:data if j else preset(records))


class GxSectionTests(unittest.TestCase):
    def test_scene_only_presets_match_exact_csd_and_never_adopt_adjacent_mesh(self):
        labels=[(b"col_camera",0,3),(b"col_ground001",1,3),(b"col_ground001_a",2,1)]
        raw=preset(labels)+struct.pack("<I",4)+b"test"+bytes(8)
        name="057/f150b0b4-150964aa.collision#1384"
        scene="057/f150b0b4-78ee6cef.csd#1385"
        entries={("csd",7):1385,("cms",8):1387}
        s=SimpleNamespace(game=21,resolve=lambda *args:(57,1384,None),
            table=lambda i:("arc",{1384:(5,6,"collision",7,0x150964aa)}),
            find=lambda i,k,token:entries.get((k,token)),name=lambda i,j:{1385:scene}[j],
            read=lambda *args:raw)
        def inspect():
            return list(collision.scene_presets(s,"arc",name,93738))
        rows=inspect()
        self.assertEqual(rows[0]["link"],scene)
        self.assertEqual([x["key"] for x in rows[1:]],["0","1","2"])
        self.assertTrue(all(x["kind"]=="CSD_PRESET" for x in rows[1:]))
        self.assertIn("0x1",rows[3]["text"])
        entries["cms",7]=123
        with self.assertRaises(ValueError):inspect()
        del entries["cms",7]
        raw=raw[:-1]
        with self.assertRaises(ValueError):inspect()
        del entries["csd",7]
        with self.assertRaises(ValueError):inspect()

    def test_virtual_stars_matches_labels_not_slot_and_keeps_unused_preset(self):
        a,b = b"Col_Ground",b"Col_Wall"
        s = section(12,[a,b],[(b,0,3),(a,1,5),(b"absent",2,1)])
        c = collision.Collision(s,"a",s.name(1,1),1)
        self.assertEqual([x[-1]["mask"] for x in c.parts],[5,3])
        rows = list(c.rows())
        self.assertEqual(rows[0]["link"],s.name(1,0))
        self.assertEqual(rows[3]["kind"],"CMS_UNUSED")
        self.assertEqual(rows[3]["text"],"absent")
        mesh = collision.model(s,"a",s.name(1,1)+"@layer/1",1)
        self.assertEqual(len(mesh["meshes"][0]["parts"]),1)
        self.assertEqual(len(c.mesh()["meshes"][0]["parts"]),2)

    def test_repeated_viir_label_uses_slot_and_links_back(self):
        a = b"Col_Area"
        s = section(21,[a,a],[(a,1,5),(a,0,1)])
        c = collision.Collision(s,"a",s.name(1,0),0)
        self.assertEqual([x[-1]["mask"] for x in c.parts],[1,5])
        self.assertEqual(next(c.rows())["link"],s.name(1,1))
        for end in ("-1","2","1.5","3/2",""):
            with self.assertRaises(ValueError):
                collision.model(s,"a",s.name(1,0)+"@layer/"+end,0)

    def test_mismatch_and_truncation(self):
        a = b"Col_Area"
        s = section(12,[a,b"Col_Wall"],[(a,0,1)])
        with self.assertRaises(ValueError):
            collision.Collision(s,"a",s.name(1,0),0)
        with self.assertRaises(ValueError):
            collision.presets(preset([(a,0,1)])[:-1])
        self.assertFalse(collision.supported(21,s.name(1,0)))

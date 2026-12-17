import struct
import unittest

import numpy as np
from action_u_mesh import merge_processor, skeleton
from megatag import character_table
from test_action_u import cat_rig


def table(code=b"g00"):
    rows=[struct.pack("<4I",4,0,32,64)]
    for name in (b"CHARA",b"CHARACOS",b"PPARTS",b"ACC"):
        rows.append(struct.pack("<32sI",name,int(name==b"PPARTS")))
        if name==b"PPARTS":
            rows.append(struct.pack("<128s196s",code,b"chara/00/g00Pro00_00.cat"))
    return b"".join(rows)


class MegaTagTests(unittest.TestCase):
    def test_group_lookup(self):
        raw=table()
        index=character_table(raw)
        row=index["PPARTS","g00","chara/00/g00Pro00_00.cat"]
        self.assertEqual(raw[row["offset"]:].split(b"\0")[0],b"chara/00/g00Pro00_00.cat")
        self.assertFalse(character_table(table(b"g01")))

    def test_broken_table(self):
        for raw in (table()[:-1],table()+b"x",table().replace(b"PPARTS",b"CHARA ")):
            with self.assertRaises(ValueError):
                character_table(raw)

    def test_edition_specific_bones(self):
        for n in (51,63):
            ids=cat_rig(n,24,43,47)
            labels=skeleton(ids)
            self.assertEqual((labels[27],labels[47]),("L_hand","L_leg_01"))
            ids[10],ids[27]=ids[27],ids[10]
            self.assertEqual(skeleton(ids)[10],"L_hand")
            ids[47]=999
            with self.assertRaises(ValueError):skeleton(ids)

    def join(self,change=None):
        ids=list(range(13))
        rest=np.repeat(np.eye(4)[None],25,axis=0)
        data=dict(ids=list(range(25)),parents=list(range(-1,24)),rest=rest,joints=np.array([[0,10,13,24]]))
        if change:change(data)
        names=["base"+str(i) for i in range(16)]
        parents=list(range(-1,15))
        matrices=[np.eye(4) for _ in names]
        report=merge_processor(dict(ids=ids),data,names,parents,matrices)
        return report,data,parents

    def test_processor_palette(self):
        report,data,parents=self.join()
        self.assertEqual(report["shared"],13)
        self.assertEqual(data["joints"].tolist(),[[0,10,16,27]])
        self.assertEqual(parents[16],12)

    def test_binding_rejects_mismatch(self):
        for edit in (lambda d:d["parents"].__setitem__(7,2),
                     lambda d:d["rest"].__setitem__((8,1,3),0.1),
                     lambda d:d["ids"].__setitem__(21,10)):
            with self.assertRaises(ValueError):
                self.join(edit)


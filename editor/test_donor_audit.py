import io
import sqlite3
import unittest
from contextlib import redirect_stdout
from types import SimpleNamespace
from unittest.mock import patch

from audit_models import audit
from donor_validation import classify, material_issues


class AuditTests(unittest.TestCase):
    def test_partial_and_changed_version(self):
        rows=[["model",archive,7,"part.ism2",8] for archive in ("a","b","c")]
        source=SimpleNamespace(game=2)
        db=sqlite3.connect(":memory:")
        self.addCleanup(db.close)
        seen=[]
        def run(src,row):
            seen.append(row[1])
            if row[1]=="c":raise ValueError("fixture")
            return "ok","",dict(vertices=3,triangles=1,missing=0)
        with patch("audit_models.inspect",run),redirect_stdout(io.StringIO()):
            self.assertEqual(audit(db,source,rows,"a",1),{"ok":1})
            self.assertEqual(audit(db,source,rows,"a"),{"ok":2,"error":1})
            self.assertEqual(audit(db,source,rows,"a"),{"ok":2,"error":1})
            self.assertEqual(seen,["a","b","c"])
            audit(db,source,rows,"changed",1)
            self.assertEqual(seen,["a","b","c","a"])
            with self.assertRaises(ValueError):audit(db,source,rows+rows,"a")

    def test_keyboard_interrupt_keeps_completed_rows(self):
        rows=[["model","b",i,"a",1] for i in range(3)]
        db=sqlite3.connect(":memory:")
        self.addCleanup(db.close)
        with patch("audit_models.inspect",side_effect=[("skip","empty",{}),KeyboardInterrupt()]),redirect_stdout(io.StringIO()):
            with self.assertRaises(KeyboardInterrupt):
                audit(db,SimpleNamespace(game=1),rows,"b")
        self.assertFalse(db.in_transaction)
        self.assertEqual(db.execute("select id,status from models").fetchall(),[(0,"skip")])

    def test_distinguish_texture_failures(self):
        self.assertEqual(classify(b"TID\xff",2,ValueError()),"unknown")
        self.assertEqual(classify(b"TID\x94",2,ValueError()),"damaged")
        self.assertEqual(classify(None,2,KeyError()),"missing")
        self.assertFalse(material_issues(["body"],{},set()))
        self.assertEqual(material_issues(["body"],{"body":"absent.tid"},set())[0]["reason"],"missing")

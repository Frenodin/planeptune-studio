"""Synthetic standalone UE4 files, using the same index and protocol as the package inspector."""
from io import StringIO
import json
from pathlib import Path
from struct import pack_into
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from donor_ue_data import Package
from donor_ue_preview import entries, select, serve
from four_go import ARCHIVE, CONTENT, FourGO
from test_donor_data_ue import build


class ExternalPackages(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.source = FourGO.__new__(FourGO)
        self.source.root = Path(temp.name).resolve()
        self.source.rows = {"Tables/A.uasset":(0,0,1,b"")}
        self.archive = CONTENT+"Tables/A.uasset"
        self.file = self.source.root/self.archive
        self.file.parent.mkdir(parents=True)
        self.raw = build(version=505)
        self.file.write_bytes(self.raw)
        self.file.with_name("B.uasset").write_bytes(self.raw)
        self.path = "ue4/1/1/Group.asset"

    def test_external_catalog_and_export_detail(self):
        src,a = self.source,self.archive
        obj = Package(self.raw).exports[0]
        self.assertEqual(list(entries(src,a,a,1)),[(1,self.path,a,obj.size,obj.offset,0)])
        out = StringIO()
        with patch.object(src,"read",side_effect=AssertionError("Unrelated PAK payload")):
            serve(src,a,a,1,[b"DataTable\n","#LOCATE\t"+self.path,"#DATA\t"+self.path],out)
        types,items,kind,detail,end = out.getvalue().split("#END\n")
        self.assertEqual((types.strip(),json.loads(kind),end),("#TYPE\tDataTable\t1","DataTable",""))
        self.assertEqual(items.rstrip().split("\t"),["1",self.path,a,str(obj.size),str(obj.offset),"0"])
        rows = json.loads(detail)
        self.assertEqual(rows[0]["text"],"Group")
        self.assertIn("example",[row["key"] for row in rows])

    def test_index_archive_and_name_are_not_interchangeable(self):
        src,a = self.source,self.archive
        self.assertEqual(select(src,a,self.path,1)[2],1)
        for archive,name,index in ((a,a,0),(a,a,2),(a,a,3),(a,a,True),(a,a,-1),
                                   (ARCHIVE,a,1),(a,a+"#1",1),(a.lower(),a.lower(),1),
                                   (a,"ue4/2/1/Group.asset",1),(a,"ue4/1/0/Group.asset",1),
                                   (a,"ue4/1/01/Group.asset",1),(a,"ue4/1/2/Group.asset",1),
                                   (a,"ue4/1/1/Other.asset",1),(a,"ue4/1/1/Group.mesh",1),
                                   (a,self.path+"/more",1)):
            with self.subTest(name=name,index=index),self.assertRaises(ValueError):
                select(src,archive,name,index)
        with self.assertRaises(ValueError):
            select(src,a,self.path,1,{"Texture2D"})
        with self.assertRaises(ValueError):
            list(entries(src,a,self.path,1))

    def test_only_bounded_catalog_files_are_read(self):
        src,a = self.source,self.archive
        for key in ("A.uasset", CONTENT+"../A.uasset", CONTENT+"Tables\\A.uasset",
                    CONTENT+"Tables/C:uasset.uasset", CONTENT+"Tables/A.txt"):
            src._loose_data = {1:(key,len(self.raw))}
            with self.subTest(key=key),self.assertRaises(ValueError):
                select(src,key,key,1)
        for size in (0,-1,len(self.raw)-1,len(self.raw)+1,(32<<20)+1):
            src._loose_data = {1:(a,size)}
            with self.subTest(size=size),self.assertRaises(ValueError):
                select(src,a,a,1)

    def test_inconsistent_export_span_and_class(self):
        obj = Package(self.raw).exports[0]
        broken = bytearray(self.raw)
        pack_into("<i",broken,obj.position+24,len(broken))
        for raw in (broken,self.raw.replace(b"DataTable",b"Data\nable")):
            self.file.write_bytes(raw)
            with self.assertRaises(ValueError):
                serve(self.source,self.archive,self.archive,1,[],StringIO())

    def test_failed_query_keeps_the_original_session(self):
        src,a = self.source,self.archive
        out = StringIO()
        serve(src,a,a,1,["#DATA\tue4/1/1/Other.asset","not-a-class","#LOCATE\t"+self.path],out)
        self.assertEqual(out.getvalue().count("#ERROR\t"),2)
        self.assertTrue(out.getvalue().endswith('"DataTable"\n#END\n'))


if __name__=="__main__":
    unittest.main()

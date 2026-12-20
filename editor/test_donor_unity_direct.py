"""Direct PC catalog selection must use both the asset name and the original bundle ID."""
from types import SimpleNamespace as NS
import unittest

from donor_unity_prefab_catalog import select


def source(game,suffix):
    path = "Assets/Model/Test"+suffix
    src = NS(game=game,names=["test.bundle",path],extra=[],packs={0:NS(name="test.bundle")},
             links={1:[0]},ids={path:1},container_key=str.lower)
    root = NS(path_id=42,type=NS(name="GameObject"))
    ptr = NS(file_id=0,path_id=root.path_id,type=root.type,deref=lambda:root)
    cab = NS(name="cab",is_dependency=False,container={path.lower():ptr})
    src._unity_catalog = NS(source=src,pack=0,env=None,files=[cab],ids={"cab":0},textures={})
    return src,path,root


class DirectAssetTests(unittest.TestCase):
    def test_selects_imported_fbx_and_native_prefabs(self):
        for game in (6,7):
            for suffix in (".fbx",".FBX",".prefab"):
                with self.subTest(game=game,suffix=suffix):
                    src,path,root = source(game,suffix)
                    _,selected = select(src,"test.bundle",path,1)
                    self.assertIs(selected,root)

    def test_rejects_mismatched_address_or_dependency(self):
        src,path,root = source(6,".fbx")
        for archive,name,index in (("other.bundle",path,1),("test.bundle",path,0),
                                   ("test.bundle",path+"x",1)):
            with self.assertRaises(ValueError):
                select(src,archive,name,index)
        asset = src._unity_catalog.files[0]
        asset.container[path.lower()].file_id = 1
        with self.assertRaises(ValueError):
            select(src,"test.bundle",path,1)

    def test_package_extension_does_not_imply_a_prefab(self):
        src,path,_ = source(7,".mat")
        with self.assertRaises(ValueError):
            select(src,"test.bundle",path,1)


if __name__=="__main__":
    unittest.main()

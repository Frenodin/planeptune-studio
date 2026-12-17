"""Synthetic fixtures for morph tables and shared HIGH character dependencies."""
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace as Record
from unittest import TestCase
from unittest.mock import patch
import unittest
from unlimited_switch import AA, Unlimited, data_kind, data_rows, layers, morph_rows, render_refs


def component(name, obj, paths=()):
    return Record(type=Record(name=name), read=lambda: obj,
                  assets_file=Record(externals=[Record(path="archive:/test/"+p) for p in paths]))


def morph(value=75, index=1):
    return dict(m_Name="C0700", morphNames=["blink","mouth"],
                datas=[dict(name="A", parts=[dict(weight=[
                    dict(index=0, value=0), dict(index=index, value=value)])])])


class UnlimitedPreview(TestCase):
    def test_external_material_and_mesh(self):
        names = ["CAB-"+"a"*32, "CAB-"+"b"*32]
        renderer = Record(m_Mesh=Record(m_FileID=2,m_PathID=1),
            m_Materials=[Record(m_FileID=1,m_PathID=5),Record(m_FileID=0,m_PathID=3)])
        env = Record(objects=[component("SkinnedMeshRenderer", renderer, names)])
        self.assertEqual(render_refs(env), {s.lower() for s in names})
        renderer.m_Mesh.m_FileID = 3
        with self.assertRaises(ValueError):
            render_refs(env)

    def test_reject_dependency_path(self):
        mesh = Record(m_Mesh=Record(m_FileID=1, m_PathID=1))
        env = Record(objects=[component("MeshFilter", mesh, ["other.bundle"])])
        with self.assertRaises(ValueError):
            render_refs(env)

    def test_missing_dependency_is_not_guessed(self):
        source = Unlimited.__new__(Unlimited)
        source._cab_index = {}
        with self.assertRaises(ValueError):
            source.high_dependencies({"cab-"+"e"*32})

    def test_previous_cab_is_not_the_active_layer(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            base = root/AA
            update = base.parent/"Switch101"
            base.mkdir(parents=True)
            update.mkdir()
            (base.parents[1]/"MASTER_VERSION").write_text("1.01", "utf8")
            key = AA+"chara_c5018_deps__qual_high_assets_all.bundle"
            old, new = root/key, update/"chara_c5018_deps__qual_high__patch_101_assets_all.bundle"
            old.write_bytes(b"old")
            new.write_bytes(b"new")
            deps=[]
            version, active=layers(root,deps)
            self.assertEqual(active[key], (new,101))
            self.assertEqual(deps, [(key,old,100),(key,new,101)])
            source = Unlimited.__new__(Unlimited)
            source.root,source.version,source._high_deps,source.sources = root,version,deps,{}
            source.files={key:new}
            def fake(path):
                return Record(cabs={"cab-"+("a" if Path(path)==old else "b")*32:None})
            with patch("unlimited_switch.UnityPy.load",side_effect=fake):
                self.assertEqual(source.high_dependencies({"cab-"+"a"*32}), [old])
                self.assertEqual(source.files[key],new)
                self.assertIn("cab-"+"a"*32,source.sources)

    def test_morph_table_uses_the_embedded_name(self):
        obj = Record(type=Record(name="MonoBehaviour"), peek_name=lambda:"C0700",read_typetree=morph)
        env = Record(objects=[obj])
        self.assertEqual(data_kind(env,"C0200"),"morphTable")
        row, = morph_rows(morph())
        self.assertEqual((row["key"],row["offset"],row["kind"]),("0",0,"morph"))
        self.assertIn("C0700", row["fields"])
        self.assertIn("mouth   75", row["fields"])
        env.objects.append(component("MeshRenderer",None))
        self.assertIsNone(data_kind(env,"C0200"))

    def test_morph_invalid_weight(self):
        for value,index in [(float("nan"),1),(float("inf"),1),(1,-1),(1,2)]:
            with self.assertRaises(ValueError):
                list(morph_rows(morph(value,index)))

    def test_collider_identifies_actual_prefab(self):
        go=Record(type=Record(name="GameObject"), peek_name=lambda:"C5517_001")
        env=Record(objects=[go,component("CapsuleCollider",None)])
        self.assertEqual(data_kind(env,"C5517"),"colliderNodes")
        self.assertIsNone(data_kind(env,"C5000"))

    def test_verify_identity_before_read(self):
        key=AA+"chara_c0101__qual_high_assets_all.bundle"
        source=Record(ids={key:12}, label=lambda name:"RomFS")
        for label,suffix,index in [("Wrong",12,12),("RomFS",8,12),("RomFS",12,8)]:
            with self.assertRaises(ValueError):
                list(data_rows(source,label,key+"#"+str(suffix),index))


if __name__=="__main__":
    unittest.main()

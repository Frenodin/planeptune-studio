import unittest
from types import SimpleNamespace as Obj
from unittest.mock import Mock, patch

import numpy as np
from super_rpg import preview
from super_rpg_surface import _placements, _placement


def pointer(path, file=0):
    return Obj(file_id=file, path_id=path)


def item(kind, ident, **fields):
    return Obj(type=Obj(name=kind), path_id=ident, read=lambda: Obj(**fields))


class StageMeshTests(unittest.TestCase):
    def test_only_matching_local_components(self):
        def render(k, go, material=1, on=True):
            return item("MeshRenderer", k, m_GameObject=go, m_Enabled=on, m_Materials=[pointer(material)])
        objects = {
            1: item("MeshFilter", 1, m_Mesh=pointer(44), m_GameObject=pointer(72)),
            2: item("MeshFilter", 2, m_Mesh=pointer(44, 1), m_GameObject=pointer(73)),
            3: render(3, pointer(72)),
            4: render(4, pointer(73)),
            5: render(5, pointer(72, 1)),
            6: render(6, pointer(72), 0),
            7: render(7, pointer(72), on=False),
            8: render(8, pointer(72), 17)
        }
        self.assertEqual(_placements(objects, 44), [(72, 3, [pointer(1)]), (72, 8, [pointer(17)])])
        self.assertFalse(_placements(objects, 45))

    def test_follows_transform_and_rejects_cycles(self):
        def transform(k, parent):
            return item("Transform", k, m_GameObject=pointer(10+k), m_LocalRotation=Obj(x=0,y=0,z=0,w=1),
                        m_LocalScale=Obj(x=1,y=2,z=3), m_Father=pointer(parent))
        objects = {11:item("GameObject", 11, m_Component=[Obj(component=pointer(1))]),
                   1:transform(1,2), 2:transform(2,0), 12:Obj(peek_name=lambda:"scene")}
        name, result = _placement(objects, 11)
        self.assertEqual(name, "scene")
        np.testing.assert_array_equal(result, np.diag([1,4,9]))
        objects[2] = transform(2,1)
        with self.assertRaises(ValueError):
            _placement(objects, 11)

    def test_explicit_renderer_keeps_catalog_identity(self):
        source=Mock()
        entry=source.choose.return_value
        entry.kind="Mesh"
        with patch("super_rpg_surface.stage") as stage:
            preview(source, "a", "m.mesh@use/19", 35)
            source.choose.assert_called_once_with("a", "m.mesh", 35)
            stage.assert_called_once_with(source, entry, 19)
            for suffix in ("", "1/2", "-1", "12 ", "0x1", "4"*20):
                with self.assertRaises(ValueError):
                    preview(source, "a", "m.mesh@use/"+suffix, 35)
            entry.kind="Sprite"
            with self.assertRaises(ValueError):
                preview(source, "a", "m.mesh@use/19", 35)

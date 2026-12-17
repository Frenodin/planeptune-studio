"""Small, synthetic PCK and MDL inputs for the data viewer."""
import struct
import unittest
from unittest.mock import Mock
import numpy as np
from noire_mdl import tables, color_index, node_rows, map_layers


def chunk(label, count=0, data=b''):
    return struct.pack('<8sII', label.encode().ljust(8), 16+len(data), count)+data


def camera_source(sibling=-1):
    node=bytearray(196)
    node[:6]=b'camera'
    struct.pack_into('<ii',node,52,-1,sibling)
    node[132:]=np.eye(4,dtype="<f4").tobytes()
    struct.pack_into("<f",node,180,-5)
    raw=(chunk("Controll")+chunk("Texture")+chunk("Node",1,bytes(4)+node)+
         chunk("Mesh")+chunk("DrawList")+chunk("Group")+chunk("Camera",0)+bytes(4))
    archive=(struct.pack('<8sII8s8sIIII',b'Filename',24,4,b'cam.mdl',b'Pack    ',24,1,48,len(raw))+raw)
    return Mock(read=Mock(return_value=archive))


class MdlTests(unittest.TestCase):
    def test_selected_camera_and_offset(self):
        node,=node_rows(camera_source(),"a.pck","a.pck/cam.mdl#0")
        self.assertEqual((node["kind"],node["text"],node["offset"],node["parent"]),("camera","camera",100,-1))
        self.assertIn("X   5",node["fields"])

    def test_reject_bad_entry_and_cycle(self):
        for key in ("a.pck/no.mdl#0","b.pck/cam.mdl#0","a.pck/cam.mdl#2"):
            with self.assertRaises(ValueError):list(node_rows(camera_source(),"a.pck",key))
        with self.assertRaises(ValueError):
            list(node_rows(camera_source(0),"a.pck","a.pck/cam.mdl#0"))

    def test_color_indirection(self):
        def texture(flags,ref):
            material=bytes(48)+struct.pack("<II",1,0)
            effect=bytearray(656)
            struct.pack_into("<I",effect,328,flags)
            struct.pack_into("<I",effect,328+88,ref)
            blob=(chunk("Controll")+chunk("Texture",1)+chunk("Node",0,bytes(4))+
                  chunk("Material",1,material)+chunk("Grid")+chunk("EyeColl")+
                  chunk("Effect",2,effect)+chunk("Mesh")+chunk("DrawList")+chunk("Group")+bytes(4))
            return color_index(tables(blob),0)
        self.assertEqual(texture(4098,0),0)
        self.assertIsNone(texture(0,0))
        with self.assertRaises(ValueError):texture(2,1)

    def test_malformed_headers(self):
        for bad in (b'',bytes(4),chunk("Node",2)+bytes(4),chunk("Mesh")*2+bytes(4)):
            with self.assertRaises(ValueError):tables(bad)

    def test_layer_masks(self):
        def obj(span,flag):
            return ("",dict(vertices=np.array([[-span]*3,[span]*3]),mdlFlags=flag),{})
        stage=obj(2,16)
        surface=obj(1,49)
        shell=obj(80,0)
        self.assertEqual(map_layers([stage,surface,shell]),["noire_stage","noire_surface","noire_backdrop"])
        self.assertEqual(map_layers([surface]),["noire_stage"])

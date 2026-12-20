"""Opaque toon hair uses the RGB hidden underneath the native mask."""
import base64
import io
from types import SimpleNamespace
import unittest

from PIL import Image
from model_preview import opaque_hair, texture_png


def decode(encoded):
    return Image.open(io.BytesIO(base64.b64decode(encoded))).convert("RGBA")


class HairOpacityTests(unittest.TestCase):
    def setUp(self):
        self.flags = dict(_SurfaceType=0, _TransparentEnabled=0, _AlphaCutoffEnable=0,
                          _ClippingMode=0, _SrcBlend=1, _DstBlend=0, _ZWrite=1)
        self.mat = SimpleNamespace(m_Name="001_M_hair", m_CustomRenderQueue=-1,
            m_SavedProperties=SimpleNamespace(m_Floats=self.flags),
            m_ShaderKeywords="_IS_OUTLINE_CLIPPING_NO _IS_TRANSCLIPPING_OFF")

    def test_requires_an_explicit_opaque_material(self):
        self.assertTrue(opaque_hair(self.mat))
        self.mat.m_Name = "001_M_hair_front"
        self.assertTrue(opaque_hair(self.mat))
        for flag, original in self.flags.copy().items():
            self.flags[flag] = 1-original
            self.assertFalse(opaque_hair(self.mat), flag)
            self.flags[flag] = original
        self.mat.m_Name = "001_M_hair_alpha"
        self.assertFalse(opaque_hair(self.mat))
        self.mat.m_Name = "001_M_hair"
        self.mat.m_CustomRenderQueue = 3000
        self.assertFalse(opaque_hair(self.mat))
        self.mat.m_CustomRenderQueue = 2000
        self.mat.m_ShaderKeywords = "_IS_TRANSCLIPPING_ON"
        self.assertFalse(opaque_hair(self.mat))

    def test_resample_before_colour_loss_without_touching_original_or_alpha_maps(self):
        image = Image.new("RGBA", (16, 16), (39, 54, 72, 0))
        ref = SimpleNamespace(read=lambda:SimpleNamespace(image=image))
        plain = decode(texture_png(ref, 4))
        hair = decode(texture_png(ref, 4, opaque=True))
        self.assertEqual(hair.getpixel((1,1)), (39,54,72,255))
        self.assertEqual(plain.getchannel("A").getextrema(), (0,0))
        self.assertEqual(image.getpixel((1,1)), (39,54,72,0))

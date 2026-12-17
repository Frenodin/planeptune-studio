"""Emission belongs to a mounted copy. No changes to the game materials."""
import re
from editor_text import tr


def emission(material):
    if material is None or not material.path_id:
        return None
    props = material.read().m_SavedProperties
    tex = dict(props.m_TexEnvs).get("_Emissive_Tex")
    if tex and tex.m_Texture.path_id and "_Emissive_Color" in dict(props.m_Colors):
        return tex.m_Texture
    return None


def has_mask(assets, path):
    from model_preview import prefab_transform
    stack = [prefab_transform(assets, path)]
    while stack:
        t = stack.pop()
        obj = t.m_GameObject.read()
        if not obj.m_IsActive:
            continue
        for c in obj.m_Component:
            if c.component.type.name == "MeshRenderer":
                r = c.component.read()
                if r.m_Enabled and any(emission(m) is not None for m in r.m_Materials):
                    return True
        stack.extend(child.read() for child in t.m_Children)
    return False


def check(assets, part, path):
    g = part["glow"]
    if (not isinstance(g,dict) or set(g) != {"mask","color","power"} or
            not isinstance(g["color"], str) or not re.fullmatch("[0-9a-fA-F]{6}",g["color"]) or
            type(g["power"]) not in (int,float) or not 0 <= g["power"] <= 8):
        raise ValueError(tr("Свечение · цвет RRGGBB, интенсивность 0–8.", "Glow · RRGGBB colour, intensity 0–8."))
    if part["address"] == "studio.prism":
        if g["mask"] == "lines" or (g["mask"] in ("energy","both") and part["socket"] in ("LOC_T08","LOC_T09")):
            return
    elif path and g["mask"] == "native" and has_mask(assets, path):
        return
    raise ValueError(part["slot"] + " · " + tr("Маска свечения недоступна.", "Emission mask unavailable."))

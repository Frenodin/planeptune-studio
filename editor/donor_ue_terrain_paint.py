"""Static base-colour projection for the authored UE4 landscape weight layers."""
import numpy as np
from PIL import Image

from donor_gbin import require
from donor_ue_core import native,read_package,reference,virtual
from donor_ue_material import Surface,surface
from donor_ue_texture import Texture
from four_go import ARCHIVE


# Cooked interpolation nodes keep their names but omit the expression bodies.
# Use the corresponding near-distance colour samples in these shipped materials.
_NEAR = {
    ("map01_land00_MAT","LS_lay00","MaterialExpressionLinearInterpolate_6"):"MaterialExpressionTextureSample_2",
    ("map01_land00_MAT","LS_lay01","MaterialExpressionLinearInterpolate_8"):"MaterialExpressionTextureSample_17",
    ("map01_land00_MAT","LS_lay02","MaterialExpressionComponentMask_1"):"MaterialExpressionTextureSample_0",
    ("map01_land01_MAT","tex1","MaterialExpressionLinearInterpolate_1"):"MaterialExpressionTextureSampleParameter2D_0",
}


def _layers(source,path):
    values,textures = {},{}
    pkg = read_package(source,path)
    instances = [o for o in pkg.exports if o.kind=="MaterialInstanceConstant"]
    if instances:
        require(len(instances)==1, "UE4 landscape material instance")
        props,_ = native(pkg,instances[0])
        for item in props.get("TextureParameterValues",{}).get("TextureParameterValue",()):
            textures[item["ParameterName"]] = item["ParameterValue"]
        for item in props.get("ScalarParameterValues",{}).get("ScalarParameterValue",()):
            values[item["ParameterName"]] = item.get("ParameterValue",0)
        pkg = read_package(source,reference(source,props["Parent"]))
    material, = [o for o in pkg.exports if o.kind=="Material"]
    for entry in pkg.exports:
        if entry.kind=="MaterialExpressionScalarParameter":
            props,_ = native(pkg,entry)
            values.setdefault(props["ParameterName"],props.get("DefaultValue",0))
    nodes = {o.name:o for o in pkg.exports}
    props,_ = native(pkg,material)
    name = props["BaseColor"]["ColorMaterialInput"]["expression"]
    require(nodes[name].kind=="MaterialExpressionLandscapeLayerBlend", "UE4 terrain base colour")
    blend,_ = native(pkg,nodes[name])
    for item in blend["Layers"]["LayerBlendInput"]:
        key = item["LayerName"]
        expr = item["LayerInput"]["ExpressionInput"]["expression"]
        sample = _NEAR.get((material.name,key,expr),expr)
        require(item["BlendType"]=="LB_WeightBlend" and sample in nodes, "UE4 terrain blend layer")
        prop,_ = native(pkg,nodes[sample])
        texture = reference(source,textures.get(prop.get("ParameterName",""),prop["Texture"]))
        scale = values.get(key.removeprefix("LS_")+"_scale_N")
        if key=="LS_lay02" and "UV_land_green_param" in values:
            scale = 1/values["UV_land_green_param"]
        if key=="tex2" and scale is None:
            scale = values["tex1_scale_N"]
        require(texture and scale and .001<scale<100000, "UE4 landscape texture scale")
        yield key,texture,scale


class Paint:
    def __init__(self,source,path):
        self.maps = surface(source,path).maps
        self.layers = {}
        for name,texture,scale in _layers(source,path):
            pkg = read_package(source,texture)
            obj, = [o for o in pkg.exports if o.kind=="Texture2D"]
            tex = Texture(pkg,obj)
            self.layers[name] = np.asarray(tex.decode(tex.fit(256)))[:,:,:3],scale

    def pixels(self,tile,resolution):
        result = np.zeros((resolution,resolution,3),np.float32)
        total = np.zeros((resolution,resolution),np.float32)
        coords = np.linspace(0,len(tile.heights)-1,resolution)
        for label,mask in tile.weights.items():
            name, = [k for k in self.layers if k==label or label.endswith("_"+k)]
            texture,scale = self.layers[name]
            h,w = texture.shape[:2]
            x = np.floor((tile.x+coords)*w/scale).astype(int)%w
            y = np.floor((tile.y+coords)*h/scale).astype(int)%h
            if mask.shape!=(resolution,resolution):
                mask = np.asarray(Image.fromarray(mask).resize((resolution,resolution),Image.Resampling.BILINEAR))
            weight = mask.astype(np.float32)
            result += weight[:,:,None]*texture[y[:,None],x]
            total += weight
        return np.rint(result/np.maximum(total[:,:,None],1)).astype(np.uint8)

    def finish(self,atlas,label,images,index):
        from classic_world import png
        data = png(Image.fromarray(atlas))
        links = tuple(dict(game=13,archive=ARCHIVE,index=index,path=virtual(index,i,obj),
                           original=obj.name,role="reference") for i,obj in images)
        return Surface(label,"",self.maps+links,False,baked=data)

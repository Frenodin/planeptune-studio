"""Read the static COLLADA attachments shipped in the PS3 character CPK.

Only local XML references and the indexed PSSG texture library are used.
Authoring paths, shader includes and scene scripts are never opened.
"""
from xml.etree.ElementTree import TreeBuilder
from xml.parsers import expat

import numpy as np

from donor_gbin import require
from donor_structured import fields, record


_NS = "http://www.collada.org/2005/11/COLLADASchema}"


def _document(raw):
    require(0 < len(raw) <= 8 << 20 and b"\0" not in raw, "DAE length")
    # Use explicit Expat callbacks. Reject a DTD before its internal subset
    # (including local entity expansions) can be processed.
    xml = expat.ParserCreate("UTF-8", "}")
    xml.SetParamEntityParsing(expat.XML_PARAM_ENTITY_PARSING_NEVER)
    builder = TreeBuilder()
    depth = count = 0
    positions = {}

    def reject(*args):
        raise ValueError("DAE entities, DTD and processing instructions are disabled")

    def start(name, attrs):
        nonlocal depth, count
        count += 1
        depth += 1
        require(depth <= 48 and count <= 10000 and len(attrs) <= 32 and len(name) <= 512,
                "DAE element budget")
        require(all(len(k) <= 128 and len(v) <= 4096 for k, v in attrs.items()), "DAE attribute length")
        node = builder.start(name.removeprefix(_NS), attrs)
        positions[node] = xml.CurrentByteIndex

    def stop(name):
        nonlocal depth
        builder.end(name.removeprefix(_NS))
        depth -= 1

    xml.StartDoctypeDeclHandler = reject
    xml.EntityDeclHandler = reject
    xml.UnparsedEntityDeclHandler = reject
    xml.ExternalEntityRefHandler = reject
    xml.NotationDeclHandler = reject
    xml.SkippedEntityHandler = reject
    xml.ProcessingInstructionHandler = reject
    xml.StartElementHandler = start
    xml.EndElementHandler = stop
    xml.CharacterDataHandler = builder.data
    xml.Parse(raw, True)
    root = builder.close()
    require(root.tag == "COLLADA" and depth == 0, "DAE root")
    return root, positions


def _unique(items):
    values = {}
    for item in items:
        key = item.get("id")
        require(key and key not in values, "DAE identifier")
        values[key] = item
    return values


def _ref(node, field="url"):
    value = node.get(field, "")
    require(value.startswith("#") and len(value) > 1, "DAE local reference")
    return value[1:]


def _array(text, count, dtype="f8"):
    require(text and 0 < count <= 2000000 and len(text) <= 8 << 20, "DAE vector length")
    parts = text.split(None, count)
    require(len(parts) == count, "DAE vector extent")
    vals = np.asarray(parts, dtype=dtype)
    require(np.isfinite(vals).all(), "DAE numeric value")
    return vals


def _streams(mesh):
    arrays = {}
    for key, source in _unique(mesh.findall("source")).items():
        raw = source.find("float_array")
        access = source.find("./technique_common/accessor")
        require(raw is not None and access is not None and raw.get("id") == _ref(access, "source"),
                "DAE array")
        n, stride = int(access.get("count")), int(access.get("stride", 1))
        require(0 < n <= 500000 and 0 < stride <= 16 and n*stride == int(raw.get("count"))
                and int(access.get("offset", 0)) == 0, "DAE stride")
        arrays[key] = _array(raw.text, n*stride).reshape(n, stride)
    for key, vertices in _unique(mesh.findall("vertices")).items():
        inputs = [q for q in vertices.findall("input") if q.get("semantic") == "POSITION"]
        require(key not in arrays and len(inputs) == 1, "DAE position stream")
        arrays[key] = arrays[_ref(inputs[0], "source")]
    return arrays


def _indices(draw, arrays):
    inputs = draw.findall("input")
    require(0 < len(inputs) <= 32, "DAE inputs")
    count = int(draw.get("count"))
    width = max(int(q.get("offset", 0)) for q in inputs)+1
    require(0 < count <= 200000 and 0 < width <= 32, "DAE triangle size")
    idx = _array(draw.findtext("p"), count*3*width, "i8").reshape(-1, width)
    require(idx.min() >= 0, "DAE negative index")
    # A vertex is shared only if every authored corner index agrees.
    unique, inverse = np.unique(idx, axis=0, return_inverse=True)
    data = {}
    desc = []
    for q in inputs:
        key = _ref(q, "source")
        offset = int(q.get("offset", 0))
        values = arrays[key]
        require(0 <= offset < width and unique[:, offset].max() < len(values), "DAE vertex index")
        semantic = q.get("semantic")
        channel = int(q.get("set", 0))
        desc.append(dict(input=semantic, source=key, offset=offset, channel=channel))
        if semantic in ("VERTEX", "NORMAL", "TEXCOORD") and not channel:
            require(semantic not in data, "DAE duplicate semantic")
            data[semantic] = values[unique[:, offset]]
    require(data["VERTEX"].shape[1] == data["NORMAL"].shape[1] == 3 and
            data["TEXCOORD"].shape[1] == 2, "DAE vertex fields")
    return dict(vertices=data["VERTEX"], normals=data["NORMAL"], uv=data["TEXCOORD"],
                parts={"main":inverse.reshape(-1, 3)}), desc


class Attachment:
    def __init__(self, source, arc, path, raw):
        from donor_legacy_pssg import _textures
        self.root, self.positions = _document(raw)
        root = self.root
        require(root.findtext("./asset/up_axis") == "Y_UP" and
                not root.findall("./library_controllers/controller"), "DAE static Y-up")
        self.images = _unique(root.findall("./library_images/image"))
        self.effects = _unique(root.findall("./library_effects/effect"))
        self.materials = _unique(root.findall("./library_materials/material"))
        scene, = root.findall("./library_visual_scenes/visual_scene")
        require(scene.get("id") == _ref(root.find("./scene/instance_visual_scene")), "DAE visual scene")
        node, = scene.findall("node")
        for transform in node:
            if transform.tag == "rotate":
                require(_array(transform.text, 4)[3] == 0, "DAE rotation")
            else:
                require(transform.tag not in ("node", "matrix", "scale", "skew", "translate", "lookat"),
                        "DAE node transform")
        instance, = node.findall("instance_geometry")
        geometry = _unique(root.findall("./library_geometries/geometry"))[_ref(instance)]
        mesh = geometry.find("mesh")
        arrays = _streams(mesh)
        self.mesh = mesh
        self.arrays = arrays
        self.name = node.get("name", geometry.get("id"))
        self.draws = []
        symbols = {item.get("symbol"):_ref(item, "target") for item in instance.iter("instance_material")}
        table = source.table(arc)
        sibling = path.rsplit(".", 1)[0]+".PSSG"
        self.companion = sibling+"#"+str(table[sibling][0]) if sibling in table else None
        self.library = _textures(source, arc, path, {"TEXTURE":[]})
        for item in mesh.findall("triangles"):
            symbol = item.get("material")
            name = symbols[symbol]
            effect = _ref(self.materials[name].find("instance_effect"))
            maps = list(dict.fromkeys(q.text for q in self.effects[effect].findall(".//surface/init_from")))
            require(maps and all(k in self.images for k in maps), "DAE material images")
            refs = []
            for key in maps:
                source_map = self.library.get(key.lower())
                if source_map:
                    refs.append(dict(source_map[0], role="colour" if key == maps[0] else "reference", sampler=key))
            view, layout = _indices(item, arrays)
            self.draws.append((item, name, effect, maps, refs, view, layout))
        require(0 < len(self.draws) <= 256, "DAE materials")

    def rows(self):
        unit = self.root.find("./asset/unit")
        desc = dict(version=self.root.get("version"), name=self.name, axis="Y_UP",
                    unit=unit.attrib if unit is not None else {}, draws=len(self.draws))
        yield record("H", "COLLADA", self.positions[self.root], self.name, fields(desc), self.companion)
        for key, item in self.images.items():
            source = self.library.get(key.lower())
            match = source[0]["path"].partition("@texture/")[0] if source else None
            desc = dict(id=key, file=item.findtext("init_from", "").replace("\\", "/").rsplit("/", 1)[-1],
                        texture=source[0]["path"] if source else None)
            yield record(key, "DAE_IMAGE", self.positions[item], key, fields(desc), match)
        for item in self.mesh.findall("source"):
            key = item.get("id")
            data = self.arrays[key]
            desc = dict(count=len(data), stride=data.shape[1], minimum=data.min(axis=0).tolist(),
                        maximum=data.max(axis=0).tolist())
            yield record(key, "DAE_STREAM", self.positions[item], f"{key}   ·   {len(data)} × {data.shape[1]}",
                         fields(desc))
        for j, (item, name, effect, maps, refs, view, layout) in enumerate(self.draws):
            triangles = len(view["parts"]["main"])
            desc = dict(material=name, effect=effect, maps=maps, inputs=layout, vertices=len(view["vertices"]),
                        triangles=triangles, targets=[r["path"] for r in refs])
            target = refs[0]["path"].partition("@texture/")[0] if refs else None
            yield record(j, "DAE_TRIANGLES", self.positions[item], f"{name}   ·   {triangles} △", fields(desc), target)

    def slots(self):
        return [dict(name=name, triangles=len(view["parts"]["main"]), images=[r["path"] for r in refs])
                for _, name, _, _, refs, view, _ in self.draws]

    def model(self):
        from classic_world import png
        from donor_legacy_image import pssg
        from donor_model import pack
        objects, images = [], {}
        for _, name, _, maps, refs, view, _ in self.draws:
            key = maps[0].lower()
            objects.append((name, view, {"main":key}))
            if key not in images and key in self.library:
                images[key] = png(pssg(self.library[key][1]))
        scene = pack(objects, images)
        for mesh, draw in zip(scene["meshes"], self.draws, strict=True):
            mesh["parts"][0].update(sourcePart=draw[1], sourceMaps=draw[4])
        return scene

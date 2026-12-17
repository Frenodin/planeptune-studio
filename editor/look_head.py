"""HDD-specific hair controls. Positions are in head space, weights follow the game's skin."""
import re
from editor_text import tr


def validate(part):
    def color(value):
        return isinstance(value, str) and re.fullmatch("[a-fA-F0-9]{6}",value)
    def within(value,lo,hi):
        return type(value) in (float,int) and lo <= value <= hi
    if part.get("tint") != "" and not color(part.get("tint")):
        raise ValueError(tr("Цвет должен быть в формате RRGGBB.", "Use RRGGBB for colour."))
    if part["slot"] == "face" and set(part)=={"mode","slot","tint","ink","symbol"}:
        if color(part["ink"]) and part["symbol"] in ("stock","none","diamond","star","ring","cross"):
            return
    if part["slot"] == "hair" and set(part)=={"mode","slot","tint","back","front"}:
        if within(part["front"],.75,1.15) and within(part["back"],.5,1.3):
            return
    raise ValueError(tr("Проверьте параметры причёски или глаз HDD.", "Check HDD hair or eye settings."))


def hair_rig(assets, target, slots):
    from model_preview import MeshHandler, prefab_transform, local_matrix, binary, np
    path = next(s["parent"] for s in slots if s["slot"]=="hair")
    head, skin = [], []
    def visit(t,parent,world):
        obj = t.m_GameObject.read()
        if not obj.m_IsActive:
            return
        here = (parent+"/"+obj.m_Name).strip("/") if parent is not None else ""
        matrix = world @ local_matrix(t)
        if obj.m_Name=="Character1_Head":
            head.append((t,matrix))
        if here==path:
            skin.extend(c.component.read() for c in obj.m_Component if c.component.type.name=="SkinnedMeshRenderer")
        for child in t.m_Children:
            visit(child.read(),here,matrix)
    visit(prefab_transform(assets,target["prefab"]),None,np.eye(4))
    (bone,rest), = head
    renderer, = skin
    mesh = MeshHandler(renderer.m_Mesh.read())
    mesh.process()
    indices = np.asarray(mesh.m_BoneIndices,dtype=int)
    weights = np.asarray(mesh.m_BoneWeights) if mesh.m_BoneWeights is not None else np.ones_like(indices)
    if indices.shape != weights.shape or len(indices)!=len(mesh.m_Vertices):
        raise ValueError("Hair weights")
    points = np.zeros((len(renderer.m_Bones),8))
    by_node = {}
    def mark(t,offset,centre):
        by_node[t.m_GameObject.path_id]=(offset,centre)
        for child in t.m_Children:
            mark(child.read(),offset,centre)
    for link in bone.m_Children:
        root=link.read()
        name=root.m_GameObject.read().m_Name
        if not name.startswith("FPB_") or not ("_Back_" in name or "_Front_" in name):
            continue
        pos=root.m_LocalPosition
        mark(root,0 if "_Back_" in name else 4,[-pos.x,pos.y,pos.z,1])
    for i,link in enumerate(renderer.m_Bones):
        info=by_node.get(link.read().m_GameObject.path_id)
        if info:
            start,centre=info
            points[i,start:start+4]=centre
    values=(points[indices]*weights[:,:,None]).sum(axis=1)
    if not np.isfinite(values).all() or min(values[:,3].sum(),values[:,7].sum())<=0:
        raise ValueError("Hair anchors")
    return dict(head=rest.reshape(-1).tolist(),anchors=binary(values,"<f4"))

"""Validate the resources actually referenced by each playable prefab."""
from editor_text import tr


def require(ok,where,ru,en):
    if not ok:raise ValueError(where+" · "+tr(ru,en))


def local(ref,kind,where):
    require(ref and ref.path_id and not ref.file_id and ref.type.name==kind,where,
            "Отсутствует локальная ссылка "+kind,"Missing local "+kind)
    return ref.read()


def topology(mesh,where):
    import numpy as np
    # Compressed meshes have no raw vertex/index buffer. Decode them through UnityPy.
    count=int(mesh.m_VertexData.m_VertexCount)
    if not count or not mesh.m_IndexBuffer:
        from UnityPy.helpers.MeshHelper import MeshHandler
        decoded=MeshHandler(mesh)
        decoded.process()
        count=len(decoded.m_Vertices)
        require(np.isfinite(decoded.m_Vertices).all(),where,"Координаты вершин","Vertex positions")
        indices=np.asarray(decoded.m_IndexBuffer)
    else:
        require(mesh.m_IndexFormat in (0,1),where,"Формат индексов","Index format")
        indices=np.frombuffer(bytes(mesh.m_IndexBuffer),dtype="<u4" if mesh.m_IndexFormat else "<u2")
    width=4 if mesh.m_IndexFormat else 2
    require(count>0 and mesh.m_SubMeshes,where,"Пустая геометрия","Empty geometry")
    triangles=0
    for part in mesh.m_SubMeshes:
        start=part.firstByte//width
        end=start+part.indexCount
        require(part.firstByte%width==0 and 0<=start<end<=len(indices),where,
                "Границы буфера индексов","Index buffer range")
        base=part.baseVertex or 0
        values=indices[start:end]
        require(base>=0 and int(values.min())>=0 and base+int(values.max())<count,where,
                "Индекс вершины вне сетки","Vertex index outside mesh")
        if part.topology==0:
            require(part.indexCount%3==0,where,"Неполный треугольник","Incomplete triangle")
            triangles+=part.indexCount//3
    return count,triangles


def skin_info(skin,where):
    mesh=local(skin.m_Mesh,"Mesh",where)
    where+=" / "+mesh.m_Name
    n,t=topology(mesh,where)
    require(len(skin.m_Materials)>=len(mesh.m_SubMeshes),where,
            "Не все части имеют материал","Missing submesh material")
    for ref in skin.m_Materials:
        mat=local(ref,"Material",where)
        require(mat.m_Shader.path_id,where,"Отсутствует шейдер","Missing shader")
        for name,value in mat.m_SavedProperties.m_TexEnvs:
            tex=value.m_Texture
            if not tex.path_id:continue
            require(not tex.file_id and tex.type.name in ("Texture2D","Texture2DArray","Cubemap","Texture3D"),where,
                    "Отсутствует текстура "+name,"Missing texture "+name)
            if tex.type.name=="Texture2D":
                obj=tex.read()
                require(obj.m_Width>0 and obj.m_Height>0 and
                        (obj.image_data or (obj.m_StreamData and obj.m_StreamData.size)),where,
                        "Пустая текстура "+name,"Empty texture "+name)
    return mesh,n,t


def motion(report,address,names,slot):
    summary=report["compatibility"][address]
    missing=sorted(set(names)-set(summary["joints"]))
    require(not missing,slot,"Нет костей анимации "+", ".join(missing),
            "Missing animation bones "+", ".join(missing))

"""Runs only inside a factory-started, background Blender process."""
import bpy
import sys
import json
from pathlib import Path
import numpy as np

source,mode,folder=sys.argv[sys.argv.index("--")+1:]
folder=Path(folder)
ext=Path(source).suffix.lower()
bpy.ops.wm.read_factory_settings(use_empty=True)
if ext==".blend":
    bpy.ops.wm.open_mainfile(filepath=source,load_ui=False,use_scripts=False)
elif ext==".fbx":
    bpy.ops.import_scene.fbx(filepath=source,use_image_search=False)
elif ext in (".gltf",".glb"):
    bpy.ops.import_scene.gltf(filepath=source,disable_bone_shape=True)
else:raise ValueError(ext)
scene=bpy.context.scene
objects=[o for o in scene.objects if o.type=="MESH" and not o.hide_render]
if not objects:raise ValueError("No visible mesh")
report=dict(meshes=len(objects),bones=sum(len(a.bones) for a in bpy.data.armatures),actions=len(bpy.data.actions))
dst=str(folder/("model."+mode))

def surface(mat,i):
    rgba=[.6,.6,.6,1.]
    if mat:
        rgba=list(mat.diffuse_color)
        if mat.use_nodes:
            nodes=mat.node_tree.nodes
            socket=next((n.inputs["Base Color"] for n in nodes if n.type=="BSDF_PRINCIPLED"),None)
            if socket is not None:
                rgba=list(socket.default_value)
                for link in socket.links:
                    node=link.from_node
                    if node.type=="TEX_IMAGE" and node.image and node.image.size[0]>0:
                        image=node.image
                        image.filepath_raw=str(folder/f"{i}.png")
                        image.file_format="PNG"
                        image.save()
                        return None
    return rgba

def snapshot():
    graph=bpy.context.evaluated_depsgraph_get()
    output=[]
    names={}
    colors=[]
    total=0
    for ob in objects:
        obj=ob.evaluated_get(graph)
        mesh=obj.to_mesh()
        mesh.calc_loop_triangles()
        count=len(mesh.loop_triangles)
        if not count:
            obj.to_mesh_clear()
            continue
        total+=count
        if total>850000:raise ValueError("850000 triangles")
        def array(seq,field,d,t=np.float32):
            a=np.empty(len(seq)*d,t)
            seq.foreach_get(field,a)
            return a.reshape(-1,d)
        triangles=array(mesh.loop_triangles,"loops",3,np.int32).ravel()
        indices=array(mesh.loops,"vertex_index",1,np.int32).ravel()[triangles]
        xyz=array(mesh.vertices,"co",3)[indices]
        normals=array(mesh.corner_normals,"vector",3)[triangles]
        transform=np.asarray(obj.matrix_world,dtype=np.float32)[[0,2,1],:4]
        transform[2]*=-1
        linear=transform[:,:3]
        pos=xyz@linear.T+transform[:,3]
        normals=normals@np.linalg.pinv(linear)
        uv=np.zeros((len(indices),2),np.float32)
        if mesh.uv_layers.active:
            uv=array(mesh.uv_layers.active.data,"uv",2)[triangles]
            uv[:,1]=1-uv[:,1]
        mats=array(mesh.loop_triangles,"material_index",1,np.int32).ravel()
        mapped=np.zeros(count,dtype=np.int32)
        for k in np.unique(mats):
            material=mesh.materials[int(k)] if k<len(mesh.materials) else None
            if material not in names:
                names[material]=len(names)
                colors.append(surface(material,names[material]))
            mapped[mats==k]=names[material]
        data=np.column_stack((pos,normals,uv)).astype("<f4")
        if np.linalg.det(linear)<0:data=data.reshape(-1,3,8)[:,::-1,:].reshape(-1,8)
        idx=len(output)
        data.tofile(folder/f"{idx}.mesh")
        mapped.astype("<i4").tofile(folder/f"{idx}.mat")
        output.append(count)
        obj.to_mesh_clear()
    if not output:raise ValueError("Empty mesh")
    report.update(counts=output,colors=colors,triangles=total)

if mode=="verify":
    def sample(frame):
        scene.frame_set(frame)
        graph=bpy.context.evaluated_depsgraph_get()
        points=[]
        for ob in objects:
            obj=ob.evaluated_get(graph)
            mesh=obj.to_mesh()
            p=np.empty(3*len(mesh.vertices),np.float32)
            mesh.vertices.foreach_get("co",p)
            points.append(p.reshape(-1,3))
            obj.to_mesh_clear()
        return np.concatenate(points)
    frames=max(a.frame_range[1] for a in bpy.data.actions)
    first=sample(0)
    report.update(vertices=len(first),last=frames,movement=max(float(np.linalg.norm(first-sample(int(f*frames)),axis=1).max()) for f in (.25,.5,.75)))
elif mode=="hero":
    # Import the Studio job by absolute path. Never import code from the project folder.
    import runpy
    job=runpy.run_path(str(Path(__file__).with_name("blender_skin_job.py")))
    report.update(job["extract"](scene,objects,folder))
elif mode=="snapshot":snapshot()
elif mode=="blend":
    bpy.ops.file.pack_all()
    bpy.ops.wm.save_as_mainfile(filepath=dst)
elif mode=="fbx":
    bpy.ops.export_scene.fbx(filepath=dst,path_mode="COPY",embed_textures=True,add_leaf_bones=False,
                             object_types={"ARMATURE","MESH","EMPTY"},bake_anim=bool(report["actions"]))
elif mode=="glb":bpy.ops.export_scene.gltf(filepath=dst,export_format="GLB")
else:raise ValueError(mode)
(folder/"report.json").write_text(json.dumps(report),encoding="utf8")

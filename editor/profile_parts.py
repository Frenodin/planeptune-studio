"""Static preview parts for the original PS3 release and Virtual Stars."""
import struct
from pathlib import PurePosixPath
from donor_static import attach


def original(source,form):
    from ps3_disc import be,check
    db=source.read("data","list/main.DAT")
    number=be(db,form["linkOffset"]+140)
    start=db.index(b"GD_ROOT_WEAPON")+32
    offset=be(db,start)
    check(number*96+96<=be(db,offset+12),"GD_ROOT_WEAPON")
    row=struct.unpack_from(">24I",db,offset+16+number*96)
    code=form["modelId"]
    check(row[0]==number and row[17] & (1<<((code%1000)-1)),"weapon owner")
    model=row[19] if code>=1000 else row[18]
    color=row[21] if code>=1000 else row[20]
    if not model or not color:return None
    root=f"3D/Weapon/w_{code:04}/"
    path=root+f"Model{model:02}.PSSG"
    tex=root+f"{model:04}_B/Tex{color:03}.PSSG"
    files=source.table("obj_chara")
    check(path in files and tex in files,path)
    return dict(mesh=path,tex=tex,id=number,name=f"W{code:04}_{model:02}")


def original_mesh(source,path,tex):
    from classic_world import pssg
    from ps3_mesh import tree,texture
    from ps3_disc import check
    textures={v[1]["id"]:v for v in tree(source.read("obj_chara",tex))["TEXTURE"]}
    objects,_,meta=pssg(source,path,[path],textures,archive="obj_chara")
    check(objects and not meta["missing"],path)
    for _,part,mapping in objects:
        part["vertices"]*=.71
        yield part,{k+"_c":texture(textures[v]) for k,v in mapping.items()}


def stars(source,form):
    from virtual_stars import attachment
    i=form["archive"]
    pair=attachment(i,form["modelId"])
    if not pair:return None
    source.register(i)
    mesh,tex=pair
    ids={name:j for (arc,j),name in source.labels.items() if arc==i}
    if mesh not in ids or tex not in ids:return None
    return dict(mesh=mesh,tex=tex,id=0,name=PurePosixPath(mesh).stem,archive=i,index=ids[mesh],image=ids[tex])


def stars_mesh(source,item):
    from virtual_stars import texture,check
    from virtual_world import geometry
    i,j=item["archive"],item["index"]
    descriptor=source.read(i,j-2,"")
    check((item["mesh"]+".dae").encode() in descriptor and item["tex"].encode() in descriptor,"attachment reference")
    mesh=geometry(source.read(i,j,"mdl"),attachment=True)
    mesh["parts"]={str(k):v for k,v in mesh["parts"].items()}
    pixels=texture(source.read(i,item["image"],"tex"))
    return mesh,pixels


def equip(source,form,view,images):
    if source.game==12:
        item=stars(source,form)
        if item:
            mesh,pixels=stars_mesh(source,item)
            mount,=[k for k in view["bones"] if k.split("_G")[0]=="LOC_WR01"]
            attach(view,images,mesh,{"weapon_c":pixels},"weapon",mount)
    else:
        item=original(source,form)
        if item:
            for i,(mesh,textures) in enumerate(original_mesh(source,item["mesh"],item["tex"])):
                attach(view,images,mesh,textures,"weapon_"+str(i),"R_weapon")
                if form["modelId"]==6:attach(view,images,mesh,textures,"weapon_left_"+str(i),"L_weapon")
    return item

"""CSH map locators linked to VIIR dungeon sections and local prop meshes."""
from collections import defaultdict
import struct
import numpy as np
from viir import check
from viir_data import grid
from viir_names import key


TAGS = {1:"mobj",2:"destroy_object",11:"effect",21:"in",22:"out",23:"safe_area",24:"loc",
        25:"enemy",26:"treasure",27:"warp",61:"item",62:"spobj"}


def maps(source):
    if not hasattr(source,"viir_locations"):
        from viir_people import database
        links = defaultdict(list)
        for row in database(source,0x36d543a7,200)[0]:
            number,group,code,area = struct.unpack_from("<4H",row,4)
            links[code,area].append(dict(id_=number,group_=group,map_category_num_=code,map_model_num_=area))
        source.viir_locations = links
    return source.viir_locations


def locators(data):
    for offset,row in grid(data):
        check(len(row)==16 and isinstance(row[0],int) and all(isinstance(v,(int,float)) for v in row[1:11])
              and all(isinstance(v,int) for v in row[11:15]) and isinstance(row[15],str)
              and 0<len(row[15])<=512 and abs(sum(x*x for x in row[4:8])-1)<.001,
              "map placement")
        tag = TAGS.get(row[0],"unknown")
        info = dict(index_=row[12],model_=row[13],variant_=row[14])
        yield dict(name_=row[15],number_=row[11],position_=dict(zip("xyz",row[1:4])),
                   quaternion_=dict(zip("xyzw",row[4:8])),scale_=dict(zip("xyz",row[8:11])),
                   original=row,offset=offset,**{"type_"+tag+"_":[info]})


def placement(source,i,j,models):
    """Each playable section has one 16-column locator table before its first MDL."""
    from pssg_motion import rotation
    from world_logic import convert
    if i not in (57,61):
        return [],{}
    _,rows = source.table(i)
    end = min(models)
    check(j<end and all(r[2]!="cms" for r in rows[j+1:end]),"map section order")
    tables = [k for k in range(j+1,end) if rows[k][2]=="csh"]
    if not tables:
        return [],{}
    check(len(tables)==1,"map placement count")
    k = tables[0]
    asset = source.name(i,k)
    records = list(locators(source.read(i,k,"csh")))
    check(0<len(records)<=4096,"map locator count")
    prefix,category,zone,area,_ = source.label(i,j).split("/")
    check(category=="MAP","map locator identity")
    instances = defaultdict(list)
    for record in records:
        raw = record["original"]
        if raw[0] != 2 or raw[13]!=int(zone):
            continue
        model = f"{prefix}/MAP/{zone}/DOBJ_{raw[14]:03}/model"
        part = source.find(i,"mdl",key(model))
        if part is None or source.label(i,part)!=model+".mdl":
            continue
        transform = np.eye(4)
        transform[:3,3] = raw[1:4]
        transform[:3,:3] = rotation(np.asarray([raw[4:8]]))[0]*raw[8:11]
        instances[part].append(transform)
        record["sourceModel"] = source.name(i,part)
    layouts = []
    # Keep effects and unbound props in the original records. An effect is not
    # a runnable event. Foreign monster/item IDs are never SvS database IDs.
    active = [r for r in records if r["original"][0] in (2,21,22,23,24,25,26,27)]
    for dungeon in maps(source)[int(zone),int(area)]:
        layout = convert(21,{},dungeon,asset,[dict(locator_type_=active)])
        by_offset = {r["locator"]["offset"]:r for r in layout["records"]}
        layout["records"] = [by_offset.get(r["offset"],dict(locator=r,events=[],entryKeys=[])) for r in records]
        layouts.append(layout)
    return layouts,instances

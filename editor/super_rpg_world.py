"""Static side-on scene reconstruction for the PC version of Super Neptunia RPG.

Keep the XY plane of the source. Unity sorting layers map to a shallow Z range.
Only serialized state is evaluated. No MonoBehaviour or event code runs here.
"""
from collections import defaultdict
import hashlib
import io
from struct import unpack_from
import numpy as np
from PIL import Image

from super_rpg import check, sprite, cached_texture
from super_rpg_atlas import payload


MARKERS = {
    "NPC": "npc", "NPCQuest": "npc", "Monster": "enemy", "Chest": "treasure",
    "PickableObject": "treasure", "DoorEntryTrigger": "warp", "DoorTrigger": "warp",
    "ChangeLevelTrigger": "warp", "SaveCrystal": "safe_area", "GizmoStartPosition": "safe_area",
    "SwitchPath": "switch", "ChallengeObject": "trigger", "FightTrigger": "trigger",
    "TriggerQuestOrDialog": "trigger", "TriggerDialog": "trigger", "CutSceneTrigger": "trigger",
    "TrapTrigger": "trigger", "TrapSpawn": "trigger", "ShopTrigger": "trigger",
    "GuildTrigger": "trigger", "InnTrigger": "trigger", "ActivateChallengeTrigger": "trigger",
    "TutoTrigger": "trigger", "LaunchQuizzTrigger": "trigger", "CompleteQuestTrigger": "trigger",
    "ActiveQuestTrigger": "trigger",
}


def nodes(objects):
    """GameObject -> (name, parent GameObject ID, active in hierarchy, world matrix)."""
    from map_detail import matrices
    names, active, transforms, parents, rows = {}, {}, {}, {}, []
    for ident,obj in objects.items():
        t = obj.type.name
        if t == "GameObject":
            game = obj.read()
            names[ident] = game.m_Name
            active[ident] = game.m_IsActive
        elif t in ("Transform", "RectTransform"):
            item = obj.read()
            game = item.m_GameObject.path_id
            q,p,s = item.m_LocalRotation, item.m_LocalPosition, item.m_LocalScale
            rows.append((q.x, q.y, q.z, q.w, p.x, p.y, p.z, s.x, s.y, s.z))
            transforms[ident] = game
            parents[game] = item.m_Father.path_id
    if not transforms:
        return {}
    local = dict(zip(transforms.values(), matrices(np.asarray(rows))))
    results = {}
    def place(game, depth):
        if game in results:
            return results[game]
        check(depth <= 256, "transform hierarchy")
        parent = transforms[parents[game]] if parents[game] else 0
        mat = local[game]
        visible = active[game]
        if parent:
            _,_,on,world = place(parent, depth+1)
            visible = visible and on
            mat = world @ mat
        check(np.isfinite(mat).all(), "transform")
        results[game] = names[game],parent,visible,mat
        return results[game]
    for game in local:
        place(game, 0)
    return results


def _colour(c):
    return tuple(int(np.clip(round(x*255), 0, 255)) for x in (c.r,c.g,c.b,c.a))


def _encode(pic, tint=None, spine=False):
    if spine:
        from super_rpg_render import straight_alpha
        # The atlas already has premultiplied colours. Downsample channels
        # together before converting it for WPF's straight-alpha material.
        pic = pic.copy()
        pic.thumbnail((1024, 1024), Image.Resampling.LANCZOS)
        pic = straight_alpha(pic)
    else:
        pic.thumbnail((1024, 1024), Image.Resampling.LANCZOS)
    if tint is not None and tint != (255,)*4:
        pic = pic.point([round(i*c/255) for c in tint for i in range(256)])
    data = io.BytesIO()
    pic.save(data, "PNG", compress_level=2)
    return data.getvalue()


def _mesh(points, uv, faces):
    return dict(vertices=points, normals=np.tile((0.,0.,1.), (len(points),1)), uv=uv, parts=faces)


def _sprite(source, ref, tint):
    from UnityPy.helpers.MeshHelper import MeshHandler
    obj = source.obj(*ref)
    check(obj.type.name == "Sprite", "scene sprite")
    item = obj.read()
    rd = item.m_RD
    if not rd.texture.path_id:
        # Unity's untextured square is used for solid, vertex-tinted tile cells.
        return (_mesh(np.array([[-.5,-.5,0.],[.5,-.5,0.],[.5,.5,0.],[-.5,.5,0.]]),
                      np.array([[0.,1.],[1.,1.],[1.,0.],[0.,0.]]),
                      {0:np.array([[0,1,2],[0,2,3]])}), _encode(Image.new("RGBA",(4,4),tint)))
    handler = MeshHandler(rd, obj.version)
    handler.process()
    p = np.asarray(handler.m_Vertices)[:, :3]
    faces = np.concatenate([np.asarray(v).reshape(-1, 3) for v in handler.get_triangles()])
    rect, uv = rd.textureRect, rd.uvTransform
    # Positions are relative to the original sprite pivot. textureRect can
    # have a half-texel origin, while the actual cropped image uses integers.
    u = (p[:,0]*uv.x+uv.y-int(rect.x))/int(rect.width)
    v = (p[:,1]*uv.z+uv.w-int(rect.y))/int(rect.height)
    return _mesh(p, np.stack((u,1-v), axis=1), {0:faces}), _encode(sprite(source, ref[0], obj), tint)


def _paths(t, collider):
    if t == "EdgeCollider2D":
        yield np.array([(p.x,p.y) for p in collider.m_Points])
    elif t == "PolygonCollider2D":
        for path in collider.m_Points.m_Paths:
            pts = np.array([(p.x,p.y) for p in path])
            yield np.concatenate((pts,pts[:1]))
    elif t == "BoxCollider2D":
        yield np.array([[-1,-1],[1,-1],[1,1],[-1,1],[-1,-1]])*(collider.m_Size.x,collider.m_Size.y)*.5
    elif t == "CircleCollider2D":
        a = np.linspace(0, 2*np.pi, 33)
        yield np.stack((np.cos(a),np.sin(a)),axis=1)*collider.m_Radius


def _wall(points, mat):
    """Extrude a 2D boundary symmetrically across a one-unit walking strip."""
    from world_collision import collider
    if len(points)<2:
        return None
    xy = points @ mat[:2,:2].T+mat[:2,3]
    v = np.column_stack((np.repeat(xy,2,axis=0), np.tile([-.5,.5],len(points))))
    edges = np.arange(0,len(v)-2,2)
    f = edges[:,None,None]+np.array([[0,1,2],[2,1,3]])
    return collider(v,f.reshape(-1,3))


def _matrix4(m):
    return np.array([[getattr(m, f"e{i}{j}") for j in range(4)] for i in range(4)])


def _tiles(item, grid, collision):
    """Return placements, sharing mesh and texture for each distinct tile type."""
    step = np.array([grid.m_CellSize.x, grid.m_CellSize.y])
    anchor = np.array([item.m_TileAnchor.x, item.m_TileAnchor.y])
    mats = [_matrix4(p.m_Data) for p in item.m_TileMatrixArray]
    colours = [_colour(c.m_Data) for c in item.m_TileColorArray]
    refs = [t.m_Data for t in item.m_TileSpriteArray]
    for p,t in item.m_Tiles:
        local = mats[t.m_TileMatrixIndex].copy()
        local[:2,3] += (anchor+(p.x,p.y))*step
        if collision is not None and t.m_ColliderType:
            collision[(p.x,p.y)] = local[:2,3], step
        yield refs[t.m_TileSpriteIndex], colours[t.m_TileColorIndex], local


def _tile_walls(grid, mat):
    if not grid:
        return
    from world_collision import collider
    strips = []
    for (x,y),(mid,step) in grid.items():
        corners = mid+np.array([[-1,-1],[1,-1],[1,1],[-1,1],[-1,-1]])*step*.5
        for i,(dx,dy) in enumerate(((0,-1),(1,0),(0,1),(-1,0))):
            if (x+dx,y+dy) not in grid:
                strips.append(corners[i:i+2])
    if strips:
        xy = np.concatenate(strips) @ mat[:2,:2].T+mat[:2,3]
        p = np.column_stack((np.repeat(xy,2,axis=0),np.tile([-.5,.5],len(xy))))
        f = np.arange(0,len(p),4)[:,None,None]+np.array([[0,1,2],[2,1,3]])
        yield collider(p,f.reshape(-1,3))


def _spine_key(source, ref, obj):
    raw = payload(obj)
    file_id,path_id = unpack_from("<iq", raw)
    if not path_id:
        return
    asset = ref(file_id, path_id)
    data = payload(source.obj(*asset))
    pages, = unpack_from("<I", data)
    check(1 <= pages <= 16, "SkeletonData pages")
    scale,index,ident = unpack_from("<fiq", data, 4+pages*12)
    text = source.ref(asset[0], index, ident)
    n, = unpack_from("<I", raw, 12)
    pos = 72+((n+3)&~3)
    m, = unpack_from("<I", raw, pos)
    check(n <= 1024 and m <= 1024 and pos+4+m <= len(raw), "SkeletonAnimation")
    skin = raw[16:16+n].decode("utf8")
    clip = raw[pos+4:pos+4+m].decode("utf8")
    return text,scale,skin,clip


def _spine(source, rig, scale, skin, clip, pages):
    from super_rpg_pose import Pose
    pose = Pose(rig, rig.selected(clip) if clip in rig.clips else None, skin=skin or "default")
    points, uv, faces, mats = [], [], {}, {}
    total = 0
    for slot,item,xy,tint in pose.visible():
        if tint[3] < .01:
            continue
        page = rig.textures[item.page]
        key = page.archive, page.path_id
        if key not in pages:
            pages[key] = _encode(cached_texture(source, *key), spine=True)
        layer = len(points)
        points.append(np.column_stack((xy*scale, np.full(len(xy),layer*1e-6))))
        uv.append(item.uv)
        faces[layer] = item.faces+total
        mats[layer] = key
        total += len(xy)
    if total:
        return _mesh(np.concatenate(points),np.concatenate(uv),faces), mats


def _marker(layout, obj, game, name, kind, mat):
    mid = layout["map"]
    token = f"20:{mid}:{obj.path_id}"
    uid = hashlib.sha256(token.encode()).hexdigest()[:32]
    coords = {k:float(x) for k,x in zip("xyz",mat[:3,3])}
    locator = dict(number_=obj.path_id, name_=name, position_=coords, gameObject=game)
    locator["type_"+kind+"_"] = [{}]
    layout["records"].append(dict(locator=locator, entryKeys=[uid], events=[]))
    layout["entries"].append(dict(id=uid, kind=MARKERS[kind], record=0, count=1, scale=1, yaw=0,
                                  origin=f"#{mid} · {kind} · {name}", x=coords["x"], y=coords["y"], z=0.))


def collect(source, arc, name):
    from super_rpg_model import skeleton
    check(source.scenes.get(arc) == name and name.endswith(".unity"), "level")
    env = source.open(arc).assets[0]
    objects = env.objects
    world = nodes(objects)
    external = [arc]+[v.name for v in env.externals]
    def ref(file_id, path_id):
        check(0 <= file_id < len(external) and external[file_id] in source.archives and path_id, "scene reference")
        return external[file_id],path_id

    # Gather renderers first. The MonoBehaviour's sorting data is stored in its
    # sibling MeshRenderer. The serialized MeshFilter is empty for animated props.
    renderers, grid, collision_maps = {}, {}, set()
    for obj in objects.values():
        t = obj.type.name
        if t in ("MeshRenderer","TilemapRenderer","Grid","TilemapCollider2D"):
            item = obj.read()
            if item.m_Enabled:
                game = item.m_GameObject.path_id
                if t == "Grid":
                    grid[game] = item
                elif t == "TilemapCollider2D":
                    collision_maps.add(game)
                else:
                    renderers[game] = item

    classes, sprites, poses, walls, skipped = {}, defaultdict(list), defaultdict(list), [], []
    layout = dict(map=int(arc[5:]), path=name, dungeon={}, records=[], entries=[], mechanisms=[])
    for obj in objects.values():
        t = obj.type.name
        if t not in ("SpriteRenderer","Tilemap","BoxCollider2D","CircleCollider2D","PolygonCollider2D",
                     "EdgeCollider2D","MonoBehaviour"):
            continue
        item = obj.read(check_read=False)
        game = item.m_GameObject.path_id
        if not game:
            # Serialized helper data can be embedded alongside scene components.
            continue
        node,parent,on,mat = world[game]
        if not on or not item.m_Enabled:
            continue
        if t.endswith("Collider2D"):
            if not item.m_IsTrigger:
                for points in _paths(t, item):
                    if len(points)>1:
                        walls.append(_wall(points+(item.m_Offset.x,item.m_Offset.y),mat))
            continue
        if t == "MonoBehaviour":
            ptr = item.m_Script
            if not ptr.path_id or external[ptr.file_id] not in source.archives:
                continue
            key = ref(ptr.file_id, ptr.path_id)
            if key not in classes:
                classes[key] = source.obj(*key).read().m_ClassName
            kind = classes[key]
            if kind in MARKERS:
                _marker(layout,obj,game,node,kind,mat)
            if kind != "SkeletonAnimation" or game not in renderers:
                continue
            info = _spine_key(source, ref, obj)
            if not info:
                continue
            r = renderers[game]
            poses[info].append((r.m_SortingLayer,r.m_SortingOrder,-float(mat[2,3]),obj.path_id,mat))
        elif t == "SpriteRenderer":
            if not item.m_Sprite.path_id or item.m_Color.a <= 0:
                continue
            ptr = item.m_Sprite
            xy = mat.copy()
            if item.m_FlipX:
                xy[:3,0] *= -1
            if item.m_FlipY:
                xy[:3,1] *= -1
            key = ref(ptr.file_id,ptr.path_id),_colour(item.m_Color)
            sprites[key].append((item.m_SortingLayer,item.m_SortingOrder,-float(mat[2,3]),obj.path_id,xy))
        elif t == "Tilemap" and game in renderers:
            r = renderers[game]
            tiles = {} if game in collision_maps else None
            for ptr,tint,local in _tiles(item,grid[parent],tiles):
                if ptr.path_id and tint[3]:
                    xy = mat @ local
                    key = ref(ptr.file_id,ptr.path_id),tint
                    sprites[key].append((r.m_SortingLayer,r.m_SortingOrder,-float(xy[2,3]),obj.path_id,xy))
            walls.extend(_tile_walls(tiles, mat))

    # Process references in archive order. Never keep a decoded atlas per pose.
    images, assets, layers = {}, {}, []
    for key in sorted(sprites):
        asset,tint = key
        view,png = _sprite(source,asset,tint)
        tag = source.obj(*asset).peek_name() or f"Tile_{asset[1]}"
        images[key] = png
        assets[key] = tag,view,{0:key}
        layers.extend((l,o,z,i,key,m) for l,o,z,i,m in sprites[key])
    for key in sorted(poses):
        asset,scale,skin,clip = key
        entry = source.by_id(*asset)
        rig = skeleton(source,entry)
        picture = _spine(source,rig,scale,skin,clip,images)
        if picture:
            assets[key] = entry.name,*picture
            layers.extend((l,o,z,i,key,m) for l,o,z,i,m in poses[key])
    check(layers and len(images)<=512, "level geometry")

    # WPF composites in draw order. Share placements only within a sorting
    # layer/depth, so a repeated sprite does not cover intervening scenery.
    groups = defaultdict(list)
    for layer,order,depth,ident,key,mat in sorted(layers,key=lambda x:x[:4]):
        groups[layer,order,depth,key].append(mat)
    materials = {key:f"rpg_{i:03}.png" for i,key in enumerate(images)}
    output = []
    for i,((*_,key),instances) in enumerate(groups.items()):
        title,view,refs = assets[key]
        mats = np.stack(instances)
        mats[:,2,3] = (i-(len(groups)-1)*.5)*.001
        output.append((title,dict(view,instances=mats),{k:materials[v] for k,v in refs.items()}))
    meta = dict(source=name, app=source.app, skipped=skipped, missing=[], _colliders=dict(ground=walls))
    if layout["entries"]:
        meta["_logic"] = [layout]
    return output,{materials[k]:v for k,v in images.items()},meta


def location(source, asset):
    arcs = [k for k,v in source.scenes.items() if v == asset]
    check(len(arcs)==1,"map selection")
    arc = arcs[0]
    if asset.startswith("data/scenes/"):
        from super_rpg_ui import location as ui
        return ui(source,arc,asset)
    code = f"{int(arc[5:]):04}"
    return code,"000",((key,collect(source,arc,asset)) for key in ("000",))


def preview(source, entry):
    from donor_world import encode,open_scene
    if entry.name.startswith("data/scenes/"):
        _,_,pages=location(source,entry.name)
        objects,images,meta=next(pages)[1]
    else:objects,images,meta = collect(source,entry.archive,entry.name)
    return open_scene(encode(objects,images,{k:v for k,v in meta.items() if not k.startswith("_")}))

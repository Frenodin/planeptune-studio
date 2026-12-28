"""Selected images from a validated donor install. Never extract the archive to disk."""
import base64
import io
import json
import struct
import sys
from pathlib import Path
from donor_ffu import supported as is_font
from donor_motion_portrait import supported as is_portrait


def source_for(root, cli, game):
    if 1 <= game <= 5:
        from rebirth import Install
        return Install(cli, root)
    from rebirth_build import open_donor
    return open_donor(dict(game=game,folder=root), Path(cli).parent)


def preview(root, cli, game, archive, name, index):
    return render(source_for(root, cli, game), game, archive, name, index, 512)


def indexed_image(source, game, archive, name, index, level, info, layer=0):
    if source.game!=game or not 0<=level<16 or not 0<=layer<4096:
        raise ValueError("Image identity")
    if game==22:
        return source.image(archive,name,index,level,info,layer)
    if is_portrait(game,name):
        from donor_motion_portrait import image
        return image(source,archive,name,index,level,info,layer)
    if is_font(game,name):
        from donor_ffu import image
        return image(source,archive,name,index,level,info,layer)
    if game in (4,21) and name.partition("#")[0].lower().endswith(".mpd"):
        from donor_mpd import image
        return image(source,archive,name,index,level,info,layer)
    if game in (6,7,18,19):
        from donor_unity_preview import image
        if layer:raise ValueError("Unity texture layer")
        return image(source,archive,name,index,level,info)
    if game==13 and name.partition("#")[0].lower().endswith((".png",".ttf")) and not name.startswith("ue4/"):
        from donor_slate import image
        return image(source,archive,name,index,level,info,layer)
    if game==13:
        from donor_ue_preview import image
        return image(source,archive,name,index,level,info,layer)
    if game in (2,15) and name.partition("#")[0].lower().endswith("thumbs.db"):
        from donor_auxiliary import image
        return image(source,archive,name,index,level,info,layer)
    if game==14 and "@image/" in name:
        from donor_inner_pssg import image
        if layer:raise ValueError("PSSG image layer")
        return image(source,archive,name,index,level,info)
    if game==14:
        from donor_ps3_assets import supported, image
        if supported(name):
            return image(source,archive,name,index,level,info,layer)
    if game==14 and name.partition("#")[0].lower().endswith(".co3"):
        from donor_co3 import image
        return image(source,archive,name,index,level,info,layer)
    if game in (12,21) and name.partition("#")[0].lower().endswith("-6c786150.raw"):
        from gx_sskk_image import image
        return image(source,archive,name,index,level,info,layer)
    if game in (8,9) and "@glyph/" in name:
        from donor_action_ui import image
        return image(source,archive,name,index,level,info,layer)
    if game==11 and name.partition("#")[0].lower().endswith(".exi"):
        from donor_noire_extra import image
        return image(source,archive,name,index,level,info,layer)
    if game==10 and (name=="argb.ttex" or name.startswith("binary/texture.cat/0#")):
        from donor_ninja_assets import image
        return image(source,archive,name,index,level,info,layer)
    if game in (8,9,10,11,14) and "@texture/" in name:
        from donor_legacy_model import image
        if layer:raise ValueError("Material layer")
        return image(source,archive,name,index,level,info)
    if game in (8,9,10,11) or game==14 and name.partition("#")[0].lower().endswith(".pssg"):
        from donor_legacy_image import image
        return image(source,archive,name,index,level,info,layer)
    if game in (14,15,16,17):
        from donor_model import ism_source
        from console_tid import texture
        path=name.split("#")[0].lower()
        if path.endswith((".png",".dds")) and not layer:
            return decode(ism_source(source,archive,name,index)[0],game,path,level=level,info=info)
        if not path.endswith(".tid"):raise ValueError("CPK texture")
        return texture(ism_source(source,archive,name,index)[0],game,level=level,info=info,layer=layer)
    if game==12:
        from viir_image import texture
        i,j,_=source.resolve(archive,name,index,("tex",))
        return texture(source.read(i,j,"tex"),level=level,info=info,face=layer)
    if game==20:
        from super_rpg import image
        if layer:raise ValueError("Sprite layer")
        return image(source,archive,name,index,level,info)
    if game==21:
        from viir import image
        if layer:
            from viir_image import texture
            i,j,_=source.resolve(archive,name,index,("tex",))
            return texture(source.read(i,j,"tex"),level=level,info=info,face=layer)
        return image(source,archive,name,index,level,info)
    raise ValueError("Image source")


def thumbnail(img,pixels):
    img.thumbnail((pixels,pixels))
    buf=io.BytesIO()
    img.save(buf,"PNG")
    return base64.b64encode(buf.getvalue()).decode("ascii")


def render(source, game, archive, name, index, pixels):
    if game>5 or (game==2 and name.lower().endswith("thumbs.db")) or is_font(game,name) or is_portrait(game,name) or (game==4 and name.lower().endswith(".mpd")):
        return thumbnail(indexed_image(source,game,archive,name,index,0,{}),pixels)
    entry = source.choose(name, archive)
    if source.game != game or entry.index != index or entry.size > (96 if game==3 else 64)*1024*1024:
        raise ValueError("ID / 96 MB" if game==3 else "ID / 64 MB")
    data = source.read(entry)
    return decode(data, game, name, pixels)


def decode(data, game, name, pixels=512, *, level=0, info=None):
    from rebirth_tid import texture, Image
    from donor_validation import classify
    if name.lower().endswith(".tid"):
        try:
            if game in (4,5):
                from megadimension import tid
                img = tid(data,level=level,info=info)
            else:
                img = texture(data,level=level,info=info)
        except (ValueError, OSError, IndexError, struct.error) as error:
            reason=classify(data,game,error)
            raise ValueError(f"{reason} · {name} · {data[:4].hex()} · {len(data)} B") from error
    else:
        img = Image.open(io.BytesIO(data), formats=("PNG","JPEG","DDS","BMP"))
        if img.width * img.height > 16777216:
            raise ValueError("16 MP")
        if level:raise ValueError("Image level")
        if info is not None:info.update(levels=1,codec=img.format)
    if info is not None:return img
    return thumbnail(img,pixels)


def material_maps(source, archive, path, refs=()):
    """Bound colour first. Keep other surface references distinct from folder hints."""
    from donor_items import find
    primary=find(source,archive,path)
    if primary is None:return []
    root=path.rsplit("/",1)[0]+"/"
    def link(record,role,original=None):
        return dict(path=record.name,archive=record.archive,index=record.index,role=role,
                    game=source.game,original=original)
    result=[link(primary,"colour")]
    seen={path}
    for ref in dict.fromkeys(refs):
        leaf=Path(ref.replace("\\","/")).stem.lower()+".tid"
        candidate=root+leaf
        if candidate==path:result[0]["original"]=ref
        if candidate in seen:continue
        row=find(source,archive,candidate)
        if row:result.append(link(row,"reference",ref))
        else:result.append(dict(path=candidate,role="missing",original=ref))
        seen.add(candidate)
    ramp=root+"toon_shadow.tid"
    if ramp not in seen:
        shadow=find(source,archive,ramp)
        if shadow:result.append(link(shadow,"ramp"))
    return result


def level_image(source,game,archive,name,index,level,layer=0):
    meta={}
    if (game<=5 or game in (15,16,17)) and "@image/" in name:
        parent=name.rpartition("@image/")[0]
        if parent.lower().endswith(".ti") or parent.partition("#")[0].lower().endswith(".ti"):
            from donor_battle_parts import image
            img=image(source,archive,name,index,level,meta,layer)
        else:
            from donor_cl3_image import indexed
            img=indexed(source,archive,name,index,level,meta,layer)
    elif game>5 or (game==2 and name.lower().endswith("thumbs.db")) or is_font(game,name) or is_portrait(game,name) or (game==4 and name.lower().endswith(".mpd")):
        img=indexed_image(source,game,archive,name,index,level,meta,layer)
    elif game==4 and ".cl3#" in name and not layer:
        from donor_ism_materials import inner_image
        img=inner_image(source,archive,name,index,level,meta)
    else:
        entry=source.choose(name,archive)
        if source.game!=game or entry.index!=index or entry.size>(96 if game==3 else 64)*1024*1024 or layer:
            raise ValueError("ID / 96 MB" if game==3 else "ID / 64 MB")
        data=source.read(entry)
        img=decode(data,game,name,level=level,info=meta)
    if img.width*img.height>67108864:
        raise ValueError("64 MiPixels")
    if img.mode!="RGBA":img=img.convert("RGBA")
    low,high=img.getchannel("A").getextrema()
    return dict(meta,width=img.width,height=img.height,alphaMin=low,alphaMax=high),img


def inspect_level(source,game,archive,name,index,level,layer=0):
    meta,img=level_image(source,game,archive,name,index,level,layer)
    return dict(meta,pixels=base64.b64encode(img.tobytes("raw","BGRA")).decode("ascii"))


def write_level(stream,meta,img):
    """Length-prefixed metadata and BGRA rows. Avoid two giant base64 copies."""
    header=json.dumps(meta,allow_nan=False,separators=(",",":")).encode("utf8")
    if len(header)>65536:raise ValueError("Texture header")
    stream.write(struct.pack("<4sI",b"TEX1",len(header)))
    stream.write(header)
    for y in range(0,img.height,128):
        tile=img.crop((0,y,img.width,min(img.height,y+128)))
        stream.write(tile.tobytes("raw","BGRA"))


def levels(source,game,commands,output):
    """Keep the validated index open while the inspector visits layers and mips."""
    for line in commands:
        try:
            if len(line)>65536:raise ValueError("Texture request")
            req=json.loads(line)
            meta,img=level_image(source,game,req["archive"],req["name"],int(req["index"]),
                                 int(req["level"]),int(req["layer"]))
        except Exception as exc:
            # A request failure is a complete frame too. Never append an error to
            # a partially written pixel frame if the user closed the inspector.
            message=(str(exc) or type(exc).__name__)[:512].encode("utf-8","replace")
            output.write(struct.pack("<4sI",b"TERR",len(message)))
            output.write(message)
        else:
            write_level(output,meta,img)
            del img
        output.flush()


def serve(root, cli, game, commands, output):
    source = source_for(root,cli,game)
    for line in commands:
        try:
            request = json.loads(line)
            pixels = request["pixels"]
            if pixels not in (96, 512):
                raise ValueError("96 / 512")
            image = render(source, game, request["archive"], request["name"], int(request["index"]), pixels)
            result = {"png": image}
        except Exception as exc:
            # One bad texture must not discard the rest of the visible rows.
            result = {"error": str(exc)[:512] or type(exc).__name__}
        print(json.dumps(result, separators=(",", ":")), file=output, flush=True)


if __name__=="__main__":
    if len(sys.argv)==5 and sys.argv[1]=="--levels":
        root,cli,game=sys.argv[2:]
        levels(source_for(root,cli,int(game)),int(game),sys.stdin.buffer,sys.stdout.buffer)
        raise SystemExit(0)
    if sys.argv[1] in ("--level","--pixels"):
        root,cli,game,archive,name,index,level,*layer=sys.argv[2:]
        try:
            args=(source_for(root,cli,int(game)),int(game),archive,name,int(index),int(level),*map(int,layer))
            if sys.argv[1]=="--pixels":write_level(sys.stdout.buffer,*level_image(*args))
            else:print(json.dumps(inspect_level(*args)))
        except (ValueError,OSError,KeyError,struct.error) as error:
            raise SystemExit(str(error))
        raise SystemExit
    if len(sys.argv) == 5 and sys.argv[1] == "--stream":
        serve(Path(sys.argv[2]), Path(sys.argv[3]), int(sys.argv[4]), sys.stdin.buffer, sys.stdout)
        raise SystemExit(0)
    root, cli, game, archive, name, index = sys.argv[1:]
    try:
        print(preview(Path(root), Path(cli), int(game), archive, name, int(index)))
    except (ValueError, OSError, KeyError, struct.error) as exc:
        raise SystemExit(str(exc))

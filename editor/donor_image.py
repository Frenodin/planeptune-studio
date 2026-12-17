"""Selected images from a validated donor install. Never extract the archive to disk."""
import base64
import io
import json
import struct
import sys
from pathlib import Path


def preview(root, cli, game, archive, name, index):
    from rebirth import Install
    if not 1 <= game <= 5:
        raise ValueError("DW_PACK")
    return render(Install(cli, root), game, archive, name, index, 512)


def render(source, game, archive, name, index, pixels):
    entry = source.choose(name, archive)
    if source.game != game or entry.index != index or entry.size > 64*1024*1024:
        raise ValueError("ID / 64 MB")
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
    img.thumbnail((pixels, pixels))
    buf=io.BytesIO()
    img.save(buf,"PNG")
    return base64.b64encode(buf.getvalue()).decode("ascii")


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


def inspect_level(source,game,archive,name,index,level):
    entry=source.choose(name,archive)
    if source.game!=game or entry.index!=index or entry.size>64*1024*1024:
        raise ValueError("ID / 64 MB")
    data=source.read(entry)
    meta={}
    img=decode(data,game,name,level=level,info=meta)
    img=img.convert("RGBA")
    low,high=img.getchannel("A").getextrema()
    return dict(meta,width=img.width,height=img.height,alphaMin=low,alphaMax=high,
                pixels=base64.b64encode(img.tobytes("raw","BGRA")).decode("ascii"))


def serve(root, cli, game, commands, output):
    from rebirth import Install
    if not 1 <= game <= 5:
        raise ValueError("DW_PACK")
    source = Install(cli, root)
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
    if sys.argv[1]=="--level":
        from rebirth import Install
        root,cli,game,archive,name,index,level=sys.argv[2:]
        try:
            print(json.dumps(inspect_level(Install(cli,root),int(game),archive,name,int(index),int(level))))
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

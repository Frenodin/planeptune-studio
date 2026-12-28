"""Read Gx object streams and inert XML trees using validated CSH table identities."""
from donor_gbin import require
import gx_object_data
from gx_effect_data import EFFECT

KINDS=("BLS","bsp","RSC","RSS","coj","mik","mip","hfp","mpd","psb","vsb","spk","olf","key")
XML_TYPES={0x466fded3:"GxResMotionIntegrate",0x306b709c:"GxResLauncher",
           0xf320276c:"GxResToolBackgroundCollisionSet",0x9b2871cd:"MizuchiConfig",
           0x365db194:"MizuchiIntermediateFormat"}
PLAIN={0x9b2871cd,0x365db194}


def handles(source,i,j,kind):
    if kind in KINDS or kind in ("tik","tip"):
        return True
    if kind not in ("bin","raw"):
        return False
    fmt=source.table(i)[1][j][-1]
    return fmt in XML_TYPES or fmt==gx_object_data.TYPES["config"] or kind=="raw" and fmt==EFFECT


def xml_rows(raw,expected):
    from xml.parsers import expat
    require(0<len(raw)<=4<<20 and b"\0" not in raw,"Gx XML size")
    parser=expat.ParserCreate("UTF-8")
    rows=[]
    parents=[]
    used=0

    def reject(*args):
        raise ValueError("Gx XML declaration")

    def start(tag,attrs):
        nonlocal used
        require(len(parents)<64 and len(rows)<50000 and len(attrs)<=256,"Gx XML limits")
        name=attrs.get("name") or attrs.get("Name") or ""
        if not parents:
            # The plain XML type covers Mizuchi graphics and animation
            # export settings. The latter use <root> in both MODEL sets.
            actual=name if tag=="class" else tag
            require(actual==expected or (expected=="MizuchiConfig" and tag=="root"),"Gx XML class")
        number=len(rows)
        title=(tag+"   "+name).strip()
        fields=[f"{k}   =   {v}" for k,v in attrs.items()]
        used+=len(title)+sum(map(len,fields))
        require(used<=8<<20,"Gx XML output")
        row=dict(key=str(number),kind="XML",offset=parser.CurrentByteIndex,text=title,fields=fields)
        if parents:
            row["parent"]=parents[-1]
        rows.append(row)
        parents.append(number)

    def data(text):
        nonlocal used
        if text.strip() and parents:
            used+=len(text)
            require(used<=8<<20,"Gx XML text")
            rows[parents[-1]]["fields"].append(text)

    parser.StartDoctypeDeclHandler=reject
    parser.EntityDeclHandler=reject
    parser.ExternalEntityRefHandler=reject
    parser.StartElementHandler=start
    parser.EndElementHandler=lambda tag:parents.pop()
    parser.CharacterDataHandler=data
    try:
        parser.Parse(raw,True)
    except expat.ExpatError as exc:
        raise ValueError(f"Gx XML · {exc.lineno}") from exc
    require(rows and not parents,"Gx XML end")
    for row in rows:
        row["fields"]="\n".join(row["fields"]) or row["text"]
    return rows


def data_rows(source,i,j,kind):
    fmt=source.table(i)[1][j][-1]
    if kind in ("key","olf") or kind=="raw" and fmt==EFFECT:
        from gx_effect_data import archive_rows
        return archive_rows(source,i,j,kind)
    raw=source.read(i,j,"" if kind=="bin" else kind)
    if kind in ("mik","mip","tik","tip"):
        from gx_motion_settings import data_rows as settings_rows
        return settings_rows(source,i,j,kind,raw)
    if kind in ("psb","vsb","spk"):
        from gx_shader_data import data_rows as shader_rows
        return shader_rows(raw,kind)
    if kind=="bsp":
        from gx_bsp import Pack
        require(source.game==12 and fmt==0x9ea9caf8,"BSP identity")
        return Pack(raw).rows()
    if kind=="mpd":
        from donor_mpd import Map
        require(source.game==21 and fmt==0x78f0fafc,"MPD identity")
        return Map(raw).rows()
    if kind in ("bin","raw"):
        require((source.game,kind) in ((12,"bin"),(21,"raw")),"Gx data type")
        if kind=="raw" and fmt not in PLAIN:
            from virtual_stars import inflate
            raw=inflate(raw,b"",4<<20)
        if fmt in XML_TYPES:
            return xml_rows(raw,XML_TYPES[fmt])
        kind="config"
    require(fmt==gx_object_data.TYPES.get(kind),"Gx object type")
    return gx_object_data.data_rows(raw,kind,source.game)

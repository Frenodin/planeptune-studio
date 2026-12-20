"""Resolve VIIR's character-dependent attachment sets before reading geometry."""
import struct
from viir import check


def links(source):
    if not hasattr(source,"viir_links"):
        from donor_gbin import Gbin
        number = source.find(63,"gbin",0xbda309dc)
        check(number is not None, "attachment table")
        data = source.read(63,number,"gbin")
        db = Gbin(data,"utf-8")
        check(db.kind=="GBNL" and db.stride==28 and db.types==dict.fromkeys(range(0,28,2),2),
              "attachment layout")
        lookup = {}
        for pos in db.positions():
            ref,low,high,kind,*cols = struct.unpack_from("<14H",data,pos)
            check(0<low<=high and kind<3,"attachment range")
            lookup.setdefault((kind,ref),[]).append((low,high,tuple(zip(cols[::2],cols[1::2]))))
        source.viir_links = lookup
    return source.viir_links


def pieces(source,body,kind,ref):
    from viir_people import mesh
    candidates = [parts for low,high,parts in links(source).get((kind,ref),()) if low<=body<=high]
    if not candidates:
        return []
    # The table lists two hats for reference 8102 with identical ranges.
    # Use the first match (the knit cap) in the item picker, keeping both
    # original models separately accessible from the resource catalogue.
    check(len(candidates)==1 or (kind,ref,body)==(1,8102,111),"ambiguous attachment")
    prefix = "WAT"[kind]
    result = []
    for pos,(anchor,code) in enumerate(candidates[0]):
        if not code:
            continue
        if kind==0:
            check(not anchor and pos<2,"weapon socket")
            socket = ("L_hand","R_hand")[pos]
        else:
            check(0<anchor<100,"attachment socket")
            socket = f"LOC_{prefix}{anchor:02}"
        stem = f"{prefix}{code:04}"
        path = mesh(source,56,f"MODEL/ATTACH/{stem}/{stem}")
        if path is None:
            # Orange Heart uses the third, combined shoulder export on T02.
            # The first two split meshes in this record have no CSH entries.
            if body==381 and kind==2 and pos<=1 and candidates[0][2][0]==2 and candidates[0][2][1]:
                continue
            return []
        result.append(dict(archive=56,modelId=code,socket=socket,mesh=path))
    return result


def equip(source,body,item,field):
    kind = {1:0,4:1}.get(item["kind"],2)
    ref = item["models"][field]
    parts = pieces(source,body,kind,ref) if ref else []
    if not parts:
        return
    return dict(item,role=("weapon","accessory","processor")[kind],pieces=parts,
                variant=item["variants"][field],**parts[0])

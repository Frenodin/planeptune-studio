"""Classify known structural failures separately from unavailable image decoders."""
import struct


def classify(data, game, error):
    if data is None or isinstance(error, (FileNotFoundError, KeyError)):
        return "missing"
    if not data:
        return "damaged"
    if data[:3]!=b"TID":
        return "unknown"
    if len(data)<4:
        return "damaged"
    tag=data[3]
    variants={0x80,0x82,0x84,0x8c,0x90,0x91,0x92,0x93,0x94,0x95,0x98,0x9a,0x9c}
    if game in (4,5):
        variants={0x80,0x81,0x82,0x84,0x88,0x89,0x90,0x91,0x92,0x93,0x94,0x98,0x99,0x9c}
    if game in (15,16,17):
        from console_tid import descriptor
        try:
            descriptor(data,game)
        except ValueError as exc:
            return "unknown" if str(exc).endswith(("codec","layout")) else "damaged"
        return "unknown"
    if tag not in variants:
        return "unknown"
    if len(data)<128:
        return "damaged"
    order=">" if tag&1 else "<"
    total,start,count=struct.unpack_from(order+"III",data,4)
    w,h=struct.unpack_from(order+"II",data,68)
    length,pos=struct.unpack_from(order+"II",data,88)
    if not w or not h or pos>len(data) or length>len(data)-pos or total>len(data):
        return "damaged"
    if w>8192 or h>8192 or w*h>(25165824 if game==3 and tag==0x90 else 16777216):
        return "limit"
    if count!=1 or start!=128 or start!=pos or total not in (128,len(data)):
        return "unknown"
    if data[100:104] in (b"DXT1",b"1TXD",b"DXT3",b"DXT5",b"5TXD"):
        size=8 if data[100:104] in (b"DXT1",b"1TXD") else 16
        if length<((w+3)//4)*((h+3)//4)*size:
            return "damaged"
    return "unknown"


def issue(reason, slot, name):
    return dict(reason=reason, slot=str(slot)[:128], name=str(name)[:512])


def material_issues(materials, references, available):
    """Check linked texture names. A guessed name is not proof of a broken link."""
    problems=[]
    for slot in materials:
        name=references.get(slot)
        if name and name not in available:
            problems.append(issue("missing",slot,name))
    return problems

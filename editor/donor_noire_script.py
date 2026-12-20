"""Hyperdevotion Noire STSC instruction boundaries, targets and string pools.

The main, action, stage, AI and DLC command sets share a control-flow core.
Keep the original operand bytes where the meaning of parameters is unknown.
"""
from struct import iter_unpack, unpack_from

from action_u import words
from donor_gbin import require
from donor_structured import fields, record
from editor_text import tr

# Total encoded widths in bytes. IF and SWITCH have counted bodies.
_MAIN = {
    0x01:1, 0x05:5, 0x06:5, 0x0B:6, 0x0C:2, 0x0E:5, 0x0F:9, 0x12:6, 0x15:9,
    0x1A:5, 0x1B:1, 0x1C:2, 0x24:5, 0x30:7, 0x31:4, 0x32:7, 0x33:6, 0x34:7,
    0x36:11, 0x37:3, 0x38:5, 0x3A:2, 0x40:8, 0x41:3, 0x42:2, 0x43:8, 0x44:9,
    0x45:9, 0x46:4, 0x47:9, 0x48:9, 0x49:10, 0x4A:3, 0x4B:5, 0x4C:6, 0x4E:12,
    0x4F:5, 0x50:10, 0x51:2, 0x52:1, 0x53:2, 0x54:3, 0x55:2, 0x56:1, 0x57:4,
    0x58:5, 0x59:5, 0x5A:5, 0x5B:2, 0x5E:3, 0x5F:5, 0x60:7, 0x61:7, 0x62:5,
    0x63:2, 0x64:2, 0x65:2, 0x66:2, 0x67:9, 0x68:5, 0x69:10, 0x6A:4, 0x6B:9,
    0x6E:5, 0x6F:6, 0x71:5, 0x72:1, 0x74:3, 0x78:3, 0x79:7, 0x7A:5, 0x7B:2,
    0x7C:5, 0x7D:5, 0x7E:6, 0x7F:4, 0x80:9, 0x81:1, 0x82:13, 0x83:9, 0x84:5,
    0x88:7, 0x89:8, 0x8A:6, 0x8B:6, 0x8C:13, 0x8D:2, 0x8E:5, 0x8F:5, 0x90:5,
    0x91:5, 0x92:5, 0x93:10, 0x94:5, 0x95:5, 0x96:2, 0x97:2, 0x98:7, 0x99:5,
    0xA0:5, 0xA1:10, 0xA2:11, 0xA3:5, 0xA5:5, 0xA6:10, 0xA7:3, 0xA8:6, 0xAA:5,
    0xAB:5, 0xAC:7, 0xAD:1, 0xAE:1, 0xB0:3, 0xB1:7, 0xB3:7, 0xB4:3, 0xB5:2,
    0xF0:6,
}

_ACTION = {
    0x01:1, 0x05:5, 0x06:5, 0x0B:6, 0x0C:2, 0x0E:5, 0x15:9, 0x16:9, 0x17:9,
    0x1A:5, 0x1B:1, 0x1C:3, 0x1F:7, 0x20:5, 0x31:4, 0x32:7, 0x33:6, 0x34:7,
    0x36:11, 0x37:3, 0x38:5, 0x39:3, 0x3A:2, 0x3E:6, 0x3F:6, 0x40:2, 0x42:6,
    0x43:2, 0x45:2, 0x46:2, 0x47:2, 0x48:6, 0x4A:1, 0x4B:8, 0x51:3, 0x52:3,
    0x53:6, 0x54:3, 0x61:8, 0x62:8, 0x63:9, 0x65:1, 0x66:12, 0x67:3, 0x68:9,
    0x69:24, 0x71:3, 0x72:24, 0x73:3, 0x74:3, 0x75:2, 0x7A:2, 0x7B:2, 0x7D:12,
    0x7F:1, 0x90:2, 0x91:7, 0x92:28, 0x93:7, 0x94:4, 0x95:6, 0x98:19, 0x9A:17,
    0x9B:3, 0x9D:16, 0x9F:2, 0xA1:2, 0xA2:1, 0xA3:2, 0xB0:6, 0xB1:4, 0xB2:3,
    0xB3:3, 0xB4:11, 0xBA:5, 0xBB:1, 0xBC:1, 0xBD:2, 0xBE:1, 0xBF:1, 0xC0:6,
    0xD0:6, 0xD1:10, 0xD2:2, 0xD3:3, 0xD4:3, 0xD5:14, 0xE0:7, 0xE1:9, 0xE2:3,
    0xE3:4, 0xE4:3, 0xE5:4,
}

_DLC = {
    0x01:1, 0x06:5, 0xF1:4, 0xF2:6, 0xF3:3, 0xF4:5, 0xF5:4, 0xF6:1, 0xF7:4,
    0xF8:1,
}

_AI = {
    0x01:1, 0x06:5, 0x12:6, 0x15:9, 0x1A:5, 0x1B:1, 0x1F:7, 0x20:2, 0x21:6,
    0x22:5, 0x23:5, 0x24:1, 0x25:1, 0x26:1, 0x27:1,
}

_STAGE = {
    0x01:1, 0x05:5, 0x06:5, 0x0C:2, 0x21:9, 0x22:9, 0x23:9, 0x33:6, 0x40:8,
    0x41:3, 0x45:9, 0x46:4, 0x47:9, 0x4C:6, 0x4F:5, 0x50:10, 0x51:2, 0x52:1,
    0x53:2, 0x54:3, 0x58:5, 0x5A:5, 0x5B:2, 0x5C:7, 0x5D:4, 0x60:7, 0x6A:4,
    0x76:6, 0x85:1, 0x86:1, 0x87:4, 0xD0:6, 0xD1:7, 0xD2:11, 0xD5:24, 0xD8:22,
    0xDD:5, 0xDE:1, 0xDF:2,
}


_SCENE_TEXT = {
    0x0E:(1,), 0x0F:(1,5), 0x30:(1,), 0x38:(1,), 0x4F:(1,), 0x50:(5,),
    0x62:(1,), 0x69:(6,), 0x6F:(1,), 0x79:(3,), 0x7D:(1,), 0x80:(5,),
    0x93:(1,), 0x95:(1,), 0xA0:(1,), 0xA1:(2,), 0xA2:(3,), 0xA3:(1,),
    0xA5:(1,), 0xA6:(2,),
}
_ACTION_TEXT = {0x0E:(1,),0x38:(1,),0xB0:(2,),0xD0:(2,),0xBA:(1,)}
_STAGE_WIDTH = {0x21:112,0x22:84,0x23:32}


def _dialect(name):
    if "/action/" in name:
        return _ACTION,_ACTION_TEXT
    if "/ai/" in name:
        return _AI,{}
    if "/battle/stage/" in name:
        return _STAGE,_SCENE_TEXT
    if name.startswith("_dlc/"):
        return _DLC,{0xF2:(2,),0xF4:(1,)}
    return _MAIN,_SCENE_TEXT


def _instructions(raw, start, table, text_offsets):
    instructions = []
    targets = set()
    strings = set()
    sections = {}
    p,end = start,len(raw)
    while p < end and raw[p]:
        op = raw[p]
        require(len(instructions) < 50000, "STSC instruction count")
        args = {}
        if op == 0x1D:
            require(p+7 <= end, "STSC condition")
            n,jump = unpack_from("<HI",raw,p+1)
            width = 7+9*n
            require(0 < n and p+width <= end, "STSC expression")
            nodes = list(iter_unpack("<BIHH",raw[p+7:p+width]))
            require(all(left <= n and right <= n for _,_,left,right in nodes), "STSC expression index")
            args.update(target=jump,nodes=nodes)
            targets.add(jump)
        elif op == 0x1E:
            require(p+7 <= end, "STSC switch")
            variable,flags = unpack_from("<IH",raw,p+1)
            width = 7+8*(flags&0x7FFF)
            require(p+width <= end, "STSC cases")
            cases = list(iter_unpack("<II",raw[p+7:p+width]))
            targets.update(target for _,target in cases)
            args.update(variable=variable,flags=flags,cases=cases)
        else:
            width = table.get(op,0)
            require(0 < width <= end-p, f"STSC OP {op:02X} @ {p}")
            if op in (6,0x0B,0x1A,0x80):
                jump, = words(raw,p+2 if op==0x0B else p+1)
                args["target"] = jump
                targets.add(jump)
            elif table is _STAGE and op in _STAGE_WIDTH:
                a,b = words(raw,p+1,2)
                require(op not in sections and p+width <= a <= b <= len(raw)
                        and (b-a)%_STAGE_WIDTH[op] == 0, "STSC stage section")
                sections[op] = (a,b)
                args.update(start=a,end=b,count=(b-a)//_STAGE_WIDTH[op])
                end = min(end,a)
        pointers = [words(raw,p+delta)[0] for delta in text_offsets.get(op,())]
        if pointers:
            end = min(end,min(pointers))
            require(p+width <= end and max(pointers) < len(raw), "STSC string pointer")
            strings.update(pointers)
        instructions.append((p,op,width,args,pointers))
        p += width
    require(instructions and 0 <= end-p <= 15 and not any(raw[p:end]), "STSC code end")
    require(targets <= {row[0] for row in instructions}, "STSC branch address")
    if table is _STAGE:
        require(sections.keys() == _STAGE_WIDTH.keys(), "STSC missing stage sections")
    return instructions,sections,strings,end


def _stage(raw, base, sections, pos):
    rows = []
    for key,(a,b) in sorted(sections.items()):
        require(0 <= a-pos <= 3 and not any(raw[pos:a]), "Stage padding")
        pos = b
        width = _STAGE_WIDTH[key]
        for i,p in enumerate(range(a,b,width)):
            pointer, = words(raw,p)
            require(pointer == pos, "Stage name pointer")
            stop = raw.index(0,pos)
            name = raw[pos:stop].decode("cp932")
            pos = stop+1
            ident, = unpack_from("<H",raw,p+4)
            role = {0x21:"enemy",0x22:"Object",0x23:"Stage"}[key]
            details = dict(section=key,row=i,id=ident,name=name,pointer=pointer)
            if key == 0x21:
                details["level"], = unpack_from("<H",raw,p+8)
                details["HP"], = words(raw,p+12)
            details["u16"] = unpack_from(f"<{width//2}H",raw,p)
            rows.append(record(ident,role,base+p,name or f"{role}   #{ident}",fields(details)))
    return rows,pos


def script(raw, base, name, source, start=14):
    table, text_offsets = _dialect(name)
    instructions, sections, pointers, end = _instructions(raw,start,table,text_offsets)
    stage,end = _stage(raw,base,sections,end)
    strings = {}
    for ptr in sorted(pointers):
        require(ptr == end, "STSC string pool")
        stop = raw.index(0,ptr)
        strings[ptr] = raw[ptr:stop].decode("cp932")
        end = stop+1
    require(0 <= len(raw)-end <= 15 and not any(raw[end:]), "STSC trailing data")
    if start == 2:
        yield record("–","Action",base,tr("Сценарий действия без заголовка STSC",
                     "Action script without STSC header"),fields(dict(prefix=raw[:2],start=start)))
    speaker = ""
    for i,(p,op,width,args,refs) in enumerate(instructions):
        text = [strings[ref] for ref in refs]
        key,kind = i,"OP"
        label = f"OP {op:02X}"
        link = None
        info = dict(index=i,offset=p,opcode=op,arguments=raw[p+1:p+width].hex(" "),**args)
        if refs:
            info.update(pointers=refs,strings=text)
        if op == 0x1A:
            kind,label = "CALL","CALL"
        elif op == 0x1D:
            label = "IF"
        elif op == 0x1E:
            label = "SWITCH"
        elif op == 6:
            label = "JUMP"
        elif op == 0x0F:
            from donor_noire_db import _links
            link = _links(source).get(text[1].lower()+".bin")
        elif op == 0x4F and table is not _ACTION:
            speaker = text[0]
            kind = tr("Говорящий", "Speaker")
        elif op == 0x50 and text:
            kind = "dialogue"
            info["speaker"] = speaker
            if speaker:
                text = [speaker+"   ·   "+text[0]]
            speaker = ""
        elif op in (0xA3,0xF4) and text:
            kind = "dialogue"
        elif op == 0x80:
            kind = tr("Выбор", "Choice")
        elif (op == 0x38 and table is _ACTION or op == 0x69 and table is _MAIN) and text:
            kind = tr("ID реплики", "Line ID")
            key = text[0] or i
        if "target" in args:
            label += f"   →   0x{args['target']:X}"
        caption = "   ·   ".join(t for t in text if t) or f"{label}   [{i}]"
        yield record(key,kind,base+p,caption,fields(info),link)
    yield from stage

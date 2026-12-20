"""Read the original text LIP frame tables for the motion track viewer.

Each vowel, SLT and each recorded class has its own binary lane. No audio
matching or estimates based on a voice filename or authoring path are made.
"""
import re

import numpy as np

from donor_gbin import require
from donor_sample_channels import floats
from editor_text import tr


_CLASSIC = (1,2,3,4,5,15,16,17)
_MARKS = (b"A",b"I",b"U",b"E",b"O",b"SLT")
_CLASSES = (b"C",b"V",b"S")
_LIMIT = 2 << 20
_STAMP = re.compile(rb"[0-9]{2}:[0-9]{2}:[0-9]{2}")
_ROW = re.compile(
    rb"[ \t]*([0-9]{2}:[0-9]{2}:[0-9]{2})[ \t]+(SLT|[AIUEO])[ \t]+"
    rb"(-?[0-9]{1,6}(?:\.[0-9]{1,8})?)[ \t]+(-?[0-9]{1,7})[ \t]+"
    rb"([CVS])[ \t]+(-?[0-9]{1,7})[ \t]*;[ \t]*(-?[0-9]{1,7})[ \t]*"
)


def supported(game,name):
    path = name.partition("#")[0].lower()
    if game==12:
        # Loose subtitle TXT files share the extension only.
        return bool(re.fullmatch(r"[0-9]{3}/[0-9a-f]{8}-78f0f4ac\.txt",path))
    return game in (*_CLASSIC,21) and path.endswith(".lip")


def _stamp(token,rate):
    require(_STAMP.fullmatch(token),"LIP timestamp")
    minute,second,frame = int(token[:2]),int(token[3:5]),int(token[6:])
    require(second<60 and frame<rate,"LIP timestamp range")
    return (minute*60+second)*rate+frame


def describe(raw,member=None):
    """Preserve all authored frames, including a nonzero first timecode."""
    require(member in (None,"LIP") and 0<len(raw)<=_LIMIT,"LIP selection")
    lines = raw.splitlines(keepends=True)
    require(7<=len(lines)<=50000 and all(len(x)<=4096 for x in lines[:6]),"LIP table")
    header = [x.partition(b";")[0].strip() for x in lines[:6]]
    require(header[1].split()[:7]==[b"SLT",b"5",*_MARKS[:5]],"LIP header")
    require(header[2].isdigit() and len(header[2])<=3 and header[5].isdigit() and len(header[5])<=5,
            "LIP rate / length")
    rate = int(header[2])
    count = len(lines)-6
    require(0<rate<=100 and int(header[5])==count,"LIP frame count")
    declared = _stamp(header[3],rate)
    start = sum(map(len,lines[:6]))
    frames,marks,classes,numbers = [],[],[],[]
    for i,raw_line in enumerate(lines[6:]):
        line = raw_line.rstrip(b"\r\n")
        row = _ROW.fullmatch(line)
        require(row,"LIP row")
        stamp,mark,level,number,code,value,tail = row.groups()
        index = _stamp(stamp,rate)
        if i==0:
            first = index
            offsets = [start+row.start(j) for j in range(1,8)]
        require(index==first+i,"LIP frame order")
        marks.append(mark)
        classes.append(code)
        numbers.append((float(level),int(number),int(value),int(tail)))
        frames.append(line.decode("ascii").strip())

    # Each key time is relative to the source timeline, even for an excerpt.
    times = (np.arange(count,dtype=np.float64)+first)/rate
    keys = np.empty((count,2),dtype="<f4")
    keys[:,0] = times
    channels = []

    def add(name,column,values,binary=False):
        keys[:,1] = values
        off = offsets[column-1]
        storage = tr("Метка активна при 1","1 indicates the active label") if binary else tr(
            "Число из исходной строки","Original numeric value")
        channels.append(dict(track=len(channels),name=name,axis=12,components=1,keyStride=2,
                             offset=off,discrete=binary,storage=f"LIP   ·   {storage}   ·   0x{off:X}",
                             values=floats(keys[:,1]),keys=floats(keys),variation=float(np.ptp(keys[:,1]))))

    for column,title,alphabet,codes in (
            (2,tr("Метка","Label"),_MARKS,marks),(5,tr("Код","Code"),_CLASSES,classes)):
        data = np.asarray(codes,dtype="S3")
        for code in alphabet:
            add(title+" "+code.decode("ascii"),column,data==code,True)
    # The numeric fields are retained even for files with fixed levels.
    # Their interpretation varies between the original and the WAV variant.
    for column,values in zip((3,4,6,7),np.asarray(numbers,dtype="<f4").T):
        name = (tr("После знака ;","After ;") if column==7 else tr("Поле ","Field ")+str(column))
        add(name,column,values)

    status = [tr("Метки и коды принимают значение 1 в активных кадрах.",
                 "Labels and codes are 1 on active frames.")]
    if first:
        status.append(tr("Первый кадр файла","First frame in file")+f" #{first}.")
    if declared!=first+count:
        status.append(tr("По заголовку {0} кадров, в таблице {1}. Показаны все строки.",
                         "The header indicates {0} frames. All {1} rows are shown.").format(declared,count))
    return dict(member="LIP",members=["LIP"],frames=count,tracks=len(channels),step=1/rate,
                firstFrame=first,sourceFrames=first+count,seconds=count/rate,channels=channels,
                lipFrames=frames,lipInfo=" ".join(status))


def inspect_samples(source,archive,name,index,member=None):
    game = source.game
    require(supported(game,name),"LIP path")
    if game in (12,21):
        kind = "txt" if game==12 else "lip"
        i,j,child = source.resolve(archive,name,index,(kind,))
        entry = source.table(i)[1][j]
        require(child is None and entry[-1]==0x78f0f4ac and 0<entry[1]<=_LIMIT,"LIP resource")
        raw = source.read(i,j,kind)
    else:
        from donor_model import ism_source
        raw = ism_source(source,archive,name,index)[0]
    return describe(raw,member)

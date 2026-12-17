"""Read all standalone DW_PACK TIDs. Write one JSON object per entry, never pixel data."""
from collections import Counter
import json
from pathlib import Path
import struct
import sys
from donor_validation import classify


def inspect(source, entry):
    from rebirth_tid import texture
    from megadimension import tid
    item=dict(game=source.game,archive=entry.archive,id=entry.index,path=entry.name,bytes=entry.size)
    if entry.size==0:
        return dict(item,status="empty")
    if entry.size>64*1024*1024:
        return dict(item,status="limit")
    try:
        data=source.read(entry)
    except (ValueError,OSError,KeyError) as error:
        return dict(item,status="read",reason=str(error)[:250])
    item["header"]=data[:4].hex()
    try:
        image=(tid if source.game in (4,5) else texture)(data)
        image.load()
        return dict(item,status="ok",width=image.width,height=image.height)
    except (ValueError,IndexError,OSError,struct.error) as error:
        return dict(item,status=classify(data,source.game,error),reason=str(error)[:250])


def scan(source,output):
    counts=Counter()
    for path,entries in source.entries.items():
        if not path.endswith(".tid"):
            continue
        for record in entries:
            result=inspect(source,record)
            counts[result["status"]]+=1
            output.write(json.dumps(result,ensure_ascii=False)+"\n")
            if sum(counts.values())%100==0:
                output.flush()
    return counts


if __name__=="__main__":
    from rebirth import Install
    cli,folder,dest=map(Path,sys.argv[1:])
    source=Install(cli,folder)
    with dest.open("x", encoding="utf-8") as output:
        print(scan(source,output))

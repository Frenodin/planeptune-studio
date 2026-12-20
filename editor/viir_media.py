"""VIIR sound banks embedded in CL3 effects, alongside the standalone XACT banks."""
from viir import check, child_id


def entries(source,only=None):
    from donor_streams import Entry
    for i,archive in source.archives.items():
        if only is not None and archive != only:
            continue
        _,rows = source.table(i)
        with source.path(archive).open("rb") as f:
            for j,row in enumerate(rows):
                if row[2] != "cl3":
                    continue
                for k,(label,_,size) in enumerate(source.folder(i,j,f)):
                    if size and label.lower().endswith(".acb"):
                        name = source.name(i,j,k).rsplit("#",1)[0]
                        yield Entry(archive,name,child_id(source.starts[i]+j,k),size,None,0,"viir")


def audio(source,entry):
    parent = (entry.index-0x10000000)//1024
    i, = (i for i,name in source.archives.items() if name == entry.archive)
    j = parent-source.starts[i]
    _,_,k = source.resolve(entry.archive,entry.name+f"#{j}",entry.index,("cl3",))
    check(k is not None and entry.name.lower().endswith(".acb"), "ACB identity")
    raw = source.child(i,j,k)
    check(len(raw)==entry.size and raw.startswith(b"@UTF"), "ACB")
    return raw

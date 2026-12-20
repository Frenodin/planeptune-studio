"""Indexed map selections for CAT, PCK and PSSG games.

The same keyed table feeds metadata and actual project import. A resource name
or an integer on its own is insufficient to identify an entry in another CPK.
"""
import json
from donor_world import check


def _reader(game):
    if game in (8,9):import donor_cat_world as impl
    elif game==10:import donor_ninja_world as impl
    elif game==11:import donor_noire_world as impl
    elif game==14:import donor_pssg_world as impl
    else:raise ValueError("Legacy maps · game")
    return impl


def _catalog(source):
    table=getattr(source,"_legacy_world_index",None)
    if table is None:
        if source.game==14:
            arc=source.archives["object"].name
            rows=((p+"#"+str(row),arc,i) for p,(row,i,*_) in source.table("object").items())
        else:
            from donor_legacy_model import _records
            rows=((name,arc,i) for i,(arc,name,_,_) in _records(source).items())
        table=_reader(source.game).catalog(source,rows)
        source._legacy_world_index=table
    return table


def map_files(source):
    table=_catalog(source)
    if source.game==10:
        return {key for name,key in table.items() if name not in _reader(10).TABLES}
    return set(table.values())


def cells(source,asset):
    table=_catalog(source)
    check(asset in table,"legacy map selection")
    return _reader(source.game).cells(source,table,asset)


def preview(source,archive,name,index):
    table=_catalog(source)
    check(table.get(name)==(archive,index),"legacy map preview")
    return _reader(source.game).preview(source,table,name)


def data_rows(source,archive,name,index):
    table=_catalog(source)
    check(table.get(name)==(archive,index),"legacy map data")
    return _reader(source.game).data_rows(source,table,name)


def row(key,kind,title,fields,offset=0):
    if not isinstance(fields,str):
        fields=json.dumps(fields,ensure_ascii=False,allow_nan=False,indent=2)
    return dict(key=str(key),kind=kind,text=str(title),fields=fields,offset=int(offset))

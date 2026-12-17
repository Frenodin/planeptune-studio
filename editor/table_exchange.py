"""Round-trip the current record selection as a typed, reviewable CSV / TSV patch."""
import copy
import csv
import io
import json
from pathlib import Path
import re

from editor_text import tr
from records import Records,validate
import record_ids
import workspace as ws

LIMIT=16*1024*1024
BASE=("kind","id","_title")
SEPS={"comma":",","semicolon":";","tab":"\t"}


def location(request):
    name=request["tablePath"]
    if not isinstance(name,str) or not name.strip():raise ValueError(tr("Укажите файл.","Choose a file."))
    path=Path(name)
    if path.suffix.lower() not in (".csv",".tsv") or not path.is_absolute() or ":" in str(path)[len(path.anchor):]:
        raise ValueError(tr("Укажите путь к CSV или TSV.","Choose a CSV or TSV path."))
    return path


def cell(value):
    # Prefix text that spreadsheet software might otherwise run as a formula.
    # Doubling the leading apostrophe keeps an existing literal reversible.
    if value.startswith("'") or (value.lstrip().startswith(("=","+","-","@")) and
            not re.fullmatch(r"-[0-9]+(?:\.[0-9]+)?(?:[eE][+-]?[0-9]+)?",value)):
        return "'"+value
    return value


def uncell(value):
    return value[1:] if value.startswith("'") and cell(value[1:])==value else value


def source(db,kind,n):
    entry=db.changes.get(f"{kind}/{n}",dict(prototype=n,fields={}))
    origin=entry["prototype"]
    native=db.base[kind][origin]
    original={key:str(v) for key,v in db.defaults(kind,native).items()}
    return origin,native,original,{**original,**entry["fields"]}


def offered(db,kind):
    return set(db.ids(kind))-({41010} if kind=="story" else set())


def write_table(db,kind,path,request):
    from editor import atomic
    sep=SEPS.get(request.get("separator"))
    if not sep or (path.suffix.lower()==".tsv")!=(sep=="\t"):
        raise ValueError(tr("Расширение не соответствует разделителю.","File extension and separator disagree."))
    ids=request["selection"]
    allowed=offered(db,kind)
    if (not isinstance(ids,list) or not ids or any(type(n)!=int or n not in allowed for n in ids)
            or len(ids)!=len(set(ids))):raise ValueError(tr("Проверьте выбор записей.","Check record selection."))
    rows=[]
    fields={}
    for n in ids:
        values=source(db,kind,n)[3]
        fields.update(dict.fromkeys(values))
        rows.append((n,db.describe(kind,n)[0],values))
    if not fields or set(fields).intersection(BASE):raise ValueError("CSV · "+kind)
    stream=io.StringIO(newline="")
    out=csv.writer(stream,delimiter=sep,lineterminator="\r\n")
    out.writerow([*BASE,*fields])
    for n,title,values in rows:
        out.writerow([kind,n,cell(title),*(cell(values.get(key,"")) for key in fields)])
    data=stream.getvalue().encode("utf-8-sig")
    if len(data)>LIMIT:raise ValueError(tr("Более 16 МиБ. Сузьте выбор.","Over 16 MiB. Narrow the selection."))
    if path.exists():raise FileExistsError(tr("Файл существует. Выберите новое имя.","File exists. Choose a new name."))
    if not path.parent.is_dir():raise ValueError(str(path.parent))
    atomic(path,data,exclusive=True)
    return dict(total=len(rows),columns=len(fields),path=str(path))


def parse(path):
    if not path.is_file():raise ValueError(tr("Файл не найден.","File not found."))
    with path.open("rb") as f:raw=f.read(LIMIT+1)
    if len(raw)>LIMIT:raise ValueError("CSV / TSV · 16 MiB")
    try:text=raw.decode("utf-8-sig")
    except UnicodeError:raise ValueError(tr("Сохраните таблицу в UTF-8.","Save the table in UTF-8.")) from None
    if "\x00" in text:raise ValueError("CSV / TSV · NUL")
    first=text.partition("\n")[0]
    choices=[sep for sep in SEPS.values() if sep in first]
    if len(choices)!=1 or (path.suffix.lower()==".tsv")!=(choices[0]=="\t"):
        raise ValueError(tr("Проверьте разделитель и расширение файла.","Check the delimiter and file extension."))
    sep=choices[0]
    stream=io.StringIO(text,newline="")
    reader=csv.reader(stream,delimiter=sep,strict=True)
    prior=csv.field_size_limit(262146)
    rows=[]
    try:
        headers=next(reader,[])
        if (not {"kind","id"}.issubset(headers) or not set(headers).difference(BASE) or
                len(headers)!=len(set(headers)) or any(not h or h.strip()!=h for h in headers)):
            raise ValueError(tr("Нужны kind, id и поля без повторов.","Supply kind, id and unique field names."))
        while True:
            line=reader.line_num+1
            row=next(reader,None)
            if row is None:break
            if len(row)!=len(headers):
                raise ValueError(tr("Строка ","Row ")+f"{line} · {len(row)} / {len(headers)} "+
                                 tr("столбцов. Проверьте разделитель.","columns. Check the delimiter."))
            if (len(rows)+1)*len(headers)>4000000:raise ValueError("CSV / TSV · 4 000 000")
            rows.append((line,dict(zip(headers,row))))
    except csv.Error as error:
        raise ValueError(tr("Ошибка CSV в строке ","CSV error on row ")+str(reader.line_num)+" · "+str(error)) from None
    finally:csv.field_size_limit(prior)
    if not rows:raise ValueError(tr("Нет строк данных.","No data rows."))
    return ws.fingerprint(raw),headers,rows,sep


def prepare(db,kind,doc,path):
    digest,headers,rows,sep=parse(path)
    valid=offered(db,kind)
    seen=set()
    fields=[key for key in headers if key not in BASE]
    present=set()
    changes=copy.deepcopy(doc)
    diffs=[]
    positions={}
    for line,row in rows:
        prefix=tr("Строка ","Row ")+str(line)
        if row["kind"]!=kind:raise ValueError(prefix+" · kind · "+kind)
        if not re.fullmatch(r"[1-9][0-9]{0,9}",row["id"]) or int(row["id"]) not in valid:
            raise ValueError(prefix+" · "+tr("Неизвестный ID","Unknown ID")+" · "+row["id"][:60])
        n=int(row["id"])
        prefix+=f" · #{n}"
        if n in seen:raise ValueError(prefix+" · "+tr("Повтор ID","Duplicate ID"))
        seen.add(n)
        origin,native,original,values=source(db,kind,n)
        title=db.describe(kind,n)[0]
        if "_title" in row and uncell(row["_title"])!=title:
            raise ValueError(prefix+" · "+tr("_title — подпись для сверки. Название меняется в name.","_title is read-only. Edit the name field."))
        present.update(values)
        edited={}
        for key in fields:
            raw=uncell(row[key])
            if key not in values:
                if raw:raise ValueError(prefix+" · "+tr("Нет поля ","No field ")+key[:100])
                continue
            if raw!=values[key]:edited[key]=raw
        if not edited:continue
        schema=db.schema(kind,native)
        labels={field["key"]:field["label"] for field in schema}
        try:
            validate(schema,{**values,**edited})
        except ValueError as exc:
            raise ValueError(prefix+" · "+str(exc)) from exc
        for key,value in edited.items():
            diffs.append(dict(line=line,number=n,title=title,field=key,label=labels[key],before=values[key],after=value))
        values.update(edited)
        delta={k:v for k,v in values.items() if v!=original[k]}
        key=f"{kind}/{n}"
        positions[key]=prefix
        if origin!=n or delta:changes["changes"][key]=dict(prototype=origin,fields=delta)
        else:changes["changes"].pop(key,None)
    unknown=set(fields)-present
    if unknown:raise ValueError(tr("Неизвестные поля · ","Unknown fields · ")+", ".join(sorted(unknown))[:220])
    if len(json.dumps(diffs,ensure_ascii=False))>10*1024*1024:
        raise ValueError(tr("Слишком много правок для просмотра. Разделите таблицу.","Too many changes to preview. Split the table."))
    # Rebuild the entire candidate in memory. This also runs relationship, AI,
    # story script, camera and reward validation from the record editor.
    checked=Records(db.a,changes,positions=positions) if diffs else db
    return checked,changes,dict(diffs=diffs,rowsRead=len(rows),total=len(positions),
                               separator=next(k for k,v in SEPS.items() if v==sep)),digest


def command(root,db,doc,request):
    from editor import atomic,json_bytes
    kind=request["kind"]
    path=location(request)
    cmd=request["cmd"]
    if cmd=="table-write":return write_table(db,kind,path,request)
    checked,candidate,report,digest=prepare(db,kind,doc,path)
    named=(root/ws.FILE).is_file()
    project=ws.contents(root) if named else None
    target=root/"Records.svsdata.json"
    initial=ws.current(target)
    if (initial or ws.fingerprint(b""))!=request["revision"] or named and project["files"].get(target.name)!=initial:
        raise ValueError(tr("Файл записей изменился. Откройте проект заново.","Records changed. Reopen the project."))
    profile=record_ids.sync(root,checked,check=True) if report["diffs"] else None
    data=json_bytes(candidate)
    token=ws.revision(dict(source=digest,kind=kind,revision=request["revision"],file=str(path),profile=profile,
                           project=ws.revision(project) if named else str(root),result=ws.fingerprint(data)))
    if cmd=="table-preview":
        return dict(report,approval=token if report["diffs"] else None)
    if cmd!="table-apply" or not report["diffs"] or token!=request.get("approval") or ws.current(path)!=digest:
        raise ValueError(tr("Обновите предпросмотр таблицы.","Refresh the table preview."))
    record_ids.sync(root,checked,profile)
    if named:ws.publish_batch(root,project,{target.name:data},"import-table")
    else:atomic(target,data,expected_hash=initial,exclusive=initial is None)
    return dict(total=report["total"],columns=len(report["diffs"]),revision=ws.fingerprint(data))

"""One verified output for a saved workspace. No changes to the game or the library."""
import json
from pathlib import Path
import shutil
import uuid
from datetime import datetime
from catalog import sha
from stand import DATA,BUILD
from editor_text import tr


def merge_value(base,first,second,where):
    if second==base or first==second:return first
    if first==base:return second
    if type(base)==type(first)==type(second):
        if isinstance(base,dict) and base.keys()==first.keys()==second.keys():
            return {k:merge_value(v,first[k],second[k],where+"."+k) for k,v in base.items()}
        if isinstance(base,list) and len(base)==len(first)==len(second):
            # Positional arrays are safe only if existing row identities have not moved.
            if all(not isinstance(v,dict) or "id_" not in v or x.get("id_")==y.get("id_")==v["id_"]
                   for v,x,y in zip(base,first,second)):
                return [merge_value(v,x,y,where+(" #"+str(v["id_"]) if isinstance(v,dict) and "id_" in v else "["+str(i)+"]")) for i,(v,x,y) in enumerate(zip(base,first,second))]
    values=(" · "+str(first)[:60]+" / "+str(second)[:60]) if type(first) in (str,int,float,bool) and type(first)==type(second) else ""
    raise ValueError(tr("Разные значения","Different values")+" · "+where+values)


def merge_bundle(source,inputs,dest):
    import UnityPy
    def load(p):
        bundle,=UnityPy.load(p.read_bytes()).files.values()
        return bundle
    original=load(source)
    expected={}
    owners={}
    for key,path in inputs:
        other=load(path)
        if list(original.files)!=list(other.files):raise ValueError(key+" · bundle members")
        for name,member in original.files.items():
            copy=other.files[name]
            if not hasattr(member,"objects"):
                if member.bytes!=copy.bytes:raise ValueError(key+" · "+name)
                continue
            if member.objects.keys()!=copy.objects.keys():raise ValueError(key+" · PathID")
            for pid,obj in member.objects.items():
                changed=copy.objects[pid]
                if changed.type!=obj.type:raise ValueError(key+" · "+str(pid))
                if obj.get_raw_data()==changed.get_raw_data():continue
                if obj.type.name!="MonoBehaviour":raise ValueError(key+" · "+obj.type.name+" #"+str(pid))
                identity=(name,pid)
                base=obj.read_typetree()
                value=changed.read_typetree()
                if value==base:continue
                tag=str(base.get("m_Name") or name)
                try:expected[identity]=merge_value(base,expected.get(identity,base),value,tag)
                except ValueError as ex:raise ValueError(", ".join(owners[identity]+[key])+" · "+str(ex)) from ex
                owners.setdefault(identity,[]).append(key)
    if not expected:raise ValueError("No changed tables")
    for (name,pid),tree in expected.items():original.files[name].objects[pid].save_typetree(tree)
    dest.write_bytes(original.save("lz4"))
    check=load(dest)
    for name,member in original.files.items():
        saved=check.files[name]
        if not hasattr(member,"objects"):
            if member.bytes!=saved.bytes:raise ValueError(name)
            continue
        if member.objects.keys()!=saved.objects.keys():raise ValueError(name)
        for pid,obj in member.objects.items():
            if (name,pid) in expected:
                if saved.objects[pid].read_typetree()!=expected[name,pid]:raise ValueError("Verify #"+str(pid))
            elif obj.get_raw_data()!=saved.objects[pid].get_raw_data():raise ValueError("Unexpected change #"+str(pid))
    return len(expected)


class ProjectOutput:
    def __init__(self,game,folder):
        self.game=Path(game)
        self.stage=folder/"build"
        self.inputs=folder/"inputs"
        self.targets={}
        self.paths={}
        self.bundles={}
        self.products={}

    def reserve(self,name,digest,key):
        name=name.casefold()
        old=self.targets.get(name)
        if old and old[0]!=digest:
            raise ValueError(tr("Пересечение выходных файлов","Conflicting output")+" · "+old[1]+" · "+name)
        self.targets[name]=(digest,key)

    def add(self,key,temp,file,targets):
        parts=file.relative_to(temp).parts
        start=next((i for i,p in enumerate(parts) if p.casefold() in (DATA.casefold(),"bepinex")),None)
        if start is not None:
            relative=Path("Files",*parts[start:])
        elif file.suffix.lower()==".svsmod":
            relative=Path("Packages",file.name)
        else:
            relative=Path("Resources",key,file.name)
        target=relative.as_posix()
        ident=target.casefold()
        dest=self.stage/relative
        dest.parent.mkdir(parents=True,exist_ok=True)
        if file.suffix.lower()==".bundle" and start is not None:
            self.inputs.mkdir(exist_ok=True)
            saved=self.inputs/(uuid.uuid4().hex+".bundle")
            shutil.copyfile(file,saved)
            self.bundles.setdefault(ident,[]).append((key,saved))
        else:
            for name,digest in targets:self.reserve(name,digest,key)
            digest=sha(file)
            if start is not None:self.reserve("/".join(parts[start:]),digest,key)
            self.reserve("output/"+ident,digest,key)
            if ident not in self.paths:shutil.copyfile(file,dest)
        self.paths.setdefault(ident,relative)
        self.products.setdefault(ident,[]).append(key)
        return self.paths[ident].as_posix()

    def finish(self):
        for ident,inputs in self.bundles.items():
            relative=self.paths[ident]
            dest=self.stage/relative
            game_path=relative.relative_to("Files")
            keys=", ".join(k for k,_ in inputs)
            try:
                if len({sha(f) for _,f in inputs})==1:
                    shutil.copyfile(inputs[0][1],dest)
                else:
                    count=merge_bundle(self.game/game_path,inputs,dest)
                    yield "✓ "+game_path.name+" · "+tr("Объединено таблиц","Tables merged")+" "+str(count)+" · "+keys
                self.reserve(game_path.as_posix(),sha(dest),keys)
            except Exception as e:
                owners="" if any(k in str(e) for k,_ in inputs) else keys+" · "
                yield "× "+owners+game_path.name+" · "+str(e)

    def publish(self,folder,sources):
        files=[dict(path=rel.as_posix(),sha256=sha(self.stage/rel),documents=self.products[k])
               for k,rel in self.paths.items()]
        (self.stage/"project-output.json").write_text(json.dumps(dict(format=1,build=BUILD,files=files,sources=sources),
            indent=2,ensure_ascii=False),"utf8")
        dest=folder/(datetime.now().strftime("Build-%Y%m%d-%H%M%S-")+uuid.uuid4().hex[:8])
        self.stage.rename(dest)
        return dest

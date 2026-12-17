"""MegaTagmension PC. Read CAT files below data and resolve the four CharaP groups."""
import io
from pathlib import Path
import sys
from action_u import ActionU, FORMS, directory, dds, require, words


def character_table(raw):
    require(words(raw,0)[0]==4,"MegaTagmension CharaP")
    result={}
    group=16
    for label in ("CHARA","CHARACOS","PPARTS","ACC"):
        require(raw[group:group+32].rstrip(b"\0")==label.encode(),label)
        count=words(raw,group+32)[0]
        end=group+36+count*324
        require(end<=len(raw),label)
        for i,at in enumerate(range(group+36,end,324)):
            code=raw[at:at+32].split(b"\0",1)[0].decode("ascii")
            path=raw[at+128:at+324].split(b"\0",1)[0].decode("ascii")
            if len(code)==3 and code[0] in "ng" and code[1:].isdigit() and path:
                if path.startswith("chara/") and path.split("/")[1]!=code[1:]:continue
                key=(label,code,path)
                require(key not in result,path)
                result[key]=dict(group=label,row=i,offset=at+128)
        group=end
    require(group==len(raw),"CharaP size")
    return result


class MegaTag(ActionU):
    game=9
    app="MegaTagmension"
    def __init__(self,root):
        folder=Path(root).resolve(strict=True)
        self.root=(folder/"data").resolve(strict=True)
        self.sources={}
        require(self.root.is_relative_to(folder) and (folder/"MegaTagmension Blanc.exe").is_file(),self.app)
        for name in ("Fnames/CharaP.fnm","ui/comtex.cat","chara/00/g00Pro00_00.cat","chara/00/n00Cos02_00.cat"):
            self.path(name)

    def section_name(self,name,kind,i):
        if kind==0 and name.startswith("chara/"):
            if "head" in name:return ("head" if i==0 else "hair")+".tmd0"
            if "Cos" in name:return "body.tmd0"
            if "Pro" in name:return "processor.tmd0"
            return "data"
        return super().section_name(name,kind,i)

    def profile(self,portraits=True):
        table="Fnames/CharaP.fnm"
        catalog=character_table(self.read(table))
        icon="ui/comtex.cat"
        specs,pics={},{}
        if portraits:
            raw=self.read(icon)
            (at,size),=[(at,size) for k,i,at,size in directory(io.BytesIO(raw),len(raw)) if (k,i)==(1,0)]
            pack=raw[at:at+size]
            require(words(pack,4)[0]==33,"comtex")
        for kind,code in FORMS.items():
            hdd=kind=="hdd"
            body="chara/00/"+("g00Cos00_00.cat" if hdd else "n00Cos02_00.cat")
            head=f"chara/00/{code}head00_00.cat"
            slot=19 if hdd else 5
            spec=dict(mesh=body,head=head,portrait=icon,modelId=code,itemId=Path(body).stem,
                      portraitSlot=slot,records={})
            if hdd:spec["processor"]="chara/00/g00Pro00_00.cat"
            for field,key in (("mesh","CHARACOS"),("head","CHARA"),("processor","PPARTS")):
                if field in spec:
                    record=catalog.get((key,code,spec[field]))
                    require(record,spec[field])
                    spec["records"][field]=record
            if portraits:
                image=dds(pack,slot)
                rect=image.getchannel("A").getbbox()
                require(image.size==(224,192) and rect,icon)
                pics[kind]=image.crop(rect)
                spec.update(portraitRect=list(rect),portraitPackOffset=at)
            specs[kind]=spec
        return dict(format=1,app=self.app,game=self.game,database=table,forms=specs),pics


if __name__=="__main__":
    for row in MegaTag(sys.argv[1]).index():
        print(*row,sep="\t")


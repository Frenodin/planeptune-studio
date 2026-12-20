"""Read the public IL2CPP v29 metadata tables, symbols and declaration relationships.

No native image is loaded. String literal payloads, default-value payloads,
attribute arguments and assembly key material are not presented as source text.
"""
from array import array
from collections import defaultdict
from struct import calcsize,iter_unpack,unpack_from

from donor_gbin import require
from donor_structured import fields,record
from editor_text import tr


PATH = "Data/Managed/Metadata/global-metadata.dat"

_TABLES = (
    ("StringLiteral","II","length dataIndex"),
    ("StringLiteralData","",""),
    ("String","",""),
    ("Event","5iI","name type add remove raise token"),
    ("Property","3i2I","name get set attrs token"),
    ("Method","5iI4H","name declaringType returnType parameterStart genericContainer token flags iflags slot parameterCount"),
    ("ParameterDefaultValue","3i","parameter type dataIndex"),
    ("FieldDefaultValue","3i","field type dataIndex"),
    ("DefaultValueData","",""),
    ("FieldMarshaledSize","3i","field type bytes"),
    ("Parameter","iIi","name token type"),
    ("Field","2iI","name type token"),
    ("GenericParameter","2i2h2H","owner name constraintsStart constraintsCount num flags"),
    ("GenericParameterConstraint","i","type"),
    ("GenericContainer","4i","owner typeArgCount isMethod genericParameterStart"),
    ("NestedType","i","typeDefinition"),
    ("Interface","i","type"),
    ("VTableMethod","I","encodedMethod"),
    ("InterfaceOffset","2i","interfaceType offset"),
    ("TypeDefinition","7iI8i8H2I",
     "name namespace byvalType declaringType parent elementType genericContainer flags "
     "fieldStart methodStart eventStart propertyStart nestedTypesStart interfacesStart vtableStart interfaceOffsetsStart "
     "methodCount propertyCount fieldCount eventCount nestedTypeCount vtableCount interfacesCount interfaceOffsetsCount "
     "bitfield token"),
    ("Image","7iI2i","name assembly typeStart typeCount exportedTypeStart exportedTypeCount entryPoint token attributeStart attributeCount"),
    ("Assembly","iI14i","image token referencedAssemblyStart referencedAssemblyCount name culture"),
    ("FieldRef","ii","type field"),
    ("ReferencedAssembly","i","assembly"),
    ("AttributeData","",""),
    ("AttributeDataRange","II","token startOffset"),
    ("UnresolvedVirtualCallParameterType","i","type"),
    ("UnresolvedVirtualCallParameterRange","ii","start length"),
    ("WindowsRuntimeTypeName","ii","name type"),
    ("WindowsRuntimeString","",""),
    ("ExportedTypeDefinition","i","typeDefinition"),
)
_IDS = {kind:i for i,(kind,_,_) in enumerate(_TABLES)}
# (child table, first index column, count column) of each declaring class.
_CHILDREN = ((11,8,18),(5,9,16),(3,10,19),(4,11,17),(15,12,20),(16,13,22),(17,14,21),(18,15,23))
_PAGE = 256


class Metadata:
    def __init__(self,data):
        require(256<=len(data)<=64<<20 and unpack_from("<3I",data)==(0xfab11baf,29,256),
                "IL2CPP metadata version")
        self.raw = data
        self.header = list(iter_unpack("<2I",memoryview(data)[8:256]))
        self.counts = []
        self.strides = []
        cursor = 256
        for (start,n),(_,fmt,_) in zip(self.header,_TABLES):
            stride = calcsize("<"+fmt) if fmt else 1
            require(start==cursor and n%stride==0 and n<=len(data)-start,"IL2CPP table extent")
            cursor += n
            self.strides.append(stride)
            self.counts.append(n//stride)
        require(cursor==len(data) and 0<self.counts[20]==self.counts[21]<=1024
                and 0<self.counts[19]<=100000 and self.counts[5]<=500000, "IL2CPP directory")
        self.types = {}
        self.owners = {}
        self._strings = {}
        self._validate()

    def row(self,table,i):
        require(0<=i<self.counts[table] and _TABLES[table][1], "IL2CPP row")
        return unpack_from("<"+_TABLES[table][1],self.raw,self.offset(table,i))

    def offset(self,table,i):
        return self.header[table][0]+i*self.strides[table]

    def name(self,i):
        if i not in self._strings:
            p,n = self.header[2]
            require(0<=i<n and (not i or self.raw[p+i-1]==0), "IL2CPP string index")
            end = self.raw.find(b"\0",p+i,p+n)
            require(p+i<=end<=p+i+65536,"IL2CPP name terminator")
            self._strings[i] = self.raw[p+i:end].decode("utf8")
        return self._strings[i]

    def class_name(self,i):
        name,namespace = self.row(19,i)[:2]
        return ".".join(filter(None,(self.name(namespace),self.name(name))))

    def _range(self,table,i,child,col,count,sentinel=0):
        pos,n = self.row(table,i)[col],self.row(table,i)[count]
        require(n>=0 and ((not n and pos==-1) or 0<=pos<=self.counts[child]-n-sentinel),
                "IL2CPP "+_TABLES[child][0]+" range")
        return range(pos,pos+n)

    def _partition(self,table,child,col,count,sentinel=0):
        owners = array("i",[-1])*(self.counts[child]-sentinel)
        for i in range(self.counts[table]):
            for j in self._range(table,i,child,col,count,sentinel):
                require(owners[j]==-1,"IL2CPP overlapping declarations")
                owners[j] = i
        require(-1 not in owners,"IL2CPP missing declarations")
        self.owners[child] = (table,owners)

    def _validate(self):
        for args in _CHILDREN:
            self._partition(19,*args)
        for args in ((20,19,2,3),(20,30,4,5),(20,25,8,9,1),(5,10,3,9),(21,23,2,3),
                     (14,12,3,1),(12,13,2,3),(27,26,0,1)):
            self._partition(*args)
        for i in range(self.counts[20]):
            info = self.row(20,i)
            require(self.row(21,info[1])[0]==i, "IL2CPP image and assembly")
            self.name(info[0])
            self.name(self.row(21,info[1])[4])
        for i in range(self.counts[19]):
            data = self.row(19,i)
            require(data[2]>=0 and data[2] not in self.types and self.class_name(i),
                    "IL2CPP type identity")
            self.types[data[2]] = i
        for i in range(self.counts[5]):
            row = self.row(5,i)
            require(row[1]==self.owners[5][1][i], "IL2CPP method owner")
            self.name(row[0])
        for table,col in ((3,0),(4,0),(10,0),(11,0),(12,1)):
            for i in range(self.counts[table]):
                self.name(self.row(table,i)[col])
        for table in (6,7):
            for i in range(self.counts[table]):
                ident,_,offset = self.row(table,i)
                require(0<=ident<self.counts[10 if table==6 else 11] and -1<=offset<self.counts[8],
                        "IL2CPP default value")
        cursor = 0
        for length,p in iter_unpack("<II",memoryview(self.raw)[self.header[0][0]:self.header[1][0]]):
            require(cursor==p and p+length<=self.counts[1],"IL2CPP literal extent")
            cursor += length
        require(0<=self.counts[1]-cursor<4,"IL2CPP literal alignment")
        cursor = 0
        for i in range(self.counts[25]):
            start = self.row(25,i)[1]
            require(cursor<=start<=self.counts[24],"IL2CPP attributes")
            cursor = start
        require(0<=self.counts[24]-cursor<4,"IL2CPP attribute alignment")

    def label(self,table,i):
        row = self.row(table,i)
        if table==19:
            return self.class_name(i)
        if table in (3,4,5,10,11,12,20,21):
            text = self.name(row[1 if table==12 else 4 if table==21 else 0])
            if text:
                return text
        return _TABLES[table][0]+f" #{i}"

    def info(self,table,i):
        r = self.row(table,i)
        details = dict(zip(_TABLES[table][2].split(),r))
        if table==21:
            details.update(hashAlgorithm=r[7],flags=r[9],version=".".join(map(str,r[10:14])))
        for field in ("name","namespace","culture"):
            if field in details:
                details[field+"Text"] = self.name(details[field])
        for field in ("type","parent","elementType","byvalType","returnType","interfaceType"):
            value = details.get(field)
            if value in self.types:
                details[field+"Name"] = self.class_name(self.types[value])
        if table in self.owners and i<len(self.owners[table][1]):
            parent,owners = self.owners[table]
            details["ownerTable"] = _TABLES[parent][0]
            details["ownerIndex"] = owners[i]
        if table==25 and i+1<self.counts[25]:
            details["length"] = self.row(25,i+1)[1]-r[1]
        if table==5:
            details["parameters"] = [self.info(10,j) for j in self._range(5,i,10,3,9)]
        if table in (3,4):
            t = self.row(19,details["ownerIndex"])
            for name in (("add","remove","raise") if table==3 else ("get","set")):
                k = details[name]
                if k!=-1:
                    require(0<=k<t[16],"IL2CPP accessor")
                    details[name+"Method"] = dict(index=t[9]+k,name=self.label(5,t[9]+k))
        return details

    def pages(self,table):
        if _TABLES[table][1]:
            step = 1 if table in (19,20,21) else _PAGE
            for i in range(0,self.counts[table],step):
                yield i,min(self.counts[table],i+step)

    def path(self,index,table,i):
        from donor_unity_preview import _leaf
        single = table in (19,20,21)
        n = i if single else i//_PAGE*_PAGE
        kind = _TABLES[table][0]
        title = _leaf(self.label(table,n)) if single else f"{n}-{min(n+_PAGE,self.counts[table])-1}"
        return f"unity/{index}/md/{n}/{kind}/{title}.asset"

    def decode_path(self,index,path):
        parts = path.split("/")
        require(len(parts)==6 and parts[2]=="md" and parts[3].isdigit() and parts[4] in _IDS,
                "IL2CPP selection")
        table,i = _IDS[parts[4]],int(parts[3])
        require(_TABLES[table][1] and i<self.counts[table] and self.path(index,table,i)==path,
                "IL2CPP table identity")
        return table,i

    def entry(self,index,table,i,*,link=None):
        target = self.path(index,*link) if link is not None else None
        return record(i,_TABLES[table][0],self.offset(table,i),self.label(table,i),
                      fields(self.info(table,i)),target)

    def detail(self,index,path):
        table,i = self.decode_path(index,path)
        if table==21:
            asm = self.row(21,i)
            yield self.entry(index,table,i,link=(20,asm[0]))
            for ref in self._range(21,i,23,2,3):
                other = self.row(23,ref)[0]
                require(0<=other<self.counts[21],"IL2CPP assembly link")
                yield self.entry(index,21,other,link=(21,other))
            return
        if table==20:
            yield self.entry(index,20,i,link=(21,self.row(20,i)[1]))
            for cls in self._range(20,i,19,2,3):
                yield self.entry(index,19,cls,link=(19,cls))
            return
        if table==19:
            yield self.entry(index,19,i,link=(20,self.owners[19][1][i]))
            parent = self.types.get(self.row(19,i)[4])
            if parent is not None:
                yield self.entry(index,19,parent,link=(19,parent))
            for child,col,amount in _CHILDREN:
                for k in self._range(19,i,child,col,amount):
                    target = (19,self.row(15,k)[0]) if child==15 else (child,k)
                    yield self.entry(index,child,k,link=target)
            return
        for j in range(i,min(i+_PAGE,self.counts[table])):
            target = None
            if table in self.owners and j<len(self.owners[table][1]):
                parent,owners = self.owners[table]
                target = parent,owners[j]
            yield self.entry(index,table,j,link=target)

    def summary(self,index):
        yield record(29,"IL2CPP",0,tr("Метаданные сборок","Assembly metadata"),
                     fields(dict(version=29,bytes=len(self.raw),tables=len(_TABLES))))
        for t,(name,fmt,_) in enumerate(_TABLES):
            start,n = self.header[t]
            body = dict(bytes=n,stride=self.strides[t])
            if fmt:
                body.update(rows=self.counts[t])
            link = self.path(index,t,0) if fmt and n else None
            yield record(t,"Table",start,name,fields(body),link)
        for i in range(self.counts[20]):
            yield self.entry(index,20,i,link=(20,i))
        for i in range(self.counts[19]):
            yield self.entry(index,19,i,link=(19,i))


def selected(source,archive,name,index):
    from donor_unity_preview import _identity
    original,key = _identity(source,archive,index)
    require(source.game==18 and key==PATH and
            (name==original or name.startswith(f"unity/{index}/md/")), "Metadata identity")
    if not hasattr(source,"_unity_metadata"):
        from donor_unity_startup import raw_file
        source._unity_metadata = Metadata(raw_file(source,key))
    return source._unity_metadata


def serve(source,archive,name,index,commands,output):
    import json
    from donor_unity_preview import _leaf
    from donor_unity_preview import _identity
    require(_identity(source,archive,index)[0]==name,"Metadata catalog")
    data = selected(source,archive,name,index)
    tables = {}
    for i,(kind,_,_) in enumerate(_TABLES):
        pages = list(data.pages(i))
        if pages:
            tables[kind] = pages
            print("#TYPE",kind,len(pages),sep="\t",file=output)
    print("#END",file=output,flush=True)
    for line in commands:
        try:
            if isinstance(line,bytes):
                line = line.decode("utf8")
            query = line.rstrip("\r\n")
            require(0<len(query)<=1024,"Metadata request")
            if query.startswith("#DATA\t"):
                path = query.split("\t",1)[1]
                result = list(data.detail(index,path))
                raw = json.dumps(result,ensure_ascii=False,separators=(",",":"),allow_nan=False)
                require(len(result)<=50000 and len(raw)<=32<<20,"Metadata response")
                print(raw,file=output)
            else:
                require(query in tables,"Metadata table")
                table = _IDS[query]
                for i,end in tables[query]:
                    print(index,data.path(index,table,i),archive,(end-i)*data.strides[table],
                          data.offset(table,i),0,sep="\t",file=output)
        except Exception as error:
            print("#ERROR",_leaf(str(error) or type(error).__name__),sep="\t",file=output)
        print("#END",file=output,flush=True)

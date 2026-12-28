"""Version 110 Gx object streams in Virtual Stars and VIIR."""
import math
import struct
from contextlib import contextmanager
from donor_gbin import require


TYPES={"BLS":0x4ebf72bc,"mik":0xa327835c,"mip":0x77df5fd9,
       "RSC":0x7ed3312c,"RSS":0x2e81a70d,"coj":0x81995c35,
       "hfp":0x96b393d0,"config":0x49fc98bc}


def show(values):
    return "  ".join(f"{v:.9g}" if isinstance(v,float) else str(v) for v in values)


class Reader:
    def __init__(self,raw,kind,game):
        self.raw,self.kind,self.game=raw,kind,game
        self.pos,self.seq=0,0
        self.rows=[]
        self.title=kind.upper()
        version,tag,self.total=self.take("3I")
        require(game in (12,21) and version==110 and TYPES.get(kind)==tag and
                2<=self.total<=4096 and 12*self.total<=len(raw)<=2<<20,"Gx object header")
        self.add(0,f"{self.title}   ·   v{version}",f"0x{tag:08X}\n{self.total-1} objects")

    def take(self,fmt):
        size=struct.calcsize("<"+fmt)
        require(self.pos+size<=len(self.raw),"Gx field extent")
        values=struct.unpack_from("<"+fmt,self.raw,self.pos)
        self.pos+=size
        require(all(math.isfinite(x) for x in values),"Gx parameter")
        return values

    def count(self,limit=4096):
        n,=self.take("I")
        require(n<=limit,"Gx array size")
        return n

    def string(self):
        n=self.count(512)
        end=self.pos+n
        require(n and end<=len(self.raw),"Gx string")
        value=self.raw[self.pos:end].decode("cp932")
        require(all(ord(c)>=32 for c in value),"Gx string value")
        self.pos=end
        return value

    def add(self,pos,name,*fields):
        self.rows.append(dict(key=str(len(self.rows)),kind=self.title,offset=pos,text=name,
                              fields="\n".join(fields)+f"\n0x{pos:X}"))

    def node(self,key,fmt=""):
        tag,number,version=self.take("3I")
        self.seq+=1
        require(tag==key and self.seq==number<self.total and version==1,
                f"{self.title} object {self.seq} · 0x{key:08X}")
        return self.take(fmt)

    def vector(self):
        return self.node(0xec4618e2,"3f")

    @contextmanager
    def array(self,expected=None):
        n,=self.node(0xc304c3b0,"I")
        require(n<self.total and (expected is None or n==expected),"Gx vector count")
        yield n
        require(self.count()==n,"Gx vector end")

    def config(self):
        for i in range(self.count()):
            p=self.pos
            self.node(0x198c4aed)
            key,value=self.string(),self.string()
            self.add(p,f"[{i}]   {key}",value)

    def hfp(self):
        with self.array() as n:
            for _ in range(n):
                p=self.pos
                self.node(0xc5f5e2e1)
                title=self.string()
                code,=self.take("I")
                self.add(p,title,f"{code}   ·   0x{code:08X}")

    def mik(self):
        self.feet,self.motion_values=[],[]
        for group,key,fmt in (("A",0xe4e4dc91,"3IfI2f"),("B",0xba2350ac,"2If")):
            n=self.count()
            require(n==self.count(),"MIK count")
            for i in range(n):
                p=self.pos
                values=self.node(key,fmt)
                (self.feet if group=="A" else self.motion_values).append(values)
                self.add(p,f"{group}[{i}]   ·   {values[0]}",f"0x{key:08X}   ·   {fmt}",show(values))
        p=self.pos
        self.center=self.take("2I4f")
        self.add(p,"MIK   ·   2I 4f",show(self.center))

    def mip(self):
        self.transitions,self.filters=[],[]
        def pair(i):
            p=self.pos
            # The middle word of the parameter block is a flag. Reading
            # it as float would turn an enabled setting into 1.4e-45.
            entry=self.node(0x5dd98d30,"3ifIf")
            self.transitions.append(entry)
            kind,a,b,*params=entry
            self.add(p,f"[{i}]   {a} → {b}",f"{kind}   ·   {a}   ·   {b}",show(params))

        pair(0)
        for i in range(self.count()):
            pair(i+1)
        for _ in range(self.count()):
            p=self.pos
            self.node(0xc9eec7e7)
            name=self.string()
            n=self.count()
            ids=self.take(f"{n}I")
            self.filters.append((name,ids))
            self.add(p,name,f"{n} × uint32",show(ids))

    def rsc(self):
        with self.array() as n:
            for i in range(n):
                p=self.pos
                code=self.node(0x8df94d5f,"5I2f")
                vec=[self.vector() for _ in range(3)]
                flags,count=self.take("2I")
                require(count<=256,"RSC slots")
                slots=self.take(f"{count}i")
                end,=self.take("I")
                self.add(p,f"RSC [{i}]   ·   {code[3]} / {code[4]}",
                         show(code[:5]),show(code[5:]),*(f"XYZ   {show(v)}" for v in vec),
                         f"{flags}   ·   [{count}]   {show(slots)}   ·   {end}")

    def coj(self):
        with self.array() as n:
            for i in range(n):
                p=self.pos
                header=self.node(0xdf8b5afd,"4i")
                a,b=self.vector(),self.vector()
                shape=self.node(0x2c85c40e,"7f3I")
                require(self.pos+4<=len(self.raw),"COJ link")
                tag,=struct.unpack_from("<I",self.raw,self.pos)
                require(tag in (0x48d8b3ce,0xaf29479e),"COJ reference type")
                ref=self.node(tag,"i" if tag==0x48d8b3ce else "5i")
                options=self.node(0xc3a1070d,"IfI")
                scale=self.vector()
                flags=self.take("5I")
                self.add(p,f"COJ [{i}]   ·   {show(header)}",f"XYZ   {show(a)}",f"XYZ   {show(b)}",
                         f"XYZW   {show(shape[:4])}",f"XYZ   {show(shape[4:7])}",show(shape[7:]),
                         f"0x{tag:08X}   ·   {show(ref)}",show(options),f"XYZ   {show(scale)}",show(flags))

    def rss(self):
        # Four counted arrays. Virtual Stars includes two additional words
        # on each direction and an extra vector in the last two arrays.
        def direction():
            return f"XYZ   {show(self.vector())}   ·   {show(self.take('4I' if self.game==12 else '2I'))}"

        with self.array() as a:
            for i in range(a):
                p=self.pos
                code=self.node(0x7792f91b,"4I")
                v=self.vector()
                params=self.take("3If4I6f2I")
                self.add(p,f"A[{i}]   ·   {code[-1]}",show(code),f"XYZ   {show(v)}",show(params),direction())
        with self.array() as b:
            for i in range(b):
                p=self.pos
                code=self.node(0x6ae6c9ce,"4I")
                points=[]
                with self.array(code[2]) as count:
                    for _ in range(count):
                        ident,=self.node(0x443f1601,"I")
                        points.append(f"{ident}   ·   XYZ   {show(self.vector())}")
                params=self.take("3If5I7f2I")
                self.add(p,f"B[{i}]   ·   {count}",show(code),*points,show(params),direction())
        with self.array(a) as n:
            for i in range(n):
                self.node(0x6428b850)
                with self.array() as count:
                    for k in range(count):
                        p=self.pos
                        value,=self.node(0xbb863c35,"f")
                        first=self.vector()
                        limits=self.take("3f")
                        extra=[]
                        if self.game==12:
                            v=self.vector()
                            code,=self.take("I")
                            extra.append(f"XYZ   {show(v)}   ·   {code}")
                        second=self.vector()
                        self.add(p,f"A[{i}]   ·   [{k}]",f"{value:.9g}",f"XYZ   {show(first)}",
                                 show(limits),*extra,f"XYZ   {show(second)}")
        with self.array(b) as n:
            for i in range(n):
                self.node(0x6ec67f2b)
                with self.array() as count:
                    for k in range(count):
                        p=self.pos
                        params=self.node(0x7ca12400,"4f")
                        fields=[]
                        for _ in range(2 if self.game==12 else 1):
                            v=self.vector()
                            code,=self.take("I")
                            fields.append(f"XYZ   {show(v)}   ·   {code}")
                        self.add(p,f"B[{i}]   ·   [{k}]",show(params),*fields)

    def bls(self):
        with self.array() as n:
            for i in range(n):
                p=self.pos
                ident,count=self.node(0x6e982e65,"II")
                require(count==100,"BLS object count")
                for _ in range(count):
                    self.node(0xe00e0c53)
                self.add(p,f"BLS [{i}]   ·   {ident}","15 × 100")
                for k in range(15):
                    start=self.pos
                    require(self.count()==count,"BLS channel count")
                    values=self.take("100f")
                    fields=[f"[{j:02}…{j+9:02}]   {show(values[j:j+10])}" for j in range(0,100,10)]
                    self.add(start,f"BLS [{i}.{k}]   ·   {ident}",*fields)

    def read(self):
        getattr(self,self.kind.lower())()
        require(self.seq+1==self.total and self.pos==len(self.raw),"Gx object stream end")
        return self.rows


def data_rows(raw,kind,game):
    return Reader(raw,kind,game).read()

using System;

namespace Planeptune.Characters {
    // Logical ids remain stable whether or not a NEXT model is present.
    // -1 base, 0 HDD, 1 NEXT, 2..9 extra forms. Only positive ids occupy runtime slots.
    internal sealed class FormRoutes {
        readonly int[] source,back,home;
        readonly bool hasNext;
        public FormRoutes(bool normal,bool hdd,bool next,int[] from,int[] to){
            if(from.Length<1 || from.Length>8 || from.Length!=to.Length || next && !hdd)
                throw new FormatException("forms");
            hasNext=next;
            source=new int[from.Length+2];back=new int[source.Length];home=new int[source.Length];
            Array.Copy(from,0,source,2,from.Length);Array.Copy(to,0,back,2,to.Length);
            for(int i=2;i<source.Length;i++){
                home[i]=Root(i,source);
                if(Root(i,back)!=home[i])throw new FormatException("return");
                if(home[i]==0?!hdd:!normal)throw new FormatException("model");
            }
        }
        int Root(int node,int[] links){
            for(int steps=0;node>0;steps++){
                if(node>=links.Length || node==1 && !hasNext)throw new FormatException("model");
                if(steps>=links.Length)throw new FormatException("cycle");
                node=links[node];
            }
            if(node< -1)throw new FormatException("model");
            return node;
        }
        public int Id(int slot){return slot+(hasNext?1:2);}
        public int Slot(int id){return id-(hasNext?1:2);}
        public int Home(int id){return id>0?home[id]:id;}
        public int Source(int id){return source[id];}
        public int Step(int current,bool returning,int direct,Func<int,bool> available){
            if(direct>0)
                return direct>=2 && direct<source.Length && source[direct]==current && available(direct)?direct:current;
            if(!returning){
                for(int i=hasNext?1:2;i<source.Length;i++)
                    if(source[i]==current && available(i))return i;
            }
            if(current<=0)return current;
            int dest=back[current];
            while(dest>0 && !available(dest))dest=back[dest];
            return dest;
        }
    }
}

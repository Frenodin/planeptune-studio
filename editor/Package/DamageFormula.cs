using System;
namespace Planeptune.Rules {
    public sealed class DamageFormula {
        public int outgoing=100,incoming=100,attack,defense,minimum=1,maximum=999999;
        public DamageFormula Copy(){return (DamageFormula)MemberwiseClone();}
        public bool Same(DamageFormula other){
            return other!=null && outgoing==other.outgoing && incoming==other.incoming && attack==other.attack &&
                defense==other.defense && minimum==other.minimum && maximum==other.maximum;
        }
        public bool Valid(){
            return outgoing>=0 && outgoing<=500 && incoming>=0 && incoming<=500 && attack>=0 && attack<=500 &&
                   defense>=0 && defense<=500 && minimum>=1 && minimum<=maximum && maximum<=99999999;
        }
        public static int Compute(int original,int power,int armor,DamageFormula source,DamageFormula target){
            if(original<=0 || (source==null && target==null))return original;
            long score=(long)original*(source==null?100:source.outgoing)+(long)Math.Max(0,power)*(source==null?0:source.attack);
            score=score*(target==null?100:target.incoming)-(long)Math.Max(0,armor)*(target==null?0:target.defense)*100;
            DamageFormula limits=target??source;
            return (int)Math.Max(limits.minimum,Math.Min(limits.maximum,(score+5000)/10000));
        }
    }
}

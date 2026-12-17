using System;
namespace Planeptune.Rules {
    public sealed class BattleRule {
        public int after,signal=1,hp=50,action,amount=10,seconds=1,limit=1;
        public bool Valid(int index){
            return after>=0 && after<=index && signal>=0 && signal<=2 && hp>=1 && hp<=100 &&
                action>=0 && action<=2 && amount>=1 && amount<=100 && seconds>=1 && seconds<=600 && limit>=1 && limit<=99;
        }
        public BattleRule Copy(){return (BattleRule)MemberwiseClone();}
        public bool Same(BattleRule r){
            return r!=null && after==r.after && signal==r.signal && hp==r.hp && action==r.action &&
                   amount==r.amount && seconds==r.seconds && limit==r.limit;
        }
    }
    public sealed class BattleLogic {
        readonly BattleRule[] rules;
        readonly int[] runs;
        readonly double[] ready;
        long last;
        public BattleLogic(BattleRule[] rules){
            if(rules.Length>12)throw new FormatException("Rule count");
            this.rules=rules;
            runs=new int[rules.Length];
            ready=new double[rules.Length];
            for(int i=0;i<rules.Length;i++){
                if(!rules[i].Valid(i))throw new FormatException("Rule "+(i+1));
                ready[i]=-1;
            }
        }
        public uint Sample(uint current,int max,double now,Action<int,int,long,long> trace){
            if(current==0 || max<=0)return current;
            long value=current;
            bool lost=value<last,gained=last>0 && value>last;
            for(int i=0;i<rules.Length;i++){
                var r=rules[i];
                if(runs[i]>=r.limit || (r.after>0 && runs[r.after-1]==0))continue;
                if(ready[i]<0)ready[i]=now+(r.signal==0?r.seconds:0);
                if(now<ready[i] || (r.signal==1 && !lost) || (r.signal==2 && !gained) || value*100>max*(long)r.hp)continue;
                long amount=Math.Max(1L,(max*(long)r.amount+50)/100),before=value;
                value=Math.Max(1L,Math.Min(max,r.action==0?value+amount:r.action==1?value-amount:amount));
                ready[i]=now+r.seconds;
                runs[i]++;
                if(trace!=null)trace(i+1,runs[i],before,value);
            }
            last=value;
            return (uint)value;
        }
    }
}

using System;
using System.Globalization;
using System.IO;
using System.Linq;

namespace Svs.ModManager
{
    // One instance per phase. Never combine different rendering settings or unfocused frames.
    internal sealed class GraphicsTuning
    {
        public const string Columns = "focused,width,height,hz,vsync,limit,scale,shadow,msaa,aa,easu,rcas,main_pct,slow60,slow90,slow120,slow144";
        public static readonly int[] Targets = {60,90,120,144};
        private static readonly int[] Scales = {50,59,67,77,85,100};
        private readonly long[] misses = new long[4];
        private int[] config;
        private long frames;
        private double end, warm, gpuTime, gpuWork, mainTime, mainWork;
        public double Seconds { get; private set; }
        private bool adaptive;
        public bool Modern { get; set; }
        public double Fps { get { return Seconds>0 ? frames/Seconds : 0; } }
        public double Gpu { get { return gpuTime>=Seconds*.8 && gpuTime>0 ? gpuWork/gpuTime : -1; } }
        public double Main { get { return mainTime>=Seconds*.8 && mainTime>0 ? mainWork/mainTime : -1; } }
        public int Width { get { return config[0]; } }
        public int Height { get { return config[1]; } }
        public int Hertz { get { return config[2]; } }
        public int Sync { get { return config[3]; } }
        public double Cap { get { return Sync>0 ? (double)Hertz/Sync : Math.Max(0,config[4]); } }

        public sealed class Choice
        {
            public string Reason;
            public int Target,Scale,Shadow,Msaa,AA,Fsr,Sharp;
            public bool Ready;
            public double Slow;
        }

        private static int Int(string s)
        {
            int n;
            if(!Int32.TryParse(s,NumberStyles.AllowLeadingSign,CultureInfo.InvariantCulture,out n))
                throw new InvalidDataException();
            return n;
        }
        private static double Value(string s)
        {
            double n;
            if(!Double.TryParse(s,NumberStyles.AllowDecimalPoint|NumberStyles.AllowLeadingSign,
                    CultureInfo.InvariantCulture,out n) || Double.IsNaN(n) || Double.IsInfinity(n))
                throw new InvalidDataException();
            return n;
        }
        public void Add(string[] row)
        {
            if(row.Length==29 && Int(row[28])>0)adaptive=true;
            if(adaptive)return;
            if(row[11]!="1") { end=0; return; }
            double elapsed=Value(row[0]), duration=Value(row[2]);
            int count=Int(row[3]);
            if(duration<=0 || elapsed<duration || count<1)throw new InvalidDataException();
            var current=row.Skip(12).Take(11).Select(Int).ToArray();
            if(current[0]<=0 || current[1]<=0 || current[2]<0 || current[3]<0 || current[3]>4 ||
               !Scales.Contains(current[5]) || !new[]{40,60,100,150,200}.Contains(current[6]) ||
               !new[]{1,2,4,8}.Contains(current[7]) || !new[]{1,2}.Contains(current[8]) ||
               current[9]<0 || current[9]>1 || current[10]<0 || current[10]>100 ||
               (current[9]==1 && current[5]>=100) || (current[9]==0 && current[10]!=0)){
                end=0;return;
            }
            if(config==null || !config.SequenceEqual(current)){
                config=current;
                frames=0; Seconds=end=gpuWork=gpuTime=mainTime=mainWork=0;
                Array.Clear(misses,0,misses.Length);
            }
            if(end==0 || Math.Abs(elapsed-duration-end)>.01)warm=0;
            end=elapsed;
            // Skip the first two seconds after loading, refocusing or switching mode.
            if(warm<2){warm+=duration;return;}
            double gpu=row[8]=="" ? -1 : Value(row[8]), main=Value(row[23]);
            if(gpu>100 || main>100 || main< -1)throw new InvalidDataException();
            if(gpu>=0){gpuTime+=duration;gpuWork+=gpu*duration;}
            if(main>=0){mainTime+=duration;mainWork+=main*duration;}
            int prior=0;
            for(int i=0;i<misses.Length;i++){
                int slow=Int(row[24+i]);
                if(slow<prior || slow>count)throw new InvalidDataException();
                misses[i]+=slow;prior=slow;
            }
            frames+=count;Seconds+=duration;
        }

        public Choice Pick(int target)
        {
            int index=Array.IndexOf(Targets,target);
            if(index<0)throw new ArgumentOutOfRangeException("target");
            var result=new Choice {Target=target};
            if(adaptive){result.Reason="TuneDynamic";return result;}
            if(!Modern || Seconds<10){
                result.Reason=Modern?"TuneShort":"TuneLegacy";
                return result;
            }
            result.Ready=true;
            result.Scale=config[5];result.Shadow=config[6];result.Msaa=config[7];
            result.AA=config[8];result.Fsr=config[9];result.Sharp=config[10];
            result.Slow=100.0*misses[index]/frames;
            bool meets=Fps>=target*.975 && result.Slow<=5;
            bool limited=Cap>0 && Cap<target && Fps>=Cap*.95 && Fps<=Cap*1.05;
            if(meets)result.Reason="TuneStable";
            else if(limited)result.Reason=Sync>0?"TuneSync":"TuneCap";
            else if(Gpu>=90){
                result.Reason="TuneGpu";
                // Approximate pixel cost only when the GPU is actually saturated.
                double estimate=result.Scale*Math.Sqrt(.87*Math.Min(1,Fps/target));
                int lower=Scales.Where(x=>x<result.Scale && x<=estimate+2).DefaultIfEmpty(50).Max();
                if(lower<result.Scale){
                    result.Scale=lower;result.Fsr=1;
                    if(config[9]==0)result.Sharp=35;
                    result.AA=2;
                }
                result.Msaa=1;
                if(result.Scale==50)result.Shadow=40;
                if(config[5]==50 && config[7]==1 && config[6]==40)result.Reason="TuneFloor";
            }
            else if(Main>=85 && Gpu>=0 && Gpu<85){
                result.Reason=result.Shadow<=40?"TuneFloor":"TuneCpu";
                result.Shadow=result.Shadow>60?60:40;
            }
            else if(Gpu<0)result.Reason="TuneMissing";
            else if(Fps>=target*.975)result.Reason="TuneSpikes";
            else result.Reason="TuneUnknown";
            return result;
        }
    }
}

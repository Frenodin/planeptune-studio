using System;

namespace Svs.Graphics
{
    // One instance per active camera/profile. Operates on real frame intervals only.
    internal sealed class AdaptiveQuality
    {
        private readonly double scale, shadow, floorScale, floorShadow;
        private readonly int steps, target;
        private int level, bad, good, frames, failures;
        private double elapsed, warmup=2, retryAfter, sinceRaise=100;
        public int Level { get {return level;} }
        public double Fps { get; private set; }
        public double Scale { get { return Value(scale,floorScale); } }
        public double Shadow { get { return Value(shadow,floorShadow); } }

        public AdaptiveQuality(int targetFps,double maxScale,double maxShadow,int minScale,int minShadow) {
            if(targetFps<1)throw new ArgumentOutOfRangeException("targetFps");
            target=targetFps;
            scale=maxScale;shadow=maxShadow;
            floorScale=Math.Min(scale,minScale);
            floorShadow=Math.Min(shadow,minShadow);
            // Change the resolution by at most five percentage points per step.
            steps=(int)Math.Ceiling(Math.Max((scale-floorScale)/5,(shadow-floorShadow)/20));
        }
        private double Value(double high,double low) {
            if(level==0 || high==low)return high;
            if(level==steps)return low;
            return Math.Min(high,Math.Max(low,Math.Round(high+(low-high)*level/steps)));
        }
        private void ClearWindow() {elapsed=0;frames=0;}
        public bool Sample(double seconds,bool focused) {
            if(steps==0)return false;
            if(!focused || seconds<=0 || seconds>.25){
                ClearWindow();good=bad=0;warmup=1;return false;
            }
            if(warmup>0){warmup-=seconds;return false;}
            sinceRaise+=seconds;
            retryAfter=Math.Max(0,retryAfter-seconds);
            elapsed+=seconds;frames++;
            if(elapsed<.5)return false;
            Fps=frames/elapsed;
            ClearWindow();
            bad=Fps<target*.92?bad+1:0;
            good=Fps>=target*.975?good+1:0;
            if(bad>=2 && level<steps){
                // If restoring quality caused an immediate drop, delay the next attempt.
                if(sinceRaise<3){
                    failures=Math.Min(3,failures+1);
                    retryAfter=2*(1<<failures);
                    sinceRaise=100;
                }
                level++;
            }else if(good>=3 && level>0 && retryAfter<=0){
                level--;
                if(sinceRaise>5)failures=0;
                sinceRaise=0;
            }else return false;
            bad=good=0;
            warmup=.2; // Let URP finish replacing its render targets.
            return true;
        }
    }
}

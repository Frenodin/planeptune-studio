using System;
using System.IO;

namespace Planeptune.Characters
{
    internal static class VoiceEnvelope
    {
        public static byte[] Read(byte[] wav)
        {
            if(wav.Length<44 || BitConverter.ToInt32(wav,0)!=0x46464952 || BitConverter.ToInt32(wav,8)!=0x45564157 ||
               BitConverter.ToUInt32(wav,4)!=wav.Length-8)throw new InvalidDataException("RIFF/WAVE");
            int rate=0,channels=0;
            for(int p=12;p<=wav.Length-8;){
                int kind=BitConverter.ToInt32(wav,p),size=BitConverter.ToInt32(wav,p+4);
                p+=8;
                if(size<0 || size>wav.Length-p)throw new InvalidDataException("WAV");
                if(kind==0x20746d66){
                    if(size<16 || BitConverter.ToInt16(wav,p)!=1 || BitConverter.ToInt16(wav,p+14)!=16)
                        throw new InvalidDataException("WAV PCM16");
                    rate=BitConverter.ToInt32(wav,p+4);channels=BitConverter.ToInt16(wav,p+2);
                }
                if(kind==0x61746164){
                    if(rate<8000 || rate>48000 || channels<1 || channels>2 || size==0 || size%(channels*2)!=0 || size>rate*channels*60)
                        throw new InvalidDataException("WAV PCM16 · 8–48 kHz · 1–2 ch · ≤30 s");
                    return Analyze(wav,p,size/(channels*2),rate,channels);
                }
                p+=size+(size&1);
            }
            throw new InvalidDataException("WAV data");
        }

        // Derive boundaries from the time base, including rates such as 22050 Hz.
        private static byte[] Analyze(byte[] data,int offset,int frames,int rate,int channels)
        {
            var rms=new double[(frames*50+rate-1)/rate];
            for(int i=0;i<rms.Length;i++){
                int a=i*rate/50,b=Math.Min(frames,(i+1)*rate/50);
                for(int j=a*channels;j<b*channels;j++){
                    double sample=BitConverter.ToInt16(data,offset+2*j)/32768.0;
                    rms[i]+=sample*sample;
                }
                rms[i]=Math.Sqrt(rms[i]/((b-a)*channels));
            }
            var ordered=(double[])rms.Clone();Array.Sort(ordered);
            double high=Math.Max(0.012,Math.Max(ordered[ordered.Length*95/100],ordered[ordered.Length-1]*0.22));
            double floor=Math.Max(0.004,Math.Max(high*0.05,Math.Min(high*0.18,ordered[ordered.Length/10]*1.6)));
            var levels=new byte[rms.Length];double last=0;
            for(int i=0;i<levels.Length;i++){
                double v=Math.Max(0,Math.Min(1,(rms[i]-floor)/(high-floor)));
                last=Math.Max(v,last*0.48);
                levels[i]=(byte)(last<.03?0:last<.18?1:last<.41?2:last<.72?3:4);
            }
            return levels;
        }

        public static int Overlay(byte[] levels,int previousEnd,int start,int duration,int level)
        {
            if(start<previousEnd || start<0 || start%20!=0 || duration<20 || duration%20!=0 ||
               duration>levels.Length*20-start || level<0 || level>4)throw new InvalidDataException("Lip sync");
            for(int i=start/20;i<(start+duration)/20;i++)levels[i]=(byte)level;
            return start+duration;
        }

        public static int At(byte[] levels,long ms)
        {
            return ms<0 || ms/20>=levels.Length ? 0 : levels[ms/20];
        }
    }
}

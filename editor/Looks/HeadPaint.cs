using System;

namespace Planeptune.Looks {
    // All eight stock HDD face_parts_c atlases share the same two iris islands.
    // Unity supplies bottom-up RGBA, WPF top-down BGRA. Never modify coverage.
    internal static class HeadPaint {
        static double Clamp(double x){return Math.Max(0,Math.Min(1,x));}
        static byte[] Colour(string value,bool unity){
            if(value.Length!=6)throw new FormatException("RGB");
            uint n=Convert.ToUInt32(value,16);
            var result=new[]{(byte)(n>>16),(byte)(n>>8),(byte)n};
            if(!unity)Array.Reverse(result);
            return result;
        }
        static double Glyph(string shape,double x,double y){
            x=Math.Abs(x);y=Math.Abs(y);
            switch(shape){
                case "diamond":return 18-x-y*.82;
                case "cross":return Math.Min(18-Math.Max(x,y),4-Math.Min(x,y));
                case "star":return 21-x-y-1.6*Math.Min(x,y);
                case "ring":return 3-Math.Abs(Math.Sqrt(x*x+y*y)-16);
                default:return -1;
            }
        }
        internal static void Apply(byte[] data,int w,int h,bool unity,bool hair,string tint,string symbol,string ink){
            if(w<64 || h<64 || data.Length<w*h*4)throw new ArgumentException("HDD texture");
            var rgb=Colour(ink,unity);
            var ramps=new byte[768];
            if(tint.Length>0){
                var tone=Colour(tint,unity);
                for(int l=0;l<256;l++)for(int c=0;c<3;c++)
                    ramps[l*3+c]=(byte)(l<=155?tone[c]*l/155:tone[c]+(255-tone[c])*(l-155)/100);
            }
            int red=unity?0:2;
            var original=hair?data:new byte[w*4];
            for(int y=0;y<(hair?h:h/3);y++){
                int row=(unity?h-1-y:y)*w*4;
                if(!hair)Buffer.BlockCopy(data,row,original,0,w*4);
                double dy=(y+.5)*384/h-68;
                for(int x=hair?0:w*4/9;x<w;x++){
                    int i=row+4*x;
                    double dx=(x+.5)*384/w;
                    dx-=dx<275?223:326;
                    if(!hair){
                        double r2=dx*dx+dy*dy;
                        if(dx*dx/(44*44)+dy*dy/(52*52)>1)continue;
                        if(symbol!="stock" && r2<31*31){
                            // Sample beyond the replacement disk so writes never feed back.
                            int middle=x-(int)Math.Round(dx*w/384);
                            int side=(int)Math.Ceiling(32.0*w/384);
                            double fade=Clamp((31-Math.Sqrt(r2))/6),t=.5+dx/64;
                            for(int c=0;c<3;c++){
                                double baseValue=original[4*(middle-side)+c]*(1-t)+original[4*(middle+side)+c]*t;
                                data[i+c]=(byte)(data[i+c]*(1-fade)+baseValue*fade);
                            }
                        }
                    }
                    if(tint.Length>0){
                        int l=(54*data[i+red]+183*data[i+1]+19*data[i+2-red])>>8;
                        data[i]=ramps[l*3];data[i+1]=ramps[l*3+1];data[i+2]=ramps[l*3+2];
                    }
                    if(!hair){
                        double a=Clamp(Glyph(symbol,dx,dy)+.5);
                        if(a>0)for(int c=0;c<3;c++)data[i+c]=(byte)(data[i+c]*(1-a)+rgb[c]*a);
                    }
                }
            }
        }
    }
}

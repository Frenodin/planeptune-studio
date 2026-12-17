using System;
using System.IO;
using System.Text;
using System.Threading;
using System.Threading.Tasks;
using System.Diagnostics;

namespace Svs.LuaHost {
    internal static class StandWire {
        internal const int RequestMax=192*1024,ResponseMax=512*1024;
        internal static readonly string Name="Planeptune.Svs.Lua.1."+SessionId();
        static int SessionId(){using(var p=Process.GetCurrentProcess())return p.SessionId;}
        static readonly Encoding Utf=new UTF8Encoding(false,true);
        static async Task<byte[]> Take(Stream pipe,int n,CancellationToken cancel){
            var bytes=new byte[n];
            for(int i=0;i<n;){
                int got=await pipe.ReadAsync(bytes,i,n-i,cancel).ConfigureAwait(false);
                if(got==0)throw new EndOfStreamException();
                i+=got;
            }
            return bytes;
        }
        internal static async Task<string> Read(Stream pipe,int max,CancellationToken cancel){
            int n=BitConverter.ToInt32(await Take(pipe,4,cancel).ConfigureAwait(false),0);
            if(n<=0 || n>max)throw new InvalidDataException("Lua frame size");
            return Utf.GetString(await Take(pipe,n,cancel).ConfigureAwait(false));
        }
        internal static async Task Write(Stream pipe,string text,int max,CancellationToken cancel){
            int n=Utf.GetByteCount(text);
            if(n<=0 || n>max)throw new InvalidDataException("Lua frame size");
            await pipe.WriteAsync(BitConverter.GetBytes(n),0,4,cancel).ConfigureAwait(false);
            await pipe.WriteAsync(Utf.GetBytes(text),0,n,cancel).ConfigureAwait(false);
            await pipe.FlushAsync(cancel).ConfigureAwait(false);
        }
    }
}

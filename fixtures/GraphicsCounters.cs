using System;
using System.Diagnostics;
using System.Globalization;
using System.Runtime.InteropServices;

// PDH uses English paths even on localized Windows. Match the exact PID on every
// read because the Unity graphics context can appear after the first sample.
public sealed class GraphicsCounters : IDisposable {
    [DllImport("pdh.dll", CharSet=CharSet.Unicode)] static extern uint PdhOpenQueryW(string path, IntPtr data, out IntPtr query);
    [DllImport("pdh.dll", CharSet=CharSet.Unicode)] static extern uint PdhAddEnglishCounterW(IntPtr query,string path,IntPtr data,out IntPtr counter);
    [DllImport("pdh.dll")] static extern uint PdhCollectQueryData(IntPtr query);
    [DllImport("pdh.dll")] static extern uint PdhCloseQuery(IntPtr query);
    [DllImport("pdh.dll")] static extern uint PdhGetFormattedCounterArrayW(IntPtr counter,uint format,ref uint bytes,out uint count,IntPtr buf);
    [StructLayout(LayoutKind.Sequential)] struct Item { public IntPtr Name; public uint Status; public double Value; }
    IntPtr query,engine,dedicated,shared;
    static void Check(uint code) { if(code!=0) throw new InvalidOperationException("PDH 0x"+code.ToString("X")); }
    public GraphicsCounters() {
        Check(PdhOpenQueryW(null,IntPtr.Zero,out query));
        try {
            Check(PdhAddEnglishCounterW(query,@"\GPU Engine(*)\Utilization Percentage",IntPtr.Zero,out engine));
            Check(PdhAddEnglishCounterW(query,@"\GPU Process Memory(*)\Dedicated Usage",IntPtr.Zero,out dedicated));
            Check(PdhAddEnglishCounterW(query,@"\GPU Process Memory(*)\Shared Usage",IntPtr.Zero,out shared));
            Check(PdhCollectQueryData(query));
        } catch { Dispose();throw; }
    }
    public void Dispose(){ if(query!=IntPtr.Zero) PdhCloseQuery(query);query=IntPtr.Zero; }
    static double Read(IntPtr counter,string prefix,bool gpu){
        uint bytes=0,count;
        const uint format=0x8200;
        uint code=PdhGetFormattedCounterArrayW(counter,format,ref bytes,out count,IntPtr.Zero);
        if(code!=0x800007d2) { Check(code);return double.NaN; }
        var buf=Marshal.AllocHGlobal(checked((int)bytes));
        try {
            code=PdhGetFormattedCounterArrayW(counter,format,ref bytes,out count,buf);
            if(code==0x800007d2)return double.NaN;
            Check(code);
            double result=0;
            bool found=false;
            for(int i=0;i<count;i++){
                var item=Marshal.PtrToStructure<Item>(buf+i*Marshal.SizeOf<Item>());
                if(item.Status>1)continue;
                string name=Marshal.PtrToStringUni(item.Name);
                if(!name.StartsWith(prefix,StringComparison.OrdinalIgnoreCase))continue;
                if(gpu && !name.EndsWith("engtype_3D",StringComparison.OrdinalIgnoreCase))continue;
                found=true;
                result=gpu?Math.Max(result,item.Value):result+item.Value;
            }
            return found?result:double.NaN;
        } finally { Marshal.FreeHGlobal(buf); }
    }
    // The in-game monitor needs only the two process GPU counters, not a formatted trace.
    public void ReadProcessGpu(int id,out double gpu,out double bytes) {
        Check(PdhCollectQueryData(query));
        string prefix="pid_"+id+"_";
        gpu=Read(engine,prefix,true);
        bytes=Read(dedicated,prefix,false);
    }
    public string Sample(Process process,long start) {
        Check(PdhCollectQueryData(query));
        long tick=Stopwatch.GetTimestamp()-start;
        string prefix="pid_"+process.Id+"_";
        double cpu=process.TotalProcessorTime.TotalMilliseconds;
        return string.Format(CultureInfo.InvariantCulture,"{0},{1},{2},{3},{4},{5},{6},{7},{8}",
            tick,Stopwatch.Frequency,process.Id,Environment.ProcessorCount,cpu,Read(engine,prefix,true),
            Read(dedicated,prefix,false),Read(shared,prefix,false),process.WorkingSet64);
    }
}

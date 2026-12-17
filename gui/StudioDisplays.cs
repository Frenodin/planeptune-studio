using System;
using System.Runtime.InteropServices;
using System.Windows;
using System.Windows.Interop;
using System.Windows.Threading;

namespace Svs.ModManager {
    // All placement uses physical desktop pixels. Only WPF size limits are in DIPs.
    internal sealed class StudioDisplays {
        [StructLayout(LayoutKind.Sequential)]
        private struct Bounds {
            public int left,top,right,bottom;
            public Rect Area {get{return new Rect(left,top,right-left,bottom-top);}}
        }
        [StructLayout(LayoutKind.Sequential)]
        private struct MonitorInfo {
            public int size;
            public Bounds full,work;
            public uint flags;
        }
        [DllImport("user32.dll")] static extern IntPtr MonitorFromWindow(IntPtr hwnd,uint fallback);
        [DllImport("user32.dll")] static extern bool GetMonitorInfo(IntPtr monitor,ref MonitorInfo info);
        [DllImport("user32.dll")] static extern bool GetWindowRect(IntPtr hwnd,out Bounds rect);
        [DllImport("user32.dll")] static extern bool SetWindowPos(IntPtr hwnd,IntPtr after,int x,int y,int width,int height,uint flags);

        internal static Rect Fit(Rect current,Rect work,bool center) {
            double w=Math.Min(work.Width,current.Width), h=Math.Min(work.Height,current.Height);
            double x=center?Math.Floor(work.Left+(work.Width-w)*.5):Math.Min(Math.Max(current.Left,work.Left),work.Right-w);
            double y=center?Math.Floor(work.Top+(work.Height-h)*.5):Math.Min(Math.Max(current.Top,work.Top),work.Bottom-h);
            return new Rect(x,y,w,h);
        }
        static readonly DependencyProperty Placement=DependencyProperty.RegisterAttached(
            "Placement",typeof(StudioDisplays),typeof(StudioDisplays),new PropertyMetadata(null));
        internal static void Attach(Window window){
            if(window.GetValue(Placement)!=null)return;
            var source=PresentationSource.FromVisual(window) as HwndSource;
            if(source!=null && !source.IsDisposed)window.SetValue(Placement,new StudioDisplays(window,source));
        }
        internal static void Center(Window window){
            var placement=window.GetValue(Placement) as StudioDisplays;
            if(placement!=null){placement.center=true;placement.Queue();}
        }
        readonly Window window;
        readonly HwndSource source;
        readonly double minWidth,minHeight,maxWidth,maxHeight;
        bool dragging,queued,closed,center,owner;
        StudioDisplays(Window view,HwndSource handle){
            window=view;source=handle;
            minWidth=view.MinWidth;minHeight=view.MinHeight;
            var primary=SystemParameters.WorkArea;
            maxWidth=Math.Abs(view.MaxWidth-primary.Width)<.01?Double.PositiveInfinity:view.MaxWidth;
            maxHeight=Math.Abs(view.MaxHeight-primary.Height)<.01?Double.PositiveInfinity:view.MaxHeight;
            owner=view.Owner!=null && view.WindowStartupLocation==WindowStartupLocation.CenterOwner;
            source.AddHook(Watch);
            view.Closed+=delegate{
                closed=true;
                if(!source.IsDisposed)source.RemoveHook(Watch);
                view.ClearValue(Placement);
            };
            Queue();
        }
        IntPtr Watch(IntPtr hwnd,int message,IntPtr w,IntPtr l,ref bool handled){
            switch(message){
                case 0x0231: dragging=true;break; // WM_ENTERSIZEMOVE
                case 0x0232: dragging=false;Queue();break;
                case 0x007e: // WM_DISPLAYCHANGE
                case 0x001a: // WM_SETTINGCHANGE, including taskbar/work area
                case 0x02e0: // WM_DPICHANGED, after WPF applies its suggested rect
                case 0x0047: // WM_WINDOWPOSCHANGED, including restore
                case 0x0018: // WM_SHOWWINDOW
                    Queue();break;
            }
            return IntPtr.Zero;
        }
        void Queue(){
            if(closed || queued || dragging)return;
            queued=true;
            window.Dispatcher.BeginInvoke(DispatcherPriority.Loaded,new Action(Adjust));
        }
        void Adjust(){
            queued=false;
            if(closed || dragging || source.IsDisposed || !window.IsVisible || window.WindowState==WindowState.Minimized)return;
            var hwnd=source.Handle;
            var screen=MonitorFromWindow(hwnd,2);
            if(owner && window.Owner!=null){
                var parent=MonitorFromWindow(new WindowInteropHelper(window.Owner).Handle,2);
                if(parent!=IntPtr.Zero && screen!=parent){center=true;screen=parent;}
            }
            owner=false;
            var info=new MonitorInfo{size=Marshal.SizeOf(typeof(MonitorInfo))};
            if(!GetMonitorInfo(screen,ref info))return;
            var work=info.work.Area;
            if(work.Width<=0 || work.Height<=0 || source.CompositionTarget==null)return;
            var transform=source.CompositionTarget.TransformFromDevice;
            double width=Math.Floor(work.Width*transform.M11),height=Math.Floor(work.Height*transform.M22);
            window.MinWidth=Math.Min(minWidth,width);window.MinHeight=Math.Min(minHeight,height);
            window.MaxWidth=window.SizeToContent==SizeToContent.Manual?maxWidth:Math.Min(maxWidth,width);
            window.MaxHeight=window.SizeToContent==SizeToContent.Manual?maxHeight:Math.Min(maxHeight,height);
            if(window.WindowState!=WindowState.Normal)return;
            Bounds current;
            if(!GetWindowRect(hwnd,out current))return;
            var rect=Fit(current.Area,work,center);
            center=false;
            if(current.Area!=rect)
                SetWindowPos(hwnd,IntPtr.Zero,(int)rect.Left,(int)rect.Top,(int)rect.Width,(int)rect.Height,0x14);
        }
    }
}

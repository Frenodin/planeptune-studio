using System;
using System.Diagnostics;
using System.Linq;
using System.Windows;
using System.Windows.Controls;
using System.Windows.Media;
using System.Windows.Threading;
using System.Collections.Generic;

namespace Svs.ModManager {
    internal static class StudioMonitor {
        static string L(string ru,string en){return EditorText.English?en:ru;}
        internal static void Attach(Window owner,Func<SceneGpu> current=null){
            var launch=(Button)owner.FindName("StudioMonitor");
            launch.ToolTip=L("Производительность редактора","Editor performance");
            Window active=null;
            launch.Click+=delegate{
                if(active!=null){active.Activate();return;}
                var stack=new StackPanel{Margin=new Thickness(18)};
                var dialog=active=new Window{Owner=owner,Title=L("Производительность","Performance"),
                    Content=new ScrollViewer{Content=stack,VerticalScrollBarVisibility=ScrollBarVisibility.Auto},
                    Width=466,Height=438,MinWidth=360,MinHeight=265,ShowInTaskbar=false,WindowStartupLocation=WindowStartupLocation.CenterOwner};
                dialog.SetResourceReference(Control.BackgroundProperty,"MenuPaper");
                Func<int,TextBlock> text=size=>{
                    var block=new TextBlock{FontSize=size,TextWrapping=TextWrapping.Wrap,Margin=new Thickness(0,4,0,4)};
                    block.SetResourceReference(TextBlock.ForegroundProperty,"Ink");stack.Children.Add(block);return block;
                };
                var headline=text(19);
                var chart=new System.Windows.Shapes.Polyline{Stroke=Brushes.MediumSlateBlue,StrokeThickness=2,Height=68,HorizontalAlignment=HorizontalAlignment.Left};
                stack.Children.Add(chart);
                text(12).Text=L("CPU процесса · последние 60 секунд · 0–100%","Process CPU · last 60 seconds · 0–100%");
                var detail=text(14);
                var gpu=text(14);
                var timing=text(13);
                var pause=new Button{Content=L("Пауза","Pause"),HorizontalAlignment=HorizontalAlignment.Left,Margin=new Thickness(0,8,0,0)};
                stack.Children.Add(pause);
                var samples=new Queue<double>();
                var process=Process.GetCurrentProcess();
                var clock=Stopwatch.StartNew();
                double last=process.TotalProcessorTime.TotalMilliseconds;
                var timer=new DispatcherTimer{Interval=TimeSpan.FromSeconds(1)};
                Action refresh=()=>{
                    process.Refresh();
                    double now=process.TotalProcessorTime.TotalMilliseconds;
                    double cpu=Math.Max(0,Math.Min(100,(now-last)*100/Math.Max(1,clock.Elapsed.TotalMilliseconds)/Environment.ProcessorCount));
                    clock.Restart();last=now;
                    samples.Enqueue(cpu);if(samples.Count>60)samples.Dequeue();
                    chart.Points=new PointCollection(samples.Select((value,i)=>new Point(i*Math.Max(1,dialog.ActualWidth-66)/60,66-.64*value)));
                    headline.Text=String.Format("CPU  {0:0.0}%      RAM  {1:0} MiB",cpu,process.WorkingSet64/1048576d);
                    detail.Text=L("Пик ОЗУ","Peak RAM")+"  "+process.PeakWorkingSet64/1048576+" MiB     "+L("Потоки","Threads")+"  "+process.Threads.Count+
                        "\n"+L("Кэш 3D","3D cache")+"  "+PreviewCache.Bytes/1048576+" / 192 MiB     "+L("Попадания","Hits")+"  "+PreviewCache.Hits;
                    var dev=current==null?null:current();
                    if(dev==null)gpu.Text=L("DirectX 11 · нет активной сцены в этом окне","DirectX 11 · no active scene in this window");
                    else{
                        long memory=dev.Memory;
                        gpu.Text="DX11 · "+L("видеопамять","video memory")+"  "+(memory<0?"—":memory/1048576+" MiB")+"     "+
                            L("текстуры","textures")+"  "+dev.TextureKiB/1024+" MiB\n"+
                            L("Экземпляры / вызовы / отсечено","Instances / draws / culled")+"  "+dev.Count+" / "+dev.Calls+" / "+dev.Culled;
                    }
                    timing.Text=L("Запуск менеджера","Manager startup")+"  "+(StudioTiming.Manager>0?StudioTiming.Manager+" ms":"—")+
                        "\n"+L("Каталог","Catalog")+"  "+StudioTiming.Count+"   ·   "+StudioTiming.Total+" ms\n"+
                        L("Чтение / разбор / изображения","Read / decode / images")+"  "+StudioTiming.Backend+" / "+StudioTiming.Records+" / "+StudioTiming.Images+" ms";
                };
                timer.Tick+=delegate{refresh();};
                pause.Click+=delegate{
                    if(timer.IsEnabled){timer.Stop();pause.Content=L("Продолжить","Resume");}
                    else{last=process.TotalProcessorTime.TotalMilliseconds;clock.Restart();timer.Start();pause.Content=L("Пауза","Pause");}
                };
                dialog.Closed+=delegate{timer.Stop();process.Dispose();active=null;};
                dialog.Show();refresh();timer.Start();
            };
        }
    }
}

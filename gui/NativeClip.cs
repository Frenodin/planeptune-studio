#pragma warning disable 0649
using System;
using System.IO;
using System.Diagnostics;
using System.Linq;
using System.Text;
using System.Web.Script.Serialization;
using System.Windows;
using System.Windows.Controls;
using System.Threading.Tasks;

namespace Svs.ModManager {
    internal sealed partial class ModelPreview {
        string reopenNative;
        private sealed class ClipValues{public int speed,cycle;public bool mirror,loop;public int[] times;}
        private sealed class ClipInfo{public ClipValues values,original;public string source,revision,path;public double seconds;public string[] events;}
        ClipInfo NativeCommand(object request){
            var json=new JavaScriptSerializer();
            var info=EditorRuntime.Command(python,Path.Combine(Path.GetDirectoryName(script),"native_clip.py"),StatusScreen.Argument(game),true);
            using(var p=Process.Start(info)){
                var data=p.StandardOutput.ReadToEndAsync();var errors=p.StandardError.ReadToEndAsync();
                using(var stream=p.StandardInput.BaseStream){
                    var bytes=Encoding.UTF8.GetBytes(json.Serialize(request));stream.Write(bytes,0,bytes.Length);
                }
                p.WaitForExit();
                if(p.ExitCode!=0)throw new InvalidDataException(errors.Result.Trim());
                return json.Deserialize<ClipInfo>(data.Result);
            }
        }
        void EditNative(){
            var clip=clips.SelectedItem as MotionClip;
            if(clip==null || exchangeScene==null || !MayLeaveMaterials())return;
            PauseMotion();
            var prefab=exchangeScene.animation.prefab;
            var panel=new StackPanel{Margin=new Thickness(18)};
            var dlg=new Window{Width=515,Height=Math.Min(635,SystemParameters.WorkArea.Height),Owner=window,Title="Unity · "+clip.Name,
                WindowStartupLocation=WindowStartupLocation.CenterOwner,Content=new ScrollViewer{Content=panel,VerticalScrollBarVisibility=ScrollBarVisibility.Auto}};
            Func<string,string,string> l=(ru,en)=>EditorText.English?en:ru;
            Func<string,TextBlock> label=t=>{
                var b=new TextBlock{Text=t,TextWrapping=TextWrapping.Wrap,Margin=new Thickness(0,6,0,5)};
                panel.Children.Add(b);return b;
            };
            var note=label(l("Чтение…","Loading…"));
            bool writing=false;
            dlg.Closing+=delegate(object sender,System.ComponentModel.CancelEventArgs e){e.Cancel=writing;};
            dlg.Loaded+=async delegate{
                try{
                    var data=await Task.Run(()=>NativeCommand(new{cmd="read",prefab=prefab,name=clip.Name}));
                    if(!dlg.IsVisible)return;
                    note.Text=data.source;
                    var duration=label("");
                    var speed=new Slider{Minimum=25,Maximum=400,IsSnapToTickEnabled=true,TickFrequency=1};
                    panel.Children.Add(speed);
                    var cycleText=label("");
                    var phase=new Slider{Minimum=0,Maximum=100,IsSnapToTickEnabled=true,TickFrequency=1};
                    panel.Children.Add(phase);
                    var repeat=new CheckBox{Content=l("Зациклить","Loop"),Margin=new Thickness(0,8,0,0)};
                    var mirror=new CheckBox{Content=l("Зеркальное движение","Mirror motion"),Margin=new Thickness(0,8,0,8)};
                    panel.Children.Add(repeat);panel.Children.Add(mirror);
                    Action update=()=>{
                        duration.Text=l("Скорость · ","Speed · ")+speed.Value+"%    "+data.seconds.ToString("F3")+" → "+(data.seconds*100/speed.Value).ToString("F3")+l(" с"," s");
                        cycleText.Text=l("Смещение цикла · ","Cycle offset · ")+phase.Value+"%";
                    };
                    speed.ValueChanged+=delegate{update();};phase.ValueChanged+=delegate{update();};
                    if(data.events.Length>0)label(l("Метки событий в исходном клипе, мс","Event markers in original clip, ms"));
                    var times=data.events.Select(t=>{
                        var row=new DockPanel{Margin=new Thickness(0,2,0,0)};panel.Children.Add(row);
                        var v=new TextBox{Width=90};row.Children.Add(v);row.Children.Add(new TextBlock{Text="   "+t,TextWrapping=TextWrapping.Wrap});
                        return v;
                    }).ToArray();
                    Action<ClipValues> fill=x=>{
                        speed.Value=x.speed;phase.Value=x.cycle;repeat.IsChecked=x.loop;mirror.IsChecked=x.mirror;
                        for(int i=0;i<times.Length;i++)times[i].Text=x.times[i].ToString();
                        update();
                    };
                    fill(data.values);
                    var bar=new WrapPanel{Margin=new Thickness(0,12,0,0)};panel.Children.Add(bar);
                    var save=new Button{Content=l("Сохранить и показать","Save and preview")};
                    var reset=new Button{Content=l("Исходные","Original")};
                    var export=new Button{Content=l("Экспорт сохранённых","Export saved")};
                    foreach(var b in new[]{reset,export,save}){b.Margin=new Thickness(0,0,6,4);bar.Children.Add(b);}
                    var message=label(l("Обновляется копия пакета. Файлы игры остаются без изменений.","Edits are applied to a copy of the bundle."));
                    reset.Click+=delegate{fill(data.original);};
                    RoutedEventHandler submit=async (sender,args)=>{
                        try{
                            panel.IsEnabled=false;writing=true;
                            if(sender==export){
                                var r=await Task.Run(()=>NativeCommand(new{cmd="export"}));message.Text=r.path;
                            }else{
                                var values=new ClipValues{speed=(int)speed.Value,cycle=(int)phase.Value,loop=repeat.IsChecked==true,
                                    mirror=mirror.IsChecked==true,times=times.Select(t=>Int32.Parse(t.Text)).ToArray()};
                                await Task.Run(()=>NativeCommand(new{cmd="save",name=clip.Name,prefab=prefab,revision=data.revision,values=values}));
                                writing=false;dlg.DialogResult=true;
                            }
                        }catch(Exception e){message.Text=e.GetBaseException().Message;}
                        finally{writing=false;panel.IsEnabled=true;}
                    };
                    export.Click+=submit;save.Click+=submit;
                }catch(Exception e){note.Text=e.GetBaseException().Message;}
            };
            if(dlg.ShowDialog()==true){reopenNative=clip.Name;LoadSelected();}
        }
    }
}

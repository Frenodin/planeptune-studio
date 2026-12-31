using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.IO;
using System.Linq;
using System.Windows;
using System.Windows.Automation;
using System.Windows.Controls;

namespace Svs.ModManager {
    internal sealed partial class SettingsPage {
        void OpenFixOptions(){
            bool en=EditorText.English;
            string game=paths.Game,version;
            var problem=FixRequirement.Inspect(game,en,out version);
            if(problem!=null){Error(problem);return;}
            var file=Path.Combine(game,FixConfig.PathInGame);
            if(!File.Exists(file)){
                Error((en?"Start the game once with SVS Fix, then close it. Missing file: ":
                    "Один раз запустите игру с SVS Fix и закройте её. Отсутствует файл ")+file);
                return;
            }
            try{
                var config=new FixConfig(game);
                var dialog=new Window{Owner=window,Title="SVS Fix "+version,Width=550,Height=610,
                    MaxHeight=SystemParameters.WorkArea.Height,MaxWidth=SystemParameters.WorkArea.Width,
                    WindowStartupLocation=WindowStartupLocation.CenterOwner,ShowInTaskbar=false};
                dialog.SetResourceReference(Window.BackgroundProperty,"MenuPaper");
                dialog.SetResourceReference(Window.ForegroundProperty,"Ink");
                var layout=new DockPanel{Margin=new Thickness(20,14,20,16)};
                dialog.Content=layout;
                var buttons=new StackPanel{Orientation=Orientation.Horizontal,HorizontalAlignment=HorizontalAlignment.Right};
                DockPanel.SetDock(buttons,Dock.Bottom);layout.Children.Add(buttons);
                var cancel=new Button{Content=en?"Cancel":"Отмена",MinWidth=95,IsCancel=true};
                var save=new Button{Content=en?"Save to SVS Fix":"Сохранить в SVS Fix",Margin=new Thickness(8,0,0,0)};
                save.SetResourceReference(Button.StyleProperty,"Primary");
                buttons.Children.Add(cancel);buttons.Children.Add(save);
                var panel=new StackPanel();
                layout.Children.Add(new ScrollViewer{Content=panel,VerticalScrollBarVisibility=ScrollBarVisibility.Auto});
                Action<string> heading=s=>panel.Children.Add(new TextBlock{Text=s,FontWeight=FontWeights.SemiBold,
                    FontSize=16,Margin=new Thickness(0,12,0,7)});
                var reads=new Dictionary<string,Func<string>>();
                Action<string,string,string[],string[]> option=(key,label,values,labels)=>{
                    string current=config.Get(key);
                    var box=new ComboBox{ItemsSource=labels,Width=145,IsEnabled=current!=null,
                        SelectedIndex=Array.IndexOf(values,current),Margin=new Thickness(8,0,0,0)};
                    AutomationProperties.SetName(box,label);AutomationProperties.SetAutomationId(box,key);
                    var row=new DockPanel{Margin=new Thickness(0,0,0,5)};
                    DockPanel.SetDock(box,Dock.Right);row.Children.Add(box);
                    row.Children.Add(new TextBlock{Text=label,VerticalAlignment=VerticalAlignment.Center,TextWrapping=TextWrapping.Wrap});
                    panel.Children.Add(row);
                    if(current!=null)reads[key]=()=>values[box.SelectedIndex];
                };
                Func<string,string,CheckBox> toggle=(key,label)=>{
                    string current=config.Get(key);
                    var box=new CheckBox{Content=label,IsChecked=current=="true",IsEnabled=current!=null,Margin=new Thickness(0,3,0,5)};
                    AutomationProperties.SetAutomationId(box,key);
                    panel.Children.Add(box);
                    if(current!=null)reads[key]=()=>box.IsChecked==true?"true":"false";
                    return box;
                };
                heading(en?"In-game menu · F11":"Игровое меню · F11");
                option("Menu.Language",en?"Language":"Язык",FixConfig.Languages,new[]{"Русский","English"});
                option("Menu.ScalePercent",en?"Interface scale":"Масштаб интерфейса",FixConfig.Scales,
                    FixConfig.Scales.Select(s=>s+"%").ToArray());
                heading(en?"Exploration":"Исследование локаций");
                var motion=toggle("ExplorationInterpolation.Enabled",en?"Smooth character movement":"Сглаживать движение персонажа");
                var camera=toggle("ExplorationInterpolation.InterpolateCamera",en?"Smooth the follow camera":"Сглаживать движение камеры");
                var physics=toggle("ExplorationInterpolation.SamplePhysicsSteps",en?"Sample each physics step":"Учитывать каждый шаг физики");
                heading(en?"Rendering and physics":"Графика и физика");
                toggle("HairPhysics.Enabled",en?"Adapt hair to outfits and HDD parts":"Учитывать костюм и детали HDD при движении волос");
                var reflections=toggle("Rendering.FieldReflections",en?"Floor reflections":"Отражения на полу");
                var gpu=toggle("Rendering.GpuFloorProjection",en?"Project reflections on the GPU":"Рассчитывать проекцию отражений на видеокарте");
                Action refresh=()=>{
                    camera.IsEnabled=motion.IsChecked==true && reads.ContainsKey("ExplorationInterpolation.InterpolateCamera");
                    physics.IsEnabled=motion.IsChecked==true && reads.ContainsKey("ExplorationInterpolation.SamplePhysicsSteps");
                    gpu.IsEnabled=reflections.IsChecked==true && reads.ContainsKey("Rendering.GpuFloorProjection");
                };
                motion.Click+=delegate{refresh();};reflections.Click+=delegate{refresh();};refresh();
                var note=new TextBlock{TextWrapping=TextWrapping.Wrap,Margin=new Thickness(0,12,0,10),FontSize=12};
                note.Text=(en?"Close the game before saving. Changes apply on next launch. A backup is saved next to the file.":
                    "Закройте игру перед сохранением. Изменения вступят в силу при следующем запуске. Рядом с файлом останется резервная копия.")+
                    (reads.Count==8?"":en?" Some keys are missing or unrecognized.":" Часть параметров отсутствует или не распознана.")+"\n"+file;
                panel.Children.Add(note);
                save.IsEnabled=reads.Count>0;
                save.Click+=delegate{
                    try{
                        if(Process.GetProcessesByName(Path.GetFileNameWithoutExtension(FixRequirement.GameExe)).Length!=0)
                            throw new IOException(en?"Close the game first.":"Сначала закройте игру.");
                        config.Save(reads.ToDictionary(p=>p.Key,p=>p.Value()));
                        dialog.DialogResult=true;
                    }catch(Exception ex){MessageBox.Show(dialog,ex.GetBaseException().Message,dialog.Title,MessageBoxButton.OK,MessageBoxImage.Warning);}
                };
                dialog.ShowDialog();
            }catch(Exception ex){Error(ex.GetBaseException().Message);}
        }
    }
}

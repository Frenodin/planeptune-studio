using System;
using System.Linq;
using System.Windows;
using System.Windows.Automation;
using System.Windows.Controls;

namespace Svs.ModManager {
    internal sealed partial class ModelPreview {
        private ImportClip importedClip;
        private double playRate=1;
        private static readonly double[] rates={.25,.5,.75,1,1.25,1.5,2};

        private static string MotionFailure(string message){
            bool en=EditorText.English;
            if(message.StartsWith("CL3 · axis size"))return (en?"Unexpected channel component count":"Неверное число компонентов канала")+message.Substring(15);
            if(message.StartsWith("CL3 · duplicate axis"))return (en?"Duplicate axis on track":"Повтор оси на дорожке")+message.Substring(20);
            if(message.StartsWith("CL3 · skeleton"))return (en?"Missing required tracks":"Нет обязательных дорожек")+message.Substring(14);
            if(message.StartsWith("CL3 · channel"))return (en?"Unsupported track channel":"Не поддерживается канал дорожки")+message.Substring(13);
            return message;
        }

        private void InitializeImportPlayback(){
            bool en=EditorText.English;
            var speed=UI<ComboBox>("MotionSpeed");
            speed.ItemsSource=rates.Select(x=>x.ToString("0.##")+"×").ToArray();
            speed.SelectedIndex=3;
            AutomationProperties.SetName(speed,en?"Speed":"Скорость");
            speed.SelectionChanged+=delegate{
                if(speed.SelectedIndex<0 || importedClip==null)return;
                startSeconds=seek.Value;
                if(motionClock.IsRunning)motionClock.Restart();
                playRate=rates[speed.SelectedIndex];
            };
            foreach(var key in new[]{"MotionPrev","MotionNext"}){
                int delta=key=="MotionPrev"?-1:1;
                var step=UI<Button>(key);
                string name=delta<0?(en?"Previous frame":"Предыдущий кадр"):(en?"Next frame":"Следующий кадр");
                step.ToolTip=name;
                AutomationProperties.SetName(step,name);
                step.Click+=delegate{GoToFrame(CurrentFrame()+delta);};
            }
            UI<Button>("MotionDetails").Click+=delegate{ShowTrackDetails();};
            UI<Button>("MotionEffect").Click+=delegate{
                if(importedClip!=null)GoToFrame(EffectFrame());
            };
        }

        private int CurrentFrame(){
            return importedClip==null?0:Math.Min(importedClip.frames-1,(int)Math.Floor(seek.Value/importedClip.step+1e-6));
        }
        private int EffectFrame(){
            return Math.Min(importedClip.frames-1,importedClip.frames*importedClip.fxTime/100);
        }

        private void GoToFrame(int frame){
            if(importedClip==null || clips.SelectedIndex<1)return;
            PauseMotion();poseVersion++;
            frame=Math.Max(0,Math.Min(importedClip.frames-1,frame));
            SetTime(frame*(double)importedClip.step);
            RequestPose();
        }

        private void ShowImportPlayback(ImportClip clip){
            bool en=EditorText.English;
            importedClip=clip;
            playRate=rates[UI<ComboBox>("MotionSpeed").SelectedIndex];
            int bones=Math.Max(0,clip.bones-1);
            UI<Button>("MotionDetails").Content=(en?"Tracks":"Дорожки")+" · "+(bones+clip.materialTracks);
            var fx=UI<Button>("MotionEffect");
            fx.Visibility=clip.effect==null?Visibility.Collapsed:Visibility.Visible;
            fx.Content=clip.effect+" · "+clip.fxTime+"%";
            fx.ToolTip=(en?"Jump to frame ":"К кадру ")+(EffectFrame()+1)+"\n"+clip.effectPath;
            UI<TextBlock>("MotionNoEffect").Text=clip.effect==null?(en?"No linked effect":"Нет привязанного эффекта"):"";
        }

        private void UpdateImportFrame(){
            int index=CurrentFrame();
            UI<TextBlock>("MotionFrame").Text=(EditorText.English?"Frame ":"Кадр ")+(index+1)+" / "+importedClip.frames;
            UI<Button>("MotionEffect").FontWeight=index==EffectFrame()?FontWeights.Bold:FontWeights.Normal;
        }

        private void ShowTrackDetails(){
            if(importedClip==null)return;
            bool en=EditorText.English;
            PauseMotion();
            var dialog=new Window{Owner=window,Title=en?"Motion tracks":"Дорожки движения",
                Width=650,Height=480,MaxWidth=SystemParameters.WorkArea.Width,MaxHeight=SystemParameters.WorkArea.Height,
                WindowStartupLocation=WindowStartupLocation.CenterOwner};
            var panel=new DockPanel{Margin=new Thickness(14)};
            var back=new Button{Content=en?"← Back":"← Назад",HorizontalAlignment=HorizontalAlignment.Left,IsCancel=true,Margin=new Thickness(0,0,0,12)};
            DockPanel.SetDock(back,Dock.Top);panel.Children.Add(back);
            var report=new System.Text.StringBuilder(record.Name);
            report.AppendLine().AppendLine();
            report.AppendLine((en?"Mapped tracks · ":"Дорожек на скелете · ")+Math.Max(0,importedClip.bones-1)+"    ·    "+
                (1.0/importedClip.step).ToString("0.##")+" fps    ·    "+importedClip.frames+(en?" frames":" кадров"));
            if(importedClip.materialTracks>0)
                report.AppendLine((en?"Material tracks · ":"Дорожек материалов · ")+importedClip.materialTracks);
            report.AppendLine((en?"Facial poses · ":"Позы лица · ")+(importedClip.expressions??new string[0]).Length);
            if(importedClip.missingChannels!=null && importedClip.missingChannels.Length>0)
                report.AppendLine((en?"Missing or identical · ":"Отсутствуют или совпадают · ")+
                    String.Join(", ",importedClip.missingChannels.Select(k=>en?k:k.Replace("mouth","рот").Replace("blink","веки"))));
            if(importedClip.effect!=null)report.AppendLine((en?"Effect · ":"Эффект · ")+importedClip.effect+
                "   ·   "+importedClip.fxTime+"%   ·   "+(en?"frame ":"кадр ")+(EffectFrame()+1)+"\n"+importedClip.effectPath);
            foreach(var group in (importedClip.notes??new string[0]).Select(x=>x.Split(new[]{'|'},2)).GroupBy(x=>x[0])){
                string title;
                switch(group.Key){
                    case "joint":title=en?"No matching joint":"Нет кости в исходном скелете";break;
                    case "aux":title=en?"No separate SvS track · helper joints":"Вспомогательные кости без отдельной дорожки SvS";break;
                    case "axes":title=en?"Incomplete rotation · rest pose":"Неполный поворот · исходная поза";break;
                    case "channel":title=en?"Channel skipped by the rotation sampler":"Каналы, пропущенные при переносе вращения";break;
                    default:title=en?"Source":"Источник";break;
                }
                report.AppendLine().AppendLine(title);
                report.AppendLine(String.Join(", ",group.Select(x=>x.Last())));
            }
            var body=new TextBox{Text=report.ToString(),IsReadOnly=true,TextWrapping=TextWrapping.Wrap,VerticalScrollBarVisibility=ScrollBarVisibility.Auto,Padding=new Thickness(10)};
            AutomationProperties.SetAutomationId(body,"TrackReport");
            panel.Children.Add(body);dialog.Content=panel;dialog.ShowDialog();
        }
    }
}

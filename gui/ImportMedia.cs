using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.IO;
using System.Linq;
using System.Threading;
using System.Threading.Tasks;
using System.Windows;
using System.Windows.Controls;
using System.Windows.Threading;

namespace Svs.ModManager {
    internal sealed partial class CrossGame {
        readonly SemaphoreSlim streamGate=new SemaphoreSlim(1);
        readonly DispatcherTimer streamTimer=new DispatcherTimer{Interval=TimeSpan.FromMilliseconds(125)};
        CancellationTokenSource streamRequest;
        MediaElement streamPlayer;
        bool playingStream,updatingStream,settingTracks;
        ComboBox Tracks {get{return E<ComboBox>("Track");}}
        Slider StreamSeek {get{return E<Slider>("Seek");}}
        TextBlock StreamStatus {get{return E<TextBlock>("StreamStatus");}}

        void SetupStreams(){
            B("StopMedia").Content=L("Стоп","Stop");
            B("StopMedia").Click+=delegate{StopStream();};
            B("Play").Click+=delegate{
                if(streamPlayer==null)StartStream();
                else SetPlaying(!playingStream);
            };
            var volume=E<Slider>("Volume");
            E<TextBlock>("VolumeLabel").Text=L("Громкость","Volume");
            System.Windows.Automation.AutomationProperties.SetName(volume,E<TextBlock>("VolumeLabel").Text);
            System.Windows.Automation.AutomationProperties.SetName(StreamSeek,L("Позиция","Position"));
            System.Windows.Automation.AutomationProperties.SetName(Tracks,L("Дорожка","Track"));
            volume.ValueChanged+=delegate{if(streamPlayer!=null)streamPlayer.Volume=volume.Value;};
            Tracks.SelectionChanged+=delegate{
                if(settingTracks)return;
                StopStream();
                B("MediaPath").Visibility=Visibility.Collapsed;
            };
            StreamSeek.ValueChanged+=delegate{
                if(updatingStream || streamPlayer==null || !StreamSeek.IsEnabled)return;
                streamPlayer.Position=TimeSpan.FromSeconds(StreamSeek.Value);
                UpdateClock();
            };
            streamTimer.Tick+=delegate{
                if(streamPlayer==null || StreamSeek.IsMouseCaptureWithin)return;
                updatingStream=true;
                StreamSeek.Value=streamPlayer.Position.TotalSeconds;
                updatingStream=false;
                UpdateClock();
            };
            w.Closed+=delegate{StopStream();};
        }

        static string StreamTime(double seconds){
            var t=TimeSpan.FromSeconds(seconds);
            return ((int)t.TotalMinutes).ToString("00")+":"+t.Seconds.ToString("00");
        }
        void UpdateClock(){
            E<TextBlock>("Clock").Text=StreamTime(StreamSeek.Value)+" / "+
                (StreamSeek.IsEnabled?StreamTime(StreamSeek.Maximum):"–:––");
        }
        void SelectStream(Row row){
            StopStream();
            settingTracks=true;
            Tracks.ItemsSource=null;
            Tracks.Visibility=Visibility.Collapsed;
            settingTracks=false;
            bool available=row!=null && B("Media").Visibility==Visibility.Visible;
            E<StackPanel>("StreamPanel").Visibility=available?Visibility.Visible:Visibility.Collapsed;
            if(!available)return;
            var codes=(row.Archive+"/"+row.Name).ToLowerInvariant().Split('/','\\','-','_','.');
            E<TextBlock>("Language").Text=codes.Intersect(new[]{"en","eng","english"}).Any()?L("Английский","English"):
                codes.Intersect(new[]{"jp","ja","jpn","japanese"}).Any()?L("Японский","Japanese"):
                codes.Intersect(new[]{"cn","zh","chs","cht"}).Any()?L("Китайский","Chinese"):L("Язык не указан","Language unknown");
        }

        void SetPlaying(bool play){
            playingStream=play;
            if(play){streamPlayer.Play();streamTimer.Start();}
            else{streamPlayer.Pause();streamTimer.Stop();}
            B("Play").Content=play?L("Пауза","Pause"):L("Продолжить","Resume");
        }
        void StopStream(){
            streamTimer.Stop();
            var old=streamPlayer;
            streamPlayer=null;
            if(old!=null){
                old.Close();
                E<ContentControl>("MediaHost").Content=null;
            }
            if(streamRequest!=null){streamRequest.Cancel();streamRequest=null;}
            StreamSeek.IsEnabled=false;
            StreamSeek.Value=0;
            UpdateClock();
            B("Play").Content=L("Просмотр","Preview");
            B("Play").IsEnabled=true;
            B("StopMedia").IsEnabled=false;
            StreamStatus.Text="";
            FitPreview();
        }

        void OpenStream(Imported data){
            var player=new MediaElement{LoadedBehavior=MediaState.Manual,UnloadedBehavior=MediaState.Close,
                Volume=E<Slider>("Volume").Value,ScrubbingEnabled=true,Stretch=System.Windows.Media.Stretch.Uniform};
            streamPlayer=player;
            E<ContentControl>("MediaHost").Content=player;
            player.MediaOpened+=delegate{
                if(streamPlayer!=player)return;
                // Some Windows decoders truncate MP4 duration to whole seconds.
                double length=data.seconds>0?data.seconds:
                    (player.NaturalDuration.HasTimeSpan?player.NaturalDuration.TimeSpan.TotalSeconds:0);
                if(length>0){StreamSeek.Maximum=length;StreamSeek.IsEnabled=true;}
                StreamStatus.Text="";
                B("Play").IsEnabled=true;
                FitPreview();
                UpdateClock();
            };
            player.MediaEnded+=delegate{if(streamPlayer==player)StopStream();};
            player.MediaFailed+=(s,e)=>{
                if(streamPlayer!=player)return;
                StopStream();
                StreamStatus.Text=L("Ошибка проигрывателя. ","Player failed. ")+e.ErrorException.Message;
            };
            player.Source=new Uri(data.path);
            SetPlaying(true);
        }

        static Dictionary<string,string> TrackChoices(Imported media){
            if(!media.video)return media.waves.ToDictionary(k=>k.Key,k=>"#"+k.Key+"   "+k.Value);
            var choices=new Dictionary<string,string>{{"-1",L("Оригинал · основная дорожка","Original · default audio")}};
            if(media.waves.Count==0){
                choices["-1"]=L("Оригинал · без звука","Original · no audio");
                return choices;
            }
            foreach(var pair in media.waves)choices.Add(pair.Key,L("Видео · ","Video · ")+pair.Value);
            choices.Add("-3",L("Видео без звука","Video without audio"));
            foreach(var pair in media.waves){
                int channel;
                if(Int32.TryParse(pair.Key,out channel) && channel>=0 && channel<64)
                    choices.Add((channel+65536).ToString(),L("Только звук · ","Audio only · ")+pair.Value);
            }
            return choices;
        }

        async void StartStream(){
            var row=list.SelectedItem as Row;
            if(row==null || streamRequest!=null)return;
            using(var request=new CancellationTokenSource()){
                streamRequest=request;
                var token=request.Token;
                B("Play").IsEnabled=false;
                B("StopMedia").IsEnabled=true;
                StreamStatus.Text=L("Подготовка…","Preparing…");
                try{
                    int g=title.SelectedIndex+1;
                    string[] args={SourcePath(g),cli,g.ToString(),row.Archive,row.Name,row.Index,"--preview",Tracks.SelectedValue as string??(row.Kind==Group.Video?"-2":"-1")};
                    await streamGate.WaitAsync(token);
                    try{
                        for(int pass=0;pass<2;pass++){
                            token.ThrowIfCancellationRequested();
                            var start=EditorRuntime.Command(pythonExe,Path.Combine(Path.GetDirectoryName(gmrScript),"donor_media.py"),
                                String.Join(" ",args.Select(v=>StatusScreen.Argument(v))),true);
                            start.EnvironmentVariables["SVS_NAV_CLI"]=cli;
                            using(var proc=Process.Start(start)){
                                var errors=proc.StandardError.ReadToEndAsync();
                                // The worker holds its private directory until the player releases the file.
                                using(token.Register(()=>proc.StandardInput.Close())){
                                    try{
                                        string line=await proc.StandardOutput.ReadLineAsync();
                                        token.ThrowIfCancellationRequested();
                                        if(String.IsNullOrEmpty(line))throw new InvalidDataException((await errors).Trim().Split('\n').Last());
                                        var media=new System.Web.Script.Serialization.JavaScriptSerializer{MaxJsonLength=32*1024*1024}.Deserialize<Imported>(line);
                                        if(media.waves==null){
                                            OpenStream(media);
                                            await Task.Delay(Timeout.Infinite,token).ContinueWith(t=>{});
                                            await Task.Run(()=>proc.WaitForExit());
                                            return;
                                        }
                                        if(pass!=0 || (!media.video && media.waves.Count==0))throw new InvalidDataException("Media tracks");
                                        settingTracks=true;
                                        try{
                                            Tracks.ItemsSource=TrackChoices(media);
                                            if(row.PreferredWave==null)Tracks.SelectedIndex=0;
                                            else{
                                                Tracks.SelectedValue=row.PreferredWave;
                                                if(Tracks.SelectedIndex<0)throw new InvalidDataException(L("Дорожка не найдена","Track not found"));
                                            }
                                            Tracks.Visibility=Visibility.Visible;
                                            args[7]=(string)Tracks.SelectedValue;
                                        }finally{settingTracks=false;}
                                    }finally{
                                        proc.StandardInput.Close();
                                    }
                                }
                            }
                        }
                    }finally{streamGate.Release();}
                }catch(OperationCanceledException){}
                catch(Exception ex){
                    if(!token.IsCancellationRequested){
                        StopStream();
                        StreamStatus.Text=L("Просмотр недоступен. ","Preview unavailable. ")+ex.GetBaseException().Message;
                    }
                }
            }
        }
    }
}

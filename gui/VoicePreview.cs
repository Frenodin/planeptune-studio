#pragma warning disable 0649
using System;
using System.IO;
using System.Windows;
using System.Windows.Controls;
using System.Windows.Media;
using System.Windows.Threading;
using System.Threading.Tasks;

namespace Svs.ModManager {
    internal sealed partial class GameEditor {
        private class MediaResult {
            public string path,inner,sha;
            public bool changed;
            public int total;
            public double seconds;
        }
        private sealed partial class DialogueWindow {
            private int generation;
            private MediaPlayer sound;
            private bool voiceWriting;
            private string V(string ru,string en){return EditorText.English?en:ru;}
            private TextBlock VoiceStatus {get{return UI<TextBlock>("VoiceState");}}
            private Button VoiceButton(string suffix){return UI<Button>("Voice"+suffix);}
            private void WireVoice(){
                VoiceButton("Play").Content=V("▶ Слушать","▶ Play");
                VoiceButton("Stop").Content=V("Стоп","Stop");
                VoiceButton("Original").Content=V("Оригинал","Original");
                VoiceButton("Tools").Content=V("Заменить…","Replace…");
                VoiceButton("Assign").Content=V("Назначить HCA","Assign HCA");
                VoiceButton("Reset").Content=V("Вернуть оригинал","Restore original");
                VoiceButton("Export").Content=V("Экспорт медиа .svsmod","Export media .svsmod");
                VoiceButton("Play").Click+=delegate {VoiceAction("play",false);};
                VoiceButton("Original").Click+=delegate {VoiceAction("play",true);};
                VoiceButton("Stop").Click+=delegate {Silence();VoiceStatus.Text=V("Остановлено","Stopped");};
                VoiceButton("Tools").Click+=delegate {
                    var panel=UI<StackPanel>("VoiceEdit");
                    panel.Visibility=Shown(!panel.IsVisible);
                };
                VoiceButton("Choose").Click+=delegate{
                    var pick=new Microsoft.Win32.OpenFileDialog{Filter="CRI HCA|*.hca"};
                    var imports=Path.Combine(EditorRuntime.Projects,"Imports","Media");
                    if(Directory.Exists(imports))pick.InitialDirectory=imports;
                    if(pick.ShowDialog(view)==true)UI<TextBox>("VoicePath").Text=pick.FileName;
                };
                VoiceButton("Assign").Click+=delegate{VoiceAction("import",false);};
                VoiceButton("Reset").Click+=delegate{VoiceAction("reset",false);};
                VoiceButton("Export").Click+=delegate{VoiceAction("export",false);};
                view.Closing+=delegate(object sender,System.ComponentModel.CancelEventArgs e){if(voiceWriting)e.Cancel=true;};
                view.Closed+=delegate{Silence();};
            }
            private void Silence(){
                generation++;
                if(sound!=null){sound.Close();sound=null;}
                VoiceButton("Stop").IsEnabled=false;
            }
            private void ChangeVoice(bool present){
                Silence();VoiceStatus.Text="";
                UI<WrapPanel>("VoiceBar").Visibility=Shown(present);
                UI<StackPanel>("VoiceEdit").Visibility=Visibility.Collapsed;
                UI<TextBox>("VoicePath").Clear();
            }
            private async void VoiceAction(string cmd,bool original){
                if(Selected==null || voiceWriting)return;
                Silence();int current=generation;
                var request=new{cmd=cmd,voice=Selected.Saved.Voice,original=original,english=EditorText.English,
                    path=UI<TextBox>("VoicePath").Text.Trim().Trim('"')};
                try{
                    voiceWriting=cmd!="play";
                    if(voiceWriting)view.IsEnabled=false;
                    VoiceButton("Stop").IsEnabled=!voiceWriting;
                    VoiceStatus.Text=V("Чтение архива…","Reading archive…");
                    var r=await Task.Run(()=>editor.json.Deserialize<MediaResult>(editor.Backend("media",null,input:editor.json.Serialize(request))));
                    if(current!=generation)return;
                    VoiceStatus.ToolTip=r.path;
                    if(cmd=="export"){VoiceStatus.Text=V("Экспортировано · ","Exported · ")+r.path;return;}
                    if(cmd!="play"){
                        VoiceStatus.Text=r.changed?V("Замена сохранена","Replacement saved"):V("Оригинал восстановлен","Original restored");
                        return;
                    }
                    var player=sound=new MediaPlayer();
                    string info=(r.changed&&!original?V("Замена","Replacement"):V("Оригинал","Original"))+" · "+
                        r.seconds.ToString("0.000",System.Globalization.CultureInfo.InvariantCulture)+V(" с"," s");
                    player.MediaOpened+=delegate{
                        if(current!=generation)return;
                        VoiceStatus.Text=V("Воспроизведение · ","Playing · ")+info;
                        player.Play();
                    };
                    player.MediaEnded+=delegate{
                        if(current!=generation)return;
                        Silence();VoiceStatus.Text=V("Завершено · ","Finished · ")+info;
                    };
                    player.MediaFailed+=(s,e)=>{if(current==generation){Silence();VoiceStatus.Text=e.ErrorException.Message;}};
                    player.Open(new Uri(r.path));
                }catch(Exception e){if(current==generation){Silence();VoiceStatus.Text=e.GetBaseException().Message;}}
                finally{if(voiceWriting && current==generation){view.IsEnabled=true;voiceWriting=false;}}
            }
        }
    }
}

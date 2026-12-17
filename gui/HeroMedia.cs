#pragma warning disable 0649
using System;
using System.IO;
using System.Linq;
using System.Media;
using System.Collections.Generic;
using System.Threading.Tasks;
using System.Web.Script.Serialization;
using System.Windows;
using System.Windows.Media.Imaging;
using System.Windows.Controls;

namespace Svs.ModManager {
    internal sealed partial class PlayableWizard {
        private class MediaResult {public string sha,details;}
        private Dictionary<string,string> media;
        private string mediaFolder;
        private readonly SoundPlayer player=new SoundPlayer();
        private ComboBox MediaType {get{return E<ComboBox>("MediaType");}}
        private ComboBox Form {get{return E<ComboBox>("MediaForm");}}
        private ComboBox Category {get{return E<ComboBox>("VoiceCategory");}}
        private ListBox Assigned {get{return E<ListBox>("MediaList");}}
        private string[] kinds={"normal","card","damage","dead","voice"};
        private string Slot {
            get {
                if(Form.SelectedIndex==2)return "next";
                if(MediaType.SelectedIndex==4)return "voice-"+Form.SelectedIndex+"-"+Category.SelectedItem.ToString().Split(' ')[0];
                if(MediaType.SelectedIndex==0 && Form.SelectedIndex==1)return "hdd";
                return (Form.SelectedIndex==0?"":"hdd-")+kinds[MediaType.SelectedIndex];
            }
        }
        private void SetupMedia(Listing list){
            mediaFolder=list.mediaFolder;
            E<TabItem>("HeroMedia").Header=D("Портреты и голос","Portraits and voice");
            Label("MediaTitle").Text=D("Интерфейс и озвучка","Interface and voice");
            Label("MediaHint").Text=D("Портреты и карточки · PNG, 32–4096 пикселей. Для реплики выберите событие и WAV PCM 16 бит до 30 секунд. Пустые слоты наследуют ресурсы героя.",
                "Portraits and cards · PNG, 32–4096 pixels. For a voice line choose an event and 16-bit PCM WAV up to 30 seconds. Empty slots inherit hero resources.");
            Label("MediaListTitle").Text=D("Назначения","Overrides");
            Form.ItemsSource=new[]{D("Обычная","Normal"),"HDD","NEXT"};Form.SelectedIndex=0;
            MediaType.ItemsSource=new[]{D("Портрет","Face"),D("Карточка","Card"),D("Урон","Damage"),D("Поражение","Defeat"),D("Голос","Voice")};
            MediaType.SelectedIndex=0;
            Category.ItemsSource=list.categories;Category.SelectedIndex=Array.FindIndex(list.categories,c=>c.StartsWith("302 "));
            foreach(var combo in new[]{Form,MediaType,Category})combo.SelectionChanged+=delegate{ShowMedia();};
            Btn("MediaAdd").Content=D("Назначить","Assign");
            Btn("MediaRemove").Content=D("Сбросить","Reset");
            Btn("MediaPlay").Content=D("Прослушать","Play");
            Btn("MediaLips").Content=D("Синхронизация губ…","Lip sync…");
            Btn("MediaLips").Click+=delegate{
                try{
                    player.Stop();
                    var slot=Slot;
                    LipTrack track;
                    lipTracks.TryGetValue(slot,out track);
                    var edited=EditLips(view,FileFor(slot),media[slot],track);
                    if(edited==null)return;
                    if(edited.cues.Length==0)lipTracks.Remove(slot);
                    else lipTracks[slot]=edited;
                    ShowMedia();
                    Status.Text=D("Разметка изменена. Сохраните героя.","Lip sync updated. Save the hero.");
                }catch(Exception e){Status.Text=e.Message;}
            };
            Btn("MediaChoose").Click+=delegate{
                var dialog=new Microsoft.Win32.OpenFileDialog{Filter=MediaType.SelectedIndex==4?"WAV|*.wav":"PNG|*.png"};
                var imports=Path.Combine(EditorRuntime.Projects,"Imports","Media");
                if(MediaType.SelectedIndex==4 && Directory.Exists(imports))dialog.InitialDirectory=imports;
                if(dialog.ShowDialog(view)==true)Input("MediaPath").Text=dialog.FileName;
            };
            Btn("MediaAdd").Click+=delegate{AssignMedia();};
            Btn("MediaRemove").Click+=delegate{lipTracks.Remove(Slot);media.Remove(Slot);ShowMedia();};
            Btn("MediaPlay").Click+=delegate{
                try{player.SoundLocation=FileFor(Slot);player.Load();player.Play();}
                catch(Exception e){Status.Text=e.Message;}
            };
            Assigned.SelectionChanged+=delegate{
                var item=Assigned.SelectedItem as KeyValuePair<string,string>?;
                if(item==null)return;
                string slot=item.Value.Key;
                Form.SelectedIndex=slot=="next"?2:slot.StartsWith("hdd") || slot.StartsWith("voice-1-")?1:0;
                MediaType.SelectedIndex=slot.StartsWith("voice-")?4:(slot=="hdd" || slot=="next")?0:Array.IndexOf(kinds,slot.Replace("hdd-",""));
                if(MediaType.SelectedIndex==4)Category.SelectedItem=Category.Items.Cast<string>().First(c=>c.StartsWith(slot.Substring(8)+" "));
            };
            view.Closed+=delegate{player.Stop();player.Dispose();};
        }
        private string FileFor(string key){
            var hash=media[key];
            if(hash.Length!=64 || !hash.All(Uri.IsHexDigit))throw new InvalidDataException("SHA-256");
            return Path.Combine(mediaFolder,hash+(key.StartsWith("voice-")?".wav":".png"));
        }
        private void OpenMedia(Project p){
            lipTracks=p.lipSync==null?new Dictionary<string,LipTrack>():new Dictionary<string,LipTrack>(p.lipSync);
            media=p.media==null?new Dictionary<string,string>():new Dictionary<string,string>(p.media);
            Form.SelectedIndex=0;MediaType.SelectedIndex=0;ShowMedia();
        }
        private string Caption(string key){
            if(key=="next")return D("NEXT · Портрет","NEXT · Face");
            bool voice=key.StartsWith("voice-");
            string form=Form.Items[key.StartsWith("hdd") || key.StartsWith("voice-1-")?1:0].ToString();
            if(voice)return form+" · "+Category.Items.Cast<string>().FirstOrDefault(c=>c.StartsWith(key.Substring(8)+" "));
            int i=key=="hdd"?0:Array.IndexOf(kinds,key.Replace("hdd-",""));
            return form+" · "+(i<0?key:MediaType.Items[i].ToString());
        }
        private void ShowMedia(){
            player.Stop();
            MediaType.IsEnabled=Form.SelectedIndex!=2;
            if(!MediaType.IsEnabled && MediaType.SelectedIndex!=0)MediaType.SelectedIndex=0;
            Input("MediaPath").Text="";
            Assigned.DisplayMemberPath="Value";
            Assigned.ItemsSource=media.Keys.OrderBy(x=>x).Select(x=>new KeyValuePair<string,string>(x,Caption(x))).ToArray();
            bool voice=MediaType.SelectedIndex==4,exists=media.ContainsKey(Slot);
            Category.Visibility=Btn("MediaPlay").Visibility=Btn("MediaLips").Visibility=voice?Visibility.Visible:Visibility.Collapsed;
            Btn("MediaLips").IsEnabled=Btn("MediaPlay").IsEnabled=Btn("MediaRemove").IsEnabled=exists;
            E<Image>("MediaImage").Source=null;
            Label("MediaCaption").Text=Caption(Slot)+"\n"+(exists?D("Назначено","Assigned"):D("По умолчанию","Default"));
            if(!exists)return;
            try{
                var file=FileFor(Slot);
                if(!File.Exists(file))throw new FileNotFoundException(file);
                if(!voice){
                    var image=new BitmapImage();
                    image.BeginInit();image.CacheOption=BitmapCacheOption.OnLoad;
                    image.DecodePixelWidth=480;image.UriSource=new Uri(file);image.EndInit();image.Freeze();
                    E<Image>("MediaImage").Source=image;
                }
            }catch(Exception e){Label("MediaCaption").Text=e.Message;}
        }
        private async void AssignMedia(){
            if(inProgress)return;
            try{
                var data=new{slot=Slot,path=Input("MediaPath").Text.Trim().Trim('"')};
                inProgress=true;view.IsEnabled=false;Status.Text=D("Проверка…","Checking…");
                var item=await Task.Run(()=>new JavaScriptSerializer().Deserialize<MediaResult>(run("hero-media",data)));
                if(!media.ContainsKey(data.slot) || media[data.slot]!=item.sha)lipTracks.Remove(data.slot);
                media[data.slot]=item.sha;ShowMedia();Status.Text=Caption(data.slot)+" · "+item.details;
            }catch(Exception e){Status.Text=e.GetBaseException().Message;}
            finally{view.IsEnabled=true;inProgress=false;}
        }
    }
}

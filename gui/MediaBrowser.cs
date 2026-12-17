#pragma warning disable 0649
using System;
using System.IO;
using System.Linq;
using System.Windows;
using System.Windows.Controls;
using System.Windows.Threading;
using System.Threading.Tasks;

namespace Svs.ModManager {
    internal sealed partial class GameEditor {
        private class MediaBrowser {
            public class Entry {
                public string kind,inner,title;
                public int id;
                public bool changed;
                public override string ToString(){return kind==null?"#"+id+"  "+title:(changed?"• ":"")+title;}
            }
            public class Result {
                public string path,inner;
                public bool changed;
                public int total;
                public Entry[] rows,clips;
            }
            readonly GameEditor owner;
            readonly Window w;
            readonly DispatcherTimer timer=new DispatcherTimer{Interval=TimeSpan.FromMilliseconds(200)};
            Entry[] rows;
            bool updating,playing,writing,opened;
            int request;
            string[] kinds={"music","sfx","movie"};
            string Kind {get{return kinds[KindSelect.SelectedIndex];}}
            Entry Selected {get{return Items.SelectedItem as Entry;}}
            T E<T>(string name) where T:DependencyObject{return (T)w.FindName("Media"+name);}
            Button Btn(string name){return E<Button>(name);}
            TextBlock Label(string name){return E<TextBlock>(name);}
            ComboBox KindSelect{get{return E<ComboBox>("Kind");}}
            ListBox Items{get{return E<ListBox>("Items");}}
            ListBox Clips{get{return E<ListBox>("Clips");}}
            MediaElement Player{get{return E<MediaElement>("Output");}}
            Slider Seek{get{return E<Slider>("Time");}}
            string D(string ru,string en){return EditorText.English?en:ru;}
            string Status{set{Label("Status").Text=value;}}
            public MediaBrowser(GameEditor editor){
                owner=editor;
                using(var stream=System.Reflection.Assembly.GetExecutingAssembly().GetManifestResourceStream("MediaBrowser.xaml"))
                    w=(Window)System.Windows.Markup.XamlReader.Load(stream);
                w.Owner=editor.window;EditorText.Apply(w);
                w.MaxWidth=SystemParameters.WorkArea.Width;w.MaxHeight=SystemParameters.WorkArea.Height;
                w.Title=Label("Title").Text=D("Музыка, звуки и видео","Music, sound and video");
                Btn("Back").Content=D("← Назад","← Back");
                Btn("Export").Content=D("Экспорт медиа .svsmod","Export media .svsmod");
                Btn("Export").IsEnabled=false;
                Btn("Play").Content=D("▶ Слушать","▶ Play");
                Btn("Pause").Content=D("Пауза","Pause");
                Btn("Stop").Content=D("Стоп","Stop");
                Btn("Import").Content=D("Заменить","Replace");
                Btn("Original").Content=D("Оригинал","Original");
                Btn("Restore").Content=D("Сбросить замену","Reset override");
                Label("VolumeLabel").Text=D("Звук  ","Volume  ");
                KindSelect.ItemsSource=new[]{D("Музыка","Music"),D("Звуковые эффекты","Sound effects"),D("Видео","Movies")};
                KindSelect.SelectedIndex=0;
                KindSelect.SelectionChanged+=delegate{if(E<TextBox>("Query").Text=="")Filter();else E<TextBox>("Query").Clear();};
                E<TextBox>("Query").ToolTip=D("Поиск по имени, ID или пути","Search by name, ID or path");
                E<TextBox>("Query").TextChanged+=delegate{Filter();};
                Items.SelectionChanged+=delegate{if(!updating)Select();};
                Clips.SelectionChanged+=delegate{Stop();Btn("Play").IsEnabled=Clips.SelectedItem!=null;};
                Btn("Play").Click+=delegate{Run("play",false);};
                Items.MouseDoubleClick+=delegate{if(Kind!="sfx")Run("play",false);};
                Clips.MouseDoubleClick+=delegate{Run("play",false);};
                Btn("Stop").Click+=delegate{Stop();Status=D("Остановлено","Stopped");};
                Btn("Original").Click+=delegate{Run("play",true);};
                Btn("Choose").Click+=delegate{
                    var pick=new Microsoft.Win32.OpenFileDialog{Filter=Kind=="movie"?D("Видео","Video")+"|*.usm;*.mp4;*.m4v;*.mkv;*.webm;*.mov;*.avi;*.mpg;*.mpeg;*.wmv;*.bik;*.bk2;*.ts|CRI USM|*.usm":"CRI HCA|*.hca"};
                    var imports=Path.Combine(EditorRuntime.Projects,"Imports","Media");
                    if(Directory.Exists(imports))pick.InitialDirectory=imports;
                    if(pick.ShowDialog(w)==true)E<TextBox>("File").Text=pick.FileName;
                };
                Btn("Import").Click+=delegate{Run("import",false);};
                Btn("Restore").Click+=delegate{Run("reset",false);};
                Btn("Export").Click+=delegate{Run("export",false);};
                Btn("Pause").Click+=delegate{
                    if(!opened)return;
                    if(playing)Player.Pause();else Player.Play();
                    playing=!playing;
                    Btn("Pause").Content=playing?D("Пауза","Pause"):D("Продолжить","Resume");
                };
                E<Slider>("Volume").ValueChanged+=delegate{Player.Volume=E<Slider>("Volume").Value;};
                Player.MediaOpened+=delegate{
                    if(Player.Source==null)return;
                    opened=true;playing=true;Btn("Pause").IsEnabled=true;
                    if(Player.NaturalDuration.HasTimeSpan)Seek.Maximum=Player.NaturalDuration.TimeSpan.TotalSeconds;
                    Seek.IsEnabled=Player.NaturalDuration.HasTimeSpan;
                    Status=D("Воспроизведение · ","Playing · ")+(Kind=="sfx"?Clips.SelectedItem:Selected);
                    timer.Start();
                };
                Player.MediaFailed+=(s,e)=>{Stop();Status=e.ErrorException.Message;};
                Player.MediaEnded+=delegate{Stop();Status=D("Завершено","Finished");};
                timer.Tick+=delegate{
                    if(!opened)return;
                    if(!Seek.IsMouseCaptureWithin){
                        updating=true;Seek.Value=Player.Position.TotalSeconds;updating=false;
                    }
                    Label("Clock").Text=Player.Position.ToString(@"mm\:ss")+" / "+TimeSpan.FromSeconds(Seek.Maximum).ToString(@"mm\:ss");
                };
                Seek.ValueChanged+=delegate{if(opened&&!updating)Player.Position=TimeSpan.FromSeconds(Seek.Value);};
                w.Closed+=delegate{Stop();};
                w.Closing+=delegate(object sender,System.ComponentModel.CancelEventArgs e){if(writing)e.Cancel=true;};
                w.Loaded+=delegate{Run("catalog",false);};
            }
            void Stop(){
                request++;timer.Stop();playing=opened=false;
                Player.Close();Player.Source=null;Seek.Value=0;Seek.IsEnabled=false;Label("Clock").Text="00:00";
                Btn("Pause").IsEnabled=false;Btn("Pause").Content=D("Пауза","Pause");
            }
            void Filter(){
                if(rows==null)return;
                string q=E<TextBox>("Query").Text.Trim().TrimStart('#');
                updating=true;
                var list=rows.Where(r=>r.kind==Kind && (r.title+" "+r.inner).IndexOf(q,StringComparison.CurrentCultureIgnoreCase)>=0).ToArray();
                Items.ItemsSource=list;Items.SelectedIndex=list.Length==0?-1:0;
                Label("Count").Text=D("Найдено · ","Found · ")+list.Length;
                updating=false;Select();
            }
            void Select(){
                Stop();var item=Selected;
                E<TextBox>("File").Clear();
                Clips.ItemsSource=null;
                Clips.Visibility=Shown(Kind=="sfx");
                E<StackPanel>("Replace").Visibility=Shown(Kind!="sfx" && item!=null);
                Label("Cover").Text=Kind=="music" && item!=null?item.title:"";
                Label("Hint").Text=Kind=="movie"?D("MP4, MKV и другие видео → USM · 30 кадр/с, стерео, до 10 минут и 1 ГБ. Совместимый USM сохраняется без конвертации.",
                    "MP4, MKV and other video → USM · 30 fps, stereo, up to 10 minutes and 1 GB. Compatible USM is copied directly."):D("Файл замены · CRI HCA","Replacement file · CRI HCA");
                Label("Name").Text=item==null?"":item.title;Label("Source").Text=item==null?"":item.inner;
                Btn("Play").Content=Kind=="movie"?D("▶ Смотреть","▶ Watch"):D("▶ Слушать","▶ Play");
                Btn("Play").IsEnabled=item!=null && Kind!="sfx";
                Btn("Original").IsEnabled=Btn("Restore").IsEnabled=item!=null && item.changed;
                Status=item==null?D("Нет записей","No results"):item.changed?D("Назначена замена","Override active"):D("Исходный ресурс","Original asset");
                if(item!=null && Kind=="sfx")Run("bank",false);
            }
            async void Run(string cmd,bool original){
                if(writing)return;
                var item=Selected;var clip=Clips.SelectedItem as Entry;
                if(cmd!="catalog" && cmd!="export" && (item==null || (cmd=="play" && Kind=="sfx" && clip==null)))return;
                Stop();int token=request;
                writing=cmd=="import" || cmd=="reset" || cmd=="export";
                if(writing)w.IsEnabled=false;
                try{
                    var args=new{cmd=cmd,inner=item==null?null:item.inner,clip=clip==null?-1:clip.id,original=original,
                        path=E<TextBox>("File").Text.Trim().Trim('"')};
                    Status=Kind=="movie" && cmd=="import"?D("Проверка и преобразование видео…","Checking and converting video…"):Kind=="movie" && cmd=="play"?D("Подготовка видео…","Preparing video…"):D("Чтение ресурсов…","Loading assets…");
                    var r=await Task.Run(()=>owner.json.Deserialize<Result>(owner.Backend("media",null,input:owner.json.Serialize(args))));
                    if(token!=request)return;
                    if(cmd=="play"){Player.Source=new Uri(r.path);Player.Play();return;}
                    if(cmd=="bank"){
                        Clips.ItemsSource=r.clips;Clips.SelectedIndex=0;
                        Status=D("Дорожек · ","Tracks · ")+r.clips.Length;return;
                    }
                    Btn("Export").IsEnabled=r.total>0;
                    if(cmd=="catalog"){rows=r.rows;Filter();return;}
                    E<TextBox>("Result").Text=r.path;
                    if(cmd=="export"){Status=D("Экспортировано · ","Exported · ")+r.total;return;}
                    item.changed=r.changed;Items.Items.Refresh();Select();
                }catch(Exception e){if(token==request)Status=e.GetBaseException().Message;}
                finally{if(writing && (cmd=="import"||cmd=="reset"||cmd=="export")){w.IsEnabled=true;writing=false;}}
            }
            public void Show(){w.ShowDialog();}
        }
    }
}

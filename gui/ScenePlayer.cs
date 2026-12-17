using System;
using System.IO;
using System.Collections.Generic;
using System.Linq;
using System.Globalization;
using System.Threading;
using System.Threading.Tasks;
using System.Windows;
using System.Windows.Input;
using System.Windows.Media;
using System.Windows.Media.Animation;
using System.Windows.Controls;

namespace Svs.ModManager {
    internal sealed partial class GameEditor {
        private ImageSource SceneBackdrop(int id,CancellationToken token) {
            var page=json.Deserialize<RecordWindow.Page>(Backend("records",null,token:token,input:json.Serialize(new{cmd="backdrop",id=id})));
            using(var stream=new MemoryStream(Convert.FromBase64String(page.picture)))return Picture(stream);
        }
        private SceneCoverage PlayStory(Window w,int id,WorldSimulation state,Func<QuestSceneData> load){
            var player=new ScenePlayer{python=python,game=game,modelScript=Path.Combine(Path.GetDirectoryName(script),"model_preview.py"),
                animationExe=Path.Combine(AppDomain.CurrentDomain.BaseDirectory,"AnimationPlayer","StudioAnimation.exe")};
            player.readEffect=n=>json.Deserialize<ScenePlayer.Layer[]>(Backend("records",null,input:json.Serialize(new{cmd="story-fx",id=n})));
            player.backdrop=n=>SceneBackdrop(n,CancellationToken.None);
            player.sound=(cue,bgm)=>json.Deserialize<MediaResult>(Backend("media",null,input:json.Serialize(new{
                cmd="play",voice=cue,english=EditorText.English,inner=bgm?"Assets/Project/AppData/Game/Sound/Bgm/"+cue+".hca":null
            }))).path;
            player.show(w,id,state,load,catalog.records);
            player.trace.Close();
            return player.trace;
        }
    }

    internal sealed partial class ScenePlayer {
        public Func<int,ImageSource> backdrop;
        public Func<string,bool,string> sound;
        static string L(string ru,string en){return EditorText.English?en:ru;}
        readonly MediaPlayer voice=new MediaPlayer(),music=new MediaPlayer();
        readonly CancellationTokenSource stop=new CancellationTokenSource();
        readonly TextBlock status=new TextBlock{Foreground=Brushes.LightBlue,TextTrimming=TextTrimming.CharacterEllipsis};
        readonly CheckBox audio=new CheckBox{Foreground=Brushes.White,IsChecked=true,Content=L("Звук","Audio"),VerticalAlignment=VerticalAlignment.Center};
        readonly Button next=new Button{Name="NextLine",MinWidth=110,Padding=new Thickness(10,4,10,4),Content=L("Далее  ›","Next  ›")};
        readonly StackPanel options=new StackPanel();
        readonly HashSet<string> skipped=new HashSet<string>();
        int voiceIndex,musicIndex;
        TaskCompletionSource<int> wait;
        void Note(string s){status.Text=s;status.ToolTip=s;}
        async void Play(string cue,bool bgm){
            int index=bgm?++musicIndex:++voiceIndex;
            var channel=bgm?music:voice;
            channel.Close();
            if(audio.IsChecked!=true || sound==null || String.IsNullOrEmpty(cue))return;
            try{
                var file=await Task.Run(()=>sound(cue,bgm),stop.Token);
                if(stop.IsCancellationRequested || index!=(bgm?musicIndex:voiceIndex))return;
                channel.Open(new Uri(file));channel.Volume=bgm?.24:.85;channel.Play();
            }catch(Exception e){if(!stop.IsCancellationRequested && index==(bgm?musicIndex:voiceIndex))Note(e.GetBaseException().Message);}
        }
        void Continue(int choice){
            var t=wait;if(t==null)return;
            wait=null;next.IsEnabled=false;options.Children.Clear();t.TrySetResult(choice);
        }
        Task<int> Pause(Dictionary<int,string> answers=null){
            next.IsEnabled=answers==null;
            wait=new TaskCompletionSource<int>();
            if(answers!=null)foreach(var pair in answers){
                int jump=pair.Key;
                var b=new Button{Content=new TextBlock{Text=pair.Value,TextWrapping=TextWrapping.Wrap},Margin=new Thickness(3)};
                b.Click+=delegate{Continue(jump);};options.Children.Add(b);
            }
            return wait.Task;
        }
        static double Num(string s){
            double value;
            if(!double.TryParse(s,NumberStyles.Float,CultureInfo.InvariantCulture,out value) || double.IsInfinity(value) || double.IsNaN(value))throw new InvalidDataException(s);
            return value;
        }
        public void show(Window w,int id,WorldSimulation state,Func<QuestSceneData> load,CatalogRecord[] records){
            var win=new Window{Owner=w,Width=Math.Min(930,SystemParameters.WorkArea.Width),Height=Math.Min(590,SystemParameters.WorkArea.Height),
                Title=L("Сцена #","Scene #")+id,WindowStartupLocation=WindowStartupLocation.CenterOwner,Background=Brushes.MidnightBlue};
            var layout=new Grid{ClipToBounds=true};
            var image=new Image{Stretch=Stretch.UniformToFill,RenderTransformOrigin=new Point(.5,.5)};
            var transforms=new TransformGroup();var scale=new ScaleTransform();var shift=new TranslateTransform();
            transforms.Children.Add(scale);transforms.Children.Add(shift);var bgMotion=new TranslateTransform();transforms.Children.Add(bgMotion);image.RenderTransform=transforms;
            Grid.SetZIndex(image,-2);layout.Children.Add(image);
            var box=new DockPanel{Margin=new Thickness(18)};
            layout.Children.Add(new Border{Background=new SolidColorBrush(Color.FromArgb(229,24,28,69)),Child=box,VerticalAlignment=VerticalAlignment.Bottom,MaxHeight=win.Height*.72});
            var controls=new StackPanel{Orientation=Orientation.Horizontal};
            var exit=new Button{Content=L("← Назад","← Back"),Margin=new Thickness(15,0,10,0)};
            System.Windows.Automation.AutomationProperties.SetAutomationId(win,"StoryPreview");
            System.Windows.Automation.AutomationProperties.SetAutomationId(exit,"PreviewBack");
            controls.Children.Add(audio);controls.Children.Add(exit);controls.Children.Add(next);
            var toolbar=new DockPanel{Margin=new Thickness(0,8,0,0)};
            DockPanel.SetDock(controls,Dock.Right);toolbar.Children.Add(controls);toolbar.Children.Add(status);
            DockPanel.SetDock(toolbar,Dock.Bottom);box.Children.Add(toolbar);
            var portrait=new Image{Width=106,Height=118,Visibility=Visibility.Collapsed,Margin=new Thickness(0,0,18,0)};
            box.Children.Add(portrait);
            var lines=new StackPanel();
            var actor=new TextBlock{Name="Actor",Foreground=Brushes.Aquamarine,FontSize=17,FontWeight=FontWeights.SemiBold};
            var text=new TextBlock{Name="Speech",Foreground=Brushes.White,FontSize=21,TextWrapping=TextWrapping.Wrap};
            lines.Children.Add(actor);lines.Children.Add(text);lines.Children.Add(options);
            box.Children.Add(new ScrollViewer{Content=lines,VerticalScrollBarVisibility=ScrollBarVisibility.Auto});
            SetupStage(layout);controls.Children.Add(useStage);SetupCamera(layout);
            win.Content=layout;
            next.IsEnabled=false;
            next.Click+=delegate{Continue(0);};
            exit.Click+=delegate{win.Close();};
            win.PreviewKeyDown+=delegate(object sender,KeyEventArgs e){
                if(e.Key==Key.Escape){win.Close();e.Handled=true;}
                if((e.Key==Key.Space || e.Key==Key.Enter) && next.IsEnabled){e.Handled=true;if(!e.IsRepeat)Continue(0);}
            };
            audio.Unchecked+=delegate{Play(null,true);Play(null,false);};
            music.MediaEnded+=delegate{if(!stop.IsCancellationRequested){music.Position=TimeSpan.Zero;music.Play();}};
            foreach(var channel in new[]{voice,music})channel.MediaFailed+=delegate(object s,ExceptionEventArgs e){Note(e.ErrorException.Message);};
            win.Closed+=delegate{frames.Stop();stop.Cancel();Dismiss(-1);ClearFx(-1);voice.Close();music.Close();if(wait!=null)wait.TrySetCanceled();};
            win.Loaded+=async delegate{
                try{
                    Note(L("Чтение сцены…","Loading scene…"));
                    var data=await Task.Run(load,stop.Token);
                    if(data.id!=id)throw new InvalidDataException("#"+data.id);
                    var rows=data.script.Replace("\r\n","\n").Replace('\r','\n').Split('\n').Select(x=>x.Split(data.delimiter[0])).ToArray();
                    stop.Token.ThrowIfCancellationRequested();
                    trace.Start(rows,data.delimiter[0]);
                    var labels=new Dictionary<int,int>();
                    for(int i=0;i<rows.Length;i++)if(rows[i][0]=="eROUTE_LABEL")labels.Add(Int32.Parse(rows[i][1]),i);
                    var words=data.lines.ToDictionary(l=>l.ScriptLine);
                    var variables=state==null?new StoryVariables():state.story;
                    var executed=new List<string>();
                    var answers=new Dictionary<int,string>();
                    int steps=0,num=0;
                    var token=stop.Token;
                    for(int i=0;i<rows.Length;i++){
                        token.ThrowIfCancellationRequested();
                        trace.Visit(i);
                        if(++steps>Math.Max(4096,rows.Length*12))throw new InvalidDataException(L("Цикл переходов","Route loop"));
                        var r=rows[i];string op=r[0];QuestDialogueLine line;
                        if(words.TryGetValue(i+1,out line)){
                            actor.Text=line.Speaker;text.Text=line.Text;
                            var hero=records.FirstOrDefault(x=>x.kind=="hero" && x.Name==line.Speaker);
                            portrait.Source=hero==null?null:hero.Image;
                            portrait.Visibility=portrait.Source==null?Visibility.Collapsed:Visibility.Visible;
                            Note("#"+id+"   ·   "+(++num)+"   /   "+words.Count+"    ·    "+line.ScriptLine);
                            int modelId;
                            var speaking=r.Length>1 && Int32.TryParse(r[1],out modelId)?records.FirstOrDefault(x=>x.kind=="hero" && x.model==modelId):null;
                            Play(variables.Silent(speaking!=null?speaking.id:hero!=null?hero.id:-1)?null:line.Voice,false);
                            trace.Done();await Pause();Play(null,false);
                            continue;
                        }
                        if(op=="eEND")break;
                        var change=variables.Apply(r);
                        if(change!=null){
                            executed.Add(change);
                            if(state!=null)state.log.Add(change);
                            trace.Done();
                            continue;
                        }
                        switch(op){
                            case "eCHARA_CREATE":case "eCHARA_DELETE":case "eCHARA_SET_IN_POS":case "eCHARA_SET_POS":
                            case "eCHARA_SET_SCALE":case "eCHARA_SET_ALPHA":case "eCHARA_ADD_POS":
                            case "eCHARA_SET_ORDER":case "eCHARA_SET_OFFSET":case "eCHARA_SET_POSE":await ActorCommand(r,records);break;
                            case "eSHAKE_ALL":case "eSHAKE_ALL_Y":case "eSHAKE_CHARA_X":case "eSHAKE_CHARA_Y":case "eSHAKE_CHARA":
                            case "eSHAKE_BG":case "eSHAKE_STOP":Shake(r,image,bgMotion);break;
                            case "eEFFECT_CREATE":case "eEFFECT_PLAY":case "eEFFECT_DELETE":case "eEFFECT_SET_POS":case "eEFFECT_END":await Effect(r);break;
                            case "eBG_CHANGE":case "eBG_CREATE":{
                                int bg=Int32.Parse(r[3]);
                                try{image.Source=await Task.Run(()=>backdrop(bg),token);}
                                catch(Exception e){image.Source=null;Unsupported(op+" #"+bg);Note(e.GetBaseException().Message);}
                                break;
                            }
                            case "eBG_DELETE":image.Source=null;break;
                            case "eBG_SET_SCALE":case "eBG_SET_POS":{
                                bool zoom=op=="eBG_SET_SCALE";
                                var dt=TimeSpan.FromSeconds(Math.Min(30,Math.Max(0,Num(r[zoom?4:5]))));
                                double a=Num(r[2]),b=Num(r[3]);
                                if(zoom){
                                    CameraMove(null,null,a,dt);
                                    scale.BeginAnimation(ScaleTransform.ScaleXProperty,new DoubleAnimation(a,dt));
                                    scale.BeginAnimation(ScaleTransform.ScaleYProperty,new DoubleAnimation(b,dt));
                                }else{
                                    CameraMove(a,b,null,dt);
                                    shift.BeginAnimation(TranslateTransform.XProperty,new DoubleAnimation(a*layout.ActualWidth/1920,dt));
                                    shift.BeginAnimation(TranslateTransform.YProperty,new DoubleAnimation(-b*layout.ActualHeight/1080,dt));
                                }
                                await Task.Delay(dt,token);break;
                            }
                            case "eWAIT_TIME":await Task.Delay(TimeSpan.FromSeconds(Math.Max(0,Math.Min(60,Num(r[1])))),token);break;
                            case "eFADE_START":case "eFADE_END":{
                                var duration=TimeSpan.FromSeconds(Math.Min(10,Math.Max(0,Num(r[1]))));
                                stage.BeginAnimation(UIElement.OpacityProperty,new DoubleAnimation(op=="eFADE_START"?0:1,duration));
                                image.BeginAnimation(UIElement.OpacityProperty,new DoubleAnimation(op=="eFADE_START"?0:1,duration));
                                await Task.Delay(duration,token);break;
                            }
                            case "eSOUND_BGM_PLAY":
                                if(audio.IsChecked!=true || sound==null)trace.Omit(L("Звук выключен","Audio disabled"));
                                Play(Int32.Parse(r[1]).ToString("000"),true);break;
                            case "eSOUND_BGM_STOP":Play(null,true);break;
                            case "eTALK_CLOSE":actor.Text=text.Text="";portrait.Visibility=Visibility.Collapsed;break;
                            case "eUI_SELECT_SETUP":answers.Clear();break;
                            case "eUI_SELECT_SET_ANSWER":{
                                string answer=EditorText.English && r.Length>3 && r[3]!=""?r[3]:r[2];
                                answers.Add(Int32.Parse(r[1]),answer.Replace("\\n","\n"));break;
                            }
                            case "eUI_SELECT_OPEN":
                                if(answers.Count==0)throw new InvalidDataException(op);
                                i=labels[await Pause(answers)];break;
                            case "eROUTE_JUMP":i=labels[Int32.Parse(r[1])];break;
                            case "DATABASE_ITEM_ADD":{
                                int key=Int32.Parse(r[1]),n=Int32.Parse(r[2]);
                                if(state!=null)state.Award(key,n);
                                actor.Text=L("Награда","Reward");text.Text="#"+key+" × "+n;trace.Done();await Pause();break;
                            }
                            case "":case "command":case "eSTART":case "eROUTE_LABEL":break;
                            case "eWAIT_WORK":case "eRUN":case "eFADE_SETUP":
                                trace.Omit(L("Служебная команда движка без отдельного действия в просмотре.","Engine command with no separate preview action."));break;
                            default:
                                Unsupported(op);
                                if(state!=null)state.Unsupported("#"+id+" · "+op);
                                break;
                        }
                        trace.Done();
                    }
                    trace.Finished=true;
                    var result=L("Сцена завершена","Scene complete")+" #"+id;
                    if(state!=null)state.log.Add(result);
                    if(state!=null)foreach(var op in skipped)state.Unsupported("#"+id+" · "+op);
                    actor.Text=result;portrait.Visibility=Visibility.Collapsed;
                    text.Text=skipped.Count==0?"":L("Без визуализации · ","Unrendered · ")+String.Join(", ",skipped.OrderBy(v=>v));
                    if(executed.Count>0)text.Text+="\n"+L("Изменения в симуляции","Simulated changes")+"\n"+String.Join("\n",executed);
                    Note(trace.Summary());next.Content=L("Закрыть","Close");await Pause();win.Close();
                }catch(OperationCanceledException){}
                catch(Exception e){trace.Fail(e.GetBaseException().Message);Note(e.GetBaseException().Message);if(state!=null)state.log.Add(status.Text);}
            };
            win.ShowDialog();
        }
    }
}

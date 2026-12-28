using System;
using System.Diagnostics;
using System.Linq;
using System.Reflection;
using System.Text;
using System.Text.RegularExpressions;
using System.Threading;
using System.Threading.Tasks;
using System.Windows;
using System.Windows.Automation;
using System.Windows.Controls;
using System.Windows.Markup;
using System.Windows.Media;
using System.Windows.Shapes;
using System.Windows.Threading;

namespace Svs.ModManager {
    internal sealed partial class CrossGame {
        sealed partial class Row {
            public bool HasCurves {get;set;}
        }

        static bool LipTracks(int game,string path){
            // Virtual Stars also has unrelated loose subtitle TXT files.
            if(game==12)return path.EndsWith("-78f0f4ac.txt",StringComparison.Ordinal) &&
                Regex.IsMatch(path,@"^[0-9]{3}/[0-9a-f]{8}-78f0f4ac\.txt$");
            return (game>=1 && game<=5 || game>=15 && game<=17 || game==21) &&
                path.EndsWith(".lip",StringComparison.Ordinal);
        }

        bool CanReadCurves(Row row){
            int game=title.SelectedIndex+1;
            if(row==null || sourceRows!=null)return false;
            string path=KeyPath(row);
            if(IsSpriteAnimation(row,game))return true;
            if(LipTracks(game,path))return true;
            if((game<=3 || game==5 || game==11 || game==16 || game==17) && path.EndsWith(".amb") ||
               (game==4 || game==11 || game==14) && path.EndsWith(".env") ||
               game==21 && path.EndsWith(".envelope"))return true;
            if(game>=8 && game<=10 || game==14 || game==VitaIndex+1)return row.HasCurves;
            if(game==11)return KeyPath(row).EndsWith(".anm") && row.Bytes!="96";
            if(game==21 && row.HasCurves && path.EndsWith(".key"))return true;
            if(game==12 && path.EndsWith(".bsp"))return true;
            if(game==12 || game==21)return path.EndsWith(".mpk") || path.EndsWith(".msqp") || path.EndsWith(".mtsq");
            if(game==13)return row.UeKind=="AnimSequence" || row.UeKind=="AnimMontage" || row.UeKind=="Skeleton";
            if(UnityGame(game) || game==20)return KeyPath(row).EndsWith(".anim");
            return (game<=5 || game>=15 && game<=17) &&
                Regex.IsMatch(path,@"^(?:(?:dl[0-9]{2}\.cpk/)?model/(?:chara|weapon|dungeon/map/object)/\d+/motion/(?:\d{3,4}(?:_\d+)?|base|battle)\.(?:cl3|ism2)|model/map/\d+/object/\d+/motion\.ism2)$");
        }

        sealed class ClipData {
            public string[] members {get;set;}
            public string member {get;set;}
            public string coordinates {get;set;}
            public string skeleton {get;set;}
            public string model {get;set;}
            public bool reference {get;set;}
            public int firstFrame {get;set;}
            public int sourceFrames {get;set;}
            public double start {get;set;}
            public int tracks {get;set;}
            public double step {get;set;}
            public double seconds {get;set;}
            public string[] lipFrames {get;set;}
            public string lipInfo {get;set;}
            public int[] sampleIndices {get;set;}
            public bool normalizedTime {get;set;}
            public int frames {get;set;}
            public CurveRow[] channels {get;set;}
        }

        sealed class CurveRow {
            public int track {get;set;}
            public string name {get;set;}
            public int axis {get;set;}
            public int offset {get;set;}
            public int components {get;set;}
            public int keyStride {get;set;}
            public string richKeys {get;set;}
            public int richStride {get;set;}
            public string storage {get;set;}
            public bool discrete {get;set;}
            public double variation {get;set;}
            public string values {get;set;}
            public string keys {get;set;}
            public string Title {
                get {
                    string label=axis==1?L("Смещение","Position"):
                        axis>=2 && axis<=4?L("Поворот ","Rotation ")+"XYZ"[axis-2]:
                        axis==5?L("Масштаб","Scale"):
                        axis==6?L("Кватернион","Quaternion"):
                        axis==7?L("Сферический поворот · ×π","Spherical rotation · ×π"):
                        axis==13?L("Вес морфа","Morph weight"):
                        axis==12?L("Значение","Value"):L("Управление","Control")+" 0x"+offset.ToString("X");
                    return (track+1)+"   "+name+"  ·  "+label;
                }
            }
            public static float[] Read(string s){
                var raw=Convert.FromBase64String(s);
                var result=new float[raw.Length/4];
                Buffer.BlockCopy(raw,0,result,0,raw.Length);
                return result;
            }
        }

        void ShowCurves(){
            var row=list.SelectedItem as Row;
            if(!CanReadCurves(row))return;
            timer.Stop();
            int game=title.SelectedIndex+1;
            using(var player=new CurveInspector(this,row,game))player.Show();
        }

        sealed class CurveInspector : IDisposable {
            readonly CrossGame owner;
            readonly Window dialog;
            readonly Row source;
            readonly int game;
            readonly CancellationTokenSource cancel=new CancellationTokenSource();
            readonly DispatcherTimer timer=new DispatcherTimer{Interval=TimeSpan.FromMilliseconds(15)};
            readonly Stopwatch clock=new Stopwatch();
            readonly ComboBox members;
            readonly ListBox channels;
            readonly Slider frame;
            readonly Canvas plot;
            readonly Line marker=new Line{Stroke=Brushes.White,StrokeThickness=1.5};
            readonly Brush[] palette={Brushes.DeepSkyBlue,Brushes.MediumSeaGreen,Brushes.DarkOrange,Brushes.MediumOrchid};
            ClipData data;
            CurveRow selected;
            float[] values;
            int startFrame;
            bool updating;

            T Find<T>(string name){return (T)dialog.FindName(name);}
            TextBlock Text(string name){return Find<TextBlock>(name);}

            public CurveInspector(CrossGame parent,Row row,int number,Window host=null,string initialMember=null){
                owner=parent;source=row;game=number;
                using(var stream=Assembly.GetExecutingAssembly().GetManifestResourceStream("ImportCurves.xaml"))
                    dialog=(Window)XamlReader.Load(stream);
                dialog.Owner=host??parent.w;
                dialog.MaxWidth=SystemParameters.WorkArea.Width;
                dialog.MaxHeight=SystemParameters.WorkArea.Height;
                dialog.Title=Text("Heading").Text=L("Дорожки движения","Motion tracks")+" · "+row.Name;
                Find<Button>("Back").Content=L("← Назад","← Back");
                Find<Button>("ShowOnModel").Content=L("На модели","On model");
                Find<Button>("ShowOnModel").Click+=delegate{
                    if(data==null)return;
                    Stop();
                    if(IsSpriteAnimation(source,game)){
                        owner.ShowSprite(source,dialog,(int)frame.Value);
                        return;
                    }
                    if(String.IsNullOrEmpty(data.model)){
                        var chosen=owner.ModelForMotion(game);
                        if(chosen==null)return;
                        owner.ShowPairedMotion(dialog,chosen,source,game,data.member,(int)frame.Value);
                        return;
                    }
                    var item=new Row{Name=data.model,Archive=source.Archive,Index=source.Index,Role=source.Role};
                    owner.OpenIndexedModel(dialog,game,item);
                };
                Find<Label>("ClipLabel").Content=L("Клип","Clip");
                Find<Label>("FindLabel").Content=L("Поиск","Search");
                Find<Expander>("Details").Header=L("Ключи и контрольные точки","Keys and control points");
                members=Find<ComboBox>("Members");channels=Find<ListBox>("Channels");
                frame=Find<Slider>("Frame");plot=Find<Canvas>("Plot");
                AutomationProperties.SetName(frame,L("Кадр","Frame"));
                AutomationProperties.SetName(channels,L("Каналы движения","Motion channels"));
                Find<TextBox>("Query").TextChanged+=delegate{Filter();};
                channels.SelectionChanged+=delegate{Select();};
                frame.ValueChanged+=delegate{if(!updating)Seek();};
                frame.PreviewMouseDown+=delegate{Stop();};
                frame.PreviewKeyDown+=delegate{Stop();};
                plot.SizeChanged+=delegate{Draw();};
                plot.MouseLeftButtonDown+=delegate(object sender,System.Windows.Input.MouseButtonEventArgs e){
                    Stop();
                    frame.Value=Math.Round(frame.Maximum*Math.Min(1,Math.Max(0,(e.GetPosition(plot).X-8)/Math.Max(1,plot.ActualWidth-16))));
                };
                Find<Button>("Play").Click+=delegate{
                    if(timer.IsEnabled){Stop();return;}
                    if(data==null || data.frames<2 || data.sampleIndices!=null)return;
                    startFrame=frame.Value>=frame.Maximum?0:(int)frame.Value;
                    Find<Button>("Play").Content=L("Пауза","Pause");
                    clock.Restart();timer.Start();
                };
                timer.Tick+=delegate{
                    if(data==null)return;
                    frame.Value=(startFrame+(int)(clock.Elapsed.TotalSeconds/data.step))%data.frames;
                };
                members.SelectionChanged+=async delegate{
                    var selectedName=members.SelectedItem as string;
                    if(!updating && selectedName!=null)await Load(selectedName);
                };
                dialog.Loaded+=async delegate{await Load(initialMember);};
                dialog.Closed+=delegate{Stop();cancel.Cancel();};
            }

            public void Show(){dialog.ShowDialog();}
            public void Dispose(){Stop();cancel.Dispose();}
            void Stop(){
                timer.Stop();clock.Reset();
                Find<Button>("Play").Content=L("Пуск","Play");
            }

            async Task Load(string name){
                var token=cancel.Token;
                Stop();updating=true;members.IsEnabled=false;
                data=null;channels.ItemsSource=null;Select();
                Find<Button>("ShowOnModel").Visibility=Visibility.Collapsed;
                Find<TextBlock>("PoseModel").Visibility=Visibility.Collapsed;
                Text("Summary").Text="";
                Text("Status").Text=L("Чтение дорожек…","Reading tracks…");
                try{
                    var next=await owner.ReadIndexed<ClipData>(source,game,token,"motion_channels.py",
                        name==null?new string[0]:new[]{name});
                    if(token.IsCancellationRequested)return;
                    if(next==null || next.channels==null || next.frames<0 || next.frames>1000000 ||
                        next.channels.Any(c=>c.components<1 || c.components>4 ||
                            c.keyStride<0 || c.keyStride>128 || c.keyStride==1) ||
                        (next.sampleIndices!=null && next.sampleIndices.Length!=next.frames) ||
                        (next.lipFrames!=null && next.lipFrames.Length!=next.frames) ||
                        (next.channels.Length>0 && (next.step<=0 && next.sampleIndices==null || next.frames==0)))
                        throw new System.IO.InvalidDataException(L("Повреждённые каналы","Invalid channels"));
                    data=next;
                    var show=Find<Button>("ShowOnModel");
                    var pin=Find<TextBlock>("PoseModel");
                    pin.Visibility=Visibility.Collapsed;
                    if(IsSpriteAnimation(source,game)){
                        show.Content=L("Кадр SSA","SSA frame");
                        show.Visibility=Visibility.Visible;
                    }
                    else if(!String.IsNullOrEmpty(data.model))show.Visibility=Visibility.Visible;
                    else if((UnityGame(game) || game==13) && data.channels.Length>0){
                        var chosen=owner.ModelForMotion(game);
                        pin.Text=chosen==null?L("Сначала выберите модель этой игры и нажмите «Для анимации».",
                            "Select a model from this game and click Use for motion first."):ModelTitle(chosen);
                        pin.ToolTip=chosen==null?pin.Text:chosen.Name;
                        pin.Visibility=Visibility.Visible;
                        if(chosen!=null)show.Visibility=Visibility.Visible;
                    }
                    if(members.ItemsSource==null)members.ItemsSource=data.members;
                    members.SelectedItem=data.member;
                    frame.Maximum=Math.Max(data.frames-1,0);frame.Value=0;
                    Text("Summary").Text=L("Дорожки ","Tracks ")+data.tracks+"   ·   "+L("Каналы ","Channels ")+data.channels.Length+
                        (data.sampleIndices!=null?L("   ·   Отсчёты ","   ·   Samples ")+data.frames:data.normalizedTime?L("   ·   Доля времени от 0 до 100 %","   ·   Normalized time from 0 to 100%"):
                            (data.step>0?"   ·   "+(1/data.step).ToString("0.##")+" fps":"")+"   ·   "+data.seconds.ToString("0.###")+L(" с"," s"));
                    Text("Summary").ToolTip=data.skeleton;
                    Text("Status").Text=L("Выберите дорожку. Щёлкните на графике для перехода к кадру.",
                                           "Select a track. Click the plot to jump to a frame.");
                    if(data.channels.Length==0)Text("Status").Text=L("В исходном клипе нет ключей движения.","The source clip has no motion keys.");
                    else if(!String.IsNullOrEmpty(data.lipInfo))Text("Status").Text=data.lipInfo;
                    else if(data.sampleIndices!=null)Text("Status").Text=L("Точки в порядке записи. Номер из файла указан у курсора.",
                        "Samples in record order. The cursor shows the original index.");
                    else if(data.reference)Text("Status").Text=L("Исходная поза скелета","Skeleton reference pose")+" · "+data.skeleton;
                    else if(!String.IsNullOrEmpty(data.coordinates))
                        Text("Status").Text=data.coordinates+"   ·   "+(String.IsNullOrEmpty(data.skeleton)?source.Name:data.skeleton);
                    Filter();
                }catch(Exception e){
                    if(!token.IsCancellationRequested)Text("Status").Text=e.GetBaseException().Message;
                }finally{
                    updating=false;members.IsEnabled=members.Items.Count>1;
                }
            }

            void Filter(){
                if(data==null)return;
                string query=Find<TextBox>("Query").Text.Trim();
                var result=data.channels.Where(x=>x.Title.IndexOf(query,StringComparison.OrdinalIgnoreCase)>=0).ToArray();
                channels.ItemsSource=result;
                // Root and helper tracks often stay still throughout an attack.
                // Start with a moving joint and keep the original file order.
                channels.SelectedItem=result.FirstOrDefault(x=>x.variation>.0001 && x.axis==1)
                    ??result.FirstOrDefault(x=>x.variation>.0001)
                    ??result.FirstOrDefault(x=>!String.IsNullOrEmpty(x.values))
                    ??result.FirstOrDefault();
                if(result.Length==0)Select();
                else channels.ScrollIntoView(channels.SelectedItem);
            }

            void Select(){
                selected=channels.SelectedItem as CurveRow;
                values=selected==null?new float[0]:CurveRow.Read(selected.values);
                var keys=selected==null?new float[0]:CurveRow.Read(selected.keys);
                frame.IsEnabled=values.Length>0 && data!=null && data.frames>1;
                Find<Button>("Play").IsEnabled=frame.IsEnabled && data.sampleIndices==null;
                if(!frame.IsEnabled)Stop();
                Text("Name").Text=selected==null?L("Выберите канал","Select a channel"):selected.Title;
                Text("Bounds").Text="";
                var text=new StringBuilder();
                if(selected!=null){
                    int width=selected.keyStride>0?selected.keyStride:1+4*selected.components;
                    if(keys.Length%width!=0 || values.Length!=0 && values.Length!=selected.components*data.frames){
                        Text("Status").Text=L("Неверная длина дорожки","Invalid track length");
                        values=new float[0];frame.IsEnabled=Find<Button>("Play").IsEnabled=false;Draw();return;
                    }
                    Text("Bounds").Text="0x"+selected.offset.ToString("X")+"   ·   "+L("Ключи ","Keys ")+(keys.Length/width)+
                        (values.Length>0?"   ·   min "+values.Min().ToString("G6")+"   ·   max "+values.Max().ToString("G6"):L("   ·   Пустой канал","   ·   Empty channel"));
                    if(!String.IsNullOrEmpty(selected.storage))text.AppendLine(selected.storage);
                    text.AppendLine(data.sampleIndices!=null?L("Индекс       Исходные значения","Index        Source values"):
                        selected.keyStride>0?L("Время (с)    Исходные значения","Time (s)     Source values"):
                        L("Время (с)    Контрольные точки P0, P1, P2, P3","Time (s)     Control points P0, P1, P2, P3"));
                    for(int i=0;i<keys.Length;i+=width){
                        text.Append(keys[i].ToString("G7").PadRight(13));
                        for(int j=1;j<width;j++)text.Append(((j-1)%4==0 && j>1?"  |  ":"  ")+keys[i+j].ToString("G7"));
                        text.AppendLine();
                    }
                    if(selected.richStride==9 && !String.IsNullOrEmpty(selected.richKeys)){
                        var rich=CurveRow.Read(selected.richKeys);
                        text.AppendLine().AppendLine(L("Ключи интерполяции · исходные параметры","Interpolation keys · source parameters"));
                        for(int i=0;i+8<rich.Length;i+=9){
                            for(int j=0;j<9;j++)text.Append(rich[i+j].ToString("G7")).Append("  ");
                            text.AppendLine();
                        }
                    }
                }
                Find<TextBox>("Keys").Text=text.ToString();
                Draw();
            }

            double Left(int i){return 8+Math.Max(1,plot.ActualWidth-16)*i/Math.Max(1,frame.Maximum);}
            void Draw(){
                plot.Children.Clear();
                Text("Values").Text=Text("Cursor").Text="";
                if(values==null || values.Length==0 || selected==null || data==null)return;
                double h=Math.Max(1,plot.ActualHeight-24),lo=selected.discrete?0:values.Min(),hi=selected.discrete?1:values.Max();
                for(int i=0;i<=4;i++){
                    var y=12+i*h*.25;
                    plot.Children.Add(new Line{Stroke=Brushes.SlateGray,Opacity=.38,X1=8,X2=plot.ActualWidth-8,Y1=y,Y2=y});
                }
                for(int j=0;j<selected.components;j++){
                    var line=new Polyline{Stroke=palette[j],StrokeThickness=1.8};
                    for(int i=0;i<data.frames;i++){
                        double t=hi==lo?.5:(hi-values[i*selected.components+j])/(hi-lo);
                        if(selected.discrete && i>0 && values[i*selected.components+j]!=values[(i-1)*selected.components+j])
                            line.Points.Add(new Point(Left(i),line.Points[line.Points.Count-1].Y));
                        line.Points.Add(new Point(Left(i),12+t*h));
                    }
                    if(data.frames==1)line.Points.Add(new Point(plot.ActualWidth-8,line.Points[0].Y));
                    plot.Children.Add(line);
                }
                marker.Y2=plot.ActualHeight;
                plot.Children.Add(marker);
                Seek();
            }

            void Seek(){
                if(data==null || values==null || values.Length==0)return;
                int i=(int)frame.Value;
                marker.X1=marker.X2=Left(i);
                int start=data.firstFrame;
                Text("Cursor").Text=data.sampleIndices!=null?"#"+data.sampleIndices[i]+"   ·   "+(i+1)+" / "+data.frames:data.normalizedTime?"t/T   ·   "+(100.0*(data.start+(start+i)*data.step)).ToString("0.0")+" %":
                    (start+i+1)+" / "+Math.Max(data.frames,data.sourceFrames)+" · "+
                    (data.start+(start+i)*data.step).ToString("0.000")+L(" с"," s");
                var names=selected.components==1?new[]{L("Значение","Value")}:selected.axis==7?
                    new[]{L("Азимут","Azimuth"),L("Высота","Elevation"),L("Половина угла","Half angle")}:
                    new[]{L("X синий","X blue"),L("Y зелёный","Y green"),L("Z оранжевый","Z orange"),L("W лиловый","W purple")};
                Text("Values").Text=String.Join("   ",names.Take(selected.components).Select((x,j)=>x+" "+values[i*selected.components+j].ToString("G7")));
                if(data.lipFrames!=null)Text("Values").Text+="   ·   "+data.lipFrames[i];
            }
        }
    }
}

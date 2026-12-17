using System;
using System.IO;
using System.Linq;
using System.Collections.Generic;
using System.Reflection;
using System.Threading.Tasks;
using System.Web.Script.Serialization;
using System.Windows;
using System.Windows.Controls;
using System.Windows.Controls.Primitives;
using System.Windows.Markup;
using System.Windows.Media;
using System.Windows.Media.Imaging;

namespace Svs.ModManager {
    internal sealed partial class RecordWindow {
        private async Task<string> Story(string json){
            try{
                working=true;w.IsEnabled=false;
                int id=int.Parse(inputs["bg"]());
                var data=await backend(new{cmd="backdrop",id=id});
                var image=new BitmapImage();
                using(var stream=new MemoryStream(Convert.FromBase64String(data.picture))){
                    image.BeginInit();image.StreamSource=stream;image.CacheOption=BitmapCacheOption.OnLoad;image.EndInit();image.Freeze();
                }
                string title=inputs["name"]();
                var board=new Board(w,json,image,title,inputs["left"](),inputs["right"](),inputs["map"](),inputs["previous"]());
                w.IsEnabled=true;
                return board.Edit();
            }catch(Exception e){L("Status").Text=e.GetBaseException().Message;return null;}
            finally{w.IsEnabled=true;working=false;}
        }

        private sealed class Board {
            public class Step {
                public string kind,actor="",text="";
                public int lane,a,b,c,time;
                public override string ToString(){
                    if(kind=="choice")return "⑂  "+actor+"   /   "+text;
                    if(kind=="line")return actor+"    "+text.Replace("\n"," ");
                    if(kind=="shot")return T("Кадр","Shot")+"  "+a+", "+b+"   "+c+"%   "+time+" ms";
                    if(kind=="item")return T("Предмет","Item")+" #"+a+" × "+b;
                    return T("Пауза","Wait")+"    "+a+" ms";
                }
            }
            readonly Window view;
            readonly List<Step> nodes;
            readonly JavaScriptSerializer json=new JavaScriptSerializer();
            readonly string[] types={"line","wait","shot","item","choice"};
            readonly string[] labels;
            readonly string[] laneNames;
            int lane;
            bool updating;
            Step current;
            string result;
            TControl Part<TControl>(string key) where TControl:DependencyObject{return (TControl)view.FindName(key);}
            TextBox Box(string key){return Part<TextBox>("Stage"+key);}
            TextBlock Text(string key){return Part<TextBlock>("Stage"+key);}
            Button Btn(string key){return Part<Button>("Stage"+key);}
            ListBox Steps{get{return Part<ListBox>("StageSteps");}}
            ComboBox Type{get{return Part<ComboBox>("StageKind");}}
            Button Branch(int i){return Part<Button>("Lane"+i);}
            Image Background{get{return Part<Image>("StageBackground");}}
            public Board(Window owner,string script,BitmapImage image,string title,string left,string right,string map,string previous){
                nodes=json.Deserialize<List<Step>>(script);
                using(var src=Assembly.GetExecutingAssembly().GetManifestResourceStream("StoryBoard.xaml"))view=(Window)XamlReader.Load(src);
                view.Owner=owner;EditorText.Apply(view);view.MaxWidth=SystemParameters.WorkArea.Width;view.MaxHeight=SystemParameters.WorkArea.Height;
                view.Title=T("Постановка сцены","Storyboard");
                Text("Title").Text=view.Title+"   ·   "+title;
                Background.Source=image;
                Background.SizeChanged+=delegate{Preview();};
                Text("Condition").Text=T("Вход на карту #","Enter map #")+map+(previous=="0"?"":T(" после квеста #"," after quest #")+previous);
                Btn("Back").Content=T("← Назад","← Back");
                Btn("Apply").Content=T("Применить к квесту","Apply to quest");
                Btn("Add").Content=T("+ Добавить","+ Add");
                Btn("Remove").Content=T("Удалить","Delete");
                Text("SpeakerLabel").Text=T("Кто говорит","Speaker");
                Text("TextLabel").Text=T("Реплика","Line");
                labels=new[]{T("Реплика","Line"),T("Пауза","Wait"),T("Кадр и камера","Camera shot"),T("Выдача предмета","Give item"),T("Развилка","Choice")};
                Type.ItemsSource=labels;Type.SelectedIndex=0;
                laneNames=new[]{T("Начало","Opening"),"A   "+left,"B   "+right,T("Общий финал","Shared ending")};
                for(int i=0;i<4;i++){
                    int k=i;Branch(i).Click+=delegate{lane=k;Show(0);};
                    Branch(i).ToolTip=laneNames[k];
                }
                foreach(var k in new[]{"Speaker","Text","Value0","Value1","Value2","Value3"})
                    Box(k).TextChanged+=delegate{Read();};
                Steps.SelectionChanged+=delegate{if(!updating)Select();};
                Btn("Parent").Content=T("↑ К развилке","↑ Parent choice");
                Text("Join").Text=T("Обе ветки вернутся к следующему действию после развилки.","Both paths return to the next step after this choice.");
                Btn("Parent").Click+=delegate{
                    var parent=Parent();if(parent==null)return;
                    lane=parent.lane;Show(nodes.Where(x=>x.lane==lane).ToList().IndexOf(parent));
                };
                Btn("Left").Click+=delegate{lane=current.a;Show(0);};
                Btn("Right").Click+=delegate{lane=current.b;Show(0);};
                Box("AnswerA").TextChanged+=delegate{Read();};
                Box("AnswerB").TextChanged+=delegate{Read();};
                Btn("Up").Click+=delegate{Move(-1);};
                Btn("Down").Click+=delegate{Move(1);};
                Btn("Remove").Click+=delegate{int i=Steps.SelectedIndex;
                    if(current.kind=="choice" && Children(current)){
                        Text("Status").Text=T("Сначала очистите обе ветки.","Clear both branches first.");return;
                    }
                    nodes.Remove(current);Show(Math.Max(0,i-1));};
                Btn("Add").Click+=delegate{
                    string kind=types[Type.SelectedIndex];
                    if(kind=="choice"){
                        if(nodes.Count(x=>x.kind=="choice")>=31){
                            Text("Status").Text=T("Достигнут предел развилок.","Choice limit reached.");return;
                        }
                        int k=4;
                        while(nodes.Any(x=>x.kind=="choice" && (x.a==k || x.b==k || x.a==k+1 || x.b==k+1)))k+=2;
                        nodes.Add(new Step{lane=lane,kind=kind,a=k,b=k+1,actor=T("Ответ A","Answer A"),text=T("Ответ B","Answer B")});
                    }else nodes.Add(new Step{lane=lane,kind=kind,a=kind=="wait"?300:kind=="item"?100001:0,b=kind=="item"?1:0,c=100,time=300});
                    Show(nodes.Count(s=>s.lane==lane)-1);
                };
                Btn("Apply").Click+=delegate{
                    if(nodes.Any(s=>s.kind=="line" && String.IsNullOrWhiteSpace(s.text))){
                        Text("Status").Text=T("Заполните или удалите пустые реплики.","Complete or delete blank lines.");return;
                    }
                    foreach(var x in nodes.Where(t=>t.kind=="choice")){
                        if(String.IsNullOrWhiteSpace(x.actor) || String.IsNullOrWhiteSpace(x.text) || x.actor.Trim()==x.text.Trim() ||
                           !nodes.Any(t=>t.lane==x.a) || !nodes.Any(t=>t.lane==x.b)){
                            lane=x.lane;Show(nodes.Where(t=>t.lane==lane).ToList().IndexOf(x));
                            Text("Status").Text=T("Нужны разные ответы и действия в обеих ветках.","Use distinct answers and fill both branches.");return;
                        }
                    }
                    result=json.Serialize(nodes.OrderBy(s=>s.lane));view.Close();
                };
                Show(0);
            }
            bool Children(Step s){return nodes.Any(t=>t.lane==s.a || t.lane==s.b);}
            Step Parent(){return nodes.FirstOrDefault(x=>x.kind=="choice" && (x.a==lane || x.b==lane));}
            string LaneTitle(){
                if(lane<4)return laneNames[lane];
                var parent=Parent();
                return parent==null?"#"+lane:parent.a==lane?"A · "+parent.actor:"B · "+parent.text;
            }
            void Move(int d){
                int pos=Steps.SelectedIndex;
                if(pos+d<0 || pos+d>=Steps.Items.Count)return;
                int i=nodes.IndexOf(current),j=nodes.IndexOf((Step)Steps.Items[pos+d]);
                nodes[i]=nodes[j];nodes[j]=current;Show(pos+d);
            }
            void Show(int index){
                updating=true;
                for(int k=0;k<4;k++){
                    string label=laneNames[k];
                    Branch(k).Content=(label.Length>16?label.Substring(0,15)+"…":label)+" · "+nodes.Count(s=>s.lane==k);
                    Branch(k).IsEnabled=k!=lane;
                }
                Btn("Parent").Visibility=lane>=4?Visibility.Visible:Visibility.Collapsed;
                Steps.ItemsSource=nodes.Where(s=>s.lane==lane).ToArray();
                Steps.SelectedIndex=Math.Min(index,Steps.Items.Count-1);
                updating=false;Select();
            }
            void Select(){
                updating=true;
                current=Steps.SelectedItem as Step;
                bool line=current!=null && current.kind=="line";
                bool fork=current!=null && current.kind=="choice";
                Part<StackPanel>("StageFork").Visibility=fork?Visibility.Visible:Visibility.Collapsed;
                if(fork){
                    Box("AnswerA").Text=current.actor;Box("AnswerB").Text=current.text;
                    Btn("Left").Content="A  →  "+nodes.Count(x=>x.lane==current.a);
                    Btn("Right").Content="B  →  "+nodes.Count(x=>x.lane==current.b);
                }
                Part<StackPanel>("StageLine").Visibility=line?Visibility.Visible:Visibility.Collapsed;
                Part<UniformGrid>("StageNumbers").Visibility=current!=null && !line && !fork?Visibility.Visible:Visibility.Collapsed;
                Btn("Remove").IsEnabled=current!=null;
                Btn("Up").IsEnabled=Steps.SelectedIndex>0;
                Btn("Down").IsEnabled=Steps.SelectedIndex>=0 && Steps.SelectedIndex<Steps.Items.Count-1;
                if(current!=null){
                    Box("Speaker").Text=current.actor;Box("Text").Text=current.text;
                    int[] values={current.a,current.b,current.c,current.time};
                    string[] captions=current.kind=="shot"?new[]{"X · px","Y · px",T("Масштаб, %","Zoom, %"),T("Переход, мс","Transition, ms")}:
                        current.kind=="item"?new[]{T("ID предмета","Item ID"),T("Количество","Amount")}:new[]{T("Пауза, мс","Wait, ms")};
                    for(int i=0;i<4;i++){
                        ((FrameworkElement)Box("Value"+i).Parent).Visibility=i<captions.Length?Visibility.Visible:Visibility.Collapsed;
                        if(i<captions.Length)Text("Label"+i).Text=captions[i];
                        Box("Value"+i).Text=values[i].ToString();
                    }
                }
                updating=false;Preview();
            }
            void Read(){
                if(updating || current==null)return;
                if(current.kind=="choice"){
                    current.actor=Box("AnswerA").Text;current.text=Box("AnswerB").Text;
                    updating=true;Steps.Items.Refresh();Steps.SelectedItem=current;updating=false;Preview();return;
                }
                int[] values=new int[4];
                for(int i=0;i<4;i++)if(!int.TryParse(Box("Value"+i).Text,out values[i])){
                    Text("Status").Text=T("Введите целое число.","Enter an integer.");Btn("Apply").IsEnabled=false;return;
                }
                Btn("Apply").IsEnabled=true;
                current.a=values[0];current.b=values[1];current.c=values[2];current.time=values[3];
                current.actor=Box("Speaker").Text;current.text=Box("Text").Text.Replace("\r","");
                updating=true;Steps.Items.Refresh();Steps.SelectedItem=current;updating=false;
                Preview();
            }
            void Preview(){
                var step=Steps.Items.Cast<Step>().Take(Steps.SelectedIndex+1).LastOrDefault(s=>s.kind=="shot");
                if(step==null && lane!=0)step=nodes.LastOrDefault(s=>s.lane==0 && s.kind=="shot");
                var transform=new TransformGroup();
                if(step!=null){
                    transform.Children.Add(new ScaleTransform(step.c/100.0,step.c/100.0));
                    transform.Children.Add(new TranslateTransform(step.a*Background.ActualWidth/1920,-step.b*Background.ActualHeight/1080));
                }
                Background.RenderTransform=transform;
                Part<Border>("StageTalk").Visibility=current!=null && current.kind=="line"?Visibility.Visible:Visibility.Collapsed;
                if(current!=null){Text("Name").Text=current.actor;Text("Caption").Text=current.text;}
                Text("Status").Text=LaneTitle()+" · "+T("Действий в сцене ","Scene actions ")+nodes.Count+
                    T("   ·   После применения сохраните квест.","   ·   Save the quest after applying.");
            }
            public string Edit(){view.ShowDialog();return result;}
        }
    }
}

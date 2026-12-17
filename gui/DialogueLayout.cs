using System;
using System.Collections.Generic;
using System.Globalization;
using System.Linq;
using System.Threading;
using System.Threading.Tasks;
using System.Windows;
using System.Windows.Automation;
using System.Windows.Controls;
using System.Windows.Input;
using System.Windows.Media;

namespace Svs.ModManager {
    internal sealed class SpeechLayout {
        public string speaker,voice,op,plain,text,original;
        public int line,scriptLine,size,width,height,nameSize,nameWidth;
        public double[] widths;
        public double nameLength;
        public string[] issues,warnings;
        internal string Head(string language) {
            return language+"  ·  "+speaker+"  ·  "+(issues.Length!=0?String.Join(" · ",issues):warnings.Length!=0?warnings[0]:"✓");
        }
        internal string Details(string language) {
            string note=language+"  #"+scriptLine+" · "+speaker+" · "+op+" · "+width+" × "+height+" · "+
                (EditorText.English?"Widths ":"Ширина ")+String.Join(" / ",widths.Select(n=>Math.Ceiling(n).ToString()));
            foreach(var s in issues.Concat(warnings))note+="\n"+s;
            if(original!=text)note+="\n"+(EditorText.English?"Original · ":"В игре · ")+original;
            return note+"\n"+text;
        }
    }
    internal sealed class SpeechPair {
        public SpeechLayout ru,en;
        public int bg;
        internal SpeechLayout Here {get{return EditorText.English?en:ru;}}
        internal bool Issue {get{return ru==null || en==null || ru.issues.Length+en.issues.Length>0;}}
        internal bool Warning {get{return ru!=null && ru.warnings.Length!=0 || en!=null && en.warnings.Length!=0;}}
        private static string Label(SpeechLayout r,string language) {
            return r==null?language+(EditorText.English?" · No match":" · Нет пары"):r.Head(language);
        }
        private static Brush ColorFor(SpeechLayout r) {
            return r==null || r.issues.Length>0?Brushes.IndianRed:r.warnings.Length>0?Brushes.DarkGoldenrod:Brushes.Teal;
        }
        public string Number {get{return "#"+(Here??ru??en).scriptLine;}}
        public string RuLabel {get{return Label(ru,"RU");}}
        public string EnLabel {get{return Label(en,"EN");}}
        public string RuText {get{return ru==null?"—":ru.text.Replace('\n',' ');}}
        public string EnText {get{return en==null?"—":en.text.Replace('\n',' ');}}
        public Brush RuInk {get{return ColorFor(ru);}}
        public Brush EnInk {get{return ColorFor(en);}}
    }

    internal sealed partial class GameEditor {
        private sealed partial class DialogueWindow {
            sealed class LayoutReport {
                public SpeechPair[] rows;
                public int ruGlyphs,enGlyphs;
                public string warning;
            }
            LayoutReport layoutReport;
            CancellationTokenSource layoutRequest;
            ListBox ReviewRows {get{return UI<ListBox>("LayoutRows");}}
            SpeechPair ReviewPick {get{return ReviewRows.SelectedItem as SpeechPair;}}
            void WireLayoutReview() {
                var page=UI<TabItem>("LayoutPage");
                page.Header=CT("Вёрстка RU/EN","Layout RU/EN");
                var filter=UI<ComboBox>("LayoutFilter");
                filter.ItemsSource=new[]{CT("Все реплики","All lines"),CT("Проблемы","Issues"),CT("Уточнить","Review")};
                filter.SelectedIndex=0;
                filter.SelectionChanged+=delegate{FilterReview();};
                var frame=UI<ComboBox>("LayoutFrame");
                frame.ItemsSource=new[]{"TALK 000 · 2200 × 390","TALK 001 · 2180 × 450"};
                frame.SelectedIndex=0;
                frame.SelectionChanged+=delegate{CheckLayout();};
                UI<Button>("LayoutCheck").Content=CT("Проверить","Check");
                UI<Button>("LayoutCheck").Click+=delegate{CheckLayout();};
                UI<Button>("LayoutJump").Content=CT("К реплике","Edit line");
                UI<Button>("LayoutJump").Click+=delegate{GoToSpeech();};
                UI<Button>("LayoutPreview").Content=CT("Предпросмотр","Game preview");
                UI<Button>("LayoutPreview").Click+=delegate{
                    if(ReviewPick==null)return;
                    Silence();
                    ScenePlayer.PreviewSpeech(view,scene.id,ReviewPick,editor.SceneBackdrop);
                };
                ReviewRows.MouseDoubleClick+=delegate{GoToSpeech();};
                ReviewRows.SelectionChanged+=delegate{DescribeSpeech();};
                UI<TextBlock>("LayoutHint").Text=CT(
                    "Проверяется черновик текущего языка и сохранённый текст второго. LEN — риск обрезки. Оценка по шрифту Standard, без подстановок игры. Двойной щелчок открывает реплику.",
                    "Checks the current draft and the saved second language. LEN indicates clipping risk. Estimates use Standard metrics without game substitutions. Double-click to edit.");
                var tabs=UI<TabControl>("ScenePages");
                tabs.SelectionChanged+=delegate(object s,SelectionChangedEventArgs e){
                    if(e.OriginalSource!=tabs)return;
                    if(page.IsSelected)CheckLayout();
                    else if(layoutRequest!=null)layoutRequest.Cancel();
                };
                view.Closed+=delegate{if(layoutRequest!=null)layoutRequest.Cancel();};
                DescribeSpeech();
            }
            void ScheduleLayoutReview() {
                view.Dispatcher.BeginInvoke(new Action(()=>{if(view.IsVisible && UI<TabItem>("LayoutPage").IsSelected)CheckLayout();}));
            }
            async void CheckLayout() {
                if(scene==null)return;
                if(layoutRequest!=null)layoutRequest.Cancel();
                var current=new CancellationTokenSource();layoutRequest=current;
                var token=current.Token;
                var button=UI<Button>("LayoutCheck");button.IsEnabled=false;
                var status=UI<TextBlock>("LayoutSummary");
                status.Text=CT("Чтение реплик и шрифтов…","Reading dialogue and fonts…");
                layoutReport=null;ReviewRows.ItemsSource=null;DescribeSpeech();
                try {
                    string input=editor.json.Serialize(new{asset=scene.source.asset,script=scene.script,
                        style=UI<ComboBox>("LayoutFrame").SelectedIndex,
                        drafts=lines.ToDictionary(l=>l.Saved.Line.ToString(CultureInfo.InvariantCulture),l=>l.Text)});
                    var data=await Task.Run(()=>editor.json.Deserialize<LayoutReport>(
                        editor.Backend("quest-layout",null,token:token,input:input,questId:questId)),token);
                    if(token.IsCancellationRequested)return;
                    layoutReport=data;
                    status.Text=CT("Реплик","Lines")+" · "+data.rows.Length+CT("     Проблемы · ","     Issues · ")+data.rows.Count(x=>x.Issue)+
                        CT("     Уточнить · ","     Review · ")+data.rows.Count(x=>x.Warning)+
                        "     Standard RU/EN · "+data.ruGlyphs+" / "+data.enGlyphs+
                        (String.IsNullOrEmpty(data.warning)?"":"\n"+data.warning);
                    FilterReview();
                }catch(Exception e){if(!token.IsCancellationRequested)status.Text=e.GetBaseException().Message;}
                finally {
                    if(current==layoutRequest){layoutRequest=null;button.IsEnabled=true;}
                    current.Dispose();
                }
            }
            void FilterReview() {
                if(layoutReport==null)return;
                var mode=UI<ComboBox>("LayoutFilter").SelectedIndex;
                var rows=layoutReport.rows.Where(x=>mode==1?x.Issue:mode==2?x.Warning:true).ToList();
                var old=ReviewPick;
                ReviewRows.ItemsSource=rows;
                ReviewRows.SelectedItem=rows.Contains(old)?old:rows.FirstOrDefault(x=>x.Issue)??
                    rows.FirstOrDefault(x=>x.Here!=null && Selected!=null && x.Here.line==Selected.Saved.Line)??rows.FirstOrDefault();
                if(ReviewPick!=null)ReviewRows.ScrollIntoView(ReviewPick);
                DescribeSpeech();
            }
            void DescribeSpeech() {
                var pair=ReviewPick;
                UI<Button>("LayoutJump").IsEnabled=pair!=null && pair.Here!=null;
                UI<Button>("LayoutPreview").IsEnabled=pair!=null;
                var info=UI<TextBox>("LayoutDetails");
                info.Text=pair==null?"":(pair.ru==null?pair.RuLabel:pair.ru.Details("RU"))+
                    "\n\n"+(pair.en==null?pair.EnLabel:pair.en.Details("EN"));
                info.ScrollToHome();
            }
            void GoToSpeech() {
                if(ReviewPick==null || ReviewPick.Here==null)return;
                int key=ReviewPick.Here.line;
                var target=lines.FirstOrDefault(l=>l.Saved.Line==key);
                if(target==null)return;
                UI<TabControl>("ScenePages").SelectedItem=UI<TabItem>("SceneDialogueTab");
                list.SelectedItem=target;list.ScrollIntoView(target);
                if(editor.course!=null && editor.course.Current.Key=="line" && questId==1230 && scene.id==10230 &&
                   ReviewPick!=null && ReviewPick.Here.scriptLine==13 && ReviewPick.ru!=null && ReviewPick.en!=null)
                {
                    editor.visitedLine=true;
                    UI<TextBlock>("CourseSceneHint").Text=CT("Реплика #13 найдена. Нажмите «Назад», затем «Проверить» в редакторе.",
                        "Line #13 found. Go back, then press Check in the editor.");
                }
                text.Focus();
            }
        }
    }

    internal sealed partial class ScenePlayer {
        // Use the game's measured advance for each physical row, including trailing spaces.
        // The text outline itself is drawn by WPF and may differ from the Unity atlas.
        private static void DrawSpeech(Canvas target,SpeechLayout line) {
            target.Children.Clear();
            if(line==null)return;
            double left=(3840-line.width)/2.0,top=2160-line.height-130;
            var panel=new Border{Width=line.width+270,Height=line.height+200,
                Background=new SolidColorBrush(Color.FromArgb(230,24,28,69)),CornerRadius=new CornerRadius(32)};
            Canvas.SetLeft(panel,left-135);Canvas.SetTop(panel,top-150);target.Children.Add(panel);
            Action<Canvas,string,double,double,double,Brush> draw=(parent,words,y,width,height,ink)=>{
                if(width<=0 || words.Length==0)return;
                var row=new Viewbox{Stretch=Stretch.Fill,Width=width,Height=height,
                    Child=new TextBlock{Text=words,FontSize=height,LineHeight=height,
                        LineStackingStrategy=LineStackingStrategy.BlockLineHeight,Foreground=ink}};
                Canvas.SetTop(row,y);parent.Children.Add(row);
            };
            var name=new Canvas{Width=line.nameWidth,Height=line.nameSize,ClipToBounds=true};
            Canvas.SetLeft(name,left);Canvas.SetTop(name,top-line.nameSize-36);target.Children.Add(name);
            draw(name,line.speaker,0,line.nameLength,line.nameSize,Brushes.Aquamarine);
            var body=new Canvas{Width=line.width,Height=line.height,ClipToBounds=true};
            Canvas.SetLeft(body,left);Canvas.SetTop(body,top);target.Children.Add(body);
            var parts=line.plain.Split('\n');
            for(int i=0;i<parts.Length && i*line.size<line.height;i++)
                draw(body,parts[i],i*line.size,line.widths[i],line.size,Brushes.White);
            var frame=new Border{Width=line.width+6,Height=line.height+6,BorderThickness=new Thickness(3),
                BorderBrush=line.issues.Length==0?Brushes.SlateGray:Brushes.Salmon};
            Canvas.SetLeft(frame,left-3);Canvas.SetTop(frame,top-3);target.Children.Add(frame);
        }
        internal static void PreviewSpeech(Window owner,int id,SpeechPair pair,Func<int,CancellationToken,ImageSource> read) {
            var dialog=new Window{Owner=owner,Title=L("Вёрстка сцены #","Scene layout #")+id,
                Width=Math.Min(1180,SystemParameters.WorkArea.Width),Height=Math.Min(790,SystemParameters.WorkArea.Height),
                WindowStartupLocation=WindowStartupLocation.CenterOwner,Background=Brushes.MidnightBlue};
            NameScope.SetNameScope(dialog,new NameScope());
            var page=new DockPanel{LastChildFill=true,Background=new SolidColorBrush(Color.FromRgb(25,33,65))};
            var toolbar=new DockPanel{Margin=new Thickness(12,9,12,8)};
            var close=new Button{Content=L("← Назад","← Back"),Padding=new Thickness(12,4,12,4)};
            close.Click+=delegate{dialog.Close();};toolbar.Children.Add(close);
            var language=new ComboBox{ItemsSource=new[]{"RU","EN"},Width=90,Margin=new Thickness(10,0,10,0)};
            dialog.RegisterName("SpeechLanguage",language);toolbar.Children.Add(language);
            var header=new TextBlock{Foreground=Brushes.White,VerticalAlignment=VerticalAlignment.Center,TextTrimming=TextTrimming.CharacterEllipsis};
            toolbar.Children.Add(header);DockPanel.SetDock(toolbar,Dock.Top);page.Children.Add(toolbar);
            var note=new TextBox{IsReadOnly=true,TextWrapping=TextWrapping.Wrap,Height=106,Padding=new Thickness(10,6,10,6),
                VerticalScrollBarVisibility=ScrollBarVisibility.Auto,Background=Brushes.MidnightBlue,Foreground=Brushes.White};
            dialog.RegisterName("SpeechReport",note);DockPanel.SetDock(note,Dock.Bottom);page.Children.Add(note);
            var back=new Image{Stretch=Stretch.UniformToFill};
            var layer=new Canvas{ClipToBounds=true};
            var scene=new Grid{Width=3840,Height=2160,ClipToBounds=true};
            scene.Children.Add(back);scene.Children.Add(layer);
            page.Children.Add(new Viewbox{Stretch=Stretch.Uniform,Child=scene});
            dialog.Content=page;
            language.SelectionChanged+=delegate{
                var row=language.SelectedIndex==1?pair.en:pair.ru;
                header.Text=language.SelectedIndex==1?pair.EnLabel:pair.RuLabel;
                note.Text=row==null?header.Text:row.Details((string)language.SelectedItem);
                header.ToolTip=header.Text;note.ScrollToHome();
                DrawSpeech(layer,row);
            };
            language.SelectedIndex=pair.Here==null?(pair.ru==null?1:0):(EditorText.English?1:0);
            dialog.PreviewKeyDown+=delegate(object s,KeyEventArgs e){if(e.Key==Key.Escape)dialog.Close();};
            using(var cancel=new CancellationTokenSource()) {
                var token=cancel.Token;
                dialog.Loaded+=async delegate {
                    if(pair.bg==0)return;
                    try{
                        var picture=await Task.Run(()=>read(pair.bg,token),token);
                        if(!token.IsCancellationRequested)back.Source=picture;
                    }catch(Exception e){if(!token.IsCancellationRequested)header.Text+=" · "+e.GetBaseException().Message;}
                };
                dialog.Closed+=delegate{cancel.Cancel();};
                dialog.ShowDialog();
            }
        }
    }
}

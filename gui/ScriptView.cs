using System;
using System.Collections.Generic;
using System.Linq;
using System.Text.RegularExpressions;
using System.Windows;
using System.Windows.Controls;
using System.Windows.Input;
using System.Windows.Media;
using System.Windows.Threading;

namespace Svs.ModManager {
    internal sealed partial class ScriptEditor {
        bool queued;
        int prefix;
        static readonly Regex Token=new Regex(@"--[^\r\n]*|""(?:\\.|[^""\\])*""?|'(?:\\.|[^'\\])*'?|\b(?:and|break|do|else|elseif|end|false|for|function|goto|if|in|local|nil|not|or|repeat|return|then|true|until|while)\b|\bsvs(?:\.\w+)*|\b\d+(?:\.\d+)?\b",RegexOptions.Compiled);
        void InitView(){
            code.SelectionChanged+=delegate{PaintSoon();};
            code.AddHandler(ScrollViewer.ScrollChangedEvent,new ScrollChangedEventHandler(delegate{PaintSoon();}));
            code.SizeChanged+=delegate{PaintSoon();};code.IsVisibleChanged+=delegate{PaintSoon();};
            code.LostKeyboardFocus+=delegate{window.Dispatcher.BeginInvoke(new Action(delegate{if(!menu.IsKeyboardFocusWithin)menu.Visibility=Visibility.Collapsed;}));};
            C<Canvas>("Lines").MouseLeftButtonDown+=delegate(object sender,MouseButtonEventArgs e){
                var pos=e.GetPosition(code);
                int p=code.GetCharacterIndexFromPoint(new Point(6,pos.Y),true);
                if(p>=0)Toggle(code.GetLineIndexFromCharacterIndex(p)+1);
            };
            menu.MouseDoubleClick+=delegate{Insert();};
            menu.PreviewKeyDown+=delegate(object sender,KeyEventArgs e){if(e.Key==Key.Enter){Insert();e.Handled=true;}};
        }
        void Toggle(int line){
            if(active||paused||line<1)return;
            if(!marks.Remove(line))marks.Add(line);
            PaintSoon();
        }
        void PaintSoon(){
            if(closed||queued || !code.IsVisible)return;queued=true;
            window.Dispatcher.BeginInvoke(DispatcherPriority.Background,new Action(delegate{
                queued=false;if(closed || !code.IsVisible)return;
                try{Paint();}catch(InvalidOperationException){Plain();}catch(ArgumentException){Plain();}
            }));
        }
        void Plain(){C<Canvas>("Paint").Children.Clear();code.SetResourceReference(TextBox.ForegroundProperty,"Ink");}
        void Paint(){
            var canvas=C<Canvas>("Paint");var gutter=C<Canvas>("Lines");
            gutter.Children.Clear();canvas.Children.Clear();
            int first=code.GetFirstVisibleLineIndex(),last=code.GetLastVisibleLineIndex();
            if(first<0 || last<first || last-first>300){Plain();return;}
            int line=code.GetLineIndexFromCharacterIndex(code.CaretIndex);
            if(line<0){Plain();return;}
            T("Cursor").Text=(line+1)+" : "+(1+code.CaretIndex-code.GetCharacterIndexFromLineIndex(line));
            var ink=(Brush)window.FindResource("Ink");
            var muted=(Brush)window.FindResource("Muted");
            var accent=(Brush)window.FindResource("Accent");
            var error=(Brush)window.FindResource("ErrorInk");
            var stringColor=ink is SolidColorBrush && ((SolidColorBrush)ink).Color.R<150?Brushes.SeaGreen:Brushes.LightGreen;
            for(int i=first;i<=last;i++){
                int start=code.GetCharacterIndexFromLineIndex(i);
                if(start<0 || code.GetLineLength(i)>3000){Plain();return;}
                Rect rect=code.GetRectFromCharacterIndex(start);
                if(rect.IsEmpty){Plain();return;}
                string text=code.GetLineText(i).TrimEnd('\r','\n');
                int n=i+1;
                var number=new TextBlock{Text=(marks.Contains(n)?"● ":pausedLine==n?"▶ ":"")+n,FontSize=13,FontFamily=code.FontFamily,Width=43,
                    TextAlignment=TextAlignment.Right,Foreground=marks.Contains(n)||n==errorLine?error:n==line+1?accent:muted};
                Canvas.SetTop(number,rect.Top+1);gutter.Children.Add(number);
                if(pausedLine==n || errorLine==n){
                    var bar=new Border{Width=canvas.ActualWidth,Height=rect.Height,Background=pausedLine==n?accent:error,Opacity=.14};
                    Canvas.SetTop(bar,rect.Top);canvas.Children.Add(bar);
                }
                Action<int,string,Brush> draw=(index,value,brush)=>{
                    if(value.Length==0)return;
                    var point=code.GetRectFromCharacterIndex(start+index);
                    if(point.IsEmpty)return;
                    var span=new TextBlock{Text=value,FontSize=code.FontSize,FontFamily=code.FontFamily,Foreground=brush};
                    Canvas.SetLeft(span,point.Left);Canvas.SetTop(span,rect.Top);canvas.Children.Add(span);
                };
                int offset=0;
                foreach(Match token in Token.Matches(text)){
                    draw(offset,text.Substring(offset,token.Index-offset),ink);
                    char c=token.Value[0];
                    draw(token.Index,token.Value,c=='-'?muted:c=='\''||c=='"'?stringColor:accent);
                    offset=token.Index+token.Length;
                }
                draw(offset,text.Substring(offset),ink);
            }
            code.Foreground=Brushes.Transparent;
        }
        void Go(int line){
            if(line<1 || line>code.LineCount)return;
            code.Focus();code.CaretIndex=code.GetCharacterIndexFromLineIndex(line-1);code.ScrollToLine(line-1);
        }
        void Suggest(){
            if(code.IsReadOnly)return;code.Focus();
            var before=code.Text.Substring(0,code.CaretIndex);
            var part=Regex.Match(before,@"[\w.]*$").Value;prefix=before.Length-part.Length;
            bool handlers=Regex.IsMatch(before.Substring(0,prefix),@"svs\.on\(\s*['""]$");
            var choices=(handlers?events.Items.Cast<string>():api.AsEnumerable()).Where(s=>s.StartsWith(part,StringComparison.OrdinalIgnoreCase)).ToArray();
            if(choices.Length==0){Status(L("Нет подходящих подсказок","No completions"),false);return;}
            menu.ItemsSource=choices;menu.SelectedIndex=0;
            var at=code.GetRectFromCharacterIndex(code.CaretIndex);
            menu.Margin=new Thickness(Math.Max(0,Math.Min(code.ActualWidth-240,at.Left)),Math.Max(0,Math.Min(code.ActualHeight-155,at.Bottom+2)),0,0);
            menu.Visibility=Visibility.Visible;
        }
        void Insert(){
            string option=menu.SelectedItem as string;
            if(option==null || code.CaretIndex<prefix)return;
            code.Focus();code.Select(prefix,code.CaretIndex-prefix);
            bool function=api.Contains(option);code.SelectedText=option+(function?"()":"");
            code.CaretIndex=prefix+option.Length+(function?1:0);menu.Visibility=Visibility.Collapsed;
        }
        internal bool Handle(KeyEventArgs e){
            if(!tab.IsSelected || !tab.IsVisible)return false;
            var mod=Keyboard.Modifiers;bool ctrl=mod==ModifierKeys.Control;
            if(menu.IsVisible && (e.Key==Key.Up || e.Key==Key.Down || e.Key==Key.Enter || e.Key==Key.Escape || e.Key==Key.Tab)){
                if(e.Key==Key.Enter || e.Key==Key.Tab)Insert();
                else if(e.Key==Key.Escape){menu.Visibility=Visibility.Collapsed;code.Focus();}
                else{menu.SelectedIndex=(menu.SelectedIndex+menu.Items.Count+(e.Key==Key.Down?1:-1))%menu.Items.Count;menu.ScrollIntoView(menu.SelectedItem);}
            }else if(ctrl && e.Key==Key.S){if(!active&&!paused)Save();}
            else if(ctrl && e.Key==Key.O)Open();
            else if(ctrl && e.Key==Key.N){if(MayLeave())Fresh();}
            else if(ctrl && e.Key==Key.Space)Suggest();
            else if(e.Key==Key.F1 && mod==ModifierKeys.None && B("Guide").IsEnabled){if(!e.IsRepeat)ShowGuide();}
            else if(e.Key==Key.F9)Toggle(code.GetLineIndexFromCharacterIndex(code.CaretIndex)+1);
            else if(e.Key==Key.F10 && paused)Run("step");
            else if(e.Key==Key.F5)Run(paused?(mod==ModifierKeys.Shift?"stop":"continue"):"run");
            else if(e.Key==Key.Enter && console.IsKeyboardFocusWithin)Run("console");
            else return code.IsKeyboardFocusWithin || console.IsKeyboardFocusWithin || id.IsKeyboardFocusWithin;
            e.Handled=true;return true;
        }
    }
}

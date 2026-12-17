using System;
using System.Collections.Generic;
using System.Reflection;
using System.Windows;
using System.Windows.Markup;
using System.Windows.Media;
using System.Windows.Media.Imaging;

namespace Svs.ModManager
{
    internal static class StudioTheme
    {
        private static readonly Assembly Assembly = typeof(StudioTheme).Assembly;
        private static Dictionary<string,BitmapSource> Images=new Dictionary<string,BitmapSource>(StringComparer.Ordinal);
        internal static bool HasCardArt {get{return Images.Count!=0;}}
        internal static void SetCardArt(Dictionary<string,BitmapSource> images) { Images=images; }

        private static BitmapSource Image(string name)
        {
            BitmapSource value;
            return Images.TryGetValue(name,out value)?value:null;
        }

        public static void Install(Application app)
        {
            EventManager.RegisterClassHandler(typeof(Window),FrameworkElement.LoadedEvent,new RoutedEventHandler(PrepareWindow));
            if(!SystemParameters.HighContrast){
                app.Resources[SystemColors.HighlightBrushKey]=new SolidColorBrush(Color.FromRgb(8,98,207));
                app.Resources[SystemColors.HighlightTextBrushKey]=Brushes.White;
            }
            using (var stream = Assembly.GetManifestResourceStream("StudioTheme.xaml"))
                app.Resources.MergedDictionaries.Add((ResourceDictionary)XamlReader.Load(stream));
        }

        static readonly Dictionary<object,object> original=new Dictionary<object,object>();
        internal static void ApplyMode(bool dark){
            var r=Application.Current.Resources;
            if(dark && original.Count!=0)return;
            if(!dark){
                foreach(var entry in original){
                    if(entry.Value==null)r.Remove(entry.Key);else r[entry.Key]=entry.Value;
                }
                original.Clear();
                return;
            }
            Action<object,System.Windows.Media.Brush> apply=(key,paint)=>{
                if(!original.ContainsKey(key))original[key]=r[key];
                paint.Freeze();r[key]=paint;
            };
            Func<string,Color> color=hex=>(Color)ColorConverter.ConvertFromString("#"+hex);
            Func<string,SolidColorBrush> paintFor=hex=>new SolidColorBrush(color(hex));
            apply("Ink",paintFor("F2F3F7"));
            apply("Muted",paintFor("B5BECD"));
            apply("Line",paintFor("3D434F"));
            apply("FieldLine",paintFor("636B7B"));
            apply("Accent",paintFor("83BAFF"));
            apply("ErrorInk",paintFor("FF91A0"));
            apply("MenuFocus",paintFor("8DC5FF"));
            apply("MenuCyan",paintFor("8DC5FF"));
            apply("MenuPaper",paintFor("242830"));
            apply("MenuRail",paintFor("1C1F26"));
            apply("MenuFooter",paintFor("20232B"));
            apply("MenuField",paintFor("2C303A"));
            apply("MenuHeader",paintFor("242830"));
            apply("MenuPrimary",paintFor("1765CC"));
            apply("MenuPortraitField",paintFor("283F60"));
            apply("MenuBackdrop",paintFor("15181E"));
            apply("MenuStage",paintFor("15181E"));
            apply("Hover",paintFor("343B47"));
            apply(SystemColors.WindowTextBrushKey,paintFor("F2F3F7"));apply(SystemColors.ControlTextBrushKey,paintFor("F2F3F7"));
            apply(SystemColors.WindowBrushKey,paintFor("2C303A"));apply(SystemColors.ControlBrushKey,paintFor("1C1F26"));
            apply(SystemColors.HighlightBrushKey,paintFor("1765CC"));apply(SystemColors.HighlightTextBrushKey,paintFor("FFFFFF"));
            apply(SystemColors.InactiveSelectionHighlightBrushKey,paintFor("283F60"));
            apply(SystemColors.InactiveSelectionHighlightTextBrushKey,paintFor("EEF2FF"));
        }
        static void PrepareWindow(object sender,RoutedEventArgs args){
            var window=sender as Window;
            if(window==null || args.OriginalSource!=window)return;
            StudioDisplays.Attach(window);
            if(window.Icon==null)EditorText.Brand(window);
            if(window.GetType()!=typeof(Window) && window.Style==null)window.Style=window.TryFindResource(typeof(Window)) as Style;
        }

        public static BitmapSource Hero(string menuKey)
        {
            return String.IsNullOrEmpty(menuKey) ? null : Image("Hero." + menuKey);
        }

        public static BitmapSource Stat(string label)
        {
            return label.Length <= 3 ? Image("Stat." + label) : null;
        }
    }
}

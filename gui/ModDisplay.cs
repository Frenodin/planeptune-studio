using System;
using System.Globalization;
using System.Collections.Generic;
using System.Linq;
using System.IO;
using System.Text;
using System.Threading;
using System.Windows;
using System.Windows.Controls;
using System.Windows.Automation;
using System.Windows.Media;
using System.Windows.Media.Imaging;
using System.Security.Cryptography;

namespace Svs.ModManager
{
    public sealed class ModSigner {
        public string author { get; set; }
        public string fingerprint { get; set; }
        public bool trusted { get; set; }
        public bool current { get; set; }
    }

    public class ModEntry
    {
        public string id { get; set; }
        public string version { get; set; }
        public string Number { get; private set; }
        public string Title { get; set; }

        public string[] code_paths { get; set; }
        internal static bool ConfirmCode(Window owner,IEnumerable<ModEntry> rows,bool install=false) {
            var review=rows.Where(r=>r.code_paths!=null && r.code_paths.Length!=0 &&
                (r.signature==null || !r.signature.trusted || !r.signature.current)).ToList();
            if(review.Count==0)return true;
            bool en=EditorText.English;
            var dialog=new Window {Owner=owner,Title=en?"Review executable files":"Проверка исполняемых файлов",
                WindowStartupLocation=WindowStartupLocation.CenterOwner,Width=630,Height=420,MinWidth=400,MinHeight=300,
                Background=owner.Background,Foreground=owner.Foreground,ShowInTaskbar=false};
            AutomationProperties.SetAutomationId(dialog,"ModCodeReview");
            var body=new DockPanel{Margin=new Thickness(18)};
            var heading=new TextBlock{FontSize=18,FontWeight=FontWeights.SemiBold,TextWrapping=TextWrapping.Wrap,
                Text=en?"Code from an unverified publisher":"Код от неподтверждённого издателя"};
            DockPanel.SetDock(heading,Dock.Top);body.Children.Add(heading);
            var info=new TextBlock{TextWrapping=TextWrapping.Wrap,Margin=new Thickness(0,8,0,12),
                Text=(install?(en?"These files can run when the game starts. ":"Эти файлы могут выполняться при запуске игры. "):
                    (en?"Adding files to the library does not run them. Once installed, they may run with the game. ":
                    "Добавление файлов в библиотеку не запускает код. После установки он может выполняться вместе с игрой. "))+
                    (en?"Continue only if you trust their source.":"Продолжайте, только если доверяете источнику.")};
            DockPanel.SetDock(info,Dock.Top);body.Children.Add(info);
            var buttons=new WrapPanel{HorizontalAlignment=HorizontalAlignment.Right,Margin=new Thickness(0,12,0,0)};
            var back=new Button{Content=en?"Cancel":"Отмена",MinWidth=104,IsCancel=true,IsDefault=true};
            var next=new Button{Content=en?"Continue":"Продолжить",MinWidth=128,Margin=new Thickness(8,0,0,0)};
            AutomationProperties.SetAutomationId(back,"CodeCancel");AutomationProperties.SetAutomationId(next,"CodeContinue");
            back.Click+=delegate{dialog.DialogResult=false;};next.Click+=delegate{dialog.DialogResult=true;};
            buttons.Children.Add(back);buttons.Children.Add(next);DockPanel.SetDock(buttons,Dock.Bottom);body.Children.Add(buttons);
            var details=String.Join("\n\n",review.Select(r=>r.id+"  "+r.version+"  ·  "+r.TrustLabel+"\n"+
                (r.signature==null?"":r.SignerName+"\nSHA-256 · "+r.signature.fingerprint+"\n")+String.Join("\n",r.code_paths)));
            body.Children.Add(new TextBox{Text=details,IsReadOnly=true,TextWrapping=TextWrapping.Wrap,VerticalScrollBarVisibility=ScrollBarVisibility.Auto});
            dialog.Content=body;dialog.Loaded+=delegate{back.Focus();};
            return dialog.ShowDialog()==true;
        }
        public ProfilePolicy policy {get;set;}
        public string ProfileTrustLabel {get{return policy==null || policy.state=="default"?TrustLabel:policy.Label;}}
        public ModSigner signature { get; set; }
        internal string CardAuthor;
        public string TrustLabel { get {
            if(signature==null)return EditorText.T("Без подписи");
            if(!signature.current)return EditorText.T("Вне срока");
            return EditorText.T(signature.trusted?"Ключ знаком":"Ключ неизвестен");
        }}
        public string SignerName { get {
            return signature==null || String.IsNullOrWhiteSpace(signature.author) ? "—" : signature.author;
        }}
        public string SignatureDetails { get {
            string label=EditorText.T("Автор в карточке")+" · "+(String.IsNullOrWhiteSpace(CardAuthor)?"—":CardAuthor);
            if(policy!=null)label=policy.Description+"\n"+label;
            if(signature==null)return label+"\n"+TrustLabel;
            return label+"\n"+EditorText.T("Подписал")+" · "+SignerName+"  ·  "+TrustLabel+"\nSHA-256 · "+signature.fingerprint;
        }}
        public string preview_sha { get; set; }
        public ImageSource Preview { get; private set; }
        public string Initial { get { return Preview!=null || String.IsNullOrEmpty(Title) ? "" : Title.Substring(0,1).ToUpperInvariant(); } }

        internal static string Hash(string id) {
            using(var h=SHA256.Create())return BitConverter.ToString(h.ComputeHash(Encoding.UTF8.GetBytes(id))).Replace("-","");
        }
        static string Custom(string store,string id) {
            return Path.Combine(store,"studio-icons",Hash(id)+".png");
        }
        internal static BitmapImage Load(string file,int limit=192) {
            using(var stream=File.OpenRead(file)) {
                if(stream.Length>16*1024*1024)throw new InvalidDataException("16 MB");
                var frame=BitmapFrame.Create(stream,BitmapCreateOptions.DelayCreation,BitmapCacheOption.None);
                int w=frame.PixelWidth,h=frame.PixelHeight;
                if(w<1 || h<1 || (long)w*h>40000000)throw new InvalidDataException(w+" × "+h);
                stream.Position=0;
                var img=new BitmapImage();
                img.BeginInit();
                img.StreamSource=stream;img.CacheOption=BitmapCacheOption.OnLoad;
                if(w>=h)img.DecodePixelWidth=Math.Min(limit,w);else img.DecodePixelHeight=Math.Min(limit,h);
                img.EndInit();img.Freeze();return img;
            }
        }
        internal static void Pictures(string store,ModEntry[] rows) {
            var cache=new Dictionary<string,BitmapImage>();
            foreach(var r in rows) {
                r.Preview=null;
                string file=Custom(store,r.id);
                if(!File.Exists(file)) {
                    if(r.preview_sha==null || r.preview_sha.Length!=64 || !r.preview_sha.All(Uri.IsHexDigit))continue;
                    file=Path.Combine(store,"objects",r.preview_sha);
                }
                BitmapImage img;
                if(!cache.TryGetValue(file,out img)) {
                    try { img=Load(file); } catch(Exception) { img=null; }
                    cache.Add(file,img);
                }
                r.Preview=img;
            }
        }
        internal static void SetPicture(string store,string id,string path) {
            string file=Custom(store,id);
            if(path==null){ if(File.Exists(file))File.Delete(file);return; }
            var image=Load(path);
            Directory.CreateDirectory(Path.GetDirectoryName(file));
            string tmp=file+"."+Guid.NewGuid().ToString("N");
            try {
                var png=new PngBitmapEncoder();
                png.Frames.Add(BitmapFrame.Create(image));
                using(var stream=File.Open(tmp,FileMode.CreateNew,FileAccess.Write))png.Save(stream);
                if(File.Exists(file))File.Replace(tmp,file,null);
                else File.Move(tmp,file);
            } finally { if(File.Exists(tmp))File.Delete(tmp); }
        }
        internal static bool Choose(Window window,string store,ModEntry row,bool reset) {
            if(row==null)return false;
            var picker=new Microsoft.Win32.OpenFileDialog{Filter="PNG, JPEG, BMP|*.png;*.jpg;*.jpeg;*.bmp"};
            if(!reset && picker.ShowDialog(window)!=true)return false;
            SetPicture(store,row.id,reset?null:picker.FileName);
            return true;
        }

        internal static string Name(FrameworkElement host, string id)
        {
            string key;
            switch(id) {
                case "local.svs.studio.lua": return "Planeptune Lua";
                case "local.svs.extender": key="ModsExt"; break;
                case "local.svs.heroes": key="ModsHeroes"; break;
                default: return id;
            }
            return (string)host.FindResource("Text."+key);
        }

        // The two counters identify a local mod and one release. Keep retired numbers reserved.
        internal static long Identify(string store, ModEntry[] rows, bool preview=false)
        {
            if (rows.Length == 0) return 0;
            long growth=0;
            foreach(var row in rows) row.Number = "—";
            try {
                string file = Path.Combine(store,"studio-numbers.tsv");
                using(var guard=new Mutex(false,@"Local\PlaneptuneStudio.LibraryNumbers")) {
                    try { if (!guard.WaitOne(1200)) return 0; } catch(AbandonedMutexException) {}
                    try {
                        var keys=File.Exists(file) ? File.ReadAllLines(file,Encoding.UTF8).ToList() : new List<string>();
                        int saved=keys.Count;
                        if(keys.Distinct(StringComparer.Ordinal).Count()!=saved)return 0;
                        var merged=keys.Concat(rows.OrderBy(r=>r.id,StringComparer.Ordinal).ThenBy(r=>r.version,StringComparer.Ordinal)
                            .Select(r=>r.id+"\t"+r.version)).Distinct(StringComparer.Ordinal).ToArray();
                        var groups=new Dictionary<string,int>(StringComparer.Ordinal);
                        var numbers=new Dictionary<string,string>(StringComparer.Ordinal);
                        var ids=new Dictionary<string,int>(StringComparer.Ordinal);
                        foreach(var key in merged) {
                            var pair=key.Split('\t');
                            if(pair.Length!=2 || pair.Any(String.IsNullOrWhiteSpace))return 0;
                            if(!groups.ContainsKey(pair[0])) {
                                ids.Add(pair[0],groups.Count+1);
                                groups.Add(pair[0],0);
                            }
                            int release=++groups[pair[0]];
                            numbers.Add(key,"#"+ids[pair[0]].ToString("D3")+"-"+release.ToString("D2"));
                        }
                        if(numbers.Count>saved) {
                            growth=merged.Skip(saved).Sum(key=>(long)Encoding.UTF8.GetByteCount(key)+Environment.NewLine.Length);
                            if(preview)return growth;
                            string tmp=file+"."+Guid.NewGuid().ToString("N");
                            try {
                                File.WriteAllLines(tmp,merged,new UTF8Encoding(false));
                                if(File.Exists(file)) File.Replace(tmp,file,null);
                                else File.Move(tmp,file);
                            } finally { if(File.Exists(tmp))File.Delete(tmp); }
                        }
                        foreach(var row in rows)row.Number=numbers[row.id+"\t"+row.version];
                    } finally { guard.ReleaseMutex(); }
                }
            } catch(IOException) {return 0;} catch(UnauthorizedAccessException) {return 0;}
            return growth;
        }
    }

    internal static class ModDisplay
    {
        static readonly string[] Ru = { "Б", "КБ", "МБ", "ГБ", "ТБ", "ПБ", "ЭБ" };
        static readonly string[] En = { "B", "KB", "MB", "GB", "TB", "PB", "EB" };
        internal static string Size(long bytes)
        {
            decimal size = bytes;
            int unit = 0;
            while (Math.Abs(size) >= 1024 && unit < Ru.Length - 1) { size /= 1024; unit++; }
            bool en = EditorText.English;
            return size.ToString("0.##", en ? CultureInfo.InvariantCulture : CultureInfo.GetCultureInfo("ru-RU"))
                + " " + (en ? En : Ru)[unit];
        }
        internal static string SizeText(string value)
        {
            long bytes;
            return long.TryParse(value, NumberStyles.None, CultureInfo.InvariantCulture, out bytes)
                ? Size(bytes) : value;
        }
    }
}

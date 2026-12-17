using System;
using System.IO;
using System.Linq;
using System.Collections.Generic;
using System.Diagnostics;
using System.Threading.Tasks;
using System.Web.Script.Serialization;
using System.Windows;
using System.Windows.Controls;

namespace Svs.ModManager {
    public sealed class LibraryProp {
        public string sha,cell,name;
        public int index,triangles,bones,actions;
        public long size;
        public static bool Valid(string key){
            return key!=null && System.Text.RegularExpressions.Regex.IsMatch(key,@"\A[a-f0-9]{64}\z");
        }
        public string Description {get{return name+" · "+triangles+" △";}}
        internal static LibraryProp[] Local(string folder){
            if(!Directory.Exists(folder))return new LibraryProp[0];
            var result=new List<LibraryProp>();
            foreach(string path in Directory.EnumerateFiles(folder,"*.json")){
                try{
                    if(new FileInfo(path).Length>4096)continue;
                    var row=new JavaScriptSerializer().Deserialize<LibraryProp>(File.ReadAllText(path));
                    if(row!=null && Valid(row.sha) && Path.GetFileNameWithoutExtension(path)==row.sha &&
                       row.name!=null && File.Exists(Path.ChangeExtension(path,"glb")))result.Add(row);
                }catch(IOException){}catch(ArgumentException){}catch(InvalidOperationException){}
            }
            return result.OrderBy(row=>row.name).ToArray();
        }
    }

    internal sealed partial class ModelPreview {
        private Task<T> PropCommand<T>(params string[] args){
            var start=EditorRuntime.Command(python,Path.Combine(Path.GetDirectoryName(script),"world_library.py"),
                String.Join(" ",args.Select(v=>StatusScreen.Argument(v))));
            return Task.Run(()=>{
                using(var process=Process.Start(start)){
                    var error=process.StandardError.ReadToEndAsync();
                    string text=process.StandardOutput.ReadToEnd();
                    process.WaitForExit();
                    if(process.ExitCode!=0)throw new IOException(error.Result.Trim().Split('\n').Last());
                    return new JavaScriptSerializer{MaxJsonLength=67108864}.Deserialize<T>(text);
                }
            });
        }
        private async Task<LibraryProp> PickProp(string folder,string current){
            var entries=await PropCommand<LibraryProp[]>(current);
            if(!window.IsVisible)return null;
            var panel=new DockPanel{Margin=new Thickness(12)};
            var search=new TextBox{Margin=new Thickness(0,0,0,8),ToolTip=WL("Имя, ID, участок","Name, ID, section")};
            DockPanel.SetDock(search,Dock.Top);panel.Children.Add(search);
            var ok=new Button{Content=WL("В библиотеку","Add to library"),IsDefault=true,Margin=new Thickness(0,8,0,0)};
            DockPanel.SetDock(ok,Dock.Bottom);panel.Children.Add(ok);
            var list=new ListBox{DisplayMemberPath="Description"};
            panel.Children.Add(list);
            var dialog=new Window{Owner=window,Content=panel,Width=740,Height=510,
                Title=WL("Объекты карты","Map objects")+" · "+Path.GetFileName(current),WindowStartupLocation=WindowStartupLocation.CenterOwner};
            Action filter=()=>{
                list.ItemsSource=entries.Where(r=>r.name.IndexOf(search.Text.Trim(),StringComparison.CurrentCultureIgnoreCase)>=0).ToArray();
                list.SelectedIndex=0;ok.IsEnabled=list.SelectedItem!=null;
            };
            search.TextChanged+=delegate{filter();};filter();
            ok.Click+=delegate{dialog.DialogResult=true;};
            list.MouseDoubleClick+=delegate{if(list.SelectedItem!=null)dialog.DialogResult=true;};
            dialog.Loaded+=delegate{search.Focus();};
            if(dialog.ShowDialog()!=true)return null;
            var row=(LibraryProp)list.SelectedItem;
            return await PropCommand<LibraryProp>(current,row.cell,row.index.ToString(),folder);
        }
    }
}

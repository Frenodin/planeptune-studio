using System;
using System.IO;
using System.Linq;
using System.Windows;
using System.Windows.Controls;
using Microsoft.Win32;

namespace Svs.ModManager {
    internal sealed class DeltaInfo {
        public string id {get;set;}
        public string base_sha256 {get;set;}
        public string target_sha256 {get;set;}
        public string from_version {get;set;}
        public string to_version {get;set;}
        public long patch_bytes {get;set;}
        public long archive_bytes {get;set;}
        public int changed_objects {get;set;}
        public string[] changed_paths {get;set;}
        public string[] removed_paths {get;set;}
    }

    internal sealed partial class ModLibrary {
        ComboBox DeltaFrom {get{return UI<ComboBox>("LibraryDeltaFrom");}}
        TextBox DeltaOutput {get{return UI<TextBox>("LibraryDeltaOutput");}}
        static string ReleaseKey(LibraryPackage p){
            // CLI components are unsigned 64-bit numbers, not System.Version's Int32.
            return String.Join(".",p.version.Split('.').Select(x=>x.PadLeft(20,'0')));
        }
        void CloseDelta(){
            UI<StackPanel>("LibraryDeltaForm").Visibility=Visibility.Collapsed;
            DeltaFrom.ItemsSource=null;
            DeltaOutput.Clear();
        }
        void DescribeDelta(TextBlock text,DeltaInfo update){
            var files=update.changed_paths.Select(path=>"Δ  "+path).Concat(update.removed_paths.Select(path=>"−  "+path)).ToArray();
            text.Text=Label("DeltaInfo",update.id,update.from_version,update.to_version,
                ModDisplay.Size(update.patch_bytes),ModDisplay.Size(update.archive_bytes),update.changed_objects);
            if(files.Length>0)text.Text+="\n"+String.Join("\n",files.Take(4))+(files.Length>4?"\n…":"");
            text.ToolTip="SHA-256   "+update.from_version+"   "+update.base_sha256+"\n"+
                "SHA-256   "+update.to_version+"   "+update.target_sha256+"\n"+String.Join("\n",files);
        }
        void SetupDelta(){
            On("LibraryDelta",delegate{
                var row=packages.SelectedItem as LibraryPackage;
                var panel=UI<StackPanel>("LibraryDeltaForm");
                if(panel.IsVisible || row==null){CloseDelta();return;}
                CloseFileForm();
                var earlier=current.packages.Where(p=>p.id==row.id && String.CompareOrdinal(ReleaseKey(p),ReleaseKey(row))<0)
                    .OrderByDescending(ReleaseKey,StringComparer.Ordinal).ToArray();
                UI<TextBlock>("LibraryDeltaHint").Text=earlier.Length==0?Label("DeltaMissing"):Label("DeltaHint",row.id,row.version);
                UI<DockPanel>("LibraryDeltaControls").Visibility=earlier.Length==0?Visibility.Collapsed:Visibility.Visible;
                DeltaFrom.ItemsSource=earlier;
                if(earlier.Length!=0)DeltaFrom.SelectedIndex=0;
                panel.Visibility=Visibility.Visible;panel.UpdateLayout();panel.BringIntoView();
            });
            DeltaFrom.SelectionChanged+=delegate{
                var from=DeltaFrom.SelectedItem as LibraryPackage;
                var to=packages.SelectedItem as LibraryPackage;
                if(from!=null && to!=null)DeltaOutput.Text=Path.Combine(exportParent,from.id+"-"+from.version+"-to-"+to.version+".svsdelta");
                Buttons();
            };
            DeltaOutput.TextChanged+=delegate{
                var result=UI<TextBlock>("LibraryDeltaResult");
                result.Text="";result.ToolTip=null;Buttons();
            };
            On("LibraryDeltaBrowse",delegate{
                var save=new SaveFileDialog{FileName="update.svsdelta",Filter="Planeptune Studio (*.svsdelta)|*.svsdelta",DefaultExt=".svsdelta"};
                if(save.ShowDialog(window)==true)DeltaOutput.Text=save.FileName;
            });
            On("LibraryDeltaBuild",async delegate{
                var from=DeltaFrom.SelectedItem as LibraryPackage;
                var to=packages.SelectedItem as LibraryPackage;
                if(from==null || to==null)return;
                await Perform("delta",null,"--output",DeltaOutput.Text.Trim().Trim('"'),from.sha256,to.sha256);
            });
        }
    }
}

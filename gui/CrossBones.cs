using System;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using System.Web.Script.Serialization;
using System.Windows;
using System.Windows.Controls;
using System.Windows.Data;
using System.Windows.Media;

namespace Svs.ModManager {
    internal sealed partial class CrossGame {
        sealed class BoneFile {
            public int version {get;set;}
            public string signature {get;set;}
            public Dictionary<string,string> changes {get;set;}
        }
        sealed class BoneRow {
            public int index {get;set;}
            public string source {get;set;}
            public int parent {get;set;}
            public string auto {get;set;}
            public string ParentName {get;set;}
            public string Assigned {get;set;}
            public string State {get;set;}
            public string Key;
        }
        sealed class Skeleton {
            public string signature {get;set;}
            public BoneRow[] rows {get;set;}
            public Dictionary<string,string> targets {get;set;}
            public string[] required {get;set;}
        }
        static bool HasBones(int game){
            return game>=1 && game<=5 || game>=8 && game<=10 || game>=14 && game<=17 || game==21;
        }
        static string BonePath(int game,string person,string form,int costume){
            var name=game+"-"+person+"-"+form+"-"+costume;
            if(name.Any(c=>!Char.IsLetterOrDigit(c) && c!='-' && c!='_'))throw new InvalidDataException("Skeleton ID");
            return Path.Combine(Path.GetDirectoryName(Path.GetFullPath(EditorText.Preference)),"BoneMaps",name+".json");
        }
        static BoneFile LoadBones(string file){
            if(!File.Exists(file))return null;
            if(new FileInfo(file).Length>65536)throw new InvalidDataException("Bone map size");
            var data=new JavaScriptSerializer().Deserialize<BoneFile>(File.ReadAllText(file));
            if(data==null || data.version!=1 || data.signature==null || data.signature.Length!=64 ||
               data.changes==null || data.changes.Count>512)throw new InvalidDataException("Bone map format");
            return data;
        }
        static BoneFile ReadBones(int game,string person,string form,int costume){
            if(!HasBones(game))return null;
            try{return LoadBones(BonePath(game,person,form,costume));}
            catch(Exception){throw new InvalidDataException(L("Откройте карту костей и заново сохраните назначения.","Reopen Bone mapping and save assignments again."));}
        }
        internal static bool EditBones(Window owner,string label,string json,string file){
            var serializer=new JavaScriptSerializer();
            var rig=serializer.Deserialize<Skeleton>(json);
            var rows=rig.rows;
            bool stale=false;
            BoneFile data=null;
            try{
                data=LoadBones(file);
                if(data!=null && (data.signature!=rig.signature || data.changes.Any(k=>
                   !rows.Any(r=>r.index.ToString()==k.Key) || k.Value!="" && !rig.targets.ContainsKey(k.Value))))stale=true;
            }catch(Exception){stale=true;}
            foreach(var r in rows){
                string key;
                r.Key=!stale && data!=null && data.changes.TryGetValue(r.index.ToString(),out key)?key:r.auto;
                r.ParentName=r.parent<0?"—":rows[r.parent].source+"  #"+r.parent;
            }
            var panel=new DockPanel{Margin=new Thickness(16)};
            var dialog=new Window{Owner=owner,Title=L("Карта костей","Bone mapping")+" · "+label,
                WindowStartupLocation=WindowStartupLocation.CenterOwner,Width=900,Height=670,MinWidth=650,MinHeight=440,
                Content=panel,Background=SystemColors.WindowBrush};
            var hint=new TextBlock{TextWrapping=TextWrapping.Wrap,Margin=new Thickness(0,0,0,10),Text=
                L("Выберите кость в таблице и назначьте ей узел SvS внизу. Звёздочкой отмечены обязательные узлы.",
                  "Select a bone, then assign its SvS target below. Required targets have an asterisk.")};
            DockPanel.SetDock(hint,Dock.Top);panel.Children.Add(hint);
            var buttons=new StackPanel{Orientation=Orientation.Horizontal,HorizontalAlignment=HorizontalAlignment.Right};
            DockPanel.SetDock(buttons,Dock.Bottom);panel.Children.Add(buttons);
            Func<string,Button> button=text=>{
                var b=new Button{Content=text,Padding=new Thickness(14,5,14,5),Margin=new Thickness(8,0,0,0)};
                buttons.Children.Add(b);return b;
            };
            var back=button(L("Назад","Back"));back.IsCancel=true;
            var reset=button(L("Вернуть автоназначения","Restore automatic"));
            var save=button(L("Сохранить","Save"));
            var status=new TextBlock{TextWrapping=TextWrapping.Wrap,Margin=new Thickness(0,8,0,10),MaxHeight=80};
            DockPanel.SetDock(status,Dock.Bottom);panel.Children.Add(status);
            var edit=new DockPanel{Margin=new Thickness(0,12,0,0)};
            DockPanel.SetDock(edit,Dock.Bottom);panel.Children.Add(edit);
            var source=new TextBlock{VerticalAlignment=VerticalAlignment.Center,Width=235,TextTrimming=TextTrimming.CharacterEllipsis};
            edit.Children.Add(source);
            var choices=rig.targets.Keys.OrderBy(k=>rig.targets[k]).ToList();choices.Insert(0,"");
            string inherit=L("По родителю","Inherit");
            var pick=new ComboBox{ItemsSource=choices.Select(k=>k==""?inherit:"Character1_"+rig.targets[k]+
                (rig.required.Contains(k)?" *":"")).ToArray(),Height=31,VerticalContentAlignment=VerticalAlignment.Center};
            edit.Children.Add(pick);
            var grid=new DataGrid{ItemsSource=rows,AutoGenerateColumns=false,IsReadOnly=true,CanUserAddRows=false,
                HeadersVisibility=DataGridHeadersVisibility.Column,SelectionMode=DataGridSelectionMode.Single,
                GridLinesVisibility=DataGridGridLinesVisibility.Horizontal,HorizontalGridLinesBrush=Brushes.Gainsboro,RowHeight=27};
            panel.Children.Add(grid);
            Action<string,string,double> column=(text,key,width)=>grid.Columns.Add(new DataGridTextColumn{
                Header=text,Binding=new Binding(key),Width=new DataGridLength(width,DataGridLengthUnitType.Star)});
            column("#","index",.35);column(L("Кость","Bone"),"source",1.3);
            column(L("Родитель","Parent"),"ParentName",1.4);column("SvS","Assigned",1.65);column(L("Статус","Status"),"State",.9);
            bool updating=false;
            Action refresh=()=>{
                updating=true;
                var duplicates=new HashSet<string>(rows.Where(r=>r.Key!="").GroupBy(r=>r.Key).Where(g=>g.Count()>1).Select(g=>g.Key));
                var missing=rig.required.Except(rows.Select(r=>r.Key)).Select(k=>rig.targets[k]).ToArray();
                foreach(var r in rows){
                    r.Assigned=r.Key==""?inherit:"Character1_"+rig.targets[r.Key];
                    r.State=duplicates.Contains(r.Key)?L("Конфликт","Conflict"):r.Key!=r.auto?L("Вручную","Manual"):r.Key==""?"—":L("Авто","Auto");
                }
                save.IsEnabled=duplicates.Count==0 && missing.Length==0;
                status.Foreground=save.IsEnabled && !stale?SystemColors.ControlTextBrush:Brushes.Firebrick;
                status.Text=(stale?L("Карта устарела или повреждена. Проверьте автоназначения. ","Stale or invalid map. Review automatic assignments. "):"")+
                    (duplicates.Count>0?L("Конфликт · ","Conflict · ")+String.Join(", ",duplicates.Select(k=>rig.targets[k]))+"  ":"")+
                    (missing.Length>0?L("Нужно назначить · ","Missing · ")+String.Join(", ",missing):"")+
                    (save.IsEnabled?L("Назначено ","Assigned ")+rows.Count(r=>r.Key!="")+" / "+rig.targets.Count+
                        L("   ·   Вручную ","   ·   Manual ")+rows.Count(r=>r.Key!=r.auto):"");
                var selected=grid.SelectedItem as BoneRow;
                grid.Items.Refresh();
                grid.SelectedItem=selected??rows.FirstOrDefault(r=>duplicates.Contains(r.Key))??rows.First();
                var current=(BoneRow)grid.SelectedItem;
                source.Text="#"+current.index+"  "+current.source+"   →";
                source.ToolTip=source.Text;pick.SelectedIndex=choices.IndexOf(current.Key);
                updating=false;
            };
            grid.SelectionChanged+=delegate{
                var row=grid.SelectedItem as BoneRow;
                if(updating || row==null)return;
                updating=true;source.Text="#"+row.index+"  "+row.source+"   →";source.ToolTip=source.Text;
                pick.SelectedIndex=choices.IndexOf(row.Key);updating=false;
            };
            pick.SelectionChanged+=delegate{
                if(updating || pick.SelectedIndex<0 || grid.SelectedItem==null)return;
                ((BoneRow)grid.SelectedItem).Key=choices[pick.SelectedIndex];refresh();
            };
            reset.Click+=delegate{foreach(var r in rows)r.Key=r.auto;refresh();};
            save.Click+=delegate{
                if(!save.IsEnabled)return;
                string temp=file+"."+Guid.NewGuid().ToString("N")+".tmp";
                try{
                    Directory.CreateDirectory(Path.GetDirectoryName(file));
                    var map=new BoneFile{version=1,signature=rig.signature,changes=rows.Where(r=>r.Key!=r.auto)
                        .ToDictionary(r=>r.index.ToString(),r=>r.Key)};
                    File.WriteAllText(temp,serializer.Serialize(map));
                    if(File.Exists(file))File.Replace(temp,file,null);else File.Move(temp,file);
                    dialog.DialogResult=true;
                }catch(Exception e){status.Foreground=Brushes.Firebrick;status.Text=e.Message;}
                finally{try{File.Delete(temp);}catch(IOException){}}
            };
            refresh();dialog.Loaded+=delegate{grid.ScrollIntoView(grid.SelectedItem);};
            return dialog.ShowDialog()==true;
        }
    }
}

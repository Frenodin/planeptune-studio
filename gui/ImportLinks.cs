using System;
using System.Collections.Generic;
using System.Linq;
using System.Diagnostics;
using System.IO;
using System.Reflection;
using System.Threading;
using System.Threading.Tasks;
using System.Web.Script.Serialization;
using System.Windows;
using System.Windows.Automation;
using System.Windows.Controls;
using System.Windows.Input;
using System.Windows.Markup;

namespace Svs.ModManager {
    internal sealed partial class CrossGame {
        sealed class MaterialSlot {
            public string name {get;set;}
            public int triangles {get;set;}
            public string[] images {get;set;}
        }

        async Task<MaterialSlot[]> ReadSlots(Row row,int game,CancellationToken cancel){
            bool special=game==4 && Row.NumberedAttachment(KeyPath(row)) || UnityGame(game) && row.Kind==Group.Models && !row.NodesOnly ||
                         game==13 && (row.Kind==Group.Models || row.UeKind=="Material" || row.UeKind=="MaterialInstanceConstant") ||
                         game==12 && !row.NodesOnly && KeyPath(row).EndsWith(".mdl") || (game>=8 && game<=11 || game==14) && row.Kind==Group.Models ||
                         game==20 && IsSpine(row) || game==21 && (KeyPath(row).EndsWith(".mdl") || KeyPath(row).EndsWith(".mdlx"));
            if(!special && (!(game<=5 || game>=15 && game<=17) || !KeyPath(row).EndsWith(".ism2")) || row.EmptyModel)
                return new MaterialSlot[0];
            return await ReadIndexed<MaterialSlot[]>(row,game,cancel,"donor_links.py");
        }

        async Task<T> ReadIndexed<T>(Row row,int game,CancellationToken cancel,string script,params string[] extra){
            var args=new[]{SourcePath(game),cli,game.ToString(),row.Archive,row.Name,row.Index}.Concat(extra);
            var start=EditorRuntime.Command(pythonExe,Path.Combine(Path.GetDirectoryName(gmrScript),script),
                String.Join(" ",args.Select(StatusScreen.Argument)));
            return await Task.Run(()=>{
                cancel.ThrowIfCancellationRequested();
                using(var child=Process.Start(start))
                using(cancel.Register(delegate{
                    try{if(!child.HasExited)child.Kill();}catch(InvalidOperationException){}catch(System.ComponentModel.Win32Exception){}
                })){
                    var errors=child.StandardError.ReadToEndAsync();
                    var output=child.StandardOutput.ReadToEnd();
                    child.WaitForExit();cancel.ThrowIfCancellationRequested();
                    if(child.ExitCode!=0)throw new InvalidDataException(errors.Result.Trim().Split('\n').LastOrDefault());
                    return new JavaScriptSerializer{MaxJsonLength=96*1024*1024}.Deserialize<T>(output);
                }
            },cancel);
        }

        enum RelationKind {All,Models,Forms,Materials,Textures,Items,Modules,Motion,Sound,Tables}
        static string Caption(RelationKind category){
            switch(category){
                case RelationKind.Models:return GroupName(Group.Models);
                case RelationKind.Forms:return "HDD / NEXT";
                case RelationKind.Materials:return L("Материалы","Materials");
                case RelationKind.Textures:return GroupName(Group.Textures);
                case RelationKind.Items:return GroupName(Group.Items);
                case RelationKind.Modules:return GroupName(Group.Processors);
                case RelationKind.Motion:return GroupName(Group.Animations);
                case RelationKind.Sound:return GroupName(Group.Audio);
                case RelationKind.Tables:return GroupName(Group.Tables);
                default:return L("Все связи","All links");
            }
        }
        sealed class Related {
            internal Row Record;
            internal RelationKind Kind;
            internal string Reason,Slot;
            internal bool Inferred;
            public string Title {get;set;}
            public string Path {get{return Record.Name;}}
            public string Number {get{return Record.Index;}}
            public string Size {get{return Record.Size;}}
            public string Archive {get{return Record.Archive;}}
            public string Confidence {get{return Inferred?L("Предположение","Inferred"):L("Подтверждено","Confirmed");}}
            internal bool Match(string text){
                int numeric;
                if(Int32.TryParse(text.TrimStart('#'),out numeric))
                    return Number==numeric.ToString() || System.Text.RegularExpressions.Regex.IsMatch(Title,"#"+numeric+@"(?!\d)");
                return text.Length==0 || new[]{Title,Path,Archive,Record.Id}.Any(s=>
                    s!=null && s.IndexOf(text,StringComparison.OrdinalIgnoreCase)>=0);
            }
        }
        sealed class RelatedGroup {
            internal RelationKind Kind;
            public string Caption {get;set;}
        }
        static string KeyPath(Row row){return row.Name.Split('#')[0].Replace('\\','/').ToLowerInvariant();}
        static string AssetFolder(string path){
            int pos=path.LastIndexOf('/');
            return pos<0?"":path.Substring(0,pos+1);
        }

        sealed class Relations {
            readonly Row source;
            readonly int game;
            readonly List<Related> result=new List<Related>();
            readonly HashSet<Tuple<Row,RelationKind,string,string>> seen=new HashSet<Tuple<Row,RelationKind,string,string>>();
            readonly Dictionary<string,string> textureSets=new Dictionary<string,string>(StringComparer.OrdinalIgnoreCase);
            readonly HashSet<string> portraits=new HashSet<string>(StringComparer.OrdinalIgnoreCase);
            readonly HashSet<string> owners=new HashSet<string>();
            readonly HashSet<string> folders=new HashSet<string>();
            readonly Dictionary<string,string> tables=new Dictionary<string,string>();
            readonly string path,folder;
            readonly string playerTable,itemTable;
            internal Relations(Row origin,int number){
                source=origin;game=number;
                path=KeyPath(source);folder=AssetFolder(path);
                int sub=path.IndexOf("/texture/",StringComparison.Ordinal);
                if(sub<0)sub=path.IndexOf("/motion/",StringComparison.Ordinal);
                if(sub<0)sub=path.IndexOf("/sound/",StringComparison.Ordinal);
                if(sub>=0)folder=path.Substring(0,sub+1);
                string db=game==4?"database_en/db":"database/st";
                playerTable=db+"charaplayer.gbin";
                itemTable=db+"item.gbin";
                if(folder.Length>0)folders.Add(folder);
                foreach(var link in source.Links??new ModelLink[0]){
                    owners.Add(link.player);
                    if(link.textureRoot!=null)textureSets[link.textureRoot]=link.Label;
                    if(link.portrait!=null)portraits.Add(link.portrait);
                }
                if(owners.Count>0 && game<=5){
                    tables[playerTable]=L("Таблица персонажей","Character table");
                    tables[itemTable]=L("Таблица предметов","Item table");
                }
            }
            void Add(Row row,RelationKind kind,string title,string reason,bool inferred=false,string slot=null){
                if(seen.Add(Tuple.Create(row,kind,title,slot)))
                    result.Add(new Related{Record=row,Kind=kind,Title=title,Reason=reason,Inferred=inferred,Slot=slot});
            }
            void Equipment(Row row,ModelLink link){
                bool body=link.kind=="body";
                var kind=body?(link.slot=="normal"?RelationKind.Models:RelationKind.Forms):
                    link.kind=="processor"?RelationKind.Modules:RelationKind.Items;
                string proof=game<=5?playerTable+" #"+link.player+(link.id>0?" → "+itemTable+" #"+link.id:""):
                    L("Каталог комплектов","Outfit index")+" · #"+link.player+" · "+link.path;
                // Some adapters infer equipment from a model code embedded in its filename.
                bool guess=!body && (game==8 || game==9 || game==10 || game==13);
                if(guess)proof=L("Совпадает код модели в имени · ","Model code in filename · ")+link.path;
                Add(row,kind,link.Label,proof,guess);
                if(body){
                    string parent=AssetFolder(KeyPath(row));
                    if(parent.Length>0 && parent.StartsWith("model/chara/",StringComparison.Ordinal))folders.Add(parent);
                    if(link.portrait!=null)portraits.Add(link.portrait);
                    if(link.id>0)Add(row,RelationKind.Items,link.title+" #"+link.id+" · "+(link.slot=="normal"?L("Обычная форма","Base form"):link.slot.ToUpperInvariant()),proof);
                }
            }
            void Neighbour(Row row,string key,MaterialSlot[] materials){
                if(row==source)return;
                string table;
                if(!row.Dlc && tables.TryGetValue(key,out table)){
                    Add(row,RelationKind.Tables,table,playerTable+" → "+itemTable);
                    return;
                }
                if(!row.Dlc && portraits.Contains(key)){
                    Add(row,RelationKind.Textures,L("Портрет","Portrait")+" · "+row.Name,
                        (game<=5?playerTable:L("Каталог персонажей","Character index"))+" · "+key);
                    return;
                }
                if(row.Dlc!=source.Dlc || row.Dlc && row.Archive!=source.Archive)return;
                if(folder.Length==0)return;
                string root=folders.FirstOrDefault(x=>key.StartsWith(x,StringComparison.Ordinal));
                if(root==null)return;
                string file=Path.GetFileName(key);
                string under=key.Substring(root.Length);
                string reason=L("Общая папка модели · ","Shared model folder · ")+root;
                if(row.Kind==Group.Audio && (under.StartsWith("sound/") || under.StartsWith("voice/"))){
                    Add(row,RelationKind.Sound,under,reason,true);return;
                }
                if(row.Kind==Group.Animations && (under.StartsWith("motion/") || under.StartsWith("mot/") || under=="face.anm")){
                    Add(row,RelationKind.Motion,under,reason,true);return;
                }
                if(row.Kind==Group.Models && row.Links==null && AssetFolder(key)==root && root.StartsWith("model/")){
                    Add(row,RelationKind.Models,file,reason,true);return;
                }
                if(row.Kind!=Group.Textures && !under.StartsWith("texture/"))return;
                string set;
                bool known=textureSets.TryGetValue(AssetFolder(key),out set) || textureSets.TryGetValue(key,out set);
                bool attached=false;
                if(root==folder){
                    foreach(var material in materials){
                        var original=material.images.FirstOrDefault(n=>n==file || Path.ChangeExtension(n,".tid")==file);
                        bool exact=original!=null && original==file && known;
                        if(original==null && material.name+"_c.tid"!=file)continue;
                        var proof="ISM2 · "+material.name+" → "+(original??L("по имени","by name"))+
                            (exact?"":" → "+file)+(known?" · "+set:" · "+reason);
                        Add(row,RelationKind.Textures,material.name+" · "+under,proof,!exact,material.name);
                        attached=true;
                    }
                }
                if(!attached)Add(row,RelationKind.Textures,under,
                    known?set+" · "+L("Папка набора текстур","Texture set folder"):reason,true);
            }
            internal List<Related> Build(Row[] all,MaterialSlot[] materials,CancellationToken cancel){
                foreach(var slot in materials){
                    string proof="ISM2 · "+slot.name+" · "+slot.triangles+L(" треугольников"," triangles");
                    if(slot.images.Length!=0)proof+=" · "+String.Join(", ",slot.images);
                    Add(source,RelationKind.Materials,slot.name,proof,false,slot.name);
                }
                foreach(var row in all){
                    if(row.Links==null)continue;
                    cancel.ThrowIfCancellationRequested();
                    foreach(var link in row.Links){
                        if(owners.Contains(link.player))Equipment(row,link);
                        else if(!source.Dlc && (link.portrait==path || (!String.IsNullOrEmpty(link.textureRoot) &&
                            (path==link.textureRoot || path.StartsWith(link.textureRoot,StringComparison.OrdinalIgnoreCase))))){
                            Add(row,RelationKind.Models,link.Label,L("Ссылка на портрет или набор текстур · ","Portrait or texture set reference · ")+
                                (link.portrait==path?link.portrait:link.textureRoot),link.portrait!=path);
                        }else if(row!=source && !source.Dlc && folder.Length>0 && AssetFolder(KeyPath(row))==folder && folder.StartsWith("model/")){
                            Add(row,RelationKind.Models,link.Label,L("Общая папка модели · ","Shared model folder · ")+folder,true);
                        }
                    }
                }
                foreach(var row in all){
                    cancel.ThrowIfCancellationRequested();
                    Neighbour(row,KeyPath(row),materials);
                }
                return result.OrderBy(x=>x.Inferred).ThenBy(x=>x.Kind).ThenBy(x=>x.Title,StringComparer.CurrentCultureIgnoreCase).ToList();
            }
        }

        void ShowLinks(){
            var origin=list.SelectedItem as Row;
            if(origin==null || current==null || sourceRows!=null || rows==null)return;
            try{
                timer.Stop();
                var target=new LinksDialog(this,origin).Choose();
                if(target==null)return;
                Remember(true);
                var record=target.Record;
                Restore(new ViewState{Game=title.SelectedIndex,Scope=scopeAvailable?(record.Dlc?2:1):0,Archive=record.Archive,
                    Query=record.Id,Id=record.Id,Path=record.Name});
                if(list.SelectedItem!=record)throw new InvalidOperationException(L("Связанная запись недоступна.","Related record unavailable."));
                Fact(L("Открыто по связи","Opened via"),target.Title+" · "+target.Reason);
                info.Text=target.Title+"   ·   "+target.Confidence+"   ·   "+target.Reason;
            }catch(Exception e){info.Text=e.GetBaseException().Message;}
        }

        sealed class LinksDialog {
            readonly CrossGame owner;
            readonly Window dialog;
            readonly Row source;
            readonly int game;
            readonly CancellationTokenSource stop=new CancellationTokenSource();
            readonly ListBox groups;
            readonly ListView entries;
            readonly ComboBox confidence;
            readonly TextBox search;
            readonly Button follow;
            readonly TextBlock status;
            List<Related> links;
            Related selected;
            string warning="",material;
            T UI<T>(string id) where T:FrameworkElement{return (T)dialog.FindName("Links"+id);}
            internal LinksDialog(CrossGame host,Row origin){
                owner=host;source=origin;game=owner.title.SelectedIndex+1;
                using(var stream=Assembly.GetExecutingAssembly().GetManifestResourceStream("ImportLinks.xaml"))
                    dialog=(Window)XamlReader.Load(stream);
                dialog.Owner=host.w;
                dialog.MaxWidth=SystemParameters.WorkArea.Width;dialog.MaxHeight=SystemParameters.WorkArea.Height;
                dialog.Title=L("Связанные файлы","Related files");
                UI<TextBlock>("Title").Text=source.ModelLabel??source.Hero??source.Name;
                UI<TextBlock>("Origin").Text=host.title.SelectedItem+"   ·   "+source.Name+"   ·   "+source.Id+"   ·   "+source.Size;
                groups=UI<ListBox>("Groups");entries=UI<ListView>("Rows");search=UI<TextBox>("Search");
                confidence=UI<ComboBox>("Confidence");follow=UI<Button>("Open");status=UI<TextBlock>("Status");
                UI<Button>("Back").Content=L("← Назад","← Back");
                UI<Button>("Copy").Content=L("Копировать ID","Copy ID");
                UI<TextBlock>("Label").Text=L("Имя, путь или ID","Name, path or ID");
                AutomationProperties.SetName(search,UI<TextBlock>("Label").Text);
                AutomationProperties.SetName(entries,dialog.Title);
                AutomationProperties.SetName(groups,L("Категории","Categories"));
                AutomationProperties.SetName(confidence,L("Основание связи","Link evidence"));
                confidence.ItemsSource=new[]{L("Все связи","All links"),L("Подтверждённые","Confirmed"),L("Предположения","Inferred")};
                confidence.SelectedIndex=0;
                var columns=((GridView)entries.View).Columns;
                columns[0].Header=L("Ресурс","Asset");columns[1].Header=L("Связь","Link");
                columns[3].Header=L("Размер","Size");columns[4].Header=L("Архив","Archive");
                groups.SelectionChanged+=delegate{material=null;Filter();};
                UI<Button>("Back").Click+=delegate{dialog.DialogResult=false;};
                search.TextChanged+=delegate{Filter();};
                confidence.SelectionChanged+=delegate{Filter();};
                entries.SelectionChanged+=delegate{Describe();};
                follow.Click+=delegate{Open();};
                UI<Button>("Copy").Click+=delegate{
                    if(selected==null)return;
                    try{Clipboard.SetText(selected.Record.Id);status.Text=L("Скопировано · ","Copied · ")+selected.Record.Id;}
                    catch(System.Runtime.InteropServices.ExternalException ex){status.Text=ex.Message;}
                };
                entries.MouseDoubleClick+=delegate(object sender,MouseButtonEventArgs e){
                    if(e.ChangedButton==MouseButton.Left && ItemsControl.ContainerFromElement(entries,e.OriginalSource as DependencyObject) is ListViewItem)Open();
                };
                entries.PreviewKeyDown+=delegate(object sender,KeyEventArgs e){
                    if(e.Key==Key.Enter){e.Handled=true;Open();}
                };
                dialog.Closed+=delegate{stop.Cancel();};
                dialog.Loaded+=async delegate{await Load();};
            }
            internal Related Choose(){
                using(stop)return dialog.ShowDialog()==true?selected:null;
            }
            async Task Load(){
                var token=stop.Token;
                var all=owner.rows;
                status.Text=L("Проверка ссылок…","Checking links…");
                try{
                    MaterialSlot[] slots;
                    try{slots=await owner.ReadSlots(source,game,token);}
                    catch(Exception ex){
                        if(token.IsCancellationRequested)return;
                        slots=new MaterialSlot[0];
                        warning=L("Материалы не прочитаны · ","Could not read materials · ")+ex.GetBaseException().Message;
                    }
                    token.ThrowIfCancellationRequested();
                    links=await Task.Run(()=>new Relations(source,game).Build(all,slots,token),token);
                    if(token.IsCancellationRequested)return;
                    groups.ItemsSource=Enum.GetValues(typeof(RelationKind)).Cast<RelationKind>()
                        .Select(k=>new{kind=k,count=links.Count(x=>k==RelationKind.All || k==x.Kind)})
                        .Where(x=>x.kind==RelationKind.All || x.count>0)
                        .Select(x=>new RelatedGroup{Kind=x.kind,Caption=Caption(x.kind)+"   "+x.count}).ToArray();
                    groups.SelectedIndex=0;
                    search.Focus();
                }catch(Exception e){if(!token.IsCancellationRequested)status.Text=e.GetBaseException().Message;}
            }
            void Filter(){
                if(links==null || groups.SelectedItem==null)return;
                var kind=((RelatedGroup)groups.SelectedItem).Kind;
                string q=search.Text.Trim();
                var view=links.Where(x=>(kind==RelationKind.All || x.Kind==kind) &&
                    (material==null || x.Slot==material) && (confidence.SelectedIndex==0 || x.Inferred==(confidence.SelectedIndex==2)) &&
                    x.Match(q)).ToList();
                entries.ItemsSource=view;
                entries.SelectedIndex=view.Count==0?-1:0;
                if(entries.SelectedItem!=null)entries.ScrollIntoView(entries.SelectedItem);
                Describe();
                status.Text=warning!=""?warning:links.Count==0?L("Для этого ресурса связи не найдены.","No links found for this asset."):
                    (material==null?"":material+"  ·  ")+view.Count+" / "+links.Count+"   ·   "+L("Подтверждено ","Confirmed ")+
                    view.Count(x=>!x.Inferred)+"   ·   "+L("Предположений ","Inferred ")+view.Count(x=>x.Inferred);
                status.ToolTip=status.Text;
            }
            void Describe(){
                selected=entries.SelectedItem as Related;
                bool embedded=selected!=null && selected.Kind==RelationKind.Materials;
                bool canFollow=embedded && links.Any(x=>x.Kind==RelationKind.Textures && x.Slot==selected.Slot);
                follow.Content=embedded?L("Показать текстуры","Show textures"):L("Перейти к файлу","Go to file");
                follow.IsEnabled=selected!=null && (!embedded || canFollow);
                UI<Button>("Copy").IsEnabled=selected!=null;
                UI<TextBlock>("Name").Text=selected==null?"":Caption(selected.Kind)+"   ·   "+selected.Title;
                UI<TextBlock>("File").Text=selected==null?"":selected.Record.Id+"   ·   "+selected.Archive+"   ·   "+selected.Size+
                    (embedded?L(" (весь файл модели)"," (entire model file)"):"")+"\n"+selected.Path;
                UI<TextBlock>("Source").Text=selected==null?"":selected.Confidence+"   ·   "+selected.Reason+
                    (embedded&&!canFollow?L("   ·   Связанные текстуры не найдены","   ·   No matching textures"):"");
            }
            void Open(){
                if(!follow.IsEnabled || selected==null)return;
                if(selected.Kind==RelationKind.Materials){
                    string slot=selected.Slot;
                    search.Clear();confidence.SelectedIndex=0;
                    groups.SelectedItem=groups.Items.Cast<RelatedGroup>().First(x=>x.Kind==RelationKind.Textures);
                    material=slot;Filter();return;
                }
                dialog.DialogResult=true;
            }
        }
    }
}

using System;
using System.Collections.Generic;
using System.Linq;
using System.IO;
using System.Diagnostics;
using System.Text;
using System.Threading;
using System.Threading.Tasks;
using System.Web.Script.Serialization;
using System.Windows;
using System.Windows.Controls;

namespace Svs.ModManager {
    internal sealed partial class CrossGame {
        Dictionary<string,string> extraFolders;
        string globalId;
        string SourcePath(int n){
            return ResolveSource(n,preferences,gmrScript,ref extraFolders);
        }
        internal static string ResolveSource(int n,ManagerPreferences preferences,string gmrScript,ref Dictionary<string,string> extraFolders){
            string key="Rb"+n,configured=preferences.Get(key);
            if(!String.IsNullOrWhiteSpace(configured))return configured;
            if(extraFolders==null){
                var path=Path.GetFullPath(Path.Combine(Path.GetDirectoryName(gmrScript),"../../../Межигровой импорт/Источники поиска.json"));
                extraFolders=File.Exists(path)?new JavaScriptSerializer().Deserialize<Dictionary<string,string>>(File.ReadAllText(path)):new Dictionary<string,string>();
            }
            return extraFolders.TryGetValue(key,out configured)?configured:null;
        }
        internal sealed class SearchHit {
            internal CatalogRecord record;
            internal int source;
            public string Product {get;set;}
            public string File {get;set;}
            public string Path {get;set;}
            public string Id {get;set;}
            public string Summary {get{return Product+"   ·   "+File;}}
        }
        sealed class Quiet:IProgress<Tuple<int,int,string>> {public void Report(Tuple<int,int,string> entry){}}
        internal sealed class Found {
            internal List<SearchHit> entries=new List<SearchHit>();
            public int total,scanned;
        }
        private sealed class Page {
            public int total {get;set;}
            public int scanned {get;set;}
            public string[][] hits {get;set;}
        }
        private Found SearchIndex(int g,string folder,string product,string query,bool numeric,CancellationToken cancel){
            var file=IndexFile(g-1);
            if(refreshIndex || !File.Exists(file) || query.Length==0 || query.Length>512 || query.IndexOf('"')>=0)return null;
            try{
                Validate(folder,g-1);
                var stamp=Stamp(folder,cli,Path.GetDirectoryName(gmrScript),cancel);
                if(stamp==null)return null;
                var args="resource-search "+StatusScreen.Argument(file)+" "+stamp+(numeric?" id ":" text ")+StatusScreen.Argument(query);
                var start=new ProcessStartInfo(cli,args){
                    UseShellExecute=false,CreateNoWindow=true,RedirectStandardOutput=true,RedirectStandardError=true,
                    StandardOutputEncoding=Encoding.UTF8,StandardErrorEncoding=Encoding.UTF8
                };
                using(var p=Process.Start(start))
                using(cancel.Register(delegate{try{if(!p.HasExited)p.Kill();}catch(InvalidOperationException){}catch(System.ComponentModel.Win32Exception){}})){
                    var errors=p.StandardError.ReadToEndAsync();
                    var text=p.StandardOutput.ReadToEnd();
                    p.WaitForExit();cancel.ThrowIfCancellationRequested();
                    if(p.ExitCode!=0)return null;
                    var page=new JavaScriptSerializer{MaxJsonLength=16*1024*1024}.Deserialize<Page>(text);
                    if(page==null || page.hits==null || page.hits.Length!=Math.Min(200,page.total) || page.total>page.scanned)return null;
                    var found=new Found{scanned=page.scanned,total=page.total};
                    foreach(var h in page.hits){
                        if(h==null || h.Length!=3)return null;
                        found.entries.Add(new SearchHit{source=g,Product=product,File=h[0],Path=h[1],Id=h[2]});
                    }
                    Interlocked.Increment(ref reusedIndexes);
                    return found;
                }
            }catch(IOException){}catch(UnauthorizedAccessException){}catch(System.ComponentModel.Win32Exception){}
             catch(ArgumentException){}catch(InvalidOperationException){}
            return null;
        }
        internal Found FindAll(int g,string product,string term,CatalogRecord[] records,CancellationToken cancel){
            var batch=new Found();
            string clean=term.Trim().Replace('\\','/');
            int number;
            bool numeric=Int32.TryParse(clean.TrimStart('#'),out number);
            Func<string,bool> match=s=>s!=null && s.IndexOf(clean,StringComparison.OrdinalIgnoreCase)>=0;
            if(g==0){
                foreach(var r in records){
                    cancel.ThrowIfCancellationRequested();batch.scanned++;
                    if(!(numeric?r.id==number:match(r.name)||match(r.en)||match(r.jp)||match(r.kind)||match(r.Category)||
                        (r.aliases??new string[0]).Any(match)||new[]{r.source,r.prefab}.Concat(r.prefabVariants??new GameAsset[0])
                            .Any(a=>a!=null && (match(a.asset)||match(a.bundle)||match(a.pathID)))))continue;
                    if(batch.total++<200)batch.entries.Add(new SearchHit{record=r,Product=product,File=r.Description,Path=r.source.asset,Id=r.kind+"/"+r.id});
                }
            }else{
                string folder=SourcePath(g);
                if(String.IsNullOrEmpty(folder))throw new DirectoryNotFoundException(L("Путь не задан","Path not set"));
                var direct=g==VitaIndex+1?null:SearchIndex(g,Path.GetFullPath(folder),product,numeric?number.ToString():clean,numeric,cancel);
                if(direct!=null)return direct;
                var entries=ReadIndex(Path.GetFullPath(folder),g-1,cancel,new Quiet());
                string idText=numeric?number.ToString():null;
                if(!numeric && entries.Length>0 && entries[0].Role==null)ClassifyRows(entries,g-1,cancel);
                foreach(var row in entries){
                    cancel.ThrowIfCancellationRequested();batch.scanned++;
                    if(!(numeric?row.Index==idText:match(row.Name)||match(row.Id)||match(row.Archive)||match(row.Hero)||match(row.Role)||match(row.ModelSearch)))continue;
                    if(batch.total++<200)batch.entries.Add(new SearchHit{source=g,Product=product,File=row.Name,Path=row.Archive,Id=row.Id});
                }
            }
            return batch;
        }
        internal void GoToHit(SearchHit hit){
            globalId=hit.Id;
            query.Text=hit.Id;
            if(title.SelectedIndex!=hit.source-1)title.SelectedIndex=hit.source-1;
            Show();
        }
        internal SearchHit SearchEverywhere(Window owner,CatalogRecord[] records,string initial){
            var root=new DockPanel{Margin=new Thickness(12)};
            var win=new Window{Owner=owner,Content=root,Title=L("Поиск по играм","Search games"),Width=980,Height=670,
                MinWidth=640,MinHeight=400,WindowStartupLocation=WindowStartupLocation.CenterOwner};
            var top=new DockPanel{Margin=new Thickness(0,0,0,8)};
            DockPanel.SetDock(top,Dock.Top);root.Children.Add(top);
            var products=new[]{"SvS · PC"}.Concat(title.Items.Cast<string>()).ToArray();
            var sources=new ComboBox{ItemsSource=new[]{L("Все игры","All games")}.Concat(products).ToArray(),SelectedIndex=0,Width=224};
            var find=new Button{Content=L("Найти","Search"),IsDefault=true,Margin=new Thickness(8,0,0,0)};
            var stop=new Button{Content=L("Стоп","Stop"),IsEnabled=false,Margin=new Thickness(8,0,0,0)};
            DockPanel.SetDock(stop,Dock.Right);DockPanel.SetDock(find,Dock.Right);
            var rebuild=new CheckBox{Content=L("Обновить индекс","Rebuild index"),VerticalAlignment=VerticalAlignment.Center,Margin=new Thickness(8,0,0,0)};
            DockPanel.SetDock(rebuild,Dock.Right);top.Children.Add(rebuild);
            var term=new TextBox{Text=initial,Margin=new Thickness(8,0,0,0)};
            top.Children.Add(sources);top.Children.Add(stop);top.Children.Add(find);top.Children.Add(term);
            var bottom=new DockPanel{Margin=new Thickness(0,8,0,0)};
            DockPanel.SetDock(bottom,Dock.Bottom);root.Children.Add(bottom);
            var open=new Button{Content=L("Перейти","Open"),IsEnabled=false};
            var copy=new Button{Content=L("Копировать ID","Copy ID"),IsEnabled=false,Margin=new Thickness(8,0,8,0)};
            DockPanel.SetDock(open,Dock.Right);DockPanel.SetDock(copy,Dock.Right);
            bottom.Children.Add(open);bottom.Children.Add(copy);
            var details=new TextBlock{TextWrapping=TextWrapping.Wrap,MaxHeight=80,TextTrimming=TextTrimming.CharacterEllipsis};
            bottom.Children.Add(details);
            var status=new TextBlock{Text=L("Имя, ID, тип, архив или путь. До 200 результатов от каждой игры.","Name, ID, type, archive or path. Up to 200 hits per game."),TextWrapping=TextWrapping.Wrap,Margin=new Thickness(0,4,0,6)};
            DockPanel.SetDock(status,Dock.Top);root.Children.Add(status);
            var errors=new TextBox{IsReadOnly=true,MaxHeight=84,TextWrapping=TextWrapping.Wrap,VerticalScrollBarVisibility=ScrollBarVisibility.Auto,Visibility=Visibility.Collapsed};
            DockPanel.SetDock(errors,Dock.Bottom);root.Children.Add(errors);
            var matches=new ListBox{DisplayMemberPath="Summary"};
            root.Children.Add(matches);
            SearchHit result=null;
            matches.SelectionChanged+=delegate{
                var row=matches.SelectedItem as SearchHit;
                details.Text=row==null?"":row.Path+"\n"+row.Id;
                open.IsEnabled=copy.IsEnabled=row!=null;
            };
            matches.MouseDoubleClick+=delegate{if(matches.SelectedItem!=null)win.DialogResult=true;};
            open.Click+=delegate{if(matches.SelectedItem!=null)win.DialogResult=true;};
            copy.Click+=delegate{try{Clipboard.SetText(((SearchHit)matches.SelectedItem).Id);}catch(Exception ex){status.Text=ex.Message;}};
            RowActions.Bind(matches,open,copy);
            CancellationTokenSource request=null;
            stop.Click+=delegate{if(request!=null)request.Cancel();};
            win.Closed+=delegate{if(request!=null)request.Cancel();};
            find.Click+=async delegate{
                if(request!=null || String.IsNullOrWhiteSpace(term.Text))return;
                string q=term.Text.Trim();
                find.IsEnabled=term.IsEnabled=sources.IsEnabled=false;stop.IsEnabled=true;
                matches.Items.Clear();errors.Clear();errors.Visibility=Visibility.Collapsed;
                request=new CancellationTokenSource();
                var token=request.Token;
                refreshIndex=rebuild.IsChecked==true;rebuild.IsEnabled=false;reusedIndexes=0;
                int total=0,count=0,ok=0;
                try{
                    int selected=sources.SelectedIndex-1;
                    foreach(int n in selected<0?Enumerable.Range(0,products.Length):new[]{selected}){
                        status.Text=products[n]+"   ·   "+total;
                        try{
                            var found=await Task.Run(()=>FindAll(n,products[n],q,records,token));
                            token.ThrowIfCancellationRequested();
                            count+=found.scanned;total+=found.total;ok++;
                            foreach(var hit in found.entries)matches.Items.Add(hit);
                            if(matches.SelectedIndex<0 && matches.Items.Count!=0)matches.SelectedIndex=0;
                        }catch(OperationCanceledException){throw;}
                        catch(Exception ex){
                            token.ThrowIfCancellationRequested();
                            errors.Visibility=Visibility.Visible;errors.AppendText(products[n]+"   ·   "+ex.GetBaseException().Message+"\n");
                        }
                    }
                    status.Text=L("Игр: ","Games: ")+ok+L("   ·   проверено: ","   ·   scanned: ")+count+
                        L("   ·   показано: ","   ·   shown: ")+matches.Items.Count+" / "+total+L("   ·   из индекса: ","   ·   reused indexes: ")+reusedIndexes;
                }catch(OperationCanceledException){status.Text=L("Остановлено","Stopped");}
                finally{refreshIndex=false;rebuild.IsEnabled=true;rebuild.IsChecked=false;request.Dispose();request=null;find.IsEnabled=term.IsEnabled=sources.IsEnabled=true;stop.IsEnabled=false;}
            };
            win.Loaded+=delegate{term.Focus();term.SelectAll();};
            if(win.ShowDialog()==true)result=matches.SelectedItem as SearchHit;
            return result;
        }
    }
}

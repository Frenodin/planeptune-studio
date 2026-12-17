using System;
using System.IO;
using System.Linq;
using System.Collections.Generic;
using System.Threading;
using System.Threading.Tasks;
using System.Windows;
using System.Windows.Controls;

namespace Svs.ModManager {
    public sealed class WorldPass {
        public int map,point;
        public double x,y,z;
        public bool Match(MapObjectInfo entry){
            return entry!=null && entry.kind=="locator" && entry.subtype=="in" && entry.id==point.ToString() &&
                Math.Abs(x-entry.x)<.001 && Math.Abs(y-entry.y)<.001 && Math.Abs(z-entry.z)<.001;
        }
        public void Validate(){
            if(map<=0 || point<=0 || !(Math.Abs(x)<=1000000 && Math.Abs(y)<=1000000 && Math.Abs(z)<=1000000))
                throw new InvalidDataException("Map / IN");
        }
        public static WorldPass Bind(int map,MapObjectInfo info){
            var p=new WorldPass{map=map,point=Int32.Parse(info.id),x=info.x,y=info.y,z=info.z};
            p.Validate();if(!p.Match(info))throw new InvalidDataException("IN");
            return p;
        }
        public override string ToString(){return "#"+map+"  ·  IN #"+point+"  ·  "+String.Format("{0:0.##}, {1:0.##}, {2:0.##}",x,y,z);}
        public static WorldObject Reverse(WorldObjects data,int map,MapObjectInfo entry){
            return data.entries.SingleOrDefault(o=>o.kind=="warp" && o.pass!=null && o.pass.map==map && o.pass.Match(entry));
        }
    }

    internal sealed class WorldBridge {
        public EncounterLocation[] maps;
        public Func<EncounterLocation,MapObjectInfo[]> entrances;
        public Action<Window,EncounterLocation,int> open;
        public Func<Window,EncounterLocation,int,bool> visit;
        public Action<Window,int,WorldSimulation> playback;
        public string arrival;
        public bool returnOnly;
    }

    internal sealed partial class GameEditor {
        private WorldBridge Bridge(){
            if(catalog==null || catalog.scenario==null)return null;
            return new WorldBridge{maps=catalog.scenario.maps,
                visit=(owner,target,point)=>{
                    using(var scene=new ScenePlacement(owner,target,new List<EncounterEnemy>(),-1,
                        (map,token)=>Surface("overview",map,token),ObjectContext(),new[]{target},readOnly:true,browseOnly:true)){
                        return scene.Visit(point);
                    }
                },
                playback=(w,id,state)=>{
                    var row=catalog.records.FirstOrDefault(r=>r.quest!=null && r.quest.HasScene && r.quest.sceneId==id);
                    if(row==null)throw new InvalidDataException(EditorText.T("Неверная ссылка на сцену.")+" #"+id);
                    PlayStory(w,id,state,()=>json.Deserialize<QuestSceneData>(Backend("quest-scene",null,questId:row.id)));
                },
                entrances=target=>Surface("overview",target,CancellationToken.None).objects.Where(v=>
                    v.kind=="locator" && v.subtype=="in" && Int32.Parse(v.id)>0).OrderBy(v=>Int32.Parse(v.id)).ToArray(),
                open=(owner,target,point)=>{
                    using(var scene=new ScenePlacement(owner,target,new List<EncounterEnemy>(),-1,
                        (map,token)=>Surface("overview",map,token),ObjectContext(),catalog.scenario.maps,browseOnly:true)){
                        scene.Arrival=point;
                        scene.Edit();
                    }
                }};
        }
        private async void ReturnToWorld(Window owner,int map,MapObjectInfo entrance){
            var pick=new Microsoft.Win32.OpenFileDialog{Filter="Planeptune Studio|*.svsobjects.json",InitialDirectory=Path.Combine(EditorRuntime.Projects,"Imports","World")};
            if(pick.ShowDialog(owner)!=true)return;
            try{
                string file=pick.FileName;
                var match=System.Text.RegularExpressions.Regex.Match(file,@"^(.+)\.(\d{1,6})\.svsobjects\.json$");
                if(!match.Success)throw new InvalidDataException("*.001.svsobjects.json");
                string path=match.Groups[1].Value+".svsworld",key=match.Groups[2].Value;
                var row=await Task.Run(()=>WorldPass.Reverse(WorldObjects.Open(file,WorldObjects.Digest(path),key),map,entrance));
                if(row==null)throw new InvalidDataException(EditorText.English?"There is no matching portal.":"В участке нет перехода для этой точки.");
                if(!owner.IsVisible)return;
                var bridge=Bridge();
                bridge.arrival=row.id;bridge.returnOnly=true;
                var location=new CatalogRecord{kind="map",id=Int32.Parse(key),name=Path.GetFileName(path)+" · "+key,
                    en=Path.GetFileName(path)+" · "+key,prefab=new GameAsset{asset="@world.glb",role="normal"}};
                ModelPreview.ShowSource(owner,python,Path.Combine(Path.GetDirectoryName(script),"rebirth_preview.py"),
                    path+"|"+key,location,Path.Combine(bin,"svs-mod-manager.exe"),game,catalog.records,bridge);
            }catch(Exception ex){MessageBox.Show(owner,ex.GetBaseException().Message);}
        }
    }
    internal sealed partial class ScenePlacement {
        internal int Arrival;
        private bool arrived;
        internal bool Visit(int point){
            if(!readOnly || !browseMap || point<=0)throw new InvalidOperationException("Play Mode");
            Arrival=point;
            window.Title="Play Mode · "+initial.MapLabel+" · IN #"+point;
            Element<TextBlock>("SceneLocation").Text=window.Title;
            Element<Button>("SceneBack").Content=EditorText.English?"Return to simulation · Esc":"К симуляции · Esc";
            foreach(var name in new[]{"DetailToggle","FindSceneMap","DetailBar","DetailRight","DetailTools","DetailLeft","SceneObjectPanel"}){
                var part=Element<FrameworkElement>(name);
                part.IsEnabled=false;part.Visibility=Visibility.Collapsed;
            }
            Element<ComboBox>("SceneMap").IsEnabled=false;
            Edit();return arrived;
        }
        private void FocusArrival(){
            if(Arrival==0)return;
            var row=detailEntries.Values.FirstOrDefault(r=>r.Locator!=null && r.Locator.subtype=="in" && r.Locator.number==Arrival);
            Arrival=0;
            if(row!=null){SelectDetail(row);FocusDetail();arrived=true;surface.Focus();}
        }
    }
    internal sealed partial class ModelPreview {
        private WorldBridge bridge;
        private async Task VisitPortal(WorldPass pass,WorldSimulation session){
            if(bridge==null || bridge.visit==null || bridge.entrances==null || bridge.maps==null){
                session.Unsupported(WL("Нет подключения к каталогу карт","Map catalog unavailable"));return;
            }
            try{
                var map=bridge.maps.FirstOrDefault(m=>m.map==pass.map);
                if(map==null)throw new InvalidDataException(WL("Карта не найдена","Map not found"));
                var entrances=await Task.Run(()=>bridge.entrances(map));
                if(!window.IsVisible || session!=simulation)return;
                if(!entrances.Any(pass.Match))throw new InvalidDataException(WL("Точка входа изменилась","Arrival changed"));
                if(!bridge.visit(window,map,pass.point))throw new InvalidDataException(WL("Вход не загружен","Arrival not loaded"));
                session.log.Add(WL("Переход и возврат · ","Visited and returned · ")+pass);
            }catch(Exception ex){session.log.Add(WL("Переход не выполнен · ","Travel failed · ")+pass+" · "+ex.GetBaseException().Message);}
        }
        private void BindPortal(WorldObject actor,Action<WorldObject> save){
            if(bridge==null)return;
            var root=new StackPanel{Margin=new Thickness(14)};
            var w=new Window{Owner=window,Content=root,Width=510,SizeToContent=SizeToContent.Height,WindowStartupLocation=WindowStartupLocation.CenterOwner,
                Title=WL("Двусторонний переход","Two-way portal")};
            var maps=new ComboBox{ItemsSource=bridge.maps,MaxDropDownHeight=330,IsTextSearchEnabled=true};
            var arrivals=new ComboBox{Margin=new Thickness(0,8,0,8)};
            var note=new TextBlock{TextWrapping=TextWrapping.Wrap};
            var saveButton=new Button{Content=WL("Связать с точкой SvS","Link SvS arrival"),MinHeight=30};
            root.Children.Add(maps);root.Children.Add(arrivals);root.Children.Add(note);root.Children.Add(saveButton);
            int version=0;
            maps.SelectionChanged+=async delegate{
                int request=++version;
                var m=maps.SelectedItem as EncounterLocation;
                saveButton.IsEnabled=false;arrivals.ItemsSource=null;
                if(m==null)return;
                try{
                    note.Text=WL("Чтение карты…","Reading map…");
                    var entries=await Task.Run(()=>bridge.entrances(m));
                    if(request!=version)return;
                    var options=entries.Select(v=>WorldPass.Bind(m.map,v)).ToArray();
                    arrivals.ItemsSource=options;
                    arrivals.SelectedIndex=Math.Max(0,Array.FindIndex(options,p=>actor.pass!=null && actor.pass.map==p.map && actor.pass.point==p.point));
                    saveButton.IsEnabled=options.Length>0;
                    note.Text=saveButton.IsEnabled?WL("Возврат на координаты этого портала.","Return to this portal."):WL("Нет точек входа.","No arrivals.");
                }catch(Exception ex){if(request==version)note.Text=ex.GetBaseException().Message;}
            };
            saveButton.Click+=delegate{
                var link=arrivals.SelectedItem as WorldPass;
                if(link==null)return;
                var copy=actor.Copy();copy.pass=link;save(copy);w.Close();
            };
            maps.SelectedIndex=Math.Max(0,Array.FindIndex(bridge.maps,m=>m.map==(actor.pass==null?102001:actor.pass.map)));
            w.ShowDialog();
        }
        private async void FollowPortal(WorldObject actor,TextBlock output){
            if(actor==null || actor.pass==null || bridge==null){output.Text=WL("Сначала свяжите переход.","Link a portal first.");return;}
            try{
                var p=actor.pass;
                var target=bridge.maps.Single(m=>m.map==p.map);
                if(bridge.returnOnly && bridge.arrival==actor.id){window.Close();return;}
                var choices=await Task.Run(()=>bridge.entrances(target));
                if(!choices.Any(p.Match))throw new InvalidDataException(WL("Точка входа изменилась. Обновите связь.","Arrival changed. Update the link."));
                if(window.IsVisible)bridge.open(window,target,p.point);
            }catch(Exception ex){output.Text=ex.GetBaseException().Message;}
        }
    }
}

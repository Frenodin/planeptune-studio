using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.IO;
using System.Linq;
using System.Threading;
using System.Text.RegularExpressions;
using System.Web.Script.Serialization;

namespace Svs.ModManager {
    internal sealed partial class CrossGame {
        public sealed class ModelLink {
            public string path {get;set;}
            public string archive {get;set;}
            public string textureRoot {get;set;}
            public string portrait {get;set;}
            public string player {get;set;}
            public string name {get;set;}
            public string alias {get;set;}
            public string slot {get;set;}
            public string kind {get;set;}
            public string title {get;set;}
            public int id {get;set;}
            public int archiveId {get;set;}
            public int? modelId {get;set;}
            public bool primary {get;set;}
            public string Part {
                get {
                    switch(kind){
                        case "body":return id>0 && slot=="normal" ? L("Персонаж · Костюм","Character · Outfit") : L("Персонаж","Character");
                        case "costume":return L("Костюм","Outfit");
                        case "weapon":return L("Оружие","Weapon");
                        case "accessory":return L("Аксессуар","Accessory");
                        case "head":return L("Голова","Head");
                        case "hair":return L("Волосы","Hair");
                        case "face":return L("Лицо","Face");
                        default:return L("Модуль HDD","HDD part");
                    }
                }
            }
            public string Label {
                get {return name+" #"+player+(slot=="normal"?"":" · "+slot.ToUpperInvariant())+" · "+Part+
                    (String.IsNullOrEmpty(title)?"":" · "+title)+(id>0?" #"+id:"");}
            }
            public string Asset(int game,int[] choices=null){
                string options="";
                if(slot=="normal" && (game<=7 || game==12 || game>=15 && game<=17 || game==21) && ((id>0 && kind!="body") || choices!=null)){
                    var gear=choices==null?new int[3]:(int[])choices.Clone();
                    if(kind=="costume")gear[0]=id;
                    if(kind=="accessory")gear[1]=id;
                    if(kind=="weapon")gear[2]=id;
                    options="?options="+String.Join(",",gear)+",0,normal";
                }
                return "@player/"+game+"/"+player+"/"+slot+"/"+path+options;
            }
        }

        // Match only the indexed path or an explicit member of its CAT/PCK container.
        static void LinkModels(Row[] entries,int game,ModelLink[] links){
            var enemies=new HashSet<int>(links.Where(x=>x.kind=="enemyId").Select(x=>x.id));
            var outfits=new HashSet<int>(links.Where(x=>x.kind=="outfitId").Select(x=>x.id));
            var modules=new HashSet<int>(links.Where(x=>x.kind=="processorId").Select(x=>x.id));
            var accessories=new HashSet<int>(links.Where(x=>x.kind=="accessoryId").Select(x=>x.id));
            var nodes=links.Where(x=>x.kind=="cameraNodes" || x.kind=="starsNodes" || x.kind=="effectNodes" ||
                                   x.kind=="morphTable" || x.kind=="colliderNodes" || x.kind=="mapNodes" || x.kind=="locatorData")
                .ToLookup(x=>x.path,StringComparer.Ordinal);
            var markerPacks=new HashSet<string>(links.Where(x=>x.path!=null && (x.kind=="cameraNodes" || x.kind=="effectNodes"))
                .Where(x=>x.path.IndexOf(".pck/",StringComparison.OrdinalIgnoreCase)>0)
                .Select(x=>x.path.Substring(0,x.path.IndexOf(".pck/",StringComparison.OrdinalIgnoreCase)+4)),StringComparer.OrdinalIgnoreCase);
            var exports=links.Where(x=>x.kind=="ueExport").ToLookup(x=>x.id.ToString(),x=>x.title,StringComparer.Ordinal);
            var legacyMaps=links.Where(x=>x.kind=="legacyMap").ToLookup(x=>x.id.ToString(),StringComparer.Ordinal);
            var movements=links.Where(x=>x.kind=="legacyMotion").ToLookup(x=>x.id.ToString(),StringComparer.Ordinal);
            var models=links.Where(x=>x.kind=="tmdModel").ToLookup(x=>x.id.ToString(),StringComparer.Ordinal);
            var banks=links.Where(x=>x.kind=="imageBank").ToLookup(x=>x.path,StringComparer.Ordinal);
            var aliases=links.Where(x=>x.kind=="gxAlias").ToLookup(x=>x.id.ToString(),StringComparer.Ordinal);
            var paths=links.Where(x=>x.path!=null && !nodes.Contains(x.path) && x.kind!="imageBank" && x.kind!="gxAlias").ToLookup(x=>x.path,StringComparer.OrdinalIgnoreCase);
            foreach(var r in entries){
                if(game==11 || game==20){
                    var old=aliases[r.Index].FirstOrDefault(x=>x.archive==r.Archive);
                    if(old!=null)r.ModelSearch=old.path;
                }
                if(game==5 || game==6){
                    string prefab=KeyPath(r);
                    if(Regex.IsMatch(prefab,@"/model/map/system/00[1-3]/systemlight\.prefab$") ||
                       game==6 && Regex.IsMatch(prefab,@"/model/vehicle/(?:v9000/prefab/v9000_(?:tf|m|b)|v9001/prefab/v9001_(?:t|tf|m|tr))_001\.prefab$")){
                        r.NodesOnly=true;
                        r.Kind=Group.Tables;r.Icon="\uE8A5";
                        r.Role=prefab.Contains("systemlight")?L("Освещение","Lighting"):L("Узлы транспорта","Vehicle nodes");
                        r.SubjectGroup=r.Kind;
                        continue;
                    }
                }
                if(game==17 || game==18){
                    string bundleName=KeyPath(r);
                    if(Regex.IsMatch(bundleName,@"/(?:chara_(?:quality_low_)?c\d{4}|attach_[aw]\d{4})(?:__qual_(?:low|high))?_assets_all\.bundle$") &&
                        !(game==17 && bundleName.EndsWith("/chara_quality_low_c9000_assets_all.bundle"))){
                        r.Kind=Group.Models;r.Icon="\uE809";
                        r.Role=L("Сборка модели","Prefab");
                    }
                }
                if(game==12 && exports.Contains(r.Index)){
                    var classes=exports[r.Index].ToArray();
                    string model=classes.FirstOrDefault(c=>c=="World" || c=="StaticMesh" || c=="SkeletalMesh");
                    string picture=classes.FirstOrDefault(c=>c=="Texture2D" || c=="TextureCube" || c=="LightMapTexture2D" || c=="ShadowMapTexture2D");
                    string anim=classes.FirstOrDefault(c=>c=="AnimSequence" || c=="AnimMontage");
                    r.UeKind=model??anim??picture??classes[0];
                    if(picture!=null && classes.Length==1)r.Picture=true;
                    if(picture!=null)r.Include(Group.Textures);
                    if(anim!=null || classes.Contains("Skeleton"))r.Include(Group.Animations);
                    if(model!=null){r.Kind=Group.Models;r.Icon="\uE809";r.Include(Group.Models);}
                    else if(anim!=null){r.Kind=Group.Animations;r.Icon="\uE768";}
                    else if(picture!=null){r.Kind=Group.Textures;r.Icon="\uEB9F";}
                    r.Role=String.Join(" · ",classes);
                }
                if(legacyMaps.Contains(r.Index) && legacyMaps[r.Index].Any(x=>x.archive==r.Archive)){
                    r.Include(Group.Maps);r.IsLegacyMap=true;
                    if(game==10 && (KeyPath(r).StartsWith("mapdata/mapgrid_") || KeyPath(r).EndsWith("_gridbase.bin"))){
                        r.Kind=Group.Models;r.Include(Group.Tables);r.Icon="\uE707";
                        r.Role=L("Сетка поля","Board grid");
                    }
                }
                if(game==10 && KeyPath(r).EndsWith(".anm")){
                    r.Role=r.Bytes=="96"?L("Исходная поза · нет ключей","Bind pose · no keys"):
                        markerPacks.Contains(r.Archive)?L("Движение узлов · маркеры","Node motion · markers"):L("Анимация на модели","Animated model");
                    // Preserve the selected ANM instead of substituting the character's default kit.
                    continue;
                }
                if(r.IsLegacyMap && game==9 && KeyPath(r).EndsWith(".tch")){
                    r.Kind=Group.Models;r.Include(Group.Tables);r.Icon="\uE707";
                    r.Role=L("Коллизии карты · TCH","Map collision · TCH");
                }
                if(movements.Contains(r.Index) && movements[r.Index].Any(x=>x.archive==r.Archive)){
                    r.HasCurves=true;
                    if(game!=13){
                        r.Kind=Group.Animations;r.Icon="\uE768";
                        r.Role=L("Дорожки движения","Motion tracks");
                    }
                    r.Include(Group.Animations);
                }
                if(models.Contains(r.Index) && models[r.Index].Any(x=>x.archive==r.Archive)){
                    r.Kind=Group.Models;r.Icon="\uE809";
                    r.Role=L("Модель","Model")+(r.Name.StartsWith("sfx/",StringComparison.OrdinalIgnoreCase)?" · BR3M":game==9?" · TMD2":" · TMD0");
                }
                if(banks.Contains(r.Name) && banks[r.Name].Any(x=>x.archive==r.Archive)){
                    r.Picture=true;r.Kind=Group.Textures;r.Icon="\uEB9F";
                    r.Role=L("Текстуры","Textures")+" · "+(r.Name.EndsWith(".gxt",StringComparison.OrdinalIgnoreCase)?"GXT":"DDS");
                }
                if(r.Picture && r.Kind!=Group.Textures)r.Include(Group.Textures);
                if(r.ActorId>0 && enemies.Count!=0 && (r.SubjectGroup==Group.Characters || r.SubjectGroup==Group.Enemies)){
                    r.SubjectGroup=enemies.Contains(r.ActorId)?Group.Enemies:Group.Characters;
                    if(r.Kind==Group.Models)r.Role=r.SubjectGroup==Group.Enemies?L("Модель врага","Enemy model"):L("Модель персонажа","Character model");
                }
                var data=nodes.Count==0?null:nodes[r.Name].FirstOrDefault(n=>n.archive==null || n.archive==r.Archive);
                if(data!=null){
                    string kind=data.kind;
                    r.NodesOnly=true;
                    r.MorphTable=kind=="morphTable";
                    if(kind=="locatorData")r.Include(Group.Maps);
                    r.Kind=kind=="colliderNodes" || kind=="mapNodes" || kind=="locatorData"?Group.Tables:Group.Animations;
                    r.Icon=kind=="cameraNodes" || kind=="starsNodes"?"\uE714":"\uE8A5";
                    r.Role=kind=="starsNodes"?L("Камера и эффекты","Camera and effects"):
                           kind=="cameraNodes"?L("Камера · узлы","Camera · nodes"):
                           kind=="mapNodes" && r.Bytes=="100"?L("Пустая сцена","Empty scene"):
                           kind=="mapNodes"?L("Узлы карты","Map nodes"):
                           kind=="locatorData"?L("Узлы расстановки","Placement nodes"):
                           kind=="colliderNodes"?L("Узлы и коллизии","Nodes and colliders"):
                           r.MorphTable?L("Таблица мимики","Facial expressions"):L("Узлы эффекта","Effect nodes");
                    if(r.SubjectGroup==Group.Models)r.SubjectGroup=r.Kind;
                    continue;
                }
                if(outfits.Contains(r.ActorId))r.Include(Group.Outfits);
                if((game==17 || game==18) && r.Name.IndexOf("attach_a",StringComparison.OrdinalIgnoreCase)>=0){
                    var slot=attachment.Match(r.Name.ToLowerInvariant());
                    int id;
                    if(slot.Success && Int32.TryParse(slot.Value.Substring(slot.Value.Length-4),out id)){
                        if(accessories.Contains(id))r.SubjectGroup=Group.Accessories;
                        if(modules.Contains(id))r.SubjectGroup=Group.Processors;
                    }
                }
                if(r.Dlc || (r.Kind!=Group.Models && game!=17 && game!=18))continue;
                string path=r.Name.Split('#')[0].Replace('\\','/');
                int archiveId=0;
                if((game==11 || game==20) && path.Length>4){
                    if(!Int32.TryParse(path.Substring(0,3),out archiveId))continue;
                    path=path.Substring(4);
                }
                var group=paths[path].Where(x=>x.archiveId==0 || x.archiveId==archiveId);
                if(game==7 || game==8 || game==10)group=paths[r.Archive];
                var matches=group.OrderByDescending(x=>x.primary).ThenByDescending(x=>x.kind=="body")
                    .GroupBy(x=>new {x.player,x.slot,x.kind,x.id,x.path}).Select(g=>g.First()).ToArray();
                if(matches.Length==0)continue;
                if(r.Kind!=Group.Models){
                    if(!path.StartsWith("Data/StreamingAssets/aa/Switch/attach_",StringComparison.OrdinalIgnoreCase))continue;
                    r.Kind=Group.Models;r.Icon="\uE809";r.Role=matches[0].Part;
                }
                r.Links=matches;
                r.ModelLabel=matches[0].Label+(matches.Length>1?"  +"+(matches.Length-1):"");
                r.ModelSearch=String.Join("\n",matches.Select(x=>x.Label+" "+x.alias));
                if(r.SubjectGroup==Group.Enemies || r.SubjectGroup==Group.Outfits)r.Include(r.SubjectGroup);
                var main=matches[0];
                if(main.kind=="weapon")r.SubjectGroup=Group.Weapons;
                else if(main.kind=="accessory")r.SubjectGroup=Group.Accessories;
                else if(main.kind=="processor")r.SubjectGroup=Group.Processors;
                else if(main.kind=="costume"){r.SubjectGroup=Group.Outfits;r.Include(Group.Characters);}
                else r.SubjectGroup=Group.Characters;
                foreach(var m in matches)if(m.kind=="costume" || (m.kind=="body" && m.slot=="normal" && m.id>0))r.Include(Group.Outfits);
                if(r.SubjectGroup==Group.Characters && r.Role==L("Модель врага","Enemy model"))r.Role=L("Модель персонажа","Character model");
            }
        }

        readonly Dictionary<string,ModelLink[]> modelSets=new Dictionary<string,ModelLink[]>();
        ModelLink[] ReadSets(string folder,int game,string stamp,CancellationToken cancel){
            var key=stamp==null?null:game+"|"+EditorText.English+"|"+stamp;
            ModelLink[] result;
            if(key!=null && !refreshIndex)lock(modelSets)if(modelSets.TryGetValue(key,out result))return result;
            var cmd=EditorRuntime.Command(pythonExe,Path.Combine(Path.GetDirectoryName(gmrScript),"donor_sets.py"),
                StatusScreen.Argument(folder)+" "+StatusScreen.Argument(cli)+" "+(game+1)+" --categories");
            using(var p=Process.Start(cmd))
            using(cancel.Register(delegate{try{if(!p.HasExited)p.Kill();}catch(InvalidOperationException){}catch(System.ComponentModel.Win32Exception){}})){
                var errors=p.StandardError.ReadToEndAsync();
                var json=p.StandardOutput.ReadToEnd();
                p.WaitForExit();cancel.ThrowIfCancellationRequested();
                if(p.ExitCode!=0)throw new InvalidDataException(errors.Result.Trim().Split('\n').LastOrDefault());
                result=new JavaScriptSerializer{MaxJsonLength=16*1024*1024}.Deserialize<ModelLink[]>(json);
            }
            if(key!=null)lock(modelSets){
                if(modelSets.Count>=40)modelSets.Clear();
                modelSets[key]=result;
            }
            return result;
        }

        // Use the entire index even when search leaves only one file visible.
        IEnumerable<GameAsset> SourceLooks(int game,IEnumerable<string> players,Person player,int[] choices){
            var owners=new HashSet<string>(players);
            var catalog=sourceRows??rows;
            if(catalog==null)yield break;
            foreach(var r in catalog){
                if(r.Links==null)continue;
                foreach(var link in r.Links){
                    if(!owners.Contains(link.player) || (link.kind!="body" && link.kind!="costume"))continue;
                    var fit=player!=null && player.id==link.player && choices!=null?(int[])choices.Clone():null;
                    if(fit!=null)fit[0]=0;
                    yield return new GameAsset{asset=link.Asset(game,fit),pathID=r.Index,bundle=r.Archive,
                        role=link.slot,modelId=link.modelId,PreviewCaption=LookName(link)};
                }
            }
        }

        static string LookName(ModelLink link){
            if(link.kind!="body" && link.kind!="costume")return link.Label;
            var form=link.slot=="normal"?L("Обычная форма","Normal form"):link.slot.ToUpperInvariant();
            return link.name+" · "+form+(String.IsNullOrEmpty(link.title)?"":" · "+link.title)+(link.id>0?" #"+link.id:"");
        }

        void AddQuickCostumes(CatalogRecord hero,int game,Person player,int[] choices){
            var looks=SourceLooks(game,new[]{hero.id.ToString()},player,choices)
                .Where(x=>x.role=="normal").GroupBy(x=>x.asset).Select(g=>g.First()).ToList();
            var normal=new[]{hero.prefab}.Concat(hero.prefabVariants).FirstOrDefault(x=>x.role=="normal");
            if(normal==null || looks.Count<2)return;
            var current=looks.FirstOrDefault(x=>x.asset==normal.asset);
            if(current!=null)normal.PreviewCaption=current.PreviewCaption;
            foreach(var look in looks)if(!look.modelId.HasValue)look.modelId=normal.modelId;
            hero.prefabVariants=hero.prefabVariants.Concat(looks.Where(x=>x!=current)).ToArray();
        }

        CatalogRecord ModelRecord(Row row,int game,GameAsset file,Person player,int[] choices){
            var selected=new CatalogRecord{kind="resource",name=row.Name,en=row.Name,prefab=file};
            if(row.Links==null)return selected;
            var links=row.Links.OrderByDescending(x=>player!=null && x.player==player.id).ToArray();
            var variants=links.Select(x=>new GameAsset{asset=x.Asset(game,player!=null && player.id==x.player?choices:null),bundle=file.bundle,pathID=row.Index,
                PreviewCaption=LookName(x)}).Concat(SourceLooks(game,links.Select(x=>x.player),player,choices)).GroupBy(a=>a.asset).Select(g=>g.First()).ToList();
            file.PreviewCaption=L("Только файл · ","File only · ")+row.Name;
            variants.Add(file);
            selected.prefab=variants.First();
            selected.prefabVariants=variants.Skip(1).ToArray();
            return selected;
        }
    }
}

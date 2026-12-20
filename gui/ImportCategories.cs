using System;
using System.Collections.Generic;
using System.Linq;
using System.Text.RegularExpressions;
using System.Threading;
using System.Windows.Controls;

namespace Svs.ModManager {
    internal sealed partial class CrossGame {
        enum Group {
            All, Characters, Enemies, Weapons, Gear, Outfits, Accessories, Processors, Items, Skills, Quests, Maps, Effects,
            Models, Textures, Animations, Audio, Video, Scripts, Tables, Other
        }
        static string GroupName(Group group){
            switch(group){
                case Group.All:return L("Все категории","All categories");
                case Group.Characters:return L("Персонажи","Characters");
                case Group.Enemies:return L("Враги","Enemies");
                case Group.Weapons:return L("Оружие","Weapons");
                case Group.Gear:return L("Экипировка","Equipment");
                case Group.Outfits:return L("Одежда и костюмы","Clothing and outfits");
                case Group.Accessories:return L("Аксессуары","Accessories");
                case Group.Processors:return L("Модули HDD","HDD parts");
                case Group.Items:return L("Предметы","Items");
                case Group.Skills:return L("Навыки и EXE","Skills and EXE");
                case Group.Quests:return L("Квесты","Quests");
                case Group.Maps:return L("Локации","Locations");
                case Group.Effects:return L("Эффекты","Effects");
                case Group.Models:return L("Модели 2D и 3D","2D and 3D models");
                case Group.Textures:return L("Текстуры","Textures");
                case Group.Animations:return L("Анимации","Animations");
                case Group.Audio:return L("Звук","Audio");
                case Group.Video:return L("Видео","Video");
                case Group.Scripts:return L("Сценарии","Scripts");
                case Group.Tables:return L("Таблицы данных","Data tables");
                default:return L("Прочее","Other");
            }
        }

        // Match whole path components, including the equivalent Unity bundle keys.
        static readonly Regex actorPath=new Regex(@"(?:^|/)model/chara/(c?\d+)(?:/|$)|(?:^|/)chara_(?:quality_(?:low|high)_)?(c\d+)_",RegexOptions.Compiled);
        static readonly Regex attachment=new Regex(@"(?:^|/)attach[/_](?:en_)?([wat])\d+",RegexOptions.Compiled);
        static readonly Regex enemyPath=new Regex(@"(?:^|/)(?:enemy\d*|monster|en\d+|charaenemy|charamonster)(?:[/_.]|$)|(?:db|st)chara(?:monster|enemy)|battleai_enemy",RegexOptions.Compiled);
        static readonly Regex embeddedWeapon=new Regex(@"(?:^|/)[gn]\d+wep\d+",RegexOptions.Compiled);
        static readonly Regex playerPath=new Regex(@"(?:^|/)(?:chara2?|character|pl|pl\d+|pl_[ng]|townchara|npc|player)(?:[/_.]|$)|charaplayer|3d/unit/|global/face/|event_chara_",RegexOptions.Compiled);
        static readonly Regex garment=new Regex(@"(?:^|/)(?:cos/|costumes?[/_.]|outfit[/_.]|(?:[ng]\d+|pl\d+_)cos\d+)|_cos_name|(?:^|/)\d{3}/model/chara/c(?:0[1-4]|5[1-4])[3-6]/",RegexOptions.Compiled);
        static readonly Regex unitPath=new Regex(@"^3d/unit/(\d+)(?:_|/)",RegexOptions.Compiled);
        static bool GearGroup(Group g){return g==Group.Accessories || g==Group.Outfits || g==Group.Processors;}
        static Group Subject(string path,int game,HashSet<string> faces,Group kind,bool hero){
            if(game==19){
                if(path.StartsWith("levels/") || path.StartsWith("data/scenes/"))return Group.Maps;
                if(path.StartsWith("effects/"))return Group.Effects;
                if(path.StartsWith("fighters/enemies/") || path.Contains("/enemies/"))return Group.Enemies;
                if(path.StartsWith("fighters/characters/") || path.Contains("/characterprofiles/"))return Group.Characters;
                if(path.Contains("/quests/") || path.Contains("/quest"))return Group.Quests;
                if(path.Contains("/cutscenes/"))return Group.Scripts;
                if(path.Contains("/skills/") || path.Contains("passiveskill"))return Group.Skills;
                if(path.Contains("/items/"))return Group.Items;
            }
            if(game==20){
                if(path.Contains("/room/") || path.Contains("/map/"))return Group.Maps;
                if(path.Contains("/skill/"))return Group.Skills;
                if(path.Contains("/script/"))return Group.Scripts;
                if(path.Contains("/weapon/"))return Group.Weapons;
                if(path.Contains("/chara/") || path.Contains("/motion/c0"))return Group.Characters;
            }
            if(path.Contains("weapon") || path.StartsWith("wep/") || path.Contains("/wep/") ||
               (game==8 && embeddedWeapon.IsMatch(path)))return Group.Weapons;
            var slot=attachment.Match(path);
            if(slot.Success){
                if(slot.Groups[1].Value=="w")return Group.Weapons;
                if(slot.Groups[1].Value=="t")return Group.Processors;
                if(game==17 || game==18){
                    int id;
                    if(Int32.TryParse(slot.Value.Substring(slot.Value.Length-4),out id) && id>=1000)return Group.Gear;
                }
                return Group.Accessories;
            }
            if(path.Contains("accessor") || path.StartsWith("acc/") || path.Contains("/acc/"))return Group.Accessories;
            if(path.Contains("processor") || path.Contains("model/proc/") || path.StartsWith("3d/attachment/"))return Group.Processors;
            if(path.Contains("costume") || garment.IsMatch(path))return Group.Outfits;
            if(game==8 && path.Contains("parts") && path.StartsWith("chara/"))return Group.Gear;
            if(hero)return Group.Characters;
            if(game==13 && (path.StartsWith("3d/unit/04") || path.StartsWith("3d/unit/05")))return Group.Enemies;
            if(path.Contains("chara")){
                var actor=actorPath.Match(path);
                if(actor.Success){
                    string key=actor.Groups[1].Success?actor.Groups[1].Value:actor.Groups[2].Value;
                    int id;
                    if(key[0]=='c'){
                        if(Int32.TryParse(key.Substring(1),out id) && id>=5000 && id<9000)return Group.Enemies;
                    }else if(Int32.TryParse(key,out id) && faces!=null){
                        // Heroes and monsters share model/chara. HDD and DLC also have high IDs.
                        int first=game==3?501:(game==14 || game==15)?101:321;
                        if(id>=first && faces.Count!=0 && !faces.Contains(key))return Group.Enemies;
                    }
                    return Group.Characters;
                }
            }
            // "en" alone usually denotes English audio/text. Only 4GO uses en/ as a model root.
            if(enemyPath.IsMatch(path) || (game==12 && (path.StartsWith("en/") || path.Contains("motion/en/"))))return Group.Enemies;
            if(playerPath.IsMatch(path))return Group.Characters;
            if(path.Contains("quest"))return Group.Quests;
            if(path.Contains("skill") || path.Contains("exedrive"))return Group.Skills;
            if(path.Contains("item"))return Group.Items;
            if(path.Contains("dungeon") || path.Contains("map/") || path.Contains("stage/") || path.StartsWith("bg/") ||
               path.Contains("_map_") || path.StartsWith("map_") || path.Contains("/map_") || path.EndsWith(".umap") ||
               path.StartsWith("mdl/tmd/l_bg") || path.StartsWith("level/"))return Group.Maps;
            if(path.Contains("effect") || path.StartsWith("fxed/") || path.StartsWith("battle/parts/anm/"))return Group.Effects;
            return kind;
        }
        static void ClassifyRows(Row[] entries,int game,CancellationToken cancel){
            if(entries.Length>0 && entries[0].Icon!=null)return;
            var faces=new HashSet<string>(StringComparer.OrdinalIgnoreCase);
            foreach(var r in entries){
                cancel.ThrowIfCancellationRequested();
                // Console indexes append #record to the path.
                if(r.Name.IndexOf("face.anm",StringComparison.OrdinalIgnoreCase)<0 ||
                   !r.Name.Split('#')[0].EndsWith("face.anm",StringComparison.OrdinalIgnoreCase))continue;
                var match=actorPath.Match(r.Name.Replace('\\','/').ToLowerInvariant());
                if(match.Success)faces.Add(match.Groups[1].Value);
            }
            foreach(var r in entries){
                cancel.ThrowIfCancellationRequested();
                r.StoredIsSize=game<5 || game>=13 && game<19;
                r.Classify(game,faces);
            }
        }

        static readonly Group[] ExtraGroups={Group.Characters,Group.Enemies,Group.Gear,Group.Outfits,Group.Accessories,Group.Processors};
        int groupSort;
        bool updatingGroups;
        Group ActiveGroup {
            get {
                var item=E<ComboBox>("Category").SelectedItem as ComboBoxItem;
                return item==null?Group.All:(Group)item.Tag;
            }
        }
        void FillGroups(Group preferred){
            var box=E<ComboBox>("Category");
            updatingGroups=true;
            try{
                box.Items.Clear();
                var available=new HashSet<Group>{Group.All};
                if(rows!=null)foreach(var row in rows){
                    available.Add(row.SubjectGroup);
                    if(GearGroup(row.SubjectGroup))available.Add(Group.Gear);
                    if(row.Also!=0)foreach(var g in ExtraGroups)if(row.Matches(g))available.Add(g);
                    if(row.Kind!=Group.Other)available.Add(row.Kind);
                }
                foreach(Group key in Enum.GetValues(typeof(Group))){
                    if(!available.Contains(key))continue;
                    var item=new ComboBoxItem{Tag=key,Content=GroupName(key)};
                    box.Items.Add(item);
                    if(key==preferred)box.SelectedItem=item;
                }
                if(box.SelectedIndex<0)box.SelectedIndex=0;
                box.IsEnabled=box.Items.Count>1;
            }finally{updatingGroups=false;}
        }
        void SetupGroups(GridViewColumn column){
            var box=E<ComboBox>("Category");
            box.ToolTip=L("Выберите категорию или тип файла. Текстуры оружия входят в обе группы.",
                "Choose a category or file type. Weapon textures appear under both Weapons and Textures.");
            FillGroups(Group.All);
            box.SelectionChanged+=delegate{if(!updatingGroups)Filter();};
            string caption=L("Категория","Category");
            var header=new GridViewColumnHeader{Content=caption,ToolTip=L("По возрастанию, по убыванию, исходный порядок","Ascending, descending, original order")};
            column.Header=header;
            header.Click+=delegate{
                groupSort=(groupSort+1)%3;
                header.Content=caption+(groupSort==1?" ▲":groupSort==2?" ▼":"");
                Filter();
            };
        }
    }
}

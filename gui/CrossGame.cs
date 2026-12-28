using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.IO;
using System.Linq;
using System.Text;
using System.Threading;
using System.Threading.Tasks;
using System.Windows;
using System.Windows.Controls;
using System.Windows.Threading;

namespace Svs.ModManager {
    internal sealed partial class CrossGame {
        static readonly string[] apps = { "282900","351710","353270","460120","571530","GMR","Riders","ActionU","MegaTag","1836860","Noire","VirtualStars","4GO","BLUS30701","BLUS30901","BLUS31150","PPSA02721","0100A9001C042000","01005A901EE3E000","SuperNeptuniaRPG","VIIR",VitaId };
        readonly Window w;
        bool converting;
        readonly string cli,pythonExe,gmrScript;
        static readonly string[] PsTitles={"Hyperdimension Neptunia (2010) · PS3","Hyperdimension Neptunia mk2 · PS3","Hyperdimension Neptunia Victory · PS3","Neptunia ReVerse · PS5","Neptunia Sisters VS Sisters · Switch","Hyperdimension Neptunia Unlimited · Switch"};
        static readonly int[] PsNormal={1,21,1,5,100,100}, PsHdd={1001,95,71,315,110,190};
        static string DefaultPlayerAsset(int game,string slot){
            string mesh=game==19?(slot=="normal"?"fighters/characters/neptune/neptune.skel":"fighters/characters/purpleheart/purple_heart.skel"):
                slot=="normal"?"MODEL/CHARA/C001/C001.mdlx":slot=="hdd"?"MODEL/CHARA/C301/C301.mdlx":"MODEL/CHARA/C303/C303.mdlx";
            return "@player/"+(game+1)+"/1/"+slot+"/"+mesh;
        }
        static string PsModel(int game,bool hdd){
            if(game==18)return "Data/StreamingAssets/aa/Switch/chara_c"+(hdd?"0190":"0100")+"__qual_low_assets_all.bundle";
            if(game==17)return "Data/StreamingAssets/aa/Switch/chara_quality_low_c"+(hdd?"0110":"0100")+"_assets_all.bundle";
            if(game==13)return hdd?"3D/Unit/1001/0001/model.PSSG":"3D/Unit/0001/Model.PSSG";
            return "MODEL/CHARA/"+(hdd?PsHdd:PsNormal)[game-13].ToString("000")+"/002.ism2";
        }
        static void ValidateDisc(string path,int game){
            var root=Path.Combine(path,"PS3_GAME");
            if(File.Exists(Path.Combine(path,"PARAM.SFO")))root=path;
            else if(!Directory.Exists(root)){
                var dirs=Directory.EnumerateDirectories(path).Select(d=>Path.Combine(d,"PS3_GAME"))
                    .Where(d=>File.Exists(Path.Combine(d,"PARAM.SFO"))).Take(2).ToArray();
                if(dirs.Length==1)root=dirs[0];
            }
            var sfo=Path.Combine(root,"PARAM.SFO");
            if(!File.Exists(sfo) || new FileInfo(sfo).Length>65536 ||
               !Encoding.ASCII.GetString(File.ReadAllBytes(sfo)).Contains(apps[game]+"\0") ||
               !File.Exists(Path.Combine(root,"USRDIR","contents",game==13?"obj_chara.cpk":"GAME.CPK")))
                throw new InvalidDataException(L("Выберите папку диска PS3 ","Select PS3 disc folder ")+apps[game]);
        }
        const string FourTitle="Cyberdimension Neptunia 4 Goddesses Online";
        const string FourNormal="pl/n00/n00Cos00/n00Cos00_00/n00Cos00_00.uasset", FourHdd="pl/g00/g00Cos00/g00Cos00_00/g00Cos00_00.uasset";
        const string Stars="Neptunia Virtual Stars";
        const string StarsNormal="MODEL/CHARA/C510/C510.mdl", StarsHdd="MODEL/CHARA/C550/C550.mdl";
        const string Noire="Hyperdevotion Noire";
        const string SdBase="Model/Character/c002a.pck", SdHdd="Model/Proc/PROC07A_C.pck";
        const string Ninja="Neptunia x SENRAN KAGURA Ninja Wars";
        const string Shinobi="mdl/tmd/pl000_cos00_00.tmd2";
        const string MegaTag="MegaTagmension Blanc + Neptune VS Zombies";
        const string School="chara/00/n00Cos02_00.cat",Purple="chara/00/g00Cos00_00.cat";
        const string ActionU="Hyperdimension Neptunia U: Action Unleashed";
        const string Riders="NeptuniaRidersVSDogoos";
        const string RiderAsset="Assets/AppData/Resource/Quality/HIGH/Model/Chara/C0101/Prefab/C0101_001.prefab";
        const string Maker="Neptunia Game Maker REvolution";
        const string MakerHigh="Assets/AppData/Patch/101/Resource/Quality/HIGH/Model/Chara/";
        static string MakerAsset(int id){
            string key="C"+id.ToString("0000");
            return MakerHigh+key+"/Prefab/"+key+"_001.prefab";
        }
        readonly ManagerPreferences preferences;
        readonly ListView list;
        readonly ComboBox title,scope;
        readonly TextBlock info;
        readonly TextBox query;
        readonly ProgressBar progress;
        readonly DispatcherTimer timer = new DispatcherTimer { Interval=TimeSpan.FromMilliseconds(85) };
        CancellationTokenSource active;
        Row[] rows,sourceRows;
        string mediaFile;
        public sealed class WorldChoice {
            public string path,cell;
            public override string ToString(){return Path.GetFileNameWithoutExtension(path)+" · "+cell;}
        }
        public sealed class WorldSet {
            public int format=1;
            public List<WorldChoice> worlds=new List<WorldChoice>();
            public string Encode(){
                return new System.Web.Script.Serialization.JavaScriptSerializer().Serialize(this);
            }
            public static WorldSet Read(string input){
                if(new FileInfo(input).Length>1048576)throw new InvalidDataException("1 MiB");
                var v=new System.Web.Script.Serialization.JavaScriptSerializer().Deserialize<WorldSet>(File.ReadAllText(input));
                if(v==null || v.format!=1 || v.worlds==null || v.worlds.Count<1 || v.worlds.Count>32)throw new InvalidDataException("1–32");
                var keys=new HashSet<string>(StringComparer.OrdinalIgnoreCase);
                foreach(var e in v.worlds){
                    if(e==null || !File.Exists(e.path) || !Path.IsPathRooted(e.path) || !String.Equals(Path.GetExtension(e.path),".svsworld",StringComparison.OrdinalIgnoreCase)
                        || !System.Text.RegularExpressions.Regex.IsMatch(e.cell??"","^[0-9]{1,6}$") || !keys.Add(Path.GetFullPath(e.path)+"|"+e.cell))
                        throw new InvalidDataException(e==null?"World":e.path+" · "+e.cell);
                }
                return v;
            }
        }
        WorldSet collection=new WorldSet();
        FrameworkElement WorldPanel(Window dialog,StackPanel panel,TextBox status,string path,ListBox cells,string scripts,string svsRoot){
            var box=new StackPanel();
            var items=new ListBox{MinHeight=36,MaxHeight=128};
            box.Children.Add(new TextBlock{Text=L("Добавляйте участки из открытых карт. Список сохраняется до закрытия окна импорта.","Add sections from open maps. The list persists until you close the import window."),TextWrapping=TextWrapping.Wrap});
            box.Children.Add(items);
            var row=new WrapPanel{Margin=new Thickness(0,5,0,5)};box.Children.Add(row);
            Func<string,Button> button=label=>{var b=new Button{Content=label,MinHeight=28,Margin=new Thickness(0,0,5,4),Padding=new Thickness(6,1,6,1)};row.Children.Add(b);return b;};
            var add=button(L("+ Участок","+ Section"));var remove=button(L("Убрать","Remove"));var up=button("↑");var down=button("↓");
            var save=button(L("Сохранить…","Save…"));var open=button(L("Открыть…","Open…"));
            var export=button(L("Экспорт набора в .svsmod","Export set as .svsmod"));
            Action sync=delegate{
                int i=items.SelectedIndex;
                up.IsEnabled=i>0;down.IsEnabled=i>=0 && i<items.Items.Count-1;
                remove.IsEnabled=i>=0;save.IsEnabled=items.Items.Count>0;
                add.IsEnabled=items.Items.Count<32;export.IsEnabled=items.Items.Count>1;
            };
            Action<int> refresh=i=>{
                items.ItemsSource=null;items.ItemsSource=collection.worlds;
                items.SelectedIndex=Math.Min(i,items.Items.Count-1);sync();
            };
            items.SelectionChanged+=delegate{sync();};refresh(0);
            add.Click+=delegate{
                string key=cells.SelectedValue as string;if(key==null)return;
                int i=collection.worlds.FindIndex(e=>String.Equals(e.path,path,StringComparison.OrdinalIgnoreCase)&&e.cell==key);
                if(i<0){i=collection.worlds.Count;collection.worlds.Add(new WorldChoice{path=path,cell=key});}
                refresh(i);
            };
            Action<int> move=delta=>{
                int i=items.SelectedIndex;
                var entry=collection.worlds[i];collection.worlds.RemoveAt(i);
                if(delta!=0)collection.worlds.Insert(i+delta,entry);refresh(i+delta);
            };
            up.Click+=delegate{move(-1);};down.Click+=delegate{move(1);};remove.Click+=delegate{move(0);};
            string filter=L("Набор карт","World set")+"|*.svsworldset.json";
            open.Click+=delegate{
                var f=new Microsoft.Win32.OpenFileDialog{Filter=filter};
                if(f.ShowDialog(dialog)!=true)return;
                try{collection=WorldSet.Read(f.FileName);refresh(0);}
                catch(Exception e){status.Text=e.GetBaseException().Message;}
            };
            save.Click+=delegate{
                var f=new Microsoft.Win32.SaveFileDialog{Filter=filter,DefaultExt=".svsworldset.json",FileName="Worlds.svsworldset.json"};
                if(f.ShowDialog(dialog)!=true)return;
                string tmp=f.FileName+"."+Guid.NewGuid().ToString("N")+".tmp";
                try{
                    File.WriteAllText(tmp,collection.Encode(),new UTF8Encoding(false));WorldSet.Read(tmp);
                    if(File.Exists(f.FileName))File.Replace(tmp,f.FileName,null);else File.Move(tmp,f.FileName);
                    status.Text=f.FileName;
                }catch(Exception e){status.Text=e.GetBaseException().Message;}
                finally{if(File.Exists(tmp))File.Delete(tmp);}
            };
            export.Click+=async delegate{
                panel.IsEnabled=false;status.Text=L("Сборка…","Building…");
                string tmp=null;
                try{
                    tmp=Path.GetTempFileName();File.WriteAllText(tmp,collection.Encode(),new UTF8Encoding(false));
                    var r=await Transfer(Path.Combine(scripts,"world_runtime.py"),new[]{"--set",tmp,Path.GetDirectoryName(cli),svsRoot});
                    status.Text=L("Участки ","Sections ")+r.worlds+" · NPC "+r.npcs+L(" · Враги "," · Enemies ")+r.enemies+
                        L(" · Пропущено "," · Skipped ")+r.excluded+"\nF7 · Shift+F7\n"+r.path;
                }catch(Exception e){status.Text=e.GetBaseException().Message;}
                finally{panel.IsEnabled=true;if(tmp!=null)File.Delete(tmp);}
            };
            return new Expander{Header=L("Несколько локаций в одном моде","Multiple maps in one mod"),Content=box,Margin=new Thickness(0,8,0,4)};
        }
        sealed class Imported {
            public int worlds {get;set;}
            public string path {get;set;}
            public int skipped {get;set;}
            public int missing {get;set;}
            public int triangles {get;set;}
            public string[] cells {get;set;}
            public string[] titlesRu {get;set;}
            public string[] titlesEn {get;set;}
            public Imported[] logic {get;set;}
            public long[] maps {get;set;}
            public int unbound {get;set;}
            public int excluded {get;set;}
            public int enemies {get;set;}
            public int npcs {get;set;}
            public int events {get;set;}
            public int mechanisms {get;set;}
            public int logicCount {get;set;}
            public string[] ground {get;set;}
            public string[] camera {get;set;}
            public Imported[] nav {get;set;}
            public double slope {get;set;}
            public double step {get;set;}
            public double radius {get;set;}
            public double height {get;set;}
            public int blocked {get;set;}
            public int regions {get;set;}
            public int portals {get;set;}
            public string side {get;set;}
            public string selected {get;set;}
            public long reused {get;set;}
            public int objects {get;set;}
            public long size {get;set;}
            public object[][] clips {get;set;}
            public object[][] extra {get;set;}
            public Dictionary<string,string> labels {get;set;}
            public Dictionary<string,string> inferredRoles {get;set;}
            public bool video {get;set;}
            public Dictionary<string,string> waves {get;set;}
            public double seconds {get;set;}
        }

        async Task<Imported> Transfer(string script,string[] args){
            var start=EditorRuntime.Command(pythonExe,script,String.Join(" ",args.Select(v=>StatusScreen.Argument(v))));
            start.EnvironmentVariables["SVS_NAV_CLI"]=cli;
            return await Task.Run(()=>{
                using(var p=Process.Start(start)){
                    var errors=p.StandardError.ReadToEndAsync();
                    string output=p.StandardOutput.ReadToEnd();
                    p.WaitForExit();
                    if(p.ExitCode!=0)throw new InvalidDataException(errors.Result.Trim().Split('\n').Last());
                    return new System.Web.Script.Serialization.JavaScriptSerializer{MaxJsonLength=32*1024*1024}.Deserialize<Imported>(output);
                }
            });
        }
        public sealed class OutfitPart {
            public int id {get;set;}
            public string name {get;set;}
            public string mesh {get;set;}
            public string[] clips {get;set;}
            public string[] nativeClips {get;set;}
            public override string ToString(){return "#"+id+"  ·  "+name;}
        }
        int GearId(string key){
            var value=E<ComboBox>(key).SelectedItem as OutfitPart;
            return value==null?0:value.id;
        }
        public sealed class Person {
            public string id {get;set;}
            public string name {get;set;}
            public Dictionary<string,string> forms {get;set;}
            public Dictionary<string,OutfitPart[]> gear {get;set;}
            public Dictionary<string,string[]> clips {get;set;}
            public string[] effects {get;set;}
            public override string ToString(){return "#"+id+"  ·  "+name;}
        }
        static int ModelNumber(Person person,string slot){
            var parts=person.forms[slot].Split('/');
            int id;
            if(parts.Length>2 && Int32.TryParse(parts[parts.Length-2],out id))return id;
            var match=System.Text.RegularExpressions.Regex.Match(parts.Last(),"[0-9]+");
            return Int32.TryParse(match.Value,out id)?id:Int32.Parse(person.id);
        }
        Person Player { get {return E<ComboBox>("Person").SelectedItem as Person;} }
        sealed partial class Row {
            public bool IsLegacyMap;
            public string Name { get; set; }
            public string UeKind {get;set;}
            public string Archive { get; set; }
            public string Index { get; set; }
            public string Stored { get; set; }
            public bool StoredIsSize { get; set; }
            public string Packed { get { return StoredIsSize ? ModDisplay.SizeText(Stored) : Stored; } }
            public string Size { get { return ModDisplay.SizeText(Bytes); } }
            public string Bytes { get; set; }
            public string Id,Offset,Hero;
            public string Role { get; set; }
            public string Icon { get; set; }
            public bool Picture { get; set; }
            public ModelLink[] Links;
            public string ModelLabel {get;set;}
            public string ModelSearch {get;set;}
            public bool EmptyModel { get; set; }
            public bool NodesOnly,MorphTable;
            public Group SubjectGroup,Kind=Group.Other;
            public int Also,ActorId;
            public void Include(Group g){
                Also|=1<<(int)g;
                if(GearGroup(g))Also|=1<<(int)Group.Gear;
            }
            public bool Matches(Group g){
                return g==Group.All || g==SubjectGroup || g==Kind ||
                       (g==Group.Gear && GearGroup(SubjectGroup)) || (Also & (1<<(int)g))!=0;
            }
            public string CategoryLabel { get { return GroupName(SubjectGroup); } }
            public static bool NumberedAttachment(string path){
                return path=="model/attach/t2440/model.ism2a05756" || path=="model/attach/t5210/model.ism2a01116";
            }

            public void Classify(int game,HashSet<string> faces) {
                string path=Name.Split('#')[0].Replace('\\','/').ToLowerInvariant();
                string ext=Path.GetExtension(path);
                if(game==3 && NumberedAttachment(path))ext=".ism2";
                bool image=(game==11 || game==20) && path.EndsWith("-6c786150.raw") ||
                    (game==10 || game==11 || game==20) && ext==".tex" || ext==".tid" || ext==".png" || ext==".jpg" || ext==".bmp" || ext==".dds";
                string leaf=Path.GetFileName(path);
                bool surface=game==13 && ext==".pssg" && Bytes!="262" && leaf!="collision.pssg" &&
                    leaf!="locate.pssg" && leaf!="locator.pssg" && leaf!="newmodel02.pssg" && leaf!="newmodel03.pssg";
                bool model=game==19 && IsSpine(this) || game==20 && ext==".mdlx" || ext==".ism2" || ext==".tmd2" || ext==".tmd0" || ext==".mdl" ||
                    (ext==".pssg" && (leaf.StartsWith("model") || leaf=="newmodel01.pssg" || leaf=="odel01.pssg" || leaf=="collision.pssg")) ||
                    (ext==".prefab" && path.Contains("/model/")) ||
                    (game==12 && System.Text.RegularExpressions.Regex.IsMatch(path,@"^wep/([ng]\d\d)/[^/]+/[^/]+/\1wep\d\d_\d\d(?:_[lr])?\.uasset$")) ||
                    (game==12 && ext==".uasset" && System.Text.RegularExpressions.Regex.IsMatch(path,@"^pl/[ng]\d\d/[^/]+/[^/]+/[ng]\d\d(?:cos|hair|face)\d\d_\d\d(?:_base00|_nreye00)?\.uasset$")) ||
                    (game==17 && System.Text.RegularExpressions.Regex.IsMatch(path,@"/chara_quality_low_c(?:0[1-8][01]0|3[01]00|550[45]|5516)_assets_all\.bundle$")) ||
                    (game==18 && System.Text.RegularExpressions.Regex.IsMatch(path,@"/chara_c\d{4}__qual_(?:low|high)_assets_all\.bundle$")) ||
                    ((game==7 || game==8) && path.EndsWith(".cat/data") &&
                        (path.StartsWith("bg/") || path.StartsWith("weapon/") || path.StartsWith("chara/") || path.StartsWith("cos/")));
                // Some processor slots are zero bytes. Some accessories have only an ISM2
                // header, name table and empty node list (100 bytes), without a mesh section.
                EmptyModel=model && (Bytes=="0" || ext==".ism2" && Bytes=="100");
                Picture=surface || (game==5 || game==6) && (ext==".png" || ext==".bmp") ||
                    game==17 && ext==".png" || (game<5 || game==10 || game==11 || game>=19 || game>=13 && game<=16) && image;
                if(image || surface && !model || ext==".gxt" || ext==".tex" || path.Contains("/texture") || path.Contains("/tex/")){
                    Kind=Group.Textures;Icon="\uEB9F";
                    Role=path.Contains("icon")?L("Значок","Icon"):path.Contains("picture/chara") || path.Contains("portrait") || path.Contains("status_")?L("Портрет","Portrait"):L("Текстура","Texture");
                }else if(ext==".usm" || ext==".mp4" || ext==".wmv" || ext==".bik" || ext==".pam" || path.Contains("movie/")){
                    Kind=Group.Video;Icon="\uE714";Role=L("Видеоролик","Video");
                }else if(path.Contains("voice") || path.Contains("sound/") || path.Contains("bgm") || ext==".adx" || ext==".at3" || ext==".at9" || ext==".acb" || ext==".awb" || ext==".wav" || ext==".ogg"){
                    Kind=Group.Audio;Icon="\uE8D6";Role=path.Contains("bgm")?L("Музыка","Music"):path.Contains("voice")?L("Озвучка","Voice"):L("Звук","Audio");
                }else if(path.Contains("facial") || path.Contains("motion") || path.StartsWith("mot/") || path.Contains("/mot/") || ext==".tmo2" || ext==".mpk" || ext==".msqp" || ext==".mtsq" || ext==".lip" || ext==".envelope" || ext==".anim" || ext==".ismp" || ext==".anm"){
                    Kind=Group.Animations;Icon="\uE768";Role=path.Contains("face") || path.Contains("facial")?L("Мимика","Facial animation"):L("Анимация","Animation");
                }else if(path.Contains("database/") || path.Contains("database_db") || ext==".gbin" || ext==".gstr" || game==19 && ext==".asset" || game==20 && ext==".csh"){
                    Kind=Group.Tables;Icon="\uE8A5";Role=path.Contains("charaplayer")?L("Герои и формы","Players and forms"):path.Contains("stitem")?L("Предметы","Items"):path.Contains("skill")?L("Навыки","Skills"):L("Таблица данных","Data table");
                }else if(path.Contains("scenario") || path.Contains("script/") || path.Contains("event_talk")){
                    Kind=Group.Scripts;Icon="\uE8BD";Role=L("Сценарий","Script");
                }else if(path.Contains("weapon") || path.Contains("/wep/")){
                    Icon="\uE7FC";Role=L("Оружие","Weapon");
                }else if(path.Contains("accessor") || path.Contains("/acc/")){
                    Icon="\uE790";Role=L("Аксессуар","Accessory");
                }else if(path.StartsWith("cos/") || path.Contains("costume")){
                    Icon="\uE77B";Role=L("Костюм","Outfit");
                }else if(path.Contains("map/") || path.Contains("stage/") || ext==".umap" || path.Contains("dungeon")){
                    Icon="\uE707";Role=L("Локация","Map");
                }else if(model){
                    Icon="\uE809";Role=L("Модель / сцена","Model / scene");
                }else if(ext==".bundle" || ext==".cat" || ext==".uasset" || ext==".cpk" || ext==".pac"){
                    Icon="\uE7B8";Role=L("Пакет ресурсов","Asset package");
                }else {
                    Icon="\uE8A5";Role=L("Данные","Data")+(ext.Length>1 && ext.Length<12?" · "+ext.Substring(1).ToUpperInvariant():"");
                }
                if(game==10 && ext==".anm"){
                    Kind=Group.Models;Icon="\uE768";Include(Group.Animations);
                    Role=L("Анимация на модели","Animated model")+" · ANM";
                }
                if(model && (Kind==Group.Other || game>=19) && !EmptyModel)Kind=Group.Models;
                if(game==14 && ext==".ism2" && (path.Contains("/texture/") || path.EndsWith("/motion/model.ism2")) && !EmptyModel){
                    Kind=Group.Models;Icon="\uE809";Role=L("Модель","Model");
                }
                if(ext==".env" || ext==".envelope" || ext==".amb"){
                    Kind=Group.Animations;Icon="\uE768";
                    Role=ext==".amb"?L("Кривые AMB","AMB curves"):L("Огибающая голоса","Voice envelope");
                }
                if(LipTracks(game+1,path)){
                    Include(Group.Animations);Include(Group.Tables);
                    Role=L("Движение губ · LIP","Lip motion · LIP");
                }
                if(game==5 || game==6){
                    if(ext==".tif"){
                        Picture=true;Kind=Group.Textures;Icon="\uEB9F";
                        Role=L("Текстура","Texture");
                    }else if(ext==".fbx"){
                        Kind=Group.Models;Icon="\uE809";Role=L("Модель","Model");
                    }else if(ext==".shader" || ext==".shadergraph" || ext==".compute" || ext==".mat"){
                        Kind=Group.Tables;Include(Group.Effects);
                        Icon="\uE8A5";Role=ext==".mat"?L("Материал","Material"):L("Шейдер","Shader");
                    }
                }
                if((game==11 || game==20) && GxMaterial(path)){
                    Kind=Group.Tables;Include(Group.Textures);Icon="\uE8A5";
                    Role=L("Материал","Material");
                }
                if(game==12 && (ext==".ttf" || ext==".png")){
                    Kind=Group.Textures;Picture=true;
                    if(ext==".ttf"){
                        Include(Group.Tables);
                        Icon="\uE8D2";Role=L("Шрифт · TTF","Font · TTF");
                    }
                }
                if((game==5 || game==6 || game==17 || game==18) && ext==".cpk"){
                    Kind=Group.Tables;
                    if(leaf.StartsWith("movie"))Include(Group.Video);
                    else Include(Group.Audio);
                    Role=L("Медиаархив CPK","CPK media archive");
                }
                if(game==13 && ext==".co3"){
                    Kind=Group.Textures;Picture=true;Include(Group.Tables);Include(Group.Animations);
                    Icon="\uEB9F";Role=L("Атлас и кадры CO3","CO3 atlas and frames");
                }
                bool adv=(game==7 || game==8) && path.StartsWith("adv/") &&
                    System.Text.RegularExpressions.Regex.IsMatch(path,@"^adv/[^/]+/[^/]+\.cat/9$");
                if(ext==".mpb" && (game<=4 || game==10 || game==13 || game==15 || game==16) ||
                   game==20 && ext==".itom" || adv && Name.EndsWith("#0")){
                    Kind=Group.Textures;Picture=true;Include(Group.Tables);Include(Group.Characters);
                    Icon="\uEB9F";Role=L("Портрет · слои","Layered portrait");
                }else if(game==7 && adv && !Name.EndsWith("#1")){
                    Kind=Group.Animations;HasCurves=true;Include(Group.Tables);Include(Group.Characters);
                    Icon="\uE768";Role=L("Движение портрета","Portrait motion");
                }
                if(game==13){
                    if(path=="3d/unit/0024/model" || path=="3d/unit/0410/model.pssg.gz"){
                        Kind=Group.Models;HasCurves=true;Picture=true;Include(Group.Tables);Include(Group.Animations);Include(Group.Textures);
                        Icon="\uE809";Role=L("Модель PSSG","PSSG model");
                    }else if(ext==".dae"){
                        Kind=Group.Models;Include(Group.Accessories);Include(Group.Tables);
                        Icon="\uE809";Role=L("Аксессуар · COLLADA","Accessory · COLLADA");
                    }else if(ext==".mhf" || leaf=="input.txt"){
                        Kind=Group.Animations;Include(Group.Tables);
                        Icon="\uE768";Role=L("Метки движения","Motion markers");
                    }else if(ext==".swatches"){
                        Kind=Group.Textures;Picture=true;Include(Group.Tables);
                        Icon="\uEB9F";Role=L("Образцы материалов Maya","Maya material swatches");
                    }else if(ext==".bat"){
                        Kind=Group.Scripts;Role=L("Текст командного файла","Batch file source");
                    }
                }
                if((game==1 || game==14) && leaf=="thumbs.db"){
                    Picture=true;Kind=Group.Textures;Include(Group.Tables);
                    Icon="\uEB9F";Role=L("Миниатюры","Thumbnails");
                }else if((game<5 || game==16) && (path=="sehashindex.dat" || path=="sehashlist.dat" || path=="wavnamelist.dat")){
                    Kind=Group.Tables;Include(Group.Audio);Icon="\uE8D6";Role=L("Указатель звуков","Sound index");
                }else if(game==0 && ext==".cg" || (game==1 || game==2) && leaf=="eventbattle.h"){
                    Kind=Group.Scripts;Icon="\uE8BD";Role=ext==".cg"?L("Шейдер Cg","Cg shader"):L("Параметры боя","Battle settings");
                }else if((game==0 || game==4) && ext==".cpkproj"){
                    Kind=Group.Tables;Role=L("Содержимое проекта CPK","CPK project contents");
                }
                if((game==1 || game==3 || game==16) && (ext==".mgp2" || ext==".ti" || ext==".cwd")){
                    Kind=ext==".mgp2"?Group.Models:Group.Effects;Include(Group.Effects);Include(Group.Tables);
                    Icon=ext==".mgp2"?"\uE809":"\uE768";
                    Role=ext==".mgp2"?L("Геометрия эффекта · MGP2","Effect geometry · MGP2"):
                        ext==".ti"?L("Разметка спрайтов · TI","Sprite regions · TI"):L("Ключи эффекта · CWD","Effect keys · CWD");
                }
                if(game==10 && ext==".exi"){
                    Kind=Group.Models;Picture=true;Include(Group.Effects);Include(Group.Tables);Include(Group.Textures);
                    Icon="\uE809";Role=L("Геометрия эффектов · EXI2","Effect geometry · EXI2");
                }else if(game==10 && (ext==".exl" || ext==".dat" && leaf.StartsWith("synctoy_"))){
                    Kind=Group.Tables;Icon="\uE80A";Role=ext==".exl"?L("Параметры мимики","Expression parameters"):"SyncToy";
                }
                if(game==9 && (path=="argb.ttex" ||
                        System.Text.RegularExpressions.Regex.IsMatch(Name,@"^binary/texture\.cat/0#(?:[1-9]|1\d|20)$"))){
                    Kind=Group.Textures;Picture=true;Include(Group.Tables);
                    Icon="\uEB9F";Role=L("Текстура и параметры","Texture and parameters");
                }
                if(game==7 && ext==".gxt" && Bytes=="16"){
                    Picture=false;Include(Group.Tables);
                    Role=L("Пустой банк текстур GXT","Empty GXT texture bank");
                }
                if(IsGxCollision(game+1,path)){
                    Kind=Group.Models;Include(Group.Maps);Include(Group.Tables);
                    Icon="\uE707";Role=ext==".cms"?L("Коллизии карты · CMS","Map collisions · CMS"):
                        L("Параметры коллизий","Collision presets");
                }
                if(game==20 && ext==".collision" && !IsGxCollision(21,path)){
                    Kind=Group.Tables;Include(Group.Maps);Icon="\uE707";
                    Role=L("Параметры коллизий сцены · CSD","Scene collision presets · CSD");
                }
                if((game==3 || game==20) && ext==".mpd"){
                    Picture=true;Kind=Group.Textures;Include(Group.Maps);Include(Group.Tables);
                    Icon="\uE707";Role=L("Карта маршрутов · MPD","Route map · MPD");
                }
                if(game==11 && ext==".bsp"){
                    Kind=Group.Animations;Include(Group.Tables);HasCurves=true;
                    Icon="\uE768";Role=L("Мимика · BSP","Facial motion · BSP");
                }
                if(game==20 && (path=="051/e2493aa0-121783d5.key" || path=="051/e2493aa8-121783d5.key")){
                    Kind=Group.Tables;HasCurves=true;Icon="\uE9D9";Role=L("Таблица отсчётов · KEY","Indexed samples · KEY");
                }else if(game==20 && path=="051/11ce7bb0-42ee97bd.olf"){
                    Kind=Group.Tables;Icon="\uE8A5";Role=L("Двоичные данные · OLF","Binary data · OLF");
                }else if((game==11 || game==20) && (ext==".key" || ext==".olf")){
                    Kind=Group.Tables;Role=L("Только запись каталога","Directory entry only");
                }
                if(ext==".ffu" && (game<5 || game==11 || game>=13 && game<=16 || game==20)){
                    Kind=Group.Textures;Picture=true;Include(Group.Tables);
                    Icon="\uE8D2";Role=L("Шрифт · FFU","Font · FFU");
                }
                if(game==19 && (path.StartsWith("levels/") || path.StartsWith("data/scenes/"))){
                    Kind=Group.Models;
                    Include(Group.Tables);
                    Icon="\uE707";
                    Role=path.StartsWith("levels/")?L("Уровень","Level"):L("Сцена интерфейса","Interface scene");
                }
                if(game==19 && ext==".mesh"){
                    Kind=Group.Models;Include(Group.Tables);
                    Icon="\uE809";Role=L("Сетка Unity","Unity mesh");
                }
                if(game==19 && IsSpine(this)){
                    Include(Group.Animations);
                    Role=L("Модель Spine · 2D","Spine model · 2D");
                }
                if(EmptyModel)Role=L("Без геометрии","No geometry");
                SubjectGroup=Subject(path,game,faces,Kind,Hero!=null);
                if(game==13 && path.StartsWith("3d/unit/") || path.Contains("chara")){
                    var actor=game==13?unitPath.Match(path):actorPath.Match(path);
                    if(actor.Success){
                        string code=actor.Groups[1].Success?actor.Groups[1].Value:actor.Groups[2].Value;
                        Int32.TryParse(code.TrimStart('c'),out ActorId);
                    }
                }
                if(game==13 && ActorId>=1 && ActorId<=8 && path.StartsWith("3d/unit/") &&
                    (path.Contains("/model") || path.Contains("/tex")) && !path.Contains("/face/"))Include(Group.Outfits);
                if(SubjectGroup==Group.Outfits && (ActorId!=0 || path.StartsWith("pl/") || path.Contains("chara/") || path.Contains("/pl")))Include(Group.Characters);
                if(Kind==Group.Models){
                    if(SubjectGroup==Group.Enemies)Role=L("Модель врага","Enemy model");
                    if(SubjectGroup==Group.Characters)Role=L("Модель персонажа","Character model");
                }
            }
            public bool Dlc;
        }
        static string L(string ru,string en){return EditorText.English?en:ru;}
        T E<T>(string id) where T:DependencyObject{return (T)w.FindName("Cross"+id);}
        Button B(string id){return E<Button>(id);}
        public static void Validate(string path,int game){
            if(game==VitaIndex){ValidateVita(path);return;}
            if(game==19){
                var root=Path.Combine(path,"SuperNeptuniaRPG_Data");
                var info=new FileInfo(Path.Combine(root,"app.info"));
                if(!info.Exists || info.Length>1024 || !File.ReadAllLines(info.FullName).SequenceEqual(new[]{"Artisan Studios","Super Neptunia™ RPG"}) ||
                   !File.Exists(Path.Combine(root,"resources.assets")) || !File.Exists(Path.Combine(root,"globalgamemanagers")) ||
                   !File.Exists(Path.Combine(root,"StreamingAssets","skinned","neptune.default")))
                    throw new InvalidDataException(L("Выберите папку Super Neptunia RPG, содержащую SuperNeptuniaRPG_Data.",
                        "Select the Super Neptunia RPG folder containing SuperNeptuniaRPG_Data."));
                return;
            }
            if(game==20){
                var root=Path.Combine(path,"resource");
                if(!File.Exists(Path.Combine(root,"masterWin64","GxArchivedFile051.dat")) ||
                   !File.Exists(Path.Combine(root,"masterWin64","GxArchivedTable051.csh")) ||
                   !File.Exists(Path.Combine(root,"finalizedWin64","SOUND","BGM00.xwb")))
                    throw new InvalidDataException(L("Выберите папку Megadimension Neptunia VIIR, содержащую resource.",
                        "Select the Megadimension Neptunia VIIR folder containing resource."));
                return;
            }
            if(game==18){
                if(!File.Exists(Path.Combine(path,PsModel(game,false))) || !File.Exists(Path.Combine(path,PsModel(game,true))) ||
                    !File.Exists(Path.Combine(path,"Data/StreamingAssets/aa/Switch/database_dbcharaplayer__qual_high_assets_all.bundle")))
                    throw new InvalidDataException("Hyperdimension Neptunia Unlimited · RomFS");
                return;
            }
            if(game==16 || game==17){
                var dirs=new[]{path}.Concat(Directory.EnumerateDirectories(path));
                if(game==16 && !dirs.Any(d=>File.Exists(Path.Combine(d,"CONTENTS","GAME2.cpk")) &&
                        File.Exists(Path.Combine(d,"sce_sys","param.json")) && new FileInfo(Path.Combine(d,"sce_sys","param.json")).Length<65536 &&
                        File.ReadAllText(Path.Combine(d,"sce_sys","param.json")).Contains(apps[game])))
                    throw new InvalidDataException("Neptunia ReVerse · PPSA02721");
                if(game==17 && !File.Exists(Path.Combine(path,"Data/StreamingAssets/aa/Switch/database_object_assets_all.bundle")) && !dirs.Any(d=>Directory.EnumerateFiles(d,"*0100A9001C042000*.nsz").Any()))
                    throw new InvalidDataException("SvS Switch · 0100A9001C042000 · NSZ / RomFS v0");
                return;
            }
            if(game>=13){ValidateDisc(path,game);return;}
            if(game==12){
                const string dir="CyberdimensionNeptunia4GoddessesOnline";
                foreach(string rel in new[]{dir+".exe",dir+"/Content/Paks/"+dir+"-WindowsNoEditor.pak"})
                    if(!File.Exists(Path.Combine(path,rel)))
                        throw new InvalidDataException(L("Выберите папку игры ","Select the game folder for ")+FourTitle+" · "+rel);
                return;
            }
            if(game==11){
                foreach(string rel in new[]{"bin/NeptuniaVirtualStars.exe","masterWin64/GxArchivedFile001.dat","masterWin64/GxArchivedFile053.dat","masterWin64/GxArchivedFile054.dat","masterWin64/GxArchivedTable001.csh","masterWin64/GxArchivedTable053.csh","masterWin64/GxArchivedTable054.csh"})
                    if(!File.Exists(Path.Combine(path,"resource",rel)))
                        throw new InvalidDataException(L("Выберите папку игры ","Select the game folder for ")+Stars+" · "+rel);
                return;
            }
            if(game==10){
                foreach(string rel in new[]{"Noire.exe","Data/Script/databaseA.bin","Data/"+SdBase,"Data/"+SdHdd})
                    if(!File.Exists(Path.Combine(path,rel)))
                        throw new InvalidDataException(L("Выберите папку игры ","Select the game folder for ")+Noire+" · "+rel);
                return;
            }
            if(game==9){
                string data=Path.Combine(path,"GameData");
                if(!Directory.Exists(data))data=path;
                foreach(string rel in new[]{Ninja+".exe","steam_appid.txt",Shinobi,"mdl/mdl.adf","binary/CharaModelConnecter.bin","mot/facial/pl000_face.tmo2"})
                    if(!File.Exists(Path.Combine(data,rel)))
                        throw new InvalidDataException(L("Выберите папку игры ","Select the game folder for ")+Ninja+" · "+rel);
                string app=Path.Combine(data,"steam_appid.txt");
                if(new FileInfo(app).Length>128 || File.ReadAllText(app).Trim()!=apps[game])throw new InvalidDataException(Ninja+" · Steam AppID");
                return;
            }
            if(game==8){
                foreach(string rel in new[]{"MegaTagmension Blanc.exe","data/Fnames/CharaP.fnm","data/"+School,"data/chara/00/g00Pro00_00.cat","data/ui/comtex.cat"})
                    if(!File.Exists(Path.Combine(path,rel)))
                        throw new InvalidDataException(L("Выберите папку игры ","Select the game folder for ")+MegaTag+" · "+rel);
                return;
            }
            if(game==7){
                foreach(string rel in new[]{"Neptunia.exe","Fnames/CharaP.fnm","cos/n00c00.cat","ui/action/act_face_g00.gxt"})
                    if(!File.Exists(Path.Combine(path,rel)))
                        throw new InvalidDataException(L("Выберите папку игры ","Select the game folder for ")+ActionU+" · "+rel);
                return;
            }
            if(game>=5){
                string product=game==6?Riders:Maker;
                string root=Path.Combine(path,product+"_Data");
                if(!File.Exists(Path.Combine(path,game==6?Riders+".exe":"MicrosoftGame.Config")) ||
                   !File.Exists(Path.Combine(root,"StreamingAssets","aa","catalog.json")) ||
                   !File.Exists(Path.Combine(root,"app.info")) ||
                   File.ReadLines(Path.Combine(root,"app.info")).LastOrDefault()!=product)
                    throw new InvalidDataException(L("Выберите папку PC-версии ","Choose the PC game folder for ")+product);
                return;
            }
            string file=Path.Combine(path,"Steam_appid.txt");
            string archive=game==3?"CONTENTS/GAME00000.pac":"data/GAME200000.pac";
            if(!File.Exists(file) || new FileInfo(file).Length>128 || File.ReadAllText(file).Trim()!=apps[game] ||
                !File.Exists(Path.Combine(path,archive)))
                throw new InvalidDataException(L("Выберите папку игры с ","Choose a game folder with ")+"Steam_appid.txt ("+apps[game]+") "+L("и","and")+" "+archive);
        }
        public CrossGame(Window parent,string executable,ManagerPreferences settings, string python, string scripts,Func<Window,string,int,string,object,Task> import,string svsRoot=null,CatalogRecord[] stock=null,WorldBridge bridge=null){
            poseGameRoot=svsRoot;
            cli=executable; preferences=settings; pythonExe=python;gmrScript=Path.Combine(scripts,"game_maker.py");
            using(var stream=typeof(CrossGame).Assembly.GetManifestResourceStream("CrossGame.xaml"))
                w=(Window)System.Windows.Markup.XamlReader.Load(stream);
            w.Owner=parent;EditorText.Apply(w);
            w.MaxWidth=SystemParameters.WorkArea.Width;w.MaxHeight=SystemParameters.WorkArea.Height;
            // Preserve a usable list when animation and fitting panels expand at high DPI.
            var optionScroll=E<ScrollViewer>("Options");
            Action fitOptions=()=>optionScroll.MaxHeight=Math.Max(65,w.ActualHeight-405);
            w.SizeChanged+=delegate{fitOptions();};
            w.Loaded+=delegate{fitOptions();};
            list=E<ListView>("List"); title=E<ComboBox>("Title");scope=E<ComboBox>("Scope");
            info=E<TextBlock>("Info");query=E<TextBox>("Query");progress=E<ProgressBar>("Progress");
            title.ItemsSource=SourceTitles();
            scope.ItemsSource=new[]{L("База и DLC","Base and DLC"),L("База","Base game"),"DLC"};
            scope.SelectedIndex=0;
            title.SelectedIndex=Math.Max(0,Array.FindIndex(apps,app=>!String.IsNullOrEmpty(preferences.Get("Rb"+(Array.IndexOf(apps,app)+1)))));
            var columns=((GridView)list.View).Columns;
            columns[1].Header=L("Путь в игре","Game path");columns[2].Header=L("Размер","Size");
            columns[3].Header=L("В архиве","Stored");columns[4].Header=L("Назначение","Purpose");
            SetupGroups(columns[5]);columns[6].Header=L("Архив","Archive");
            E<TextBlock>("Hint").Text=L("Путь, архив или ID","Path, archive or ID");
            w.Closing+=delegate(object o,System.ComponentModel.CancelEventArgs e){if(converting)e.Cancel=true;};
            B("Wizard").Content=L("В мастер героя","To hero wizard");
            B("People").Content=L("Выбрать героя…","Select character…");
            bool choosingClip=false;
            Func<bool,Task> loadPeople=async show=>{
                int game=title.SelectedIndex+1;
                var picker=E<ComboBox>("Person");
                try{
                    converting=true;w.IsEnabled=false;progress.IsIndeterminate=true;
                    info.Text=L("Чтение таблицы героев…","Reading character list…");
                    var start=EditorRuntime.Command(pythonExe,Path.Combine(scripts,"donor_people.py"),
                        StatusScreen.Argument(SourcePath(game))+" "+StatusScreen.Argument(cli)+" "+game);
                    var people=await Task.Run(()=>{
                        using(var p=Process.Start(start)){
                            var errors=p.StandardError.ReadToEndAsync();
                            var json=p.StandardOutput.ReadToEnd();p.WaitForExit();
                            if(p.ExitCode!=0)throw new InvalidDataException(errors.Result.Trim().Split('\n').Last());
                            return new System.Web.Script.Serialization.JavaScriptSerializer{MaxJsonLength=16*1024*1024}.Deserialize<Person[]>(json);
                        }
                    });
                    picker.ItemsSource=people;picker.IsEnabled=true;
                    if(show)picker.SelectedIndex=0;
                    info.Text=L("Героев ","Characters ")+people.Length;
                }catch(Exception ex){info.Text=ex.GetBaseException().Message;}
                finally{progress.IsIndeterminate=false;converting=false;w.IsEnabled=true;}
                if(show && picker.IsEnabled)picker.IsDropDownOpen=true;
            };
            B("People").Click+=async delegate{await loadPeople(true);};
            var slot=E<ComboBox>("Slot");
            var motion=E<ComboBox>("Motion");
            var pose=E<TextBox>("Pose");
            var expressive=E<CheckBox>("Expressive");
            expressive.Content=L("Моргание и речь","Blink and lip sync");
            expressive.ToolTip=L("Выберите движение и позу. Губы реагируют на WAV-реплики героя.","Select motion and pose. Lip sync follows hero WAV lines.");
            var combat=E<CheckBox>("Battle");
            var action=E<ComboBox>("Action");
            var fx=E<ComboBox>("Fx");
            var trigger=E<TextBox>("Time");
            combat.Content=L("Применять в бою","Use in combat");
            action.ItemsSource=new[]{L("Стартовая атака","First attack"),"30021 · Rapid","30031 · Power","30041 · Break"}
                .Concat(Enumerable.Range(0,10).Select(i=>(30051+i*20)+" · Combo "+(i+1)))
                .Concat(new[]{"30401 · SP 1","30501 · SP 2","30601 · SP 3"}).ToArray();
            E<TextBlock>("FxLabel").Text=L("Эффект","Effect");
            E<TextBlock>("TimeLabel").Text=L("Момент, %","Timing, %");
            Action refresh=delegate{
                action.IsEnabled=combat.IsChecked==true;
                fx.IsEnabled=action.IsEnabled && fx.Items.Count>1;
                trigger.IsEnabled=fx.IsEnabled && fx.SelectedIndex>0;
            };
            fx.SelectionChanged+=delegate{refresh();};
            combat.Checked+=delegate{refresh();};
            combat.Unchecked+=delegate{refresh();};
            motion.SelectionChanged+=delegate{
                expressive.IsEnabled=motion.SelectedIndex>0;
                B("Watch").IsEnabled=motion.SelectedIndex>0 && !String.IsNullOrEmpty(svsRoot);
                E<WrapPanel>("BattleBar").Visibility=motion.SelectedIndex>0?Visibility.Visible:Visibility.Collapsed;
                combat.IsChecked=false;
                action.SelectedIndex=0;
                fx.ItemsSource=new[]{L("Без эффекта","No effect")}.Concat(Player==null?new string[0]:Player.effects??new string[0]).ToArray();
                fx.SelectedIndex=0;trigger.Text="35";refresh();
            };
            var motionBar=E<WrapPanel>("MotionBar");
            E<TextBlock>("MotionTitle").Text=L("Движение","Motion");
            E<TextBlock>("FaceTitle").Text=L("Лицо · № позы","Face pose ID");
            E<TextBlock>("MotionHint").Text=L("Ctrl+M · воспроизвести на карте после экспорта","Ctrl+M · play on the field after export");
            var inherit=E<CheckBox>("Progression");
            SetupMoveSet(scripts,svsRoot,inherit,combat,slot);
            inherit.Content=L("Характеристики, рост и навыки","Import stats, growth and skills");
            inherit.ToolTip=L("Для совместимых героев. Несовпавшие навыки Switch сохраняют параметры SvS.","Compatible heroes only. Unmatched Switch skills retain SvS defaults.");
            var gear=E<FrameworkElement>("Gear");
            B("Bones").Content=L("Карта костей…","Bone mapping…");
            B("Bones").Click+=async delegate{
                if(Player==null || slot.SelectedIndex<0)return;
                int game=title.SelectedIndex+1;
                string form=Player.forms.Keys.ElementAt(slot.SelectedIndex);
                bool outfit=gear.Visibility==Visibility.Visible;
                try{
                    converting=true;w.IsEnabled=false;progress.IsIndeterminate=true;
                    info.Text=L("Чтение скелета…","Reading skeleton…");
                    int costume=outfit?GearId("Costume"):0;
                    var path=BonePath(game,Player.id,form,costume);
                    var start=EditorRuntime.Command(pythonExe,Path.Combine(scripts,"bone_mapping.py"),
                        StatusScreen.Argument(SourcePath(game))+" "+StatusScreen.Argument(cli)+" "+game+" "+
                        StatusScreen.Argument(Player.id)+" "+form+" "+costume+" "+(outfit?GearId("Accessory"):0)+" "+(outfit?GearId("Weapon"):0));
                    var json=await Task.Run(()=>{
                        using(var process=Process.Start(start)){
                            var errors=process.StandardError.ReadToEndAsync();
                            var result=process.StandardOutput.ReadToEnd();process.WaitForExit();
                            if(process.ExitCode!=0)throw new InvalidDataException(errors.Result.Trim().Split('\n').Last());
                            return result;
                        }
                    });
                    w.IsEnabled=true;progress.IsIndeterminate=false;
                    info.Text=EditBones(w,Player.name+" · "+slot.SelectedItem,json,path)?
                        L("Карта сохранена для выбранной формы.","Mapping saved for the selected form."):"";
                }catch(Exception e){info.Text=e.GetBaseException().Message;}
                finally{converting=false;progress.IsIndeterminate=false;w.IsEnabled=true;}
            };
            B("Watch").Content=L("▶ В 3D","▶ Preview");
            B("Watch").ToolTip=L("Выберите движение для просмотра на модели","Select a motion to preview on the model");
            ToolTipService.SetShowOnDisabled(B("Watch"),true);
            B("Watch").Click+=delegate{
                if(Player==null || slot.SelectedIndex<0 || motion.SelectedIndex<=0)return;
                int game=title.SelectedIndex+1;
                bool outfit=gear.Visibility==Visibility.Visible;
                string form=Player.forms.Keys.ElementAt(slot.SelectedIndex);
                BoneFile mapping;
                try{mapping=ReadBones(game,Player.id,form,outfit?GearId("Costume"):0);}
                catch(Exception e){info.Text=e.Message;return;}
                int when=35;
                if(trigger.IsEnabled && (!Int32.TryParse(trigger.Text,out when) || when<0 || when>99)){
                    info.Text=L("Момент эффекта от 0 до 99%.","Effect timing must be 0 to 99%.");return;
                }
                var options=new {slot=form,boneMap=mapping,motion=(string)motion.SelectedItem,pose=pose.Text.Trim(),expressive=expressive.IsChecked==true,
                    effect=fx.IsEnabled && fx.SelectedIndex>0?fx.SelectedItem.ToString():null,fxTime=when,
                    costume=outfit?GearId("Costume"):0,accessory=outfit?GearId("Accessory"):0,weapon=outfit?GearId("Weapon"):0};
                var packet=new {game=game,svs=svsRoot,person=Player.id,options=options};
                string encoded=Convert.ToBase64String(Encoding.UTF8.GetBytes(
                    new System.Web.Script.Serialization.JavaScriptSerializer().Serialize(packet))).Replace('+','-').Replace('/','_');
                var worn=outfit?E<ComboBox>("Costume").SelectedItem as OutfitPart:null;
                string displayedMesh=worn!=null && !String.IsNullOrEmpty(worn.mesh)?worn.mesh:Player.forms[form];
                string label=Player.name+" · "+slot.SelectedItem+" · "+motion.SelectedItem+(worn!=null?" · "+worn.ToString():"");
                var record=new CatalogRecord{kind="resource",name=label,en=label,
                    prefab=new GameAsset{asset="@motion/"+encoded,PreviewCaption=label,bundle=displayedMesh,pathID=motion.SelectedItem.ToString()}};
                ModelPreview.ShowSource(w,pythonExe,Path.Combine(scripts,"rebirth_preview.py"),SourcePath(game),record,cli);
            };
            var outfits=E<ComboBox>("Costume");
            Action updateOrigin=delegate{
                var picked=outfits.SelectedItem as OutfitPart;
                bool native=gear.Visibility==Visibility.Visible && picked!=null && picked.nativeClips!=null &&
                    motion.SelectedIndex>0 && picked.nativeClips.Contains((string)motion.SelectedItem);
                E<TextBlock>("MotionHint").Text=native?
                    L("Движение из основной модели героя","Motion from the character’s base model"):
                    L("Ctrl+M · воспроизвести на карте после экспорта","Ctrl+M · play on the field after export");
            };
            motion.SelectionChanged+=delegate{updateOrigin();};
            outfits.SelectionChanged+=delegate(object sender,SelectionChangedEventArgs args){
                if(Player==null || slot.SelectedIndex<0 || gear.Visibility!=Visibility.Visible ||
                   Player.forms.Keys.ElementAt(slot.SelectedIndex)!="normal" || Player.clips==null)return;
                var selected=outfits.SelectedItem as OutfitPart;
                var codes=(selected==null?null:selected.clips)??Player.clips["normal"];
                // Follow the item only while the search box still points at
                // the previous mesh. Keep user queries and clip searches intact.
                var old=args.RemovedItems.OfType<OutfitPart>().FirstOrDefault();
                string previous=old==null?Player.forms["normal"]:old.mesh;
                string current=selected==null?Player.forms["normal"]:selected.mesh;
                if(!choosingClip && sourceRows==null && (title.SelectedIndex<5 || title.SelectedIndex>=14 && title.SelectedIndex<=16) &&
                   !String.IsNullOrEmpty(current) && String.Equals(previous,query.Text,StringComparison.OrdinalIgnoreCase))
                    query.Text=current;
                var last=motion.SelectedItem as string;
                motion.ItemsSource=new[]{L("Из SvS","SvS")}.Concat(codes).ToArray();
                motion.SelectedIndex=Array.IndexOf(codes,last)+1;
                updateOrigin();
            };
            E<TextBlock>("CostumeLabel").Text=L("Костюм","Outfit");
            E<TextBlock>("AccessoryLabel").Text=L("Аксессуар","Accessory");
            E<TextBlock>("WeaponLabel").Text=L("Оружие","Weapon");
            slot.SelectionChanged+=delegate{
                B("Bones").Visibility=slot.SelectedIndex>=0 && HasBones(title.SelectedIndex+1)?Visibility.Visible:Visibility.Collapsed;
                int owner;
                inherit.Visibility=Player!=null && Int32.TryParse(Player.id,out owner) &&
                    ((title.SelectedIndex==5 || title.SelectedIndex==17) && owner>=1 && owner<=8 ||
                    title.SelectedIndex==18 && (owner==1 || owner>=11 && owner<=17))?Visibility.Visible:Visibility.Collapsed;
                gear.Visibility=Visibility.Collapsed;
                pose.Text="0";motion.ItemsSource=null;
                expressive.IsChecked=false;
                bool faces=title.SelectedIndex<5 || title.SelectedIndex>=14 && title.SelectedIndex<=16 || title.SelectedIndex==20;
                expressive.Visibility=pose.Visibility=E<TextBlock>("FaceTitle").Visibility=faces?Visibility.Visible:Visibility.Collapsed;
                if(Player==null || Player.clips==null || slot.SelectedIndex<0)return;
                var key=Player.forms.Keys.ElementAt(slot.SelectedIndex);
                if(key=="normal" && Player.gear!=null){
                    gear.Visibility=Visibility.Visible;
                    foreach(var kind in new[]{"Costume","Accessory","Weapon"}){
                        var pick=E<ComboBox>(kind);
                        var choices=Player.gear[kind.ToLowerInvariant()];
                        pick.ItemsSource=new object[]{L("По умолчанию","Default")}.Concat(choices.Cast<object>()).ToArray();
                        pick.SelectedIndex=0;
                        pick.IsEnabled=choices.Length!=0;
                    }
                }
                motion.ItemsSource=new[]{L("Из SvS","SvS")}.Concat(Player.clips[key]).ToArray();
                motion.SelectedIndex=0;
            };
            E<ComboBox>("Person").SelectionChanged+=delegate{
                var person=Player;
                inherit.IsChecked=false;
                slot.ItemsSource=null;
                motionBar.Visibility=person!=null && person.clips!=null?Visibility.Visible:Visibility.Collapsed;
                if(person==null)return;
                if(person.clips!=null){
                    slot.ItemsSource=person.forms.Keys.Select(k=>k=="normal"?L("Обычная","Base"):k.ToUpperInvariant()).ToArray();
                    slot.SelectedIndex=0;
                }
                B("Neptune").Content=L("Модель · 3D","Model · 3D");
                B("Wizard").ToolTip=person.name+" · "+String.Join(" / ",person.forms.Keys);
                E<TextBlock>("Forms").Text=!person.forms.ContainsKey("normal")?
                    L("HDD · обычная форма от прототипа SvS","HDD · SvS prototype base"):person.forms.ContainsKey("hdd")?
                    L("Обычная · HDD","Base · HDD")+(person.forms.ContainsKey("next")?" · NEXT":""):
                    L("Обычная форма · HDD от прототипа SvS","Base form · SvS prototype HDD");
                if(sourceRows!=null){
                    rows=sourceRows;sourceRows=null;scope.IsEnabled=true;
                    B("Banks").Content=L("Звук и видео","Audio and video");
                }
                if(choosingClip)return;
                scope.IsEnabled=title.SelectedIndex<11;
                Remember(true);BuildArchives();
                Restore(new ViewState{Game=title.SelectedIndex,Query=person.forms.Values.First()});
            };
            B("Wizard").Click+=async delegate {
                int game=title.SelectedIndex+1;
                timer.Stop();
                converting=true;
                w.IsEnabled=false;
                progress.IsIndeterminate=true;
                info.Text=L("Проверка моделей и сборка UnityFS…","Validating models and building UnityFS…");
                try{
                    object options=null;
                    if(Player!=null && slot.SelectedIndex>=0){
                        bool outfit=gear.Visibility==Visibility.Visible;
                        int time=35;
                        if(trigger.IsEnabled && (!Int32.TryParse(trigger.Text,out time) || time<0 || time>99))
                            throw new FormatException(L("Момент эффекта от 0 до 99%.","Effect timing must be 0 to 99%."));
                        options=new {progression=inherit.Visibility==Visibility.Visible && inherit.IsChecked==true,battle=combat.IsChecked==true,battleCode=action.SelectedIndex>0?Int32.Parse(action.SelectedItem.ToString().Substring(0,5)):0,
                            fxTime=time,effect=fx.IsEnabled && fx.SelectedIndex>0?fx.SelectedItem.ToString():null,
                            boneMap=ReadBones(game,Player.id,Player.forms.Keys.ElementAt(slot.SelectedIndex),outfit?GearId("Costume"):0),
                            moves=selectedMoves.Count==0?null:selectedMoves,
                            slot=Player.forms.Keys.ElementAt(slot.SelectedIndex),pose=pose.Text.Trim(),expressive=expressive.IsChecked==true && motion.SelectedIndex>0,
                            costume=outfit?GearId("Costume"):0,accessory=outfit?GearId("Accessory"):0,weapon=outfit?GearId("Weapon"):0,
                            motion=motion.SelectedIndex>0?(string)motion.SelectedItem:null};
                    }
                    await import(w,SourcePath(game),game,Player==null?null:Player.id,options);
                    Filter();
                }catch(Exception e){info.Text=e.GetBaseException().Message;}
                finally{progress.IsIndeterminate=false;converting=false;w.IsEnabled=true;}
            };
            B("Items").Content=L("Предметы","Items");
            B("Items").Click+=delegate{new ItemBrowser(this).Show();};
            B("Neptune").Content=L("Нептун · 3D","Neptune · 3D");
            B("Neptune").Click+=delegate {
                int game=title.SelectedIndex;
                Func<int,string,GameAsset> form=(id,role)=>new GameAsset{
                    asset=game>=19?DefaultPlayerAsset(game,role):game>=13?PsModel(game,role=="hdd"):game==12?(role=="normal"?FourNormal:FourHdd):game==11?(role=="normal"?StarsNormal:StarsHdd):game==10?(role=="normal"?SdBase:SdHdd):game==9?Shinobi:game==8?(role=="normal"?School:Purple):game==7?(role=="normal"?"cos/n00c00.cat":"cos/g00c00.cat"):game==6?RiderAsset:game==5?MakerAsset(id):"model/chara/"+id.ToString("000")+"/002.ism2",role=role,modelId=id
                };
                string edition=game==12?"4 Goddesses Online":game==10?Noire:game==9?"Ninja Wars":game==8?"MegaTagmension":game==7?"Action Unleashed":game==6?"Riders VS Dogoos":game==5?"Game Maker REvolution":game==4?"Sega Hard Girls":title.SelectedItem.ToString();
                var hero=new CatalogRecord{kind="hero",name="Нептун · "+edition,en="Neptune · "+edition,
                    id=game>=13?(game==14?5:1):game==11?11:game==10?2:game>=7?0:game==4?2:1,prefab=form(game>=19?1:game>=13?PsNormal[game-13]:game==12?0:game==11?510:game==10?2:game==8?3:game==7?0:game==6?101:game==5?100:game==2||game==3?1:5,"normal"),prefabVariants=game==6?new GameAsset[0]:game==3 || game==20?
                        new[]{form(301,"hdd"),form(303,"next")}:new[]{form(game==19?101:game>=13?PsHdd[game-13]:game==12?8:game==11?550:game==10?7:game==8?6:game==7?3:game==5?110:game>=2?301:315,"hdd")}};
                if(game==9){
                    hero.name="Пурпурное Сердце · Ninja Wars";
                    hero.en="Purple Heart · Ninja Wars";
                    hero.prefab=form(0,"hdd");
                    hero.prefabVariants=new GameAsset[0];
                }
                var selected=Player;
                if(selected!=null){
                    bool outfit=gear.Visibility==Visibility.Visible;
                    string suffix=slot.SelectedIndex<0?"":"?options="+String.Join(",",new[]{outfit?GearId("Costume"):0,
                        outfit?GearId("Accessory"):0,outfit?GearId("Weapon"):0})+","+pose.Text.Trim()+","+selected.forms.Keys.ElementAt(slot.SelectedIndex);
                    Func<string,GameAsset> sourceForm=role=>new GameAsset{asset="@player/"+(game+1)+"/"+selected.id+"/"+role+"/"+selected.forms[role]+suffix,role=role,modelId=ModelNumber(selected,role)};
                    string first=slot.SelectedIndex>=0?selected.forms.Keys.ElementAt(slot.SelectedIndex):selected.forms.ContainsKey("normal")?"normal":selected.forms.Keys.First();
                    hero.id=int.Parse(selected.id);
                    hero.name=hero.en=selected.name+" · "+edition;
                    hero.prefab=sourceForm(first);
                    hero.prefabVariants=selected.forms.Keys.Where(k=>k!=first).Select(sourceForm).ToArray();
                }
                if(selected==null && rows!=null){
                    var catalog=sourceRows??rows;
                    foreach(var asset in new[]{hero.prefab}.Concat(hero.prefabVariants)){
                        var match=catalog.Where(r=>r.Links!=null).SelectMany(r=>r.Links)
                            .FirstOrDefault(x=>x.kind=="body" && x.player==hero.id.ToString() && x.slot==asset.role);
                        if(match!=null)asset.asset=match.Asset(game+1);
                    }
                }
                AddQuickCostumes(hero,game+1,selected,selected!=null && gear.Visibility==Visibility.Visible ?
                    new[]{GearId("Costume"),GearId("Accessory"),GearId("Weapon")}:null);
                ModelPreview.ShowSource(w,python,Path.Combine(scripts,"rebirth_preview.py"),SourcePath(game+1),hero,cli);
            };
            InitVitaFilter();
            B("Scan").Content=L("Обновить","Refresh");B("Back").Content=L("← Назад","← Back");
            B("Stop").Content=L("Отмена","Cancel");B("Copy").Content=L("Копировать ID","Copy ID");
            B("Back").Click+=delegate {w.Close();};
            B("Stop").Click+=delegate {Cancel();};
            B("Scan").Click+=delegate {lock(modelSets)modelSets.Clear();Scan();};
            B("Copy").Click+=delegate {
                var row=list.SelectedItem as Row;
                if(row!=null)try{Clipboard.SetText(row.Id);info.Text=L("Скопировано  ","Copied  ")+row.Id;}
                catch(System.Runtime.InteropServices.ExternalException ex){info.Text=ex.Message;}
            };
            B("Banks").Content=L("Звук и видео","Audio and video");
            B("Banks").ToolTip=L("Озвучка, музыка и видео из игры","Game voices, music and movies");
            B("ToMedia").Content=L("Открыть в медиатеке","Show in media library");
            B("ToMedia").Click+=delegate{OpenMediaForSelection();};
            B("Banks").Click+=async delegate{
                var origin=mediaOrigin;
                int? track=mediaTrack;
                mediaOrigin=null;mediaTrack=null;
                StopStream();
                if(converting || rows==null)return;
                try{
                    converting=true;w.IsEnabled=false;progress.IsIndeterminate=true;
                    int g=title.SelectedIndex+1;
                    if(sourceRows==null){
                        info.Text=L("Чтение каталога медиа…","Reading media index…");
                        var clips=await Transfer(Path.Combine(scripts,"donor_media.py"),
                            new[]{SourcePath(g),cli,g.ToString(),"@banks","-", "0","-","-1"});
                        var sounds=clips.clips.Concat(clips.extra??new object[0][]).Select(c=>{
                            string key=c[0].ToString(),i=c[1].ToString(),name=Path.GetFileNameWithoutExtension(key);
                            if(g>5 || c.Length==5){
                                string role=c[4].ToString();
                                return new Row{Archive=key,Index=i,Name=c[3].ToString(),Id=apps[g-1]+"/"+key+"#"+i,
                                    StoredIsSize=true,Bytes=c[2].ToString(),Stored=c[2].ToString(),
                                    Kind=role=="video"?Group.Video:Group.Audio,Role=role=="music"?L("Музыка","Music"):role=="video"?L("Видео","Video"):
                                        role=="voice"?L("Озвучка","Voice"):L("Звук","Audio"),Icon=role=="video"?"\uE714":"\uE8D6"};
                            }
                            double length=Convert.ToDouble(c[3]);
                            bool music=name=="BGM" || name=="JINGLE";
                            bool voice=name.Contains("CHARA") || name.Contains("EVENT") || name.Contains("BATTLE") || name.Contains("BONUS") || name.Contains("SYSTEM");
                            bool se=name=="SE" || name=="SOUND_S";
                            return new Row{Archive=key,Index=i,Name=name+"  #"+i+"  ·  "+length.ToString("0.00")+L(" с"," s")+"  ·  "+c[4]+L(" кан."," ch")+"  ·  "+c[5]+L(" Гц"," Hz"),
                                Id=apps[g-1]+"/"+key+"#"+i,Bytes=c[2].ToString(),Stored=c[2].ToString(),StoredIsSize=true,
                                Kind=Group.Audio,Role=music?L("Музыка","Music"):voice?L("Озвучка","Voice"):se?L("Звуковые эффекты","Sound effects"):L("Звук","Audio"),Icon="\uE8D6"};
                        }).ToArray();
                        if(sounds.Length==0)throw new InvalidDataException(L("Медиа не найдены.","No media found."));
                        foreach(var clip in sounds){
                            clip.SubjectGroup=clip.Kind;
                            string caption,hint,key=clip.Archive+"#"+clip.Index;
                            if(clips.labels!=null && clips.labels.TryGetValue(key,out caption))
                                clip.ModelSearch=clip.ModelLabel=caption;
                            if(g<=3 && clips.inferredRoles!=null && clips.inferredRoles.TryGetValue(key,out hint)){
                                if(hint=="music")clip.Role=L("Музыка · по признакам","Music · inferred");
                                if(hint=="voice")clip.Role=L("Озвучка · по признакам","Voice · inferred");
                            }
                        }
                        if(origin!=null)FocusMedia(g,sounds,origin,track);
                        sourceRows=rows;rows=sounds;
                        B("Banks").Content=L("Все файлы","All files");
                    }else{
                        rows=sourceRows;sourceRows=null;
                        B("Banks").Content=L("Звук и видео","Audio and video");
                    }
                    scope.IsEnabled=sourceRows==null && g<12;
                    MediaChanged();
                }catch(Exception ex){bankTarget=null;info.Text=ex.GetBaseException().Message;}
                finally{converting=false;progress.IsIndeterminate=false;w.IsEnabled=true;}
            };
            B("Media").Content=L("Импорт медиа","Import media");
            B("Media").Click+=async delegate{
                var row=list.SelectedItem as Row;
                if(row==null || converting)return;
                try{
                    converting=true;w.IsEnabled=false;progress.IsIndeterminate=true;
                    info.Text=L("Чтение медиа…","Reading media…");
                    int g=title.SelectedIndex+1;
                    string script=Path.Combine(scripts,"donor_media.py");
                    string[] args={SourcePath(g),cli,g.ToString(),row.Archive,row.Name,row.Index,
                        Path.Combine(EditorRuntime.Projects,"Imports","Media"),Tracks.SelectedValue as string??row.PreferredWave??"-1"};
                    var result=await Transfer(script,args);
                    if(result.waves!=null){
                        var pick=new ComboBox{ItemsSource=result.waves,DisplayMemberPath="Value",SelectedValuePath="Key",SelectedIndex=0,Margin=new Thickness(10)};
                        var panel=new StackPanel();
                        var choose=new Window{Owner=w,Width=480,SizeToContent=SizeToContent.Height,Title=L("Звуковая дорожка","Audio track"),WindowStartupLocation=WindowStartupLocation.CenterOwner,Content=panel};
                        var confirm=new Button{Content=B("Media").Content,Margin=new Thickness(10),IsDefault=true};
                        confirm.Click+=delegate{choose.DialogResult=true;};
                        panel.Children.Add(pick);panel.Children.Add(confirm);
                        w.IsEnabled=true;
                        if(choose.ShowDialog()!=true || pick.SelectedValue==null){info.Text=row.Name;return;}
                        w.IsEnabled=false;
                        args[7]=(string)pick.SelectedValue;
                        result=await Transfer(script,args);
                    }
                    mediaFile=result.path;
                    info.Text=L("Сохранено ","Saved ")+ModDisplay.Size(result.size)+"\n"+mediaFile;
                    B("MediaPath").Visibility=Visibility.Visible;
                }catch(Exception ex){info.Text=ex.GetBaseException().Message;}
                finally{converting=false;progress.IsIndeterminate=false;w.IsEnabled=true;}
            };
            SetupStreams();
            B("Package").Content=L("Содержимое пакета","Browse package");
            B("Package").Click+=delegate{ShowPackage();};
            B("Data").Content=L("Открыть данные","View data");
            B("Data").Click+=delegate{ShowData();};
            B("Cell").Content=L("Участок в 3D","Preview cell");
            B("Cell").Click+=delegate{
                var row=list.SelectedItem as Row;
                if(row==null || converting)return;
                int g=title.SelectedIndex+1;
                string name=Path.GetDirectoryName(row.Name);
                int number=Int32.Parse(name.Split(Path.DirectorySeparatorChar).Reverse().Skip(1).First());
                var record=new CatalogRecord{kind="map",id=number,name=name,en=name,
                    prefab=new GameAsset{asset="@world.glb",role="normal",modelId=number},prefabVariants=new GameAsset[0]};
                ModelPreview.ShowSource(w,python,Path.Combine(scripts,"rebirth_preview.py"),
                    SourcePath(g)+"|@cell/"+g+"/"+row.Index+"/"+row.Name,record,cli);
            };
            B("MediaPath").Content=L("Копировать путь","Copy path");
            B("MediaPath").Click+=delegate{
                try{Clipboard.SetText(mediaFile);info.Text=mediaFile;}catch(Exception ex){info.Text=ex.Message;}
            };
            B("World").Content=L("Участок GLB","Cell GLB");
            B("Location").Content=L("Вся локация","Whole map");
            B("OpenWorld").Content=L("Открыть карту…","Open map…");
            string scenes=Path.Combine(EditorRuntime.Projects,"Imports","World");
            Action<Window,string> openWorld=(mapOwner,file)=>{
                var selection=file.Split('|');
                var name=Path.GetFileNameWithoutExtension(selection[0]);
                int number;
                var match=System.Text.RegularExpressions.Regex.Match(name,@"map-(\d+)");
                Int32.TryParse(match.Groups[1].Value,out number);
                var part=System.Text.RegularExpressions.Regex.Match(name,@"map-\d+-(\d+)");
                if(match.Success)name=L("Локация ","Map ")+match.Groups[1].Value+(part.Success?L(" · Участок "," · Section ")+part.Groups[1].Value:"");
                if(selection.Length==2)name=L("Локация ","Map ")+match.Groups[1].Value+L(" · Участок "," · Section ")+selection[1].Replace(":nav"," · NavMesh").Replace(":ground",L(" · Коллизии мира"," · World collision")).Replace(":camera",L(" · Коллизии камеры"," · Camera collision"));
                var location=new CatalogRecord{kind="map",id=number,name=name,en=name,
                    prefab=new GameAsset{asset="@world.glb",role="normal",modelId=number},prefabVariants=new GameAsset[0]};
                ModelPreview.ShowSource(mapOwner,python,Path.Combine(scripts,"rebirth_preview.py"),file,location,cli,svsRoot,stock,bridge);
            };
            Action<string,Imported> browse=(path,result)=>{
                var panel=new StackPanel{Margin=new Thickness(14)};
                var dialog=new Window{Owner=w,Width=510,SizeToContent=SizeToContent.Height,Title=Path.GetFileName(path),
                    WindowStartupLocation=WindowStartupLocation.CenterOwner,Content=panel};
                var summary=new TextBlock{TextWrapping=TextWrapping.Wrap,Margin=new Thickness(0,0,0,12),
                    Text=result.cells.Length+L(" участков"," sections")+" · "+result.objects+L(" объектов"," objects")+
                    " · "+result.triangles+L(" треугольников"," triangles")+"\n"+ModDisplay.Size(result.size)+
                    L(" · Экономия на текстурах "," · Texture savings ")+ModDisplay.Size(result.reused)+
                    L("\nПропущено моделей ","\nSkipped models ")+result.skipped+L(" · Нет текстур "," · Missing textures ")+result.missing};
                string[] titles=EditorText.English?result.titlesEn:result.titlesRu;
                var cellNames=result.cells.Select((key,i)=>new KeyValuePair<string,string>(key,
                    titles!=null && i<titles.Length && !String.IsNullOrWhiteSpace(titles[i])?titles[i]:key)).ToArray();
                var listCells=new ListBox{DisplayMemberPath="Value",SelectedValuePath="Key",
                    ItemsSource=cellNames,MaxHeight=280,SelectedIndex=Math.Max(0,Array.IndexOf(result.cells,result.selected))};
                var viewCell=new Button{Content=L("Открыть участок в 3D","View section in 3D"),Padding=new Thickness(8),Margin=new Thickness(0,10,0,0),IsDefault=true};
                var layers=new ComboBox{Margin=new Thickness(0,10,0,0),MinHeight=30};
                var navPanel=new StackPanel{Margin=new Thickness(0,8,0,0)};
                var options=new WrapPanel();
                Func<string,string,TextBox> field=(caption,value)=>{
                    var col=new StackPanel{Margin=new Thickness(0,0,8,0)};
                    col.Children.Add(new TextBlock{Text=caption});
                    var fieldBox=new TextBox{Text=value,Width=85,MinHeight=27};
                    col.Children.Add(fieldBox);options.Children.Add(col);return fieldBox;
                };
                var incline=field(L("Уклон, °","Slope, °"),"45");
                var stepHeight=field(L("Ступень, м","Step, m"),"0.3");
                var bodyRadius=field(L("Радиус, м","Radius, m"),"0.25");
                var headroom=field(L("Рост, м","Height, m"),"1.8");
                var normal=new ComboBox{ItemsSource=new string[]{L("Вверх","Up"),L("Вниз","Down"),L("Обе стороны","Both sides")},SelectedIndex=0,Width=134,MinHeight=27};
                var normalField=new StackPanel();
                normalField.Children.Add(new TextBlock{Text=L("Нормали","Normals")});normalField.Children.Add(normal);options.Children.Add(normalField);
                navPanel.Children.Add(options);
                var navStatus=new TextBlock{TextWrapping=TextWrapping.Wrap,Margin=new Thickness(0,5,0,4)};
                navPanel.Children.Add(navStatus);
                var navButton=new Button{Content=L("Построить и сохранить NavMesh","Build and save NavMesh"),MinHeight=32};
                navPanel.Children.Add(navButton);
                var navDetails=new Expander{Header=L("Проходимость · NavMesh","Walkability · NavMesh"),Content=navPanel,Margin=new Thickness(0,8,0,0)};
                var sides=new string[]{"up","down","both"};
                if(result.nav==null)result.nav=new Imported[result.cells.Length];
                var inv=System.Globalization.CultureInfo.InvariantCulture;
                Action refreshNav=()=>{
                    int i=listCells.SelectedIndex;
                    var state=i>=0?result.nav[i]:null;
                    navDetails.Visibility=i>=0 && result.ground!=null && !String.IsNullOrEmpty(result.ground[i])?Visibility.Visible:Visibility.Collapsed;
                    if(state==null || state.side=="invalid"){
                        navStatus.Text=state==null?L("Для участка ещё нет сетки.","This section has no navigation mesh."):L("Сетка повреждена или устарела. Перестройте её.","Stale or corrupt mesh. Rebuild to continue.");
                        return;
                    }
                    incline.Text=state.slope.ToString(inv);stepHeight.Text=state.step.ToString(inv);bodyRadius.Text=state.radius.ToString(inv);
                    headroom.Text=(state.height>0?state.height:1.8).ToString(inv);
                    normal.SelectedIndex=Math.Max(0,Array.IndexOf(sides,state.side));
                    navStatus.Text=state.triangles+L(" треуг. · "," triangles · ")+state.portals+L(" переходов · "," portals · ")+state.regions+L(" обл."," regions")+L(" · Красным отмечены препятствия."," · Blocked areas are red.");
                    layers.Items.Add(new ComboBoxItem{Content=L("Проходимая поверхность · NavMesh","Walkable surface · NavMesh"),Tag=":nav"});
                };
                var logicInfo=new TextBlock{TextWrapping=TextWrapping.Wrap,Margin=new Thickness(0,5,0,0)};
                Action layerList=()=>{
                    int i=listCells.SelectedIndex;
                    var logic=result.logic!=null && i>=0 && i<result.logic.Length?result.logic[i]:null;
                    logicInfo.Text=logic==null?L("Без исходной расстановки","No source layout"):
                        L("Расстановок ","Layouts ")+logic.maps.Length+L(" · Объектов в первой "," · Objects in first ")+logic.logicCount+
                        L(" · Нужна привязка SvS "," · Need SvS binding ")+logic.unbound+
                        (logic.mechanisms>0?L(" · Выключатель → дверь "," · Switch → door ")+logic.mechanisms:"");
                    int old=layers.SelectedIndex;
                    layers.Items.Clear();
                    layers.Items.Add(new ComboBoxItem{Content=L("Объекты локации","Map objects"),Tag=""});
                    Action<string[],string,string> add=(data,mode,titleText)=>{
                        if(data==null || i<0 || i>=data.Length || String.IsNullOrEmpty(data[i]))return;
                        string detail=data[i].Replace("source ",L("из игры · ","source · ")).Replace("generated ",L("построено · ","generated · ")).Replace("shared ",L("общая сетка · ","shared mesh · "));
                        layers.Items.Add(new ComboBoxItem{Content=titleText+" · "+detail,Tag=":"+mode});
                    };
                    add(result.ground,"ground",L("Коллизии мира","World collision"));
                    add(result.camera,"camera",L("Коллизии камеры","Camera collision"));
                    refreshNav();
                    layers.SelectedIndex=old>=0 && old<layers.Items.Count?old:0;
                };
                navButton.Click+=async delegate{
                    int i=listCells.SelectedIndex;
                    if(i<0)return;
                    try{
                        panel.IsEnabled=false;
                        var values=new[]{incline.Text,stepHeight.Text,bodyRadius.Text,headroom.Text}.Select(a=>Double.Parse(a.Replace(',','.'),System.Globalization.NumberStyles.Float,inv)).ToArray();
                        if(values.Any(a=>Double.IsNaN(a)||a<0)||values[0]>85||values[1]>5||values[2]>5||values[3]<.1||values[3]>20)throw new FormatException();
                        navStatus.Text=L("Построение…","Building…");
                        var updated=await Transfer(Path.Combine(scripts,"world_nav.py"),new[]{path,result.cells[i],values[0].ToString(inv),values[1].ToString(inv),values[2].ToString(inv),sides[normal.SelectedIndex],values[3].ToString(inv)});
                        result.nav[i]=updated;layerList();layers.SelectedIndex=layers.Items.Count-1;
                    }catch(FormatException){navStatus.Text=L("Уклон 0–85°, высота ступени и радиус 0–5 м, рост 0,1–20 м.","Slope 0–85°, step and radius 0–5 m, height 0.1–20 m.");}
                    catch(Exception ex){
                        var reason=ex.GetBaseException().Message;
                        navStatus.Text=reason.EndsWith("NavMesh · 0")?L("Нет проходимых граней. Проверьте уклон и нормали.","No walkable faces. Check slope and normals."):reason;
                    }finally{panel.IsEnabled=true;}
                };
                listCells.SelectionChanged+=delegate{layerList();};
                layerList();
                Action show=()=>{if(listCells.SelectedValue!=null)openWorld(dialog,path+"|"+listCells.SelectedValue+((ComboBoxItem)layers.SelectedItem).Tag);};
                viewCell.Click+=delegate {show();};
                listCells.MouseDoubleClick+=delegate {show();};
                panel.Children.Add(summary);panel.Children.Add(listCells);panel.Children.Add(logicInfo);panel.Children.Add(layers);panel.Children.Add(navDetails);panel.Children.Add(viewCell);
                var exportWorld=new Button{Content=L("Экспорт участка в .svsmod","Export section as .svsmod"),MinHeight=30,Margin=new Thickness(0,6,0,0)};
                var resultBox=new TextBox{IsReadOnly=true,TextWrapping=TextWrapping.Wrap,BorderThickness=new Thickness(0),MaxHeight=108,
                    VerticalScrollBarVisibility=ScrollBarVisibility.Auto,Text=L("Геометрия, NPC, враги, события и навигация. F6 у портала. F7 — вход или выход. Shift+F7 — следующий участок, Ctrl+Shift+F7 — предыдущий.",
                    "Geometry, NPCs, enemies, events and navigation. F6 near a portal. F7 enters or exits. Shift+F7 advances, Ctrl+Shift+F7 goes back.")};
                exportWorld.Click+=async delegate{
                    var selected=listCells.SelectedValue as string;
                    if(selected==null)return;
                    panel.IsEnabled=false;
                    resultBox.Text=L("Сборка…","Building…");
                    try{
                        var report=await Transfer(Path.Combine(scripts,"world_runtime.py"),new[]{path,selected,Path.GetDirectoryName(cli),svsRoot});
                        resultBox.Text=report.triangles+" △ · F7 · "+L("Переходы по F6 ","F6 links ")+report.portals+" · NPC "+report.npcs+" · "+L("Враги ","Enemies ")+report.enemies+" · "+L("Сценарии ","Events ")+report.events+
                            (report.unbound==0?"":"\n"+L("Без ID SvS, пропущено ","Skipped without SvS ID ")+report.unbound)+" · "+L("Осталось только в редакторе объектов ","Objects left in editor only ")+report.excluded+"\n"+report.path;
                        info.Text=resultBox.Text;
                    }catch(Exception e){resultBox.Text=e.GetBaseException().Message;}
                    finally{panel.IsEnabled=true;}
                };
                panel.Children.Add(exportWorld);panel.Children.Add(WorldPanel(dialog,panel,resultBox,path,listCells,scripts,svsRoot));panel.Children.Add(resultBox);
                dialog.MaxHeight=SystemParameters.WorkArea.Height;
                dialog.Content=null;
                dialog.Content=new ScrollViewer{Content=panel,VerticalScrollBarVisibility=ScrollBarVisibility.Auto};
                dialog.ShowDialog();
            };
            string worldScript=Path.Combine(scripts,"world_project.py");
            B("NewWorld").Content=L("Новая карта…","New map…");
            B("NewWorld").Click+=async delegate{
                if(converting)return;
                var panel=new StackPanel{Margin=new Thickness(18)};
                var dialog=new Window{Owner=w,Width=395,SizeToContent=SizeToContent.Height,Title=L("Новая локация","New location"),
                    WindowStartupLocation=WindowStartupLocation.CenterOwner,Content=panel};
                Func<string,string,TextBox> numberBox=(label,initial)=>{
                    panel.Children.Add(new TextBlock{Text=label});
                    var field=new TextBox{Text=initial,MaxLength=6,Margin=new Thickness(0,4,0,10)};
                    panel.Children.Add(field);return field;
                };
                var code=numberBox(L("ID карты · 1–999999","Map ID · 1–999999"),"910001");
                var width=numberBox(L("Ширина, м · 8–256","Width, m · 8–256"),"64");
                var depth=numberBox(L("Длина, м · 8–256","Length, m · 8–256"),"48");
                var style=new ComboBox{ItemsSource=new[]{L("Сетка 1 м","1 m grid"),L("Трава","Grass"),L("Песок","Sand"),L("Плитка","Tile")},SelectedIndex=0};
                panel.Children.Add(style);
                panel.Children.Add(new TextBlock{Text=L("Планировка","Layout"),Margin=new Thickness(0,8,0,4)});
                var layout=new ComboBox{ItemsSource=new[]{L("Открытая площадка","Open terrain"),L("Интерьер · зал","Interior · hall"),
                    L("Интерьер · две комнаты","Interior · two rooms"),L("Интерьер · холл и две комнаты","Interior · hall and two rooms")},SelectedIndex=0};
                panel.Children.Add(layout);
                var ceiling=numberBox(L("Высота потолка, м · 3–12","Ceiling height, m · 3–12"),"4");
                var door=numberBox(L("Ширина проёма, м · 1–6","Doorway width, m · 1–6"),"2");
                ceiling.IsEnabled=door.IsEnabled=false;
                layout.SelectionChanged+=delegate{ceiling.IsEnabled=layout.SelectedIndex>0;door.IsEnabled=layout.SelectedIndex>=2;};
                var hint=new TextBlock{TextWrapping=TextWrapping.Wrap,Margin=new Thickness(0,12,0,10),Text=L(
                    "Нулевые координаты в центре карты. Каждая карта сохраняется отдельно, даже при совпадении ID.",
                    "The origin is at the centre. Each map gets a separate file even when IDs match.")};
                panel.Children.Add(hint);
                var create=new Button{IsDefault=true,Content=L("Создать карту","Create map")};
                panel.Children.Add(create);
                create.Click+=delegate{
                    foreach(var box in new[]{code,width,depth,ceiling,door}){
                        if(!box.IsEnabled)continue;
                        int val,min=box==code||box==door?1:box==ceiling?3:8,max=box==code?999999:box==ceiling?12:box==door?6:256;
                        if(!Int32.TryParse(box.Text,out val) || val<min || val>max){
                            hint.Text=L("Введите целое число в указанном диапазоне.","Enter a whole number within range.");box.Focus();box.SelectAll();return;
                        }
                        box.Text=val.ToString(System.Globalization.CultureInfo.InvariantCulture);
                    }
                    dialog.DialogResult=true;
                };
                if(dialog.ShowDialog()!=true)return;
                try{
                    converting=true;w.IsEnabled=false;progress.IsIndeterminate=true;
                    var result=await Transfer(worldScript,new[]{"--new",scenes,code.Text,width.Text,depth.Text,new[]{"grid","grass","sand","tiles"}[style.SelectedIndex],
                        new[]{"open","hall","pair","suite"}[layout.SelectedIndex],ceiling.IsEnabled?ceiling.Text:"4",door.IsEnabled?door.Text:"2"});
                    info.Text=result.path;
                    w.IsEnabled=true;browse(result.path,result);
                }catch(Exception ex){info.Text=ex.GetBaseException().Message;}
                finally{converting=false;w.IsEnabled=true;progress.IsIndeterminate=false;}
            };
            B("OpenWorld").Click+=async delegate{
                var dialog=new Microsoft.Win32.OpenFileDialog{Filter="Planeptune Studio|*.svsworld;*.glb",InitialDirectory=scenes};
                if(dialog.ShowDialog(w)!=true)return;
                try{
                    if(dialog.FileName.EndsWith(".glb",StringComparison.OrdinalIgnoreCase))openWorld(w,dialog.FileName);
                    else browse(dialog.FileName,await Transfer(worldScript,new[]{dialog.FileName}));
                }catch(Exception ex){info.Text=ex.GetBaseException().Message;}
            };
            B("Location").Click+=async delegate{
                var row=list.SelectedItem as Row;
                if(row==null || converting)return;
                try{
                    converting=true;w.IsEnabled=false;progress.IsIndeterminate=true;
                    int g=title.SelectedIndex+1;
                    info.Text=L("Сборка всех участков и общих текстур…","Collecting sections and shared textures…");
                    var result=await Transfer(worldScript,new[]{SourcePath(g),cli,g.ToString(),row.Name,scenes});
                    info.Text=result.path;
                    w.IsEnabled=true;browse(result.path,result);
                }catch(Exception ex){info.Text=ex.GetBaseException().Message;}
                finally{converting=false;w.IsEnabled=true;progress.IsIndeterminate=false;}
            };
            B("World").Click+=async delegate{
                var row=list.SelectedItem as Row;
                if(row==null || converting)return;
                try{
                    converting=true;w.IsEnabled=false;progress.IsIndeterminate=true;
                    info.Text=L("Сборка геометрии и текстур участка…","Collecting geometry and textures…");
                    var result=await Transfer(Path.Combine(scripts,"donor_world.py"),
                        new[]{SourcePath(title.SelectedIndex+1),cli,row.Name,scenes});
                    info.Text=result.triangles+L(" треугольников"," triangles")+"  ·  "+ModDisplay.Size(result.size)+
                        L("  ·  Пропущено моделей ","  ·  Skipped meshes ")+result.skipped+
                        L("  ·  Нет текстур ","  ·  Missing textures ")+result.missing+"\n"+result.path;
                    w.IsEnabled=true;
                    openWorld(w,result.path);
                }catch(Exception ex){info.Text=ex.GetBaseException().Message;}
                finally{converting=false;progress.IsIndeterminate=false;w.IsEnabled=true;}
            };
            SetupFitting(import==null ? null : new Func<ModelLink,Task>(async link=>{
                if(converting || fittingParts.Count==0)return;
                int game=title.SelectedIndex+1;
                timer.Stop();
                converting=true;w.IsEnabled=false;progress.IsIndeterminate=true;
                info.Text=L("Сборка комплекта для мастера…","Building outfit for the wizard…");
                try{
                    var options=new {slot=link.slot,targetPath=link.path,
                        costume=(game<=7 || game==12 || game>=15 && game<=17 || game==21) && link.kind=="costume"?link.id:0,fitting=fittingParts.Values.ToArray()};
                    await import(w,SourcePath(game),game,link.player,options);
                    Filter();
                }catch(Exception ex){info.Text=ex.GetBaseException().Message;}
                finally{progress.IsIndeterminate=false;converting=false;w.IsEnabled=true;}
            }));
            var modelButton=B("Model");
            var rigButton=B("Rig");
            rigButton.Click+=delegate{
                var row=list.SelectedItem as Row;
                if(row==null || rigButton.Visibility!=Visibility.Visible)return;
                int game=title.SelectedIndex+1;
                PinModel(game,row);
                SetPinButton(rigButton,game,row,true);
                E<TextBlock>("PreviewHint").Text=L("Модель выбрана. Откройте клип и нажмите «На модели».",
                    "Model selected. Open a clip, then choose On model.");
            };
            modelButton.Content=L("Открыть в 3D","View in 3D");
            modelButton.ToolTip=L("Выбранная модель · двойной щелчок или Enter","Selected model · double-click or Enter");
            modelButton.Click+=delegate{
                var row=list.SelectedItem as Row;
                if(row==null || modelButton.Visibility!=Visibility.Visible)return;
                int game=title.SelectedIndex+1;
                string archive=Convert.ToBase64String(Encoding.UTF8.GetBytes(row.Archive)).Replace('/','_').Replace('+','-');
                var resource=new GameAsset{asset="@file/"+game+"/"+row.Index+"/"+archive+"/"+row.Name,bundle=row.Archive,pathID=row.Index};
                int[] choices=Player!=null && gear.Visibility==Visibility.Visible && slot.SelectedIndex>=0 &&
                    Player.forms.Keys.ElementAt(slot.SelectedIndex)=="normal" ?
                    new[]{GearId("Costume"),GearId("Accessory"),GearId("Weapon")}:null;
                var selected=ModelRecord(row,game,resource,Player,choices);
                ModelPreview.ShowSource(w,python,Path.Combine(scripts,"rebirth_preview.py"),SourcePath(game),selected,cli);
            };
            B("Spine").Content=L("Анимация Spine","Spine animation");
            B("Spine").Click+=delegate{
                var row=list.SelectedItem as Row;
                if(IsMotionPortrait(row,title.SelectedIndex+1))ShowMotionPortrait(row);
                else if(IsSpriteAnimation(row,title.SelectedIndex+1) || IsSpriteLayout(row,title.SelectedIndex+1))ShowSprite(row,w);
                else ShowSpine(row);
            };
            B("Curves").Content=L("Дорожки движения","Motion tracks");
            B("Curves").Click+=delegate{ShowCurves();};
            B("Clip").Content=L("Подобрать скелет","Find skeleton");
            B("Clip").ToolTip=L("Выбрать героя и форму для этого движения","Select a character and form for this clip");
            B("Clip").Click+=async delegate{
                var row=list.SelectedItem as Row;
                if(row==null || converting)return;
                var match=System.Text.RegularExpressions.Regex.Match(KeyPath(row),@"^(model/chara/\d+/)motion/(\d{3,4})\.(?:cl3|ism2)$");
                if(!match.Success || row.Dlc)return;
                var picker=E<ComboBox>("Person");
                if(picker.Items.Count==0)await loadPeople(false);
                if(picker.Items.Count==0 || !w.IsVisible)return;
                var code=match.Groups[2].Value;
                var people=picker.Items.Cast<Person>().Where(p=>p.clips!=null).ToArray();
                Func<string,bool> inFolder=path=>path!=null && path.StartsWith(match.Groups[1].Value,StringComparison.OrdinalIgnoreCase);
                var forms=from p in people
                    from pair in p.forms
                    where inFolder(pair.Value) && p.clips.ContainsKey(pair.Key) && p.clips[pair.Key].Contains(code)
                    select new{person=p,form=pair.Key,outfit=(OutfitPart)null,label=p+" · "+pair.Key+" · "+pair.Value};
                var costumes=from p in people
                    where p.gear!=null && p.gear.ContainsKey("costume") && p.forms.ContainsKey("normal") &&
                        !inFolder(p.forms["normal"]) && p.clips.ContainsKey("normal")
                    from o in p.gear["costume"]
                    where inFolder(o.mesh) && (o.clips??p.clips["normal"]).Contains(code) &&
                        (o.nativeClips==null || !o.nativeClips.Contains(code))
                    select new{person=p,form="normal",outfit=o,label=p+" · "+o+" · "+o.mesh};
                var compatible=forms.Concat(costumes).ToArray();
                if(compatible.Length==0){
                    info.Text=L("Для этой папки движения нет совместимой формы в таблице героев.","No matching character form for this clip folder.");
                    return;
                }
                int index=0;
                if(compatible.Length>1){
                    var dialog=new Window{Owner=w,Width=540,SizeToContent=SizeToContent.Height,WindowStartupLocation=WindowStartupLocation.CenterOwner,
                        Title=L("Скелет для движения · ","Skeleton for clip · ")+code};
                    var panel=new StackPanel{Margin=new Thickness(14)};
                    var options=new ComboBox{ItemsSource=compatible.Select(x=>x.label).ToArray(),SelectedIndex=0,Margin=new Thickness(0,0,0,12)};
                    var ok=new Button{Content=L("Выбрать","Select"),IsDefault=true};
                    var back=new Button{Content=L("← Назад","← Back"),IsCancel=true,Margin=new Thickness(0,6,0,0)};
                    panel.Children.Add(options);panel.Children.Add(ok);panel.Children.Add(back);
                    dialog.Content=panel;ok.Click+=delegate{dialog.DialogResult=true;};
                    if(dialog.ShowDialog()!=true)return;
                    index=options.SelectedIndex;
                }
                var choice=compatible[index];
                choosingClip=true;
                try{picker.SelectedItem=choice.person;}finally{choosingClip=false;}
                slot.SelectedIndex=choice.person.forms.Keys.ToList().IndexOf(choice.form);
                if(choice.outfit!=null)outfits.SelectedItem=choice.outfit;
                else if(choice.form=="normal" && gear.Visibility==Visibility.Visible)outfits.SelectedIndex=0;
                motion.SelectedItem=code;
                info.Text=choice.label+"   ·   "+row.Name+"   ·   "+L("Нажмите «В 3D» для проверки дорожек.","Select Preview to check tracks.");
                B("Watch").Focus();
            };
            Action previewRow=delegate{
                var row=list.SelectedItem as Row;
                if(row==null)return;
                bool package=B("Package").Visibility==Visibility.Visible;
                var button=B("Spine").Visibility==Visibility.Visible?B("Spine"):
                    B("Curves").Visibility==Visibility.Visible?B("Curves"):
                    package && row.Picture?B("Picture"):
                    (package || row.VitaStatus=="model") && modelButton.Visibility==Visibility.Visible?modelButton:
                    package && !row.NodesOnly?B("Package"):
                    B("ToMedia").Visibility==Visibility.Visible?B("ToMedia"):
                    B("Data").Visibility==Visibility.Visible?B("Data"):
                    B("Cell").Visibility==Visibility.Visible?B("Cell"):
                    B("Media").Visibility==Visibility.Visible?B("Play"):
                    B("Clip").Visibility==Visibility.Visible?B("Clip"):
                    modelButton.Visibility==Visibility.Visible?modelButton:B("Picture");
                if(button.IsVisible && button.IsEnabled)button.RaiseEvent(new RoutedEventArgs(Button.ClickEvent,button));
            };
            list.MouseDoubleClick+=delegate(object sender,System.Windows.Input.MouseButtonEventArgs e){
                if(e.ChangedButton!=System.Windows.Input.MouseButton.Left)return;
                var item=ItemsControl.ContainerFromElement(list,e.OriginalSource as DependencyObject) as ListViewItem;
                if(item!=null && item.IsSelected){e.Handled=true;previewRow();}
            };
            list.PreviewKeyDown+=delegate(object sender,System.Windows.Input.KeyEventArgs e){
                if(e.Key==System.Windows.Input.Key.Enter && !e.IsRepeat){e.Handled=true;previewRow();}
            };
            B("Picture").Content=L("Изображение","Image");
            B("Picture").Click+=delegate {
                var row=list.SelectedItem as Row;
                if(row==null || !row.Picture)return;
                int game=title.SelectedIndex+1;
                B("Picture").IsEnabled=false;
                try{
                    var map=new TexturePreview.Map{path=row.Name,archive=row.Archive,index=Int32.Parse(row.Index),game=game};
                    TexturePreview.Show(w,row.Role+" · "+row.Name,pythonExe,Path.Combine(scripts,"donor_image.py"),SourcePath(game),cli,new[]{map},0,textureDecoder);
                }catch(Exception ex){if(list.SelectedItem==row)info.Text=L("Изображение недоступно · ","Preview unavailable · ")+ex.GetBaseException().Message;}
                finally{if(list.SelectedItem==row)B("Picture").IsEnabled=true;}
            };
            list.SelectionChanged+=delegate {
                var row=list.SelectedItem as Row;
                SaveRow(row);
                bool portrait=IsMotionPortrait(row,title.SelectedIndex+1);
                bool sprite=IsSpriteAnimation(row,title.SelectedIndex+1),layout=IsSpriteLayout(row,title.SelectedIndex+1);
                B("Spine").Content=sprite?L("Анимация SSA","SSA animation"):layout?L("Слои MA","MA layers"):
                    portrait?L("Движение портрета","Portrait motion"):L("Анимация Spine","Spine animation");
                B("Spine").Visibility=sourceRows==null && (sprite || layout || portrait || title.SelectedIndex==19 && IsSpine(row))?Visibility.Visible:Visibility.Collapsed;
                B("Curves").Visibility=CanReadCurves(row)?Visibility.Visible:Visibility.Collapsed;
                B("Clip").Visibility=row!=null && !row.Dlc && (title.SelectedIndex<5 || title.SelectedIndex>=14 && title.SelectedIndex<=16) && sourceRows==null &&
                    System.Text.RegularExpressions.Regex.IsMatch(KeyPath(row),title.SelectedIndex==14?
                        @"^model/chara/\d+/motion/\d{3,4}\.ism2$":@"^model/chara/\d+/motion/\d{3,4}\.cl3$")?Visibility.Visible:Visibility.Collapsed;
                UpdateFitting(row);
                B("Copy").IsEnabled=row!=null;
                B("Picture").IsEnabled=row!=null && row.Picture;
                B("MediaPath").Visibility=Visibility.Collapsed;
                B("ToMedia").Visibility=sourceRows==null && CanLocateMedia(title.SelectedIndex+1,row)?Visibility.Visible:Visibility.Collapsed;
                B("Media").Visibility=row!=null && (sourceRows!=null || (title.SelectedIndex<5 || title.SelectedIndex==19) &&
                    System.Text.RegularExpressions.Regex.IsMatch(row.Name,@"\.(acb|hca|adx|at9|wav|aif|ogg|usm|mp4|wmv|bik|bk2)$",System.Text.RegularExpressions.RegexOptions.IgnoreCase))?
                    Visibility.Visible:Visibility.Collapsed;
                SelectStream(row);
                int selectedGame=title.SelectedIndex+1;
                bool locationRow=false;
                if(row!=null && sourceRows==null){
                    string selectionPattern=selectedGame<=5 || (selectedGame>=15 && selectedGame<=17)?
                        @"^model/(?:dungeon/)?map/\d{4}/\d{3}/(model\d+|col_ground|col_camera)\.ism2(?:#\d+)?$":
                        (selectedGame==6 || selectedGame==7) && !row.NodesOnly?
                        @"(?:/(?:HIGH|MIDDLE|LOW)/Model/Map/\d{4}/\d{3}/Division/FinalizeScene\.unity|/HIGH/Model/MapLocator/\d{8,9}/Locator/FinalizeScene\.unity|^map_(?:\d{4}_\d{3}__qual_(?:low|middle|high)|locator_\d{8,9}__qual_high)(?:__(?:patch|reg)_[a-z0-9]+)?_scenes_all\.bundle)$":

                        selectedGame==13?(row.UeKind=="World"?@"\.umap#\d+$":null):
                        selectedGame==12?@"^(?:001|008|009|055|056)/MODEL/MAP/\d{4}/\d{3}/(?:collision\.cms|model\d+\.mdl)#\d+$":
                        selectedGame==18?@"/(?:high|low)_map_\d{4}_\d{3}_finalizescene_scenes_all\.bundle(?:#\d+)?$":
                        selectedGame==20?@"^(?:levels/\d{3}/[^/]+\.unity|data/scenes/\d{3}/[^/]+\.asset)$":
                        selectedGame==21?@"^0(?:57|58|61|62)/MODEL(?:_L)?/(?:MAP|ROOM)/\d{4}/\d{3}/(?:collision\.cms|model\d+\.mdl[x]?)#\d+$":
                        selectedGame==19 && !row.NodesOnly?@"/map_(?:\d{4}_\d{3}|locator_scene_\d{8,9})__qual_(?:low|high)_scenes_all\.bundle(?:#\d+)?$":null;
                    locationRow=row.IsLegacyMap || selectionPattern!=null && System.Text.RegularExpressions.Regex.IsMatch(row.Name,selectionPattern,System.Text.RegularExpressions.RegexOptions.IgnoreCase);
                }
                B("Location").Visibility=locationRow?Visibility.Visible:Visibility.Collapsed;
                B("World").Visibility=row!=null && sourceRows==null && title.SelectedIndex<5 &&
                    System.Text.RegularExpressions.Regex.IsMatch(row.Name,@"^model/(?:dungeon/)?map/\d{4}/\d{3}/(model\d+|col_ground|col_camera)\.ism2$",System.Text.RegularExpressions.RegexOptions.IgnoreCase)?
                    Visibility.Visible:Visibility.Collapsed;
                B("Package").Visibility=title.SelectedIndex!=VitaIndex && CanOpenPackage(row)?Visibility.Visible:Visibility.Collapsed;
                B("Data").Visibility=CanReadData(row)?Visibility.Visible:Visibility.Collapsed;
                B("Data").Content=row!=null && row.MorphTable?L("Открыть мимику","View expressions"):
                    row!=null && row.NodesOnly?L("Открыть узлы","View nodes"):L("Открыть данные","View data");
                B("Cell").Visibility=row!=null && !row.Dlc?B("World").Visibility:Visibility.Collapsed;
                ShowSelection(row);
                modelButton.Visibility=row!=null && sourceRows==null && row.Kind==Group.Models?Visibility.Visible:Visibility.Collapsed;
                SetPinButton(rigButton,title.SelectedIndex+1,row,modelButton.Visibility==Visibility.Visible &&
                    (UnityGame(title.SelectedIndex+1) || row.UeKind=="SkeletalMesh"));
                B("Picture").Visibility=row!=null && row.Picture?Visibility.Visible:Visibility.Collapsed;
                E<TextBlock>("Selected").Text=row==null?"":(row.ModelLabel??row.Role)+"  ·  "+row.Size+"  ·  "+(row.Hero==null?"":row.Hero+"  ·  ")+row.Name+"\n"+row.Id+"   ·   "+(row.Offset==null?row.Archive:L("Смещение ","Offset ")+row.Offset);
            };
            SetupBrowser();
            title.SelectionChanged+=delegate {if(w.IsLoaded)Scan();};
            scope.SelectionChanged+=delegate {ChangeBranch(scope.SelectedIndex,null);};
            query.TextChanged+=delegate {timer.Stop();timer.Start();};
            B("ClearSearch").Content="×";
            B("ClearSearch").ToolTip=L("Очистить поиск","Clear search");
            System.Windows.Automation.AutomationProperties.SetName(B("ClearSearch"),(string)B("ClearSearch").ToolTip);
            B("ClearSearch").Click+=delegate {query.Clear();query.Focus();};
            System.Windows.Automation.AutomationProperties.SetName(query,E<TextBlock>("Hint").Text);
            query.PreviewKeyDown+=delegate(object sender,System.Windows.Input.KeyEventArgs e){
                if(e.Key==System.Windows.Input.Key.Enter){timer.Stop();Filter();list.Focus();e.Handled=true;}
                if(e.Key==System.Windows.Input.Key.Escape && query.Text.Length!=0){query.Clear();e.Handled=true;}
            };
            timer.Tick+=delegate {timer.Stop();Filter();};
            w.Closed+=delegate {timer.Stop();Cancel();StopImages();CloseTextureDecoder();};
            w.Loaded+=delegate {Scan();query.Focus();};
        }
        public void Show(){w.ShowDialog();}
        void Cancel(){
            if(active==null)return;
            var old=active;active=null;old.Cancel();
            B("Stop").IsEnabled=false;B("Scan").IsEnabled=true;
            progress.Value=0;info.Text=L("Индексация отменена","Indexing cancelled");
        }
        static string ShgHero(string archive,string asset){
            // Only identify the exact PC pack used by the wizard, not the secondary copies.
            bool normal=archive=="data/GAME200000.pac" && asset.StartsWith("model/chara/005/",StringComparison.OrdinalIgnoreCase)
                || archive=="data/GAME00000.pac" && asset=="picture/chara/002.tid";
            bool hdd=archive=="data/GAME200000.pac" && asset.StartsWith("model/chara/301/",StringComparison.OrdinalIgnoreCase)
                || archive=="data/GAME00000.pac" && asset=="picture/chara/trans/002.tid";
            if(!normal && !hdd)return null;
            return L("Нептун #2","Neptune #2")+(hdd?" · HDD · "+L("Пурпурное Сердце","Purple Heart"):" · Parka Dress");
        }
        Row[] FilteredRows(){
            Group group=ActiveGroup;
            int mode=scope.SelectedIndex;
            string term=query.Text.Trim().Replace('\\','/');
            int n;bool numeric=int.TryParse(term.TrimStart('#'),out n);
            string index=n.ToString();
            var filtered=rows.Where(r=>VitaMatch(r) && InBranch(r,selectedArchive) && r.Matches(group) && (mode==0||r.Dlc==(mode==2)) &&
                (term.Length==0 || (numeric?r.Index==index:
                r.Role.IndexOf(term,StringComparison.OrdinalIgnoreCase)>=0 || r.CategoryLabel.IndexOf(term,StringComparison.OrdinalIgnoreCase)>=0 || r.Name.IndexOf(term,StringComparison.OrdinalIgnoreCase)>=0 ||
                (r.ModelSearch!=null && r.ModelSearch.IndexOf(term,StringComparison.OrdinalIgnoreCase)>=0) ||
                (r.Hero!=null && (r.Hero+" Нептун Neptune").IndexOf(term,StringComparison.OrdinalIgnoreCase)>=0) ||
                (r.Id.Length==term.Length && String.Equals(r.Id.Replace('\\','/'),term,StringComparison.OrdinalIgnoreCase)) || r.Archive.IndexOf(term,StringComparison.OrdinalIgnoreCase)>=0)));
            if(groupSort==1)filtered=filtered.OrderBy(r=>r.CategoryLabel,StringComparer.CurrentCultureIgnoreCase);
            if(groupSort==2)filtered=filtered.OrderByDescending(r=>r.CategoryLabel,StringComparer.CurrentCultureIgnoreCase);
            var view=vitaFilter.SelectedIndex<=0 && selectedArchive==null && term.Length==0 && group==Group.All && mode==0 && groupSort==0 ? rows : filtered.ToArray();
            info.Text=L("Записей ","Records ")+view.Length+" / "+rows.Length+(sourceRows!=null?L("   ·   Банков ","   ·   Banks ")+rows.Select(x=>x.Archive).Distinct().Count(): (title.SelectedIndex==VitaIndex?L("   ·   Источников ","   ·   Sources "):title.SelectedIndex>=7?L("   ·   Файлов ","   ·   Files "):title.SelectedIndex>=5?L("   ·   Пакетов Unity ","   ·   Unity bundles "):L("   ·   Архивов ","   ·   Archives "))+progress.Maximum);
            return view;
        }
        static bool Regular(string path){return (File.GetAttributes(path)&FileAttributes.ReparsePoint)==0;}
        internal static string[] SourceTitles(){
            return new[]{"Re;Birth1","Re;Birth2","Re;Birth3","Megadimension Neptunia VII","Superdimension Neptune VS Sega Hard Girls","Neptunia Game Maker REvolution","Neptunia Riders VS Dogoos",ActionU,MegaTag,Ninja,Noire,Stars,FourTitle}.Concat(PsTitles).Concat(new[]{"Super Neptunia RPG","Megadimension Neptunia VIIR","Producing Perfection · PS Vita"}).ToArray();
        }
        static IEnumerable<string> Archives(string folder,CancellationToken token){
            token.ThrowIfCancellationRequested();
            if(!Directory.Exists(folder)||!Regular(folder))yield break;
            foreach(string f in Directory.EnumerateFiles(folder,"*.pac"))
                if(Regular(f) && String.Equals(Path.GetExtension(f),".pac",StringComparison.OrdinalIgnoreCase))yield return f;
            foreach(string sub in Directory.EnumerateDirectories(folder))
                foreach(string f in Archives(sub,token))yield return f;
        }
        Row[] ReadResources(string folder,CancellationToken token,int game,bool historyScan=false){
            bool riders=game==6;
            string product=SourceTitles()[game];
            var vita=game==VitaIndex?new System.Web.Script.Serialization.JavaScriptSerializer():null;
            string script=game==5?gmrScript:Path.Combine(Path.GetDirectoryName(gmrScript),riders?"riders.py":game==VitaIndex?"producing_perfection.py":game==19?"super_rpg.py":game==20?"viir.py":game>=13?"ps3_disc.py":game==12?"four_go.py":game==11?"virtual_stars.py":game==10?"noire.py":game==9?"ninja_wars.py":game==8?"megatag.py":"action_u.py");
            var rows=new List<Row>();
            var start=EditorRuntime.Command(pythonExe,script,StatusScreen.Argument(folder)+(game>=11?" "+StatusScreen.Argument(cli):"")+(game>=13 && game<19?" "+(game+1):"")+
                (game==VitaIndex && historyScan?" --history "+StatusScreen.Argument(Path.Combine(Path.GetDirectoryName(EditorText.Preference),"VitaScans-v1")):""));
            using(var p=Process.Start(start))
            using(token.Register(delegate {try{if(!p.HasExited)p.Kill();}catch(InvalidOperationException){}catch(System.ComponentModel.Win32Exception){}})){
                var error=p.StandardError.ReadToEndAsync();
                string line;
                while((line=p.StandardOutput.ReadLine())!=null){
                    token.ThrowIfCancellationRequested();
                    string[] v=line.Split('\t');
                    if(vita!=null){rows.Add(VitaRow(line,vita));continue;}
                    if(v.Length!=6)throw new InvalidDataException(product);
                    string name=v[1];
                    if(game>=7){
                        string path=v[2];
                        if(game>=19){
                            rows.Add(new Row{Index=v[0],Name=name,Archive=path,Bytes=v[3],Stored="",Offset=v[4],Dlc=v[5]=="1",
                                Id=apps[game]+"/"+path+"#"+v[0]});
                            continue;
                        }
                        if(game>=13){
                            string note=name.StartsWith(PsModel(game,false)+"#",StringComparison.Ordinal)?L("Нептун","Neptune"):
                                name.StartsWith(PsModel(game,true)+"#",StringComparison.Ordinal)?L("Нептун · Пурпурное Сердце · HDD","Neptune · Purple Heart · HDD"):null;
                            rows.Add(new Row{Index=v[0],Name=name,Archive=path,Bytes=v[3],Stored=v[5],Offset=v[4],
                                Id=apps[game]+"/"+path+"/"+name,Hero=note});
                            continue;
                        }
                        if(game==12){
                            string note=name.StartsWith("pl/n00/") || name.StartsWith("UI/Texture/UI_ActCharaIcon00_00.uasset#")?L("Нептун · n00","Neptune · n00"):
                                name.StartsWith("pl/g00/") || name.StartsWith("UI/Texture/UI_ActCharaIcon08_00.uasset#")?
                                L("Нептун · Пурпурное Сердце · HDD · g00","Neptune · Purple Heart · HDD · g00"):null;
                            rows.Add(new Row{Index=v[0],Name=name,Archive=path,Bytes=v[3],Stored=v[4],Offset=v[4],
                                Id=apps[game]+"/"+name,Hero=note});
                            continue;
                        }
                        if(game==11){
                            string note=name.Contains("/C510")?L("Нептун · C510","Neptune · C510"):
                                name.Contains("/C550")?L("Нептун · Пурпурное Сердце · HDD · C550","Neptune · Purple Heart · HDD · C550"):
                                name.Contains("/GBIN/Neptune/")?L("Нептун #11","Neptune #11"):null;
                            rows.Add(new Row{Index=v[0],Name=name,Archive=path,Bytes=v[3],Stored=v[4],Offset=v[4],
                                Id=apps[game]+"/"+name,Hero=note});
                            continue;
                        }
                        if(game==10){
                            bool sd=path==SdBase || path=="Data/Battle/Char/char02.tex";
                            bool transformed=path.StartsWith("Model/Proc/PROC07A_") || path=="Data/Battle/Char/char07.tex";
                            string pos=v[4].StartsWith("ZLIB+")?L("после распаковки ","after decompression ")+v[4].Substring(5):v[4];
                            rows.Add(new Row{Index=v[0],Name=name,Archive=path,Bytes=v[3],Stored=v[4],Offset=pos,Dlc=v[5]=="1",
                                Id=apps[game]+"/"+name,Hero=sd?L("Нептун · c002a","Neptune · c002a"):transformed?
                                L("Нептун · Пурпурное Сердце · HDD · PROC07A","Neptune · Purple Heart · HDD · PROC07A"):null});
                            continue;
                        }
                        if(game==9){
                            bool normalArt=path=="ui/en/swap/chara11.cat" || path=="adv/mdl/tmd/M2_cha11.tmd2";
                            bool fighter=path.StartsWith("mdl/tmd/pl000_") || path.StartsWith("mdl/tex/pl000_") ||
                                path=="mot/facial/pl000_face.tmo2" || path=="ui/en/swap/action_default_face00.cat";
                            string note=normalArt?L("Нептун · сюжетная 2D","Neptune · story 2D"):fighter?
                                L("Нептун · Пурпурное Сердце · HDD · pl000","Neptune · Purple Heart · HDD · pl000"):null;
                            rows.Add(new Row{Index=v[0],Name=name,Archive=path,Bytes=v[3],Stored=v[4],Offset=v[4],Dlc=v[5]=="1",
                                Id=apps[game]+"/"+name,Hero=note});
                            continue;
                        }
                        bool baseForm=game==8?path==School || path=="chara/00/n00head00_00.cat":path=="cos/n00c00.cat" || path=="chara/n00h00.cat" || path=="ui/action/act_face_n00.gxt";
                        bool purple=game==8?path==Purple || path=="chara/00/g00head00_00.cat" || path=="chara/00/g00Pro00_00.cat":path=="cos/g00c00.cat" || path=="chara/g00h00.cat" || path=="ui/action/act_face_g00.gxt";
                        rows.Add(new Row{Index=v[0],Name=name,Archive=path,Bytes=v[3],Stored=v[4],Offset=v[4],Dlc=v[5]=="1",
                            Id=apps[game]+"/"+name,Hero=game==8 && name=="ui/comtex.cat/texture#0"?
                                L("Нептун · Портреты 5 и 19","Neptune · Portraits 5 and 19"):baseForm?L("Нептун · n00","Neptune · n00"):
                                purple?L("Нептун · Пурпурное Сердце · HDD · g00","Neptune · Purple Heart · HDD · g00"):null});
                        continue;
                    }
                    bool normal=riders?name==RiderAsset || name.EndsWith("/IconUS_C0101_001.png") || name.EndsWith("/IconCU_C0101_001.png"):name==MakerAsset(100) || name.EndsWith("/Status_Nepu.png");
                    bool hdd=!riders && (name==MakerAsset(110) || name.EndsWith("/Status_PurpleHeart.png"));
                    rows.Add(new Row{Index=v[0],Name=name,Archive=v[2],Bytes=v[3],Stored=v[4],Dlc=v[5]=="1",
                        Id=(riders?"Riders":"GMR")+"/catalog#"+v[0],Hero=normal||hdd?L("Нептун #1","Neptune #1")+(hdd?" · HDD · "+L("Пурпурное Сердце","Purple Heart"):""):null});
                }
                p.WaitForExit();token.ThrowIfCancellationRequested();
                if(p.ExitCode!=0)throw new InvalidDataException(product+" · "+error.Result.Trim().Split('\n').Last());
            }
            return rows.ToArray();
        }
        Row[] ScanIndex(string folder,int game,CancellationToken token,IProgress<Tuple<int,int,string>> reporter){
            Validate(folder,game);
            if(game>=5)return ReadResources(folder,token,game);
            var folders=game==4?new[]{"data","DLC_EN","DLC_JP","DLC_CN"}:new[]{game==3?"CONTENTS":"data","DLC"};
            var files=folders.SelectMany(k=>Archives(Path.Combine(folder,k),token)
                .OrderBy(f=>f,StringComparer.OrdinalIgnoreCase)).ToArray();
            if(files.Length==0)throw new FileNotFoundException("DW_PACK");
            var parts=new List<Row>[files.Length];
            int completed=0;
            Parallel.For(0,files.Length,new ParallelOptions{MaxDegreeOfParallelism=4,CancellationToken=token},i=>{
                var result=new List<Row>();
                parts[i]=result;
                token.ThrowIfCancellationRequested();
                string path=files[i],key=path.Substring(folder.Length).TrimStart('\\','/').Replace('\\','/');
                bool dlc=key.StartsWith(game==4?"DLC_":"DLC/",StringComparison.OrdinalIgnoreCase);

                bool nested=dlc && (game==0 || game==2 || game==3 || game==4);
                var start=new ProcessStartInfo(cli,(nested?"dw-pack index-arc ":"dw-pack index ")+StatusScreen.Argument(path)){
                    UseShellExecute=false,CreateNoWindow=true,RedirectStandardOutput=true,RedirectStandardError=true,
                    StandardOutputEncoding=Encoding.UTF8,StandardErrorEncoding=Encoding.UTF8
                };
                using(var p=Process.Start(start))
                using(token.Register(delegate {try{if(!p.HasExited)p.Kill();}catch(InvalidOperationException){}catch(System.ComponentModel.Win32Exception){}})){
                    var error=p.StandardError.ReadToEndAsync();
                    string line;
                    while((line=p.StandardOutput.ReadLine())!=null){
                        token.ThrowIfCancellationRequested();
                        string[] v=line.Split('\t');
                        if(v.Length!=5)throw new InvalidDataException(key);
                        int ordinal=0;
                        bool inside=nested && Int32.TryParse(v[0],out ordinal) && ordinal>=65536;
                        result.Add(new Row{Archive=key,Index=v[0],Name=v[1],Stored=v[2],Bytes=v[3],Offset=inside?(ordinal>=131072?"CPK · ":"ARC · ")+v[4]:v[4],Dlc=dlc,
                            Hero=game==4?ShgHero(key,v[1]):null,Id=apps[game]+"/"+key+"#"+v[0]});
                    }
                    p.WaitForExit();token.ThrowIfCancellationRequested();
                    if(p.ExitCode!=0)throw new InvalidDataException(key+" · "+error.Result.Trim());
                }
                reporter.Report(Tuple.Create(Interlocked.Increment(ref completed)-1,files.Length,key));
            });
            return parts.SelectMany(part=>part).ToArray();
        }
        TexturePreview.Decoder textureDecoder;
        void CloseTextureDecoder(){
            var previous=textureDecoder;
            textureDecoder=null;
            if(previous!=null)Task.Run(()=>previous.Dispose());
        }
        async void Scan(){
            CloseTextureDecoder();
            textureDecoder=new TexturePreview.Decoder();
            StopStream();
            Cancel();
            int game=title.SelectedIndex;
            B("Items").Visibility=game>=0 && game<3?Visibility.Visible:Visibility.Collapsed;
            var browserTarget=BeginBrowse(game);
            rows=sourceRows=null;FillGroups(Group.All);
            scope.IsEnabled=game<11;
            if(game>=11)scope.SelectedIndex=0;
            B("Banks").Visibility=Visibility.Visible;
            B("Banks").Content=L("Звук и видео","Audio and video");
            var picker=E<ComboBox>("Person");
            query.Text=browserTarget.Query;
            picker.ItemsSource=null;picker.IsEnabled=false;
            E<DockPanel>("PeopleBar").Visibility=Visibility.Visible;
            var heroes=game==VitaIndex?Visibility.Collapsed:Visibility.Visible;
            B("Wizard").Visibility=B("Neptune").Visibility=B("People").Visibility=picker.Visibility=heroes;
            if(game==VitaIndex)B("Banks").Visibility=Visibility.Collapsed;
            vitaFilter.Visibility=game==VitaIndex?Visibility.Visible:Visibility.Collapsed;
            vitaFilter.SelectedIndex=0;
            E<TextBlock>("Forms").Text=game==VitaIndex?VitaId:L("По умолчанию выбрана Нептун","Default character · Neptune");
            B("People").IsEnabled=false;
            var columns=((GridView)list.View).Columns;
            columns[2].Header=game>=5 && game<=6?L("В пакете","Bundle size"):L("Размер","Size");
            columns[3].Header=game==VitaIndex?L("Язык","Language"):game>=19?L("Смещение","Offset"):game==17?L("Блоки","Blocks"):game>=13?L("В архиве","Stored"):game>=7?L("Смещение","Offset"):game>=5?L("Зависимости","Dependencies"):L("В архиве","Stored");
            E<TextBlock>("Hint").Text=game>=4?L("Имя, путь или ID","Name, path or ID"):L("Путь, архив или ID","Path, archive or ID");
            B("Neptune").Content=game==9?"HDD · 3D":L("Нептун · 3D","Neptune · 3D");
            B("Wizard").ToolTip=game==20?L("Обычная форма, HDD и NEXT. Выберите в списке героя, затем форму и движение.",
                "Base, HDD and NEXT. Select a character, form and motion from the roster."):game==19?L("Двумерные персонажи Spine. Выберите форму и движение перед созданием проекта.",
                "2D Spine characters. Choose a form and motion before creating the project."):game>=13?L("Обе формы Нептун и портреты из выбранной игры. Голос, анимации и навыки из SvS. Сборщик встроен.",
                "Both Neptune forms and portraits from the selected game. Voice, animations and skills from SvS. Built-in packager."):game==12?L("Нептун и Пурпурное Сердце из 4GO. Голос, анимации и навыки из SvS. Сборщик встроен.",
                "Neptune and Purple Heart from 4GO. Voice, animations and skills from SvS. Built-in packager."):game==11?L("Выберите форму, костюм и движение из Virtual Stars. Голос и навыки можно назначить в мастере.",
                "Pick a form, outfit and motion from Virtual Stars. Set voice and skills in the wizard."):game==10?L("Нептун и Пурпурное Сердце с комплектом Lost Purple. Сборщик встроен.",
                "Neptune and Purple Heart with Lost Purple equipment. Built-in packager."):game==9?L("Модель HDD и оба портрета из Ninja Wars. Обычная модель из SvS. Сборщик встроен.",
                "Ninja Wars HDD and both portraits. Base model from SvS. Built-in packager."):game==6?L("Только обычная форма из Riders. Для HDD используется SvS. Сборщик встроен.",
                "Riders normal form only. HDD uses SvS. Built-in packager."):
                L("Нептун и HDD · сборщик встроен","Neptune and HDD · built-in packager");
            string folder=SourcePath(game+1);
            B("Wizard").IsEnabled=B("Neptune").IsEnabled=false;rows=null;list.ItemsSource=null;progress.Value=0;B("Stop").IsEnabled=false;
            ShowSelection(null);
            if(String.IsNullOrEmpty(folder)){
                info.Text=L("Укажите папку игры в «Настройки → Пути» для ","Select the game folder in Settings → Paths for ")+title.SelectedItem;
                return;
            }
            using(var request=new CancellationTokenSource()){
                active=request;B("Stop").IsEnabled=true;B("Scan").IsEnabled=false;
                info.Text=L("Чтение таблиц…","Reading tables…");
                var reporter=new Progress<Tuple<int,int,string>>(x=>{
                    if(active!=request)return;
                    progress.Maximum=x.Item2;progress.Value=x.Item1;
                    info.Text=(x.Item1+1)+" / "+x.Item2+"   ·   "+x.Item3;
                });
                try {
                    // Coalesce keyboard navigation before reading archive indexes.
                    await Task.Delay(120,request.Token);
                    request.Token.ThrowIfCancellationRequested();
                    string linkError=null;
                    var all=await Task.Run(()=> {
                        string stamp=null;
                        var index=ReadIndex(Path.GetFullPath(folder),game,request.Token,reporter,s=>stamp=s);
                        if(game==VitaIndex)return index;
                        ClassifyRows(index,game,request.Token);
                        try{
                            var links=ReadSets(folder,game,stamp,request.Token);
                            request.Token.ThrowIfCancellationRequested();
                            LinkModels(index,game,links);
                        }catch(OperationCanceledException){throw;}
                        catch(Exception ex){linkError=ex.GetBaseException().Message;}
                        return index;
                    });
                    if(active!=request)return;
                    B("People").IsEnabled=B("Wizard").IsEnabled=B("Neptune").IsEnabled=game!=VitaIndex;rows=all;
                    if(game==VitaIndex)VitaSummary(all);
                    if(game==18)progress.Maximum=all.Length;
                    else if(game<5 || game>=7)progress.Maximum=all.Select(r=>r.Archive).Distinct().Count();
                    else if(game>=5)progress.Maximum=all.Count(r=>r.Name.EndsWith(".bundle",StringComparison.OrdinalIgnoreCase));
                    progress.Value=progress.Maximum;EndBrowse(browserTarget);
                    if(linkError!=null)info.Text+=L(" · Комплекты недоступны · "," · Outfits unavailable · ")+linkError;
                    if(globalId!=null){var target=rows.FirstOrDefault(r=>r.Id==globalId);globalId=null;if(target!=null){list.SelectedItem=target;list.ScrollIntoView(target);}}
                }catch(Exception e){
                    if(active==request){
                        var multi=e as AggregateException;
                        info.Text=multi==null?e.GetBaseException().Message:
                            String.Join("\n",multi.Flatten().InnerExceptions.Select(x=>x.GetBaseException().Message)
                                .Distinct(StringComparer.Ordinal).Take(3));
                    }
                }
                finally{if(active==request){active=null;B("Stop").IsEnabled=false;B("Scan").IsEnabled=true;}}
            }
        }
    }
}

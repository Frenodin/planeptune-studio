using System;
using System.IO;
using System.Linq;
using System.Reflection;
using System.Threading;
using System.Windows;
using System.Windows.Controls;
using System.Windows.Markup;

namespace Svs.ModManager {
    internal sealed partial class CrossGame {
        sealed class DataLine {
            public string key {get;set;}
            public string kind {get;set;}
            public long offset {get;set;}
            public int? track {get;set;}
            public int? page {get;set;}
            public string text {get;set;}
            public string fields {get;set;}
            public string link {get;set;}
            public string mediaArchive {get;set;}
            public int? mediaIndex {get;set;}
            public string clipName {get;set;}
            public int? parent {get;set;}
            public string TypeName {get{return kind=="skill"?L("Навык","Skill"):kind=="quest"?L("Квест","Quest"):
                kind=="dialogue"?L("Реплика","Dialogue"):kind=="portrait"?L("Портрет","Portrait"):
                kind=="item"?L("Предмет","Item"):kind=="player"?L("Персонаж","Player"):kind=="enemy"?L("Враг","Enemy"):
                kind=="GSTR"?L("Строка","String"):kind=="CL3"?L("Файл CL3","CL3 entry"):
                kind=="GLOBAL"?L("Данные","Global data"):kind=="COLLECTION"?L("Связь","Reference"):
                kind=="camera"?L("Камера","Camera"):kind=="node"?L("Узел","Node"):
                kind=="MA_TRACK"?L("Дорожка MA","MA track"):
                kind=="MA_IMAGE"?L("Изображение MA","MA image"):kind=="SSA_IMAGE"?L("Вариант атласа","Atlas candidate"):
                kind=="MA_MESH"?L("Сетка слоя","Layer mesh"):kind=="MA_NODE"?L("Узел MA","MA node"):
                kind=="MA_VERTEX"?L("Вершины","Vertices"):kind=="MA_QUAD"?L("Грани","Faces"):kind=="MA_EDGE"?L("Рёбра","Edges"):
                kind=="CO3_ATLAS"?L("Атлас","Atlas"):kind=="CO3_FRAME"?L("Кадр","Frame"):kind=="CO3_POLYGON"?L("Полигон","Polygon"):
                kind=="PrefabVariant"?L("Вариант префаба","Prefab variant"):
                kind=="CMS"?L("Файлы коллизий","Collision files"):
                kind=="KEY_HEADER" || kind=="OLF_HEADER"?L("Заголовок","Header"):
                kind=="KEY_SAMPLE"?L("Отсчёт","Sample"):kind=="OLF_BYTES"?L("Байты","Bytes"):
                kind=="CSD_PRESETS"?L("Сцена коллизий","Collision scene"):
                kind=="CSD_PRESET"?L("Параметры слоя","Layer preset"):
                kind=="CMS_GROUP"?L("Слой коллизий","Collision layer"):
                kind=="CMS_UNUSED"?L("Параметры без слоя","Unassigned presets"):
                kind=="CMS_FACES"?L("Треугольники","Triangles"):
                kind=="CMS_XYZ"?L("Вершины","Vertices"):
                kind=="EMPTY"?L("Пустая запись","Empty entry"):kind=="THUMB"?L("Миниатюра","Thumbnail"):
                kind=="SE_WAVE"?L("Звуковая дорожка","Sound track"):kind=="SE_INDEX"?L("Указатель","Index"):
                kind=="SE_LIST"?L("Ссылка на звук","Sound reference"):kind=="SE_NAME"?L("Имя звука","Sound name"):
                kind=="MGP2_MODEL"?L("Геометрия эффекта","Effect geometry"):
                kind=="MGP2_SURFACE"?L("Поверхность","Surface"):kind=="MGP2_POLYGON"?L("Полигон","Polygon"):
                kind=="MGP2_POINT"?L("Вершина","Vertex"):kind=="CW_CLIP"?L("Фрагмент","Clip"):
                kind=="CWD_DATA"?L("Эффект CWD","CWD effect"):kind=="TI_DATA"?L("Атлас TI","TI atlas"):
                kind=="TI_SPRITE"?L("Спрайт","Sprite"):kind=="TI_REGION"?L("Область","Region"):
                kind=="CW_KEY"?L("Ключ эффекта","Effect key"):kind=="CW_OBJECT"?L("Объект эффекта","Effect object"):
                kind=="ISM2"?L("Структура модели","Model structure"):kind=="ISM2_MESH"?L("Сетка","Mesh"):
                kind=="ISM2_MATERIAL"?L("Материал","Material"):kind=="ISM2_MAP"?L("Карта материала","Material map"):
                kind=="ISM2_RANGE"?L("Группа граней","Face range"):kind=="ISM2_FACE"?L("Грань","Face"):
                kind=="ISM2_SKIPPED"?L("Исключённая грань","Skipped face"):kind=="ISM2_WARNING"?L("Примечание к модели","Model note"):
                kind=="ISM2_MODEL"?L("Модель ISM2","ISM2 model"):
                kind=="ISM2_MOTION"?L("Движение ISM2","ISM2 motion"):
                kind=="SCOPE_DATA"?L("Таблица меток","Marker table"):
                kind=="SCOPE_CLIP"?L("Парное движение","Paired motion"):
                kind=="SCOPE_INFO"?L("О таблице","Table details"):
                kind=="SCOPE_NAMES"?L("Точки модели","Model points"):
                kind=="SCOPE_SLOT"?L("Заполнение","Padding"):
                kind=="SCOPE_EXTRA"?L("Дополнительные байты","Extra bytes"):
                kind=="SCOPE" || kind=="SD_H"?L("Метка","Marker")+" "+kind:
                kind=="GX_FOOT"?L("Стопа IK","IK foot"):kind=="GX_CENTER"?L("Центр IK","IK center"):
                kind=="GX_TRANSITION"?L("Переход","Transition"):kind=="GX_FILTER"?L("Группа движений","Motion group"):
                kind=="GX_MOTION"?L("Клип MPK","MPK clip"):kind=="GX_UNMATCHED"?L("Нет клипа","Unmatched clip"):
                kind=="GX_RELATED"?L("Связанный файл","Related file"):kind=="GX_TOOL"?L("Класс XML","XML class"):
                kind=="NINJA_TMO"?L("Клип TMO2","TMO2 clip"):
                kind=="CAT_GLYPH"?L("Символ","Glyph"):kind=="CAT_TMO"?L("Движение","Motion"):
                kind=="MHF_EVENT"?L("Метка клипа","Clip marker"):kind=="MHF_MARK"?L("Метка без клипа","Unmatched marker"):
                kind=="EXI_MODEL"?L("Объект эффекта","Effect object"):
                kind=="CAT_MODEL"?L("Модель TMD2","TMD2 model"):
                kind=="PS3_MODEL"?L("Модель PSSG","PSSG model"):kind=="PS3_IMAGE"?L("Текстура PSSG","PSSG texture"):
                kind=="PS3_MOTION"?L("Движение PSSG","PSSG motion"):kind=="empty"?L("Пустая сцена","Empty scene"):
                kind=="material"?L("Материал","Material"):kind=="morph"?L("Мимика","Expression"):kind=="collider"?L("Коллизия","Collider"):kind;}}
            public string Address {get{return "0x"+offset.ToString("X6");}}
            public string Title {get{return (text??"").Split('\n')[0];}}
            public bool Match(string q){
                if(q.Length==0)return true;
                if(q.StartsWith("#"))return key==q.Substring(1);
                if(kind=="TTF" && fields!=null && (q.StartsWith("U+",StringComparison.OrdinalIgnoreCase) || q.Length==1 || q.Length==2 && Char.IsSurrogatePair(q,0))){
                    int code;
                    if(q.StartsWith("U+",StringComparison.OrdinalIgnoreCase)){
                        if(!Int32.TryParse(q.Substring(2),System.Globalization.NumberStyles.AllowHexSpecifier,System.Globalization.CultureInfo.InvariantCulture,out code))
                            return false;
                    }else{
                        if(Char.IsSurrogate(q[0]) && q.Length==1)return false;
                        code=Char.ConvertToUtf32(q,0);
                    }
                    // Range aliases (notably LastResort) all use the same glyph.
                    var tokens=fields.Substring(fields.LastIndexOf('\n')+1).Split(' ');
                    foreach(var token in tokens){
                        int first,last;
                        var pair=token.Split('…');
                        if(pair[0].Length<3 || !Int32.TryParse(pair[0].Substring(2),System.Globalization.NumberStyles.AllowHexSpecifier,null,out first))continue;
                        last=first;
                        if(pair.Length>1 && pair[1].Length>=3)Int32.TryParse(pair[1].Substring(2),System.Globalization.NumberStyles.AllowHexSpecifier,null,out last);
                        if(code>=first && code<=last)return true;
                    }
                    return false;
                }
                return key.Contains(q) || Address.IndexOf(q,StringComparison.OrdinalIgnoreCase)>=0 ||
                    (text!=null && text.IndexOf(q,StringComparison.OrdinalIgnoreCase)>=0) ||
                    (fields!=null && fields.IndexOf(q,StringComparison.OrdinalIgnoreCase)>=0) ||
                    (link!=null && link.IndexOf(q,StringComparison.OrdinalIgnoreCase)>=0);
            }
        }

        static bool GxMaterial(string path){
            return System.Text.RegularExpressions.Regex.IsMatch(path,@"(?:\.(?:mdcx?|sskkx?)|-(?:3322f6e4|c457b87e)\.bin)$");
        }
        static bool IsGxCollision(int game,string path){
            return (game==12 || game==21) && (path.EndsWith("/collision.cms") ||
                path.EndsWith(game==12?"/collision.bin":"/collision.collision"));
        }
        bool CanReadData(Row row){
            int game=title.SelectedIndex+1;
            if(row==null || sourceRows!=null)return false;
            if(game==VitaIndex+1)return row.VitaStatus=="table" || row.VitaStatus=="cat" ||
                row.VitaStatus=="model" || (row.VitaFields!=null && row.VitaFields.ContainsKey("IFO rows"));
            if(row.NodesOnly || row.Picture && KeyPath(row).EndsWith(".ffu"))return true;
            string path=KeyPath(row);
            if((game<=5 || game==17) && (path=="sehashindex.dat" || path=="sehashlist.dat" || path=="wavnamelist.dat" ||
                row.Bytes=="0" && path.EndsWith(".ism2")) ||
                (game==2 || game==15) && path.EndsWith("/thumbs.db") ||
                game==4 && row.Bytes=="0" && path.EndsWith(".tmp") ||
                game==5 && row.Bytes=="0" && path.StartsWith("model/dungeon/object/gimmick/") ||
                game==1 && path.EndsWith(".cg") && (path.StartsWith("custom_shader/") || path.StartsWith("sw_custom_shader/")) ||
                (game==1 || game==5) && path.EndsWith(".cpkproj") ||
                (game==2 || game==3) && path.EndsWith("/eventbattle.h"))return true;
            if((game==2 || game==4 || game==17) && (path.EndsWith(".mgp2") || path.EndsWith(".ti") || path.EndsWith(".cwd")) ||
                game==3 && path.EndsWith(".ssa.bak") || game==2 && path=="sce_sys/param.sfo.backup")return true;
            if((game<=5 || game>=15 && game<=17) && row.Kind==Group.Models && !row.EmptyModel &&
                (path.EndsWith(".ism2") || game==4 && Row.NumberedAttachment(path)))return true;
            if(UnityGame(game) && path.EndsWith(".cpk"))return true;
            if((game<=5 || game>=14 && game<=17 || game==11) &&
                System.Text.RegularExpressions.Regex.IsMatch(path,@"\.(?:mpb|ma|ssa|amb)$"))return true;
            if((game==4 || game==11 || game==14) && path.EndsWith(".env"))return true;
            if((game<=5 || game>=15 && game<=17) && (path.EndsWith(".lip") || path.EndsWith(".acf") || path.EndsWith(".anm")))return true;
            if((game==1 || game>=15 && game<=17) && path.Contains("/scope/") && path.EndsWith(".bin"))return true;
            if((game<=3 || game==5) && (path=="sce_sys/param.sfo" ||
                System.Text.RegularExpressions.Regex.IsMatch(path,@"^(?:ver[0-9]{3}/)?dlc[0-9]{3}\.txt$")))return true;
            if(game==6 || game==7)return row.Archive=="Unity" || row.Archive.EndsWith("/main.json",StringComparison.OrdinalIgnoreCase) ||
                path=="data.unity3d" || path=="resources/unity default resources" || path=="resources/unity_builtin_extra" ||
                System.Text.RegularExpressions.Regex.IsMatch(path,@"\.(?:bundle|asset|prefab|unity|csv|bytes|json|playable|controller|overridecontroller|spriteatlas|fbx|tif|bmp|mat|shader|shadergraph|compute)$");
            if(game==8 && path.EndsWith(".gxt") && row.Bytes=="16")return true;
            if(game==8 || game==9)return CanLocateMedia(game,row) ||
                path.EndsWith(".xai") || path.EndsWith(".fnm") || path.EndsWith(".ifo") ||
                System.Text.RegularExpressions.Regex.IsMatch(path,@"\.cat/(?:2|3|5|6|9|11)$") ||
                game==8 && (path=="text/jimakudata.cat/data" || path=="steam/touchuirectdata.cat/data" || path=="shader/initload.cat/data") ||
                game==9 && (path=="touch/touchuirectdata.cat/data" || path=="bootstrap/shader.cat/data");
            if(game==10)return CanLocateMedia(game,row) ||
                System.Text.RegularExpressions.Regex.IsMatch(path,
                    @"\.(?:cat(?:/[01356])?|acf|tch|adf|ttb|tsc|bin|tadjpkg|tcmbpkg|tadjdbpkg|tmo2|tcm|btmv|tactpkg|tdemopkg|fbin|tshd|ttex)$");
            if(game==11)return path.EndsWith(".exi") || path.EndsWith(".exl") || path.StartsWith("data/synctoy_") && path.EndsWith(".dat") ||
                CanLocateMedia(game,row) || row.IsLegacyMap || path.EndsWith(".anm") || path.EndsWith(".bin") || path.EndsWith(".txt") || path.EndsWith(".code");
            if((game==12 || game==21) && (path.EndsWith(".xwb") || path.EndsWith(".xsb") ||
                path.EndsWith(".xgs") || path.EndsWith(".usm")))return true;
            if(IsGxCollision(game,path) || game==21 && path.EndsWith(".collision"))return true;
            if((game==4 || game==21) && path.EndsWith(".mpd"))return true;
            if((game==12 || game==21) && System.Text.RegularExpressions.Regex.IsMatch(path,
                @"(?:\.(?:bls|bsp|rsc|rss|coj|mik|mip|hfp|psb|vsb|spk|olf|key)|-(?:318c2802|466fded3|9b2871cd|f320276c|365db194|49fc98bc|306b709c)\.(?:bin|raw))$"))return true;
            if((game==12 || game==21) && (GxMaterial(path) || path.EndsWith("-6c786150.raw")))return true;
            if(game==12)return System.Text.RegularExpressions.Regex.IsMatch(path,@"\.(?:cl3|gbin|gstr|mpk|msqp|mtsq|csh|csd|txt|xml|tip|tik)$");
            if(game==13)return System.Text.RegularExpressions.Regex.IsMatch(path,
                @"\.(?:ttf|uasset|umap|locres|res|brk|nrm|icu|cnv|cfu|ini|txt|uproject|uplugin|tps|vdf|bin|acb|awb|acf|usm)$");
            if(game==14 && (row.IsLegacyMap || path.EndsWith(".pssg") || path.EndsWith(".co3") ||
                path=="3d/unit/0024/model" || path=="3d/unit/0410/model.pssg.gz" || path.EndsWith(".dae") ||
                path.EndsWith(".mhf") || path.EndsWith("/input.txt") || path.EndsWith(".bat") || path.EndsWith(".swatches")))return true;
            if(game==18 || game==19)return path.EndsWith(".bundle") || path.EndsWith(".assets") || path.EndsWith(".json") ||
                game==18 && (SwitchStartup(path) || path.EndsWith(".ress") || path.EndsWith(".config") ||
                path.EndsWith(".xml") || path.EndsWith(".dat") || path=="data/rawsettings" || path=="data/streamingassets/master_version");
            if(game==20)return System.Text.RegularExpressions.Regex.IsMatch(path,@"\.(?:asset|anim|mat|skel|json|txt|unity|mesh)$");
            if(game==21)return System.Text.RegularExpressions.Regex.IsMatch(path,@"\.(?:cl3|gbin|gstr|mpk|msqp|mtsq|csh|csd|tip|tik|nodes|anm|lip|envelope|itom)$");
            if((game==1 || game==3 || game==5) && row.Dlc &&
                System.Text.RegularExpressions.Regex.IsMatch(path,@"^dl\d{2}\.cpk$"))return true;
            if(game==4 && System.Text.RegularExpressions.Regex.IsMatch(path,
                @"^(?:contents\.arc|main\.(?:txt|inf)|system/database_en[0-9]{3}\.txt|model/chara2?/[^/]+/motion/(?:[^/]+/)*[^/]+\.bin|.+\.anm|.+\.mpb)$"))return true;
            if(!(game<=5 || game>=14 && game<=17))return false;
            return path.EndsWith(".gbin") || path.EndsWith(".gstr") || path.EndsWith(".cl3") ||
                (path.EndsWith("/main.dat") || path=="main.dat" || path.EndsWith(".stcm2"));
        }

        void ShowData(){
            var row=list.SelectedItem as Row;
            if(!CanReadData(row))return;
            timer.Stop();
            ShowSourceData(w,row,0);
        }

        // A CL3 member uses its parent's archive and index. No filename in the
        // original effect may redirect the viewer to a different source.
        static string EffectAddress(string root,DataLine item){
            if(item==null || !root.Split('#')[0].EndsWith(".cl3",StringComparison.OrdinalIgnoreCase))return null;
            if(item.kind=="ISM2_MODEL")return root+"@model/"+item.key+".ism2";
            if(item.kind=="MGP2_MODEL")return root+"@model/"+item.key+".mgp2";
            if(item.kind=="SCOPE_DATA")return root+"@data/"+item.key+".bin";
            if(item.kind=="CWD_DATA" || item.kind=="TI_DATA")return root+"@data/"+item.key+(item.kind=="TI_DATA"?".ti":".cwd");
            if(item.link==null || !item.link.StartsWith(root+"@",StringComparison.Ordinal))return null;
            string suffix=item.link.Substring(root.Length);
            return System.Text.RegularExpressions.Regex.IsMatch(suffix,@"^@(?:image/[0-9]+(?:\.[0-9]+)?|model/[0-9]+(?:\.[0-9]+)?\.mgp2|data/[0-9]+(?:\.[0-9]+)?\.(?:ti|cwd))$")?item.link:null;
        }

        void ShowSourceData(Window owner,Row row,int depth){
            Window dialog;
            using(var stream=Assembly.GetExecutingAssembly().GetManifestResourceStream("ImportData.xaml"))
                dialog=(Window)XamlReader.Load(stream);
            dialog.Owner=owner;dialog.MaxWidth=SystemParameters.WorkArea.Width;dialog.MaxHeight=SystemParameters.WorkArea.Height;
            bool unityData=title.SelectedIndex==18 && row.NodesOnly;
            dialog.Title=(row.NodesOnly?row.Role:L("Чтение данных","Data viewer"))+" · "+row.Name;
            ((TextBlock)dialog.FindName("DataHeading")).Text=dialog.Title;
            ((Button)dialog.FindName("DataBack")).Content=L("← Назад","← Back");
            ((Label)dialog.FindName("DataHint")).Content=unityData?L("Имя, поле или #ID","Name, field or #ID"):L("Текст, поле, адрес или #ID","Text, field, offset or #ID");
            var entries=(ListView)dialog.FindName("DataList");
            var status=(TextBlock)dialog.FindName("DataCount");
            var kind=(ComboBox)dialog.FindName("DataKind");
            var search=(TextBox)dialog.FindName("DataQuery");
            var body=(TextBox)dialog.FindName("DataBody");
            body.VerticalContentAlignment=VerticalAlignment.Top;
            var caption=(TextBlock)dialog.FindName("DataTitle");
            var link=(Button)dialog.FindName("DataLink");
            var geometry=(Button)dialog.FindName("DataGeometry");
            geometry.Content=L("Вершины и материалы","Vertices and materials");
            string root=row.Name.Split('@')[0];
            string member=null;
            Action<string> openEffect=path=>{
                try{
                    var child=new Row{Name=path,Archive=row.Archive,Index=row.Index,Dlc=row.Dlc,Id=row.Id};
                    if(path.StartsWith(root+"@model/",StringComparison.Ordinal)){
                        child.Kind=Group.Models;
                        OpenIndexedModel(dialog,title.SelectedIndex+1,child);
                    }else if(depth<3 && path!=row.Name)ShowSourceData(dialog,child,depth+1);
                }catch(Exception ex){status.Text=ex.GetBaseException().Message;}
            };
            geometry.Click+=delegate{if(member!=null)openEffect(member.Replace("@model/","@data/"));};
            var cols=((GridView)entries.View).Columns;
            cols[1].Header=L("Тип","Type");cols[2].Header=L("Смещение","Offset");cols[3].Header=L("Текст","Text");
            if(KeyPath(row).EndsWith(".ttf"))((Label)dialog.FindName("DataHint")).Content=L("Символ, U+0041 или #ID","Character, U+0041 or #ID");
            if(row.NodesOnly)cols[3].Header=L("Имя","Name");
            if(unityData){cols.RemoveAt(2);cols[2].Width=316;}
            System.Windows.Automation.AutomationProperties.SetName(kind,L("Тип записи","Record type"));
            DataLine[] records=null;
            Row target=null;
            int? selectedTrack=null;
            DataLine selectedCue=null;
            int game=title.SelectedIndex+1;
            Func<DataLine,bool> isRegistry=r=>game==13 && r!=null && r.link!=null &&
                r.link.StartsWith("ue4/"+row.Index+"/registry/",StringComparison.Ordinal);
            Func<DataLine,bool> isGlyph=r=>r!=null && r.page.HasValue && (r.kind=="FFU" && KeyPath(row).EndsWith(".ffu") ||
                game==13 && r.kind=="TTF" && KeyPath(row).EndsWith(".ttf") ||
                game==14 && KeyPath(row).EndsWith(".co3") && (r.kind=="CO3_ATLAS" || r.kind=="CO3_FRAME" || r.kind=="CO3_POLYGON"));
            Func<DataLine,bool> isVariant=r=>r!=null && (game==6 || game==7 || game==18 || game==19) &&
                r.kind=="PrefabVariant" && r.link!=null && r.link.StartsWith("unity/"+row.Index+"/prefab/",StringComparison.Ordinal);
            Func<DataLine,bool> innerModel=r=>r!=null && (game==14 && (r.kind=="PS3_MODEL" || r.kind=="PS3_MOTION") ||
                (game<=5 || game>=15 && game<=17) && (r.kind=="ISM2_MODEL" || r.kind=="ISM2_MOTION") ||
                game==11 && r.kind=="EXI_MODEL" || game==10 && r.kind=="CAT_MODEL" || (game==12 || game==21) && r.kind=="CMS_GROUP" || isVariant(r));
            Func<DataLine,bool> isMip=r=>r!=null && (game==12 || game==21) && r.kind=="SSKK_MIP";
            Func<DataLine,bool> isFxImage=r=>r!=null && (game==8 || game==9) && r.kind=="BR_IMAGE";
            Func<DataLine,bool> linkedMap=r=>r!=null && (r.kind=="ISM2_MAP" || r.kind=="MA_IMAGE" || r.kind=="SSA_IMAGE") && !String.IsNullOrEmpty(r.link) &&
                !String.IsNullOrEmpty(r.mediaArchive) && r.mediaIndex.HasValue && r.mediaIndex.Value>=0;
            Func<DataLine,bool> isTexture=r=>linkedMap(r) || isGlyph(r) || isMip(r) || isFxImage(r) || r!=null && (r.kind=="TI_SPRITE" || r.kind=="THUMB") || game==14 && r!=null && r.kind=="PS3_IMAGE" || r!=null && r.kind=="CL3" && (game<=5 || game>=15 && game<=17) &&
                KeyPath(row).EndsWith(".cl3") && System.Text.RegularExpressions.Regex.IsMatch(r.text,@"\.(?:tid|dds|png|bmp|jpe?g)$",
                    System.Text.RegularExpressions.RegexOptions.IgnoreCase|System.Text.RegularExpressions.RegexOptions.CultureInvariant);
            Func<DataLine,bool> linkedGlyph=r=>r!=null && target!=null && (game==8 || game==9) && r.kind=="CAT_GLYPH";
            Func<DataLine,bool> scopeTracks=r=>r!=null && (r.kind=="SCOPE_CLIP" ||
                (game==12 || game==21) && r.kind=="GX_MOTION" && !String.IsNullOrEmpty(r.clipName)) && row.Archive==r.mediaArchive &&
                r.mediaIndex.HasValue && r.mediaIndex.Value>=0 && !String.IsNullOrEmpty(r.link);
            Func<DataLine,bool> hasTracks=r=>r!=null && (scopeTracks(r) || game==10 && r.kind=="NINJA_TMO" ||
                game!=14 && r.kind=="MA_TRACK" && IsSpriteLayout(row,game) ||
                target!=null && (game==14 && r.kind=="MHF_EVENT" || (game==8 || game==9) && r.kind=="CAT_TMO"));
            Action<DataLine> showTexture=r=>{
                if(!isTexture(r) && !linkedGlyph(r) && (member==null || !member.Contains("@image/")))return;
                var source=linkedGlyph(r)?target:row;
                var map=new TexturePreview.Map{path=linkedMap(r)?r.link:linkedGlyph(r)?source.Name+"@glyph/"+r.key+".dds":
                    isGlyph(r) || isMip(r) || r.kind=="THUMB"?row.Name:
                    member!=null && member.StartsWith(root+"@image/",StringComparison.Ordinal) && r.kind!="TI_SPRITE"?member:
                    isFxImage(r)?row.Name+"@texture/"+r.key+".dds":row.Name+"@image/"+r.key+(r.kind=="PS3_IMAGE"?".dds":""),initialPage=isGlyph(r)?r.page.Value:r.kind=="THUMB"?Int32.Parse(r.key):0,
                    initialLevel=isMip(r)?Int32.Parse(r.key):0,archive=source.Archive,index=Int32.Parse(source.Index),game=game};
                if(linkedMap(r)){
                    map.archive=r.mediaArchive;map.index=r.mediaIndex.Value;
                    if(r.kind=="MA_IMAGE" && r.page.HasValue)map.initialPage=r.page.Value;
                }
                try{
                    TexturePreview.Show(dialog,r.text+" · "+(linkedMap(r)?r.link:source.Name),pythonExe,Path.Combine(Path.GetDirectoryName(gmrScript),"donor_image.py"),
                        SourcePath(game),cli,new[]{map});
                }catch(Exception ex){status.Text=ex.GetBaseException().Message;}
            };
            entries.SelectionChanged+=delegate{
                var item=entries.SelectedItem as DataLine;
                target=null;
                member=(game<=5 || game>=15 && game<=17)?EffectAddress(root,item):null;
                if(item!=null && item.kind=="ISM2_RANGE" && depth<3 && item.link==row.Name+"@faces/"+item.key &&
                    System.Text.RegularExpressions.Regex.IsMatch(item.key,@"^\d{1,3}\.\d{1,9}$"))
                    member=item.link;
                bool mesh=member!=null && member.Contains("@model/");
                bool image=member!=null && member.Contains("@image/");
                if(member==row.Name || depth>=3 && !mesh && !image)member=null;
                geometry.Visibility=mesh && depth<3?Visibility.Visible:Visibility.Collapsed;
                bool cue=item!=null && item.kind=="SE_WAVE";
                if(!cue && member==null && item!=null && !String.IsNullOrEmpty(item.link) && !scopeTracks(item) && !isRegistry(item) && !isTexture(item) && !innerModel(item)){
                    var targetKey=item.link.Split('#')[0].Replace('\\','/').ToLowerInvariant();
                    bool numbered=(game==8 || game==9 || game==10 || game==11 || game==12 || game==14 || game==17 || game==21 || game==22) && item.link.IndexOf('#')>=0;
                    var matches=rows.Where(r=>numbered?String.Equals(r.Name,item.link,StringComparison.OrdinalIgnoreCase):
                        KeyPath(r)==targetKey && (r.Archive==row.Archive || !r.Dlc))
                        .OrderByDescending(r=>r.Archive==row.Archive).Take(2).ToArray();
                    if(matches.Length==1 || matches.Length==2 && matches[0].Archive==row.Archive && matches[1].Archive!=row.Archive)
                        target=matches[0];
                }
                bool motion=hasTracks(item);
                link.Visibility=cue || member!=null || motion || target!=null || isRegistry(item) || isTexture(item) || innerModel(item) || item!=null && item.track.HasValue?Visibility.Visible:Visibility.Collapsed;
                link.Content=mesh?L("Открыть 3D","Open 3D"):image?L("Открыть изображение","Open image"):
                    member!=null && item.kind=="ISM2_RANGE"?L("Открыть грани","Open faces"):
                    member!=null?L("Открыть данные","Open data"):motion?L("Открыть дорожки","Open tracks"):
                    cue || item!=null && item.track.HasValue?L("Открыть в медиатеке","Show in media library"):
                    linkedGlyph(item)?L("Открыть символ","Open glyph"):
                    isRegistry(item)?L("Открыть в реестре","Open in registry"):
                    innerModel(item)?(item.kind=="PS3_MOTION" || item.kind=="ISM2_MOTION"?L("Открыть дорожки","Open tracks"):L("Открыть 3D","Open 3D")):
                    isMip(item)?L("Открыть уровень ","Open mip ")+item.key:
                    isGlyph(item)?L("Открыть страницу ","Open page ")+(item.page.Value+1):isTexture(item)?L("Открыть изображение","Open image"):target!=null?"→  "+target.Name:"";
                caption.Text=item==null?"":item.TypeName+"  #"+item.key+(unityData?"":"   ·   "+item.Address);
                body.Text=item==null?"":(!String.IsNullOrEmpty(item.text)?item.text+"\n\n":"")+
                    (!cue && member==null && target==null && !scopeTracks(item) && !isRegistry(item) && !isTexture(item) && !innerModel(item) && !String.IsNullOrEmpty(item.link)?L("Нет однозначной связи · ","Unresolved link · ")+item.link+"\n":"")+item.fields;
                if(item!=null && item.parent.HasValue){
                    var parent=records.FirstOrDefault(x=>x.key==item.parent.Value.ToString());
                    body.Text+="\n\n"+(parent==null?L("Корневой узел","Root node"):
                        L("Родительский узел","Parent node")+"   #"+parent.key+" · "+parent.text);
                }
                body.ScrollToHome();
            };
            link.Click+=delegate{
                var item=entries.SelectedItem as DataLine;
                if(item!=null && item.kind=="SE_WAVE"){
                    selectedCue=item;
                    dialog.DialogResult=true;
                }else if(item!=null && item.track.HasValue){
                    selectedTrack=item.track.Value;
                    dialog.DialogResult=true;
                }else if(hasTracks(item)){
                    var clip=scopeTracks(item)?new Row{Name=item.link,Archive=item.mediaArchive,Index=item.mediaIndex.Value.ToString()}:
                        (game==10 || item.kind=="MA_TRACK")?row:target;
                    try{using(var curves=new CurveInspector(this,clip,game,dialog,item.clipName??item.key))curves.Show();}
                    catch(Exception ex){status.Text=ex.GetBaseException().Message;}
                }else if(isRegistry(item)){
                    try{using(var view=new PackageInspector(this,row,game)){view.Show(dialog,item.link);}}
                    catch(Exception ex){status.Text=ex.GetBaseException().Message;}
                }else if(innerModel(item)){
                    var child=new Row{Name=isVariant(item)?item.link:item.kind=="CMS_GROUP"?row.Name+"@layer/"+item.key:
                        row.Name+"@model/"+item.key+(game==10?".tmd2":game==11?".exi":game==14?".pssg":".ism2"),Archive=row.Archive,Index=row.Index,Role=item.TypeName,Kind=Group.Models};
                    try{
                        if(item.kind=="ISM2_MODEL" || item.kind=="PS3_MODEL" || item.kind=="CAT_MODEL" || item.kind=="EXI_MODEL" || item.kind=="CMS_GROUP" || isVariant(item))OpenIndexedModel(dialog,game,child);
                        else using(var curves=new CurveInspector(this,child,game,dialog))curves.Show();
                    }catch(Exception ex){status.Text=ex.GetBaseException().Message;}
                }else if(isTexture(item) || linkedGlyph(item) || member!=null && member.Contains("@image/"))showTexture(item);
                else if(member!=null)openEffect(member);
                else if(target!=null)dialog.DialogResult=true;
            };
            entries.MouseDoubleClick+=delegate(object sender,System.Windows.Input.MouseButtonEventArgs e){
                var rowItem=ItemsControl.ContainerFromElement(entries,e.OriginalSource as DependencyObject) as ListViewItem;
                if(rowItem!=null && rowItem.IsSelected && link.Visibility==Visibility.Visible){
                    e.Handled=true;
                    link.RaiseEvent(new RoutedEventArgs(Button.ClickEvent,link));
                }
            };
            Action filter=delegate{
                if(records==null || kind.SelectedIndex<0)return;
                string term=search.Text.Trim();
                var view=records.Where(r=>(kind.SelectedIndex==0 || r.TypeName==(string)kind.SelectedItem) && r.Match(term)).ToArray();
                entries.ItemsSource=view;
                entries.SelectedItem=(row.NodesOnly?view.FirstOrDefault(r=>r.kind=="camera" || r.kind=="collider" ||
                    game==12 && r.text=="EYE"):null)??view.FirstOrDefault();
                if(entries.SelectedItem!=null)entries.ScrollIntoView(entries.SelectedItem);
                status.Text=view.Length+" / "+records.Length+"   ·   "+row.Id+"   ·   "+
                    (row.NodesOnly && (game==6 || game==7 || game==19) && (KeyPath(row).EndsWith(".unity") || KeyPath(row).Contains("map_locator"))?L("Узлы расстановки · координаты и свойства сцены","Placement nodes · scene coordinates and properties"):
                    unityData?L("В пакете нет геометрии · только чтение","This bundle has no mesh · read-only"):
                    row.NodesOnly && (game==6 || game==7)?L("Иерархия префаба · в файле нет геометрии","Prefab hierarchy · no mesh in this file"):
                    row.NodesOnly && game==12?L("Узлы камеры и эффектов · координаты и смещения в MDL","Camera and effect nodes · coordinates and offsets in the MDL"):
                    row.NodesOnly && game!=11?L("Узлы и материалы · в файле ISM2 нет геометрии","Nodes and materials · this ISM2 has no mesh"):
                    row.NodesOnly?L("Исходные координаты · смещения в архиве PCK · в записи нет геометрии","Initial coordinates · offsets in the PCK archive · no mesh in this entry"):
                    records[0].kind=="OP" || records[0].kind=="CALL"?L("Команды не исполняются","Commands are never executed"):
                    L("Только чтение · # ищет точный ID","Read-only · use # for an exact ID"));
            };
            var delay=new System.Windows.Threading.DispatcherTimer{Interval=TimeSpan.FromMilliseconds(150)};
            delay.Tick+=delegate{delay.Stop();filter();};
            search.TextChanged+=delegate{delay.Stop();delay.Start();};
            kind.SelectionChanged+=delegate{delay.Stop();filter();};
            using(var cancel=new CancellationTokenSource()){
                var token=cancel.Token;
                dialog.Closed+=delegate{delay.Stop();cancel.Cancel();};
                dialog.Loaded+=async delegate{
                    search.Focus();
                    status.Text=L("Чтение…","Reading…");
                    try{
                        records=await ReadIndexed<DataLine[]>(row,game,token,"donor_data.py");
                        if(token.IsCancellationRequested)return;
                        if(records==null || records.Length==0)throw new System.IO.InvalidDataException(L("Нет записей","No records"));
                        if(records[0].kind=="OP" || records[0].kind=="CALL")cols[0].Header=L("Код / ID","Code / ID");
                        kind.ItemsSource=new[]{L("Все типы","All types")}.Concat(records.Select(r=>r.TypeName).Distinct()).ToArray();
                        kind.SelectedIndex=0;
                    }catch(Exception e){
                        if(!token.IsCancellationRequested)status.Text=L("Нет подходящей схемы или файл повреждён. ","Unsupported layout or damaged data. ")+e.GetBaseException().Message;
                    }
                };
                if(dialog.ShowDialog()!=true)return;
                if(selectedCue!=null){OpenIndexedCue(row,selectedCue);return;}
                if(selectedTrack.HasValue){OpenMediaForSelection(selectedTrack);return;}
                if(target==null)return;
            }
            Remember(true);
            Restore(new ViewState{Game=title.SelectedIndex,Scope=scopeAvailable?(target.Dlc?2:1):0,Archive=target.Archive,
                Query=target.Id,Id=target.Id,Path=target.Name});
        }
    }
}

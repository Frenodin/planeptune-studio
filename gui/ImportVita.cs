using System;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using System.Text;
using System.Web.Script.Serialization;
using System.Windows;
using System.Windows.Controls;

namespace Svs.ModManager {
    internal sealed partial class CrossGame {
        internal const int VitaIndex=21; // UI is zero-based, the Python source ID and Rb setting are one-based.
        const string VitaId="PCSE00400";
        sealed partial class Row {
            public string VitaStatus;
            public string[] VitaGroups;
            public Dictionary<string,string> VitaFields;
        }

        static void ValidateVita(string folder){
            string root=Path.GetFullPath(folder);
            foreach(string path in new[]{Path.Combine(root,"app",VitaId),Path.Combine(root,VitaId),root}){
                if(!String.Equals(new DirectoryInfo(path).Name,VitaId,StringComparison.OrdinalIgnoreCase))continue;
                var file=new FileInfo(Path.Combine(path,"sce_sys","param.sfo"));
                if(file.Exists && file.Length<=1024*1024 && Regular(file.FullName) &&
                    Directory.Exists(Path.Combine(path,"romdata")) &&
                    Encoding.ASCII.GetString(File.ReadAllBytes(file.FullName)).Contains("UP1063-PCSE00400_00-KAMIJIGENIDOLNEP\0"))return;
            }
            throw new InvalidDataException(L("Выберите папку Producing Perfection с app\\PCSE00400 или саму папку PCSE00400.",
                "Choose the Producing Perfection folder containing app\\PCSE00400 or PCSE00400 itself."));
        }

        static Row VitaRow(string line,JavaScriptSerializer json){
            var v=json.Deserialize<object[]>(line);
            if(v.Length!=8)throw new InvalidDataException(VitaId);
            string key=v[2].ToString(),name=v[1].ToString(),ext=Path.GetExtension(name).ToLowerInvariant();
            var fields=((Dictionary<string,object>)v[7]).ToDictionary(pair=>pair.Key,pair=>pair.Value.ToString());
            string status=v[6].ToString();
            bool dlc=v[5].ToString()=="1", picture=status=="image";
            Group kind=status=="model"?Group.Models:status=="motion"?Group.Animations:
                status=="table" || status=="cat"?Group.Tables:ext==".usm"?Group.Video:
                ext==".awb" || ext==".acb" || ext==".acf" || ext==".wav" || ext==".ogg" || ext==".hca" || ext==".adx"?Group.Audio:
                picture || ext==".gxt" || ext==".png" || ext==".dds" || ext==".jpg" || ext==".bmp"?Group.Textures:
                ext==".sfo" || ext==".fnm"?Group.Tables:Group.Other;
            string label;
            if(!fields.TryGetValue("TITLE",out label)) fields.TryGetValue("CAT name",out label);
            string layout;
            fields.TryGetValue("Layout",out layout);
            Group subject=dlc && key.StartsWith("NEPPCOS") && key!="NEPPCOS000000020"?Group.Outfits:dlc?Group.Items:kind;
            string role=status=="unreadable"?L("Неизвестный заголовок","Unknown header"):
                status=="unsupported"?L("Неизвестная структура","Unsupported layout"):
                status=="io"?L("Ошибка доступа","Read error"):
                status=="empty"?L("Пустой файл","Empty file"):
                status=="limit"?L("Превышен лимит","Limit exceeded"):
                status=="packed"?L("Неизвестное сжатие","Unsupported compression"):
                status=="table"?L("Таблица","Table"):status=="cat"?L("Каталог CAT","CAT index"):
                status=="model"?L("Модель "+layout,layout+" mesh"):
                status=="motion" && fields.ContainsKey("Camera")?L("Камера","Camera"):
                status=="motion"?L("Движение","Motion"):
                status=="invalid"?L("Ошибка формата","Invalid data"):
                status=="missing"?L("Нет IFO","Missing IFO"):
                status=="sfo"?dlc?L("Дополнение","Add-on"):L("Издание","Edition"):
                status=="image"?L("Изображение","Image"):status=="media"?L("Медиатека","Media"):
                status=="cpk"?L("Каталог CPK","CPK index"):L("Только сведения","Properties only");
            string language=name.StartsWith("romdata/sound/en/")?"EN":
                name.StartsWith("romdata/sound/vo_")?L("По умолчанию","Default"):"";
            var row=new Row{Index=v[0].ToString(),Name=name,Archive=key,Bytes=v[3].ToString(),Dlc=dlc,
                Id=VitaId+"/"+key+"#"+v[0],Stored=language,Offset=(fields.ContainsKey("CPK") || fields.ContainsKey("CAT")) && !fields.ContainsKey("CRILAYLA")?v[4].ToString():null,
                Role=role,Kind=kind,SubjectGroup=subject,Picture=picture,HasCurves=status=="motion",ModelLabel=label,
                ModelSearch=String.Join(" ",fields.Values)+" "+language,VitaStatus=status,VitaFields=fields,
                Icon=dlc?"\uE7B8":kind==Group.Audio?"\uE8D6":kind==Group.Video?"\uE714":kind==Group.Textures?"\uEB9F":"\uE8A5"};
            row.VitaGroups=fields["Groups"].Split(new[]{' '},StringSplitOptions.RemoveEmptyEntries);
            row.ModelSearch+=" "+String.Join(" ",row.VitaGroups.Select(VitaName));
            return row;
        }

        const string VitaPrefix=":vita:";
        static readonly string[][] VitaBranches={
            new[]{"edition","Издание","Edition"},
            new[]{"dlc","Дополнения","Add-ons","outfits","Костюмы","Costumes","Neptune","Нептун","Neptune",
                  "Noire","Ноар","Noire","Blanc","Блан","Blanc","Vert","Верт","Vert","items","Предметы","Items"},
            new[]{"concert","Концерты","Concerts","song","Песни","Songs","live","Голоса и эффекты","Voices and effects",
                  "stage","Предметы сцены","Stage items"},
            new[]{"audio","Звук","Audio","default","Основная озвучка","Default voices","en","Английская озвучка","English voices",
                  "bgm","Фоновая музыка","Background music","effects","Эффекты","Effects"},
            new[]{"tables","Таблицы имён","Name tables","characters","Персонажи","Characters","actions","Действия","Actions",
                  "background","Фоны","Backgrounds","story","Сюжет","Story","scripts","Сценарии","Scripts",
                  "ui","Меню","Menus","common","Общие","Common"},
            new[]{"archives","Архивы","Archives"},
            new[]{"movies","Видеоролики","Movies"},
            new[]{"fonts","Шрифты","Fonts"},
            new[]{"manual","Руководство","Manual"},
            new[]{"interface","Интерфейс","Interface"},
            new[]{"save","Значки сохранений","Save icons"},
            new[]{"image","Изображения","Images"},
            new[]{"model","Модели","Models"},
            new[]{"motion","Анимации","Animations"},
            new[]{"media","Медиа для проверки","Media candidates"}
        };
        static string VitaName(string name){
            if(name=="playback")return L("На модели","On model");
            if(name=="texture")return L("Текстура модели","Model texture");
            if(name=="table")return L("Таблица","Table");
            if(name=="cpk" || name=="cat" || name=="ifo" || name=="sfo")return name.ToUpperInvariant();
            foreach(var group in VitaBranches)
                for(int i=0;i<group.Length;i+=3)
                    if(group[i]==name)return L(group[i+1],group[i+2]);
            return name;
        }

        static bool InBranch(Row row,string key){
            if(key==null || key==row.Archive)return true;
            return row.VitaStatus!=null && key.StartsWith(VitaPrefix,StringComparison.Ordinal)
                && row.VitaGroups.Contains(key.Substring(VitaPrefix.Length));
        }

        void BuildVitaTree(){
            var counts=rows.SelectMany(r=>r.VitaGroups).GroupBy(k=>k).ToDictionary(g=>g.Key,g=>g.Count());
            foreach(var branch in VitaBranches){
                string key=branch[0];
                if(!counts.ContainsKey(key))continue;
                int mode=key=="dlc"?2:0;
                var node=MakeNode(VitaName(key)+"   ·   "+counts[key],VitaIndex,mode);
                ((Branch)node.Tag).VitaKey=VitaPrefix+key;
                for(int i=3;i<branch.Length;i+=3){
                    string child=branch[i];
                    if(counts.ContainsKey(child))node.Items.Add(new Package{Name=VitaPrefix+child,Scope=mode,
                        Count=counts[child],Label=VitaName(child)});
                }
                currentRoot.Items.Add(node);
            }
        }

        void VitaFacts(Row row){
            string peer;
            if(row.VitaFields.TryGetValue("Peer",out peer)){
                int index;
                if(Int32.TryParse(peer,out index) && index>=0 && index<rows.Length){
                    var target=rows[index];
                    var jump=new Button{Content=L("Перейти к ","Go to ")+Path.GetExtension(target.Name).TrimStart('.').ToUpperInvariant(),
                        ToolTip=target.Name,Margin=new Thickness(0,6,0,4)};
                    jump.Click+=delegate{
                        Remember(true);
                        vitaFilter.SelectedIndex=0;
                        Restore(new ViewState{Game=VitaIndex,Query="#"+target.Index,Id=target.Id,Path=target.Name});
                    };
                    E<StackPanel>("Facts").Children.Add(jump);
                }
            }
            if(row.VitaGroups.Length>0)Fact(L("Разделы","Sections"),String.Join(" · ",row.VitaGroups.Select(VitaName)));
            foreach(var pair in row.VitaFields){
                string key=pair.Key,v=pair.Value;
                switch(key){
                    case "Groups":case "Peer":case "Scan":case "Removed":continue;
                    case "Owner": key=L("Персонаж","Character");v=VitaName(v);break;
                    case "Pair":key=L("Пара по пути и имени","Same path and stem");break;
                    case "Pair status":key=L("Внешняя пара","External pair");v=v=="absent"?L("Не найдена","Not found"):L("Несколько совпадений","Multiple matches");break;
                    case "PFS":v=v=="1"?L("Найдены метаданные","Metadata found"):L("Не обнаружено","Not detected");break;
                    case "IFO status":key="IFO";v=v=="io"?L("Ошибка доступа","Read error"):L("Неизвестная структура","Unsupported layout");break;
                    case "IFO":v+=" B";break;
                    case "Change":key=L("При проверке","Scan result");v=v=="added"?L("Добавлено","Added"):L("Изменено","Changed");break;
                    case "Gained":key=L("Стало доступно","Newly available");v=String.Join(", ",v.Split(',').Select(x=>VitaName(x.Trim())));break;
                    case "Removed files":key=L("Исчезли при проверке (до 12)","Missing since last scan (up to 12)");break;
                    case "SvS matches":key=L("Возможные связи костей SvS","Candidate SvS joints");break;
                    case "SvS missing":key=L("Не найдены обязательные кости","Missing required joints");break;
                    case "CAT name":key=L("Имя в CAT","CAT name");break;
                    case "Graph only":key=L("Только график","Graph only");v=v=="tail"?L("Ключи за концом клипа","Keys beyond clip end"):L("Повтор ID кости","Duplicate joint ID");break;
                    case "Large atlas":key=L("Большие атласы","Large atlases");v=L("Предпросмотр 1/2","Half-size preview");break;
                    case "Camera":key=L("Каналы камеры","Camera channels");v=L("Да","Yes");break;
                    case "Geometry only":key=L("Предпросмотр","Preview");v=L("Только геометрия","Geometry only");break;
                    case "Reduced weights":key=L("Вершины с сокращёнными весами","Vertices with reduced weights");break;
                    case "Keys":key=L("Ключи движения","Transform keys");break;
                    case "Slots":key=L("Слоты текстур","Texture slots");break;
                    case "Diffuse":key=L("Подобрано текстур","Matched textures");break;
                    case "Diffuse files":key=L("Слот и текстура","Slot and texture");break;
                    case "Ambiguous slots":key=L("Несколько текстур для слота","Ambiguous slots");break;
                    case "TITLE_ID":key=L("Код издания","Edition ID");break;
                    case "APP_VER":key=L("Версия приложения","Application version")+" (APP_VER)";break;
                    case "PSP2_DISP_VER":key=L("Системная версия","System version")+" (PSP2_DISP_VER)";break;
                    case "PARENTAL_LEVEL":key=L("Уровень родительского контроля","Parental control level");break;
                }
                Fact(key,v);
            }
        }

        ComboBox vitaFilter;
        void InitVitaFilter(){
            vitaFilter=E<ComboBox>("VitaFilter");
            vitaFilter.ItemsSource=new[]{L("Все результаты","All results"),L("Метаданные","Metadata"),
                L("Архивы и таблицы","Archives and tables"),L("Для просмотра","Preview candidates"),
                L("Неизвестный заголовок","Unknown header"),L("Нет обработчика","Unsupported"),
                L("Ошибки и ограничения","Errors and limits"),
                L("Стало доступно","Newly available"),L("Новые и изменённые","Added or changed")};
            vitaFilter.SelectedIndex=0;
            vitaFilter.SelectionChanged+=delegate{if(rows!=null && current!=null)Filter();};
        }

        bool VitaMatch(Row row){
            if(row.VitaStatus==null)return true;
            string s=row.VitaStatus;
            switch(vitaFilter.SelectedIndex){
                case 1:return s=="sfo" || s=="missing";
                case 2:return s=="table" || s=="cpk" || s=="cat";
                case 3:return s=="image" || s=="media" || s=="motion" || s=="model";
                case 4:return s=="unreadable";
                case 5:return s=="file" || s=="unsupported" || s=="packed";
                case 6:return s=="invalid" || s=="empty" || s=="io" || s=="limit" || s=="missing" ||
                    row.VitaFields.ContainsKey("IFO status") && row.VitaFields["IFO status"]=="io";
                case 7:return row.VitaFields.ContainsKey("Gained");
                case 8:return row.VitaFields.ContainsKey("Change");
                default:return true;
            }
        }

        void VitaSelection(Row row,TextBlock hint){
            B("Links").IsEnabled=false;
            hint.Text=row.VitaStatus=="io"?L("Не удалось прочитать файл. Проверьте права доступа и доступность папки.","Cannot read the file. Check permissions and folder availability."):
                row.VitaStatus=="unsupported" || row.VitaStatus=="packed" || row.VitaStatus=="empty" || row.VitaStatus=="limit"?row.Role:
                row.VitaStatus=="motion"?L("Откройте дорожки движения. Для просмотра в 3D нужен один подходящий скелет.","Inspect the motion tracks. 3D playback requires a unique matching skeleton."):
                row.VitaStatus=="model"?L("Текстуры подбираются по имени. Проверьте связи костей SvS в данных модели.","Textures are matched by name. Inspect candidate SvS joints in View data."):
                row.VitaStatus=="cat" || row.VitaStatus=="table"?L("Откройте данные для просмотра записей.","Use View data to inspect records."):
                row.VitaStatus=="unreadable"?L("Заголовок не распознан. Путь и имя позволяют определить назначение файла, но содержимое пока недоступно.",
                "Unrecognized header. The path and name suggest a purpose, but the contents are unavailable."):
                row.VitaStatus=="invalid"?L("Проверьте формат и принадлежность файла изданию PCSE00400.","Check the file format and PCSE00400 edition."):
                row.VitaStatus=="missing"?L("Описание DLC найдено, файл IFO отсутствует или пуст.","DLC metadata found but the IFO is missing or empty."):
                row.VitaStatus=="sfo"?L("Сведения из param.sfo. Наличие дополнения не подтверждает доступ к его моделям.",
                    "Metadata from param.sfo. An add-on entry does not guarantee access to its models."):
                row.VitaStatus=="cpk"?L("Содержимое архива доступно в дереве слева.","Select the archive in the tree to browse its contents."):
                L("Доступны свойства файла.","File properties available.");
        }

        void VitaSummary(Row[] data){
            int packs=data.Count(r=>r.Dlc && r.VitaStatus=="sfo");
            int metadata=data.Count(r=>r.VitaStatus=="sfo" || r.VitaStatus=="missing");
            int headers=data.Count(r=>r.VitaStatus=="unreadable");
            int previews=data.Count(r=>r.Picture || r.VitaStatus=="media" || r.VitaStatus=="model" || r.VitaStatus=="motion");
            bool pfs=data.Length!=0 && data[0].VitaFields.ContainsKey("PFS") && data[0].VitaFields["PFS"]=="1";
            E<TextBlock>("Forms").Text=VitaId+"   ·   DLC "+packs+" / "+data.Count(r=>r.Dlc)+
                L("   ·   Метаданные ","   ·   Metadata ")+metadata+
                L("   ·   Для просмотра ","   ·   Preview candidates ")+previews+
                (headers==0?"":L("   ·   Неизвестный заголовок ","   ·   Unknown header ")+headers+
                   (pfs?L("   ·   Возможна защита PFS","   ·   Possible PFS protection"):""));
            string status;
            if(data.Length>0 && data[0].VitaFields.TryGetValue("Scan",out status)){
                int fresh=data.Count(r=>r.VitaFields.ContainsKey("Gained"));
                int changed=data.Count(r=>r.VitaFields.ContainsKey("Change"));
                E<TextBlock>("Forms").Text+="   ·   "+(status=="first"?L("Первая проверка","First scan"):
                    status=="unavailable"?L("История недоступна","History unavailable"):
                    status=="reset"?L("История начата заново","History reset"):
                    L("Стало доступно ","Newly available ")+fresh+L(" · Новых и изменённых "," · Added or changed ")+changed+
                    L(" · Удалено "," · Removed ")+data[0].VitaFields["Removed"]);
            }
            B("Banks").Visibility=data.Any(r=>r.VitaStatus=="media")?Visibility.Visible:Visibility.Collapsed;
        }
    }
}

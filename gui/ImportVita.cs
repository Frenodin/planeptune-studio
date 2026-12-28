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
            fields.TryGetValue("TITLE",out label);
            Group subject=dlc && key.StartsWith("NEPPCOS") && key!="NEPPCOS000000020"?Group.Outfits:dlc?Group.Items:kind;
            string role=status=="unreadable"?L("Неизвестный заголовок","Unknown header"):
                status=="unsupported"?L("Неизвестная структура","Unsupported layout"):
                status=="io"?L("Ошибка доступа","Read error"):
                status=="empty"?L("Пустой файл","Empty file"):
                status=="limit"?L("Превышен лимит","Limit exceeded"):
                status=="packed"?L("Неизвестное сжатие","Unsupported compression"):
                status=="table"?L("Таблица","Table"):status=="cat"?L("Каталог CAT","CAT index"):
                status=="model"?L("Модель TMD0","TMD0 mesh"):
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
            return row;
        }

        ComboBox vitaFilter;
        void InitVitaFilter(){
            vitaFilter=E<ComboBox>("VitaFilter");
            vitaFilter.ItemsSource=new[]{L("Все результаты","All results"),L("Метаданные","Metadata"),
                L("Архивы и таблицы","Archives and tables"),L("Для просмотра","Preview candidates"),
                L("Неизвестный заголовок","Unknown header"),L("Нет обработчика","Unsupported"),
                L("Ошибки и ограничения","Errors and limits")};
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
                default:return true;
            }
        }

        void VitaSelection(Row row,TextBlock hint){
            B("Links").IsEnabled=false;
            hint.Text=row.VitaStatus=="io"?L("Не удалось прочитать файл. Проверьте права доступа и доступность папки.","Cannot read the file. Check permissions and folder availability."):
                row.VitaStatus=="unsupported" || row.VitaStatus=="packed" || row.VitaStatus=="empty" || row.VitaStatus=="limit"?row.Role:
                row.VitaStatus=="motion"?L("Откройте дорожки движения. Для просмотра в 3D нужен один подходящий скелет.","Inspect the motion tracks. 3D playback requires a unique matching skeleton."):
                row.VitaStatus=="model"?L("Модель с нейтральным материалом. Список костей доступен в данных.","Mesh with a neutral material. View data to inspect its bones."):
                row.VitaStatus=="cat" || row.VitaStatus=="table"?L("Откройте данные для просмотра записей.","Use View data to inspect records."):
                row.VitaStatus=="unreadable"?L("Заголовок не читается. Возможна защита или повреждение файла. Доступны путь и размер.",
                "Unreadable header. The file may be protected or damaged. Only its path and size are available."):
                row.VitaStatus=="invalid"?L("Проверьте формат и принадлежность файла изданию PCSE00400.","Check the file format and PCSE00400 edition."):
                row.VitaStatus=="missing"?L("Описание DLC найдено, файл IFO отсутствует или пуст.","DLC metadata found but the IFO is missing or empty."):
                row.VitaStatus=="sfo"?L("Сведения из param.sfo. Наличие дополнения не подтверждает доступ к его моделям.",
                    "Metadata from param.sfo. An add-on entry does not guarantee access to its models."):
                row.VitaStatus=="cpk"?L("Содержимое архива доступно в дереве слева.","Select the archive in the tree to browse its contents."):
                L("Доступны свойства файла.","File properties available.");
            foreach(var pair in row.VitaFields){
                if(pair.Key=="IFO status")Fact("IFO",pair.Value=="io"?L("Ошибка доступа","Read error"):L("Неизвестная структура","Unsupported layout"));
                else if(pair.Key=="PFS")Fact("PFS",pair.Value=="1"?L("Найдены метаданные","Metadata found"):L("Не обнаружено","Not detected"));
                else Fact(pair.Key,pair.Key=="IFO"?pair.Value+" B":pair.Value);
            }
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
            B("Banks").Visibility=data.Any(r=>r.VitaStatus=="media")?Visibility.Visible:Visibility.Collapsed;
        }
    }
}

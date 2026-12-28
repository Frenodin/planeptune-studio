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
            Group kind=ext==".usm"?Group.Video:
                ext==".awb" || ext==".acb" || ext==".acf" || ext==".wav" || ext==".ogg" || ext==".hca" || ext==".adx"?Group.Audio:
                picture || ext==".gxt" || ext==".png" || ext==".dds" || ext==".jpg" || ext==".bmp"?Group.Textures:
                ext==".sfo" || ext==".fnm"?Group.Tables:Group.Other;
            string label;
            fields.TryGetValue("TITLE",out label);
            Group subject=dlc && key.StartsWith("NEPPCOS") && key!="NEPPCOS000000020"?Group.Outfits:dlc?Group.Items:kind;
            string role=status=="invalid"?L("Ошибка формата","Invalid data"):
                status=="missing"?L("Нет IFO","Missing IFO"):
                status=="sfo"?dlc?L("Дополнение","Add-on"):L("Издание","Edition"):
                status=="image"?L("Изображение","Image"):status=="media"?L("Медиатека","Media"):
                status=="cpk"?L("Каталог CPK","CPK index"):L("Только сведения","Properties only");
            string language=name.StartsWith("romdata/sound/en/")?"EN":
                name.StartsWith("romdata/sound/vo_")?L("По умолчанию","Default"):"";
            var row=new Row{Index=v[0].ToString(),Name=name,Archive=key,Bytes=v[3].ToString(),Dlc=dlc,
                Id=VitaId+"/"+key+"#"+v[0],Stored=language,Offset=fields.ContainsKey("CPK")?v[4].ToString():null,
                Role=role,Kind=kind,SubjectGroup=subject,Picture=picture,ModelLabel=label,
                ModelSearch=String.Join(" ",fields.Values)+" "+language,VitaStatus=status,VitaFields=fields,
                Icon=dlc?"\uE7B8":kind==Group.Audio?"\uE8D6":kind==Group.Video?"\uE714":kind==Group.Textures?"\uEB9F":"\uE8A5"};
            return row;
        }

        void VitaSelection(Row row,TextBlock hint){
            B("Links").IsEnabled=false;
            hint.Text=row.VitaStatus=="unreadable"?L("Заголовок не читается. Возможна защита или повреждение файла. Доступны путь и размер.",
                "Unreadable header. The file may be protected or damaged. Only its path and size are available."):
                row.VitaStatus=="invalid"?L("Проверьте формат и принадлежность файла изданию PCSE00400.","Check the file format and PCSE00400 edition."):
                row.VitaStatus=="missing"?L("Описание DLC найдено, файл IFO отсутствует или пуст.","DLC metadata found but the IFO is missing or empty."):
                row.VitaStatus=="sfo"?L("Сведения из param.sfo. Наличие дополнения не подтверждает доступ к его моделям.",
                    "Metadata from param.sfo. An add-on entry does not guarantee access to its models."):
                row.VitaStatus=="cpk"?L("Содержимое архива доступно в дереве слева.","Select the archive in the tree to browse its contents."):
                L("Доступны свойства файла.","File properties available.");
            foreach(var pair in row.VitaFields)Fact(pair.Key,pair.Key=="IFO"?pair.Value+" B":pair.Value);
        }

        void VitaSummary(Row[] data){
            int packs=data.Count(r=>r.Dlc && r.VitaStatus=="sfo");
            int metadata=data.Count(r=>r.VitaStatus=="sfo" || r.VitaStatus=="missing");
            int available=data.Count(r=>r.Picture || r.VitaStatus=="media" || r.VitaStatus=="cpk");
            E<TextBlock>("Forms").Text=VitaId+"   ·   DLC "+packs+" / "+data.Count(r=>r.Dlc)+
                L("   ·   Метаданные ","   ·   Metadata ")+metadata+
                L("   ·   Только сведения ","   ·   Properties only ")+(data.Length-metadata-available)+
                L("   ·   Для просмотра ","   ·   Preview candidates ")+available;
            B("Banks").Visibility=data.Any(r=>r.VitaStatus=="media")?Visibility.Visible:Visibility.Collapsed;
        }
    }
}

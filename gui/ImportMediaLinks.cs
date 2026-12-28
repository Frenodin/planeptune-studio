using System;
using System.IO;
using System.Linq;
using System.Text.RegularExpressions;
using System.Windows;
using System.Windows.Controls;

namespace Svs.ModManager {
    internal sealed partial class CrossGame {
        sealed partial class Row {
            public string PreferredWave;
        }

        Row mediaOrigin;
        int? mediaTrack;

        static readonly Regex sourceMediaPattern = new Regex(@"\.(?:acb|awb|hca|snd|ahx|adx|sfd|usm|movie|mp4|wmv|wsb|wwb|xwb)$",
            RegexOptions.CultureInvariant);

        // Files and the media library have distinct indices. The suffix in disc
        // paths is the TOC record number, while Row.Index is the asset ID.
        static bool CanLocateMedia(int game,Row row){
            if(row==null || game<6 || game==20)return false;
            if(game==VitaIndex+1)return row.VitaStatus=="media";
            string path=KeyPath(row);
            if(game==6 || game==7)return path.EndsWith(".acb.bytes") || path.EndsWith(".cpk");
            if(game==18 || game==19)return path.EndsWith(".cpk");
            return sourceMediaPattern.IsMatch(path);
        }

        static Row ResolveMedia(int game,Row row,ILookup<string,Row> lookup){
            if(game==VitaIndex+1)return row.Offset==null?lookup[row.Name].FirstOrDefault():
                lookup[row.Archive].FirstOrDefault(r=>r.Index==row.Index && r.Name==row.Name);
            string path=KeyPath(row), archive=path;
            string member=null, number=null;
            if(game==6 || game==7){
                if(path.EndsWith(".acb.bytes")){archive="Unity";member=row.Name;}
                else archive=row.Archive;
            }else if(game>=14 && game<=17){
                archive=Path.GetFileNameWithoutExtension(row.Archive);
                number=row.Name.Substring(row.Name.LastIndexOf('#')+1);
                member=path;
            }else if(game==11 && path.EndsWith(".snd")){
                archive="Data/"+row.Archive;
                number=row.Name.Substring(row.Name.LastIndexOf('#')+1);
                if(!path.StartsWith(row.Archive+"/",StringComparison.OrdinalIgnoreCase))return null;
                member=Path.GetFileNameWithoutExtension(row.Archive)+path.Substring(row.Archive.Length);
            }else{
                archive=(game==9 || game==11?"Data/":game==10?"GameData/":game==12?"resource/":"")+path;
                if(!lookup.Contains(archive)){
                    // External wave banks share a stem with the cue sheet.
                    if((game==8 || game==9) && path.EndsWith(".wsb"))
                        archive=archive.Substring(0,archive.Length-3)+"wwb";
                    if((game==10 || game==13) && path.EndsWith(".acb"))
                        archive=archive.Substring(0,archive.Length-3)+"awb";
                }
            }
            var entries=lookup[archive];
            if(member==null)return entries.FirstOrDefault();
            var matches=entries.Where(x=>(number==null || number==x.Index) &&
                String.Equals(x.Name,member,StringComparison.OrdinalIgnoreCase)).Take(2).ToArray();
            return matches.Length==1?matches[0]:null;
        }

        void OpenMediaForSelection(int? track=null){
            var row=list.SelectedItem as Row;
            if(converting || sourceRows!=null || !CanLocateMedia(title.SelectedIndex+1,row))return;
            mediaOrigin=row;
            mediaTrack=track;
            B("Banks").RaiseEvent(new RoutedEventArgs(Button.ClickEvent));
        }

        void OpenIndexedCue(Row origin,DataLine cue){
            int id;
            if(converting || sourceRows!=null || String.IsNullOrEmpty(cue.link) ||
                !Int32.TryParse(cue.key,out id) || id<0)return;
            mediaOrigin=new Row{Name=cue.link,Archive=origin.Archive,PreferredWave=cue.key};
            mediaTrack=null;
            B("Banks").RaiseEvent(new RoutedEventArgs(Button.ClickEvent));
        }

        void FocusMedia(int game,Row[] sounds,Row origin,int? track){
            var labels=sounds.ToLookup(x=>x.Archive,StringComparer.OrdinalIgnoreCase);
            Row found;
            if(origin.PreferredWave==null)found=ResolveMedia(game,origin,labels);
            else if(game==17){
                // ReVerse lists one ACB per row. Pick the wave inside it at playback.
                found=labels[Path.GetFileNameWithoutExtension(origin.Archive)].SingleOrDefault(
                    x=>String.Equals(x.Name,origin.Name,StringComparison.OrdinalIgnoreCase));
                if(found!=null)found.PreferredWave=origin.PreferredWave;
            }else{
                // XACT lists each track separately. The DAT ordinal is not a wave ID.
                found=labels[origin.Name].SingleOrDefault(x=>x.Index==origin.PreferredWave);
            }
            if(found!=null && track.HasValue)
                found=labels[found.Archive].SingleOrDefault(x=>x.Index==track.Value.ToString());
            if(found==null)throw new InvalidDataException(L("Нет однозначной связи с медиатекой. Проверьте комплект игры.",
                "No unique media match. Check the source installation."));
            Remember(true);
            bankTarget=new ViewState{Game=game-1,Media=true,Archive=found.Archive,Path=found.Name,Id=found.Id};
        }
    }
}

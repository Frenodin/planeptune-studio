using System;
using System.Diagnostics;
using System.IO;
using System.Threading.Tasks;
using System.Web.Script.Serialization;
using System.Windows;
using System.Windows.Automation;
using System.Windows.Controls;

namespace Svs.ModManager
{
    internal sealed partial class ScenePlacement
    {
        private sealed class ExportedMap {
            public string directory {get;set;}
            public string archive {get;set;}
            public int count {get;set;}
            public long size {get;set;}
        }
        private string mapOutput;
        private bool exportingMap;

        private void InitMapExport() {
            Btn("ExportMap").Content=D("Экспорт .svsmod","Export .svsmod");
            Btn("ExportMap").Click+=async delegate {await ExportMapAsync();};
            Btn("ExportFolder").Content=D("Открыть папку","Open folder");
            Btn("ExportFolder").Click+=delegate {
                try {
                    if(!Directory.Exists(mapOutput))throw new DirectoryNotFoundException(mapOutput);
                    Process.Start(new ProcessStartInfo("explorer.exe",StatusScreen.Argument(mapOutput)){UseShellExecute=false});
                } catch(Exception e){MapExportMessage(e.Message,null);}
            };
            UpdateMapExport();
        }
        private void UpdateMapExport() {
            var b=Btn("ExportMap");
            int count=draftMap==null?0:draftMap.Count;
            b.IsEnabled=!exportingMap && count>0 && draftError==null && editTarget==null;
            b.ToolTip=exportingMap?D("Идёт экспорт…","Exporting…"):draftError??(editTarget!=null?
                D("Сохраните изменения или закройте ввод.","Save changes or close the form."):count==0?
                D("Сначала измените объект карты.","Edit a map object first."):
                D("Экспортировать все правки карты · ","Export all map edits · ")+count);
        }
        private void ClearMapExport() {
            mapOutput=null;
            Element<DockPanel>("DetailExportResult").Visibility=Visibility.Collapsed;
            AutomationProperties.SetHelpText(Btn("ExportMap"),"");
            UpdateMapExport();
        }
        private void MapExportMessage(string text,string folder) {
            mapOutput=folder;
            var label=Txt("ExportStatus");
            label.Text=text;label.ToolTip=folder??text;
            Element<DockPanel>("DetailExportResult").Visibility=Visibility.Visible;
            Btn("ExportFolder").Visibility=folder==null?Visibility.Collapsed:Visibility.Visible;
            AutomationProperties.SetHelpText(Btn("ExportMap"),folder??"");
        }
        private async Task ExportMapAsync() {
            if(!Btn("ExportMap").IsEnabled || toolDrag!=null || draftMap==null)return;
            var map=PickedMap;
            var file=draftPath;
            var snapshot=draftText;
            var scene=detail;
            var token=stop.Token;
            exportingMap=true;UpdateMapExport();
            MapExportMessage(D("Сверка с файлами игры и сборка пакетов…","Checking game files and building packages…"),null);
            try {
                var result=await Task.Run(()=>new JavaScriptSerializer().Deserialize<ExportedMap>(
                    objectContext.ExportMap(map,file,snapshot,token)),token);
                if(scene==detail && draftText==snapshot && !token.IsCancellationRequested)
                    MapExportMessage(D("Карта #","Map #")+map.map+D(" · правок "," · edits ")+result.count+
                        " · "+Path.GetFileName(result.archive)+" ("+result.size+D(" Б)"," B)")+
                        D(" · Импортируйте оба пакета во вкладке «Моды»."," · Import both packages under Mods."),result.directory);
            } catch(OperationCanceledException) {
            } catch(Exception e) {
                if(scene==detail && draftText==snapshot && !token.IsCancellationRequested)
                    MapExportMessage(D("Ошибка экспорта · ","Export error · ")+e.GetBaseException().Message,null);
            } finally {
                exportingMap=false;
                if(!token.IsCancellationRequested)UpdateMapExport();
            }
        }
    }
}

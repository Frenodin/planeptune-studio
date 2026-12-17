using System;
using System.IO;
using System.Diagnostics;
using System.Threading.Tasks;
using System.Windows;
using System.Windows.Controls;

namespace Svs.ModManager {
    internal sealed partial class GameEditor {
        private sealed class TrialSummary {
            public string build,report,photo,tag;
            public int group,ready,visible,frames;
            public double median,p95,worst,maxError;
            public bool restored,confirmed;
            public override string ToString(){
                return (tag??Path.GetFileName(Path.GetDirectoryName(report)))+"   ·   "+group+" × #110   ·   "+
                    median.ToString("0.00")+(EditorText.English?" ms":" мс")+"   ·   P95 "+p95.ToString("0.00");
            }
        }
        private sealed class TrialHistory {public TrialSummary[] runs;}
        private static string TrialText(string ru,string en){return EditorText.English?en:ru;}
        private void InitLoadPanel(){
            var sizes=Element<ComboBox>("LoadGroup");
            sizes.ItemsSource=new[]{1,6,12,30};sizes.SelectedIndex=0;
            Element<Expander>("LoadPanel").Header=TrialText("Нагрузочная проверка · отдельная встреча","Load test · separate encounter");
            Element<TextBlock>("LoadDescription").Text=TrialText(
                "Виртуальный лес · У реки, #102001. Слайну #110, ур. 1, 288 HP. Встреча #1011 содержит 6 мест. Группы из 12 и 30 доступны только на стенде. Состав проекта и экспорт не меняются.",
                "Virtual Forest · Riverside #102001. Dogoo #110, Lv. 1, 288 HP. Encounter #1011 has 6 native slots. Groups of 12 and 30 are stand-only. Project roster and export remain unchanged.");
            Element<Button>("LoadRun").Content=TrialText("Запустить игру · 60 кадров","Launch game · 60 frames");
            Element<Button>("LoadHistory").Content=TrialText("Прошлые замеры","Previous runs");
            Element<Button>("LoadFolder").Content=TrialText("Открыть папку отчёта","Open report folder");
            Element<Button>("LoadRun").Click+=async delegate{await RequestLoadReport(true);};
            Element<Button>("LoadHistory").Click+=async delegate{await RequestLoadReport(false);};
            var reports=Element<ComboBox>("LoadReports");
            reports.SelectionChanged+=delegate{ShowLoadReport(reports.SelectedItem as TrialSummary);};
            Element<Button>("LoadFolder").Click+=delegate{
                var row=reports.SelectedItem as TrialSummary;
                if(row!=null && File.Exists(row.report))Process.Start(new ProcessStartInfo(Path.GetDirectoryName(row.report)){UseShellExecute=true});
            };
            if(!standReady)Element<Button>("LoadRun").ToolTip=StandHint;
        }
        private void ShowLoadReport(TrialSummary row) {
            var photo=Element<Image>("LoadPhoto");photo.Source=null;
            Element<Button>("LoadFolder").Visibility=Shown(row!=null);
            var label=Element<TextBlock>("LoadSummary");
            if(row==null){label.Text="";return;}
            string ms=TrialText(" мс"," ms");
            label.Text=TrialText("Сборка ","Build ")+row.build+"   ·   "+
                TrialText("Модели ","Models ")+row.ready+"/"+row.group+"   ·   "+
                TrialText("В кадре ","In view ")+row.visible+"/"+row.group+"   ·   "+
                TrialText("Отклонение до ","Max deviation ")+row.maxError.ToString("0.#####")+TrialText(" м"," m")+"\n"+
                row.frames+TrialText(" кадров   ·   Медиана "," frames   ·   Median ")+row.median.ToString("0.00")+ms+
                "   ·   P95 "+row.p95.ToString("0.00")+ms+TrialText("   ·   Макс. ","   ·   Max ")+row.worst.ToString("0.00")+ms+
                (row.restored?TrialText("   ·   Откат проверен","   ·   Rollback verified"):TrialText("   ·   Проверьте откат","   ·   Check rollback"))+
                (row.ready!=row.group || row.maxError>.05?TrialText("\nПроверьте модели и точки появления.","\nCheck models and spawn points."):"")+
                (row.visible<row.ready?TrialText("\nЧасть моделей вне кадра или не видна камере.","\nSome models are out of frame or hidden from the camera."):"");
            if(File.Exists(row.photo))using(var stream=File.OpenRead(row.photo))photo.Source=Picture(stream);
        }
        private async Task RequestLoadReport(bool launch){
            if(busy || (launch && !standReady))return;
            var state=Element<TextBlock>("LoadState");
            var reports=Element<ComboBox>("LoadReports");
            int count=(int)Element<ComboBox>("LoadGroup").SelectedItem;
            Working(true);
            try {
                reports.ItemsSource=null;reports.Visibility=Visibility.Collapsed;ShowLoadReport(null);
                string request=json.Serialize(new{count=count});
                state.Text=launch?TrialText("Один вход в бой и проверка отката…","One battle entry and rollback check…"):TrialText("Чтение отчётов…","Reading reports…");
                var output=await Task.Run(()=>Backend(launch?"load-trial":"load-history",null,input:launch?request:null));
                var rows=launch?new[]{json.Deserialize<TrialSummary>(output)}:json.Deserialize<TrialHistory>(output).runs;
                state.Text=rows.Length==0?TrialText("Для текущей сборки замеров пока нет.","No results for this build."):
                    TrialText("Результат относится к этой сборке и сцене. Максимальный размер группы не установлен.",
                              "Results apply to this build and scene. The maximum group size is unknown.");
                reports.ItemsSource=rows;reports.Visibility=Shown(rows.Length>0);reports.SelectedIndex=rows.Length>0?0:-1;
            }catch(Exception e){
                state.Text=e.GetBaseException().Message;
                IssueReport.Record(IssueReport.Area.Battle,e);
            }finally{Working(false);}
        }
    }
}

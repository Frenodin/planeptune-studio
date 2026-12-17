using System;
using System.Collections.Generic;
using System.Globalization;
using System.IO;
using System.Linq;
using System.Windows.Controls;

namespace Svs.ModManager {
    internal sealed partial class GameEditor {
        private sealed partial class ProjectHub {
            public class IdRow {
                public string key {get;set;}
                public int number {get;set;}
                public string title {get;set;}
                public string label {get;set;}
                public string bounds {get;set;}
                public string hint {get;set;}
                public Action edited;
                private string text;
                public string Replacement {
                    get{return text;}
                    set{if(text!=value){text=value;if(edited!=null)edited();}}
                }
            }

            IdRow[] idRows;
            string approval;
            void SetupIds(){
                E<TabItem>("Ids").Header=D("Смена ID","Change IDs");
                Btn("ReadIds").Content=D("Загрузить записи","Load records");
                Btn("PreviewIds").Content=D("Показать замены","Preview changes");
                Btn("ApplyIds").Content=D("Применить замены","Apply changes");
                Label("IdHint").Text=D("Загрузите записи проекта. Впишите новые ID справа от стрелок и проверьте ссылки. Оставьте поле пустым, чтобы сохранить номер. Отмена всей операции — в истории.",
                    "Load project records. Enter new IDs after the arrows and review references. Leave the field blank to keep an ID. Undo the whole change in History.");
                Btn("ReadIds").Click+=async delegate{await Execute("id-list");};
                Btn("PreviewIds").Click+=async delegate{await Execute("id-preview");};
                Btn("ApplyIds").Click+=async delegate{await Execute("id-apply");};
            }

            void InvalidatePlan(){
                approval=null;
                Btn("ApplyIds").IsEnabled=false;
                E<TextBox>("IdPlan").Clear();
                Btn("PreviewIds").IsEnabled=idRows!=null && idRows.Any(r=>!String.IsNullOrWhiteSpace(r.Replacement));
            }

            Dictionary<string,int> Replacements(string cmd){
                if(cmd!="id-preview" && cmd!="id-apply")return null;
                if(idRows==null)throw new InvalidDataException(D("Загрузите записи.","Load records."));
                var edits=new Dictionary<string,int>();
                foreach(var row in idRows){
                    if(String.IsNullOrWhiteSpace(row.Replacement))continue;
                    int number;
                    if(!Int32.TryParse(row.Replacement.Trim(),NumberStyles.None,CultureInfo.InvariantCulture,out number))
                        throw new InvalidDataException(row.key+" · "+row.bounds);
                    if(row.number!=number)edits.Add(row.key,number);
                }
                if(edits.Count==0)throw new InvalidDataException(D("Введите новые ID.","Enter new IDs."));
                return edits;
            }

            void RefreshIds(string cmd){
                Btn("ReadIds").IsEnabled=!String.IsNullOrEmpty(current.key);
                if(cmd!="id-preview"){
                    idRows=current.idRows;
                    if(idRows!=null)foreach(var row in idRows){
                        row.hint=D("Новый ID","New ID")+" · "+row.title+" #"+row.number+" · "+row.bounds;
                        row.edited=InvalidatePlan;
                    }
                    E<ListBox>("IdRows").ItemsSource=idRows;
                }
                InvalidatePlan();
                if(cmd=="id-list"){
                    Label("Status").Text=idRows!=null && idRows.Length>0?
                        D("Доступно для замены · ","Available records · ")+idRows.Length:
                        D("Сначала создайте запись в «Редакторе записей».","Create a record in the Record editor first.");
                }
                if(cmd!="id-preview" && cmd!="id-apply")return;
                var area=E<TextBox>("IdPlan");
                var issues=current.issues??new string[0];
                var plan=current.plan??new string[0];
                approval=current.approval;
                Btn("ApplyIds").IsEnabled=cmd=="id-preview" && issues.Length==0 && !String.IsNullOrEmpty(approval);
                area.Text=String.Join(Environment.NewLine,issues.Select(x=>"×  "+x).Concat(plan));
                area.ScrollToHome();
                Label("Status").Text=D("Профиль ","Profile ")+current.idProfile+"   ·   "+
                    (cmd=="id-apply"?D("Применено правок · ","Changes applied · ")+plan.Length+D("   ·   Отменить можно одним шагом в истории.","   ·   Undo in one step from History."):
                    issues.Length>0?D("Замена заблокирована. Проверьте ссылки · ","Blocked. Check references · ")+issues.Length:
                    D("План готов. Проверьте замены · ","Ready to review · ")+plan.Length);
            }
        }
    }
}

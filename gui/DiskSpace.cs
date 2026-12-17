using System;
using System.Collections.Generic;
using System.Linq;
using System.Windows;
using System.Windows.Controls;
using System.Windows.Automation;
using System.Threading.Tasks;

namespace Svs.ModManager {
    internal sealed class DiskSpace {
        public sealed class Drive {
            public string volume {get;set;}
            public string[] roles {get;set;}
            public long available {get;set;}
            public long required {get;set;}
            public long missing {get;set;}
            public long library {get;set;}
            public long installation {get;set;}
            public long rollback {get;set;}
            public long temporary {get;set;}
            public long metadata {get;set;}
            public long reused {get;set;}
        }

        public bool ok {get;set;}
        public Drive[] drives {get;set;}
        public string Shortage {
            get{return String.Join("  ·  ",drives.Where(d=>d.missing>0).Select(d=>d.volume+
                T("  Не хватает ","  Short by ")+ModDisplay.Size(d.missing)));}
        }
        static string T(string ru,string en){return EditorText.English?en:ru;}

        public string Describe(bool exact=false){
            var lines=new List<string>();
            Func<long,string> size=n=>exact?n.ToString("N0")+T(" Б"," B"):ModDisplay.Size(n);
            foreach(var d in drives.OrderByDescending(x=>x.missing).ThenByDescending(x=>x.required)){
                var roles=new List<string>();
                if(d.roles.Contains("library"))roles.Add(T("библиотека","library"));
                if(d.roles.Contains("stand"))roles.Add(T("стенд","test client"));
                if(d.roles.Contains("history"))roles.Add(T("история","history"));
                lines.Add(d.volume+"  ·  "+String.Join(", ",roles)+"  ·  "+
                    T("расчётный пик ","estimated peak ")+size(d.required)+T("  ·  свободно ","  ·  free ")+size(d.available));
                if(d.missing>0)lines.Add(T("Не хватает ","Short by ")+size(d.missing));
                var details=new List<string>();
                if(d.library>0)details.Add(T("Новые данные ","New data ")+size(d.library));
                if(d.installation>0)details.Add(T("Установка ","Install ")+size(d.installation));
                if(d.rollback>0)details.Add(T("Для отката ","Rollback ")+size(d.rollback));
                if(d.temporary>0)details.Add(T("Временные файлы ","Temporary files ")+size(d.temporary));
                if(d.metadata>0)details.Add(T("Служебные данные и запас ","Metadata and reserve ")+size(d.metadata));
                if(d.reused>0)details.Add(T("Уже есть ","Reused ")+size(d.reused));
                if(details.Count!=0)lines.Add(String.Join("  ·  ",details));
            }
            return String.Join(Environment.NewLine,lines);
        }
    }

    internal sealed partial class ModLibrary {
        bool standShort;
        void ResetStandSpace(){
            standShort=false;
            UI<TextBlock>("LibraryStandInfo").Visibility=Visibility.Visible;
            var box=UI<TextBlock>("LibraryStandSpace");
            box.Text="";box.ToolTip=null;box.Visibility=Visibility.Collapsed;
            AutomationProperties.SetItemStatus(box,"");
        }

        async Task PreviewSpace(string profile,string approval){
            ResetStandSpace();
            var value=await Read("apply-preview",profile,new[]{"--expect",approval,"--stand",stand});
            var box=UI<TextBlock>("LibraryStandSpace");
            standShort=!value.space.ok;
            if(standShort)UI<TextBlock>("LibraryStandInfo").Visibility=Visibility.Collapsed;
            box.Text=value.space.Describe();
            box.ToolTip=value.space.Describe(true);
            box.Visibility=Visibility.Visible;
            AutomationProperties.SetItemStatus(box,value.space.ok?"ready":"short");
            var panel=UI<Border>("LibraryStandPanel");
            panel.UpdateLayout();
            panel.BringIntoView();
            if(standShort)throw new System.IO.IOException(value.space.Shortage);
        }
    }
}

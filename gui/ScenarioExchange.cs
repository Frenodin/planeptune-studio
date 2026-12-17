using System;
using System.IO;
using System.Collections.Generic;
using System.Linq;
using System.Web.Script.Serialization;
using System.Windows;
using Microsoft.Win32;
using Planeptune.Rules;

namespace Svs.ModManager {
    internal sealed partial class RuleGraph {
        const string ScenarioVersion="svslogic-v1";
        void Exchange(bool save){
            FileDialog picker=save?(FileDialog)new SaveFileDialog{FileName="Encounter.svslogic.json"}:new OpenFileDialog();
            picker.Filter="Planeptune Studio (*.svslogic.json)|*.svslogic.json";
            picker.DefaultExt=".svslogic.json";
            if(picker.ShowDialog(this)!=true)return;
            try{
                if(save){if(!Check())return;SaveScenario(picker.FileName);}
                else{
                    if(rows.Count>0 && MessageBox.Show(this,T("Заменить текущую схему?","Replace current graph?"),Title,
                        MessageBoxButton.YesNo,MessageBoxImage.Question)!=MessageBoxResult.Yes)return;
                    OpenScenario(picker.FileName);
                }
                status.Text=Path.GetFileName(picker.FileName)+"  ·  "+rows.Count;
            }catch(Exception e){
                status.Text=T("Ошибка сценария. ","Scenario error. ")+e.Message;
            }
        }
        void SaveScenario(string path){
            if(!path.EndsWith(".svslogic.json",StringComparison.OrdinalIgnoreCase))throw new FormatException("*.svslogic.json");
            var data=new JavaScriptSerializer().Serialize(new{format=ScenarioVersion,rules=rows});
            string tmp=path+"."+Guid.NewGuid().ToString("N")+".tmp";
            try{
                File.WriteAllText(tmp,data);
                if(File.Exists(path))File.Replace(tmp,path,null);else File.Move(tmp,path);
            }finally{if(File.Exists(tmp))File.Delete(tmp);}
        }
        void OpenScenario(string path){
            if(new FileInfo(path).Length>65536)throw new FormatException("64 KiB");
            var serializer=new JavaScriptSerializer{MaxJsonLength=65536,RecursionLimit=8};
            var doc=serializer.DeserializeObject(File.ReadAllText(path)) as Dictionary<string,object>;
            if(doc==null || doc.Count!=2 || !doc.ContainsKey("format") || doc["format"] as string!=ScenarioVersion ||
               !doc.ContainsKey("rules") || !(doc["rules"] is object[]))throw new FormatException(ScenarioVersion);
            var raw=(object[])doc["rules"];
            if(raw.Length>12)throw new FormatException("12");
            var data=new List<BattleRule>();
            foreach(var value in raw){
                var item=value as Dictionary<string,object>;
                if(item==null || item.Count!=7 || "after signal hp action amount seconds limit".Split(' ').Any(k=>!item.ContainsKey(k)||!(item[k] is int)))
                    throw new FormatException("#"+(data.Count+1));
                var rule=serializer.ConvertToType<BattleRule>(item);
                if(!rule.Valid(data.Count))throw new FormatException("#"+(data.Count+1));
                data.Add(rule);
            }
            rows.Clear();rows.AddRange(data);nodes.Clear();Arrange();
            if(rows.Count==0)Draw();
        }
    }
}

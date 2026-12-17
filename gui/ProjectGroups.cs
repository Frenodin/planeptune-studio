using System;
using System.Collections.Generic;
using System.Globalization;
using System.Linq;
using System.Windows.Automation;
using System.Windows.Controls;

namespace Svs.ModManager {
    internal sealed partial class GameEditor {
        private sealed partial class ProjectHub {
            public class SavedGroup {
                public string @ref,title,template,name;
                public override string ToString(){return title;}
            }
            public class Pattern {
                public string id,title;
                public double x,y,z,angle,scale;
                public override string ToString(){return title;}
            }
            readonly string[] groupFields={"X","Y","Z","Angle","Scale"};
            string groupTicket,groupAction;
            SavedGroup SelectedGroup {get{return E<ComboBox>("GroupList").SelectedItem as SavedGroup;}}
            Pattern SelectedPattern {get{return E<ComboBox>("PatternList").SelectedItem as Pattern;}}
            string GroupKey(){return SelectedGroup==null?null:SelectedGroup.@ref;}
            string PatternKey(){return SelectedPattern==null?null:SelectedPattern.id;}
            void SetupGroups(){
                E<TabItem>("MapGroups").Header=D("Группы карт","Map groups");
                Label("GroupIntro").Text=D("Сохраните группы в 3D. Здесь создайте шаблон для одной группы и свяжите с ним остальные.",
                    "Save groups in 3D and load them here. Name a template for the first group. Select another group and link it to the template.");
                Label("GroupLabel").Text=D("Карта и группа","Map and group");
                Label("PatternLabel").Text=D("Общий шаблон","Shared template");
                Label("PatternHint").Text=D("Смещение от исходного положения. Местные правки сохраняются до разрыва связи.",
                    "Relative to the initial pose. Local edits persist until you unlink the group.");
                Btn("GroupLoad").Content=D("Загрузить группы","Load groups");
                Btn("GroupLoad").Click+=async delegate{await Execute("groups-list");};
                Btn("GroupCreate").Content=D("Создать шаблон…","New template…");
                Btn("GroupBind").Content=D("Связать…","Link…");
                Btn("GroupUnlink").Content=D("Разорвать связь…","Unlink…");
                Btn("GroupUpdate").Content=D("Показать изменения","Preview changes");
                Btn("GroupApply").Content=D("Применить","Apply");
                Btn("GroupApply").Click+=async delegate{await Execute("groups-apply");};
                foreach(string op in new[]{"Create","Bind","Unlink","Update"}){
                    var action=op.ToLowerInvariant();
                    Btn("Group"+op).Click+=async delegate{groupAction=action;await Execute("groups-preview");};
                }
                var labels=new[]{"X","Y","Z",D("Поворот Y, °","Yaw, °"),D("Масштаб, ×","Scale, ×")};
                for(int i=0;i<groupFields.Length;i++){
                    var name="Pattern"+groupFields[i];
                    Label(name+"Label").Text=labels[i];
                    var field=E<TextBox>(name);
                    AutomationProperties.SetName(field,labels[i]);
                    field.TextChanged+=delegate{ClearGroupPreview();};
                }
                var title=E<TextBox>("GroupName");
                AutomationProperties.SetName(title,D("Имя нового шаблона","New template name"));
                title.TextChanged+=delegate{ClearGroupPreview();};
                E<ComboBox>("GroupList").SelectionChanged+=delegate{
                    if(SelectedGroup!=null){
                        title.Text=SelectedGroup.name;
                        if(SelectedGroup.template!=null)
                            E<ComboBox>("PatternList").SelectedItem=E<ComboBox>("PatternList").Items.Cast<Pattern>().FirstOrDefault(p=>p.id==SelectedGroup.template);
                    }
                    ClearGroupPreview();
                };
                E<ComboBox>("PatternList").SelectionChanged+=delegate{
                    var p=SelectedPattern;
                    var values=p==null?new[]{0,0,0,0,1.0}:new[]{p.x,p.y,p.z,p.angle,p.scale};
                    for(int i=0;i<groupFields.Length;i++)E<TextBox>("Pattern"+groupFields[i]).Text=values[i].ToString("R",CultureInfo.InvariantCulture);
                    ClearGroupPreview();
                };
                ClearGroupPreview();
            }
            Dictionary<string,double> GroupValues(string cmd){
                if(groupAction!="update" || (cmd!="groups-preview" && cmd!="groups-apply"))return null;
                var values=new Dictionary<string,double>();
                foreach(string k in groupFields){
                    double value;
                    if(!Double.TryParse(E<TextBox>("Pattern"+k).Text.Replace(',','.'),NumberStyles.Float,CultureInfo.InvariantCulture,out value) ||
                        Double.IsInfinity(value) || Double.IsNaN(value))throw new FormatException(D("Проверьте поле · ","Check field · ")+Label("Pattern"+k+"Label").Text);
                    values.Add(k.ToLowerInvariant(),value);
                }
                return values;
            }
            void ClearGroupPreview(){
                groupTicket=null;
                E<TextBox>("GroupPlan").Clear();
                bool free=SelectedGroup!=null && SelectedGroup.template==null;
                Btn("GroupCreate").IsEnabled=free && !String.IsNullOrWhiteSpace(E<TextBox>("GroupName").Text);
                Btn("GroupUnlink").IsEnabled=SelectedGroup!=null && !free;
                Btn("GroupBind").IsEnabled=free && SelectedPattern!=null;
                Btn("GroupUpdate").IsEnabled=SelectedPattern!=null;
                Btn("GroupApply").IsEnabled=false;
                E<TextBox>("GroupName").IsEnabled=free;
                foreach(string k in groupFields)E<TextBox>("Pattern"+k).IsEnabled=SelectedPattern!=null;
                Label("GroupSummary").Text=SelectedPattern==null?D("Выберите группу для нового шаблона.","Select a group to create a template."):
                    D("Связано групп · ","Linked groups · ")+E<ComboBox>("GroupList").Items.Cast<SavedGroup>().Count(g=>g.template==PatternKey());
            }
            void RefreshGroups(string cmd){
                Btn("GroupLoad").IsEnabled=!String.IsNullOrEmpty(current.key);
                if(cmd!="groups-preview"){
                    string selected=GroupKey(),pattern=PatternKey();
                    var groups=E<ComboBox>("GroupList");
                    var patterns=E<ComboBox>("PatternList");
                    patterns.ItemsSource=current.patterns;
                    patterns.SelectedItem=patterns.Items.Cast<Pattern>().FirstOrDefault(g=>g.id==pattern)??patterns.Items.Cast<Pattern>().FirstOrDefault();
                    groups.ItemsSource=current.mapGroups;
                    groups.SelectedItem=groups.Items.Cast<SavedGroup>().FirstOrDefault(g=>g.@ref==selected)??groups.Items.Cast<SavedGroup>().FirstOrDefault();
                }
                ClearGroupPreview();
                if(!cmd.StartsWith("groups-"))return;
                if(current.mapGroups.Length==0)Label("GroupSummary").Text=D("В проекте пока нет групп. Создайте группу в 3D.","No saved groups. Create a group in 3D first.");
                groupTicket=current.groupTicket;
                Btn("GroupApply").IsEnabled=!String.IsNullOrEmpty(groupTicket);
                var plan=E<TextBox>("GroupPlan");
                plan.Text=String.Join(Environment.NewLine,current.groupPlan??new string[0]);
                plan.ScrollToHome();
                if(groupTicket!=null)Label("GroupSummary").Text=D("Предпросмотр. Проверьте изменения и нажмите «Применить».","Preview. Review changes and click Apply.");
                if(cmd=="groups-apply")Label("Status").Text=current.groupPlan[0]+D("   ·   Отмена через историю проекта.","   ·   Undo in project history.");
            }
        }
    }
}

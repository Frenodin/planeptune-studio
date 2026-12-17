using System;
using System.Linq;
using System.Threading;
using System.Threading.Tasks;
using System.Web.Script.Serialization;
using System.Windows;
using System.Windows.Automation;
using System.Windows.Controls;
using Row = Svs.ModManager.DetailScene.Row;

namespace Svs.ModManager
{
    internal sealed partial class ScenePlacement
    {
        public sealed class ComponentReport {
            public string asset {get;set;}
            public string bundle {get;set;}
            public string member {get;set;}
            public string path {get;set;}
            public string name {get;set;}
            public ComponentInfo[] parts {get;set;}
        }
        public sealed class ComponentInfo {
            public string kind {get;set;}
            public string path {get;set;}
            public string fields {get;set;}
            public string title {get;set;}
            public bool limited {get;set;}
            public ComponentLink[] links {get;set;}
        }
        public sealed class ComponentLink {
            public string field {get;set;}
            public string file {get;set;}
            public string path {get;set;}
            public string label {get;set;}
            public int owner {get;set;}
            public int fileId {get;set;}
        }
        private Row componentRow;
        private CancellationTokenSource componentRead;
        private Expander ComponentPanel {get{return Element<Expander>("DetailComponents");}}
        private ComboBox Components {get{return Element<ComboBox>("DetailComponentChoice");}}
        private StackPanel ComponentLinks {get{return Element<StackPanel>("DetailComponentLinks");}}
        private void InitComponents() {
            ComponentPanel.Header=D("Компоненты Unity","Unity components");
            ComponentPanel.Expanded+=delegate {LoadComponents();};
            ComponentPanel.Collapsed+=delegate {CancelComponentRead();};
            Components.SelectionChanged+=delegate {ShowComponent();};
            Btn("ComponentEdit").Click+=delegate {
                var item=Components.SelectedItem as ComponentInfo;
                if(item==null || componentRow!=detailPick || draftError!=null)return;
                ComponentPanel.IsExpanded=false;
                if(item.kind=="MeshCollider") {
                    Element<StackPanel>("DetailMeshCollision").BringIntoView();
                } else {
                    if(CanTransform() && toolMode==0)SetTool(1);
                    OpenEdit();
                    EditBox.BringIntoView();
                    Input("X").Focus();
                }
            };
        }
        private void CancelComponentRead() {
            var task=componentRead;
            componentRead=null;
            if(task!=null)task.Cancel();
        }
        private void ResetComponents() {
            CancelComponentRead();
            componentRow=null;
            Components.ItemsSource=null;
            ComponentLinks.Children.Clear();
            Input("ComponentFields").Clear();
            Input("ComponentSource").Clear();
            Txt("ComponentMode").Text=Txt("ComponentStatus").Text="";
            Btn("ComponentEdit").Visibility=Visibility.Collapsed;
        }
        private void InspectComponents(Row row) {
            if(row==componentRow)return;
            ResetComponents();
            componentRow=row;
            ComponentPanel.Visibility=objectContext.ReadComponents==null?Visibility.Collapsed:Visibility.Visible;
            if(ComponentPanel.IsExpanded)LoadComponents();
        }
        private async void LoadComponents() {
            var row=componentRow;
            if(row==null || detail==null || componentRead!=null || Components.ItemsSource!=null)return;
            var target=TargetOf(row);
            var map=PickedMap;
            var record=SourceRecord(target.Entry);
            string prefab=record!=null && record.prefab!=null?record.prefab.asset:null;
            if(String.IsNullOrEmpty(prefab) && target.Locator!=null && target.Locator.models!=null)
                prefab=target.Locator.models.FirstOrDefault();
            if(target.Entry!=null && String.IsNullOrEmpty(prefab)){
                Txt("ComponentStatus").Text=D("У записи нет отдельного GameObject. Исходные данные приведены ниже.",
                    "No separate GameObject. See the original record below.");
                return;
            }
            var json=new JavaScriptSerializer {MaxJsonLength=16*1024*1024};
            var request=json.Serialize(new {id=target.NativeId,prefab=prefab});
            var pending=CancellationTokenSource.CreateLinkedTokenSource(stop.Token);
            var token=pending.Token;
            componentRead=pending;
            Txt("ComponentStatus").Text=D("Чтение компонентов…","Reading components…");
            try {
                await Task.Delay(180,token);
                var result=await Task.Run(()=>json.Deserialize<ComponentReport>(
                    objectContext.ReadComponents(map,request,token)),token);
                if(pending!=componentRead || token.IsCancellationRequested || row!=detailPick)return;
                Txt("ComponentStatus").Text=(target.Entry!=null?D("Корень префаба","Prefab root"):
                    target.Instance!=null?D("Исходный объект","Template"):"GameObject")+" · "+result.name+" #"+result.path;
                Input("ComponentSource").Text=String.Join("\n",result.asset,result.bundle,result.member);
                Components.ItemsSource=result.parts;
                Components.SelectedItem=result.parts.FirstOrDefault(c=>row.Layer=="script" && c.path==row.Id)
                    ??result.parts.FirstOrDefault();
            } catch(OperationCanceledException) {
            } catch(Exception ex) {
                if(componentRead==pending)Txt("ComponentStatus").Text=D("Ошибка чтения. ","Read failed. ")+ex.Message;
            } finally {
                if(componentRead==pending)componentRead=null;
                pending.Dispose();
            }
        }
        private void ShowComponent() {
            var item=Components.SelectedItem as ComponentInfo;
            if(item==null || componentRow==null)return;
            var row=TargetOf(componentRow);
            bool transform=item.kind=="Transform" && row.Entry==null;
            bool collider=item.kind=="MeshCollider" && MeshBarrier(componentRow);
            var edit=Btn("ComponentEdit");
            edit.Visibility=transform || collider?Visibility.Visible:Visibility.Collapsed;
            edit.IsEnabled=draftError==null && draftMap!=null;
            edit.Content=collider?D("Настроить проход","Edit passage"):D("Положение, поворот, масштаб","Position, rotation, scale");
            Txt("ComponentMode").Text=D("Исходные поля · только чтение","Source fields · read only")+
                (item.limited?D(" · показана часть данных"," · partial preview"):"");
            Input("ComponentFields").Text=item.fields;
            Input("ComponentFields").ScrollToHome();
            ComponentLinks.Children.Clear();
            var owners=item.links.Where(l=>l.owner!=0 && l.owner!=row.NativeId).Select(l=>l.owner).Distinct();
            var targets=owners.ToHashSet();
            var rows=targets.Count==0?null:detail.Rows.Where(r=>r.Entry==null && r.Owner==null &&
                r.Instance==null && !r.Hidden && targets.Contains(r.NativeId)).ToDictionary(r=>r.NativeId);
            foreach(var link in item.links) {
                var label=new TextBlock {TextWrapping=TextWrapping.Wrap,FontSize=12,
                    Text=link.field+" · "+link.label+" #"+link.path+(link.fileId==0?"":" · FileID "+link.fileId)};
                Row selected;
                if(rows!=null && rows.TryGetValue(link.owner,out selected)) {
                    var button=new Button {Content=label,Padding=new Thickness(4,2,4,2),Margin=new Thickness(0,1,0,2),
                        HorizontalContentAlignment=HorizontalAlignment.Left,ToolTip=link.file};
                    AutomationProperties.SetAutomationId(button,"ComponentReference"+link.owner);
                    button.Click+=delegate {SelectDetail(selected);FocusDetail();};
                    ComponentLinks.Children.Add(button);
                } else {
                    label.ToolTip=link.file;
                    label.Margin=new Thickness(1,2,1,2);
                    ComponentLinks.Children.Add(label);
                }
            }
        }
    }
}

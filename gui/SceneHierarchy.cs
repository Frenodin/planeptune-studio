using System;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using System.Windows;
using System.Windows.Automation;
using System.Windows.Controls;
using Row = Svs.ModManager.DetailScene.Row;

namespace Svs.ModManager
{
    internal sealed partial class ScenePlacement
    {
        private Dictionary<int,Row> sceneNodes;
        private ILookup<int,Row> nodeChildren;
        private bool buildingTree;
        private Expander HierarchyPanel {get{return Element<Expander>("DetailHierarchy");}}
        private TreeView NodeTree {get{return Element<TreeView>("DetailNodeTree");}}
        private void InitHierarchy(){
            HierarchyPanel.Header=D("Дерево объектов","Scene hierarchy");
            HierarchyPanel.Expanded+=delegate {ShowHierarchy(detailPick);};
            HierarchyPanel.Collapsed+=delegate {NodeTree.Items.Clear();nodeChildren=null;};
            Txt("ParentHint").Text=D("Выберите родителя в дереве или введите ID. Мировое положение сохранится.",
                "Choose a parent in the tree or enter its ID. World position is preserved.");
            AutomationProperties.SetName(Input("ParentId"),D("ID родителя","Parent ID"));
            Btn("Reparent").Content=D("Назначить","Set parent");
            Btn("ResetParent").Content=D("Вернуть родителя","Reset parent");
            Btn("GoNode").Content=D("Перейти","Go to");
            Btn("Reparent").Click+=delegate {ChangeParent(false);};
            Btn("ResetParent").Click+=delegate {ChangeParent(true);};
            Btn("GoNode").Click+=delegate {
                Row node=ParentInput();
                if(node!=null){SelectDetail(node);FocusDetail();}
            };
            NodeTree.SelectedItemChanged+=delegate {
                var node=NodeTree.SelectedItem as TreeViewItem;
                if(!buildingTree && node!=null)Input("ParentId").Text=((Row)node.Tag).Id;
            };
        }
        private void ClearHierarchy(){
            NodeTree.Items.Clear();
            nodeChildren=null;sceneNodes=null;
        }
        private void IndexNodes(){
            if(sceneNodes==null)sceneNodes=detail.Rows.Where(r=>r.Entry==null && r.Owner==null &&
                r.Instance==null && r.NativeId>0).ToDictionary(r=>r.NativeId);
        }
        private static int SceneParent(Row node,MapDraft map){
            int id;
            return map!=null && map.hierarchy.Count!=0 && node.Instance==null &&
                map.hierarchy.TryGetValue("object/"+node.NativeId,out id)?id:node.Parent;
        }
        private static string InvalidParent {get{return D("Проверьте ID. Требуется существующий узел сцены без группы LOD.",
            "Check the ID. Select an existing scene node outside an LOD group.");}}
        private void ValidateHierarchy(MapDraft map){
            if(map.hierarchy==null)throw new InvalidDataException(InvalidParent);
            if(map.hierarchy.Count==0)return;
            IndexNodes();
            var visited=new HashSet<int>();
            foreach(var pair in map.hierarchy){
                Row child,parent;
                int id;
                if(!pair.Key.StartsWith("object/",StringComparison.Ordinal) || !Int32.TryParse(pair.Key.Substring(7),out id) ||
                    pair.Key!="object/"+id || !sceneNodes.TryGetValue(id,out child) || child.Parent==0 || child.Group!=0 ||
                    !sceneNodes.TryGetValue(pair.Value,out parent) || parent.Group!=0 || map.removed.ContainsKey(pair.Key) ||
                    map.removed.ContainsKey(EditKey(parent)))throw new InvalidDataException(InvalidParent);
                var path=new HashSet<int>();
                while(id!=0 && !visited.Contains(id)){
                    if(!path.Add(id))throw new InvalidDataException(D("Цикл в дереве. Объект не может быть родителем себя или своего предка.",
                        "Hierarchy cycle. An object cannot parent itself or its ancestor."));
                    Row current;
                    if(!sceneNodes.TryGetValue(id,out current))throw new InvalidDataException(InvalidParent);
                    id=SceneParent(current,map);
                }
                visited.UnionWith(path);
            }
        }
        private TreeViewItem NodeItem(Row node){
            var item=new TreeViewItem {Header=node.Title+"  #"+node.NativeId,Tag=node};
            if(nodeChildren.Contains(node.NativeId)){
                item.Items.Add("…");
                item.Expanded+=delegate(object sender,RoutedEventArgs e){
                    if(e.OriginalSource!=item || item.Items.Count!=1 || !(item.Items[0] is string))return;
                    item.Items.Clear();
                    foreach(var child in nodeChildren[node.NativeId])item.Items.Add(NodeItem(child));
                };
            }
            return item;
        }
        private void ShowHierarchy(Row selected){
            var row=selected==null?null:TargetOf(selected);
            bool native=row!=null && row.Entry==null && row.Instance==null && row.NativeId>0 && draftMap!=null;
            HierarchyPanel.Visibility=native?Visibility.Visible:Visibility.Collapsed;
            if(!HierarchyPanel.IsExpanded)return;
            NodeTree.Items.Clear();nodeChildren=null;
            if(!native)return;
            IndexNodes();
            int parentId=SceneParent(row,draftMap);
            Row parent;
            Txt("ParentName").Text=sceneNodes.TryGetValue(parentId,out parent)?
                D("Родитель","Parent")+" · "+parent.Title+" #"+parentId:D("Корень сцены","Scene root");
            Txt("ParentError").Text="";
            Input("ParentId").Text=parentId==0?"":parentId.ToString();
            Btn("Reparent").IsEnabled=draftError==null && row.Group==0 && row.Parent!=0;
            Btn("ResetParent").IsEnabled=draftError==null && row.Parent!=parentId;
            if(!Btn("Reparent").IsEnabled)Txt("ParentError").Text=draftError??D("Корень и узлы LOD доступны для просмотра.",
                "Roots and LOD nodes are read-only here.");
            nodeChildren=sceneNodes.Values.Where(n=>!n.Hidden).ToLookup(n=>SceneParent(n,draftMap));
            var chain=new Stack<Row>();
            var seen=new HashSet<int>();
            while(row!=null && seen.Add(row.NativeId)){
                chain.Push(row);
                sceneNodes.TryGetValue(SceneParent(row,draftMap),out row);
            }
            buildingTree=true;
            try {
                foreach(var root in nodeChildren[0])NodeTree.Items.Add(NodeItem(root));
                ItemCollection items=NodeTree.Items;
                while(chain.Count!=0){
                    var next=chain.Pop();
                    var match=items.OfType<TreeViewItem>().FirstOrDefault(t=>t.Tag==next);
                    if(match==null)break;
                    if(chain.Count==0){
                        match.IsSelected=true;
                        match.BringIntoView();
                    }else {
                        match.IsExpanded=true;
                        items=match.Items;
                    }
                }
            }finally{buildingTree=false;}
        }
        private Row ParentInput(){
            int id;
            Row node;
            if(Int32.TryParse(Input("ParentId").Text.Trim().TrimStart('#'),out id) && sceneNodes!=null &&
                sceneNodes.TryGetValue(id,out node) && !node.Hidden)return node;
            Txt("ParentError").Text=InvalidParent;
            return null;
        }
        private void ChangeParent(bool reset){
            if(detailPick==null || draftError!=null)return;
            var node=TargetOf(detailPick);
            var parent=reset?null:ParentInput();
            if(!reset && parent==null)return;
            var id=reset?node.Parent:parent.NativeId;
            if(id==SceneParent(node,draftMap)){Txt("ParentError").Text="";return;}
            var next=NextDraft();
            if(id==node.Parent)next.hierarchy.Remove(EditKey(node));
            else next.hierarchy[EditKey(node)]=id;
            try {CommitDraft(next,true,false);}
            catch(Exception ex){Txt("ParentError").Text=ex.Message;}
        }
    }
}

using System;
using System.Collections.Generic;
using System.Linq;
using System.Windows;
using System.Windows.Controls;
using System.Windows.Automation;

namespace Svs.ModManager {
    internal sealed partial class ModelPreview {
        private sealed class PropertyLayer {
            public bool enabled {get;set;}
            public string field {get;set;}
            public MaterialEdit edit {get;set;}
        }
        private sealed class MaterialVariant {
            public string name {get;set;}
            public List<PropertyLayer> layers {get;set;}
            public MaterialVariant Copy(string title) {
                return new MaterialVariant{name=title,layers=layers.Select(l=>new PropertyLayer{
                    enabled=l.enabled,field=l.field,edit=l.edit}).ToList()};
            }
        }
        private sealed class MaterialStack {
            public int active {get;set;}
            public List<MaterialVariant> items {get;set;}
            public MaterialStack Copy() {
                return new MaterialStack{active=active,items=items.Select(v=>v.Copy(v.name)).ToList()};
            }
        }
        private static string LayerText(string ru,string en){return EditorText.English?en:ru;}
        private bool updatingStack;
        private void InitMaterialLayers() {
            UI<Expander>("MaterialVariants").Header=LayerText("Варианты и слои","Variants and layers");
            UI<TextBlock>("LayerHelp").Text=LayerText(
                "Нажмите «+ Слой» или создайте вариант. Последний включённый слой задаёт значение свойства. Сохраните вариант перед экспортом.",
                "Add a layer or a variant. The last enabled layer sets the property value. Save the variant before export.");
            UI<TextBox>("VariantName").ToolTip=LayerText("Название копии (необязательно)","Optional copy name");
            UI<Button>("VariantCopy").Content=LayerText("+ Вариант","+ Variant");
            UI<Button>("VariantRemove").Content=LayerText("Удалить вариант","Delete variant");
            UI<Button>("MaterialNewLayer").Content=LayerText("+ Слой","+ Layer");
            UI<Button>("MaterialNewLayer").ToolTip=LayerText("Начать новый слой с выбранного свойства","Start another layer with the current property");
            UI<ComboBox>("MaterialVariant").SelectionChanged+=delegate {
                var m=SelectedMaterial;
                int index=UI<ComboBox>("MaterialVariant").SelectedIndex;
                if(updatingStack || m==null || m.working==null || index<0 || index==m.working.active)return;
                m.working.active=index;ApplyLayers(m);
            };
            UI<Button>("VariantCopy").Click+=delegate {
                var m=SelectedMaterial;if(m==null)return;
                var stack=m.working??FirstVariant(m);
                var input=UI<TextBox>("VariantName");
                string name=input.Text.Trim();
                Func<string,bool> used=n=>stack.items.Any(v=>String.Equals(v.name,n,StringComparison.OrdinalIgnoreCase));
                if(name.Length==0) {
                    int i=stack.items.Count;
                    do{name=LayerText("Вариант ","Variant ")+(++i);}while(used(name));
                }
                if(used(name)){MaterialMessage(LayerText("Такое имя уже занято","This name is in use"));return;}
                input.Clear();
                m.working=stack;stack.items.Add(stack.items[stack.active].Copy(name));
                stack.active=stack.items.Count-1;ApplyLayers(m);
            };
            UI<Button>("VariantRemove").Click+=delegate {
                var m=SelectedMaterial;if(m==null || m.working==null || m.working.items.Count<2)return;
                var stack=m.working;stack.items.RemoveAt(stack.active);stack.active=Math.Max(0,stack.active-1);
                ApplyLayers(m);
            };
            UI<Button>("MaterialNewLayer").Click+=delegate {
                var m=SelectedMaterial;var f=SelectedField;
                if(m==null || f==null || invalidValue)return;
                MaterialEdit value;m.draft.TryGetValue(f.key,out value);
                m.working=m.working??FirstVariant(m);
                var last=new PropertyLayer{enabled=true,field=f.key,edit=value};
                m.working.items[m.working.active].layers.Add(last);
                ApplyLayers(m);m.typing=last;
            };
        }
        private static MaterialStack FirstVariant(ModelMaterial m) {
            var v=new MaterialVariant{name=LayerText("Вариант 1","Variant 1"),layers=m.draft.Select(p=>
                new PropertyLayer{enabled=true,field=p.Key,edit=p.Value}).ToList()};
            return new MaterialStack{items=new List<MaterialVariant>{v}};
        }
        private void ShowLayers(ModelMaterial m) {
            var picker=UI<ComboBox>("MaterialVariant");
            var list=UI<StackPanel>("MaterialLayers");
            updatingStack=true;
            try {
                var stack=m.working;
                picker.ItemsSource=stack==null?new[]{LayerText("Основной","Default")}:stack.items.Select(v=>v.name).ToArray();
                picker.SelectedIndex=stack==null?0:stack.active;
                UI<Button>("VariantRemove").IsEnabled=stack!=null && stack.items.Count>1;
                list.Children.Clear();
                if(stack==null)return;
                int index=0;
                foreach(var layer in stack.items[stack.active].layers) {
                    var current=layer;
                    var row=new DockPanel{Margin=new Thickness(0,2,0,2)};
                    var remove=new Button{Content="×",Padding=new Thickness(5,0,5,0),
                        ToolTip=LayerText("Удалить слой","Remove layer")};
                    DockPanel.SetDock(remove,Dock.Right);row.Children.Add(remove);
                    remove.Click+=delegate {stack.items[stack.active].layers.Remove(current);ApplyLayers(m);};
                    var edit=layer.edit;
                    string value=edit==null?LayerText("Из игры","Original"):edit.png!=null?edit.name:
                        String.Join(" ",edit.values.Select(NumberText));
                    string label=(++index)+" · "+layer.field+" · "+value;
                    var check=new CheckBox{IsChecked=layer.enabled,ToolTip=label,VerticalAlignment=VerticalAlignment.Center,
                        Content=new TextBlock{Text=label,TextTrimming=TextTrimming.CharacterEllipsis}};
                    AutomationProperties.SetAutomationId(check,"MaterialLayer"+index);
                    check.Click+=delegate {current.enabled=check.IsChecked==true;ApplyLayers(m);};
                    row.Children.Add(check);list.Children.Add(row);
                }
            }finally{updatingStack=false;}
        }
        private void ApplyLayers(ModelMaterial m) {
            m.stackChanged=true;m.typing=null;
            m.draft.Clear();
            foreach(var layer in m.working.items[m.working.active].layers.Where(l=>l.enabled)) {
                if(layer.edit==null)m.draft.Remove(layer.field);
                else m.draft[layer.field]=layer.edit;
            }
            ShowLayers(m);RenderMaterial(m);SelectMaterialField();
        }
        private void EditProperty(ModelMaterial m,string key,MaterialEdit edit) {
            if(m.working!=null) {
                if(m.typing==null || m.typing.field!=key) {
                    m.typing=new PropertyLayer{enabled=true,field=key};
                    m.working.items[m.working.active].layers.Add(m.typing);
                }
                m.typing.edit=edit;m.stackChanged=true;
                ShowLayers(m);
            }
            if(edit==null)m.draft.Remove(key);else m.draft[key]=edit;
        }
    }
}

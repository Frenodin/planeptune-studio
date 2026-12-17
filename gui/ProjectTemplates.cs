#pragma warning disable 0649
using System;
using System.Collections.Generic;
using System.Linq;
using System.Windows;
using System.Windows.Controls;

namespace Svs.ModManager {
    internal sealed partial class GameEditor {
        private sealed partial class ProjectHub {
            public class TemplateOption {
                public string key,kind,title,name;
                public int count,map;
                public override string ToString(){
                    if(key.Contains("/"))return title+"  #"+key.Split('/')[1];
                    return key.Length==64?"★  "+title:title;
                }
            }
            public class TemplateResult {
                public string kind,path;
                public int id,map,locator,scene;
                public int[] members;
                public Dictionary<string,double> position;
                public string Summary(){
                    var text="#"+id+"   ·   "+path;
                    if(kind=="quest")return text+"   ·   "+(EditorText.English?"Scene":"Сцена")+" #"+scene;
                    if(kind!="encounter")return text;
                    return text+"\n"+(EditorText.English?"Map":"Карта")+" #"+map+"   ·   "+
                        (EditorText.English?"Locator":"Локатор")+" #"+locator+"   ·   "+
                        String.Join("  ",new[]{"x","y","z"}.Select(k=>k.ToUpperInvariant()+" "+position[k].ToString("0.##")))+
                        "\n"+(EditorText.English?"Enemies":"Противники")+"   #"+String.Join(", #",members);
                }
            }
            void SetupTemplates(){
                var tab=E<TabItem>("Templates");
                tab.Header=D("Шаблоны","Templates");
                Label("UseHeading").Text=D("Создать по шаблону","Create from template");
                Label("SaveHeading").Text=D("Сохранить свой шаблон","Save a template");
                Label("TemplateLabel").Text=D("Название шаблона","Template name");
                Btn("SaveTemplate").Content=D("Сохранить шаблон","Save template");
                Btn("UseTemplate").Content=D("Создать копию","Create copy");
                Btn("RefreshTemplates").Content=D("Обновить","Refresh");
                Label("TemplateIntro").Text=D("Создайте или откройте проект мода вверху окна.","Create or open a mod project above.");
                E<ComboBox>("Library").SelectionChanged+=delegate{DescribeTemplate();};
                E<ComboBox>("TemplateSources").SelectionChanged+=delegate{SuggestName();};
                Btn("UseTemplate").Click+=async delegate{await Execute("use-template");};
                Btn("SaveTemplate").Click+=async delegate{await Execute("save-template");};
                Btn("RefreshTemplates").Click+=async delegate{await Execute("templates");};
                var pages=E<TabControl>("Pages");
                pages.SelectionChanged+=async (s,e)=>{
                    if(e.OriginalSource==pages && tab.IsSelected && !waiting && current!=null && !String.IsNullOrEmpty(current.key))
                        await Execute("templates");
                };
            }
            void DescribeTemplate(){
                var item=E<ComboBox>("Library").SelectedItem as TemplateOption;
                Btn("UseTemplate").IsEnabled=item!=null;
                var name=E<TextBox>("InstanceName");
                name.Clear();
                name.IsEnabled=item!=null;
                Label("TemplateHint").Text=Label("InstanceLabel").Text="";
                if(item==null)return;
                name.MaxLength=item.kind=="hero"?48:item.kind=="quest"?100:64;
                Label("InstanceLabel").Text=item.kind=="encounter"?
                    D("Имя первого противника, необязательно","First enemy name, optional"):
                    D("Новое название, необязательно","New name, optional");
                Label("TemplateHint").Text=item.kind=="hero"?
                    D("Свободный ID от 15 до 99. Продолжите в мастере игрового персонажа.",
                      "A free ID from 15 to 99. Continue in the playable character wizard."):
                    item.kind=="quest"?
                    D("Новый квест и отдельная сцена. Откройте «Свои квесты и сцены» в редакторе записей.",
                      "New quest with its own scene. Open Custom quests and scenes in the record editor."):
                    D("Карта #","Map #")+item.map+"   ·   "+D("противников ","enemies ")+item.count+
                    D(". Редактор найдёт свободное место рядом. Точки можно изменить в 3D.",
                      ". Studio finds free ground nearby. Adjust spawn points in 3D.");
                if(item.key=="fork")Label("TemplateHint").Text=D("Два варианта ответа. ","Two choices. ")+Label("TemplateHint").Text;
            }
            void SuggestName(){
                var source=E<ComboBox>("TemplateSources").SelectedItem as TemplateOption;
                Btn("SaveTemplate").IsEnabled=source!=null;
                var name=E<TextBox>("TemplateName");
                name.IsEnabled=source!=null;
                name.Text=source==null?"":source.name.Substring(0,Math.Min(64,source.name.Length));
            }
            void RefreshTemplates(string cmd){
                bool active=!String.IsNullOrEmpty(current.key) && current.error==null;
                var library=E<ComboBox>("Library");
                var sources=E<ComboBox>("TemplateSources");
                var previous=library.SelectedItem as TemplateOption;
                var last=sources.SelectedItem as TemplateOption;
                bool reset=cmd=="create" || cmd=="activate";
                Label("TemplateIntro").Text=active?
                    D("Проект «","Project “")+current.name+D("». Копия получает новые ID и появляется в истории. Звёздочкой отмечены ваши шаблоны.",
                    "”. Each copy gets new IDs and a history entry. Stars mark your templates."):
                    D("Создайте или откройте проект мода вверху окна.","Create or open a mod project above.");
                Btn("RefreshTemplates").IsEnabled=active;
                library.IsEnabled=active;
                sources.IsEnabled=active;
                library.ItemsSource=current.templates;
                sources.ItemsSource=current.sources;
                string selected=current.selectedTemplate??(reset || previous==null?null:previous.key);
                if(current.templates!=null){
                    library.SelectedItem=current.templates.FirstOrDefault(x=>x.key==selected)??current.templates.FirstOrDefault();
                    var key=current.created!=null?(current.created.kind=="quest"?"story":current.created.kind=="hero"?"hero":"battle")+
                        "/"+current.created.id:reset || last==null?null:last.key;
                    sources.SelectedItem=current.sources.FirstOrDefault(x=>x.key==key)??current.sources.FirstOrDefault();
                }
                DescribeTemplate();SuggestName();
                Label("SaveHint").Text=current.sources!=null && current.sources.Length>0?
                    D("Снимок останется в этом проекте. Герои используют общие файлы моделей.",
                      "Snapshots stay in this project. Heroes share existing model files."):
                    D("Сначала сохраните своего героя, свою встречу или свой квест.",
                      "Save a custom hero, encounter or quest first.");
                string result=current.created!=null?D("Создано · ","Created · ")+current.created.Summary():
                    cmd=="save-template"?D("Шаблон сохранён и выбран.","Template saved and selected."):
                    D("При создании копии исходный шаблон сохраняется.","Creating a copy leaves the template unchanged.");
                if(current.invalidTemplates!=null && current.invalidTemplates.Length>0)
                    result+="\n"+D("Пропущены повреждённые шаблоны · ","Skipped invalid templates · ")+current.invalidTemplates.Length;
                Label("TemplateResult").Text=result;
                Label("TemplateResult").ToolTip=String.Join("\n",current.invalidTemplates??new string[0]);
                if(current.templates==null && active && E<TabItem>("Templates").IsSelected)
                    w.Dispatcher.BeginInvoke(new Action(async delegate{if(w.IsVisible && !waiting)await Execute("templates");}));
            }
        }
    }
}

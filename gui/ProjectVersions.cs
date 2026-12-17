#pragma warning disable 0649
using System;
using System.Linq;
using System.Windows;
using System.Windows.Controls;

namespace Svs.ModManager {
    internal sealed partial class GameEditor {
        private sealed partial class ProjectHub {
            public class NamedVersion {
                public string key,name,time;
                public int documents,assets;
                public override string ToString(){return name;}
            }
            string restoredKey;
            ComboBox VersionBox(string side){return E<ComboBox>("Version"+side);}
            string VersionKey(string side){
                var item=VersionBox(side).SelectedItem as NamedVersion;
                return item==null?null:item.key;
            }
            void SetupVersions(){
                var tab=E<TabItem>("Versions");
                tab.Header=D("Версии","Versions");
                E<Label>("VersionLabel").Content=D("Название версии","Version name");
                E<Label>("CopyLabel").Content=D("Имя нового проекта","New project name");
                Btn("SaveVersion").Content=D("Сохранить версию","Save version");
                Btn("RefreshVersions").Content=D("Обновить","Refresh");
                Btn("CompareVersions").Content=D("Сравнить A → B","Compare A → B");
                Btn("RestoreVersion").Content=D("Создать проект из A","Create project from A");
                Btn("OpenCopy").Content=D("Открыть копию","Open copy");
                Label("FromLabel").Text=D("A   ·   Исходная версия","A   ·   Source version");
                Label("ToLabel").Text=D("B   ·   Вторая версия","B   ·   Other version");
                foreach(var side in new[]{"A","B"})
                    VersionBox(side).SelectionChanged+=delegate{DescribeVersions();};
                Btn("SaveVersion").Click+=async delegate{await Execute("save-version");};
                Btn("CompareVersions").Click+=async delegate{await Execute("compare-versions");};
                Btn("RestoreVersion").Click+=async delegate{await Execute("restore-version");};
                Btn("RefreshVersions").Click+=async delegate{await Execute("versions");};
                Btn("OpenCopy").Click+=async delegate{
                    var item=current.choices.FirstOrDefault(x=>x.key==restoredKey);
                    if(item!=null){Projects.SelectedItem=item;await Execute("activate");}
                };
                var pages=E<TabControl>("Pages");
                pages.SelectionChanged+=async (s,e)=>{
                    if(e.OriginalSource==pages && tab.IsSelected && !waiting && current!=null && !String.IsNullOrEmpty(current.key))
                        await Execute("versions");
                };
            }
            void DescribeVersions(){
                foreach(var side in new[]{"A","B"}){
                    var item=VersionBox(side).SelectedItem as NamedVersion;
                    Label("VersionInfo"+side).Text=item==null?"":item.time.Substring(0,19).Replace("T"," ")+" UTC   ·   "+
                        D("файлов ","files ")+item.documents+D("   ·   ресурсов ","   ·   assets ")+item.assets;
                    VersionBox(side).ToolTip=item==null?null:item.name;
                }
                bool hasA=VersionKey("A")!=null;
                Btn("RestoreVersion").IsEnabled=E<TextBox>("CopyName").IsEnabled=hasA;
                Btn("CompareVersions").IsEnabled=hasA && VersionKey("B")!=null && VersionKey("A")!=VersionKey("B");
                E<TextBox>("VersionDiff").Text=!hasA?
                    D("Сохраните первую версию проекта.","Save the first project version."):
                    D("Выберите две версии для сравнения. Для восстановления достаточно версии A.",
                      "Choose two versions to compare. Only A is needed to restore a copy.");
            }
            void RefreshVersions(string cmd){
                bool active=!String.IsNullOrEmpty(current.key) && current.error==null;
                Btn("SaveVersion").IsEnabled=Btn("RefreshVersions").IsEnabled=E<TextBox>("VersionName").IsEnabled=active;
                bool reset=cmd=="create" || cmd=="activate";
                if(reset){E<TextBox>("CopyName").Clear();E<TextBox>("VersionName").Clear();}
                var entries=current.namedVersions??new NamedVersion[0];
                var a=reset?null:VersionKey("A");
                var b=current.savedVersion??(reset?null:VersionKey("B"));
                if(current.savedVersion!=null){
                    a=VersionKey("B")??a;
                    E<TextBox>("VersionName").Clear();
                }
                VersionBox("A").ItemsSource=entries;
                VersionBox("B").ItemsSource=entries;
                VersionBox("A").SelectedItem=entries.FirstOrDefault(x=>x.key==a)??entries.Skip(1).FirstOrDefault()??entries.FirstOrDefault();
                VersionBox("B").SelectedItem=entries.FirstOrDefault(x=>x.key==b)??entries.FirstOrDefault();
                DescribeVersions();
                var hint=Label("VersionHint");
                hint.Text=active?D("Сохраняются записанные на диск документы, шаблоны и ссылки на ресурсы. Копия получит свой ID и историю.",
                                   "Includes saved documents, templates and asset references. Each copy gets a new ID and history."):
                                 D("Создайте или откройте проект мода вверху окна.","Create or open a mod project above.");
                if(current.savedVersion!=null)hint.Text=D("Версия сохранена. ","Version saved. ")+hint.Text;
                if(current.differences!=null){
                    var area=E<TextBox>("VersionDiff");
                    area.Text=current.differences.Length==0?D("Версии совпадают.","Versions match."):
                        String.Join("\n\n",current.differences);
                    area.ScrollToHome();
                    hint.Text=D("Изменено файлов и ресурсов · ","Files and assets changed · ")+current.differences.Length+
                        D("     + добавлено    − удалено    Δ изменено","     + added    − removed    Δ changed");
                }
                restoredKey=current.restoredProject==null?null:current.restoredProject.key;
                Btn("OpenCopy").Visibility=restoredKey==null?Visibility.Collapsed:Visibility.Visible;
                if(restoredKey!=null){
                    E<TextBox>("CopyName").Clear();
                    hint.Text=D("Создан отдельный проект «","Created a separate project “")+current.restoredProject.name+
                        D("». Исходный проект остаётся активным.","”. The original project stays active.");
                }
                hint.ToolTip=null;
                if(current.invalidVersions!=null && current.invalidVersions.Length>0){
                    hint.Text+=D("  Повреждено версий · ","  Damaged versions · ")+current.invalidVersions.Length;
                    hint.ToolTip=String.Join("\n",current.invalidVersions);
                }
                if(active && current.namedVersions==null && E<TabItem>("Versions").IsSelected)
                    w.Dispatcher.BeginInvoke(new Action(async delegate{if(w.IsVisible && !waiting)await Execute("versions");}));
            }
        }
    }
}

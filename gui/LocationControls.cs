using System;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using System.Windows;
using System.Windows.Controls;
using System.Windows.Automation;
using System.Web.Script.Serialization;
using System.Windows.Media.Media3D;

namespace Svs.ModManager
{
    internal sealed partial class GameEditor
    {
        private void InitializeLocationControls()
        {
            ActionButton("EditSpawnCondition",delegate { EditSpawnCondition(); });
            var browser = new ScenePlacement.MapWindow();
            ActionButton("BrowseMapObjects", delegate {
                if (busy || catalog==null || catalog.scenario==null) return;
                var maps=catalog.scenario.maps;
                using (var scene=new ScenePlacement(window,location??maps[0],new List<EncounterEnemy>(),-1,
                    (map,token)=>Surface("overview",map,token),ObjectContext(),maps,browseOnly:true,browser:browser)) scene.Edit();
            });
            ActionButton("AddEncounter",delegate { ChooseCenter(false,true); });
            ActionButton("RemoveEncounter",delegate {
                if (projectEncounters.Count<2 || MessageBox.Show(window,EditorText.T("Удалить выбранную встречу из проекта?"),
                    EditorText.T("Встречи проекта"),MessageBoxButton.YesNo,MessageBoxImage.Question,MessageBoxResult.No)!=MessageBoxResult.Yes) return;
                int index=projectEncounters.IndexOf(project); projectEncounters.RemoveAt(index);
                ActivateEncounter(projectEncounters[Math.Min(index,projectEncounters.Count-1)]);
            });
            Element<ComboBox>("ProjectEncounters").SelectionChanged+=delegate {
                int index=Element<ComboBox>("ProjectEncounters").SelectedIndex;
                if (refreshingEncounters || busy || !valid || index<0 || projectEncounters[index]==project) return;
                CommitMember(); ActivateEncounter(projectEncounters[index]);
            };
            foreach (var picker in new[] { Element<ComboBox>("LocationPicker"), Element<ComboBox>("EncounterPicker") }) {
                picker.SelectionChanged += delegate {
                    if (updatingLocations || busy || project == null) return;
                    var item = picker.SelectedItem as ComboBoxItem;
                    if (item == null || !item.IsEnabled) return;
                    var next = (EncounterLocation)item.Tag;
                    if (next.battle == project.battle) return;
                    if (projectEncounters.Any(g=>g!=project && (g.battle==next.battle || (g.map==next.map && g.locator==next.locator)))) {
                        UpdateLocationControls();
                        Message(EditorText.T("Эта встреча уже есть в проекте."),null,true); return;
                    }
                    if (valid) CommitMember();
                    project.map = next.map; project.battle = next.battle; project.locator = next.locator;
                    project.custom = next.custom; project.format = next.custom == null ? 3 : 4;
                    PresentEncounter(next);
                    ClearEvidence();
                    DrawOtherMembers();
                    ValidateFields();
                };
            }
            ActionButton("CustomFromCatalog", delegate { ChooseCenter(false,project!=null,heroes.SelectedItem as CatalogRecord); });
            ActionButton("CustomPlacement", delegate { ChooseCenter(true); });
            ActionButton("OpenScene", delegate { OpenPositions(project, memberIndex, false); });
            Element<ItemsControl>("ProjectUses").AddHandler(Button.ClickEvent, new RoutedEventHandler(delegate(object sender, RoutedEventArgs e) {
                var button = e.OriginalSource as Button;
                var use = button == null ? null : button.DataContext as ProjectUse;
                if (use != null) { e.Handled = true; OpenPositions(use.Group, use.Index, true); }
            }));
        }

        private sealed class ProjectUse
        {
            public EncounterProject Group;
            public int Index;
            public string CopyLabel { get; set; }
            public string LocationLabel { get; set; }
            public string OffsetLabel { get; set; }
            public string Description { get { return CopyLabel + " · " + LocationLabel + " · " + OffsetLabel; } }
            public string AutomationId { get { return "UsageSpawn" + Group.battle + "_" + Index; } }
        }

        private void RefreshProjectUses(CatalogRecord record)
        {
            var uses = new List<ProjectUse>();
            foreach (var group in projectEncounters) {
                string mapLabel = null;
                for (int i = 0; i < group.enemies.Count; i++) {
                    var source = group.enemies[i];
                    if (record == null || source.sourceKind != record.kind || source.sourceId != record.id) continue;
                    var enemy = group == project && i == memberIndex && pendingMember != null ? pendingMember : source;
                    if (mapLabel == null) mapLabel = EncounterFor(group).MapLabel;
                    uses.Add(new ProjectUse { Group = group, Index = i, CopyLabel = enemy.name + "   #" + enemy.id,
                        LocationLabel = mapLabel + "   ·   " + EditorText.T("Встреча") + " #" + group.battle,
                        OffsetLabel = EditorText.T("От центра встречи") + "  X " + F(enemy.x) + "   Z " + F(enemy.z) });
                }
            }
            var results = Element<ItemsControl>("ProjectUses");
            results.ItemsSource = uses;
            results.IsEnabled = !busy;
            Element<TextBlock>("UsageCount").Text = project == null ? "" : EditorText.T("В текущем проекте") + " · " + uses.Count;
            var empty = Element<TextBlock>("UsageEmpty");
            empty.Visibility = Shown(uses.Count == 0);
            empty.Text = EditorText.T(project == null ? "Откройте проект, чтобы увидеть встречи с копиями этой записи." :
                "В текущем проекте нет копий этой записи.");
        }

        private void OpenPositions(EncounterProject group, int index, bool fromCard)
        {
            if (busy || group == null || (!fromCard && pendingMember == null)) return;
            var draft = group.enemies.Select(e => e.Copy()).ToList();
            if (group == project && pendingMember != null) draft[memberIndex] = pendingMember.Copy();
            int selected = PlaceMembers(EncounterFor(group), draft, index, fromCard, fromCard && !valid);
            if (selected < 0) return;
            if (group != project) CommitMember();
            group.enemies = draft;
            if (fromCard) ActivateEncounter(group, selected);
            else { memberIndex = selected; ClearEvidence(); DisplayMember(); }
        }

        private PlacementMeshData Surface(string verb, EncounterLocation target, System.Threading.CancellationToken token)
        {
            return new JavaScriptSerializer {MaxJsonLength=64*1024*1024}.Deserialize<PlacementMeshData>(Backend(verb,null,target,token));
        }

        private SceneObjectContext ObjectContext()
        {
            var records=catalog.records.ToLookup(r=>r.kind+"/"+r.id);
            return new SceneObjectContext {ProjectFile=projectPath??EditorText.T("Несохранённый проект"),
                LuaTarget=scripts.BindTarget,
                ImportPass=ReturnToWorld,MapProjects=Path.Combine(projects,"Maps"),
                MapItems=catalog.records.Where(r=>r.item!=null).OrderBy(r=>r.id).ToArray(),
                MapEnemies=catalog.records.Where(r=>r.kind=="enemy").OrderBy(r=>r.id).ToArray(),
                ExportMap=(map,file,snapshot,token)=>Backend("map-export",file,map,token,input:snapshot),
                EditEncounter=entry=>{
                    var source=entry.parent??entry.key;
                    var group=projectEncounters.FirstOrDefault(g=>"project/"+g.battle==source);
                    if(group!=null)OpenPositions(group,entry.slot,true);
                },
                ProjectObjects=MapProjectObjects, FindRecord=(kind,number)=>kind=="item" ?
                    catalog.records.FirstOrDefault(r=>r.id==number && r.item!=null) : records[kind+"/"+number].FirstOrDefault(),
                ReadDetail=(map,file,token)=>Backend("detail",file,map,token),
                ReadComponents=(map,request,token)=>Backend("components",null,map,token,input:request),
                ReadPrefabs=(map,file,token)=>Backend("detail-prefabs",file,map,token),
                ReadModel=(asset,token)=>ModelPreview.ReadModel(python,Path.Combine(Path.GetDirectoryName(script),"model_preview.py"),game,asset,token),
                ShowCard=ShowSceneRecord};
        }

        private IEnumerable<MapObjectInfo> MapProjectObjects(int map)
        {
            foreach (var group in projectEncounters.Where(g=>g.map==map)) {
                var roster=group.enemies.Select((e,i)=>group==project&&i==memberIndex&&pendingMember!=null?pendingMember:e).ToList();
                foreach (var entry in MapObjectInfo.Project(EncounterFor(group),roster,projectPath??EditorText.T("Несохранённый проект"))) yield return entry;
            }
        }

        private int PlaceMembers(EncounterLocation target, List<EncounterEnemy> draft, int initialIndex,
            bool focusSpawn=false, bool readOnly=false)
        {
            using (var scene = new ScenePlacement(window,target,draft,initialIndex,
                    (map,token)=>Surface("scene",map,token),ObjectContext(),focusSpawn:focusSpawn,readOnly:readOnly)) {
                    return scene.Edit() ? scene.SelectedIndex : -1;
            }
        }

        private static EncounterLocation OwnLocation(EncounterLocation map, int battle, int locator, EncounterArea area)
        {
            return new EncounterLocation { map=map.map, name=map.name, en=map.en, battle=battle, locator=locator,
                custom=area, center=area.center, radius=area.radius, slots=Enumerable.Range(0,6).ToArray(),
                locatorName=EditorText.T("Своя встреча"), stockRows=new Dictionary<string,double>[0] };
        }

        private void ChooseCenter(bool editCurrent, bool append=false, CatalogRecord source=null)
        {
            if (busy || catalog == null || catalog.scenario == null || (project!=null && pendingMember==null)) return;
            var maps=catalog.scenario.maps;
            using (var scene=new ScenePlacement(window,location,new List<EncounterEnemy>(),-1,
                    (map,token)=>Surface("overview",map,token),ObjectContext(),maps)) {
                if (!scene.Edit()) return;
                int seed;
                do { seed=(int)(BitConverter.ToUInt32(Guid.NewGuid().ToByteArray(),0)%1000000); }
                while (projectEncounters.Any(g=>g.battle==1000000+seed || (g.map==scene.PickedMap.map && g.locator==100000+seed)));
                bool moving=editCurrent && location.custom!=null;
                var target=OwnLocation(scene.PickedMap,moving?location.battle:1000000+seed,
                    moving?location.locator:100000+seed,scene.Area);
                if (moving) target.custom.condition=location.custom.condition;
                if (project==null) {
                    PresentEncounter(target);
                    FocusSearch();
                    Message(EditorText.T("Центр выбран. Выберите первого противника в каталоге."),null);
                    return;
                }
                if (append) {
                    if (!valid) return;
                    CommitMember();
                    var first=source==null ? Member.Copy() : NewEnemy(source);
                    if (first==null) return;
                    first.id=FreeCloneId();
                    if (first.id==0) { Message(EditorText.T("Нет свободного ID для копии."),null,true); return; }
                    first.x=0; first.z=0;
                    var members=new List<EncounterEnemy>{first};
                    if (PlaceMembers(target,members,0)<0) return;
                    var added=new EncounterProject {format=4,build=project.build,map=target.map,battle=target.battle,
                        locator=target.locator,custom=target.custom,enemies=members};
                    collectionProject=true; projectEncounters.Add(added); ActivateEncounter(added);
                    return;
                }
                var draft=project.enemies.Select(e=>e.Copy()).ToList();
                draft[memberIndex]=pendingMember.Copy();
                int selected=PlaceMembers(target,draft,memberIndex);
                if (selected<0) return;
                memberIndex=selected;
                project.enemies=draft;
                project.format=4; project.custom=target.custom; project.map=target.map;
                project.battle=target.battle; project.locator=target.locator;
                PresentEncounter(target);
                ClearEvidence(); DisplayMember(); SelectPlacement();
            }
        }

        private void UpdateLocationControls()
        {
            ShowSpawnCondition();
            RefreshEncounterPicker();
            var maps = Element<ComboBox>("LocationPicker");
            var battles = Element<ComboBox>("EncounterPicker");
            int count = project == null ? 1 : project.enemies.Count;
            updatingLocations = true;
            try {
                maps.Items.Clear(); battles.Items.Clear();
                var choices=catalog.scenario.locations.AsEnumerable();
                if (location.custom!=null) choices=new[]{location}.Concat(choices);
                foreach (var group in choices.GroupBy(e => e.map)) {
                    var first = group.FirstOrDefault(e => e.slots.Length >= count) ?? group.First();
                    var item = LocationOption(first.MapLabel, first, count);
                    maps.Items.Add(item);
                    if (first.map == location.map) maps.SelectedItem = item;
                }
                foreach (var e in choices.Where(e => e.map == location.map)) {
                    var item = LocationOption(e.custom!=null ? EditorText.T("Своя встреча")+"   #"+e.battle :
                        "#" + e.battle + "   ·   " + EditorText.T("Локатор") + " " + e.locator, e, count);
                    battles.Items.Add(item);
                    if (e.battle == location.battle) battles.SelectedItem = item;
                }
            } finally { updatingLocations = false; }
        }

        private EncounterLocation EncounterFor(EncounterProject value)
        {
            if (value.custom == null)
                return catalog.scenario.locations.Single(e => e.map == value.map && e.battle == value.battle && e.locator == value.locator);
            return OwnLocation(catalog.scenario.maps.Single(e => e.map == value.map), value.battle, value.locator, value.custom);
        }

        private void ActivateEncounter(EncounterProject value, int index=0)
        {
            project=value; memberIndex=index;
            PresentEncounter(EncounterFor(value));
            ClearEvidence(); DisplayMember(); SelectPlacement();
        }

        private void RefreshEncounterPicker()
        {
            var box=Element<ComboBox>("ProjectEncounters");
            refreshingEncounters=true;
            try {
                box.ItemsSource=projectEncounters.Select(g=>{
                    var map=catalog.scenario.maps.FirstOrDefault(e=>e.map==g.map) ?? catalog.scenario.locations.First(e=>e.map==g.map);
                    return (EditorText.English?map.en:map.name)+"   #"+g.battle+"   ·   "+g.enemies.Count;
                }).ToList();
                box.SelectedIndex=projectEncounters.IndexOf(project);
            } finally { refreshingEncounters=false; }
        }

        private string SerializeDocument(EncounterEnemy pending)
        {
            var entries=projectEncounters.Select(g=>{
                var enemies=g.enemies.Select((e,i)=>g==project && i==memberIndex && pending!=null?pending:e)
                    .ToArray();
                if (g.custom==null) return (object)new {g.format,g.build,g.map,g.battle,g.locator,g.partyLimit,g.difficulty,g.economy,enemies};
                var rule=g.custom.condition;
                object custom=rule==null ? (object)new {g.custom.center,g.custom.radius}
                    : new {g.custom.center,g.custom.radius,condition=new {rule.state,rule.questId}};
                return new {g.format,g.build,g.map,g.battle,g.locator,g.partyLimit,g.difficulty,g.economy,custom,enemies};
            }).ToArray();
            return json.Serialize(collectionProject?(object)new {format=5,project.build,encounters=entries}:entries[0]);
        }

        private static ComboBoxItem LocationOption(string label, EncounterLocation e, int count)
        {
            var item = new ComboBoxItem { Content = label, Tag = e, IsEnabled = e.slots.Length >= count };
            AutomationProperties.SetName(item, label);
            if (!item.IsEnabled) {
                item.ToolTip = EditorText.T("Для этого состава недостаточно слотов.");
                ToolTipService.SetShowOnDisabled(item, true);
            }
            return item;
        }
    }
}

using System;
using System.Collections.Generic;
using System.Globalization;
using System.IO;
using System.Linq;
using System.Security.Cryptography;
using System.Text;
using System.Threading;
using System.Threading.Tasks;
using System.Web.Script.Serialization;
using System.Windows;
using System.Windows.Controls;
using System.Windows.Input;
using System.Windows.Media;
using System.Windows.Media.Media3D;

namespace Svs.ModManager {
    public sealed class WorldReward {
        public int record,count;
    }
    public sealed class WorldPreset {
        public long map;
        public List<WorldObject> entries;
        public override string ToString(){return "#"+map+" · "+entries.Count;}
        public static WorldPreset[] Read(string path,string key,string digest){
            using(var f=File.OpenRead(path))
            using(var z=new System.IO.Compression.ZipArchive(f,System.IO.Compression.ZipArchiveMode.Read)){
                var entry=z.GetEntry("objects/"+key+".json");
                if(entry==null)return new WorldPreset[0];
                if(entry.Length>4194304)throw new InvalidDataException("World objects");
                using(var data=entry.Open()){
                    var bytes=new byte[entry.Length];
                    for(int i=0;i<bytes.Length;){
                        int n=data.Read(bytes,i,bytes.Length-i);
                        if(n==0)throw new EndOfStreamException();
                        i+=n;
                    }
                    var rows=new JavaScriptSerializer{MaxJsonLength=4194304}.Deserialize<WorldPreset[]>(Encoding.UTF8.GetString(bytes));
                    if(rows==null || rows.Length>512)throw new InvalidDataException("Layouts");
                    foreach(var r in rows)new WorldObjects{world=digest,cell=key,entries=r.entries}.Validate(digest,key);
                    return rows;
                }
            }
        }
    }
    public sealed class WorldObject {
        public bool blocksPath;
        public int movement;
        public double patrolX,patrolY,patrolZ,sight=9,pace=2;
        public string origin;
        public WorldReward[] bonus;
        public int money,coins;
        public WorldEvent logic;
        public WorldPass pass;
        public WorldPatch patch;
        public string id, kind, prop, catalogKind;
        public int record, count=1;
        public double x,y,z,yaw,scale=1;
        public WorldObject Copy() {return (WorldObject)MemberwiseClone();}
        internal string Role(string fallback){
            if(kind!="switch" || String.IsNullOrEmpty(origin))return fallback;
            if(origin.IndexOf("MapLocator_DOOR_",StringComparison.OrdinalIgnoreCase)>=0)return EditorText.English?"Door":"Дверь";
            if(origin.IndexOf("MapLocator_BARRICADE_",StringComparison.OrdinalIgnoreCase)>=0)return EditorText.English?"Barricade":"Баррикада";
            return fallback;
        }
        public override string ToString(){
            var keys=new[]{"npc","enemy","treasure","switch","safe_area","destroy_object","trigger","warp","tree","pine","grass","rock","water","prop","svs"};
            var names=EditorText.English?new[]{"NPC","Enemy","Chest","Switch","Safe area","Breakable","Trigger","Portal","Tree","Pine","Grass","Rock","Water","Library object","SvS model"}:
                new[]{"NPC","Противник","Сундук","Переключатель","Безопасная зона","Разрушаемый объект","Триггер","Переход","Дерево","Сосна","Трава","Камень","Вода","Из библиотеки","Модель SvS"};
            int i=Array.IndexOf(keys,kind);
            return Role(i<0?kind:names[i])+(record==0?"":" #"+record)+" · "+id.Substring(0,6);
        }
    }
    public sealed class WorldObjects {
        public WorldSky sky;
        public int format=1;
        public string world,cell;
        public List<WorldObject> entries=new List<WorldObject>();

        public static string Digest(string file){
            using(var h=SHA256.Create())using(var stream=File.OpenRead(file))
                return BitConverter.ToString(h.ComputeHash(stream)).Replace("-","").ToLowerInvariant();
        }
        public void Validate(string digest,string section){
            if(format!=1 || world!=digest || cell!=section || entries==null || entries.Count>4096)
                throw new InvalidDataException("World / section");
            if(sky!=null)sky.Validate();
            var ids=new HashSet<string>();
            foreach(var v in entries){
                Guid key;
                if(v==null || !Guid.TryParseExact(v.id,"N",out key) || !ids.Add(v.id) ||
                    (v.kind=="prop"?!LibraryProp.Valid(v.prop):v.prop!=null) ||
                    !new[]{"npc","enemy","treasure","switch","safe_area","destroy_object","trigger","warp","tree","pine","grass","rock","water","prop","svs"}.Contains(v.kind) ||
                    v.money<0 || v.coins<0 || (v.bonus!=null && (v.kind!="treasure" || v.bonus.Length>32 || v.bonus.Any(t=>t==null || t.record<=0 || t.count<=0 || t.count>9999))) ||
                    v.movement<0 || v.movement>3 || (v.movement>0 && ((v.kind!="npc" && v.kind!="enemy") || v.blocksPath ||
                    !(v.pace>=.1 && v.pace<=12 && v.sight>=1 && v.sight<=100 && Math.Abs(v.patrolX)<=100000 && Math.Abs(v.patrolY)<=100000 && Math.Abs(v.patrolZ)<=100000))) ||
                    v.record<0 || v.count<1 || v.count>9999 ||
                    !(v.scale>=.01 && v.scale<=100) ||
                    !new[]{v.x,v.y,v.z,v.yaw}.All(a=>Math.Abs(a)<=1000000))
                    throw new InvalidDataException("World object");
            }
            int plants=0;
            foreach(var v in entries){
                if(v.kind=="svs" && String.IsNullOrWhiteSpace(v.catalogKind))throw new InvalidDataException("SvS model");
                if(WorldPatch.IsPatch(v.kind)!=(v.patch!=null))throw new InvalidDataException("Nature");
                if(v.patch!=null){v.patch.Validate(v);plants+=v.patch.points.Length;}
            }
            if(plants>16384)throw new InvalidDataException("16384");
            var targets=new HashSet<string>();
            foreach(var v in entries)if(v.pass!=null){
                v.pass.Validate();
                if(v.kind!="warp" || !targets.Add(v.pass.map+"/"+v.pass.point))
                    throw new InvalidDataException(EditorText.English?"Check the portal type and duplicate arrival.":"Проверьте тип перехода и дубли точки входа.");
            }
            var req=new Dictionary<string,string>();
            foreach(var v in entries)if(v.logic!=null){
                v.logic.Validate(v.id,ids);
                if(v.kind!="trigger" && v.logic.when!="use")throw new InvalidDataException("Trigger");
                if(!String.IsNullOrEmpty(v.logic.requires))req.Add(v.id,v.logic.requires);
            }
            while(req.Count>0){
                string key=req.Keys.First(),parent;
                var path=new HashSet<string>();
                while(req.TryGetValue(key,out parent)){
                    path.Add(key);req.Remove(key);
                    if(path.Contains(parent))throw new InvalidDataException(EditorText.English?"Cyclic event prerequisites.":"События зависят друг от друга по кругу.");
                    key=parent;
                }
            }
        }
        public static WorldObjects Open(string file,string digest,string section){
            if(!File.Exists(file))return new WorldObjects{world=digest,cell=section};
            if(new FileInfo(file).Length>4*1024*1024)throw new InvalidDataException("World size");
            var data=new JavaScriptSerializer{MaxJsonLength=4194304}.Deserialize<WorldObjects>(File.ReadAllText(file));
            if(data==null)throw new InvalidDataException("World data");
            data.Validate(digest,section);
            return data;
        }
        public void Save(string path,string previous){
            Validate(world,cell);
            using(var guard=new FileStream(path+".lock",FileMode.OpenOrCreate,FileAccess.ReadWrite,FileShare.None,1,FileOptions.DeleteOnClose)){
                SaveLocked(path,previous);
            }
        }
        private void SaveLocked(string path,string previous){
            string tmp=path+"."+Guid.NewGuid().ToString("N")+".tmp";
            try{
                File.WriteAllText(tmp,new JavaScriptSerializer{MaxJsonLength=4194304}.Serialize(this),new UTF8Encoding(false));
                Open(tmp,world,cell);
                if(previous==null)File.Move(tmp,path);
                else{
                    if(Digest(path)!=previous)throw new IOException(EditorText.English?"Reopen the section. The file has changed.":"Файл изменился. Откройте участок заново.");
                    File.Replace(tmp,path,null);
                }
            }finally{if(File.Exists(tmp))File.Delete(tmp);}
        }
    }

    internal sealed partial class ModelPreview {
        private sealed class TerrainResult {
            public int strokes {get;set;}
            public string nav {get;set;}
            public string sha {get;set;}
        }
        private void TerrainControls(StackPanel panel,string path,string section,TextBox x,TextBox y,TextBox z){
            string land=Path.ChangeExtension(path,section+".svsterrain.json");
            var inner=new StackPanel{Margin=new Thickness(3,5,0,0)};
            var toggle=new Expander{Header=WL("Рельеф и поверхность","Terrain and surface"),Content=inner,Margin=new Thickness(0,6,0,4)};
            panel.Children.Add(toggle);
            var mode=new ComboBox{ItemsSource=new string[]{WL("Сместить по высоте","Raise or lower"),WL("Выровнять до высоты","Level to height")},SelectedIndex=0};
            inner.Children.Add(mode);
            var values=new WrapPanel();
            inner.Children.Add(values);
            Func<string,string,TextBox> field=(title,value)=>{
                var col=new StackPanel{Margin=new Thickness(0,4,4,0)};
                var input=new TextBox{Width=74,MinHeight=25,Text=value};
                col.Children.Add(new TextBlock{Text=title,FontSize=12});col.Children.Add(input);values.Children.Add(col);return input;
            };
            var radius=field(WL("Радиус, м","Radius, m"),"6");
            var height=field("Y, м","1");
            var band=field(WL("Слой ± м","Band ± m"),"2");
            var hint=new TextBlock{TextWrapping=TextWrapping.Wrap,FontSize=12,Margin=new Thickness(0,4,0,4)};
            hint.Text=WL("ПКМ задаёт центр XYZ. Для углубления укажите отрицательное смещение. Изменяется вся геометрия в слое.","Right-click sets XYZ. Use a negative offset to lower. All geometry inside the band is affected.");
            inner.Children.Add(hint);
            var buttons=new WrapPanel();inner.Children.Add(buttons);
            var apply=new Button{Content=WL("Применить кисть","Apply brush"),Padding=new Thickness(7,4,7,4)};
            var undo=new Button{Content=WL("Отменить","Undo"),Margin=new Thickness(5,0,0,0),Padding=new Thickness(7,4,7,4)};
            buttons.Children.Add(apply);buttons.Children.Add(undo);
            string version=File.Exists(land)?WorldObjects.Digest(land):"-";
            undo.IsEnabled=version!="-";
            Action<bool> run=async revert=>{
                try{
                    inner.IsEnabled=false;
                    var inv=CultureInfo.InvariantCulture;
                    string[] args={path,section,revert?"undo":mode.SelectedIndex==0?"lift":"level",version};
                    if(!revert)args=args.Concat(new[]{x,y,z,radius,height,band}.Select(box=>
                        Double.Parse(box.Text.Replace(',','.'),NumberStyles.Float,inv).ToString("R",inv))).ToArray();
                    hint.Text=WL("Пересчёт поверхности…","Updating terrain…");
                    var start=EditorRuntime.Command(python,Path.Combine(Path.GetDirectoryName(script),"world_terrain.py"),
                        String.Join(" ",args.Select(StatusScreen.Argument)));
                    var result=await Task.Run(()=>{
                        using(var child=System.Diagnostics.Process.Start(start)){
                            var errors=child.StandardError.ReadToEndAsync();
                            var output=child.StandardOutput.ReadToEnd();
                            child.WaitForExit();
                            if(child.ExitCode!=0)throw new IOException(errors.Result.Trim().Split('\n').Last());
                            return new JavaScriptSerializer().Deserialize<TerrainResult>(output);
                        }
                    });
                    version=result.sha;undo.IsEnabled=result.strokes>0;
                    hint.Text=WL("Правок · ","Strokes · ")+result.strokes+(result.nav=="updated"?WL(" · NavMesh обновлён"," · NavMesh updated"):
                        result.nav=="invalid"?WL(" · Перестройте NavMesh"," · Rebuild NavMesh"):"");
                    if(window.IsVisible)LoadSelected();
                }catch(Exception ex){
                    string message=ex.GetBaseException().Message;
                    if(message.EndsWith("terrain version"))message=WL("Правки изменились. Переоткройте участок.","Changes detected. Reopen this section.");
                    if(message.EndsWith("terrain miss"))message=WL("Кисть не задела поверхность.","Brush missed the surface.");
                    if(message.EndsWith("terrain empty"))message=WL("Нет правок для отмены.","No more strokes.");
                    hint.Text=message;
                }finally{inner.IsEnabled=true;}
            };
            apply.Click+=delegate{run(false);};undo.Click+=delegate{run(true);};
        }
        private SceneDrag worldDrag;
        private Point3D? worldFocus;
        private static string WL(string ru,string en){return EditorText.English?en:ru;}
        private async void EnableWorldEditing(string svs,CatalogRecord[] stock){
            string[] parts=game.Split('|');
            string section=parts[1].Split(':')[0];
            if(!System.Text.RegularExpressions.Regex.IsMatch(section,@"^\d{1,6}$"))return;
            string file=Path.ChangeExtension(parts[0],section+".svsobjects.json");
            var view=UI<Viewport3D>("ModelViewport");
            var panel=new StackPanel{Margin=new Thickness(10)};
            var side=new ScrollViewer{Content=panel,Width=284,VerticalScrollBarVisibility=ScrollBarVisibility.Auto,HorizontalScrollBarVisibility=ScrollBarVisibility.Disabled};
            Grid.SetColumn(side,1);((Grid)surface.Parent).Children.Add(side);
            window.Width=Math.Min(window.MaxWidth,1240);window.Height=Math.Min(window.MaxHeight,800);
            window.MinWidth=Math.Min(window.MaxWidth,740);
            zoom.Maximum=1200;
            view.IsHitTestVisible=true;
            var hint=new TextBlock{TextWrapping=TextWrapping.Wrap,Margin=new Thickness(0,6,0,6)};
            hint.Text=WL("Чтение объектов…","Reading objects…");panel.Children.Add(hint);
            string digest=null,previous=null;
            WorldPreset[] presets=null;
            WorldObjects data;
            try{
                data=await Task.Run(()=>{
                    digest=WorldObjects.Digest(parts[0]);
                    if(File.Exists(file))previous=WorldObjects.Digest(file);
                    presets=WorldPreset.Read(parts[0],section,digest);
                    var doc=WorldObjects.Open(file,digest,section);
                    if(previous==null && presets.Length>0)doc.entries=presets[0].entries.ToList();
                    return doc;
                });
            }catch(Exception ex){hint.Text=ex.GetBaseException().Message;return;}
            string libraryFolder=Path.Combine(Path.GetDirectoryName(file),"Objects");
            LibraryProp[] props=await Task.Run(()=>LibraryProp.Local(libraryFolder));
            if(!window.IsVisible)return;
            panel.Children.Clear();
            if(parts[1].EndsWith(":nav"))NavigationControls(panel,parts[0],section,view);
            Action<string> label=text=>panel.Children.Add(new TextBlock{Text=text,FontWeight=FontWeights.SemiBold,Margin=new Thickness(0,5,0,4)});
            Func<Panel,string,Button> button=(host,title)=>{
                var b=new Button{Content=title,Padding=new Thickness(7,4,7,4),Margin=new Thickness(0,4,5,4)};
                host.Children.Add(b);return b;
            };
            var options=new ComboBox{ItemsSource=presets,SelectedIndex=0,MinWidth=113};
            Button restorePreset=null,inspectMechanisms=null;
            if(presets.Length>0){
                label(WL("Расстановки источника","Source layouts"));
                var bar=new WrapPanel();panel.Children.Add(bar);bar.Children.Add(options);
                restorePreset=button(bar,WL("Применить","Apply"));
                inspectMechanisms=button(panel,WL("Механизмы · источник и SvS","Mechanisms · source and SvS"));
                inspectMechanisms.Name="InspectMechanisms";
                panel.Children.Add(new TextBlock{TextWrapping=TextWrapping.Wrap,Text=WL("Первый состав группы. Для записей без ID выберите модель или предмет SvS.","First group roster. Assign an SvS model or item to entries without an ID.")});
            }
            label(WL("Объекты участка ","Section objects ")+section);
            var list=new ListBox{Height=132};
            ScrollViewer.SetHorizontalScrollBarVisibility(list,ScrollBarVisibility.Disabled);
            panel.Children.Add(list);
            var tools=new WrapPanel();panel.Children.Add(tools);
            var focus=button(tools,WL("В фокус","Focus"));
            var clone=button(tools,WL("Копия","Copy"));
            var remove=button(tools,WL("Удалить","Delete"));
            var kinds=new[]{"npc","enemy","treasure","switch","safe_area","destroy_object","trigger","warp","tree","pine","grass","rock","water","prop","svs"};
            var labels=new[]{"NPC",WL("Противник","Enemy"),WL("Сундук","Chest"),WL("Переключатель","Switch"),WL("Безопасная зона","Safe area"),WL("Разрушаемый объект","Breakable"),WL("Зона события","Event area"),WL("Переход SvS","SvS portal"),WL("Дерево","Tree"),WL("Сосна","Pine"),WL("Трава","Grass"),WL("Камень","Rock"),WL("Вода","Water"),WL("Из библиотеки","Library object"),WL("Модель SvS","SvS model")};
            var type=new ComboBox{ItemsSource=labels,SelectedIndex=1,MinHeight=28};
            label(WL("Тип и содержимое","Type and contents"));panel.Children.Add(type);
            var search=new TextBox{MinHeight=26,Margin=new Thickness(0,4,0,4),ToolTip=WL("Имя или ID","Name or ID")};
            panel.Children.Add(search);
            var records=new ComboBox{MinHeight=29,MaxDropDownHeight=300,DisplayMemberPath="Description"};
            panel.Children.Add(records);
            var importProp=button(panel,WL("Взять из карты…","Import from map…"));
            importProp.ToolTip=libraryFolder;
            var exchangeBar=new WrapPanel();
            panel.Children.Add(exchangeBar);
            var fromBlend=button(exchangeBar,WL("Из Blender…","From Blender…"));
            var toBlend=button(exchangeBar,WL("В Blender…","To Blender…"));
            var fields=new WrapPanel();panel.Children.Add(fields);
            Func<string,string,TextBox> field=(title,value)=>{
                var col=new StackPanel{Margin=new Thickness(0,4,4,0)};
                var input=new TextBox{Width=76,MinHeight=25,Text=value};
                col.Children.Add(new TextBlock{Text=title});col.Children.Add(input);fields.Children.Add(col);return input;
            };
            var x=field("X","0");var y=field("Y","0");var z=field("Z","0");
            var angle=field(WL("Поворот °","Yaw °"),"0");var size=field(WL("Масштаб","Scale"),"1");var count=field(WL("Кол-во","Count"),"1");
            var width=field(WL("Ширина","Width"),"8");
            var depth=field(WL("Длина","Length"),"6");
            var seed=field(WL("Зерно","Seed"),"41");
            var blocker=new CheckBox{Content=WL("Перекрывает проход","Blocks movement"),Margin=new Thickness(0,6,0,4),
                ToolTip=WL("Диаметр и высота равны масштабу. Выключение объекта открывает путь.","Diameter and height equal scale. Disable the object to clear the way.")};
            panel.Children.Add(blocker);
            var motion=new WrapPanel();
            var behavior=new ComboBox{Width=215,MinHeight=27,ItemsSource=new[]{WL("Стоять","Stationary"),WL("Патруль","Patrol"),WL("Следовать за игроком","Track player"),WL("Патруль и преследование","Patrol and chase")},SelectedIndex=0};
            motion.Children.Add(behavior);
            var movePanel=new WrapPanel();
            Func<string,string,TextBox> moveField=(title,value)=>{
                var col=new StackPanel{Margin=new Thickness(0,4,4,2)};
                var input=new TextBox{Width=80,MinHeight=25,Text=value};
                col.Children.Add(new TextBlock{Text=title});col.Children.Add(input);movePanel.Children.Add(col);return input;
            };
            var goalX=moveField(WL("Цель X","Goal X"),"0");var goalY=moveField(WL("Цель Y","Goal Y"),"0");var goalZ=moveField(WL("Цель Z","Goal Z"),"0");
            var pace=moveField(WL("м/с","m/s"),"2");var sight=moveField(WL("Обзор, м","Sight, m"),"9");
            motion.Children.Add(movePanel);
            var moveDetails=new Expander{Header=WL("Движение в игре","In-game movement"),Content=motion,Margin=new Thickness(0,3,0,6)};
            panel.Children.Add(moveDetails);
            Action moveState=()=>{
                moveDetails.Visibility=type.SelectedIndex==0 || type.SelectedIndex==1?Visibility.Visible:Visibility.Collapsed;
                movePanel.Visibility=behavior.SelectedIndex>0?Visibility.Visible:Visibility.Collapsed;
                goalX.IsEnabled=goalY.IsEnabled=goalZ.IsEnabled=behavior.SelectedIndex!=2;sight.IsEnabled=behavior.SelectedIndex>=2;
            };
            behavior.SelectionChanged+=delegate{moveState();};type.SelectionChanged+=delegate{moveState();};moveState();
            var actions=new WrapPanel();panel.Children.Add(actions);
            var add=button(actions,WL("Добавить","Add"));
            var apply=button(actions,WL("Изменить","Update"));
            var undo=button(actions,WL("Отменить","Undo"));
            panel.Children.Add(new TextBlock{Text=WL("ПКМ по поверхности — указать точку. ПКМ по объекту — выбрать. Двойной щелчок в списке — фокус. Изменения сохраняются сразу.","Right-click a surface to set a point or an object to select it. Double-click a row to focus. Changes save immediately."),TextWrapping=TextWrapping.Wrap,FontSize=12});
            hint.Text=Path.GetFileName(file);hint.ToolTip=file;panel.Children.Add(hint);
            Func<WorldObject> selected=()=>list.SelectedIndex>=0 && list.SelectedIndex<data.entries.Count?data.entries[list.SelectedIndex]:null;
            Func<string,IEnumerable<CatalogRecord>> available=k=>stock.Where(r=>k=="npc"?r.kind=="hero":k=="enemy"?r.kind=="enemy":k=="treasure"?r.item!=null:k=="svs" && r.prefab!=null && !String.IsNullOrEmpty(r.prefab.asset) && r.kind!="map");
            Action filter=()=>{
                string k=kinds[type.SelectedIndex];
                string text=search.Text.Trim().TrimStart('#');
                exchangeBar.Visibility=importProp.Visibility=k=="prop"?Visibility.Visible:Visibility.Collapsed;
                records.IsEnabled=search.IsEnabled=type.SelectedIndex<3 || k=="prop" || k=="svs";
                count.IsEnabled=k=="treasure" || (WorldPatch.IsPatch(k) && k!="water");
                ((FrameworkElement)width.Parent).Visibility=WorldPatch.IsPatch(k)?Visibility.Visible:Visibility.Collapsed;
                ((FrameworkElement)depth.Parent).Visibility=k=="water"?Visibility.Visible:Visibility.Collapsed;
                ((FrameworkElement)seed.Parent).Visibility=WorldPatch.IsPatch(k) && k!="water"?Visibility.Visible:Visibility.Collapsed;
                width.ToolTip=WL("Диаметр посадки или ширина воды, м","Patch diameter or water width, m");
                size.ToolTip=k=="trigger"?WL("Радиус в метрах. Высота равна двум радиусам.","Radius in metres. Height is twice the radius."):null;
                if(k=="prop")records.ItemsSource=props.Where(p=>p.name.IndexOf(text,StringComparison.CurrentCultureIgnoreCase)>=0 ||
                    p.sha.StartsWith(text,StringComparison.OrdinalIgnoreCase)).ToArray();
                else records.ItemsSource=available(k).Where(r=>r.id.ToString()==text || (r.Name??"").IndexOf(text,StringComparison.CurrentCultureIgnoreCase)>=0).OrderBy(r=>r.id).ToArray();
                records.SelectedIndex=0;
            };
            type.SelectionChanged+=delegate{filter();};search.TextChanged+=delegate{filter();};filter();
            fromBlend.Click+=async delegate{
                string source=ChooseExchange();
                if(source==null)return;
                panel.IsEnabled=false;
                hint.Text=WL("Blender · чтение модели…","Blender · reading model…");
                try{
                    var item=await Exchange("import",source,libraryFolder,null);
                    props=await Task.Run(()=>LibraryProp.Local(libraryFolder));
                    search.Clear();filter();records.SelectedItem=props.FirstOrDefault(p=>p.sha==item.sha);
                    hint.Text=WL("Статическая модель · ","Static model · ")+item.triangles+" △";
                }catch(Exception ex){hint.Text=ex.GetBaseException().Message;}
                finally{panel.IsEnabled=true;}
            };
            toBlend.Click+=async delegate{
                var item=records.SelectedItem as LibraryProp;
                if(item==null){hint.Text=WL("Выберите объект из библиотеки.","Choose a library object.");return;}
                await ExportExchange(Path.Combine(libraryFolder,item.sha+".glb"),null);
            };
            importProp.Click+=async delegate{
                var choose=new Microsoft.Win32.OpenFileDialog{Filter="Planeptune Studio|*.svsworld",InitialDirectory=Path.GetDirectoryName(file)};
                if(choose.ShowDialog(window)!=true)return;
                panel.IsEnabled=false;
                try{
                    var item=await PickProp(libraryFolder,choose.FileName);
                    if(item==null || !window.IsVisible)return;
                    props=await Task.Run(()=>LibraryProp.Local(libraryFolder));
                    search.Clear();filter();records.SelectedItem=props.FirstOrDefault(p=>p.sha==item.sha);
                    hint.Text=item.name+" · "+ModDisplay.Size(item.size);
                }catch(Exception ex){hint.Text=ex.GetBaseException().Message;}
                finally{panel.IsEnabled=true;}
            };
            var markers=new Dictionary<ModelVisual3D,int>();
            var cache=new Dictionary<string,Task<Model3DGroup>>();
            var slots=new SemaphoreSlim(2);
            var stop=new CancellationTokenSource();
            window.Closed+=delegate{stop.Cancel();};
            Action<ModelVisual3D,CatalogRecord,WorldObject> load=async (visual,row,v)=>{
                if(v.prop==null && (row==null || row.prefab==null || String.IsNullOrEmpty(row.prefab.asset)))return;
                try{
                    string asset=v.prop??row.prefab.asset;
                    Task<Model3DGroup> task;
                    if(!cache.TryGetValue(asset,out task)){
                        if(cache.Count>=64)throw new IOException(WL("Лимит предпросмотра · 64 модели","Preview limit · 64 models"));
                        cache[asset]=task=Task.Run(async ()=>{
                            await slots.WaitAsync(stop.Token);
                            try{return ReadModel(python,Path.Combine(Path.GetDirectoryName(script),v.prop==null?"model_preview.py":"world_library.py"),v.prop==null?svs:libraryFolder,asset,stop.Token);}finally{slots.Release();}
                        },stop.Token);
                    }
                    var actor=await task;
                    if(!stop.IsCancellationRequested && markers.ContainsKey(visual)){visual.Content=actor;RequestWorldFrame();staleMirror=true;if(climate!=null)ProjectObjects(true);}
                }catch(Exception ex){if(!stop.IsCancellationRequested)hint.Text=WL("Условная модель · ","Symbol · ")+ex.GetBaseException().Message;}
            };
            var inv=CultureInfo.InvariantCulture;
            Action describe=()=>{
                var v=selected();focus.IsEnabled=clone.IsEnabled=remove.IsEnabled=apply.IsEnabled=v!=null;
                if(v==null)return;
                blocker.IsChecked=v.blocksPath;
                behavior.SelectedIndex=v.movement;
                goalX.Text=v.patrolX.ToString(inv);goalY.Text=v.patrolY.ToString(inv);goalZ.Text=v.patrolZ.ToString(inv);
                pace.Text=v.pace.ToString(inv);sight.Text=v.sight.ToString(inv);
                type.SelectedIndex=Array.IndexOf(kinds,v.kind);
                search.Clear();filter();if(v.prop!=null)records.SelectedItem=props.FirstOrDefault(p=>p.sha==v.prop);
                else records.SelectedItem=available(v.kind).FirstOrDefault(r=>r.id==v.record && (v.kind!="svs" || r.kind==v.catalogKind));
                x.Text=v.x.ToString("R",inv);y.Text=v.y.ToString("R",inv);z.Text=v.z.ToString("R",inv);
                if(v.patch!=null){
                    width.Text=v.patch.width.ToString(inv);depth.Text=v.patch.depth.ToString(inv);seed.Text=v.patch.seed.ToString();
                }
                angle.Text=v.yaw.ToString(inv);size.Text=v.scale.ToString(inv);count.Text=v.count.ToString(inv);
            };
            list.SelectionChanged+=delegate{describe();};
            Action<int> render=index=>{
                foreach(var old in markers.Keys)view.Children.Remove(old);
                markers.Clear();list.Items.Clear();
                foreach(var v in data.entries){
                    var row=available(v.kind).FirstOrDefault(r=>r.id==v.record && (v.kind!="svs" || r.kind==v.catalogKind));
                    var title=v.Role(labels[Array.IndexOf(kinds,v.kind)])+(row==null?"":" · "+row.Name+" #"+v.record);
                    if(v.prop!=null){
                        var item=props.FirstOrDefault(p=>p.sha==v.prop);
                        title=item==null?WL("Отсутствует · ","Missing · ")+v.prop.Substring(0,8):item.name;
                    }
                    if(v.patch!=null && v.kind!="water")title+=" · "+v.patch.points.Length+"/"+v.count;
                    if(v.pass!=null)title+=" → #"+v.pass.map+" · IN "+v.pass.point;
                    if(v.blocksPath)title="▣ "+title;
                    if(v.logic!=null)title="◆ "+title;
                    if(v.kind=="treasure")title+=" × "+v.count;
                    if(v.bonus!=null)foreach(var bonus in v.bonus)title+=" + #"+bonus.record+" × "+bonus.count;
                    if(v.money!=0 || v.coins!=0)title+=" + "+v.money+" C / "+v.coins+" DC";
                    if(!String.IsNullOrEmpty(v.origin) && row==null)title+=" · "+v.origin.Split('·').Skip(1).FirstOrDefault();
                    list.Items.Add(new ListBoxItem{Content=title,ToolTip=title+"\n"+v.id+"\n"+v.origin});
                    var pose=Matrix3D.Identity;
                    if(v.patch==null){pose.Scale(new Vector3D(v.scale,v.scale,v.scale));
                    pose.Rotate(new Quaternion(new Vector3D(0,1,0),v.yaw));}
                    pose.Translate(new Vector3D(v.x,v.y,v.z));
                    var marker=new ModelVisual3D{Content=v.patch==null?SceneSymbol.For(v.kind):WorldNature.Draw(v),Transform=new MatrixTransform3D(pose)};
                    view.Children.Add(marker);markers[marker]=markers.Count;
                    if(v.prop!=null || v.kind=="svs" || v.kind=="npc" || v.kind=="enemy")load(marker,row,v);
                }
                RequestWorldFrame();
                // Translucent passes must follow all opaque placements, including after edits.
                foreach(var layer in new[]{shade,waterMirror,atmosphere})
                    if(view.Children.Contains(layer)){view.Children.Remove(layer);view.Children.Add(layer);}
                list.SelectedIndex=Math.Min(index,data.entries.Count-1);describe();
                if(list.SelectedItem!=null)list.ScrollIntoView(list.SelectedItem);
            };
            Action center=()=>{
                var v=selected();if(v==null || model.Content==null)return;
                worldFocus=new Point3D(v.x,v.y+v.scale*.7,v.z);
                pitch=24;
                zoom.Value=Math.Min(zoom.Maximum,Math.Max(2,Math.Max(viewBounds.SizeX,viewBounds.SizeZ)/v.scale*.22));
                Frame();
            };
            focus.Click+=delegate{center();};list.MouseDoubleClick+=delegate{center();};
            if(inspectMechanisms!=null)inspectMechanisms.Click+=delegate{
                if(options.SelectedIndex<0)return;
                var preset=(WorldPreset)options.SelectedItem;
                MechanismWindow(parts[0],section,options.SelectedIndex,preset,data,selected(),id=>{
                    list.SelectedIndex=data.entries.FindIndex(v=>v.id==id);
                    if(list.SelectedIndex>=0){list.ScrollIntoView(list.SelectedItem);center();}
                });
            };
            var history=new Stack<Tuple<List<WorldObject>,int>>();
            undo.IsEnabled=false;
            Action recordEdit=()=>{
                if(EditorRuntime.Active==null || !Path.GetFullPath(file).StartsWith(
                    Path.GetFullPath(EditorRuntime.Active)+Path.DirectorySeparatorChar,StringComparison.OrdinalIgnoreCase))return;
                try{EditorRuntime.Checkpoint();}
                catch(Exception ex){hint.Text=WL("Файл сохранён. История не обновлена. ","File saved. History update failed. ")+ex.GetBaseException().Message;}
            };
            Action<List<WorldObject>,int,bool> commit=(next,index,revert)=>{
                var old=data.entries;
                try{
                    data.entries=next;
                    data.Save(file,previous);
                }catch(Exception ex){data.entries=old;hint.Text=ex.GetBaseException().Message;return;}
                simulation=null;
                previous=WorldObjects.Digest(file);
                if(revert)history.Pop();else history.Push(Tuple.Create(old,list.SelectedIndex));
                undo.IsEnabled=history.Count>0;
                hint.Text=WL("Сохранено · ","Saved · ")+data.entries.Count;
                render(index);if(climate!=null)UpdateSky();recordEdit();
            };
            if(restorePreset!=null)restorePreset.Click+=delegate{
                var preset=options.SelectedItem as WorldPreset;
                if(preset!=null && MessageBox.Show(window,WL("Заменить текущую расстановку? Действие можно отменить.","Replace the current layout? You can undo this."),preset.ToString(),MessageBoxButton.YesNo)==MessageBoxResult.Yes)
                    commit(preset.entries.ToList(),0,false);
            };
            undo.Click+=delegate{if(history.Count>0)commit(history.Peek().Item1,history.Peek().Item2,true);};
            Func<TextBox,double> number=input=>Double.Parse(input.Text.Trim().Replace(',','.'),NumberStyles.Float,inv);
            Action<bool> save=async create=>{
                try{
                    var row=records.SelectedItem as CatalogRecord;
                    if((type.SelectedIndex<3 || kinds[type.SelectedIndex]=="svs") && row==null){hint.Text=WL("Выберите запись каталога.","Select a catalog entry.");return;}
                    var v=new WorldObject{id=create?Guid.NewGuid().ToString("N"):selected().id,kind=kinds[type.SelectedIndex],
                        record=row==null?0:row.id,x=number(x),y=number(y),z=number(z),yaw=number(angle),scale=number(size),
                        count=count.IsEnabled?Int32.Parse(count.Text):1};
                    v.blocksPath=blocker.IsChecked==true;
                    if((v.kind=="npc" || v.kind=="enemy") && behavior.SelectedIndex>0){
                        if(v.blocksPath){hint.Text=WL("Снимите отметку «Перекрывает проход» для движущегося персонажа.","Clear Blocks movement for a moving actor.");return;}
                        v.movement=behavior.SelectedIndex;v.patrolX=goalX.IsEnabled?number(goalX):0;v.patrolY=goalY.IsEnabled?number(goalY):0;v.patrolZ=goalZ.IsEnabled?number(goalZ):0;
                        v.sight=sight.IsEnabled?number(sight):9;v.pace=number(pace);
                        if(!(v.pace>=.1 && v.pace<=12 && v.sight>=1 && v.sight<=100)){hint.Text=WL("Скорость 0,1–12 м/с, обзор 1–100 м.","Speed 0.1–12 m/s, sight 1–100 m.");return;}
                    }
                    if(v.kind=="svs")v.catalogKind=row.kind;
                    if(v.kind=="prop"){
                        var item=records.SelectedItem as LibraryProp;
                        if(item==null){hint.Text=WL("Выберите объект из библиотеки.","Choose a library object.");return;}
                        v.prop=item.sha;
                    }
                    if(WorldPatch.IsPatch(v.kind)){
                        v.patch=new WorldPatch{width=number(width),depth=v.kind=="water"?number(depth):6,seed=v.kind=="water"?41:Int32.Parse(seed.Text)};
                        panel.IsEnabled=false;
                        try{await PlacePlants(v,parts[0],section);}finally{panel.IsEnabled=true;}
                        if(!window.IsVisible)return;
                    }
                    if(!create && v.kind==selected().kind){
                        v.origin=selected().origin;v.money=selected().money;v.coins=selected().coins;v.bonus=selected().bonus;
                    }
                    if(!create){v.logic=selected().logic;if(v.kind=="warp")v.pass=selected().pass;}
                    var next=data.entries.ToList();
                    if(create)next.Add(v);else next[list.SelectedIndex]=v;
                    commit(next,create?next.Count-1:list.SelectedIndex,false);
                }catch(Exception ex){hint.Text=ex.GetBaseException().Message;}
            };
            add.Click+=delegate{save(true);};apply.Click+=delegate{save(false);};
            clone.Click+=async delegate{
                var copy=selected().Copy();copy.pass=null;copy.id=Guid.NewGuid().ToString("N");copy.x+=1;
                if(copy.patch!=null){
                    var p=copy.patch;
                    copy.patch=new WorldPatch{width=p.width,depth=p.depth,seed=p.seed};
                    panel.IsEnabled=false;
                    try{await PlacePlants(copy,parts[0],section);}catch(Exception ex){hint.Text=ex.GetBaseException().Message;return;}finally{panel.IsEnabled=true;}
                    if(!window.IsVisible)return;
                }
                var next=data.entries.ToList();next.Add(copy);commit(next,next.Count-1,false);
            };
            remove.Click+=delegate{
                int i=list.SelectedIndex;var next=data.entries.ToList();next.RemoveAt(i);commit(next,i,false);
            };
            Func<Point,bool,RayMeshGeometry3DHitTestResult> cast=(point,groundOnly)=>{
                RayMeshGeometry3DHitTestResult nearest=null;
                VisualTreeHelper.HitTest(view,null,hit=>{
                    var h=hit as RayMeshGeometry3DHitTestResult;
                    if(h!=null && (h.VisualHit==waterMirror || h.VisualHit==shade || h.VisualHit==atmosphere))return HitTestResultBehavior.Continue;
                    if(groundOnly && h!=null && h.VisualHit!=model)return HitTestResultBehavior.Continue;
                    if(h!=null && (nearest==null || nearest.DistanceToRayOrigin>h.DistanceToRayOrigin))nearest=h;
                    return HitTestResultBehavior.Continue;
                },new PointHitTestParameters(point));
                return nearest;
            };
            worldDrag=new SceneDrag(view,item=>{
                if(!panel.IsEnabled || tester.HasValue || model.Content==null)return false;
                var r=item as CatalogRecord;
                var v=item as WorldObject;
                return (r!=null && (r.IsActor || r.item!=null || (r.prefab!=null && r.kind!="map" && !String.IsNullOrEmpty(r.prefab.asset)))) ||
                    (v!=null && v.patch==null && data.entries.Contains(v)) || item is LibraryProp;
            },(item,point)=>{
                var hit=cast(point,true);
                if(hit==null){hint.Text=WL("Перетащите на поверхность карты.","Drop onto the map surface.");return false;}
                var r=item as CatalogRecord;var prop=item as LibraryProp;
                var v=item is WorldObject?((WorldObject)item).Copy():new WorldObject();
                if(prop!=null){v.kind="prop";v.prop=prop.sha;}
                if(r!=null){
                    v.kind=r.kind=="hero"?"npc":r.kind=="enemy"?"enemy":r.item!=null?"treasure":"svs";
                    v.record=r.id;
                    if(v.kind=="svs")v.catalogKind=r.kind;
                }
                v.id=Guid.NewGuid().ToString("N");v.pass=null;
                var p=hit.PointHit;v.x=p.X;v.y=p.Y;v.z=p.Z;
                var next=data.entries.ToList();next.Add(v);commit(next,next.Count-1,false);
                return data.entries.Contains(v);
            });
            worldDrag.Source(list,()=>selected());
            var handle=new TextBlock{Text=WL("⠿  Перетащить на карту","⠿  Drag onto map"),Margin=new Thickness(0,6,0,2),
                Cursor=Cursors.Hand,FontWeight=FontWeights.SemiBold};
            handle.SetResourceReference(TextBlock.ForegroundProperty,"Accent");
            panel.Children.Insert(panel.Children.IndexOf(records)+1,handle);
            worldDrag.Source(handle,()=>records.IsEnabled?records.SelectedItem:null);
            var palette=button(panel,WL("Ресурсы для 3D…","3D resources…"));
            panel.Children.Remove(palette);panel.Children.Insert(panel.Children.IndexOf(handle)+1,palette);
            AssetBrowser picker=null;
            palette.Click+=delegate{
                if(picker!=null && picker.view.IsVisible){picker.view.Activate();return;}
                picker=new AssetBrowser(window,stock.Where(r=>r.IsActor || r.item!=null || r.prefab!=null && r.kind!="map").ToArray(),null);
                picker.ShowPalette(worldDrag);
            };
            surface.PreviewMouseRightButtonDown+=delegate(object sender,MouseButtonEventArgs e){
                if(model.Content==null || tester.HasValue)return;
                var nearest=cast(e.GetPosition(view),false);
                if(nearest==null)return;
                int at;
                var target=nearest.VisualHit as ModelVisual3D;
                if(target!=null && markers.TryGetValue(target,out at)){
                    list.SelectedIndex=at;describe();list.ScrollIntoView(list.SelectedItem);
                }else{
                    var p=nearest.PointHit;
                    x.Text=p.X.ToString("0.#####",inv);y.Text=p.Y.ToString("0.#####",inv);z.Text=p.Z.ToString("0.#####",inv);
                    hint.Text=WL("Точка выбрана. Нажмите «Добавить» или «Изменить».","Point selected. Click Add or Update.");
                }
                e.Handled=true;
            };
            var eventTools=new WrapPanel();
            panel.Children.Add(eventTools);
            var events=button(eventTools,WL("Сценарий","Event"));
            var use=button(eventTools,WL("Активировать","Activate"));
            var walk=button(eventTools,WL("Перейти в XYZ","Move to XYZ"));
            var reset=button(eventTools,WL("Сброс проверки","Reset test"));
            var log=new TextBlock{TextWrapping=TextWrapping.Wrap,FontSize=12};
            panel.Children.Add(log);
            events.Click+=delegate{
                if(selected()==null)return;
                EventDialog(data,selected(),stock,changed=>{
                    var next=data.entries.ToList();next[list.SelectedIndex]=changed;
                    commit(next,list.SelectedIndex,false);
                    log.Text="";
                });
            };
            Action<bool> simulate=move=>{
                if(!move && selected()==null)return;
                try{
                    if(simulation==null)simulation=new WorldSimulation(data);
                    int n=simulation.log.Count;
                    if(move)simulation.Move(number(x),number(y),number(z));
                    else simulation.Run(selected().id,"use");
                    PlayPending();
                    log.Text=simulation.log.Count==n?WL("Нет срабатывания. Проверьте условия и тип запуска.","No activation. Check conditions and activation type."):
                        String.Join("\n",simulation.log.Skip(Math.Max(0,simulation.log.Count-8)));
                }catch(Exception ex){log.Text=ex.Message;}
            };
            walk.Click+=delegate{simulate(true);};use.Click+=delegate{simulate(false);};
            reset.Click+=delegate{simulation=null;log.Text="";};
            var portals=new WrapPanel();
            panel.Children.Add(portals);
            var bind=button(portals,WL("Связать со SvS","Link SvS"));
            var go=button(portals,WL("Перейти","Travel"));
            Action showPortal=()=>portals.Visibility=bridge!=null && selected()!=null && selected().kind=="warp"?Visibility.Visible:Visibility.Collapsed;
            list.SelectionChanged+=delegate{showPortal();};
            bind.Click+=delegate{BindPortal(selected(),changed=>{
                var next=data.entries.ToList();next[list.SelectedIndex]=changed;commit(next,list.SelectedIndex,false);
            });};
            go.Click+=delegate{FollowPortal(selected(),hint);};
            if(!parts[1].Contains(":") || parts[1].EndsWith(":ground"))TerrainControls(panel,parts[0],section,x,y,z);
            int initial=bridge==null?-1:data.entries.FindIndex(v=>v.id==bridge.arrival);
            render(initial>=0?initial:data.entries.Count>0?0:-1);showPortal();
            if(!parts[1].Contains(":") || parts[1].EndsWith(":ground"))SkyControls(panel,data,markers,sky=>{
                var old=data.sky;
                try{data.sky=sky;data.Save(file,previous);}
                catch(Exception ex){data.sky=old;hint.Text=ex.GetBaseException().Message;return;}
                previous=WorldObjects.Digest(file);UpdateSky();hint.Text=WL("Окружение сохранено.","Environment saved.");recordEdit();
            });
            RowActions.Bind(list,focus,clone,events,remove,undo);
            PlayControls(panel,side,data,markers,()=>new Point3D(number(x),number(y),number(z)),hint);
            if(initial>=0){
                var timer=new System.Windows.Threading.DispatcherTimer{Interval=TimeSpan.FromMilliseconds(100)};
                timer.Tick+=delegate{if(model.Content!=null){timer.Stop();center();}else if(pending==null)timer.Stop();};
                window.Closed+=delegate{timer.Stop();};timer.Start();
            }
        }
    }
}

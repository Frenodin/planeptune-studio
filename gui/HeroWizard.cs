#pragma warning disable 0649
using System;
using System.IO;
using System.Linq;
using System.Reflection;
using System.Threading.Tasks;
using System.Web.Script.Serialization;
using System.Windows;
using System.Windows.Automation;
using System.Windows.Controls;
using System.Windows.Markup;
using System.Windows.Media;

namespace Svs.ModManager
{
    internal sealed partial class GameEditor
    {
        private async Task ImportRebirth(Window owner,string folder,int game,string person,object options){
            var draft=await Task.Run(()=>json.Deserialize<PlayableWizard.Project>(
                Backend("hero-rebirth",null,input:json.Serialize(new{folder=folder,game=game,person=person,options=options}))));
            await ShowHeroWizard(owner,catalog.records.First(r=>r.kind=="hero" && r.id==1),draft);
        }
        private async void HeroWizard(Window owner,CatalogRecord selected){
            try { await ShowHeroWizard(owner,selected,null); }
            catch(Exception e){Message(e.GetBaseException().Message,null,true);}
        }
        private async Task ShowHeroWizard(Window owner,CatalogRecord selected,PlayableWizard.Project draft){
            if(selected==null || selected.kind!="hero" || catalog==null || busy)return;
            Working(true);
            try{
                var docs=await Task.Run(()=>json.Deserialize<PlayableWizard.Listing>(Backend("hero-list",null)));
                var prototypes=catalog.records.Where(r=>r.kind=="hero" && r.id<=8).OrderBy(r=>r.id).ToArray();
                var wizard=new PlayableWizard(owner,docs,prototypes,selected,
                    (exportHero,doc)=>Task.Run(()=>json.Deserialize<PlayableWizard.Result>(
                        Backend(exportHero?"hero-export":"hero-save",null,input:json.Serialize(doc)))),
                    (verb,data)=>Backend(verb,null,input:json.Serialize(data)),
                    (view,record)=>ModelPreview.Show(view,python,Path.Combine(Path.GetDirectoryName(script),"model_preview.py"),game,record,catalog.records),draft);
                wizard.Show();
            }
            finally{Working(false);}
        }
    }

    internal sealed partial class PlayableWizard
    {
        public class Grant {
            public int source,target,kind,unlock,level;
            public string name;
            public double[] power;
        }
        public class Skipped {public int source;public string name,reason;}
        public class Progression {
            public int game,owner,level,sourceOwner;
            public long[][] levels;
            public string SourceName(){return game==19?"Unlimited":game==18?"SvS Switch":"Game Maker";}
            public System.Collections.Generic.Dictionary<string,int> stats;
            public System.Collections.Generic.Dictionary<string,string> paths;
            public Grant[] skills;
            public Skipped[] skipped;
        }
        Progression progressData;
        public class FitRecipe {
            public int game;
            public string player,slot,path,sha;
            public CrossGame.FittedPart[] items;
            public bool Matches(Project p){
                var rig=slot=="normal"?p.normalRig:slot=="hdd"?p.hddRig:p.nextRig;
                return rig!=null && rig.sha==sha && items!=null && items.Length>0;
            }
        }
        FitRecipe currentFitting;
        public class Project {
            public FitRecipe fitting;
            public NextSettings nextMode;
            public Growth growth;
            public Gauges resources;
            public Tactics tactics;
            public Combat combat;
            public Progression progression;
            public int id,prototype,format=1;
            public string build="11797782",name,description,revision,metal,crystal,packageVersion;
            public bool decorateModel;
            public Rig normalRig,hddRig,nextRig;
            public Rig[] extraRigs;
            public FormLink[] formRoutes;
            public Report[] rigs;
            public System.Collections.Generic.Dictionary<string,string> media;
            public System.Collections.Generic.Dictionary<string,LipTrack> lipSync;
        }
        public class Listing {public System.Collections.Generic.Dictionary<string,long[]> experience;public Move[] attacks;public Project[] entries;public string[] categories;public string mediaFolder;}
        public class Result {
            public string revision,path,archive,packageVersion;
            public int unlocks,normal,hdd;
            public long size,totalBytes;
            public int packageCount,reused;
        }
        private Project[] saved;
        private Project imported,openingHero;
        private readonly CatalogRecord[] prototypes;
        private readonly CatalogRecord initial;
        private readonly Window view;
        private readonly Func<bool,Project,Task<Result>> write;
        private bool updating,inProgress;
        private string revision;
        private T E<T>(string id) where T:DependencyObject{return (T)view.FindName(id);}
        private TextBox Input(string id){return E<TextBox>(id);}
        private TextBlock Label(string id){return E<TextBlock>(id);}
        private Button Btn(string id){return E<Button>(id);}
        private ComboBox Projects {get{return E<ComboBox>("HeroProjects");}}
        private ComboBox HeroBase {get{return E<ComboBox>("HeroBase");}}
        private CheckBox Decorate {get{return E<CheckBox>("DecorateHero");}}
        private TextBlock Status {get{return Label("HeroStatus");}}
        private static string D(string ru,string en){return EditorText.English?en:ru;}
        private void Field(string label,string control,string ru,string en){
            Label(label+"Label").Text=D(ru,en);
            AutomationProperties.SetName(E<FrameworkElement>(control),D(ru,en));
        }
        public PlayableWizard(Window owner,Listing records,CatalogRecord[] sources,CatalogRecord selected,
            Func<bool,Project,Task<Result>> save, Func<string,object,string> backend, Action<Window,CatalogRecord> preview, Project draft=null){
            imported=draft;
            saved=records.entries;prototypes=sources;initial=selected;write=save;
            using(var stream=Assembly.GetExecutingAssembly().GetManifestResourceStream("HeroWizard.xaml"))view=(Window)XamlReader.Load(stream);
            view.Owner=owner;EditorText.Apply(view);
            view.MaxWidth=SystemParameters.WorkArea.Width;view.MaxHeight=SystemParameters.WorkArea.Height;
            view.Title=Label("HeroHeading").Text=D("Мастер игрового персонажа","Playable character wizard");
            Btn("HeroBack").Content=D("← Назад","← Back");
            Btn("HeroWrite").Content=D("Сохранить","Save");
            Btn("HeroPublish").Content=D("Экспорт .svsmod","Export .svsmod");
            Btn("HeroView").Content=D("Прототип в 3D","View prototype in 3D");
            Btn("HeroView").Click+=delegate {preview(view,prototypes[HeroBase.SelectedIndex]);};
            EditActions.Attach(view,Btn("HeroWrite"),Status);
            Btn("HeroRevert").Click+=delegate {if(!inProgress && openingHero!=null)PopulateHero(openingHero);};
            Btn("HeroWrite").Click+=delegate {Save(false);};
            Btn("HeroPublish").Click+=delegate {Save(true);};
            view.Closing+=delegate(object sender,System.ComponentModel.CancelEventArgs e){e.Cancel=inProgress;};
            Field("Project","HeroProjects","Проект героя","Hero project");
            Field("Base","HeroBase","Прототип","Prototype");
            Field("Name","PlayableName","Имя","Name");
            Field("Id","PlayableId","ID · 15–99","ID · 15–99");
            Field("PackageVersion","HeroVersion","Версия мода","Mod version");
            Input("HeroVersion").ToolTip=D(
                "Оставьте поле пустым для автоматической версии по содержимому. Для публикации укажите свой номер, например 1.0.2. Меняйте его при каждом обновлении.",
                "Leave blank for a version based on the content. To publish, enter a release number such as 1.0.2. Update it each time you release a change.");
            Label("AutoVersion").Text=D("Авто","Auto");
            Field("Description","PlayableDescription","Описание","Description");
            Field("Crystal","HeroCrystal","Кристаллы","Crystals");
            Field("Metal","HeroMetal","Отделка","Trim");
            Decorate.Content=D("Украшения и палитра SDK","SDK ornaments and palette");
            Decorate.Checked+=delegate {E<FrameworkElement>("HeroColors").IsEnabled=true;};
            Decorate.Unchecked+=delegate {E<FrameworkElement>("HeroColors").IsEnabled=false;};
            Label("HeroNotes").Text=D("Герой появится в резерве при входе на карту. Для загрузки сохранения с ним оставьте пакет героя и его зависимости включёнными. Перед экспортом проверьте, что ID свободен в других модах.",
                "The hero joins the reserve on entering a map. Keep the hero package and its dependencies enabled when loading a save with this character. Check other mods for ID conflicts before exporting.");
            foreach(var kind in new[]{"Crystal","Metal"}){
                string key=kind;
                Input("Hero"+key).TextChanged+=delegate{
                    string text=Input("Hero"+key).Text.Trim().TrimStart('#');
                    E<Border>(key+"Preview").Background=text.Length==6 && text.All(Uri.IsHexDigit)?
                        new SolidColorBrush((Color)ColorConverter.ConvertFromString("#"+text)):Brushes.Transparent;
                };
            }
            HeroBase.ItemsSource=prototypes.Select(p=>p.Name+"  #"+p.id).ToArray();
            SetupGrowth(records);SetupTactics();SetupCombat(records);
            HeroBase.SelectionChanged+=delegate {ShowSource();OpenCombat(null);OpenGrowth(null,null);};
            Projects.SelectionChanged+=delegate{if(!updating)SelectProject();};
            SetupForms(backend);
            SetupMedia(records);
            Refresh(0);SelectProject();
            if(draft!=null)Status.Text=draft.progression!=null?
                D("Проверьте таблицу изучения импортированных навыков.","Review imported skill unlock levels."):new[]{draft.normalRig,draft.hddRig,draft.nextRig}.Any(r=>r!=null && !String.IsNullOrEmpty(r.motion))?
                D("Движение импортировано. Ctrl+M на карте после установки мода.","Motion imported. Ctrl+M on the field after installation."):
                D("Модели импортированы. Движения и навыки из SvS.","Models imported. Motion and skills from SvS.");
        }
        private void ShowSource(){
            if(HeroBase.SelectedIndex<0)return;
            var p=prototypes[HeroBase.SelectedIndex];
            E<Image>("HeroPicture").Source=p.Image;
            if(progressData!=null){
                Label("HeroSummary").Text=p.Name+"  #"+p.id+"\n"+progressData.SourceName()+" · "+D("Уровень ","Level ")+progressData.level+"\n"+
                    String.Join("  ",progressData.stats.Select(k=>k.Key.ToUpperInvariant()+" "+k.Value));
                return;
            }
            Label("HeroSummary").Text=p.Name+"  #"+p.id+"\n"+p.modelKey+"\n\n"+
                D("Обе формы, характеристики, начальная экипировка и рост берутся из прототипа. Навыки открываются по копии его таблицы.",
                  "Both forms, attributes, starting equipment and growth come from the prototype. Skills use a copy of its unlock table.");
        }
        private void Refresh(int id){
            updating=true;
            Projects.ItemsSource=new[]{D("+ Новый герой","+ New hero")}.Concat(saved.Select(p=>p.name+"  #"+p.id)).ToArray();
            Projects.SelectedIndex=Array.FindIndex(saved,p=>p.id==id)+1;
            updating=false;
        }
        private void SelectProject(){
            int i=Projects.SelectedIndex-1;
            int id=Enumerable.Range(15,85).FirstOrDefault(n=>!saved.Any(item=>item.id==n));
            var p=i<0?new Project{id=id,prototype=initial.id<=8?initial.id:1,name="",description="",
                decorateModel=true,metal="C6D9FF",crystal="86EAF7"}:saved[i];
            if(i<0 && imported!=null){p=imported;imported=null;}
            PopulateHero(p);
        }
        private void PopulateHero(Project value){
            int i=Projects.SelectedIndex-1;
            openingHero=value;
            var serializer=new JavaScriptSerializer {MaxJsonLength=Int32.MaxValue};
            var p=serializer.Deserialize<Project>(serializer.Serialize(value));
            EditActions.Feedback(Status,false);
            revision=p.revision;
            currentFitting=p.fitting!=null && p.fitting.Matches(p)?p.fitting:null;
            var parts=E<TextBlock>("FittedItems");
            parts.Visibility=currentFitting==null?Visibility.Collapsed:Visibility.Visible;
            if(currentFitting!=null)parts.Text=D("Сохранённый комплект · ","Saved outfit · ")+currentFitting.slot+"\n"+
                String.Join("\n",currentFitting.items.Select(item=>item.title+"  #"+item.id));
            OpenForms(p);
            OpenMedia(p);
            progressData=p.progression;
            var details=E<Expander>("DonorLevels");
            details.Visibility=progressData==null?Visibility.Collapsed:Visibility.Visible;
            HeroBase.IsEnabled=progressData==null;
            if(progressData!=null){
                details.Header=progressData.SourceName()+" · "+D("Навыки и EXE","Skills and EXE")+" ("+progressData.skills.Length+")";
                Input("DonorReport").Text=(progressData.levels==null?"":D("99 уровней · боевые параметры навыков из SvS. Без совпадения сохраняется штатный набор.\n","99 levels · native SvS skill parameters. Unmatched slots keep defaults.\n"))+String.Join("\n",progressData.skills.OrderBy(g=>g.level).Select(g=>
                    D("Ур. ","Lv. ")+g.level+"   #"+g.source+" → #"+g.target+(g.kind==4?" EXE  ":"  ")+g.name))+
                    "\n"+D("Пропущено","Skipped")+"\n"+String.Join("\n",progressData.skipped.Select(r=>"#"+r.source+"  "+
                    (r.reason=="type"?D("Другой тип","Different type"):r.reason=="unlock"?D("Нет уровня изучения","No unlock"):
                     r.reason=="power"?D("Разные параметры","Parameter mismatch"):D("Нет точного соответствия","No unique match"))));
            }
            var moveReport=new System.Text.StringBuilder();
            var sets=new[]{p.normalRig,p.hddRig,p.nextRig}.Concat(p.extraRigs??new Rig[0]).ToArray();
            for(int j=0;j<sets.Length;j++){
                var rig=sets[j];
                if(rig==null || rig.moves==null)continue;
                moveReport.AppendLine(j==0?D("Обычная","Base"):j==1?"HDD":SlotTitle(j-2));
                foreach(var move in rig.moves){
                    object clip;
                    string assigned=move.TryGetValue("clip",out clip)?clip.ToString():
                        Convert.ToBoolean(move["unlocked"])?D("Движение SvS","SvS motion"):D("Не изучается","Not granted");
                    moveReport.AppendLine("#"+move["skill"]+" · "+move["action"]+" ← "+assigned+"   ·   "+
                        D("Ур. ","Lv. ")+move["level"]+"   ·   "+D("Параметры ","Stats ")+
                        (move["parameters"].ToString()=="matched"?D("совпали","matched"):"SvS"));
                }
            }
            if(moveReport.Length>0){
                details.Visibility=Visibility.Visible;
                if(progressData==null)details.Header=D("Наборы движений и замены SvS","Move sets and SvS defaults");
                Input("DonorReport").Text=moveReport.ToString()+(progressData==null?"":"\n"+Input("DonorReport").Text);
                HeroBase.IsEnabled=false;
            }
            HeroBase.SelectedIndex=Array.FindIndex(prototypes,r=>r.id==p.prototype);
            OpenGrowth(p.growth,p.resources);OpenTactics(p.tactics);OpenCombat(p.combat);
            ShowSource();
            Input("PlayableId").Text=p.id>0?p.id.ToString():"";Input("PlayableId").IsReadOnly=i>=0;
            Input("HeroVersion").Text=p.packageVersion??"";
            Input("PlayableName").Text=p.name;Input("PlayableDescription").Text=p.description;
            Decorate.IsChecked=p.decorateModel;E<FrameworkElement>("HeroColors").IsEnabled=p.decorateModel;
            Input("HeroMetal").Text="#"+p.metal;Input("HeroCrystal").Text="#"+p.crystal;
            Status.Text=i<0 && initial.id>8?D("У гостя нет отдельной формы HDD. Выберите прототип.","Guests have no separate HDD form. Choose a prototype."):
                D("Изменения попадут в проект при сохранении или экспорте.","Save or export to write this project.");
            Input("HeroFile").Text="";
        }
        private async void Save(bool export){
            if(inProgress)return;
            try{
                int id;
                if(!Int32.TryParse(Input("PlayableId").Text,out id) || id<15 || id>99 || HeroBase.SelectedIndex<0)
                    throw new FormatException(D("Выберите прототип и ID от 15 до 99.","Choose a prototype and ID from 15 to 99."));
                var p=new Project{growth=ReadGrowth(),resources=ReadGauges(),tactics=ReadTactics(),combat=ReadCombat(),progression=progressData,id=id,prototype=prototypes[HeroBase.SelectedIndex].id,name=Input("PlayableName").Text.Trim(),
                    description=Input("PlayableDescription").Text.Trim(),decorateModel=Decorate.IsChecked==true,
                    crystal=Input("HeroCrystal").Text.Trim().TrimStart('#').ToUpperInvariant(),
                    metal=Input("HeroMetal").Text.Trim().TrimStart('#').ToUpperInvariant(),revision=revision};
                SaveForms(p);
                p.packageVersion=Input("HeroVersion").Text.Trim();
                if(currentFitting!=null && currentFitting.Matches(p))p.fitting=currentFitting;
                p.media=new System.Collections.Generic.Dictionary<string,string>(media);
                p.lipSync=lipTracks;
                EditActions.Feedback(Status,false);
                inProgress=true;view.IsEnabled=false;Status.Text=D("Проверка данных…","Checking data…");
                var result=await write(export,p);
                revision=p.revision=result.revision;
                if(p.fitting==null){currentFitting=null;E<TextBlock>("FittedItems").Visibility=Visibility.Collapsed;}
                saved=saved.Where(x=>x.id!=p.id).Concat(new[]{p}).OrderBy(x=>x.id).ToArray();
                openingHero=p;Refresh(p.id);Input("PlayableId").IsReadOnly=true;
                Input("HeroFile").Text=result.archive??result.path;
                Status.Text=(export?D("Экспортирован","Exported"):D("Сохранён","Saved"))+" #"+p.id+" · "+result.normal+" / "+result.hdd+
                    (export ? " · v"+result.packageVersion+D(" · файлов "," · files ")+result.packageCount+" · "+ModDisplay.Size(result.totalBytes)+D(" · без пересборки "," · reused ")+result.reused :
                        D(" · правил изучения "," · unlocks ")+result.unlocks);
            }catch(Exception e){EditActions.Feedback(Status,true);Status.Text=e.GetBaseException().Message;}
            finally{inProgress=false;view.IsEnabled=true;}
        }
        public void Show(){view.ShowDialog();}
    }
}

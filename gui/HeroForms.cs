#pragma warning disable 0649
using System;
using System.IO;
using System.Linq;
using System.Collections.Generic;
using System.Threading;
using System.Threading.Tasks;
using System.Web.Script.Serialization;
using System.Windows;
using System.Windows.Controls;
using System.Windows.Media.Media3D;

namespace Svs.ModManager {
    internal sealed partial class PlayableWizard {
        public class NextSettings {
            public int duration=20,recharge=40,attack=125,defense=115;
        }
        void NextPanel(){
            var enable=E<CheckBox>("NextEnabled");
            enable.Content=D("Боевая трансформация NEXT","NEXT battle transformation");
            Action refresh=()=>E<StackPanel>("NextOptions").Visibility=enable.IsChecked==true?Visibility.Visible:Visibility.Collapsed;
            enable.Checked+=delegate{refresh();};
            enable.Unchecked+=delegate{refresh();};
            refresh();
            Label("NextDurationLabel").Text=D("Действие, с","Duration, s");
            Label("NextRechargeLabel").Text=D("Перезарядка, с","Recharge, s");
            Label("NextAttackLabel").Text=D("STR и INT, %","STR and INT, %");
            Label("NextDefenseLabel").Text=D("VIT и MEN, %","VIT and MEN, %");
        }
        int NextValue(string field){
            int value;
            if(!Int32.TryParse(Input("Next"+field).Text,out value))
                throw new FormatException("NEXT · "+Label("Next"+field+"Label").Text);
            return value;
        }
        public class Rig {public Timeline timeline;public Dictionary<string,int[]> joints,painted;public Dictionary<string,int> physics;public Dictionary<string,string> colors;public Dictionary<string,int> shape;public string sha,address,motion; public Dictionary<string,object> attack; public double scale=1;public Dictionary<string,object>[] moves;}
        public class Part {public string address; public int bones,skins;}
        public class Compatibility {public int vertices,triangles;public string[] joints;}
        public class Report {public Dictionary<string,Compatibility> compatibility;public string sha; public Part[] models; public int textures,materials,clips;public long size,added;}
        private class Choice {
            public string empty; public Report info;
            public Part part;
            public override string ToString(){return info==null?empty:
                part.address.Substring(7)+" · "+info.sha.Substring(0,6);}
        }
        private Func<string,object,string> run;
        private List<Report> rigs=new List<Report>();
        private string[] slots={"Normal","Hdd","Next"};
        private ComboBox Picker(string key){return E<ComboBox>(key+"Rig");}
        private ModelVisual3D displayed=new ModelVisual3D();
        private PerspectiveCamera eye=new PerspectiveCamera{FieldOfView=38,NearPlaneDistance=.002,FarPlaneDistance=500};
        private Point3D center;
        private double angle,tilt,distance;
        private void Orbit(){
            var dir=new Vector3D(Math.Sin(angle)*Math.Cos(tilt),Math.Sin(tilt),Math.Cos(angle)*Math.Cos(tilt));
            eye.Position=center+distance*dir;eye.LookDirection=-dir;
        }
        private void SetupForms(Func<string,object,string> backend){
            run=backend;
            E<TabItem>("HeroGeneral").Header=D("Персонаж","Character");
            E<TabItem>("HeroModels").Header=D("Модели и формы","Models and forms");
            Label("RigTitle").Text=D("Импорт 3D-модели","Import 3D model");
            Btn("FromBlender").Content=D("Мастер импорта из Blender…","Blender import wizard…");
            Btn("FromBlender").Click+=delegate{OpenBlenderHero();};
            Label("RigHint").Text=D("AssetBundle для Unity 2021.2 · Windows x64. Нужен скелет Character1. Текстуры и анимации должны быть внутри пакета.",
                "Unity 2021.2 Windows x64 AssetBundle. Requires a Character1 skeleton. Include textures and animations inside the bundle.");
            Btn("ChooseRig").Click+=delegate{
                var dialog=new Microsoft.Win32.OpenFileDialog{Filter="AssetBundle|*.bundle;*.unity3d;*.assetbundle|*.*|*.*"};
                if(dialog.ShowDialog(view)==true)Input("RigPath").Text=dialog.FileName;
            };
            Btn("ImportRig").Content=D("Импортировать пакет","Import bundle");
            Btn("ImportRig").Click+=delegate{Import();};
            Field("NormalRig","NormalRig","Обычная форма","Normal form");
            Field("HddRig","HddRig","Форма HDD","HDD form");
            Field("NextRig","NextRig","Форма NEXT","NEXT form");
            SetupCycle();
            NextPanel();
            Label("NextHint").Text=D("Ctrl+N — следующая форма, Ctrl+Shift+N — возврат. Без настройки переходов формы идут по списку от HDD. Усиление действует только для NEXT.","Ctrl+N advances, Ctrl+Shift+N returns. Without custom routes, forms cycle from HDD in list order. Only NEXT grants a bonus.");
            foreach(string k in slots){
                string key=k;
                Label(k+"Percent").Text=D("Масштаб, %   ","Scale, %   ");
                Btn("View"+key).Content=D("В 3D","View in 3D");
                Btn("View"+key).Click+=delegate{PreviewRig(key);};
                Picker(k).SelectionChanged+=delegate{Changed(key);};
            }
            var stage=E<Border>("RigStage");
            var vp=E<Viewport3D>("RigViewport");
            vp.Camera=eye;vp.Children.Add(displayed);StudioControls(vp);PaletteControls();
            var point=new Point();
            stage.MouseLeftButtonDown+=(s,e)=>{if(e.GetPosition(stage).Y<78 || displayed.Content==null)return;point=e.GetPosition(stage);stage.CaptureMouse();};
            stage.MouseLeftButtonUp+=delegate{stage.ReleaseMouseCapture();};
            stage.MouseMove+=(s,e)=>{
                if(!stage.IsMouseCaptured)return;
                var next=e.GetPosition(stage);
                angle-=(next.X-point.X)*.012;tilt=Math.Max(-1.48,Math.Min(1.48,tilt+(next.Y-point.Y)*.012));
                point=next;Orbit();
            };
            stage.MouseWheel+=(s,e)=>{distance=Math.Min(200,Math.Max(.02,distance*Math.Pow(.88,e.Delta/120.0)));Orbit();};
        }
        private void Changed(string key){
            var choice=Picker(key).SelectedItem as Choice;
            bool custom=choice!=null && choice.info!=null;
            Btn("View"+key).IsEnabled=custom || key!="Next";Input(key+"Scale").IsEnabled=custom;
            if(!custom)Input(key+"Scale").Text="100";
            var lines=new List<string>();
            foreach(string k in slots){
                var item=Picker(k).SelectedItem as Choice;
                if(item==null || item.info==null)continue;
                var report=item.info;
                Compatibility result;
                string checks="";
                if(report.compatibility!=null && report.compatibility.TryGetValue(item.part.address,out result)){
                    checks="\n"+D("Проверено для SvS","Checked for SvS")+" · "+result.vertices+D(" вершин · "," vertices · ")+
                        result.triangles+D(" треугольников"," triangles");
                }
                bool hasMotion=motions.ContainsKey(k+report.sha+"|"+item.part.address);
                lines.Add((k=="Normal"?D("Обычная","Normal"):k=="Next"?"NEXT":"HDD")+" · "+item.part.bones+D(" костей · "," bones · ")+
                    report.textures+D(" текстур · "," textures · ")+report.materials+D(" материалов\n"," materials\n")+
                    (hasMotion?D("Движение из игры-источника","Imported motion"):report.clips>0?report.clips+D(" анимаций в пакете"," clips in bundle"):D("Движения прототипа","Prototype motion"))+checks);
            }
            Label("RigInfo").Text=String.Join("\n\n",lines);
            if(E<TabItem>("HeroModels").IsVisible && formMenu.SelectedIndex==Array.IndexOf(slots,key))PreviewRig(key);
        }
        private void OpenForms(Project p){
            studioVersion++;activeForm=null;displayed.Content=studioFloor.Content=null;
            motions.Clear();moveSets.Clear();shapes.Clear();paints.Clear();springs.Clear();bindings.Clear();weights.Clear();
            rigs=(p.rigs??new Report[0]).Concat(saved.SelectMany(project=>project.rigs??new Report[0]))
                .GroupBy(report=>report.sha).Select(group=>group.First()).ToList();
            Label("RigSources").Text=D("Библиотека проектов · ","Project library · ")+rigs.Sum(r=>r.models.Length)+D(" моделей"," models");
            Input("RigPath").Text="";
            OpenCycle(p);
            var mode=p.nextMode??new NextSettings();
            E<CheckBox>("NextEnabled").IsChecked=p.nextMode!=null;
            Input("NextDuration").Text=mode.duration.ToString();
            Input("NextRecharge").Text=mode.recharge.ToString();
            Input("NextAttack").Text=mode.attack.ToString();
            Input("NextDefense").Text=mode.defense.ToString();
            FillChoices("Normal",p.normalRig);FillChoices("Hdd",p.hddRig);FillChoices("Next",p.nextRig);
        }
        readonly Dictionary<string,Rig> motions=new Dictionary<string,Rig>();
        readonly Dictionary<string,Dictionary<string,object>[]> moveSets=new Dictionary<string,Dictionary<string,object>[]>();
        private void FillChoices(string key,Rig active){
            if(active!=null && active.moves!=null)moveSets[key+active.sha+"|"+active.address]=active.moves;
            if(active!=null && active.painted!=null)weights[key+active.sha+"|"+active.address]=new Dictionary<string,int[]>(active.painted);
            if(active!=null && active.joints!=null)bindings[key+active.sha+"|"+active.address]=new Dictionary<string,int[]>(active.joints);
            if(active!=null && active.physics!=null)springs[key+active.sha+"|"+active.address]=new Dictionary<string,int>(active.physics);
            if(active!=null && active.colors!=null)paints[key+active.sha+"|"+active.address]=new Dictionary<string,string>(active.colors);
            if(active!=null && active.shape!=null)shapes[key+active.sha+"|"+active.address]=new Dictionary<string,int>(active.shape);
            if(active!=null && !String.IsNullOrEmpty(active.motion))motions[key+active.sha+"|"+active.address]=active;
            var choices=new[]{new Choice{empty=key=="Next"?D("Без NEXT","No NEXT"):D("Из прототипа","From prototype")}}.Concat(rigs.SelectMany(i=>i.models.Select(m=>new Choice{info=i,part=m}))).ToArray();
            Picker(key).ItemsSource=choices;
            Picker(key).SelectedIndex=active==null?0:Array.FindIndex(choices,c=>c.info!=null && c.info.sha==active.sha && c.part.address==active.address);
            Input(key+"Scale").Text=(active==null?100:Math.Round(active.scale*100)).ToString();
        }
        private Rig ReadRig(string key){
            var c=Picker(key).SelectedItem as Choice;
            if(c==null)throw new FormatException(D("Выберите модель формы.","Select a form model."));
            if(c.info==null)return null;
            int value;
            if(!int.TryParse(Input(key+"Scale").Text,out value) || value<10 || value>400)
                throw new FormatException(D("Масштаб от 10 до 400%.","Scale must be 10–400%."));
            Rig clip;
            motions.TryGetValue(key+c.info.sha+"|"+c.part.address,out clip);
            Dictionary<string,int> shape;
            shapes.TryGetValue(key+c.info.sha+"|"+c.part.address,out shape);
            Dictionary<string,string> colors;
            paints.TryGetValue(key+c.info.sha+"|"+c.part.address,out colors);
            Dictionary<string,int> physics;
            springs.TryGetValue(key+c.info.sha+"|"+c.part.address,out physics);
            Dictionary<string,int[]> joints;
            bindings.TryGetValue(key+c.info.sha+"|"+c.part.address,out joints);
            Dictionary<string,int[]> painted;
            weights.TryGetValue(key+c.info.sha+"|"+c.part.address,out painted);
            Dictionary<string,object>[] moves;
            moveSets.TryGetValue(key+c.info.sha+"|"+c.part.address,out moves);
            return new Rig{moves=moves,joints=joints,painted=painted,physics=physics==null?null:new Dictionary<string,int>(physics),colors=colors==null?null:new Dictionary<string,string>(colors),shape=shape==null?null:new Dictionary<string,int>(shape),address=c.part.address,sha=c.info.sha,scale=value/100.0,motion=clip==null?null:clip.motion,timeline=clip==null?null:clip.timeline,attack=clip==null?null:clip.attack};
        }
        private void SaveForms(Project p){
            p.normalRig=ReadRig("Normal");p.hddRig=ReadRig("Hdd");
            StoreCycle();
            p.nextRig=cycle[0];
            if(E<CheckBox>("NextEnabled").IsChecked==true)
                p.nextMode=new NextSettings{duration=NextValue("Duration"),recharge=NextValue("Recharge"),
                    attack=NextValue("Attack"),defense=NextValue("Defense")};
            p.extraRigs=cycle.Skip(1).ToArray();
            if(p.extraRigs.Any(r=>r==null))throw new FormatException(D("Назначьте модель каждой добавленной форме.","Assign models to all extra forms."));
            if(p.extraRigs.Length>0 && E<CheckBox>("RouteEnabled").IsChecked==true){
                CheckLinks(p.normalRig!=null,p.hddRig!=null,p.nextRig!=null);
                p.formRoutes=links.ToArray();
            }
            p.rigs=rigs.Where(i=>(p.normalRig!=null && i.sha==p.normalRig.sha)||(p.hddRig!=null && i.sha==p.hddRig.sha)||cycle.Any(r=>r!=null && r.sha==i.sha)).ToArray();
        }
        private async void Import(){
            if(inProgress)return;
            try{
                var normal=ReadRig("Normal");var hdd=ReadRig("Hdd");var next=ReadRig("Next");
                string path=Input("RigPath").Text.Trim().Trim('"');
                inProgress=true;view.IsEnabled=false;Status.Text=D("Проверка скелетов…","Checking rigs…");
                var info=await Task.Run(()=>new JavaScriptSerializer().Deserialize<Report>(run("hero-import",new{path=path})));
                if(!rigs.Any(i=>i.sha==info.sha))rigs.Add(info);
                Func<int,Rig> part=i=>new Rig{sha=info.sha,address=info.models[i].address};
                FillChoices("Normal",normal??part(0));
                FillChoices("Hdd",hdd??(info.models.Length==2?part(1):null));
                FillChoices("Next",next);
                Status.Text=D("Добавлено ","Added ")+info.added+D(" байт · моделей "," bytes · models ")+info.models.Length;
            }catch(Exception e){Status.Text=e.GetBaseException().Message;}
            finally{view.IsEnabled=true;inProgress=false;}
        }
        readonly Dictionary<string,Dictionary<string,int>> shapes=new Dictionary<string,Dictionary<string,int>>();
        readonly Dictionary<string,Slider> shapeSliders=new Dictionary<string,Slider>();
        string editingShape;
        void SetShape(string key){
            var choice=Picker(key).SelectedItem as Choice;
            editingShape=null;
            bool canEdit=choice!=null && choice.info!=null;
            E<Expander>("ShapePanel").IsEnabled=canEdit;
            string id=canEdit?key+choice.info.sha+"|"+choice.part.address:null;
            Dictionary<string,int> data=null;
            if(canEdit)shapes.TryGetValue(id,out data);
            foreach(var pair in shapeSliders){
                int value;pair.Value.Value=data!=null && data.TryGetValue(pair.Key,out value)?value:100;
            }
            E<Expander>("PhysicsPanel").IsEnabled=canEdit;
            data=null;
            if(canEdit)springs.TryGetValue(id,out data);
            foreach(var pair in springSliders){
                int value;pair.Value.Value=data!=null && data.TryGetValue(pair.Key,out value)?value:0;
            }
            Btn("EditSkeleton").IsEnabled=canEdit;
            Btn("EditTimeline").IsEnabled=canEdit && motions.ContainsKey(id);
            editingShape=id;
            SetPalette(id);
        }
        readonly Dictionary<string,Dictionary<string,int>> springs=new Dictionary<string,Dictionary<string,int>>();
        readonly Dictionary<string,Slider> springSliders=new Dictionary<string,Slider>();
        void SpringControls(){
            var host=E<StackPanel>("PhysicsTools");
            E<Expander>("PhysicsPanel").Header=D("Физика в игре","In-game physics");
            foreach(var k in new[]{"hair","cloth","trim"}){
                string key=k;
                string name=k=="hair"?D("Волосы","Hair"):k=="cloth"?D("Одежда","Clothing"):D("Аксессуары","Accessories");
                var label=new TextBlock{Text=name+" · 0%",Margin=new Thickness(0,6,0,1)};
                var slider=new Slider{Minimum=0,Maximum=100,TickFrequency=1,IsSnapToTickEnabled=true,Value=0};
                System.Windows.Automation.AutomationProperties.SetName(slider,name);
                host.Children.Add(label);host.Children.Add(slider);springSliders.Add(key,slider);
                slider.ValueChanged+=delegate{
                    int val=(int)Math.Round(slider.Value);label.Text=name+" · "+val+"%";
                    if(editingShape==null)return;
                    if(!springs.ContainsKey(editingShape))springs.Add(editingShape,new Dictionary<string,int>());
                    if(val==0)springs[editingShape].Remove(key);else springs[editingShape][key]=val;
                };
            }
            host.Children.Add(new TextBlock{TextWrapping=TextWrapping.Wrap,Text=D(
                "0% отключает колебания. Для цепочек костей FPB и DPB. Виден результат в игре.",
                "0% disables motion. For FPB and DPB chains. Visible in game.")});
        }
        void ShapeControls(){
            SpringControls();
            Btn("EditTimeline").Content=D("Шкала анимации…","Motion timeline…");
            Btn("EditTimeline").Click+=delegate{try{EditTimeline();}catch(Exception ex){Status.Text=ex.GetBaseException().Message;}};
            Btn("EditSkeleton").Content=D("Скелет и привязка…","Skeleton and weights…");
            Btn("EditSkeleton").Click+=delegate{EditJoints();};
            var host=E<StackPanel>("ShapeTools");
            E<Expander>("ShapePanel").Header=D("Лицо и пропорции","Face and proportions");
            var keys=new[]{"face","hair","eyes","spacing","waist","legs","shoulders"};
            var labels=EditorText.English?new[]{"Face width","Hair length","Eye size","Eye spacing","Waist","Leg depth","Shoulders"}:
                new[]{"Ширина лица","Длина волос","Размер глаз","Расстояние между глазами","Талия","Толщина ног","Ширина плеч"};
            int[] lows={90,90,80,90,85,85,90},highs={110,115,120,110,115,115,110};
            for(int i=0;i<keys.Length;i++){
                string key=keys[i],name=labels[i];
                var label=new TextBlock{Text=name+" · 100%",Margin=new Thickness(0,6,0,1)};
                var slider=new Slider{Minimum=lows[i],Maximum=highs[i],TickFrequency=1,IsSnapToTickEnabled=true,Value=100};
                System.Windows.Automation.AutomationProperties.SetName(slider,name);
                host.Children.Add(label);host.Children.Add(slider);shapeSliders.Add(key,slider);
                slider.ValueChanged+=delegate{
                    int val=(int)Math.Round(slider.Value);label.Text=name+" · "+val+"%";
                    if(editingShape==null)return;
                    if(!shapes.ContainsKey(editingShape))shapes.Add(editingShape,new Dictionary<string,int>());
                    if(val==100)shapes[editingShape].Remove(key);else shapes[editingShape][key]=val;
                    Label("RigCaption").Text=D("Для просмотра нажмите «Обновить».","Click Update to preview.");
                };
            }
            var buttons=new WrapPanel();
            var update=new Button{Content=D("Обновить","Update"),Margin=new Thickness(0,4,5,4)};
            var reset=new Button{Content=D("Сбросить","Reset"),Margin=new Thickness(0,4,5,4)};
            buttons.Children.Add(update);buttons.Children.Add(reset);host.Children.Add(buttons);
            update.Click+=delegate{PreviewRig(slots[formMenu.SelectedIndex]);};
            reset.Click+=delegate{foreach(var slider in shapeSliders.Values)slider.Value=100;PreviewRig(slots[formMenu.SelectedIndex]);};
            host.Children.Add(new TextBlock{TextWrapping=TextWrapping.Wrap,Text=D("Для импортированной формы. Доступность зависит от материалов и костей.","For imported forms. Requires matching materials and bones.")});
        }
        readonly ModelVisual3D studioFloor=new ModelVisual3D();
        string activeForm;
        bool changingSize;
        int studioVersion;
        ComboBox formMenu{get{return E<ComboBox>("StudioForm");}}
        Slider sizeControl{get{return E<Slider>("StudioSize");}}
        void StudioControls(Viewport3D viewport){
            viewport.Children.Insert(1,studioFloor);ShapeControls();
            formMenu.ItemsSource=new[]{D("Обычная","Normal"),"HDD","NEXT"};
            formMenu.SelectedIndex=0;
            formMenu.SelectionChanged+=delegate{if(formMenu.SelectedIndex>=0)PreviewRig(slots[formMenu.SelectedIndex]);};
            E<TabItem>("HeroModels").IsVisibleChanged+=delegate{
                if(E<TabItem>("HeroModels").IsVisible && formMenu.SelectedIndex>=0)PreviewRig(slots[formMenu.SelectedIndex]);
            };
            Btn("StudioFront").Content=D("Спереди","Front");
            Btn("StudioSide").Content=D("Сбоку","Side");
            Btn("StudioBack").Content=D("Сзади","Back");
            Btn("StudioFit").Content=D("Вписать","Fit");
            Btn("StudioFront").Click+=delegate{angle=0;tilt=.03;Orbit();};
            Btn("StudioSide").Click+=delegate{angle=Math.PI/2;tilt=.03;Orbit();};
            Btn("StudioBack").Click+=delegate{angle=Math.PI;tilt=.03;Orbit();};
            Btn("StudioFit").Click+=delegate{if(displayed.Content!=null)ResizeStudio(true);};
            foreach(string k in slots){
                string key=k;
                Input(key+"Scale").TextChanged+=delegate{if(key==activeForm)ResizeStudio(false);};
            }
            sizeControl.ValueChanged+=delegate{
                if(!changingSize && activeForm!=null && sizeControl.IsEnabled)
                    Input(activeForm+"Scale").Text=Math.Round(sizeControl.Value).ToString();
            };
            view.Closed+=delegate{studioVersion++;};
        }
        void ResizeStudio(bool fit){
            if(activeForm==null || displayed.Content==null)return;
            int percent;
            if(!int.TryParse(Input(activeForm+"Scale").Text,out percent) || percent<10 || percent>400)return;
            changingSize=true;sizeControl.Value=percent;changingSize=false;
            double scale=percent*.01;
            var b=displayed.Content.Bounds;
            var pose=new Matrix3D();pose.SetIdentity();
            pose.Translate(new Vector3D(-b.X-b.SizeX/2,-b.Y,-b.Z-b.SizeZ/2));
            pose.Scale(new Vector3D(scale,scale,scale));
            displayed.Transform=new MatrixTransform3D(pose);
            center=new Point3D(0,b.SizeY*.5*scale,0);
            Label("StudioPercent").Text=percent+" %";
            Label("RigCaption").Text=D("Высота ","Height ")+(b.SizeY*scale).ToString("F2")+D(" м   ·   ЛКМ · вращать   Колесо · приблизить"," m   ·   Drag to rotate   Scroll to zoom");
            if(fit){
                var vp=E<Viewport3D>("RigViewport");
                var scaled=displayed.Transform.TransformBounds(b);
                studioFloor.Content=ModelPreview.Platform(scaled);
                distance=Math.Max(.05,Math.Max(b.SizeX,b.SizeY*Math.Max(1,vp.ActualWidth)/Math.Max(1,vp.ActualHeight-155))*1.78+b.SizeZ*.5)*scale;
                tilt=.07;angle=0;
            }
            Orbit();
        }
        private async void PreviewRig(string key){
            int index=Array.IndexOf(slots,key);
            if(formMenu.SelectedIndex!=index){formMenu.SelectedIndex=index;return;}
            int generation=++studioVersion;
            activeForm=null;displayed.Content=studioFloor.Content=null;sizeControl.IsEnabled=false;
            Label("StudioPercent").Text="";
            try{
                SetShape(key);
                var rig=ReadRig(key);
                if(rig==null && key=="Next"){
                    Label("RigCaption").Text=D("Назначьте модель NEXT слева.","Assign a NEXT model on the left.");return;
                }
                if(HeroBase.SelectedIndex<0)return;
                int prototype=prototypes[HeroBase.SelectedIndex].id;
                object request=rig==null?(object)new{prototype=prototype,form=key.ToLowerInvariant()}:rig;
                Label("RigCaption").Text=D("Загрузка модели…","Loading model…");
                await Task.Delay(170);
                if(generation!=studioVersion)return;
                var model=await Task.Run(()=>ModelPreview.ReadPacked(run("hero-preview",request),CancellationToken.None,null));
                if(generation!=studioVersion)return;
                activeForm=key;
                displayed.Content=model;
                sizeControl.IsEnabled=rig!=null;
                ResizeStudio(true);
                if(!inProgress)Status.Text=(rig==null?"SvS #"+prototype+" · "+key:rig.address)+" · "+Label("StudioPercent").Text.Replace(" ","");
            }catch(Exception e){if(generation==studioVersion)Label("RigCaption").Text=e.GetBaseException().Message;}
        }
    }
}

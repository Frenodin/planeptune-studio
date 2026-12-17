using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.Globalization;
using System.IO;
using System.Linq;
using System.Text;
using System.Threading;
using System.Threading.Tasks;
using System.Web.Script.Serialization;
using System.Windows;
using System.Windows.Automation;
using System.Windows.Controls;
using System.Windows.Media;
using System.Windows.Media.Media3D;

namespace Svs.ModManager
{
    internal sealed partial class ModelPreview
    {
        private sealed class LookTarget {
            public int hero {get;set;}
            public int attachment {get;set;}
            public string form {get;set;}
            public string model {get;set;}
            public string prefab {get;set;}
            public string skeleton {get;set;}
        }
        private sealed class LookEdit {
            public string tint,ink,symbol;
            public double back,front;
            public LookGlow glow {get;set;}
            public string mode {get;set;}
            public string slot {get;set;}
            public string socket {get;set;}
            public string sha {get;set;}
            public string address {get;set;}
            public double[] offset,rotation,scale;
            public object Wire() {
                if(mode=="hide")return new {mode,slot};
                if(mode=="style"){
                    if(slot=="face")return new {mode,slot,tint,symbol,ink};
                    return new {mode,slot,tint,front,back};
                }
                if(glow!=null)return new {mode,slot,socket,address,offset,rotation,scale,glow};
                if(sha==null)return new {mode,slot,socket,address,offset,rotation,scale};
                return new {mode,slot,socket,address,offset,rotation,scale,sha};
            }
        }
        private sealed class LookMark {
            public string slot {get;set;}
            public string clip {get;set;}
            public string note {get;set;}
            public double seconds;
            public double[] camera;
            public override string ToString(){return slot+" · "+clip+" "+seconds.ToString("0.00")+" · "+note;}
        }
        private sealed class LookDocument {
            public int format {get;set;}
            public string id {get;set;}
            public string ru {get;set;}
            public string en {get;set;}
            public string build {get;set;}
            public LookTarget target {get;set;}
            public List<LookEdit> parts {get;set;}
            public List<LookMark> marks {get;set;}
            public Planeptune.Looks.Transition transition {get;set;}
            public object Wire(){
                if(transition!=null)return new {format,id,ru,en,build,target,marks,parts=parts.Select(p=>p.Wire()).ToArray(),transition};
                return new {format,id,ru,en,build,target,marks,parts=parts.Select(p=>p.Wire()).ToArray()};
            }
        }
        private sealed class LookSlot {
            public string pair {get;set;}
            public int side {get;set;}
            public string bone {get;set;}
            public double[] rest {get;set;}
            public string slot {get;set;}
            public string parent {get;set;}
            public string asset {get;set;}
            public override string ToString(){
                if(slot=="body")return L("Тело и нагрудник","Body and chestplate");
                if(slot=="face")return L("Лицо","Face");
                if(slot=="hair")return L("Волосы","Hair");
                return KitName(slot,side);
            }
        }
        private sealed class LookResource {
            internal string[] masks;
            public string sha {get;set;}
            public string address {get;set;}
            public int size {get;set;}
            public int materials {get;set;}
            public int textures {get;set;}
            public SceneData scene {get;set;}
            internal Model3DGroup geometry;
        }
        private sealed class LookProbe {
            public string address {get;set;}
            public string sha {get;set;}
            public string[] missing {get;set;}
            public int total {get;set;}
        }
        private sealed class LookReply {
            public HairRig hairRig {get;set;}
            public string destination {get;set;}
            public Processor[] processors {get;set;}
            public string[] issues {get;set;}
            public LookProbe probe {get;set;}
            public int[] candidates {get;set;}
            public LookDocument data {get;set;}
            public LookSlot[] slots {get;set;}
            public LookResource[] resources {get;set;}
            public string revision {get;set;}
            public string path {get;set;}
        }
        private static string L(string ru,string en){return EditorText.English?en:ru;}
        private LookDocument lookDoc;
        private LookSlot[] lookSlots;
        private readonly List<LookResource> lookAssets=new List<LookResource>();
        private readonly List<string> lookHistory=new List<string>();
        private int lookIndex,lookGeneration;
        private string lookRevision,lookSaved;
        private Autosave lookDraft;
        private bool fillingLook;
        private Model3DGroup lookPose;
        private TranslateTransform3D lookLeft,lookRight;
        private readonly List<Action> lookUpdates=new List<Action>();
        private ComboBox lookSlot,lookMode,lookView,lookMarks;
        private TextBox lookSocket,lookRu,lookEn,lookNote;
        private TextBox[] lookVectors;
        private TextBlock lookOriginal,lookBudget;
        private Button lookImport,lookApply;
        private string LookKey {get{return EditorRuntime.Active==null?"":Path.GetFileName(EditorRuntime.Active);}}
        private string DraftKey {get{return "look-"+lookDoc.id;}}
        private string LookJson(){return Autosave.Json().Serialize(lookDoc.Wire());}

        private void InitializeLooks(){
            if(sourceReader!=null)return;
            var forms=UI<Button>("BattleForms");
            if(record.kind=="hero" && record.id>=1 && record.id<=8){
                forms.Content=L("Боевые формы…","Battle forms…");
                forms.Visibility=Visibility.Visible;
                forms.Click+=delegate{OpenBattleForms(forms);};
            }
            lookDraft=new Autosave(window,msg=>status.Text=msg);
            UI<Button>("LookStart").Click+=delegate{
                if(!FittingHdd){
                    var hdd=variants.Items.OfType<GameAsset>().FirstOrDefault(v=>v.role=="hdd");
                    if(hdd==null)return;
                    showProcessors=true;variants.SelectedItem=hdd;return;
                }
                if(!showProcessors){showProcessors=true;LoadSelected();return;}
                OpenLook("hdd-"+record.id);
            };
            UI<TextBlock>("LookTitle").Text=L("Облик HDD","HDD look");
            UI<Button>("LookBack").Click+=delegate{CloseLook(); RefreshLookStart();};
            var save=UI<Button>("LookSave");
            save.Content=L("Сохранить","Save");
            save.Click+=delegate{SaveLook();};
            var undo=UI<Button>("LookUndo");var redo=UI<Button>("LookRedo");
            undo.ToolTip=L("Отменить","Undo");redo.ToolTip=L("Повторить","Redo");
            AutomationProperties.SetName(undo,(string)undo.ToolTip);
            AutomationProperties.SetName(redo,(string)redo.ToolTip);
            undo.Click+=delegate{TravelLook(-1);};
            redo.Click+=delegate{TravelLook(1);};
            window.Closed+=delegate{lookGeneration++;};
        }

        private void RefreshLookStart(){
            if(lookDraft==null)return;
            var button=UI<Button>("LookStart");
            bool available=variants.Items.OfType<GameAsset>().Any(v=>v.role=="hdd");
            button.IsEnabled=displayedOutfit!=null && available;
            button.Content=!available?L("Нет отдельной формы HDD","No separate HDD form"):
                !FittingHdd?L("Перейти к форме HDD","Switch to HDD"):
                !showProcessors?L("Показать детали HDD","Show HDD parts"):L("Создать или открыть облик","Create or open look");
        }

        private void CloseLook(){
            if(lookDraft==null)return;
            lookGeneration++;
            lookDraft.Flush();
            if(studioLights!=null){studioLights.Content=originalLights;studioLights=null;originalLights=null;}
            if(lookPose!=null)model.Content=lookPose;
            lookPose=null;lookDoc=null;lookLeft=lookRight=null;
            headRig=null;portrait=false;
            lookUpdates.Clear();lookHistory.Clear();lookAssets.Clear();
            UI<StackPanel>("LookFields").Children.Clear();
            UI<DockPanel>("FitMain").Visibility=Visibility.Visible;
            UI<DockPanel>("LookPanel").Visibility=Visibility.Collapsed;
            UI<DockPanel>("LookPanel").IsEnabled=true;
            UI<Button>("LookStart").IsEnabled=false;
            Frame();
        }

        private T WorkspaceReply<T>(object request){
            var json=new JavaScriptSerializer{MaxJsonLength=Int32.MaxValue};
            var info=EditorRuntime.Command(python,Path.Combine(Path.GetDirectoryName(script),"editor.py"),
                "workspace --game "+StatusScreen.Argument(game),true);
            using(var process=Process.Start(info)){
                var output=process.StandardOutput.ReadToEndAsync();var error=process.StandardError.ReadToEndAsync();
                using(var input=process.StandardInput.BaseStream){
                    byte[] data=Encoding.UTF8.GetBytes(json.Serialize(request));
                    input.Write(data,0,data.Length);
                }
                process.WaitForExit();
                var result=output.GetAwaiter().GetResult();var reason=error.GetAwaiter().GetResult();
                if(process.ExitCode!=0)throw new InvalidDataException(reason.Trim());
                return json.Deserialize<T>(result);
            }
        }
        private LookReply LookRequest(object request){
            var reply=WorkspaceReply<LookReply>(request);
            foreach(var res in reply.resources){
                res.masks=res.scene.meshes.SelectMany(m=>m.parts.Select(p=>p.emission)).ToArray();
                res.geometry=CreateModel(res.scene,CancellationToken.None);
                res.scene=null;
            }
            return reply;
        }

        private void LookNotice(string message){
            var notice=UI<TextBlock>("LookNotice");
            notice.Text=message;notice.ToolTip=message;
            if(lookDoc==null)status.Text=message;
            else status.Text=record.Name+" · "+lookDoc.target.model+" · "+lookDoc.id;
        }

        private async void OpenLook(string id){
            if(lookDoc!=null){CloseLook();RefreshLookStart();}
            int generation=++lookGeneration;
            var req=new {cmd="look-open",key=LookKey,hero=record.id,prefab=displayedOutfit.body,form="HDD",id};
            var button=UI<Button>("LookStart");
            button.IsEnabled=false;
            status.Text=L("Проверяем крепления…","Checking mounts…");
            try{
                var result=await Task.Run(()=>LookRequest(req));
                if(generation!=lookGeneration)return;
                foreach(var slot in result.slots.Where(s=>s.slot.StartsWith("LOC_T"))){
                    var mount=Mount(slot.slot);
                    if(mount==null || mount.parent!=slot.parent || mount.asset!=slot.asset ||
                        mount.meshCount==0 || mount.mountMatrix==null)
                        throw new InvalidDataException(slot.slot+" · "+L("Нет совместимой детали.","No compatible part."));
                }
                lookDoc=result.data;lookSlots=result.slots;lookRevision=result.revision;
                headRig=result.hairRig;
                lookSaved=LookJson();
                lookAssets.AddRange(result.resources);
                lookHistory.Add(lookSaved);lookIndex=0;
                lookPose=(Model3DGroup)model.Content;
                BuildLookFields(result.candidates);
                UI<DockPanel>("FitMain").Visibility=Visibility.Collapsed;
                UI<DockPanel>("LookPanel").Visibility=Visibility.Visible;
                UpdateLookPanel("LOC_T01");
                LookNotice(result.revision==null?L("Новый облик","New look"):L("Облик открыт","Look opened"));
                var file=Autosave.FileFor(DraftKey);
                if(File.Exists(file)){
                    var draft=Autosave.Json().Deserialize<LookReply>(File.ReadAllText(file));
                    if(draft.revision!=lookRevision)throw new InvalidDataException(L("Проект изменился. Черновик сохранён отдельно.","Project changed. Draft retained separately."));
                    var restore=new {cmd="look-check",req.key,req.hero,req.prefab,req.form,id,data=draft.data.Wire()};
                    UI<DockPanel>("LookPanel").IsEnabled=false;
                    var recovered=await Task.Run(()=>LookRequest(restore));
                    if(generation!=lookGeneration)return;
                    lookAssets.AddRange(recovered.resources);
                    lookDoc=recovered.data;
                    CommitLook("LOC_T01");
                    LookNotice(L("Черновик восстановлен. Отмена вернёт сохранённый вид.","Draft recovered. Undo restores the saved look."));
                }
            }catch(Exception e){
                if(generation==lookGeneration){LookNotice(e.Message);if(lookDoc!=null && lookSlot==null) CloseLook();}
            }finally{
                if(generation==lookGeneration){button.IsEnabled=true;UI<DockPanel>("LookPanel").IsEnabled=true;}
            }
        }

        private async void SaveLook(){
            if(lookDoc==null || !ApplyLook())return;
            int generation=lookGeneration;
            var req=new {cmd="look-save",key=LookKey,hero=record.id,prefab=displayedOutfit.body,form="HDD",
                lookDoc.id,expected=lookRevision,data=lookDoc.Wire()};
            var panel=UI<DockPanel>("LookPanel");
            panel.IsEnabled=false;
            try{
                var result=await Task.Run(()=>LookRequest(req));
                if(generation!=lookGeneration)return;
                lookSaved=LookJson();lookRevision=result.revision;
                lookDraft.Clear(DraftKey);
                LookNotice(L("Сохранено · ","Saved · ")+Path.GetFileName(result.path));
            }catch(Exception e){if(generation==lookGeneration)LookNotice(e.Message);}
            finally{if(generation==lookGeneration)panel.IsEnabled=true;}
        }

        private TControl LookControl<TControl>(Panel panel,TControl control,string key) where TControl:FrameworkElement {
            control.Margin=new Thickness(0,2,4,3);
            AutomationProperties.SetAutomationId(control,key);
            panel.Children.Add(control);
            return control;
        }
        private Button LookButton(Panel panel,string title,string key,Action action){
            var b=LookControl(panel,new Button{Content=title,Padding=new Thickness(7,3,7,3)},key);
            b.Click+=delegate{action();};return b;
        }
        private TextBlock LookLabel(Panel panel,string title){
            var text=new TextBlock{Text=title,TextWrapping=TextWrapping.Wrap,FontSize=12,Margin=new Thickness(0,5,0,1)};
            text.SetResourceReference(TextBlock.ForegroundProperty,"Muted");
            panel.Children.Add(text);return text;
        }
        private void BuildLookFields(int[] candidates){
            var panel=UI<StackPanel>("LookFields");
            var target=lookDoc.target;
            LookLabel(panel,target.model+"  ·  DbAttach #"+target.attachment).ToolTip=target.prefab+"\nSHA-256 · "+target.skeleton;
            var files=new DockPanel{LastChildFill=true};panel.Children.Add(files);
            var ids=new ComboBox{IsEditable=true,Text=lookDoc.id};
            foreach(var file in Directory.Exists(Path.Combine(EditorRuntime.Projects,"Looks")) ?
                Directory.GetFiles(Path.Combine(EditorRuntime.Projects,"Looks"),"*.svslook.json"):new string[0])
                ids.Items.Add(Path.GetFileName(file).Split('.')[0]);
            var open=LookButton(files,L("Открыть / +","Open / +"),"LookOpen",()=>OpenLook(ids.Text.Trim()));
            DockPanel.SetDock(open,Dock.Right);
            LookControl(files,ids,"LookId");
            LookLabel(panel,L("Названия · RU / EN","Names · RU / EN"));
            lookRu=LookControl(panel,new TextBox{MaxLength=80},"LookRu");
            lookEn=LookControl(panel,new TextBox{MaxLength=80},"LookEn");
            lookView=LookControl(panel,new ComboBox{ItemsSource=new[]{L("Оригинал","Original"),L("Облик","Look"),L("Рядом","Side by side")},SelectedIndex=1},"LookCompare");
            lookView.SelectionChanged+=delegate{if(!fillingLook)RenderLook(lookPose);};
            BuildLighting(panel);
            var views=new WrapPanel();panel.Children.Add(views);
            LookButton(views,L("Спина","Back"),"LookRear",()=>LookAngle(180,5,1));
            LookButton(views,L("Профиль","Side"),"LookSide",()=>LookAngle(90,0,1));
            LookButton(views,L("Спереди","Front"),"LookFront",()=>LookAngle(0,2,1.15));
            LookButton(views,L("Портрет","Portrait"),"LookPortrait",delegate{
                lookView.SelectedIndex=1;LookAngle(0,0,1);portrait=true;Frame();
            });
            var sets=new WrapPanel();panel.Children.Add(sets);
            LookButton(sets,L("Комплект «Призма»","Prism set"),"LookKit",()=>ApplyKit(true));
            LookButton(sets,L("Сбросить всё","Reset all"),"LookResetKit",()=>ApplyKit(false));
            LookButton(panel,L("Библиотека процессоров…","Processor library…"),"LookLibrary",OpenProcessorLibrary);
            transitionButton=LookButton(panel,"","LookTransition",EditTransition);
            LookLabel(panel,L("Деталь и действие","Part and action"));
            lookSlot=LookControl(panel,new ComboBox{ItemsSource=lookSlots},"LookSlot");
            lookSlot.SelectionChanged+=delegate{if(!fillingLook)FillLookPart();};
            lookOriginal=LookLabel(panel,"");
            lookMode=LookControl(panel,new ComboBox{ItemsSource=new[]{
                L("Оставить","Keep"),L("Скрыть","Hide"),L("Переместить штатную","Adjust stock part"),
                L("Заменить · кристалл","Replace · crystal"),L("Заменить · AssetBundle","Replace · AssetBundle"),
                L("Заменить · Призма","Replace · Prism"),
                L("Деталь другой героини","Another hero's part")}},"LookMode");
            lookMode.SelectionChanged+=delegate{
                if(fillingLook)return;
                lookVectors[1].Text=lookMode.SelectedIndex==3?"0.15":"0";
                FillGlow(null);
                EnableLookPart();
            };
            lookImport=LookButton(panel,L("Импорт детали…","Import part…"),"LookImport",ImportLook);
            BuildHeadFields(panel);
            panel.Children.Add(mountFields=new StackPanel());
            LookLabel(mountFields,L("Крепление","Mount"));
            lookSocket=LookControl(mountFields,new TextBox{MaxLength=32},"LookSocket");
            lookVectors=new TextBox[9];
            string[] labels={L("Смещение, м","Offset, m"),L("Поворот, °","Rotation, °"),L("Масштаб","Scale")};
            for(int i=0;i<3;i++){
                LookLabel(mountFields,labels[i]+" · X / Y / Z");
                var row=new System.Windows.Controls.Primitives.UniformGrid{Rows=1,Columns=3};
                mountFields.Children.Add(row);
                for(int j=0;j<3;j++){
                    int k=3*i+j;
                    lookVectors[k]=LookControl(row,new TextBox{MinWidth=30},"LookValue"+k);
                    AutomationProperties.SetName(lookVectors[k],labels[i]+" "+"XYZ"[j]);
                }
            }
            BuildGlow(mountFields);
            lookApply=LookButton(panel,L("Применить к детали","Apply to part"),"LookApply",()=>ApplyLook());
            lookMirror=LookButton(panel,L("Отразить на вторую сторону","Mirror to paired side"),"LookMirror",MirrorLook);
            lookBudget=LookLabel(panel,"");
            LookLabel(panel,L("Замечания к кадру","Frame notes"));
            lookNote=LookControl(panel,new TextBox{MaxLength=200},"LookNote");
            LookButton(panel,L("Запомнить кадр и ракурс","Bookmark frame and view"),"LookAddNote",AddLookMark);
            lookMarks=LookControl(panel,new ComboBox(),"LookMarks");
            var actions=new WrapPanel();panel.Children.Add(actions);
            LookButton(actions,L("К кадру","Go to frame"),"LookGo",GoLookMark);
            LookButton(actions,L("Удалить","Remove"),"LookDelete",delegate{
                if(lookMarks.SelectedIndex<0)return;
                lookDoc.marks.RemoveAt(lookMarks.SelectedIndex);CommitLook(SelectedLook.slot);
            });
            if(candidates==null || candidates.Length==0)
                LookLabel(panel,L("У штатной модели нет NEXT. Для проверки сохраните героя с NEXT и этим прототипом в проекте.",
                    "No stock NEXT model. Save a NEXT hero with this prototype in the project to check mounts."));
            else{
                LookLabel(panel,L("NEXT · ID героя в проекте","NEXT · Project hero ID"));
                var idsNext=LookControl(panel,new ComboBox{ItemsSource=candidates,SelectedIndex=0},"LookNextId");
                var report=new TextBlock{TextWrapping=TextWrapping.Wrap,FontSize=12};
                LookButton(panel,L("Проверить крепления NEXT","Check NEXT mounts"),"LookNext",
                    ()=>ProbeNext((int)idsNext.SelectedItem,report));
                LookControl(panel,report,"LookNextReport");
            }
        }

        private async void ProbeNext(int number,TextBlock report){
            var req=new {cmd="look-next",key=LookKey,hero=record.id,prefab=displayedOutfit.body,form="HDD",lookDoc.id,number};
            int generation=lookGeneration;
            UI<DockPanel>("LookPanel").IsEnabled=false;
            try{
                var result=(await Task.Run(()=>LookRequest(req))).probe;
                if(generation!=lookGeneration)return;
                report.Text="NEXT #"+number+" · "+(result.total-result.missing.Length)+" / "+result.total+"\n"+
                    (result.missing.Length==0?L("Точки совпадают. Нужна проверка движения.","Mounts match. Verify motion."):
                     L("Нет совпадения · ","No match · ")+String.Join(", ",result.missing));
                report.ToolTip=result.address+"\n"+result.sha;
                report.BringIntoView();
                LookNotice(report.Text.Split('\n')[0]);
            }catch(Exception e){if(generation==lookGeneration)LookNotice(e.Message);}
            finally{if(generation==lookGeneration)UI<DockPanel>("LookPanel").IsEnabled=true;}
        }

        private LookSlot SelectedLook {get{return (LookSlot)lookSlot.SelectedItem;}}
        private LookResource lookPending;
        private void FillLookPart(){
            var s=SelectedLook;if(s==null)return;
            fillingLook=true;
            var edit=lookDoc.parts.FirstOrDefault(e=>e.slot==s.slot);
            lookPending=edit==null?null:lookAssets.FirstOrDefault(a=>a.sha==edit.sha && a.address==edit.address);
            lookOriginal.Text=Path.GetFileNameWithoutExtension(s.asset)+" · "+s.parent.Split('/').Reverse().Skip(1).FirstOrDefault();
            lookOriginal.ToolTip=s.parent+"\n"+s.asset;
            bool borrowed=lookPending!=null && lookPending.sha==null;
            if(borrowed){
                var refParts=lookPending.address.Split('/');
                lookOriginal.Text+="  ←  #"+refParts[1]+" · "+refParts[3];
                lookOriginal.ToolTip+="\n"+lookPending.address;
            }
            FillHead(s.slot,edit);
            lookMode.SelectedIndex=edit==null?0:edit.mode=="hide"?1:edit.mode=="style"?2:edit.address=="stock"?2:edit.address=="marker.diamond"?3:edit.address=="studio.prism"?5:borrowed?6:4;
            lookSocket.Text=edit==null || edit.socket==null?s.slot:edit.socket;
            FillGlow(edit==null?null:edit.glow);
            var values=edit==null || edit.offset==null?new double[]{0,0,0,0,0,0,1,1,1}:
                edit.offset.Concat(edit.rotation).Concat(edit.scale).ToArray();
            for(int i=0;i<9;i++)lookVectors[i].Text=values[i].ToString("R",CultureInfo.InvariantCulture);
            fillingLook=false;
            EnableLookPart();
        }

        private void EnableLookPart(){
            int mode=lookMode.SelectedIndex;
            bool mount=SelectedLook.slot.StartsWith("LOC_T");
            bool gloves=SelectedLook.slot.StartsWith("glove");
            bool head=SelectedLook.slot=="hair" || SelectedLook.slot=="face";
            headFields.Visibility=head && mode==2?Visibility.Visible:Visibility.Collapsed;
            mountFields.Visibility=head?Visibility.Collapsed:Visibility.Visible;
            lookMirror.Visibility=SelectedLook.pair!=null?Visibility.Visible:Visibility.Collapsed;
            lookImport.Visibility=(mount || gloves) && mode==4?Visibility.Visible:Visibility.Collapsed;
            lookImport.ToolTip=lookPending==null?null:lookPending.address+"\n"+lookPending.sha;
            lookSocket.IsEnabled=mount && mode>=2 && mode!=6;
            foreach(var text in lookVectors)text.IsEnabled=(mount || SelectedLook.bone!=null) && mode>=2;
            lookApply.IsEnabled=mode==6 ? mount && lookPending!=null && lookPending.sha==null :
                mode==0 || mount || (gloves && mode>=3) ||
                (SelectedLook.slot=="body" && mode==5 && SelectedLook.bone!=null) ||
                (head && (mode==1 || mode==2));
            if(mode==6 && !lookApply.IsEnabled)LookNotice(L("Выберите деталь в библиотеке процессоров.","Select a part in the processor library."));
            else if(!lookApply.IsEnabled)LookNotice(L("Действие недоступно для этой детали.","Action unavailable for this part."));
        }

        private void UpdateLookPanel(string slot){
            fillingLook=true;
            lookRu.Text=lookDoc.ru;lookEn.Text=lookDoc.en;
            transitionButton.Content=L("Превращение HDD","HDD transition")+
                (lookDoc.transition==null?"…":" · "+lookDoc.transition.ms+L(" мс"," ms"));
            lookSlot.SelectedItem=lookSlots.FirstOrDefault(s=>s.slot==slot)??lookSlots.First();
            lookMarks.ItemsSource=lookDoc.marks.ToArray();
            lookMarks.SelectedIndex=lookDoc.marks.Count-1;
            fillingLook=false;
            FillLookPart();
            UI<Button>("LookUndo").IsEnabled=lookIndex>0;
            UI<Button>("LookRedo").IsEnabled=lookIndex<lookHistory.Count-1;
            var resources=lookAssets.Where(a=>a.sha!=null && lookDoc.parts.Any(e=>e.sha==a.sha)).GroupBy(a=>a.sha).Select(g=>g.First()).ToList();
            lookBudget.Text=L("Изменено ","Changed ")+lookDoc.parts.Count+" / "+lookSlots.Length+
                " · "+resources.Sum(a=>(long)a.size).ToString("N0")+" B · "+resources.Sum(a=>a.materials)+L(" мат."," mat.")+
                " · "+resources.Sum(a=>a.textures)+L(" текст."," tex.");
            lookBudget.ToolTip=String.Join("\n",resources.Select(a=>a.address+" · "+a.sha));
            RenderLook(lookPose);
        }

        private void CommitLook(string slot){
            var text=LookJson();
            if(text!=lookHistory[lookIndex]){
                lookHistory.RemoveRange(lookIndex+1,lookHistory.Count-lookIndex-1);
                lookHistory.Add(text);
                if(lookHistory.Count>101)lookHistory.RemoveAt(0);
                lookIndex=lookHistory.Count-1;
            }
            DraftLook();UpdateLookPanel(slot);
        }
        private void DraftLook(){
            if(LookJson()==lookSaved)lookDraft.Clear(DraftKey);
            else lookDraft.Schedule(DraftKey,Autosave.Json().Serialize(new {revision=lookRevision,data=lookDoc.Wire()}));
        }
        private void TravelLook(int step){
            if(lookIndex+step<0 || lookIndex+step>=lookHistory.Count)return;
            lookIndex+=step;
            lookDoc=Autosave.Json().Deserialize<LookDocument>(lookHistory[lookIndex]);
            DraftLook();UpdateLookPanel(SelectedLook.slot);
            LookNotice(L("Правка ","Edit ")+lookIndex+" / "+(lookHistory.Count-1));
        }
        private bool LookError(Control control,string message){
            LookNotice(SelectedLook.slot+" · "+message);control.BringIntoView();control.Focus();
            var field=control as TextBox;if(field!=null)field.SelectAll();return false;
        }
        private bool ApplyLook(){
            var slot=SelectedLook.slot;
            if(!lookApply.IsEnabled)return LookError(lookMode,L("Выберите совместимое действие.","Choose a compatible action."));
            int mode=lookMode.SelectedIndex;
            if(String.IsNullOrWhiteSpace(lookRu.Text))return LookError(lookRu,"RU");
            if(mode==0 && glowMask.SelectedIndex>0)mode=2;
            if(String.IsNullOrWhiteSpace(lookEn.Text))return LookError(lookEn,"EN");
            LookEdit edit=null;
            if(mode==1)edit=new LookEdit{slot=slot,mode="hide"};
            if(mode==2 && (slot=="hair" || slot=="face")){
                edit=new LookEdit{slot=slot,mode="style"};
                if(!ReadHead(edit))return false;
            }else if(mode>=2){
                var socket=SelectedLook.bone==null && mode!=6?lookSocket.Text.Trim():slot;
                if(SelectedLook.bone==null && (!lookSlots.Any(s=>s.slot==socket) || Mount(socket)==null))
                    return LookError(lookSocket,L("Крепление не найдено · ","Unknown socket · ")+socket);
                if(mode==4 && (lookPending==null || lookPending.sha==null))return LookError(lookImport,L("Импортируйте деталь.","Import a part."));
                var v=new double[9];
                for(int i=0;i<9;i++){
                    double lo=i<3?-5:i<6?-360:.01,hi=i<3?5:i<6?360:10;
                    if(!Double.TryParse(lookVectors[i].Text.Replace(',','.'),NumberStyles.Float,CultureInfo.InvariantCulture,out v[i]) ||
                        !(v[i]>=lo && v[i]<=hi))return LookError(lookVectors[i],lo+" … "+hi);
                }
                edit=new LookEdit{slot=slot,mode="replace",socket=socket,address=mode==2?"stock":mode==3?"marker.diamond":mode==5?"studio.prism":lookPending.address,
                    sha=mode==4?lookPending.sha:null,offset=v.Take(3).ToArray(),rotation=v.Skip(3).Take(3).ToArray(),scale=v.Skip(6).ToArray()};
                if(!ApplyGlow(edit))return false;
            }
            lookDoc.ru=lookRu.Text;lookDoc.en=lookEn.Text;
            lookDoc.parts.RemoveAll(e=>e.slot==slot);
            if(edit!=null)lookDoc.parts.Add(edit);
            lookDoc.parts.Sort((x,y)=>String.CompareOrdinal(x.slot,y.slot));
            CommitLook(slot);
            LookNotice(L("Применено · ","Applied · ")+slot);
            return true;
        }

        private async void ImportLook(){
            var dialog=new Microsoft.Win32.OpenFileDialog{Filter="AssetBundle|*.bundle;*.unity3d|*|*.*"};
            if(dialog.ShowDialog(window)!=true)return;
            int generation=lookGeneration;
            var req=new {cmd="look-import",key=LookKey,path=dialog.FileName};
            var panel=UI<DockPanel>("LookPanel");
            panel.IsEnabled=false;
            try{
                var reply=await Task.Run(()=>LookRequest(req));
                if(generation!=lookGeneration)return;
                lookPending=reply.resources.Single();lookAssets.Add(lookPending);
                ApplyLook();
            }catch(Exception e){if(generation==lookGeneration)LookNotice(e.Message);}
            finally{if(generation==lookGeneration)panel.IsEnabled=true;}
        }

        private void LookAngle(double angle,double tilt,double scale){
            portrait=false;
            UI<CheckBox>("Spin").IsChecked=false;
            yaw.Value=angle;pitch=tilt;zoom.Value=scale;Frame();
        }
        private void AddLookMark(){
            if(String.IsNullOrWhiteSpace(lookNote.Text) || lookDoc.marks.Count>=256){
                LookError(lookNote,L("Введите замечание · до 256 меток.","Enter a note · up to 256 marks."));return;
            }
            PauseMotion();
            if(!ApplyLook())return;
            var clip=clips.SelectedItem as MotionClip;
            lookDoc.marks.Add(new LookMark{slot=SelectedLook.slot,note=lookNote.Text,
                clip=clip!=null && clips.SelectedIndex>0?clip.Name:"",seconds=clips.SelectedIndex>0?seek.Value:0,
                camera=new double[]{yaw.Value,pitch,zoom.Value,lookView.SelectedIndex}});
            lookNote.Clear();CommitLook(SelectedLook.slot);
        }
        private void GoLookMark(){
            var m=lookMarks.SelectedItem as LookMark;
            if(m==null)return;
            PauseMotion();
            if(m.clip!=""){
                var clip=clips.Items.OfType<MotionClip>().FirstOrDefault(c=>c.Name==m.clip);
                if(clip==null || clip.Seconds<m.seconds){
                    LookNotice(L("Клип или кадр недоступен · ","Clip or frame unavailable · ")+m.clip);return;
                }
                clips.SelectedItem=clip;SetTime(m.seconds);RequestPose();
            }else if(clips.Items.Count>0)clips.SelectedIndex=0;
            lookSlot.SelectedItem=lookSlots.First(s=>s.slot==m.slot);
            lookView.SelectedIndex=(int)m.camera[3];
            LookAngle(m.camera[0],m.camera[1],m.camera[2]);
            LookNotice(m.note);
        }

        private FittedPart Mount(string slot){
            return displayedOutfit.parts.FirstOrDefault(p=>p.slot=="processor" && p.socket==slot);
        }
        private static Matrix3D SocketMatrix(FittedPart p){
            // Unity column vectors -> WPF row vectors with a mirrored X axis.
            var a=p.mountMatrix;
            return new Matrix3D(a[0],-a[4],-a[8],0,-a[1],a[5],a[9],0,-a[2],a[6],a[10],0,-a[3],a[7],a[11],1);
        }
        private static Matrix3D LocalLook(LookEdit e){
            var m=Matrix3D.Identity;
            m.Scale(new Vector3D(e.scale[0],e.scale[1],e.scale[2]));
            m.Rotate(new Quaternion(new Vector3D(0,0,1),-e.rotation[2]));
            m.Rotate(new Quaternion(new Vector3D(1,0,0),e.rotation[0]));
            m.Rotate(new Quaternion(new Vector3D(0,1,0),-e.rotation[1]));
            m.Translate(new Vector3D(-e.offset[0],e.offset[1],e.offset[2]));
            return m;
        }
        private static GeometryModel3D Crystal(){
            var mesh=new MeshGeometry3D{
                Positions=new Point3DCollection{new Point3D(0,.09,0),new Point3D(.055,0,0),new Point3D(0,0,.055),
                    new Point3D(-.055,0,0),new Point3D(0,0,-.055),new Point3D(0,-.09,0)},
                TriangleIndices=new Int32Collection{0,2,1,0,3,2,0,4,3,0,1,4,5,1,2,5,2,3,5,3,4,5,4,1}};
            var mat=new DiffuseMaterial(Brushes.Turquoise);
            return new GeometryModel3D(mesh,mat){BackMaterial=mat};
        }
        private void UpdateLookMounts(){foreach(var update in lookUpdates)update();}
        private void RenderLook(Model3DGroup pose){
            if(lookDoc==null || pose==null)return;
            lookPose=pose;lookLeft=lookRight=null;lookUpdates.Clear();
            if(lookView.SelectedIndex==0){model.Content=pose;Frame();return;}
            var output=new Model3DGroup();
            var meshes=exchangeScene.meshes;
            var first=new int[meshes.Length+1];
            for(int i=0;i<meshes.Length;i++)first[i+1]=first[i]+meshes[i].parts.Length;
            var hidden=new HashSet<int>();
            foreach(var edit in lookDoc.parts){
                var source=Mount(edit.slot);
                if(source==null){
                    var slot=lookSlots.First(s=>s.slot==edit.slot);
                    if(edit.mode=="style"){
                        for(int i=0;i<meshes.Length;i++)if(meshes[i].node=="s:"+slot.parent){
                            hidden.Add(i);
                            RenderHead(output,pose,edit,i,first[i]);
                        }
                        continue;
                    }
                    if(slot.bone!=null && edit.mode=="replace"){
                        RenderBonePart(output,pose,edit,slot);
                        if(slot.slot!="body")continue;
                        for(int i=0;i<meshes.Length;i++)if(meshes[i].node=="s:"+slot.parent)
                            for(int j=first[i];j<first[i+1];j++){
                                var original=(GeometryModel3D)pose.Children[j];
                                output.Children.Add(new GeometryModel3D(original.Geometry,original.Material){BackMaterial=original.BackMaterial});
                            }
                    }
                    string path=slot.parent;
                    for(int i=0;i<meshes.Length;i++)
                        if(meshes[i].node=="s:"+path || meshes[i].node=="m:"+path)hidden.Add(i);
                    continue;
                }
                for(int i=0;i<source.meshCount;i++)hidden.Add(source.firstMesh+i);
                if(edit.mode=="hide")continue;
                var mount=Mount(edit.socket);
                var group=new Model3DGroup();
                var local=Matrix3D.Identity;
                if(edit.address=="stock"){
                    local=SocketMatrix(source);local.Invert();
                    var masks=StockMasks(edit.slot);
                    for(int j=first[source.firstMesh];j<first[source.firstMesh+source.meshCount];j++)
                        group.Children.Add(GlowSurface((GeometryModel3D)versionModel.Children[j],masks[j-first[source.firstMesh]],VisibleGlow(edit)));
                }else if(edit.address=="studio.prism")group.Children.Add(PrismModel(lookSlots.First(s=>s.slot==edit.socket),VisibleGlow(edit)));
                else if(edit.address=="marker.diamond")group.Children.Add(Crystal());
                else {
                    var res=lookAssets.First(a=>a.sha==edit.sha && a.address==edit.address);
                    if(VisibleGlow(edit)==null)group.Children.Add(res.geometry);
                    else for(int j=0;j<res.geometry.Children.Count;j++)
                        group.Children.Add(GlowSurface((GeometryModel3D)res.geometry.Children[j],res.masks[j],edit.glow));
                }
                local.Append(LocalLook(edit));local.Append(SocketMatrix(mount));
                var transform=new MatrixTransform3D(local);group.Transform=transform;
                var anchor=pose.Children[first[mount.firstMesh]];
                lookUpdates.Add(delegate{
                    var matrix=local;
                    if(anchor.Transform!=null)matrix.Append(anchor.Transform.Value);
                    transform.Matrix=matrix;
                });
                output.Children.Add(group);
            }
            for(int i=0;i<meshes.Length;i++)if(!hidden.Contains(i))
                for(int j=first[i];j<first[i+1];j++)output.Children.Add(pose.Children[j]);
            UpdateLookMounts();
            if(lookView.SelectedIndex==2){
                lookLeft=new TranslateTransform3D();lookRight=new TranslateTransform3D();
                var original=new Model3DGroup{Transform=lookLeft};original.Children.Add(pose);
                output.Transform=lookRight;
                var both=new Model3DGroup();both.Children.Add(original);both.Children.Add(output);
                model.Content=both;
            }else model.Content=output;
            Frame();
        }
    }
}

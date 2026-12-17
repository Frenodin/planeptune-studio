using System;
using System.IO;
using HarmonyLib;
using System.Collections;
using System.Collections.Generic;
using UnityEngine;
using UnityEngine.InputSystem;

// Isolated test-client route only. No writes to the main game or its saves.
public sealed partial class DialogueAudit {
    static readonly uint[] rbTeam=EnvironmentIDs("SVS_AUDIT_REBIRTH");
    static readonly bool rbMeasure=Environment.GetEnvironmentVariable("SVS_AUDIT_RB_MEASURE")=="1";
    static readonly bool nextTrial=Environment.GetEnvironmentVariable("SVS_AUDIT_NEXT_MODE")=="1";
    static void CheckNextStats(RpgUnit actor,string phase){
        if(!nextTrial)return;
        var p=actor.GetCharaStatus().GetTotalParameter();
        Notice("rebirth.nextStats",$"phase={phase}|id={actor.GetCharaData().IdNumber}|str={p.str_}|vit={p.vit_}|int={p.int_}|men={p.men_}|time={Time.time}");
    }
    static readonly bool extraFormTrial=Environment.GetEnvironmentVariable("SVS_AUDIT_EXTRA_FORM")=="1";
    static readonly bool vii=Environment.GetEnvironmentVariable("SVS_AUDIT_VII")=="1" && rbTeam.Length==1 && rbTeam[0]==19;
    static readonly bool shg=Environment.GetEnvironmentVariable("SVS_AUDIT_SHG")=="1" && rbTeam.Length==1 && rbTeam[0]==20;
    static readonly bool gmr=Environment.GetEnvironmentVariable("SVS_AUDIT_GMR")=="1" && rbTeam.Length==1 && rbTeam[0]==21;
    static readonly bool riders=Environment.GetEnvironmentVariable("SVS_AUDIT_RIDERS")=="1" && rbTeam.Length==1 && rbTeam[0]==22;
    static readonly bool actionU=Environment.GetEnvironmentVariable("SVS_AUDIT_ACTION_U")=="1" && rbTeam.Length==1 && rbTeam[0]==23;
    static readonly bool megaTag=Environment.GetEnvironmentVariable("SVS_AUDIT_MEGATAG")=="1" && rbTeam.Length==1 && rbTeam[0]==24;
    static readonly bool ninja=Environment.GetEnvironmentVariable("SVS_AUDIT_NINJA")=="1" && rbTeam.Length==1 && rbTeam[0]==25;
    static readonly bool noireSD=Environment.GetEnvironmentVariable("SVS_AUDIT_NOIRE_SD")=="1" && rbTeam.Length==1 && rbTeam[0]==26;
    static readonly bool virtualStars=Environment.GetEnvironmentVariable("SVS_AUDIT_VIRTUAL_STARS")=="1" && rbTeam.Length==1 && rbTeam[0]==27;
    static readonly bool fourGO=Environment.GetEnvironmentVariable("SVS_AUDIT_4GO")=="1" && rbTeam.Length==1 && rbTeam[0]==28;
    static readonly bool ps3=Environment.GetEnvironmentVariable("SVS_AUDIT_PS3")=="1" && rbTeam.Length==1 && rbTeam[0]>=29 && rbTeam[0]<=33;
    static readonly bool donorTest=Environment.GetEnvironmentVariable("SVS_AUDIT_DONOR_CLIP")=="1" && rbTeam.Length==1;
    static readonly bool donorForms=Environment.GetEnvironmentVariable("SVS_AUDIT_DONOR_FORMS")=="1" && rbTeam.Length==1;
    static int donorFrames;
    static int previousFace=-1;
    static float donorDelta,donorError=360;
    static Quaternion[]? donorFirst;
    static object FieldValue(object obj,string name)=>AccessTools.Field(obj.GetType(),name).GetValue(obj)!;
    static void CheckDonorClip(RpgUnit actor,double dt){
        if(rbStep==30){NextInput(false);RbNext(31);return;}
        var root=actor.GetModelObject();
        var mounts=(IDictionary)AccessTools.Field(AccessTools.TypeByName("Planeptune.Characters.HeroSkins"),"mounts").GetValue(null)!;
        var mount=mounts[root.GetInstanceID()]??throw new InvalidOperationException("Missing donor");
        var bones=(Transform[])FieldValue(mount,"motionBones");
        var renderer=(Renderer)FieldValue(mount,"faceRenderer");
        var slot=(int)FieldValue(mount,"faceSlot");
        var material=renderer.sharedMaterials[slot];
        var face=material.GetTexture("_MainTex");
        var clip=FieldValue(FieldValue(mount,"Form"),"Clip");
        float start=(float)FieldValue(mount,"started");
        if(start<0){
            if(donorFrames==0){
                if(dt>1.5)throw new InvalidOperationException("Ctrl+M not received");
                return;
            }
            if(!RbShot("motion") || !RbShot("expression"))return;
            var restored=material==((Material)FieldValue(mount,"originalFace"));
            Notice("rebirth.clipEnd",$"frames={donorFrames}|angle={donorDelta}|error={donorError}|restored={restored}");
            if(!restored || donorDelta<.1f || donorFrames<2 || donorError>2)throw new InvalidOperationException("Invalid motion");
            ScreenCapture.CaptureScreenshot(Path.Combine(folder,"restored.png"));RbNext(32);return;
        }
        var faces=(Texture2D[])FieldValue(clip,"faces");
        int index=(int)FieldValue(mount,"faceIndex");
        if(donorFrames==0 && Environment.GetEnvironmentVariable("SVS_AUDIT_SPEECH")=="1"){
            var voice=AccessTools.TypeByName("Planeptune.Characters.HeroVoices");
            object[] args={actor,65000UL,false};
            AccessTools.Method(voice,"Play").Invoke(null,args);
            if(!(bool)args[2])throw new InvalidOperationException("Test voice");
        }
        if(index!=previousFace){
            previousFace=index;
            Notice("rebirth.faceFrame",$"index={index}|elapsed={Time.time-start}|texture={face?.GetInstanceID()}");
        }
        if(!face || index<0 || face.GetInstanceID()!=faces[index].GetInstanceID())throw new InvalidOperationException($"Face binding frame {donorFrames}, {material.name}, {face?.name}");
        var q=(Quaternion[])FieldValue(clip,"frames");
        int count=(int)FieldValue(clip,"count");
        float step=(float)FieldValue(clip,"step");
        var visual=root.transform.Find("Studio.Visual");
        var inverse=Quaternion.Inverse(visual.rotation);
        donorFirst??=new Quaternion[bones.Length];
        float t=(Time.time-start)/step;
        int closest=Math.Min(count-1,(int)t);
        float err=360;
        for(int frame=Math.Max(0,closest-(int)(Time.deltaTime/step)-2);frame<=closest;frame++){
            float total=0;
            for(int i=0;i<bones.Length;i++){
                var actual=inverse*bones[i].rotation;
                if(donorFrames==0)donorFirst[i]=actual;
                donorDelta=Math.Max(donorDelta,Quaternion.Angle(actual,donorFirst[i]));
                total+=Quaternion.Angle(q[frame*bones.Length+i],actual);
            }
            err=Math.Min(err,total/bones.Length);
        }
        donorError=Math.Min(donorError,err);
        if(donorFrames==0){
            Notice("rebirth.clip",$"bones={bones.Length}|count={count}|dt={step}|face={face.width}x{face.height}|slot={slot}");
            ScreenCapture.CaptureScreenshot(Path.Combine(folder,"expression.png"));
        }
        if(donorFrames>0 && t>=count*.35 && !donorCaptured){
            donorCaptured=true;
            ScreenCapture.CaptureScreenshot(Path.Combine(folder,"motion.png"));
        }
        donorFrames++;
    }
    static bool donorCaptured;
    static readonly bool linkTest=Environment.GetEnvironmentVariable("SVS_AUDIT_LINK")=="1";
    static readonly bool worldTest=Environment.GetEnvironmentVariable("SVS_AUDIT_WORLD")=="1";
    static bool SoloImport => worldTest || donorTest || donorForms || vii || shg || gmr || riders || actionU || megaTag || ninja || noireSD || virtualStars || fourGO || ps3;
    static Keyboard? viiKeyboard;
    static void NextInput(bool down){
        viiKeyboard??=InputSystem.AddDevice("Keyboard","SVS VII",null)?.TryCast<Keyboard>()??throw new InvalidOperationException("Keyboard");
        viiKeyboard.MakeCurrent();
        var bytes=new byte[viiKeyboard.stateBlock.alignedSizeInBytes];
        if(down)foreach(int key in worldTest?new[]{(int)(linkTest?Key.F6:Key.F7)}:donorTest?new[]{(int)Key.LeftCtrl,(int)Key.M}:new[]{(int)Key.LeftCtrl,(int)Key.N})bytes[key/8]|=(byte)(1<<(key%8));
        queue.Invoke(null,new object?[]{viiKeyboard,bytes,null});
        Notice("rebirth.input",down?(worldTest?(linkTest?"F6":"F7"):donorTest?"Ctrl+M":"Ctrl+N"):"release");
    }
    static int rbStep;
    static bool rbTitle;
    static double viiReady;
    static void RbTitle(TitleManager title){
        if(SoloImport && !titleOpened && title.GetControlPart()==TitleManager.ControlPart.READY &&
            title.TitleScreenManager?.GetControlPart()==TitleTitleScreenManager.ControlPart.WAIT){
            double now=Time.realtimeSinceStartupAsDouble;
            if(viiReady==0)viiReady=now;
            if(now-viiReady>3){
                titleOpened=true;
                title.OpenTitle();
                Notice("placement.title","Import open");
            }
        }
        if(rbTeam.Length==0 || rbTitle || title.GetControlPart()!=TitleManager.ControlPart.READY || title.TitleScreenManager==null)return;
        rbTitle=true;Notice("rebirth.title",$"rss={Environment.WorkingSet}");
    }
    static double rbSince,rbReady,rbLoaded;
    static Vector3 rbPosition;
    static void RbNext(int next){
        rbStep=next;rbSince=Time.realtimeSinceStartupAsDouble;
        Notice("rebirth.step",next.ToString());
    }
    static bool RbShot(string name){
        var path=Path.Combine(folder,name+".png");
        if(!File.Exists(path) || new FileInfo(path).Length==0)return false;
        return true;
    }
    static void RbFieldHdd(DbChara data,bool on){
        var settings=(IDictionary)AccessTools.Field(AccessTools.TypeByName("SvsFix.FieldHdd"),"settingsByModel").GetValue(null)!;
        var entry=settings[data.BaseModelNum]??throw new InvalidOperationException("Neptune field setting");
        var cfg=AccessTools.Property(entry.GetType(),"ConfigFile").GetValue(entry)!;
        var auto=AccessTools.Property(cfg.GetType(),"SaveOnConfigSet");
        var old=auto.GetValue(cfg);
        try{
            auto.SetValue(cfg,false);
            AccessTools.Property(entry.GetType(),"Value").SetValue(entry,on);
        }finally{auto.SetValue(cfg,old);}
        Notice("rebirth.switch",$"fieldHdd={on}");
    }
    static bool RbModel(RpgUnit u,string tag,bool hdd,bool log){
        if(u==null)return false;
        var model=u.GetModelObject();
        if(ninja && !hdd){
            if(model==null || !model.activeInHierarchy || model.transform.Find("Studio.Visual")!=null)return false;
            foreach(var r in model.GetComponentsInChildren<SkinnedMeshRenderer>(true)){
                if(!r.enabled || r.forceRenderingOff || !r.sharedMesh || !r.isVisible || r.sharedMesh.name.StartsWith("rb_"))continue;
                if(log)Notice("rebirth."+tag,$"id={u.GetCharaData().IdNumber}|mesh={r.sharedMesh.name}|vertices={r.sharedMesh.vertexCount}|hdd=False|visible=True|source=SvS");
                return true;
            }
            return false;
        }
        if((u.GetCharaData().IdNumber==1 && rbMeasure) || (crowdTest && u.GetCharaData().IdNumber==2)){
            if(model==null || !model.activeInHierarchy)return false;
            foreach(var r in model.GetComponentsInChildren<SkinnedMeshRenderer>(true)){
                if(!r.enabled || r.forceRenderingOff || !r.isVisible)continue;
                if(log)Notice("rebirth."+tag,$"id={u.GetCharaData().IdNumber}|mesh={r.sharedMesh?.name}|instance={r.GetInstanceID()}");
                return true;
            }
            return false;
        }
        if(hdd && !BattleMain.Exists){
            var views=AccessTools.Field(AccessTools.TypeByName("Planeptune.Characters.HeroSkins"),"views").GetValue(null) as IDictionary;
            if(views?[u.GetInstanceID()] is not {} v)return false;
            model=AccessTools.Field(v.GetType(),"shown").GetValue(v) as GameObject;
        }
        var visual=model?.transform.Find("Studio.Visual");
        var skin=visual?.GetComponentInChildren<SkinnedMeshRenderer>(true);
        if(visual==null || skin==null || !skin.enabled || skin.forceRenderingOff || (!skin.isVisible && tag!="battle") || !visual.gameObject.activeInHierarchy ||
           !skin.sharedMesh || !skin.sharedMesh.name.StartsWith("rb_",StringComparison.Ordinal))return false;
        var materials=skin.sharedMaterials;
        if(donorTest || donorForms){
            string names="";
            foreach(var m in materials)names+=m.name+",";
            if(log)Notice("rebirth.materials",names);
            if(donorTest && donorForms && !names.Contains("-face"))throw new InvalidDataException("Face missing "+names);
            if(donorTest && !donorForms && (!names.Contains("-donor_accessory_") || !names.Contains("-donor_weapon_") || !names.Contains("-face")))throw new InvalidDataException("Gear missing "+names);
        }else if(vii){
            bool next=tag=="next" || tag=="battleNext";
            if(skin.sharedMesh.vertexCount!=(tag=="extra"?19360:next?82752:hdd?44703:41829))return false;
            if(materials.Length!=(tag=="extra"?5:next?6:4))throw new InvalidDataException("VII materials");
        }else if(ps3){
            var index=2*((int)rbTeam[0]-29)+(hdd?1:0);
            if(materials.Length!=new[]{4,5,3,4,3,3,3,3,5,5}[index] || skin.sharedMesh.vertexCount!=new[]{5496,5569,5578,5562,18736,9382,9445,10645,14598,14917}[index])
                throw new InvalidDataException("Console mesh");
        }else if(fourGO){
            if(materials.Length!=(hdd?7:5) || skin.sharedMesh.vertexCount!=(hdd?20465:13225))
                throw new InvalidDataException("4GO mesh");
        }else if(virtualStars){
            if(materials.Length!=(hdd?5:4) || skin.sharedMesh.vertexCount!=(hdd?17844:22224))
                throw new InvalidDataException("Virtual Stars mesh");
        }else if(noireSD){
            if(materials.Length!=(hdd?12:3) || skin.sharedMesh.vertexCount!=(hdd?3244:2150) ||
               skin.bones.Length!=(hdd?73:67) || Math.Abs(visual.localScale.x-(hdd?.49f:.55f))>.001f)
                throw new InvalidDataException("Hyperdevotion Noire mesh");
        }else if(ninja){
            if(!hdd || materials.Length!=7 || skin.sharedMesh.vertexCount!=31624 || skin.bones.Length!=279)throw new InvalidDataException("Ninja Wars mesh");
        }else if(megaTag){
            if(materials.Length!=(hdd?8:4) || skin.sharedMesh.vertexCount!=(hdd?14231:7750))throw new InvalidDataException("MegaTag mesh");
        }else if(actionU){
            if(materials.Length!=(hdd?8:5) || skin.sharedMesh.vertexCount!=(hdd?14335:11244))throw new InvalidDataException("Action U mesh");
        }else if(riders){
            if(hdd || materials.Length!=5 || skin.sharedMesh.vertexCount!=21611)throw new InvalidDataException("Riders mesh");
        }else if(gmr){
            if(materials.Length!=5 || skin.sharedMesh.vertexCount!=(hdd?19360:21300))throw new InvalidDataException("GMR mesh");
        }else if(materials.Length!=3)throw new InvalidDataException("material count");
        if(shg && skin.sharedMesh.vertexCount!=(hdd?9382:9445))throw new InvalidDataException("SHG vertices");
        string textures="";
        foreach(var m in materials){
            if(!m || !m.mainTexture || !m.shader || !m.shader.isSupported)throw new InvalidDataException("material "+m?.name);
            textures+=m.mainTexture.name+",";
        }
        if(log && ((vii && hdd) || noireSD || virtualStars || fourGO || ps3)){
            foreach(var r in model!.GetComponentsInChildren<Renderer>(true)){
                if(!r.enabled || r.forceRenderingOff || !r.gameObject.activeInHierarchy)continue;
                string path=r.name;
                for(var p=r.transform.parent;p!=null && p!=model.transform;p=p.parent)path=p.name+"/"+path;
                Notice(ps3?"ps3.draw":fourGO?"four.draw":virtualStars?"stars.draw":noireSD?"noire.draw":"vii.draw",tag+"|"+path);
            }
        }
        if(log)Notice("rebirth."+tag,$"id={u.GetCharaData().IdNumber}|unit={u.GetInstanceID()}|instance={visual.GetInstanceID()}|hdd={hdd}|mesh={skin.sharedMesh.name}|vertices={skin.sharedMesh.vertexCount}|bones={skin.bones.Length}|materials={textures}|visible={skin.isVisible}|position={CreaturePosition(model!.transform.position)}|scale={CreaturePosition(visual.localScale)}|worldScale={CreaturePosition(visual.lossyScale)}|t={Time.realtimeSinceStartupAsDouble:F3}");
        return true;
    }
    static Vector3 worldHome;
    static void TestWorld(DungeonMain d,double dt){
        Vector3 p=d.unit_control_.GetPosition();
        if(rbStep==60){
            if(dt<2 || d.dungeon_pause_ || Time.timeScale<=0)return;
            field=d;originalEncounters=d.GetEncounter();d.SetEncounter(false);
            pad=InputSystem.AddDevice("DualSenseGamepadHID","SVS World",null)?.TryCast<Gamepad>()??throw new InvalidOperationException("input");
            pad.MakeCurrent();install!();Packet();
            worldHome=p;Notice("world.home","at="+CreaturePosition(p));
            NextInput(true);RbNext(61);return;
        }
        if(rbStep==61){NextInput(false);RbNext(62);return;}
        if(rbStep==62){
            if(dt<1.6)return;
            var surface=GameObject.Find("World surface");
            var floor=GameObject.Find("World ground");
            Notice("world.landing",$"at={CreaturePosition(p)}|visible={surface?.GetComponent<MeshRenderer>()?.isVisible}|vertices={surface?.GetComponent<MeshFilter>()?.sharedMesh?.vertexCount}|floor={floor?.GetComponent<MeshCollider>()?.enabled}");
            if(surface==null || floor==null || Vector3.Distance(p,worldHome)<500)throw new InvalidOperationException("World entry");
            ScreenCapture.CaptureScreenshot(Path.Combine(folder,"world.png"));
            if(linkTest){RbNext(64);return;}
            rbPosition=p;Packet(0,-1);RbNext(63);return;
        }
        if(rbStep==63){
            var distance=Vector3.Distance(p,rbPosition);
            if(dt<.65 && distance<1){Packet(0,-1);return;}
            Packet();
            Notice("world.move",$"distance={distance}|at={CreaturePosition(p)}");
            RbNext(64);return;
        }
        if(rbStep==64){
            if(dt<.4 || !RbShot("world"))return;
            NextInput(true);RbNext(65);return;
        }
        if(rbStep==65){NextInput(false);RbNext(66);return;}
        if(linkTest && rbStep==71){NextInput(false);RbNext(67);return;}
        if(linkTest && rbStep==69){NextInput(false);RbNext(70);return;}
        if(dt<1)return;
        if(linkTest && rbStep>=67){
            if(rbStep==67){
                if(Vector3.Distance(p,new Vector3(2,600,1))>.2f)throw new InvalidOperationException("Reentry");
                d.TeleportPosition(new Vector3(7,600.1f,1),90,true);RbNext(68);return;
            }
            if(rbStep==68){NextInput(true);RbNext(69);return;}
            if(RpgCore.GetDungeonDatabase()?.IdNumber!=108001)return;
            Notice("world.tower",$"map=108001|at={CreaturePosition(p)}|disposed={GameObject.Find("Planeptune World")==null}");
            Finish(null);return;
        }
        Notice("world.exit",$"distance={Vector3.Distance(p,worldHome)}|disposed={GameObject.Find("Planeptune World")==null}");
        if(linkTest){
            NextInput(true);RbNext(71);return;
        }
        Finish(null);
    }
    static void RebirthField(DungeonMain? d){
        double now=Time.realtimeSinceStartupAsDouble;
        if(rbStep>0 && now-rbSince>22)throw new TimeoutException("Rebirth stage "+rbStep);
        if(d!=null && CloseFieldTutorial(d))return;
        bool onField=d!=null && d.unit_control_!=null && d.IsReadyUI() && d.IsEventEnd();
        bool world=WorldManager.GetWorldManager()!=null && DbPlayerCore.GetNowGamePartID()==GamePartID.WORLD && RpgCore.IsReadyWorldSystem();
        if(rbStep==0){
            if(!onField && !world)return;
            if(rbReady==0)rbReady=now;
            if(now-rbReady<1.3)return;
            Notice("rebirth.start",$"map={RpgCore.GetDungeonDatabase()?.IdNumber}|leader={DbPlayerCore.GetPartyLeader()}|original={DbDataManager.SearchCharaPlayer(1,false)?.IdNumber}");
            if(worldTest){
                if(!RpgCore.ShiftRpgDungeon(placementMap,0,false,null,false))throw new InvalidOperationException("World travel");
                RbNext(60);return;
            }
            RbFieldHdd(DbDataManager.SearchCharaPlayer(rbTeam[0],false),false);
            if(!DbPlayerCore.IsInPartyMember(1))DbPlayerCore.InPartyMember(1,false);
            var formation=DbPlayerCore.GetPartySave().FormationSave;
            foreach(var p in (uint[])formation.PartnerMember)if(p!=0)DbPlayerCore.OutPartnerMember(p);
            for(int i=0;i<rbTeam.Length;i++){
                var id=rbTeam[i];
                if(DbDataManager.SearchCharaPlayer(id,false)==null)throw new InvalidOperationException("No hero "+id);
                if(!DbPlayerCore.IsInPartyMember(id) && !DbPlayerCore.InPartyMember(id,false))throw new InvalidOperationException("Reserve "+id);
                if(DbPlayerCore.GetBattleMemberID((uint)i)!=id && !DbPlayerCore.InBattleMember(id,(uint)i))throw new InvalidOperationException("Party "+id);
            }
            if(!DbPlayerCore.SetPartyLeader(rbTeam[0],true) && DbPlayerCore.GetPartyLeader()!=rbTeam[0])throw new InvalidOperationException("leader");
            if(SoloImport){
                foreach(var id in (uint[])formation.BattleMember)
                    if(id!=0 && id!=rbTeam[0])DbPlayerCore.OutBattleMember(id);
                if(DbPlayerCore.GetBattleMemberID(1)!=0 || DbPlayerCore.GetBattleMemberID(2)!=0)
                    throw new InvalidOperationException("Import solo");
            }
            if(crowdTest)CrowdPrepare();
            Notice("rebirth.team",$"reserve1={DbPlayerCore.IsInPartyMember(1)}|active={String.Join(",",(uint[])formation.BattleMember)}|original={DbDataManager.SearchCharaPlayer(1,false)?.IdNumber}|leader={DbPlayerCore.GetPartyLeader()}");
            if(!RpgCore.ShiftRpgDungeon(placementMap,0,false,null,false))throw new InvalidOperationException("Travel");
            RbNext(1);return;
        }
        if(!onField || (RpgCore.GetDungeonDatabase()?.IdNumber!=placementMap && !(linkTest && rbStep>=69)))return;
        if(worldTest){TestWorld(d!,now-rbSince);return;}
        var actor=d!.unit_control_.GetRpgUnit();
        if(actor?.GetCharaData()?.IdNumber!=rbTeam[0])return;
        double dt=now-rbSince;
        if(rbStep==32){
            if(!RbShot("restored"))return;
            if(donorForms){RbFieldHdd(actor.GetCharaData(),true);RbNext(4);}
            else Finish(null);
            return;
        }
        if(rbStep==30 || rbStep==31){CheckDonorClip(actor,dt);return;}
        if(rbStep==1){
            if(!RbModel(actor,"normal",false,false))return;
            if(rbLoaded==0){
                rbLoaded=now;Notice("rebirth.first",$"rss={Environment.WorkingSet}|map={placementMap}");
            }
            if(now-rbLoaded<3.5)return;
            if(rbTeam.Length>1){
                var seen=new HashSet<uint>{rbTeam[0]};
                foreach(var m in d.unit_party_list_){
                    var u=m?.GetRpgUnit();
                    if(u==null || Array.IndexOf(rbTeam,u.GetCharaData().IdNumber)<0)continue;
                    if(!RbModel(u,"party",false,false))return;
                    seen.Add(u.GetCharaData().IdNumber);
                }
                if(seen.Count!=rbTeam.Length)return;
            }
            Notice("rebirth.stable",$"rss={Environment.WorkingSet}");
            field=d;originalEncounters=d.GetEncounter();d.SetEncounter(false);
            pad=InputSystem.AddDevice("DualSenseGamepadHID","SVS Rebirth",null)?.TryCast<Gamepad>()??throw new InvalidOperationException("input");
            pad.MakeCurrent();install!();Packet();
            RbModel(actor,"normal",false,true);rbPosition=d.unit_control_.GetPosition();
            Notice("rebirth.field",$"map={placementMap}|start={CreaturePosition(rbPosition)}");
            ScreenCapture.CaptureScreenshot(Path.Combine(folder,"normal.png"));RbNext(2);return;
        }
        if(rbStep==2){
            if(!RbShot("normal"))return;
            if(vii && Environment.GetEnvironmentVariable("SVS_AUDIT_GROWTH")=="1"){
                var st=DbPlayerCore.GetPartyCharaStatus(19);
                var r=st.GetDatabaseChara();
                var orig=DbDataManager.SearchCharaPlayer(1,false);
                Notice("rebirth.gauges",$"ap={r.param_.ap_base_},{r.param_.ap_max_}|tactical={r.TacticalGaugeMax},{Math.Round(r.TacticalGaugeHeal*100)}|exe={st.GetMaxExeDriveGauge()},{st.GetExeDriveGaugeUpCorrection()},{st.GetExeDriveGaugeDownCorrection()}|stock={orig.param_.ap_base_},{orig.param_.ap_max_},{orig.ExeDriveGaugeMax},{orig.level_}");
                bool raised=false,skill=false;
                foreach(long delta in new long[]{0,262,1}){
                    if(delta>0)st.AddExp(delta,ref raised,ref skill,true);
                    Notice("rebirth.xp",$"add={delta}|xp={st.GetExp()}|level={st.GetLevel()}|next={st.GetNextLevelExp()}|raised={raised}");
                }
                Finish(null);return;
            }
            if(vii && Environment.GetEnvironmentVariable("SVS_AUDIT_COMBAT")=="1"){
                var st=DbPlayerCore.GetPartyCharaStatus(19);
                var src=DbDataManager.SearchCharaPlayer(1,false);
                var template=DbDataManager.GetLibTactics().SearchData(2,false);
                var ids=new List<uint>();
                for(int i=0;i<8;i++){
                    var k=(DefDatabase.ComboKey)(i/4);
                    ids.Add((i%4==0?st.GetComboStartSkill(k):st.GetComboSlotSkill(k,(DefDatabase.ComboStage)(i%4-1)))?.id_??0);
                }
                Notice("rebirth.combat",$"skills={string.Join(",",ids)}|style={st.combo_correction_rapid_},{st.combo_correction_power_},{st.combo_correction_break_}|stock={src.combo_correction_rapid_},{src.combo_correction_power_},{src.combo_correction_break_}|level={st.GetLevel()}|ai={st.GetTactics()?.id_},{st.GetTacticsSearchTime()},{st.GetTacticsHealRate()},{st.GetTacticsTacticalSkillRate()}|template={template.search_time_},{template.heal_rate_},{template.tactical_skill_rate_}");
                Finish(null);return;
            }
            if((gmr || donorForms) && Environment.GetEnvironmentVariable("SVS_AUDIT_PROGRESS")=="1"){
                var hero=actor.GetCharaData();
                var param=hero.param_;
                var source=DbDataManager.SearchCharaPlayer(1,false);
                if(donorForms){
                    var st=actor.GetCharaStatus();
                    var table=hero.StatusTableID;
                    var row=DbDataManager.SearchCharaLevelUp(table,2);
                    var baseRow=DbDataManager.SearchCharaLevelUp(source.StatusTableID,2);
                    var levels=st.GetLevelUpList();
                    Notice("rebirth.table",$"id={table}|xp={row.Exp}|hp={row.Param.Hp}|base={baseRow.Exp}|length={levels.Count}|level={st.GetLevel()}|start={st.GetExp()}");
                    bool raised=false,learned=false;
                    foreach(long delta in new long[]{row.Exp-1,1}){
                        st.AddExp(delta,ref raised,ref learned);
                        Notice("rebirth.delta",$"xp={st.GetExp()}|level={st.GetLevel()}|raised={raised}");
                    }
                }
                var grants=new List<string>();
                foreach(var x in DbDataManager.GetLibUnlock().GetList())
                    if(x.key_chara_id_==21)grants.Add($"{x.IdNumber}:{x.data_id_}:{x.key_level_}");
                Notice("rebirth.progress",$"id={hero.IdNumber}|level={hero.level_}|prototype={source.level_}|isolated={param.Pointer!=source.param_.Pointer}|stats={param.hp_},{param.str_},{param.vit_},{param.int_},{param.men_},{param.agi_},{param.tec_},{param.spd_},{param.luk_}|grants={string.Join(",",grants)}");
                Finish(null);return;
            }
            if(rbMeasure){Finish(null);return;}
            if(crowdTest){
                coldSlot=false;Stage("dialogue");Packet();
                if(!RpgCore.ShiftRpgEventBattle(placementBattle))throw new InvalidOperationException("No crowd battle");
                RbNext(8);return;
            }
            if(rbTeam.Length>1 || fxTrial){
                var test=DbDataManager.SearchBattle(placementBattle);
                var dog=DbDataManager.SearchCharaEnemy(DogooID,false);
                if(test.DungeonID!=placementMap || test.LocateNum!=placementLocator || dog.level_!=1 || dog.Param.hp_!=288 ||
                   test.EnemyTable.Enemy[1]?.EnemyID>0 || !DbPlayerCore.IsInPartyMember(1))throw new InvalidOperationException("Bad test setup");
                Notice("rebirth.enemy",$"id={DogooID}|level={dog.level_}|hp={dog.Param.hp_}");
                coldSlot=false;Stage("dialogue");Packet();
                if(!RpgCore.ShiftRpgEventBattle(placementBattle))throw new InvalidOperationException("battle");
                RbNext(8);return;
            }
            Packet(0,-1);RbNext(3);return;
        }
        if(rbStep==3){
            var distance=Vector3.Distance(d.unit_control_.GetPosition(),rbPosition);
            if(dt<.5 && distance<1){Packet(0,-1);return;}
            Packet();
            Notice("rebirth.move",$"distance={distance}|end={CreaturePosition(d.unit_control_.GetPosition())}");
            RbModel(actor,"walk",false,true);
            RbNext(10);return;
        }
        if(rbStep==10){
            if(dt<.5)return;
            ScreenCapture.CaptureScreenshot(Path.Combine(folder,"face.png"));RbNext(11);return;
        }
        if(rbStep==11){
            if(!RbShot("face"))return;
            if(donorTest){NextInput(true);RbNext(30);return;}
            if(riders){RbNext(6);return;}
            RbFieldHdd(actor.GetCharaData(),true);RbNext(4);return;
        }
        if(rbStep==4){
            if(dt<3.2 || !RbModel(actor,"hdd",true,true))return;
            ScreenCapture.CaptureScreenshot(Path.Combine(folder,"hdd.png"));RbNext(5);return;
        }
        if(rbStep==5){
            if(!RbShot("hdd"))return;
            if(vii){NextInput(true);RbNext(12);return;}
            RbFieldHdd(actor.GetCharaData(),false);RbNext(6);return;
        }
        if(rbStep==12){NextInput(false);RbNext(13);return;}
        if(rbStep==13){
            if(dt<1.6 || !RbModel(actor,"next",true,true))return;
            ScreenCapture.CaptureScreenshot(Path.Combine(folder,"next.png"));RbNext(14);return;
        }
        if(rbStep==14){
            if(!RbShot("next"))return;
            NextInput(true);RbNext(extraFormTrial?50:15);return;
        }
        if(rbStep==50){NextInput(false);RbNext(51);return;}
        if(rbStep==51){
            if(dt<1.2 || !RbModel(actor,"extra",true,true))return;
            ScreenCapture.CaptureScreenshot(Path.Combine(folder,"extra.png"));RbNext(52);return;
        }
        if(rbStep==52){if(RbShot("extra")){NextInput(true);RbNext(15);}return;}
        if(rbStep==15){NextInput(false);RbNext(16);return;}
        if(rbStep==16){
            if(dt<.9 || !RbModel(actor,"hddAgain",true,true))return;
            ScreenCapture.CaptureScreenshot(Path.Combine(folder,"hddAgain.png"));RbNext(17);return;
        }
        if(rbStep==17){
            if(!RbShot("hddAgain"))return;
            RbFieldHdd(actor.GetCharaData(),false);RbNext(6);return;
        }
        if(rbStep==18){
            if(!RbShot("return"))return;
            if(donorForms || (vii && extraFormTrial)){Finish(null);return;}
            var test=DbDataManager.SearchBattle(placementBattle);
            var dog=DbDataManager.SearchCharaEnemy(DogooID,false);
            if(test.DungeonID!=placementMap || test.LocateNum!=placementLocator || dog.level_!=1 || dog.Param.hp_!=288 ||
               test.EnemyTable.Enemy[1]?.EnemyID>0 || !DbPlayerCore.IsInPartyMember(1))throw new InvalidOperationException("Bad import test setup");
            Notice("rebirth.enemy",$"id={DogooID}|level={dog.level_}|hp={dog.Param.hp_}");
            coldSlot=false;Stage("dialogue");Packet();
            if(!RpgCore.ShiftRpgEventBattle(placementBattle))throw new InvalidOperationException("Import battle");
            RbNext(8);return;
        }
        if(rbStep==6 && dt>.7 && RbModel(actor,"return",false,true)){
            if(SoloImport){ScreenCapture.CaptureScreenshot(Path.Combine(folder,"return.png"));RbNext(18);return;}
            RbNext(7);Finish(null);
        }
    }
    static readonly bool fxTrial=Environment.GetEnvironmentVariable("SVS_AUDIT_BATTLE_FX")=="1" && gmr;
    static void FxTrial(){
        if(Time.realtimeSinceStartupAsDouble-rbSince>6)throw new TimeoutException("Attack trial "+rbStep);
        if(rbStep==41){if(RbShot("fx"))Finish(null);return;}
        var player=arena!.MainPlayerProduction;
        var actor=player.RpgUnit;
        var root=actor.GetModelObject();
        var mounts=(IDictionary)AccessTools.Field(AccessTools.TypeByName("Planeptune.Characters.HeroSkins"),"mounts").GetValue(null)!;
        var mount=mounts[root.GetInstanceID()];
        if(mount==null)return;
        if(rbStep==9){
            if(!RbShot("team"))return;
            if(RpgCore.GetRpgUnitBattleEnemyListCount()!=1)throw new InvalidOperationException("Enemy count");
            actor.SetNowAp(actor.GetMaxAp());
            var input=player.battle_input_control_.GetBattleInputStatus;
            if(!input.BattleActionFlag.IsComboSkillAble())return;
            var skill=actor.GetComboStartSkill(TrialCombo);
            if(skill==null)throw new InvalidOperationException("No combo start");
            foreach(var handler in player.battle_input_control_.battle_input_accept_manager_.list_battle_input_actions_){
                if(handler.TryCast<ComboInputAccept>() is {} combo){
                    Notice("rebirth.attack",$"id={skill.IdNumber}|hero={actor.GetCharaData().IdNumber}");
                    combo.ComboAction(input,BattleCombo.COMBO_STATE.kStartAttack,TrialCombo,skill,true);
                    RbNext(40);return;
                }
            }
            return;
        }
        int id=(int)FieldValue(mount,"actionId");
        float phase=(float)FieldValue(mount,"phase");
        if(Time.frameCount%12==0){
            var host=(Animator)FieldValue(mount,"host");
            var form=FieldValue(mount,"Form");
            var code=FieldValue(form,"Attack");
            foreach(var info in host.GetCurrentAnimatorClipInfo(0))
                Notice("rebirth.host",$"name={info.clip?.name}|id={id}|phase={phase}|code={code}|weight={info.weight}|layers={host.layerCount}|enabled={host.isActiveAndEnabled}");
        }
        if(FieldValue(mount,"burst") is not GameObject fx || !fx || phase<.27f)return;
        var renderers=fx.GetComponentsInChildren<Renderer>(true);
        int visible=0;
        foreach(var r in renderers)if(r.enabled && r.gameObject.activeInHierarchy && r.sharedMaterial && r.sharedMaterial.mainTexture)visible++;
        var bones=(Transform[])FieldValue(mount,"motionBones");
        Notice("rebirth.fx",$"id={id}|phase={phase}|name={fx.name}|renderers={renderers.Length}|textured={visible}|joints={bones.Length}");
        if(id<=0 || visible==0 || bones.Length!=52)throw new InvalidOperationException("Effect invisible");
        ScreenCapture.CaptureScreenshot(Path.Combine(folder,"fx.png"));
        RbNext(41);
    }
    static void RebirthBattle(){
        if(crowdTest){CrowdFight();return;}
        Packet();
        if(fxTrial && rbStep>=9){FxTrial();return;}
        if(SoloImport && rbStep>=9){
            var player=arena!.MainPlayerProduction;
            var actor=player.RpgUnit;
            if(Time.realtimeSinceStartupAsDouble-rbSince>15)throw new TimeoutException("Import battle "+rbStep);
            if(rbStep==20 && Time.frameCount%20==0){
                var root=actor.GetModelObject();
                Notice(ps3?"ps3.trans":fourGO?"four.trans":virtualStars?"stars.trans":noireSD?"noire.trans":ninja?"ninja.trans":megaTag?"megaTag.trans":actionU?"actionU.trans":gmr?"gmr.trans":shg?"shg.trans":"vii.trans",$"id={actor.GetCharaData().IdNumber}|trans={actor.IsTrans()}|perform={player.IsExecTransPerformance()}|model={root?.name}|mesh={root?.transform.Find("Studio.Visual")?.GetComponentInChildren<SkinnedMeshRenderer>(true)?.sharedMesh?.name}|gauge={actor.GetNowExeDriveGauge()}");
            }
            if(rbStep==9 && RbShot("team")){
                if(riders){Finish(null);return;}
                actor.SetNowExeDriveGauge(actor.GetMaxExeDriveGauge());
                player.TransStart(DefDatabase.TransLevel.Level_1);
                RbNext(20);
            }else if(rbStep==20 && Time.realtimeSinceStartupAsDouble-rbSince>(ps3?4.1:2.9) && actor.IsTrans() && !player.IsExecTransPerformance() && RbModel(actor,"battleHdd",true,true)){
                CheckNextStats(actor,"before");
                ScreenCapture.CaptureScreenshot(Path.Combine(folder,"battleHdd.png"));RbNext(21);
            }else if(rbStep==21 && RbShot("battleHdd")){
                if(shg||gmr||actionU||megaTag||ninja||noireSD||virtualStars||fourGO||ps3){Finish(null);return;}
                NextInput(true);RbNext(22);
            }else if(rbStep==22){NextInput(false);RbNext(23);}
            else if(rbStep==23 && Time.realtimeSinceStartupAsDouble-rbSince>.6 && RbModel(actor,"battleNext",true,true)){
                CheckNextStats(actor,"active");
                ScreenCapture.CaptureScreenshot(Path.Combine(folder,"battleNext.png"));RbNext(24);
            }else if(rbStep==24 && RbShot("battleNext")){
                if(nextTrial)RbNext(60);
                else {NextInput(true);RbNext(25);}
            }else if(rbStep==60 && RbModel(actor,"battleAgain",true,false)){
                CheckNextStats(actor,"expired");NextInput(true);RbNext(25);
            }
            else if(rbStep==25){NextInput(false);RbNext(26);}
            else if(rbStep==26 && Time.realtimeSinceStartupAsDouble-rbSince>.5 && RbModel(actor,"battleAgain",true,true)){
                CheckNextStats(actor,"locked");
                ScreenCapture.CaptureScreenshot(Path.Combine(folder,"battleAgain.png"));RbNext(27);
            }else if(rbStep==27 && RbShot("battleAgain"))Finish(null);
            return;
        }
        if(rbStep==9){if(RbShot("team"))Finish(null);return;}
        if(Time.realtimeSinceStartupAsDouble-rbSince>30)throw new TimeoutException("Rebirth battle");
        var group=RpgCore.GetListRpgUnitPlayer();
        if(group==null)return;
        var seen=new HashSet<uint>();
        foreach(var u in group){
            if(u==null || Array.IndexOf(rbTeam,u.GetCharaData().IdNumber)<0)continue;
            if(!RbModel(u,"battle",false,false))return;
            seen.Add(u.GetCharaData().IdNumber);
        }
        if(seen.Count!=rbTeam.Length || Time.realtimeSinceStartupAsDouble-arenaSince<.5)return;
        foreach(var u in group)if(u!=null && seen.Contains(u.GetCharaData().IdNumber))RbModel(u,"battle",false,true);
        ScreenCapture.CaptureScreenshot(Path.Combine(folder,"team.png"));RbNext(9);
    }
}

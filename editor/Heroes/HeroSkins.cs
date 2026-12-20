using System;
using System.IO;
using System.Collections;
using System.Reflection;
using HarmonyLib;
using System.Text.Json;
using System.Collections.Generic;
using UnityEngine;
using UnityEngine.InputSystem;
using Svs.Heroes;
using Object=UnityEngine.Object;

namespace Planeptune.Characters;

// A single asynchronous loader serves all forms and all heroes sharing an archive.
public sealed partial class HeroSkins : MonoBehaviour {
    public HeroSkins(IntPtr pointer):base(pointer){}
    sealed class Move {
        internal DonorMotion Clip=null!;
        internal float Trigger;
        internal HeroAssets? Effect;
    }
    sealed class Form {
        public HeroAssets Source=null!;
        public string Address="";
        public float Scale;
        public bool Next;
        public SecondaryMotion.Settings? Springs;
        public DonorMotion? Clip;
        public int Attack=-1;
        public float Trigger;
        public HeroAssets? Effect;
        public readonly Dictionary<int,Move> Moves=new();
    }
    static readonly Dictionary<string,HeroAssets> sources=new();
    static readonly Dictionary<(uint,bool),Form> forms=new();
    static readonly Dictionary<uint,List<Form>> nextForms=new();
    static readonly Dictionary<int,int> nextActive=new();
    static readonly HashSet<int> hddActors=new();
    static readonly HashSet<int> baseActors=new();
    static readonly Dictionary<uint,FormRoutes> routes=new();
    static readonly Dictionary<int,Mount> mounts=new();
    static readonly HashSet<int> live=new();
    static readonly List<int> stale=new();
    static readonly HashSet<Form> failed=new();
    internal static void Add(uint id,JsonElement hero,string folder){
        if(hero.TryGetProperty("formRoutes",out var path)){
            int n=path.GetArrayLength();
            if(n<1 || n>8)throw new FormatException("forms");
            var from=new int[n];var back=new int[n];
            for(int i=0;i<8;i++){
                if(hero.TryGetProperty("extraRig"+i,out _)!=(i<n))throw new FormatException("model");
                if(i>=n)continue;
                from[i]=path[i].GetProperty("source").GetInt32();
                back[i]=path[i].GetProperty("back").GetInt32();
            }
            routes[id]=new FormRoutes(hero.TryGetProperty("normalRig",out _),hero.TryGetProperty("hddRig",out _),
                hero.TryGetProperty("nextRig",out _),from,back);
        }
        if(hero.TryGetProperty("nextMode",out var mode)){
            if(!hero.TryGetProperty("hddRig",out _) || !hero.TryGetProperty("nextRig",out _))throw new FormatException("NEXT models");
            nextRules[id]=new NextMode(mode);
        }
        for(int i=-3;i<8;i++){
            string key=i==-3?"normalRig":i==-2?"hddRig":i==-1?"nextRig":"extraRig"+i;
            if(!hero.TryGetProperty(key,out var rig))continue;
            string hash=rig.GetProperty("sha").GetString()!;
            if(hash.Length!=64)throw new InvalidDataException("Bundle hash");
            foreach(char c in hash)if(!("0123456789abcdef".Contains(c)))throw new InvalidDataException("Bundle hash");
            string address=rig.GetProperty("address").GetString()!;
            float scale=rig.GetProperty("scale").GetSingle();
            if(!(scale>=.1f && scale<=4f))throw new InvalidDataException("Scale");
            if(!sources.TryGetValue(hash,out var source))
                sources[hash]=source=new HeroAssets(Path.Combine(folder,hash+".bundle"),address,_=>{});
            var form=new Form{Source=source,Address=address,Scale=scale,Next=i>=-1};
            if(rig.TryGetProperty("physics",out var dynamics))form.Springs=new SecondaryMotion.Settings(dynamics);
            if(rig.TryGetProperty("motion",out var motion) && motion.ValueKind==JsonValueKind.String)
                form.Clip=new DonorMotion(Path.Combine(folder,"hero"+id+"-"+key+".svsanim"),motion.GetString()!);
            if(rig.TryGetProperty("attack",out var action) && action.ValueKind==JsonValueKind.Object){
                form.Attack=action.GetProperty("code").GetInt32();
                form.Trigger=action.GetProperty("percent").GetInt32()*.01f;
                if(form.Clip==null || (form.Attack!=0 && (form.Attack<30000 || form.Attack>=40000)) ||
                    form.Trigger<0 || form.Trigger>=1)throw new InvalidDataException("Attack");
                if(action.TryGetProperty("sha",out var fx)){
                    string keyFx=fx.GetString()!;
                    if(keyFx.Length!=64)throw new InvalidDataException("Effect hash");
                    foreach(char c in keyFx)if(!"0123456789abcdef".Contains(c))throw new InvalidDataException("Effect hash");
                    if(!sources.TryGetValue(keyFx,out var fxSource))
                        sources[keyFx]=fxSource=new HeroAssets(Path.Combine(folder,keyFx+".bundle"),action.GetProperty("address").GetString()!,_=>{},particles:true);
                    form.Effect=fxSource;
                }
            }
            if(rig.TryGetProperty("moves",out var moves)){
                if(form.Attack>=0 || moves.GetArrayLength()>64)throw new FormatException("Move count");
                var clips=new Dictionary<string,DonorMotion>();
                foreach(var binding in moves.EnumerateArray()){
                    if(!binding.TryGetProperty("motion",out var motionKey))continue;
                    string digest=motionKey.GetString()!;
                    if(digest.Length!=64)throw new InvalidDataException("Move hash");
                    foreach(char c in digest)if(!"0123456789abcdef".Contains(c))throw new InvalidDataException("Move hash");
                    int code=binding.GetProperty("code").GetInt32();
                    var fx=binding.GetProperty("fx");
                    int percent=fx.GetProperty("percent").GetInt32();
                    if((code!=50000 && (code<30000 || code>=40000)) || code!=fx.GetProperty("code").GetInt32() ||
                        percent<0 || percent>=100)throw new FormatException("Move event");
                    if(!clips.TryGetValue(digest,out var clip))
                        clips[digest]=clip=new DonorMotion(Path.Combine(folder,"hero"+id+"-move-"+digest+".svsanim"),digest);
                    var item=new Move{Clip=clip,Trigger=percent*.01f};
                    if(fx.TryGetProperty("sha",out var asset)){
                        string keyFx=asset.GetString()!;
                        if(keyFx.Length!=64)throw new InvalidDataException("Effect hash");
                        foreach(char c in keyFx)if(!"0123456789abcdef".Contains(c))throw new InvalidDataException("Effect hash");
                        if(!sources.TryGetValue(keyFx,out var fxSource))
                            sources[keyFx]=fxSource=new HeroAssets(Path.Combine(folder,keyFx+".bundle"),fx.GetProperty("address").GetString()!,_=>{},particles:true);
                        item.Effect=fxSource;
                    }
                    form.Moves.Add(code,item);
                }
            }
            if(form.Next){
                if(key=="nextRig")formsWithNext.Add(id);
                FormMenu.AttachExtras(MenuExtras);
                if(!nextForms.TryGetValue(id,out var list))nextForms[id]=list=new List<Form>();
                list.Add(form);
            }
            else forms[(id,key=="hddRig")]=form;
        }
    }
    sealed class Mount {
        internal readonly GameObject Visual,Root;
        internal readonly Form Form;
        readonly Animator? host,player;
        readonly Dictionary<int,int> states=new();
        readonly List<(Transform From,Transform To)> joints=new();
        readonly List<Renderer> hidden=new();
        readonly List<(Transform From,Transform To)> sockets=new();
        readonly Transform ownHip,donorHip;
        readonly float lift;
        readonly bool sd;
        readonly List<(Transform Mount,Transform Target,Vector3 Position,Vector3 Scale)> smallGear=new();
        readonly List<(Transform Mount,Vector3 Original)> held=new();
        static bool PrototypeArmor(Transform node,Transform root,bool embedded=false){
            for(var p=node;p!=null && p!=root;p=p.parent){
                // These imports include their own clips and headgear.
                if(embedded && p.name.StartsWith("LOC_A",StringComparison.Ordinal))return true;
                if(p.name=="SVS alternate HDD design")return true;
                if(p.name=="ModelAttach" && p.parent!=null && p.parent.name.StartsWith("LOC_T",StringComparison.Ordinal))return true;
            }
            return false;
        }
        readonly FieldSkinLod lod;
        readonly Transform[]? motionBones;
        readonly Dictionary<DonorMotion,Transform[]> bound=new();
        DonorMotion? playing;
        float started=-1000f;
        Renderer? faceRenderer;
        int faceSlot;
        Material? originalFace,posedFace;
        int faceIndex=-1;
        float nextBlink=Time.time+1.35f;
        void SetPose(bool active,int index=0){
            if(faceIndex==(active?index:-1))return;
            if(faceRenderer==null)return;
            // SvS resets per-renderer property blocks during field updates.
            // Swap just this instance's face slot, never mutate the shared prefab.
            var slots=faceRenderer.sharedMaterials;
            if(active){
                if(Form.Clip?.Face(index) is not {} tex)return;
                if(faceIndex<0)originalFace=slots[faceSlot];
                if(posedFace==null)posedFace=new Material(originalFace!){name=originalFace!.name};
                posedFace.SetTexture("_MainTex",tex);
                slots[faceSlot]=posedFace;
            }else{
                if(originalFace==null)return;
                slots[faceSlot]=originalFace;
            }
            faceRenderer.sharedMaterials=slots;
            faceIndex=active?index:-1;
        }
        float traversed;
        Quaternion startAxes;
        CharacterController? motor;
        void FollowTrack(GameObject actor,float elapsed){
            var clip=Form.Clip!;
            if(!clip.Travels)return;
            var dungeon=DungeonMain.GetDungeonMain();
            var unit=dungeon?.unit_control_;
            float end=Math.Min(elapsed,clip.Duration),from=traversed;
            traversed=end;
            if(unit==null || unit.GetRpgUnit()?.gameObject!=actor || !dungeon!.IsReadyUI() || !dungeon.IsEventEnd() ||
               dungeon.dungeon_pause_ || dungeon.IsEncounterBattle() || end<=from || Time.timeScale<=0)return;
            if(motor==null)motor=unit.GetComponentInChildren<CharacterController>(true);
            if(motor==null || !motor.enabled || !motor.gameObject.activeInHierarchy)return;
            // Small swept steps follow reversals even when the render frame takes longer than the clip frame.
            int steps=Mathf.Clamp(Mathf.CeilToInt((end-from)*120),1,32);
            var prior=clip.LocalTravel(from);
            for(int i=1;i<=steps;i++){
                var next=clip.LocalTravel(from+(end-from)*i/steps);
                var delta=startAxes*(next-prior)*Form.Scale;
                prior=next;
                if(delta.sqrMagnitude<1e-12f)continue;
                delta=Vector3.ClampMagnitude(delta,Math.Min(.15f,25*(end-from)/steps));
                motor.Move(delta);
            }
        }
        internal void ToggleClip(){
            if(Form.Clip==null)return;
            started=started<0?Time.time:-1000f;
            traversed=0;startAxes=Visual.transform.rotation;motor=null;
            nextBlink=Time.time+1.35f;
            SetPose(started>=0);
        }
        static int Code(string name)=>name.Length>=5 && int.TryParse(name.Substring(0,5),out int id)?id:-1;
        public Mount(GameObject root,Form form,GameObject prefab){
            Root=root;Form=form;
            var donor=new Dictionary<string,Transform>();
            foreach(var t in root.GetComponentsInChildren<Transform>(true))donor.TryAdd(t.name,t);
            donorHip=donor["Character1_Hips"];
            host=root.GetComponentInChildren<Animator>(true);
            var bodies=root.GetComponentsInChildren<SkinnedMeshRenderer>(true);
            Visual=Object.Instantiate(prefab,root.transform,false);
            try{
                Visual.name="Studio.Visual";
                Visual.transform.localScale*=form.Scale;
                int layer=bodies.Length>0?bodies[0].gameObject.layer:root.layer;
                var own=new Dictionary<string,Transform>();
                foreach(var t in Visual.GetComponentsInChildren<Transform>(true)){
                    t.gameObject.layer=layer;
                    own.TryAdd(t.name,t);
                    if(prefab.name.StartsWith("rb_",StringComparison.Ordinal) &&
                        (t.name=="LOC_WL01" || t.name=="LOC_WR01") && donor.TryGetValue(t.name,out var anchor))
                        sockets.Add((anchor,t));
                    var driver=t.name;
                    if(driver.StartsWith("RB_SDLink_",StringComparison.Ordinal)){
                        int end=driver.IndexOf("__",StringComparison.Ordinal);
                        if(end<=10)throw new InvalidDataException("SD joint name");
                        driver="Character1_"+driver.Substring(10,end-10);
                        if(!donor.ContainsKey(driver))throw new InvalidDataException("SD joint "+driver);
                    }
                    if(driver.StartsWith("Character1_") && donor.TryGetValue(driver,out var other))joints.Add((other,t));
                }
                ownHip=own["Character1_Hips"];
                motionBones=form.Clip?.Bind(own);
                foreach(var move in form.Moves.Values){
                    if(!bound.ContainsKey(move.Clip))bound.Add(move.Clip,move.Clip.Bind(own));
                    move.Effect?.Get();
                }
                form.Effect?.Get();
                if(motionBones!=null){
                    foreach(var r in Visual.GetComponentsInChildren<SkinnedMeshRenderer>(true)){
                        var materials=r.sharedMaterials;
                        for(int i=0;i<materials.Length;i++)
                            if(materials[i]!=null && materials[i].name.EndsWith("-face",StringComparison.Ordinal)){
                                faceRenderer=r;faceSlot=i;
                            }
                    }
                }
                if(joints.Count<3 || bodies.Length==0)throw new InvalidDataException("Incompatible skeleton");
                player=Visual.GetComponentInChildren<Animator>(true);
                if(player!=null && player.runtimeAnimatorController!=null && player.layerCount>0){
                    player.applyRootMotion=false;player.speed=0;
                    string layerName=player.GetLayerName(0);
                    foreach(var clip in player.runtimeAnimatorController.animationClips){
                        int code=Code(clip.name), hash=Animator.StringToHash(layerName+"."+clip.name);
                        if(code>=0 && player.HasState(0,hash))states.TryAdd(code,hash);
                    }
                }
                foreach(var r in bodies)if(!r.forceRenderingOff)hidden.Add(r);
                bool hasHead=false,hasWeapon=false,hasLeft=false;
                foreach(var renderer in Visual.GetComponentsInChildren<SkinnedMeshRenderer>(true))
                    foreach(var material in renderer.sharedMaterials){
                        if(material==null)continue;
                        hasHead|=material.name.Contains("-donor_accessory_");
                        if(material.name.Contains("-donor_weapon_left_"))hasLeft=true;
                        else hasWeapon|=material.name.Contains("-donor_weapon_");
                    }
                if(hasHead || hasWeapon || hasLeft){
                    foreach(var part in root.GetComponentsInChildren<Renderer>(true)){
                        if(part.forceRenderingOff || part.transform.IsChildOf(Visual.transform))continue;
                        for(var p=part.transform;p!=null && p!=root.transform;p=p.parent){
                            if(hasHead && p.name.StartsWith("LOC_A",StringComparison.Ordinal) ||
                               hasWeapon && p.name=="LOC_WR01" || hasLeft && p.name=="LOC_WL01"){hidden.Add(part);break;}
                        }
                    }
                }
                sd=own.ContainsKey("RB_NoireSD");
                if(sd || own.ContainsKey("RB_VirtualStars") || own.ContainsKey("RB_FourGO") || own.ContainsKey("RB_VIIR")){
                    // Keep the native wings and hair accessories of the imported model.
                    foreach(var part in root.GetComponentsInChildren<Renderer>(true))
                        if(!part.forceRenderingOff && PrototypeArmor(part.transform,root.transform,true))hidden.Add(part);
                }
                if(form.Next && prefab.name.StartsWith("rb_",StringComparison.Ordinal)){
                    // VII's NEXT mesh already includes its processors and wings.
                    foreach(var part in root.GetComponentsInChildren<Renderer>(true))
                        if(!part.forceRenderingOff && PrototypeArmor(part.transform,root.transform))hidden.Add(part);
                    foreach(var pair in sockets){
                        var mount=pair.From.Find("ModelAttach");
                        if(mount!=null)held.Add((mount,mount.localPosition));
                    }
                    var renderer=Visual.GetComponentInChildren<SkinnedMeshRenderer>(true);
                    if(renderer && renderer.sharedMesh)lift=Mathf.Clamp(-renderer.sharedMesh.bounds.min.y,0,.5f);
                }
                lod=new FieldSkinLod(Visual.GetComponentsInChildren<SkinnedMeshRenderer>(true));
                Visual.SetActive(true);
                if(form.Springs!=null)secondary=new SecondaryMotion(Visual,form.Springs);
                Pose(false,root);
                foreach(var r in hidden)r.forceRenderingOff=true;
            }catch{Dispose();throw;}
        }
        readonly SecondaryMotion? secondary;
        int actionId=-1;
        float phase;
        bool emitted;
        GameObject? burst;
        bool Combat(){
            if(Form.Attack<0 && Form.Moves.Count==0 || host==null || host.layerCount==0)return false;
            int id=-1;
            float weight=-1;
            foreach(var info in host.GetCurrentAnimatorClipInfo(0)){
                if(info.clip==null || info.weight<=weight)continue;
                int code=Code(info.clip.name);
                if(Form.Moves.Count==0 && (Form.Attack==0 ? code!=30021 && code!=30031 && code!=30041 : code!=Form.Attack))continue;
                id=code;weight=info.weight;
            }
            if(id<0 || Form.Moves.Count!=0 && !Form.Moves.ContainsKey(id)){actionId=-1;return false;}
            Form.Moves.TryGetValue(id,out var move);
            playing=move?.Clip??Form.Clip!;
            var bones=move==null?motionBones!:bound[move.Clip];
            var prefab=(move?.Effect??Form.Effect)?.Get();
            float t=host.GetCurrentAnimatorStateInfo(0).normalizedTime;
            if(id!=actionId || t<phase-.1f)emitted=false;
            actionId=id;phase=t;
            if(!emitted && prefab!=null && t>=(move?.Trigger??Form.Trigger)){
                emitted=true;
                if(burst!=null)Object.Destroy(burst);
                burst=Object.Instantiate(prefab,Root.transform.position+Root.transform.forward,Root.transform.rotation);
                burst.SetActive(true);
                Object.Destroy(burst,5f);
            }
            return playing.AtPhase(bones,Visual.transform.rotation,t);
        }
        bool Animate(){
            if(states.Count==0 || host==null || player==null || host.layerCount==0 || !host.isActiveAndEnabled)return false;
            float best=-1;int state=0;
            foreach(var info in host.GetCurrentAnimatorClipInfo(0)){
                if(info.clip!=null && info.weight>best && states.TryGetValue(Code(info.clip.name),out int hash)){
                    state=hash;best=info.weight;
                }
            }
            if(best<0)return false;
            player.Play(state,0,host.GetCurrentAnimatorStateInfo(0).normalizedTime);
            player.Update(0f);return true;
        }
        public void Pose(bool field,GameObject actor){
            if(!field && started>=0)ToggleClip();
            if(Form.Clip?.AnimatedFace==true){
                if(Time.time>=nextBlink+.14f)nextBlink=Time.time+3.1f+Math.Abs(Root.GetInstanceID()%17)*.09f;
                bool blink=Time.time>=nextBlink;
                int mouth=HeroVoices.Mouth(actor);
                SetPose(started>=0 || blink || mouth>0,Form.Clip.Expression(blink,mouth));
            }
            if(field && started<0 && !lod.Sample(Root.transform.position))return;
            if(started>=0 && field)FollowTrack(actor,Time.time-started);
            secondary?.Restore();
            Visual.transform.localPosition=Vector3.zero;
            if(field){actionId=-1;if(burst!=null)Object.Destroy(burst);}
            bool attack=!field && Combat();
            if(!attack && started<0 && Animate()){secondary?.Tick();return;}
            if(!attack)foreach(var joint in joints)if(joint.From && joint.To)joint.To.rotation=joint.From.rotation;
            if(started>=0 && motionBones!=null && !Form.Clip!.Sample(motionBones,Visual.transform.rotation,Time.time-started))
                ToggleClip();
            // Keep the pivot on the ground even when the imported form has a different scale.
            Visual.transform.position+=donorHip.position-ownHip.position+
                (donorHip.position-Root.transform.position)*(Form.Scale-1f);
            // Field motion was consumed by the player controller. Native combat owns its own trajectory.
            var travel=attack ? playing!.Offset*Form.Scale : Vector3.zero;
            if(lift>0 || travel.sqrMagnitude>0){
                var offset=Root.transform.TransformVector(Vector3.up*(lift*Form.Scale))+travel;
                Visual.transform.position+=offset;
                foreach(var pair in held)if(pair.Mount && pair.Mount.parent)
                    pair.Mount.localPosition=pair.Original+pair.Mount.parent.InverseTransformVector(offset);
            }
            else foreach(var pair in held)if(pair.Mount)pair.Mount.localPosition=pair.Original;
            secondary?.Tick();
            // SvS animates these offsets independently of the wrist.
            foreach(var pair in sockets)if(pair.From && pair.To){
                pair.To.localPosition=pair.From.localPosition;
                pair.To.localRotation=pair.From.localRotation;
                if(sd){
                    var mount=pair.From.Find("ModelAttach");
                    if(mount is not null && mount){
                        bool found=false;
                        foreach(var item in smallGear)if(item.Mount==mount){found=true;break;}
                        if(!found)smallGear.Add((mount,pair.To,mount.localPosition,mount.localScale));
                    }
                }
            }
            foreach(var g in smallGear)if(g.Mount && g.Mount.parent && g.Target){
                g.Mount.localPosition=g.Mount.parent.InverseTransformPoint(g.Target.position)+g.Position*Form.Scale;
                g.Mount.localScale=g.Scale*Form.Scale;
            }
        }
        public void Dispose(){
            if(burst!=null)Object.Destroy(burst);
            if(posedFace!=null)Object.Destroy(posedFace);
            foreach(var g in smallGear)if(g.Mount){g.Mount.localPosition=g.Position;g.Mount.localScale=g.Scale;}
            foreach(var pair in held)if(pair.Mount)pair.Mount.localPosition=pair.Original;
            foreach(var body in hidden)if(body!=null)body.forceRenderingOff=false;
            if(Visual!=null){Visual.SetActive(false);Object.Destroy(Visual);}
        }
    }
    // SvsFix uses a second model for field HDD. Follow the actual per-unit
    // display root, including multiple heroes with the same base model number.
    static Harmony? bridge;
    static IDictionary? views;
    static FieldInfo? display;
    static bool checkedBridge;
    static void FieldViews(IDictionary ___appearances){views=___appearances;}
    static GameObject? FieldModel(RpgUnit actor){
        if(!checkedBridge){
            checkedBridge=true;
            try{
                var type=AccessTools.TypeByName("SvsFix.FieldHdd");
                var view=type?.GetNestedType("Appearance",BindingFlags.NonPublic|BindingFlags.Public);
                if(type==null || view==null || AccessTools.Field(type,"appearances")==null)return null;
                display=AccessTools.Field(view,"shown");
                if(display==null)return null;
                bridge=new Harmony(StudioHeroes.Id+".field");
                bridge.Patch(AccessTools.Method(type,"LateUpdate"),
                    postfix:new HarmonyMethod(typeof(HeroSkins),nameof(FieldViews)));
            }catch(Exception e){Debug.LogWarning("[StudioHeroes] Field HDD: "+e.Message);}
        }
        if(views?[actor.GetInstanceID()] is not {} item)return null;
        var model=display?.GetValue(item) as GameObject;
        return model && model!.activeInHierarchy ? model : null;
    }
    // NEXT is scoped to one transformed actor. A native HDD exit clears the choice.
    public static bool IsNext(RpgUnit unit)=>nextActive.ContainsKey(unit.GetInstanceID());
    public static bool RequestNext(RpgUnit unit,bool enabled){
        if(unit==null || !BattleMain.Exists)return false;
        int key=unit.GetInstanceID();
        if(!enabled){nextActive.Remove(key);return true;}
        if(!unit.IsTrans() || !hddActors.Contains(key))return false;
        return IsNext(unit) || (ToggleNext(unit) && IsNext(unit));
    }
    static bool ToggleNext(RpgUnit? unit,bool returning=false,int direct=0){
        if(unit==null || unit.GetCharaData() is not {} row || !nextForms.ContainsKey(row.IdNumber))return false;
        int key=unit.GetInstanceID();
        if(routes.TryGetValue(row.IdNumber,out var graph)){
            int root=hddActors.Contains(key)?0:-1;
            if(root<0 && !baseActors.Contains(key))return false;
            int origin=nextActive.TryGetValue(key,out int active)?graph.Id(active):root;
            if(graph.Home(origin)!=root)origin=root;
            var models=nextForms[row.IdNumber];
            int dest=graph.Step(origin,returning,direct,node=>
                !failed.Contains(models[graph.Slot(node)]) &&
                !(node==1 && BattleMain.Exists && charges.TryGetValue(key,out var c) && c.Ready>Time.time));
            if(dest==origin)return false;
            if(dest<=0)nextActive.Remove(key);
            else nextActive[key]=graph.Slot(dest);
            Debug.Log($"[StudioHeroes] hero={row.IdNumber} form={origin}->{dest}");
            return true;
        }
        if(direct!=0)return false;
        if(!hddActors.Contains(key))return false;
        if(returning)return nextActive.Remove(key);
        int slot=nextActive.TryGetValue(key,out var current)?current+1:0;
        var options=nextForms[row.IdNumber];
        while(slot<options.Count && failed.Contains(options[slot]))slot++;
        if(slot==0 && BattleMain.Exists && charges.TryGetValue(key,out var charge) && charge.Ready>Time.time){
            Debug.Log($"[StudioHeroes] NEXT.recharging id={row.IdNumber}");
            if(options.Count==1)return false;
            slot++;
        }
        if(slot>=options.Count)nextActive.Remove(key);
        else nextActive[key]=slot;
        Debug.Log($"[StudioHeroes] hero={row.IdNumber} NEXT={nextActive.ContainsKey(key)} slot={(slot>=options.Count?0:slot+1)}");
        return true;
    }
    static void Visit(RpgUnit? unit,bool toggle=false){
        if(unit==null || !unit.gameObject.activeInHierarchy || unit.GetCharaData() is not {} row)return;
        // A field transformation can have a custom HDD rig and a stock base model.
        forms.TryGetValue((row.IdNumber,unit.IsTrans()),out var form);
        var root=unit.GetModelObject();
        if(!BattleMain.Exists && forms.TryGetValue((row.IdNumber,true),out var hdd) &&
           hdd.Address.StartsWith("assets/rb_",StringComparison.Ordinal) &&
           FieldModel(unit) is {} shown){
            root=shown;form=hdd;
        }
        if(form==null || failed.Contains(form) || root==null || !root.activeInHierarchy)return;
        bool isHdd=forms.TryGetValue((row.IdNumber,true),out var transformed) && form==transformed;
        CheckCharge(unit,row.IdNumber,unit.GetInstanceID(),isHdd);
        if((isHdd || routes.ContainsKey(row.IdNumber)) && nextForms.TryGetValue(row.IdNumber,out var next)){
            int actor=unit.GetInstanceID();
            if(isHdd)hddActors.Add(actor);else baseActors.Add(actor);
            if(nextActive.TryGetValue(actor,out int slot)){
                if(slot<0 || slot>=next.Count || failed.Contains(next[slot]) ||
                    routes.TryGetValue(row.IdNumber,out var graph) && graph.Home(graph.Id(slot))!=(isHdd?0:-1))
                    nextActive.Remove(actor);
                else form=next[slot];
            }
        }
        int id=root.GetInstanceID();
        if(!live.Add(id))return;
        try{
            if(mounts.TryGetValue(id,out var m)){
                if(m.Form==form && m.Root==root && m.Visual!=null){if(toggle)m.ToggleClip();m.Pose(!BattleMain.Exists,unit.gameObject);return;}
                if(form.Source.Get(form.Address)==null){m.Pose(!BattleMain.Exists,unit.gameObject);return;}
                m.Dispose();mounts.Remove(id);
            }
            var prefab=form.Source.Get(form.Address);
            if(prefab!=null && root.GetComponentInChildren<SkinnedMeshRenderer>(true)!=null)
                mounts[id]=new Mount(root,form,prefab);
        }catch(Exception e){live.Remove(id);failed.Add(form);Debug.LogError("[StudioHeroes] "+e);}
    }
    public void LateUpdate(){
        if(nextForms.Count!=0)FormMenu.Tick();
        if(forms.Count==0)return;
        foreach(var source in sources.Values)source.Poll();
        live.Clear();
        BeginCharges();
        var field=DungeonMain.GetDungeonMain();
        var kb=Keyboard.current;
        if(nextForms.Count!=0 && kb!=null && kb.ctrlKey.isPressed){
            int direct=0;
            bool shift=kb.shiftKey.isPressed;
            if(shift && routes.Count!=0)
                for(int i=0;i<8;i++)if(kb[(Key)((int)Key.Digit1+i)].wasPressedThisFrame){direct=i+2;break;}
            if(direct!=0 || kb.nKey.wasPressedThisFrame){
                if(BattleMain.Exists){
                    if(BattleMain.Instance.IsBattleStateMain())ToggleNext(BattleMain.Instance.MainPlayerProduction?.RpgUnit,shift,direct);
                }else if(field!=null && field.IsReadyUI() && field.IsEventEnd()){
                    ToggleNext(field.unit_control_?.GetRpgUnit(),shift,direct);
                }
            }
        }
        hddActors.Clear();baseActors.Clear();
        if(field!=null){
            Visit(field.unit_control_?.GetRpgUnit(),!BattleMain.Exists && kb!=null &&
                kb.ctrlKey.isPressed && kb.mKey.wasPressedThisFrame && field.IsReadyUI() && field.IsEventEnd());
            if(field.unit_party_list_ is {} list)foreach(var m in list)Visit(m?.GetRpgUnit());
        }
        if(BattleMain.Exists){
            Visit(BattleMain.Instance.MainPlayerProduction?.RpgUnit);
            if(RpgCore.Exists && RpgCore.GetListRpgUnitPlayer() is {} members)foreach(var u in members)Visit(u);
        }
        EndCharges();
        stale.Clear();
        foreach(var key in nextActive.Keys)if(!hddActors.Contains(key) && !baseActors.Contains(key))stale.Add(key);
        foreach(var key in stale)nextActive.Remove(key);
        stale.Clear();
        foreach(int id in mounts.Keys)if(!live.Contains(id))stale.Add(id);
        foreach(int id in stale){mounts[id].Dispose();mounts.Remove(id);}
    }
    internal static void Clear(){
        FormMenu.Detach();
        formsWithNext.Clear();
        ClearCharges();nextRules.Clear();routes.Clear();baseActors.Clear();
        foreach(var m in mounts.Values)m.Dispose();
        foreach(var form in forms.Values)form.Clip?.Clear();
        foreach(var list in nextForms.Values)foreach(var form in list)form.Clip?.Clear();
        foreach(var s in sources.Values)s.Unload();
        bridge?.UnpatchSelf();bridge=null;views=null;display=null;checkedBridge=false;
        mounts.Clear();forms.Clear();nextForms.Clear();hddActors.Clear();nextActive.Clear();sources.Clear();failed.Clear();
    }
}

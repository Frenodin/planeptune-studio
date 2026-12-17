using System;
using System.IO;
using HarmonyLib;
using System.Collections.Generic;
using UnityEngine;
using UnityEngine.InputSystem;
using Game.Effect;
using Obj=UnityEngine.Object;

// Only compiled into the standalone test observer. No Lua calls or event injection.
public sealed partial class DialogueAudit {
    static uint LiveMap=>uint.Parse(Environment.GetEnvironmentVariable("SVS_LIVE_MAP")??"101001");
    static double liveSince,liveNext;
    static bool liveStarted;
    static readonly List<DbUnlock> learning=new();
    static string Case=>Environment.GetEnvironmentVariable("SVS_LIVE_CASE")??"";
    static readonly HashSet<string> reported=new();
    static void Check(string line){
        File.AppendAllText(Path.Combine(folder,"observe.txt"),Time.unscaledTime.ToString("F3",C)+" "+line+"\n");
    }
    static void Once(string line){if(reported.Add(line))Check(line);}
    static void SoundPlayed(GameSoundHeader.EnumSeCueSystem __0){if(liveStarted)Check("sound "+__0);}
    internal static void ObserveRender(Camera __0){
        if(liveStarted && Case=="lookout" && __0!=null && !reported.Contains("return") && Time.frameCount%4==0 && field!=null && field.unit_control_!=null){
            var tr=__0.transform;
            var p=field.unit_control_.GetPosition();
            var a=field.unit_control_.GetRpgUnit()?.GetModelAnimator();
            if(a==null)return;
            var q=tr.rotation;
            var f=Vector3.Angle(tr.forward,p+new Vector3(5,3,0)-tr.position);
            var b=Vector3.Angle(tr.forward,p+new Vector3(0,.92f,0)-tr.position);
            var state=a.GetCurrentAnimatorStateInfo(0);
            var v=tr.position;
            Check(FormattableString.Invariant($"frame {Time.unscaledTime-liveSince:F3} {f:F3} {b:F3} {q.x:F5} {q.y:F5} {q.z:F5} {q.w:F5} {state.shortNameHash} {state.normalizedTime:F4} {a.speed:F2} {a.enabled} {v.x:F4} {v.y:F4} {v.z:F4}"));
            return;
        }
        if(!liveStarted || __0==null || __0!=Camera.main || Time.frameCount%6!=0 || Case!="forest")return;
        var cam=__0.transform;
        var angle=Vector3.Angle(cam.forward,new Vector3(0,20,-42)-cam.position);
        if(Time.unscaledTime-liveSince>4 && Time.unscaledTime-liveSince<8)Check("render "+angle);
    }
    static DbNpcLayout? enabledLayout;
    static void PrepareLiveNpc(){
        if(Case!="npc" && Case!="patrolnpc")return;
        for(int i=0;i<DbDataManager.GetNpcLayoutMax();i++){
            var row=DbDataManager.GetNpcLayout(i);
            if(row==null||row.dungeon_id_!=LiveMap||row.npc_id_==0||row.talk_pattern_id_==null)continue;
            foreach(uint id in row.talk_pattern_id_){
                if(id==0 || DbDataManager.SearchNpcTalk(id)==null)continue;
                Check($"candidate layout {row.IdNumber} point {row.locate_} npc {row.npc_id_} talk {id}");
                if(enabledLayout==null)enabledLayout=row;
                break;
            }
        }
        if(enabledLayout==null)return;
        new Harmony("svs.audit.layout").Patch(AccessTools.Method(typeof(RpgCore),"GetNpcLayoutData"),postfix:new HarmonyMethod(typeof(DialogueAudit),nameof(EnableLayout)));
    }
    static void EnableLayout(uint __0,ref DbNpcLayout __result){
        if(__result==null && enabledLayout!=null && __0==enabledLayout.locate_ && RpgCore.GetDungeonDatabase()?.IdNumber==LiveMap){
            __result=enabledLayout;Once("enabled layout "+enabledLayout.IdNumber);
        }
    }
    static void StartLive(){

        new Harmony("svs.audit.lua").Patch(AccessTools.Method(typeof(GameSound),"PlaySystemSE"),postfix:new HarmonyMethod(typeof(DialogueAudit),nameof(SoundPlayed)));
        liveStarted=true;liveSince=Time.unscaledTime;
        Check("ready "+LiveMap);
        if(Case=="console" || Case=="panel" || Case=="lookout" || Case.StartsWith("patrol") || Case.StartsWith("watch"))return;
        if(Case=="battle"){
            if(Outcome.Length!=0)PrepareOutcome();
            var formation=DbPlayerCore.GetPartySave().FormationSave;
            foreach(var id in (uint[])formation.PartnerMember)if(id!=0)DbPlayerCore.OutPartnerMember(id);
            foreach(var id in (uint[])formation.BattleMember)if(id!=0 && id!=OutcomeHero)DbPlayerCore.OutBattleMember(id);
            var status=DbPlayerCore.GetPartyLeaderCharaStatus();
            for(int i=0;i<DbDataManager.GetUnlockMax();i++){
                var row=DbDataManager.GetUnlock(i);
                if(row==null||row.key_chara_id_!=OutcomeHero || !DbCharaSaveAccessor.CheckUnlock(status.GetCharaSave(),row))continue;
                var skill=DbUnlockAccessor.GetSkill(row);
                if(skill==null || !DbSkillAccessor.IsSkillTypeCombo(skill) || !DbSkillAccessor.IsComboStart(skill))continue;
                status.SetComboStart(TrialCombo,row);
                Check("equipped "+skill.IdNumber);
                break;
            }
            if(!RpgCore.ShiftRpgEventBattle(placementBattle))throw new InvalidOperationException("Battle request");
            return;
        }
        for(int i=0;i<DbDataManager.GetUnlockMax();i++){
            var row=DbDataManager.GetUnlock(i);
            if(row==null||row.key_chara_id_!=5)continue;
            var sk=DbUnlockAccessor.GetSkill(row);
            if(sk?.IdNumber==5001)learning.Add(row);
            if(sk!=null)Check($"skill {sk.IdNumber} level {row.key_level_} known {DbCharaSaveAccessor.CheckUnlock(field.unit_control_.GetRpgUnit().GetCharaSave(),row)}");
        }
        for(uint i=1100;i<1201;i++){
            var q=DbDataManager.SearchQuest(i);
            if(q!=null && DbPlayerCore.IsQuestOccur(i) && !DbPlayerCore.IsQuestAccept(i))Check($"available {i} {q.Name}");
        }
        foreach(var t in Obj.FindObjectsOfType<MapColliderComponent>()){
            var l=t.locator_type_;var col=t.collider_game_object_?.GetComponent<Collider>();
            if(l!=null && col!=null)Check($"locator {((int)l.locator_type_id_+1)*1000000+l.number_} {l.name_} {l.position_} @ {col.bounds.center} {col.bounds.size} {t.IsActive()} {col.isTrigger}");
        }
        Check("at "+field.unit_control_.GetPosition());
        for(uint i=0;i<RpgCore.GetPointNpcCount();i++){
            var point=RpgCore.GetPointNpc(i);if(point==null)continue;
            Check($"npcPoint {i} {point.GetNpcID()} {point.GetLocatorData()?.position_} talk={point.IsNpcTalkExist()}");
        }
    }
    static int devKey;
    static double releaseKey;
    static void DevInput(bool press){
        var k=Keyboard.current??throw new InvalidOperationException("Keyboard");
        var bytes=new byte[k.stateBlock.alignedSizeInBytes];
        if(press)foreach(var key in new[]{Key.LeftCtrl,Key.F11})bytes[(int)key/8]|=(byte)(1<<((int)key%8));
        if(press && devKey==1 && File.Exists(Path.Combine(folder,"edit-key")))
            bytes[(int)Key.LeftShift/8]|=(byte)(1<<((int)Key.LeftShift%8));
        var queue=AccessTools.DeclaredMethod(System.Reflection.Assembly.Load("SvsStandSaves").GetType("SvsStand.MenuSmoke",true)!,"QueueState");
        queue.Invoke(null,new object?[]{k,bytes,null});
        Check($"ctrl-f11 {press} focus {Application.isFocused}");
    }
    static bool LiveTick(){
        if(!liveStarted || finished)return false;
        double now=Time.unscaledTime,dt=now-liveSince;
        if(Case=="panel")return PanelTick(dt);
        if(Case=="lookout")return LookoutTick(dt);
        if(Case.StartsWith("watch"))return WatchTick(dt);
        if(Case.StartsWith("patrol"))return PatrolTick(dt);
        if(Case=="console"){
            if(dt>45)throw new TimeoutException("Console test");
            if(releaseKey>0){
                if(now>=releaseKey){DevInput(false);releaseKey=0;devKey++;}
                return true;
            }
            if(File.Exists(Path.Combine(folder,"dev-"+devKey))){
                if(devKey==(File.Exists(Path.Combine(folder,"edit-key"))?3:2)){Check("done");Finish(null);return true;}
                DevInput(true);releaseKey=now+.2;
            }
            return true;
        }
        if(Case=="forest" && reported.Contains("exit")){
            if(dt>16 || (dt>12 && WorldManager.GetWorldManager()!=null)){Check("done");Finish(null);}
            return true;
        }
        if(Case=="battle"){
            if(Outcome.Length!=0)return ObserveOutcome(now,dt);
            if(battleClosed==0 && arena?.BattleLinkData?.result_type_==BattleLinkData.ResultType.VICTORY){
                if(winSince==0){winSince=now;Check("victory");}
                var pulse=(int)(now/.22)%4;
                Packet(face:now-winSince>2?(pulse==0?32:pulse==2?64:0):0);
                if(now-winSince>18)throw new TimeoutException("Battle result UI");
                return true;
            }
            if(dt>55)throw new TimeoutException("Lua battle");
            if(battleClosed>0 && now-battleClosed>1){Check("done");Finish(null);return true;}
            if(BattleMain.Exists && RpgCore.GetRpgUnitBattleEnemyListCount()==1){
                var enemy=RpgCore.GetRpgUnitBattleEnemyList(0);
                if(enemy!=null && enemy.GetCharaID()==7310){
                    var body=arena?.GetBattleEnemy(enemy);
                    var user=arena?.MainPlayerProduction?.RpgUnit;
                    Once($"enemy {enemy.GetCharaID()} level {enemy.GetLevel()} hp {enemy.GetNowHp()}");
                    if(body!=null && now>liveNext && combatStart>0 && now-combatStart<7){
                        liveNext=now+.12;
                        Check($"body {body.transform.position} unit {enemy.transform.position} model {enemy.GetModelObject()?.transform.position} hp {enemy.GetNowHp()} form {user?.IsTrans()}");
                    }
                }
            }
            return false;
        }
        if(now>liveNext){
            liveNext=now+.2;
            if(Case=="treasure" || Case=="npc" || Case=="scene" || Case=="lever"){
                var panel=Obj.FindObjectOfType<Game.UI.GameUiHelp>();
                if(panel!=null && panel.IsRunning()){panel.Close(false);Check("tutorial dismissed");}
                if(field!=null)Once($"position {field.unit_control_?.GetPosition()} part {field.part_base_component_?.GetIl2CppType()?.Name}");
            }
            var u=field.unit_control_?.GetRpgUnit();
            if(u!=null){
                var p=u.GetTotalParameter();
                Once($"player {u.GetCharaID()} HP {u.GetNowHp()} STR {p?.Str} trans {u.IsTrans()} stock {DbPlayerCore.GetHaveItemStock(200502)}");
                foreach(var row in learning)Once($"learned {row.data_id_} {DbCharaSaveAccessor.CheckUnlock(u.GetCharaSave(),row)}");
                Once("accepted 1190 "+DbPlayerCore.IsQuestAccept(1190));
                var a=u.GetModelAnimator();
                if(a!=null && dt<2 && Case=="forest")foreach(var c in a.runtimeAnimatorController.animationClips){if(c!=null && c.name.Contains("_DG_") && a.HasState(0,Animator.StringToHash(c.name)))Once("anim "+c.name);}
                if(a!=null)foreach(var clip in a.GetCurrentAnimatorClipInfo(0)){
                    if(clip.clip!=null)Once($"clip {clip.clip.name} state {a.GetCurrentAnimatorStateInfo(0).shortNameHash}");
                }
            }
            foreach(var e in Obj.FindObjectsOfType<GameEffect>())if(e!=null && e.IsSetup() && e.IsPlaying())Once($"effect {e.name} {e.transform.position}");
            if(Case=="forest" && dt>=5.6 && dt<=7.5)foreach(var fx in Obj.FindObjectsOfType<GameEffectHandle>()){
                if(fx!=null && fx.IsPlayingDraw())Once($"playing {fx.name} {fx.transform.position}");
            }
            for(int i=0;i<Math.Min(128,RpgCore.GetListRpgUnitNpcMax());i++){
                var n=RpgCore.GetListRpgUnitNpcUnit(i);
                if(n!=null && n.gameObject.activeInHierarchy)Once($"npc {i+1} {n.name} {n.transform.position} model {n.GetModelObject()?.transform.position} unit {field.UnitGetRpgUnitToMapUnit(n)?.GetPosition()}");
            }
        }
        if(Case=="forest"){
            if(dt<2.1 && dt>1.3 && reported.Add("ui"))ScreenCapture.CaptureScreenshot(Path.Combine(folder,"notify.png"));
            if(dt>4.35 && reported.Add("line"))ScreenCapture.CaptureScreenshot(Path.Combine(folder,"line.png"));
            if(dt<4.2 && Time.frameCount%5==0)foreach(var t in Obj.FindObjectsOfType<MapColliderComponent>()){
                if(t.locator_type_?.name_=="MapLocator_SWITCH_1")Once($"switch {t.IsActive()} {t.locator_type_.position_} @ {t.collider_game_object_.GetComponent<Collider>().bounds.center}");
            }
            if(dt>5 && dt<8 && Time.frameCount%6==0 && Camera.main!=null){
                var cam=Camera.main.transform;
                Check("angle "+Vector3.Angle(cam.forward,new Vector3(0,20,-42)-cam.position));
            }
            if(dt>7.7 && reported.Add("in"))field.TeleportPosition(new Vector3(4.03f,0,-7.35f),0,true);
            if(dt>8.9 && reported.Add("out"))field.TeleportPosition(new Vector3(0,0,-40.42f),0,true);
            if(dt>10 && reported.Add("change"))Check("change "+field.UnitChangeControlUi(true));
        }
        int face=0;
        if(Case=="forest" && dt>11 && reported.Add("exit"))Check("world "+RpgCore.ShiftRpgWorld());
        if(Case=="forest" && dt>11)return true;
        if(Case=="lever" && dt>11){
            if(reported.Add("lever"))field.TeleportPosition(new Vector3(23.55f,0,2.25f),0,true);
            if(dt>11.8 && (int)(dt*4)%2==0)face=Interact();
            Once("interact "+field.ui_interact_kind_now_);
        }
        if(Case=="scene"){
            if(dt>1 && reported.Add("adv"))Check("adv "+field.EventStart(DbDataManager.SearchQuest(1230)));
            if(dt>1 && Time.frameCount%6==0){
                ReadPage();
                if(talk!=null && talk.isActiveAndEnabled && talk.IsSetup() && !string.IsNullOrWhiteSpace(talk.GetStringBody())){
                    Once("text "+talk.GetStringBody());
                    if(reported.Add("captured")){lineSince=now;ScreenCapture.CaptureScreenshot(Path.Combine(folder,"adv.png"));}
                }
            }
            if(lineSince>0 && now-lineSince>1){Check("done");Finish(null);return true;}
        }
        if(Case=="treasure"){
            if(dt>2.9 && reported.Add("chest"))field.TeleportPosition(new Vector3(-49.19f,8f,-11.9f),0,true);
            if(dt>3.9 && dt<7.2 && (int)(dt*4)%2==0)face=Interact();
            if(dt>7.2 && (int)(dt*5)%2==0)face=32;
            Once("interact "+field.ui_interact_kind_now_);
            if(dt>6.1 && reported.Add("chest-shot"))ScreenCapture.CaptureScreenshot(Path.Combine(folder,"chest.png"));
        }
        if(Case=="town" || Case=="npc"){
            if(dt>1.3 && reported.Add("talk")){
                for(uint i=0;i<RpgCore.GetPointNpcCount();i++){
                    var point=RpgCore.GetPointNpc(i);if(point==null||!point.IsNpcTalkExist()||point.GetLocatorData()==null)continue;
                    var dest=point.GetLocatorData().position_-Vector3.forward*1.1f;
                    Check("goto "+dest);field.TeleportPosition(dest,0,true);break;
                }
            }
            if(dt>6.1 && dt<7.3 && (int)(dt*5)%2==0)face=Interact();
            Once("interact "+field.ui_interact_kind_now_);
            if(dt>8.3 && reported.Add("npc-shot"))ScreenCapture.CaptureScreenshot(Path.Combine(folder,"npc.png"));
        }
        Packet(face:face);
        if(dt>(Case=="forest"?14:Case=="scene"?24:11)){Check("done");Finish(null);}
        return true;
    }
    static double combatStart,battleClosed,lastCombo,lineSince,winSince;
    static bool LiveCombat(BattlePlayerProduction player){
        if(Case!="battle")return false;
        double now=Time.unscaledTime;
        if(combatStart==0){
            combatStart=now;
            Check("main");
            if(RpgCore.GetRpgUnitBattleEnemyListCount()!=1 || RpgCore.GetRpgUnitBattleEnemyList(0)?.GetNowHp()!=288)throw new Exception("Expected one weak enemy");
        }
        Packet();
        if(Outcome.Length!=0){PlayOutcome(player,now-combatStart);return true;}
        if(now-combatStart<6.45 || now-lastCombo<1.6)return true;
        var hero=player.RpgUnit;
        var input=player.battle_input_control_.GetBattleInputStatus;
        hero.SetNowAp(hero.GetMaxAp());
        var skill=hero.GetComboStartSkill(TrialCombo)??DbDataManager.SearchSkill(5013);
        Once($"combo {skill?.IdNumber} ready {input.BattleActionFlag.IsComboSkillAble()}");
        if(skill!=null && input.BattleActionFlag.IsComboSkillAble()){
            foreach(var handler in player.battle_input_control_.battle_input_accept_manager_.list_battle_input_actions_){
                if(handler.TryCast<ComboInputAccept>() is {} combo){
                    lastCombo=now;
                    Check("use "+skill.IdNumber);
                    bool start=DbSkillAccessor.IsComboStart(skill);
                    combo.ComboAction(input,start?BattleCombo.COMBO_STATE.kStartAttack:BattleCombo.COMBO_STATE.kComboAttack1,TrialCombo,skill,start);
                    break;
                }
            }
        }
        if(now-combatStart>17)throw new TimeoutException("Combo");
        return true;
    }
}
public sealed class RenderedAudit : MonoBehaviour {
    public RenderedAudit(IntPtr ptr):base(ptr){}
    void OnGUI(){if(Event.current.type==EventType.Repaint)DialogueAudit.ObserveRender(Camera.main);}
}

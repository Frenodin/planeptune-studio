// Compiled into the isolated observer only. Read the game's own damage and outcome.
public sealed partial class DialogueAudit {
    static readonly string Outcome=Environment.GetEnvironmentVariable("SVS_LIVE_OUTCOME")??"";
    static uint OutcomeHero=>Outcome=="next"?19u:5u;
    static double outcomeAt;
    static uint requested;
    static RpgUnit? observedHero,observedFoe;
    static void PrepareOutcome(){
        if(Outcome!="exe" && Outcome!="loss" && Outcome!="escape" && Outcome!="next")throw new InvalidOperationException("Unknown test");
        var audit=new Harmony("svs.audit.outcome");
        audit.Patch(AccessTools.DeclaredMethod(typeof(RpgCalculate),"ApplyCalcEffect"),postfix:new HarmonyMethod(typeof(DialogueAudit),nameof(ObservedDamage)));
        audit.Patch(AccessTools.DeclaredMethod(typeof(BattlePlayerProduction),"SetUseSkill"),postfix:new HarmonyMethod(typeof(DialogueAudit),nameof(ObservedSkill)));
        if(OutcomeHero!=5){
            if(!DbPlayerCore.IsInPartyMember(OutcomeHero))DbPlayerCore.InPartyMember(OutcomeHero,false);
            DbPlayerCore.InBattleMember(OutcomeHero,0);DbPlayerCore.SetPartyLeader(OutcomeHero,true);
        }
        var status=DbPlayerCore.GetPartyLeaderCharaStatus();
        if(status.GetCharaID()!=OutcomeHero)throw new Exception("Party leader");
        if(Outcome=="exe"){
            status.SetLevel(40);bool learned=false;
            DbCharaSaveAccessor.LevelUpUnlock(status.GetCharaSave(),40,true,ref learned);
            status.UpdateStatus();
        }
        Check("prepare "+Outcome+" "+status.GetCharaID());
    }
    static void ObservedSkill(BattlePlayerProduction __instance,DbSkill __0){
        if(__0!=null)Check($"selected {__instance.RpgUnit?.GetCharaID()} {__0.IdNumber} {__0.SkillType}");
    }
    static void ObservedDamage(RpgUnit __0,DbCalculateCharaResult __1){
        if(__0==null || __1==null)return;
        var skill=__1.UseSkill;
        Check($"applied {__1.UseCharaStatus?.GetCharaID()} {__0.GetCharaID()} {skill?.IdNumber} {skill?.SkillType} {__0.GetNowHp()}");
        if(Outcome=="exe" && outcomeAt==0 && requested!=0 && skill?.IdNumber==requested &&
            skill.SkillType==DefDatabase.SkillType.EXE_DRIVE && __0.GetCharaID()==7310 && __0.GetNowHp()<288)
            outcomeAt=Time.unscaledTime;
    }
    static bool ObserveOutcome(double now,double dt){
        if(dt>52)throw new TimeoutException("Outcome "+Outcome);
        if(combatStart==0)return false;
        if(arena!=null && arena.BattleResult!=null){
            var result=arena.BattleResult.GetBattleResult();
            var link=arena.BattleLinkData?.result_type_;
            Once($"result {result} link {link} fixed {arena.BattleResult.IsBattleResultFixed()}");
            if(outcomeAt==0 && ((Outcome=="loss" && result==BattleLinkData.ResultType.LOSS) ||
                (Outcome=="escape" && result==BattleLinkData.ResultType.ESCAPE))){
                Check($"outcome {result} hp {observedHero?.GetNowHp()} foe {observedFoe?.GetNowHp()}");
                outcomeAt=now;
            }
        }
        // Closing during the EXE animation can destroy the camera before BattleMain.
        // Only advance the result screen after the game has fixed victory.
        if(Outcome=="exe" && outcomeAt!=0 && battleClosed==0){
            if(arena?.BattleResult?.IsBattleResultFixed()==true && arena.BattleResult.GetBattleResult()==BattleLinkData.ResultType.VICTORY)
                Packet(face:(int)((now-outcomeAt)/.24)%3==0?64:0);
            return true;
        }
        if(outcomeAt!=0 && (Outcome=="exe"?now-battleClosed>1:now-outcomeAt>(Outcome=="next"?1.1:5))){
            Check("done");Finish(null);return true;
        }
        if(now-combatStart>25 && outcomeAt==0 && Outcome!="exe")throw new TimeoutException("No result "+Outcome);
        return false;
    }
    static void PlayOutcome(BattlePlayerProduction player,double elapsed){
        var u=player.RpgUnit;
        var m=RpgCore.GetRpgUnitBattleEnemyList(0);
        if(observedHero==null){
            observedHero=u;observedFoe=m;
            Check($"solo {u.GetCharaID()} hp {u.GetNowHp()} vs {m.GetCharaID()} {m.GetLevel()} {m.GetNowHp()}");
            if(m.GetCharaID()!=7310 || u.GetCharaID()!=OutcomeHero || m.GetLevel()!=1)throw new Exception("Unexpected actors");
            if(Outcome=="loss")u.SetNowHp(1);
            if(Outcome=="exe" || Outcome=="next")u.SetNowExeDriveGauge(u.GetMaxExeDriveGauge());
        }
        if(outcomeAt!=0)return;
        var body=arena!.GetBattleEnemy(m);
        if(body==null)return;
        var direction=Vector3.ProjectOnPlane(body.transform.position-player.transform.position,Vector3.up);
        var cam=Camera.main;
        if(Outcome=="next"){
            string mesh=u.GetModelObject()?.transform.Find("Studio.Visual")?.GetComponentInChildren<SkinnedMeshRenderer>(true)?.sharedMesh?.name??"-";
            var param=u.GetTotalParameter();
            Once($"form {u.GetCharaID()} {u.IsTrans()} {mesh} {param.Str} {param.Vit}");
            if(u.IsTrans() && mesh=="rb_71f6d5a7bd29b7dc315413b2b591acbc")outcomeAt=Time.unscaledTime;
            return;
        }
        if(Outcome=="escape"){
            var area=arena.BattleArea;
            var escape=area.BattleAreaEscape;
            if(Time.unscaledTime>liveNext){
                liveNext=Time.unscaledTime+.6;
                Check($"retreat {player.transform.position} time {escape.area_escape_time_} entered {escape.BattleAreaHitEnter} execute {escape.BattleAreaExecute}");
            }
            Packet(0,-1);return;
        }
        if(requested==0 && direction.magnitude>1.3f && cam!=null && u.GetNowHp()>0){
            var forward=Vector3.ProjectOnPlane(cam.transform.forward,Vector3.up).normalized;
            Packet(Vector3.Dot(direction.normalized,Vector3.Cross(Vector3.up,forward)),Vector3.Dot(direction.normalized,forward));return;
        }
        if(Outcome=="loss"){Once("remaining "+u.GetNowHp());return;}
        if(elapsed<.45 || requested!=0)return;
        var skill=u.GetExeDriveSkill();
        if(skill==null || skill.SkillType!=DefDatabase.SkillType.EXE_DRIVE)throw new Exception("No EXE equipped");
        var input=player.battle_input_control_.GetBattleInputStatus;
        if(!input.BattleActionFlag.IsExeDriveAble() || !u.IsUseExeDrive())return;
        foreach(var handler in player.battle_input_control_.battle_input_accept_manager_.list_battle_input_actions_){
            if(handler.TryCast<ExeDriveInputAccept>() is {} exe){
                requested=skill.IdNumber;Check($"request {requested} {u.GetNowExeDriveGauge()}");
                exe.ExeDriveStart(input);return;
            }
        }
    }
}

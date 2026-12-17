using System;
using System.Collections.Generic;
using System.IO;
using HarmonyLib;
using UnityEngine;

public sealed partial class DialogueAudit
{
    private static uint Setting(string key)=>uint.Parse(Environment.GetEnvironmentVariable("SVS_EDITOR_SKILL_"+key)??"0");
    private static readonly uint trialSkill=Setting("ID"), trialHero=Setting("HERO"), trialLevel=Setting("LEVEL"), trialUnlock=Setting("UNLOCK");
    private static readonly uint trialAlly=trialHero==5 ? 1u : 5u;
    private const DefDatabase.ComboKey TrialCombo=DefDatabase.ComboKey.KEY_1;
    private const DefDatabase.ComboStage TrialStage=DefDatabase.ComboStage.SECOND;
    private const DefDatabase.TacticalSkillKey TrialTactical=DefDatabase.TacticalSkillKey.KEY_1;
    private static DbSkill? trialMove;
    private static RpgUnit? performer, dogoo;
    private static bool commanded, selected, completed, trialCinemaHit;
    private static double firstArenaFrame, commandTime, completedAt;
    private static int appliedCount;
    private const string TrialPhoto="Первое применение.png";
    private static readonly Dictionary<IntPtr,(IntPtr user,IntPtr victim,uint skill)> trialRolls=new();

    static partial void InstallAssignedSkillCheck(Harmony h)
    {
        if (trialSkill==0) return;
        void Watch(Type type,string method,string? pre,string? post) {
            HarmonyMethod? Callback(string? name)=>name==null ? null : new HarmonyMethod(typeof(DialogueAudit),name){priority=Priority.Last};
            h.Patch(AccessTools.DeclaredMethod(type,method),prefix:Callback(pre),postfix:Callback(post));
        }
        Watch(typeof(BattlePlayerProduction),"SetUseSkill",null,nameof(TrialSelected));
        Watch(typeof(BattleDamageCalculate),"CinemaSetUp",nameof(TrialCinema),null);
        Watch(typeof(BattleDamageCalculate),"CinemaDamage",nameof(TrialCinemaHit),nameof(TrialCinemaEnd));
        Watch(typeof(BattleDamageCalculate),"Damage",null,nameof(TrialRoll));
        Watch(typeof(RpgCalculate),"ApplyCalcEffect",nameof(TrialBeforeEffect),nameof(TrialApplied));
    }

    static partial void PrepareSkillFighter()
    {
        if (trialSkill==0) return;
        var grant=DbDataManager.SearchUnlock(trialUnlock);
        trialMove=grant==null ? null : DbUnlockAccessor.GetSkill(grant);
        if (grant==null || grant.key_chara_id_!=trialHero || grant.key_level_>trialLevel || trialMove?.IdNumber!=trialSkill)
            throw new InvalidDataException("The exported unlock does not match the requested fighter and level");
        bool revive=trialMove.SkillEffect==DefDatabase.SkillEffect.REVIVE;
        if (!DbPlayerCore.IsInPartyMember(trialHero)) DbPlayerCore.InPartyMember(trialHero,false);
        DbPlayerCore.InBattleMember(trialHero,0);
        if (DbPlayerCore.GetPartyLeader()!=trialHero) DbPlayerCore.SetPartyLeader(trialHero,true);
        var formation=DbPlayerCore.GetPartySave().FormationSave;
        foreach (var id in (uint[])formation.PartnerMember) if (id!=0) DbPlayerCore.OutPartnerMember(id);
        foreach (var id in (uint[])formation.BattleMember) if (id!=0 && id!=trialHero) DbPlayerCore.OutBattleMember(id);
        if (revive) {
            if (!DbPlayerCore.IsInPartyMember(trialAlly)) DbPlayerCore.InPartyMember(trialAlly,false);
            DbPlayerCore.InBattleMember(trialAlly,1);
        }
        var status=DbPlayerCore.GetPartyLeaderCharaStatus();
        if (status?.GetCharaID()!=trialHero || DbPlayerCore.GetBattleMemberID(0)!=trialHero)
            throw new InvalidOperationException("The requested hero is not leading the isolated party");
        var save=status.GetCharaSave();
        status.SetLevel((int)trialLevel);
        bool learned=false; DbCharaSaveAccessor.LevelUpUnlock(save,trialLevel,true,ref learned);
        status.UpdateStatus();
        if (status.GetLevel()!=trialLevel || !DbCharaSaveAccessor.CheckUnlock(save,grant))
            throw new InvalidOperationException("The hero has not learned this skill at the requested level");
        if (DbSkillAccessor.IsSkillTypeCombo(trialMove)) {
            if (DbSkillAccessor.IsComboStart(trialMove)) status.SetComboStart(TrialCombo,grant);
            else status.SetComboSlotUnlock(TrialCombo,TrialStage,grant);
        } else if (trialMove.SkillType==DefDatabase.SkillType.SP_SKILL) status.SetTacticalSkillSlot(TrialTactical,grant);
        else {
            // The first learned EXE is the native selected slot. Reorder only this temporary save.
            int first=-1, at=-1;
            for (int i=0;i<save.UnlockCount;i++) {
                var existing=DbCharaSaveAccessor.GetUnlockSkill(save,(uint)i);
                if (first<0 && existing?.SkillType==DefDatabase.SkillType.EXE_DRIVE) first=i;
                if (save.Unlock[i]==grant.IdNumber) at=i;
            }
            if (at<0 || first<0) throw new InvalidDataException("No learned EXE slot");
            uint old=save.Unlock[first]; save.Unlock[first]=grant.IdNumber; save.Unlock[at]=old;
            status.database_exedrive_skill_=trialMove;
        }
        Notice("assigned.learned",$"hero={trialHero}|level={status.GetLevel()}|skill={trialMove.IdNumber}|unlock={grant.IdNumber}|learnLevel={grant.key_level_}");
    }

    static partial void StageSkillOpponent(DbBattleSet encounter)
    {
        if (trialSkill==0 || encounter?.BattleID!=placementBattle) return;
        var slots=encounter.EnemyTable.Enemy;
        if (slots.Pointer==DbDataManager.SearchBattle(placementBattle).EnemyTable.Enemy.Pointer)
            throw new InvalidDataException("Expected a private encounter copy");
        var pin=slots[0]; slots[0]=new DbBattleEnemy {enemy_id_=DogooID,pin_point_=pin.pin_point_,position_x_=pin.position_x_,position_z_=pin.position_z_};
        for (int i=1;i<slots.Length;i++) slots[i]=new DbBattleEnemy();
        encounter.enemy_pop_count_=1;
    }

    private static DbSkill Equipped(RpgUnit u)
    {
        if (trialMove!.SkillType==DefDatabase.SkillType.EXE_DRIVE) return u.GetExeDriveSkill();
        if (trialMove.SkillType==DefDatabase.SkillType.SP_SKILL) return u.GetTacticalSkillSlotSkill(TrialTactical);
        return DbSkillAccessor.IsComboStart(trialMove) ? u.GetComboStartSkill(TrialCombo) : u.GetComboSlotSkill(TrialCombo,TrialStage);
    }

    static partial void DriveAssignedSkill(BattlePlayerProduction player,BattleEnemyProduction enemy,ref bool handled)
    {
        if (trialSkill==0) return;
        handled=true;
        if (completed) return;
        var u=player.RpgUnit;
        var input=player.battle_input_control_.GetBattleInputStatus;
        double now=Time.realtimeSinceStartupAsDouble;
        if (performer==null) {
            performer=u; dogoo=enemy.RpgUnit; firstArenaFrame=now;
            if (u.GetCharaData().IdNumber!=trialHero || u.GetLevel()!=trialLevel || RpgCore.GetRpgUnitBattleEnemyListCount()!=1 ||
                dogoo.GetCharaData().IdNumber!=DogooID || dogoo.GetLevel()!=1 || dogoo.GetNowHp()!=288 || dogoo.GetMaxHp()!=288)
                throw new InvalidDataException("The arena must contain the selected hero and one level-1 Dogoo (288 HP)");
            u.SetNowAp(u.GetMaxAp());
            if (trialMove!.SkillType==DefDatabase.SkillType.EXE_DRIVE) u.SetNowExeDriveGauge(u.GetMaxExeDriveGauge());
            if (Equipped(u)?.IdNumber!=trialSkill) throw new InvalidDataException("The battle slot does not contain the learned skill");
            if (trialMove.SkillEffect==DefDatabase.SkillEffect.HEAL) u.SetNowHp(Math.Max(1,u.GetMaxHp()/2));
            if (trialMove.SkillEffect==DefDatabase.SkillEffect.REVIVE) RpgCore.GetRpgUnitChara(DbDataManager.SearchCharaPlayer(trialAlly,false)).SetNowHp(0);
            Notice("assigned.arena",$"hero={trialHero}|level={u.GetLevel()}|unit={u.GetInstanceID()}|equipped={Equipped(u).IdNumber}|enemy={DogooID}|victim={dogoo.GetInstanceID()}|enemyLevel={dogoo.GetLevel()}|hp={dogoo.GetNowHp()}|enemies=1");
        }
        double effectTimeout=trialMove!.SkillType==DefDatabase.SkillType.EXE_DRIVE ? 40 : 12;
        if ((!commanded && now-firstArenaFrame>18) || (commanded && now-commandTime>effectTimeout))
            throw new InvalidOperationException($"No confirmed application of #{trialSkill} (selected={selected}, command={commanded})");
        var aim=Vector3.ProjectOnPlane(enemy.transform.position-player.transform.position,Vector3.up);
        if (aim.magnitude>1.35f && !commanded && Camera.main!=null) {
            var forward=Vector3.ProjectOnPlane(Camera.main.transform.forward,Vector3.up).normalized;
            Packet(Vector3.Dot(aim.normalized,Vector3.Cross(Vector3.up,forward)),Vector3.Dot(aim.normalized,forward)); return;
        }
        Packet();
        if (commanded || now-firstArenaFrame<.45) return;
        var flag=input.BattleActionFlag;
        var skill=Equipped(u);
        foreach (var handler in player.battle_input_control_.battle_input_accept_manager_.list_battle_input_actions_) {
            if (DbSkillAccessor.IsSkillTypeCombo(skill) && handler.TryCast<ComboInputAccept>() is {} combo) {
                if (!flag.IsComboSkillAble() || !ComboInputAccept.CheckComboSkillCost(input,skill)) return;
                bool start=DbSkillAccessor.IsComboStart(skill);
                StartCommand(skill,now);
                combo.ComboAction(input,start ? BattleCombo.COMBO_STATE.kStartAttack : BattleCombo.COMBO_STATE.kComboAttack1,TrialCombo,skill,start); return;
            }
            if (skill.SkillType==DefDatabase.SkillType.SP_SKILL && handler.TryCast<SpSkillInputAccept>() is {} sp) {
                if (!flag.IsTacticalSkillAble() || !sp.CheckUseTacticalSkill(input,skill)) return;
                StartCommand(skill,now);
                if (!sp.StartTacticalSkill(input,TrialTactical)) throw new InvalidOperationException("The native SP command was refused");
                return;
            }
            if (skill.SkillType==DefDatabase.SkillType.EXE_DRIVE && handler.TryCast<ExeDriveInputAccept>() is {} exe) {
                if (!flag.IsExeDriveAble() || !u.IsUseExeDrive()) return;
                StartCommand(skill,now); exe.ExeDriveStart(input); return;
            }
        }
    }

    private static void StartCommand(DbSkill skill,double now)
    {
        commanded=true; commandTime=now;
        Notice("assigned.command",$"unit={performer!.GetInstanceID()}|hero={trialHero}|skill={skill.IdNumber}|type={(int)skill.SkillType}");
    }
    private static void MarkSelected(RpgUnit unit,DbSkill skill)
    {
        if (!commanded || selected || unit?.Pointer!=performer?.Pointer || skill?.IdNumber!=trialSkill) return;
        selected=true;
        Notice("assigned.selected",$"unit={unit!.GetInstanceID()}|hero={trialHero}|skill={skill.IdNumber}|action={skill.ActionName}");
    }
    private static void TrialSelected(BattlePlayerProduction __instance,DbSkill __0)=>MarkSelected(__instance.RpgUnit,__0);
    private static void TrialCinema(RpgUnit __0,DbSkill __2)=>MarkSelected(__0,__2);
    private static void TrialCinemaHit()
    {
        var cinema=BattleDamageCalculate.CinemaCalcEffect;
        trialCinemaHit=selected && cinema?.UseSkill?.IdNumber==trialSkill && cinema.UseUnitCount>0 && cinema.UseUnit[0]?.Pointer==performer?.Pointer;
    }
    private static void TrialCinemaEnd()=>trialCinemaHit=false;
    private static void TrialRoll(RpgUnit __0,RpgUnit __1,DbSkill __2,ref DbCalculateCharaResult __5)
    {
        if (selected && !completed && __0?.Pointer==performer?.Pointer && __1!=null && __2!=null && __5!=null)
            trialRolls[__5.Pointer]=(__0!.Pointer,__1.Pointer,__2.IdNumber);
    }
    private static void TrialBeforeEffect(RpgUnit __0,DbCalculateCharaResult __1,out uint __state)
    {
        __state=uint.MaxValue;
        if (!selected || completed || __0==null || __1?.UseSkill?.IdNumber!=trialSkill || DbCalculateCharaResultAccessor.IsMiss(__1)) return;
        var effect=trialMove!.SkillEffectTarget;
        if (effect==DefDatabase.SkillEffectTarget.ENEMY && __0.Pointer!=dogoo!.Pointer) return;
        if (effect==DefDatabase.SkillEffectTarget.OWN && __0.Pointer!=performer!.Pointer) return;
        if (effect==DefDatabase.SkillEffectTarget.FRIEND && __0.GetCharaData()?.IdNumber!=trialHero && __0.GetCharaData()?.IdNumber!=trialAlly) return;
        var cinema=BattleDamageCalculate.CinemaCalcEffect;
        bool owner=trialRolls.TryGetValue(__1.Pointer,out var pair) && pair.user==performer!.Pointer && pair.victim==__0.Pointer && pair.skill==trialSkill;
        if (!owner && __1.UseCharaStatus?.Pointer!=performer!.GetCharaStatus().Pointer &&
            !(cinema?.UseSkill?.IdNumber==trialSkill && cinema.UseUnitCount>0 && cinema.UseUnit[0]?.Pointer==performer.Pointer &&
              cinema.TgtUnitCount>0 && cinema.TgtUnit[0]?.Pointer==__0.Pointer && (trialCinemaHit || cinema.TgtResult[0]?.Pointer==__1.Pointer))) return;
        __state=__0.GetNowHp();
    }
    private static void TrialApplied(RpgUnit __0,DbCalculateCharaResult __1,uint __state)
    {
        if (__state==uint.MaxValue || completed) return;
        uint after=__0.GetNowHp();
        string kind;
        switch (trialMove!.SkillEffect) {
            case DefDatabase.SkillEffect.ATTACK: if (after>=__state) return; kind="hit"; break;
            case DefDatabase.SkillEffect.HEAL: if (after<=__state) return; kind="heal"; break;
            case DefDatabase.SkillEffect.REVIVE: if (__state!=0 || after==0) return; kind="revive"; break;
            default:
                bool applied=false;
                if (__1.EffectUnusual!=null) foreach(var status in __1.EffectUnusual) if (status!=null && status.IdNumber!=0) applied=true;
                if (!applied || DbCalculateCharaResultAccessor.CheckFlag(__1,DefDatabase.CalculateResultFlag.RESIST)) return;
                kind="status"; break;
        }
        completed=true; appliedCount++; completedAt=Time.realtimeSinceStartupAsDouble;
        Notice("assigned.applied",$"hero={performer!.GetCharaData().IdNumber}|level={performer.GetLevel()}|unit={performer.GetInstanceID()}|skill={__1.UseSkill.IdNumber}|target={__0.GetCharaData().IdNumber}|victim={__0.GetInstanceID()}|hp0={__state}|hp1={after}|kind={kind}|count={appliedCount}");
        Time.timeScale=0; ScreenCapture.CaptureScreenshot(Path.Combine(folder,TrialPhoto));
    }

    static partial void EndAssignedSkillTrial(ref bool handled)
    {
        if (!completed) return;
        handled=true;
        if (!File.Exists(Path.Combine(folder,TrialPhoto)) && Time.realtimeSinceStartupAsDouble-completedAt<1.5) return;
        Finish(null);
    }
}

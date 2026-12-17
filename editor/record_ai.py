"""Preserve native AI branches and target-switch arrays. Edit only existing action slots."""
import copy
import math
import struct
from pathlib import PurePosixPath
from editor_text import tr

ACTIONS={"short_range_":("Вблизи","Near"),"middle_range_":("Средняя","Medium"),
         "long_range_":("Вдали","Far"),"compulsory_action_":("Обязат.","Forced"),"support_action_":("Помощь","Support")}
TUNING=[
    ("AttackAction","wait_time_","Пауза атаки, с","Attack delay, s"),
    ("AttackAction","wait_time_lag_","Разброс, с","Delay variance, s"),
    ("AttackAction","compulsory_probability_","Обязательная, %","Forced action, %"),
    ("Range","short_to_middle_","Граница ближней","Near threshold"),
    ("Range","middle_to_long_","Граница средней","Medium threshold"),
    ("Range","forced_attack_","Радиус атаки","Forced range"),
    ("FollowTarget","move_speed_","Скорость погони","Chase speed"),
    ("FollowTarget","approaching_limit_distance_","Сближение","Approach limit"),
    ("FollowTarget","update_interval_","Слежение, с","Tracking, s"),
    ("SearchTiming","wait_start_","Старт поиска, с","Initial delay, s"),
    ("SearchTiming","wait_restart_","Повтор поиска, с","Retry delay, s"),
    ("HatePoint","range_short_","Приоритет вблизи","Near priority"),
    ("HatePoint","range_middle_","Приоритет средней","Medium priority"),
    ("HatePoint","range_long_","Приоритет вдали","Far priority"),
    ("EnemyCommonAction","escape_range_","Отступление","Escape range"),
    ("EnemyCommonAction","circular_orbit_range_","Радиус обхода","Orbit range")]


class Behaviors:
    def __init__(self,a,enemies):
        self.a=a
        self.enemies=enemies
        self.paths={}
        self.trees={}
        for p,*_ in a.db.execute(a.query+"a.asset glob '*/BattleAI/Enemy/*.asset'",("MonoBehaviour",)):
            n=int(PurePosixPath(p).stem)
            if n in enemies:self.paths[n]=p
        self.actions={r["action_name_type_"]:r["action_name_"] for r in a.rows("DbActionName")[1]}

    def tree(self,n):
        if n not in self.trees:
            self.trees[n]=self.a.asset(self.paths[n],"MonoBehaviour")[1].read_typetree()
        return self.trees[n]

    def slots(self,n):
        from records import field
        allowed=set()
        for i in self.paths:
            if self.enemies[i]["chara_action_id_"]!=self.enemies[n]["chara_action_id_"]:continue
            for b in self.tree(i)["AIList"]:
                for k in ACTIONS:
                    for move in b["AttackAction"][k]:allowed.update(move["action_name_"])
        labels={i:f"#{i} · {self.actions.get(i,'—')}" for i in sorted(allowed)}
        for j,b in enumerate(self.tree(n)["AIList"]):
            prefix=f"{j+1} · "
            def scalar(path,value,ru,en,lo=0,hi=100000):
                key=f"b{j}_"+"_".join(map(str,path))
                if type(value)==float:
                    shown=format(value,".7g")
                    f=field(key,prefix+ru,prefix+en)
                else:
                    shown=value
                    f=field(key,prefix+ru,prefix+en,lo,hi)
                return (j,path,f,shown,lo,hi)
            branch=b["ConditionBranch"]
            if branch["type_"]==1:
                for k in ("low_","high_"):
                    yield scalar(("ConditionBranch","hp_",k),branch["hp_"][k],
                                 "HP от, %" if k=="low_" else "HP до, %","HP min, %" if k=="low_" else "HP max, %",0,100)
            for section,k,ru,en in TUNING:
                value=b[section][k]
                yield scalar((section,k),value,ru,en,-10000 if section=="HatePoint" else 0,100 if k=="compulsory_probability_" else 100000)
            for group,names in ACTIONS.items():
                for index,move in enumerate(b["AttackAction"][group]):
                    path=("AttackAction",group,index)
                    ru,en=(x+f" {index+1}" for x in names)
                    yield scalar(path+("probability_",),move["probability_"],ru+" %",en+" %",0,100)
                    for slot,code in enumerate(move["action_name_"]):
                        label=prefix+tr(ru,en)+f" · {slot+1}"
                        f=field(f"b{j}_{group}{index}_{slot}",label,label,0,9999,labels)
                        yield j,path+("action_name_",slot),f,code,0,9999

    def apply(self,n,values):
        tree=copy.deepcopy(self.tree(n))
        for j,path,f,original,lo,hi in self.slots(n):
            value=values[f["key"]]
            if str(original)==str(value):continue
            target=tree["AIList"][j]
            for k in path[:-1]:target=target[k]
            if isinstance(original,str):
                value=float(value.replace(",","."))
                if not math.isfinite(value) or not lo<=value<=hi:raise ValueError(f["label"]+f" · {lo}…{hi}")
                value=struct.unpack("<f",struct.pack("<f",value))[0]
            target[path[-1]]=value
        for j,b in enumerate(tree["AIList"]):
            if b["Range"]["short_to_middle_"]>b["Range"]["middle_to_long_"]:raise ValueError(tr("Проверьте границы дистанций.","Check distance thresholds."))
            hp=b["ConditionBranch"]["hp_"]
            if b["ConditionBranch"]["type_"]==1 and hp["low_"]>hp["high_"]:raise ValueError("HP")
            for group,names in ACTIONS.items():
                def total(t):return sum(r["probability_"] for r in t["AttackAction"][group])
                expected=total(self.tree(n)["AIList"][j])
                if total(b)!=expected:raise ValueError(f"{j+1} · {tr(*names)} · "+tr("нужна сумма ","expected total ")+str(expected))
        return tree


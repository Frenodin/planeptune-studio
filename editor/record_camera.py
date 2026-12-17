"""Expose the per-mode native BattleCameraSettings distances and transitions."""
import struct
from editor_text import tr

FILE="BattleCameraSettings.asset"
FIELDS=[
 ("camera_offset_distance_","Дистанция","Distance",.1,50),
 ("camera_offset_vertical_","Смещение Y","Vertical offset",-20,20),
 ("camera_offset_horizontal_","Смещение X","Horizontal offset",-20,20),
 ("smooth_step_settings_.movement_speed_","Скорость движения","Movement speed",0,200),
 ("smooth_step_settings_.rotation_speed_","Скорость вращения","Rotation speed",0,200),
 ("tilt_settings_.speed_","Скорость наклона","Tilt speed",0,200),
 ("standard_character_change_transition_time_","Смена героя, с","Switch actor, s",0,30),
 ("tactical_skill_transition_time_","Спецнавык, с","Skill transition, s",0,30),
 ("elimination_initial_transition_time_","Поражение, с","Elimination, s",0,30)]
for prefix,ru,en in [("standard","Фокус","Focus"),("locked_pov","Захват","Target"),("death","Гибель","Death"),("gameover","Финал","Game over")]:
    for k,r,e in [("distance","дистанция","distance"),("vertical","Y","Y"),("horizontal","X","X")]:
        FIELDS.append((prefix+"_focus_performance_settings_."+k+"_offset_",ru+" · "+r,en+" · "+e,-50,50))


def settings(a):
    src,obj=a.asset(FILE,"MonoBehaviour")
    tree=obj.read_typetree()
    return src["asset"],tree,{r["mode_"]+1:dict(r,id_=r["mode_"]+1) for r in tree["settings_"]}


def cell(row,key):
    *parent,k=key.split(".")
    for p in parent:row=row[p]
    return row,k


def defaults(row):
    result={}
    for path,ru,en,lo,hi in FIELDS:
        obj,k=cell(row,path)
        result[path]=format(obj[k],".7g")
    return result


def apply(tree,row,v):
    original=defaults(row)
    target=next(t for t in tree["settings_"] if t["mode_"]==row["mode_"])
    for path,ru,en,lo,hi in FIELDS:
        if v[path]==original[path]:continue
        value=float(v[path].replace(",","."))
        if not lo<=value<=hi:raise ValueError(tr(ru,en)+f" · {lo}…{hi}")
        obj,k=cell(target,path)
        obj[k]=struct.unpack("<f",struct.pack("<f",value))[0]


"""Resolve authored world actors against the user's installed SvS database."""
import json
import math
from pathlib import Path
from catalog import game_assets
from donor_world import check
from editor_text import tr
from world_links import project_surface


def compile_actors(game,placed,ground):
    actors=[v for v in placed if v["kind"] in ("npc","enemy") and v["record"]!=0]
    if not actors:return [],b""
    check(game and len(actors)<=512,tr("Максимум 512 активных персонажей на участке","Up to 512 actors per section"))
    result=[]
    with game_assets(Path(game)) as assets:
        rows={k:{r["id_"]:r for r in assets.rows(t)[1]} for k,t in (("enemy","DbCharaEnemy"),("npc","DbCharaPlayer"))}
        models=assets.equipment_models
        controllers={Path(p).stem:p for (p,) in assets.db.execute(
            "select distinct asset from aliases where asset like '%/Model/Chara/%/Animation/Base/%.controller' order by asset")}
        for v in actors:
            key=v["id"]
            kind=v["kind"]
            number=v["record"]
            label=f"{kind} #{number} · {key[:6]}"
            check(type(number) is int and number in rows[kind],label+" · "+tr("Нет в каталоге SvS","Missing SvS record"))
            check(all(type(v[k]) in (int,float) and math.isfinite(v[k]) and abs(v[k])<=100000 for k in ("x","y","z","yaw","scale")) and .01<=v["scale"]<=100,label)
            entry=rows[kind][number]
            code=f"C{entry['base_model_num_']:04}"
            model=models[f"{code}_{entry['base_color_num_']:03}"]["asset"]
            position=[v[k] for k in "xyz"]
            project_surface(position,ground,label)
            mode=v.get("movement",0)
            check(type(mode) is int and 0<=mode<=3,label)
            aim=list(position)
            pace,sight=2,9
            if mode:
                pace,sight=v.get("pace",2),v.get("sight",9)
                check(not v.get("blocksPath") and type(pace) in (float,int) and type(sight) in (float,int)
                      and .1<=pace<=12 and 1<=sight<=100,label+" · AI")
                if mode!=2:
                    aim=[v.get("patrolX"),v.get("patrolY",position[1]),v.get("patrolZ")]
                    check(all(type(n) in (int,float) and abs(n)<=100000 for n in aim),label)
                    project_surface(aim,ground,label+" · "+tr("Патруль","Patrol"))
                    check(math.dist(aim,position)>=.6,label+" · "+tr("Укажите вторую точку патруля","Choose a second patrol point"))
            names=assets.names["enemy" if kind=="enemy" else "hero",number]
            result.append(dict(id=key,kind=kind,record=number,position=position,movement=mode,goal=aim,pace=pace,sight=sight,yaw=v["yaw"]%360,
                scale=v["scale"]*entry["size_adjust_"]/100,model=model,controller=controllers.get(code,""),
                name=tr(names["name"],names["en"]),disabled=bool((v.get("logic") or {}).get("disabled"))))
    return result,json.dumps(dict(version=1,actors=result),ensure_ascii=False,allow_nan=False,separators=(",",":")).encode()

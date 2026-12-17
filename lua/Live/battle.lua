function timer(e)
  local arena=svs.battle.get()
  if not arena or not arena.playing then return end
  local h=svs.hero.get()
  local m=svs.enemy.get(7310)
  if not m then print("no enemy");return end
  local step=1+(svs.state.get("step") or 0)
  svs.state.set("step",step)
  print("combat",step,m.id,m.level,m.hp,m.position.x,m.position.y,m.position.z,h and h.id or 0,h and h.form or "?")
  if step==1 then
    assert(m.level==1 and m.hp==288)
    svs.battle.hp(m.handle,260)
    svs.enemy.move(m.handle,m.position.x+0.65,m.position.y,m.position.z)
  elseif step==2 then svs.battle.damage(m.handle,17)
  elseif step==3 then svs.form.set(5,"hdd")
  elseif step==5 then svs.form.set(5,"normal")
  elseif step==6 then svs.battle.hp(m.handle,1)
  end
end
function battle_start(e) print("begin",e.map,svs.battle.get().active) end
function battle_end(e) print("end",e.map,svs.battle.get().active,e.result) end
function battle_hit(e) print("hit",e.source,e.target,e.before,e.hp,e.damage,e.skill) end

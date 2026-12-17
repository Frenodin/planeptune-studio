function battle_start(e)
  svs.state.set("phase", 0)
  print("audit.start", e.map, svs.battle.get().active)
end
function skill_used(e)
  print("audit.skill", e.id, e.hero, e.exe)
end
function battle_hit(e)
  print("audit.hit", e.source, e.target, e.skill, e.before, e.hp, e.damage)
end
function battle_end(e)
  print("audit.end", e.map, e.result, svs.battle.get().active)
end
function form_changed(e)
  local hero = svs.hero.get(e.id)
  print("audit.form", e.id, e.form, hero and hero.form or "-")
end
function timer(e)
  local battle = svs.battle.get()
  if not battle or not battle.playing then return end
  local h = svs.hero.get()
  if not h then return end
  print("audit.tick", h.id, h.hp, h.form, h.str, h.vit)
  if h.id ~= 19 then return end
  local phase = svs.state.get("phase") or 0
  if phase == 0 and h.form == "normal" then
    svs.state.set("phase", 1)
    svs.form.set(19, "hdd")
  elseif phase == 1 and h.form == "hdd" then
    svs.state.set("phase", 2)
    svs.form.set(19, "next")
  end
end

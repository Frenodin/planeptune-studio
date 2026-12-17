function field_enter(e)
  svs.ui.notify("Lua · NPC")
  svs.message.send("local.receiver","test","payload")
  svs.message.send("local.lua.probe","echo","ok")
end
function timer(e)
  if e.map==0 then return end
  local h=svs.hero.get()
  if not h then return end
  local n=(svs.state.get("n") or 0)+1
  svs.state.set("n",n)
  local npc=svs.npc.get()
  if npc then print("npc",npc.id,npc.position.x,npc.position.z) end
  print("hero",h.id,h.hp,h.str,h.form,n)
  if n==2 and npc then svs.npc.move(npc.id,npc.position.x+0.5,npc.position.y,npc.position.z)
  elseif n==3 then svs.hero.stat(h.id,"str",7);svs.hero.stat(h.id,"hp",-12)
  elseif n==4 then svs.hero.heal(h.id,10);svs.inventory.give(200502,1)
  elseif n==5 then svs.skill.learn(h.id,5001,2)
  elseif n==6 then svs.quest.start(1190)
  elseif n==7 then svs.sound.play("DUNGEON_SWITCH")
  end
end

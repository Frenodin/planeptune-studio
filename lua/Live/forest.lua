function field_enter(e)
  svs.ui.notify("Lua · 101001")
  svs.message.send("local.receiver","test","payload")
  svs.message.send("local.lua.probe","echo","ok")
end
function timer(e)
  if e.map==0 then return end
  local h=svs.hero.get()
  if not h then print("missing");h={id=5,hp=0,str=0,form="?"} end
  local n=(svs.state.get("n") or 0)+1
  svs.state.set("n",n)
  print("hero",h.id,h.hp,h.str,h.form,n)
  local obj=svs.object.get(16000001)
  local zone=svs.trigger.get(16000001)
  if obj and zone then print("switch",obj.position.x,zone.active) end
  if n==1 then svs.ui.notify("Lua · 101001")
  elseif n==2 then svs.trigger.enable(16000001,false)
  elseif n==3 then svs.trigger.enable(16000001,true);svs.object.move(16000001,23.55,0,3.17)
  elseif n==4 then svs.dialogue.say("Lua","Live test")
  elseif n==5 then svs.animation.play(h.id,"10021_DG_StnbyMotion_Start_C0500")
  elseif n==6 then svs.camera.focus(0,20,-42,1.2)
  elseif n==7 then svs.effect.play("EF_BT_CO_003",0,1,-40)
  elseif n==8 then svs.sound.play("DUNGEON_SWITCH")
  end
end

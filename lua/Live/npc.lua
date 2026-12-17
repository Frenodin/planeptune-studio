function timer(e)
  if e.map==0 then return end
  local npc=svs.npc.get()
  if not npc then print("no npc");return end
  local n=(svs.state.get("n") or 0)+1
  svs.state.set("n",n)
  print("npc",npc.id,npc.position.x,npc.position.z)
  if n==2 then svs.npc.move(npc.id,npc.position.x+0.5,npc.position.y,npc.position.z) end
end

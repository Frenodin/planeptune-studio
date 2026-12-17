function object_interact(e)
  local obj=svs.object.get(e.id)
  print("interact",e.kind,e.number,obj and obj.name or "missing")
end

-- Subscribe to field.enter and timer. Run only on an open, flat stretch of map 101001.
svs.on("field.enter",function(e)
    print("map",e.map)
    if e.map == 101001 then svs.state.set("sent",false) end
end)

svs.on("timer",function(e)
    if e.map ~= 101001 or svs.state.get("sent") or svs.battle.get().active then return end
    local actor = svs.enemy.get(110)
    if not actor then return end
    local p = actor.position
    svs.enemy.route(actor.handle,1.5,p.x+0.85,p.y,p.z,p.x+0.85,p.y,p.z+0.7)
    svs.state.set("sent",true)
end)

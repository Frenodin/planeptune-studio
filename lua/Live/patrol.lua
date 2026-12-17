local id = MAP_ID
local actor = svs.KIND
svs.on("timer",function(e)
    if e.map ~= id then return end
    local u = actor.get()
    if not u then print("waiting") return end
    local n = (svs.state.get("n") or 0)+1
    svs.state.set("n",n)
    local p = u.position
    print("sample",n,u.id,u.handle,p.x,p.y,p.z)
    if n==2 then
        actor.route(u.handle,1.5,p.x+0.85,p.y,p.z,p.x+0.85,p.y,p.z+0.7)
    elseif n==5 then
        actor.route(u.handle,0.6,p.x-1.6,p.y,p.z,p.x-1.6,p.y,p.z-1.4)
    end
end)
svs.on("field.enter",function(e)
    if e.map==id then svs.ui.panel("fault","Проверка","Probe",1,1,"Ошибка","Fail") end
end)
svs.on("ui.click",function(e)
    if e.key=="fault" then error("intentional patrol test") end
end)

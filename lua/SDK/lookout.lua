-- Map 101001, Nepgear's field animator C0500. Subscribe to field.enter, ui.click and scene.end.
local function button(running)
    svs.ui.panel("lookout","Дозор","Lookout",running and 1 or 0,1,
        running and "Прервать" or "Начать сцену",running and "Cancel" or "Start scene")
end

svs.on("field.enter",function(e)
    print("lookout",e.map)
    if e.map == 101001 then button(false) end
end)

svs.on("ui.click",function(e)
    if e.key ~= "lookout" or e.map ~= 101001 then return end
    if e.value == 1 then
        svs.scene.cancel("vista")
        return
    end
    local hero = svs.hero.get()
    if not hero or hero.id ~= 5 then
        svs.ui.notify(e.language=="ru" and "Выберите Непгир" or "Select Nepgear")
        return
    end
    local p = hero.position
    button(true)
    svs.scene.begin("vista")
    svs.camera.focus(p.x+5,p.y+3,p.z,4)
    svs.animation.play(hero.id,"10021_DG_StnbyMotion_Start_C0500")
    svs.scene.wait(1.35)
    svs.scene.shot(p.x+1.6,p.y+1.55,p.z+3.4,p.x,p.y+0.92,p.z,0.4)
    svs.dialogue.say(e.language=="ru" and "Непгир" or "Nepgear",
        e.language=="ru" and "Путь свободен." or "All clear.")
    svs.scene.wait(1.05)
    svs.scene.finish()
end)

svs.on("scene.end",function(e)
    if e.key ~= "vista" then return end
    print("vista",e.reason)
    button(false)
end)

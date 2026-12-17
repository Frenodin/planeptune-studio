local function meter(value)
    svs.ui.panel("route","Маршрут","Route",value,4,
        value < 4 and "Следующий этап" or "Отключить мод",
        value < 4 and "Next stage" or "Disable mod")
end

svs.on("field.enter",function(e)
    meter(svs.state.get("stage") or 1)
end)

svs.on("ui.click",function(e)
    if e.key ~= "route" then return end
    print("route",e.slot,e.language,e.value)
    if e.value == 4 then
        svs.mod.disable()
        return
    end
    svs.state.set("stage",e.value+1)
    meter(e.value+1)
end)

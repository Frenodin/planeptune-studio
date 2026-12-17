local function draw(count)
    svs.ui.panel("streak","Серия","Streak",count,5,"Действие","Action")
end
svs.on("field.enter",function()
    draw(svs.state.get("count") or 0)
end)
svs.on("ui.click",function(e)
    if e.key ~= "streak" then return end
    local count = (svs.state.get("count") or 0) % 5 + 1
    svs.state.set("version",1)
    svs.state.set("count",count)
    print("legacy",count)
    draw(count)
end)

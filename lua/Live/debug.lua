svs.on("timer",function(e)
    local map = svs.map.get().id
    local before = svs.state.get("calls") or 0
    local after = before + 1
    svs.state.set("calls",after)
    print("tick",map,before,after)
end)

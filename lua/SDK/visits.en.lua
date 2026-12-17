svs.on("field.enter", function(e)
    local n = (svs.state.get("visits") or 0) + 1
    svs.state.set("visits", n)
    svs.ui.notify("Map #" .. e.map .. " · visit " .. n)
end)

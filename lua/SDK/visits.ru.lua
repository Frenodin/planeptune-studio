svs.on("field.enter", function(e)
    local n = (svs.state.get("visits") or 0) + 1
    svs.state.set("visits", n)
    svs.ui.notify("Карта #" .. e.map .. " · посещение " .. n)
end)

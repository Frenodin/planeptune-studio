svs.on("field.enter", function(e)
    local labels = { [108001] = "Lobby" }
    local function caption(id)
        return labels[id] or ("Map #" .. id)
    end
    local visits = (svs.state.get("visits") or 0) + 1
    svs.state.set("visits", visits)
    local line = caption(e.map) .. " / " .. visits
    print(line)
    svs.ui.notify(line)
end)

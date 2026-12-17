svs.on("message", function(e)
    if e.sender == "local.sender" and e.name == "map" then
        svs.ui.notify(e.value)
    end
end)

svs.on("object.interact", function(e)
    if e.map ~= 108001 or e.id ~= 11000003 then return end
    local chest = svs.object.get(e.id)
    if type(chest) == "table" then
        print("target", chest.name, e.id)
    end
end)

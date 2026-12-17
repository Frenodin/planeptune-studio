svs.on("enemy.spawn", function(e)
    if e.id == 110 then
        local unit = svs.enemy.get(e.handle)
        if unit then print("HP", unit.hp) end
    end
end)

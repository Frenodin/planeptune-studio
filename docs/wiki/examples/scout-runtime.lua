svs.on("enemy.spawn", function(e)
    local ref = e.enemy or e.handle
    if not ref then return end
    local foe = svs.enemy.get(ref)
    if not foe or not foe.hp then return end
    local tag = foe.hp < 300 and "Scout" or "Guard"
    print(tag .. " #" .. foe.id .. " / " .. foe.hp .. " HP")
end)

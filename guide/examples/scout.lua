svs.on("enemy.spawn", function(e)
    local foe = svs.enemy.get(e.enemy)
    if not foe or not foe.hp then return end
    local tag = foe.hp < 300 and "Scout" or "Guard"
    print(tag .. " #" .. e.enemy .. " / " .. foe.hp .. " HP")
end)

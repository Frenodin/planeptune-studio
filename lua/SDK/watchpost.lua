-- Subscribe to field.enter, ui.click and inventory.changed.
local key = "outpost"
local function draw(q)
    local ru = q.claimed and "Награда получена" or q.stage == q.total and "Забрать награду"
        or q.stage == 0 and "Проверить связь" or "Отправить отчёт"
    local en = q.claimed and "Reward claimed" or q.stage == q.total and "Claim reward"
        or q.stage == 0 and "Test radio" or "Send report"
    svs.ui.panel(key,q.ru,q.en,q.stage,q.total,ru,en)
end

svs.on("field.enter",function(e)
    if e.map ~= 101001 then print("outside",e.map) return end
    local created = svs.quest.create(key,"Дежурство на посту","Watch duty",2,200502,1)
    local q = svs.quest.status(key)
    print("watch",created,q.stage,q.claimed)
    draw(q)
end)

svs.on("ui.click",function(e)
    if e.key ~= key or e.map ~= 101001 then return end
    local q = svs.quest.status(key)
    if not q or q.stage ~= e.value then return end
    if q.stage < q.total then
        if svs.quest.advance(key,e.value) then
            q = svs.quest.status(key)
            print("advanced",q.stage)
            draw(q)
        end
    else
        print("claim",svs.quest.claim(key))
    end
end)

svs.on("inventory.changed",function(e)
    if e.id ~= 200502 or svs.map.get().id ~= 101001 then return end
    local q = svs.quest.status(key)
    if q and q.claimed then draw(q) end
end)

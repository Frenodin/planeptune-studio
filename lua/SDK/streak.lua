-- Subscribe to field.enter and ui.click. Keep the mod ID when upgrading.
local get, set = svs.state.get, svs.state.set
local goal = 5

local function score(n)
    assert(type(n) == "number" and n % 1 == 0 and n >= 0 and n <= goal, "Invalid streak")
    return n
end

local function loadScores()
    local version = get("version")
    if version == 2 then
        local current, best = score(get("streak")), score(get("best"))
        assert(best >= current, "Invalid best score")
        return current, best
    end
    assert(version == 1 or version == nil, "Unsupported streak version")
    assert(get("streak") == nil and get("best") == nil, "Conflicting streak data")
    local count = get("count")
    if version == nil and count == nil then count = 0 end
    local current = score(count)
    if version == 1 then print("migrate",1,2,current) end
    set("count",nil)
    set("streak",current)
    set("best",current)
    set("version",2)
    return current, current
end

local function draw(current,best)
    svs.ui.panel("streak","Серия","Streak",current,goal,
        current == goal and "Новая серия" or "Действие",
        current == goal and "New streak" or "Action")
    svs.ui.panel("best","Рекорд","Best",best,goal,"Отключить мод","Disable mod")
end

svs.on("field.enter",function(e)
    local current,best = loadScores()
    print("enter",e.map,current,best)
    draw(current,best)
end)

svs.on("ui.click",function(e)
    if e.key == "best" then
        svs.mod.disable()
        return
    end
    if e.key ~= "streak" then return end
    local current,best = loadScores()
    current = current % goal + 1
    best = math.max(current,best)
    set("streak",current)
    set("best",best)
    print("step",current,best)
    draw(current,best)
end)

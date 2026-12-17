"""Source for the embedded bilingual examples. No game files or downloads needed."""
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parent
TOPICS = [
    ("События и интерфейс", "Events and UI"), ("Герои и формы", "Heroes and forms"),
    ("Предметы", "Items"), ("NPC и карты", "NPCs and maps"),
    ("Бой и навыки", "Battle and skills"), ("Квесты и диалоги", "Quests and dialogue"),
    ("Камера и эффекты", "Camera and effects"), ("Состояние и связь модов", "State and messages"),
    ("Схемы боя", "Battle graphs"), ("Генерация правил", "Generate rules"),
    ("Каталог", "Catalog"),
]
KINDS = [("Lua · F5", "Lua · F5"), ("Схема", "Graph"), ("Python SDK", "Python SDK"),
         ("Фильтр каталога", "Catalog filter")]

# Title pair, level, event, result pair, expected first command or log, body.
LUA = [
("Номер карты при входе","Map ID on entry",0,"field.enter","Надпись Map #108001 в журнале","Map #108001 in the log","Map #108001",
 'print("Map #" .. e.map)'),
("Уведомление при выходе","Exit notification",0,"field.leave","Команда с номером покидаемой карты","Command with the departing map ID","ui.notify",
 'svs.ui.notify("Leaving " .. e.map)'),
("Панель прогресса","Progress panel",1,"field.enter","Панель со значением 2 из 5 в списке команд","Panel command with progress 2 of 5","ui.panel",
 'svs.ui.panel("trail", "Путь", "Trail", 2, 5, "Далее", "Next")'),
("Закрыть панель по кнопке","Dismiss a panel on click",1,"field.enter","После F5 выберите ui.click и нажмите F5 ещё раз. Появится ui.close","After F5 select ui.click and run again for ui.close","ui.panel",
 'svs.ui.panel("tip", "Совет", "Hint", 1, 1, "Закрыть", "Close")', 
 'svs.on("ui.click", function(e)\n    if e.key == "tip" then svs.ui.close(e.key) end\nend)'),
("Уведомление только один раз","One-time welcome",1,"field.enter","Повторный F5 уже не выводит Welcome","A second F5 no longer sends Welcome","ui.notify",
 'if svs.state.get("welcomed") then return end\nsvs.ui.notify("Welcome")\nsvs.state.set("welcomed", true)'),

("Проверить уровень героя","Check a hero level",0,"field.enter","У тестового героя уровень 1","The sample hero is level 1","Level 1",
 'local hero = svs.hero.get(1)\nif hero then print("Level " .. hero.level) end'),
("Вылечить героя при входе","Heal on entry",0,"field.enter","Запрос на 10 HP для героя №1","Request 10 HP for hero #1","hero.heal",
 'if svs.hero.get(1) then svs.hero.heal(1, 10) end'),
("Прибавка к силе в бою","Battle strength bonus",1,"battle.start","Прибавка к STR, возможен пересчёт игрой","STR command, subject to game recalculation","hero.stat",
 'local h = svs.hero.get(1)\nif h and h.level >= 1 then svs.hero.stat(1, "str", 2) end'),
("Запросить форму HDD","Request HDD",1,"battle.start","Запрос hdd для героя №5. Проверьте доступность формы в игре","Request hdd for hero #5. Verify availability in game","form.set",
 'svs.form.set(5, "hdd")'),
("Вернуть обычную форму","Restore normal form",1,"battle.end","Запрос normal после боя","Request normal after battle","form.set",
 'svs.form.set(5, "normal")'),

("Проверить наличие предмета","Check an inventory entry",0,"field.enter","В локальном снимке нет данных о предмете","Item data is absent locally","No inventory snapshot",
 'local item = svs.inventory.get(200502)\nprint(item and "Found" or "No inventory snapshot")'),
("Разовая выдача предмета","One-time item request",1,"field.enter","Один запрос на предмет №200502. Флаг фиксирует запрос, не получение","One request for #200502. The flag records the request only","inventory.give",
 'if svs.state.get("sent") then return end\nsvs.inventory.give(200502, 1)\nsvs.state.set("sent", true)'),
("Подарок в вестибюле","Lobby gift",1,"field.enter","На каждом входе в 108001 запрашиваются два предмета","Request two items on each entry to 108001","inventory.give",
 'if e.map == 108001 then svs.inventory.give(200502, 2) end'),
("Разобрать изменение запаса","Inspect stock changes",1,"inventory.changed","F5 показывает отсутствие delta. В игре выводится разница","F5 reports missing delta. In game it logs the change","No delta",
 'if e.delta == nil then print("No delta") else print(e.id, e.delta) end'),
("Награда за второй вход","Gift on second entry",2,"field.enter","При первом F5 получаем 1. При втором запрашиваем один предмет","First F5 prints 1. Second requests one item","1",
 'local n = (svs.state.get("arrivals") or 0) + 1\nsvs.state.set("arrivals", n)\nprint(n)\nif n == 2 then svs.inventory.give(200502, 1) end'),

("Прочитать карту из снимка","Read current map",0,"timer","Карта 108001 из текущего состояния","Map 108001 from current state","108001",
 'local m = svs.map.get()\nif m then print(m.id) end'),
("Записать экземпляр NPC","Log NPC instance",0,"npc.interact","В журнале тестовый handle 110","Log test handle 110","NPC 110",
 'print("NPC " .. e.handle)'),
("Две точки маршрута NPC","Two-point NPC route",2,"npc.interact","Запрос маршрута для e.handle со скоростью 1,5. Замените координаты перед игрой","Route request for e.handle at speed 1.5. Adapt coordinates before game use","npc.route",
 'svs.npc.route(e.handle, 1.5, 0, 1, -40, 2, 1, -40)'),
("Вернуть управление NPC","Release an NPC",1,"npc.interact","Команда возврата обычного поведения","Restore default behavior command","npc.resume",
 'svs.npc.resume(e.handle)'),
("Подписать вход в зону","Label a trigger entry",1,"trigger.enter","Уведомление с картой и ID зоны","Notification with map and zone ID","ui.notify",
 'svs.ui.notify("Zone " .. e.map .. "/" .. e.id)'),

("Здоровье Слайну","Slaynu health",0,"enemy.spawn","В локальном снимке 288 HP","Local snapshot shows 288 HP","HP 288",
 'local u = svs.enemy.get(e.handle)\nif u and u.id == 110 then print("HP", u.hp) end'),
("Урон по цели","Damage log",0,"battle.hit","Журнал показывает 1 единицу тестового урона","The log shows 1 test damage","Damage 1",
 'print("Damage", e.damage)'),
("Порог здоровья","Health threshold",1,"timer","При полном HP выводится Safe","At full HP prints Safe","Safe",
 'local u = svs.enemy.get(110)\nif u then print(u.hp * 2 <= u.maxHp and "Low" or "Safe") end'),
("Проверить изучение навыка","Request skill learning",1,"field.enter","Команда для героя №1 и навыка №2011 на уровне 31. В игре требуется DbUnlock","Command for hero #1 and skill #2011 at level 31. Game requires DbUnlock","skill.learn",
 'svs.skill.learn(1, 2011, 31)'),
("Отличить EXE от навыка","Distinguish EXE use",1,"skill.used","F5 показывает отсутствие флага. В игре выводится тип","F5 reports a missing flag. The game supplies the type","EXE flag missing",
 'if e.exe == nil then print("EXE flag missing") else print(e.exe and "EXE" or "Skill", e.id) end'),

("Реплика на карте","Map greeting",0,"field.enter","Запрос реплики от Непгир","Request a line from Nepgear","dialogue.say",
 'if e.map == 108001 then svs.dialogue.say("Nepgear", "Welcome!") end'),
("Проверить сюжетный квест","Check story quest",0,"field.enter","Локально нет записи #1230","Quest #1230 is absent locally","No quest snapshot",
 'print(svs.quest.get(1230) and "Available data" or "No quest snapshot")'),
("Создать своё поручение","Create a custom quest",1,"field.enter","true при первом создании, false при повторе","true at creation, false on repeat","true",
 'print(svs.quest.create("steps", "Два шага", "Two steps", 2, 200502, 1))'),
("Два этапа поручения","Advance a two-stage quest",2,"trigger.enter","Два нажатия F5 показывают 1 и 2. Дальше этап не растёт","Two F5 runs show 1 and 2. Further calls stop at 2","1",
 'svs.quest.create("path", "Тропа", "Trail", 2, 200502, 1)\nlocal q = svs.quest.status("path")\nsvs.quest.advance("path", q.stage)\nprint(svs.quest.status("path").stage)'),
("Забрать награду один раз","Claim a reward once",2,"object.interact","Первый F5 запрашивает награду, второй не повторяет запрос","First F5 requests a reward. Second skips the request","quest.reward",
 'svs.quest.create("chest", "Тайник", "Cache", 1, 200502, 1)\nsvs.quest.advance("chest", 0)\nsvs.quest.claim("chest")'),

("Фокус на точке","Focus on a position",0,"field.enter","Команда фокуса на две секунды","Two-second focus command","camera.focus",
 'svs.camera.focus(0, 1, -40, 2)'),
("Сигнал переключателя","Switch sound",0,"object.interact","Запрос звука DUNGEON_SWITCH","DUNGEON_SWITCH cue request","sound.play",
 'svs.sound.play("DUNGEON_SWITCH")'),
("Эффект в точке","Place an effect",1,"trigger.enter","Команда эффекта. В игре ресурс должен быть загружен","Effect command. The game needs the asset loaded","effect.play",
 'svs.effect.play("EF_BT_CO_003", 0, 1, -40)'),
("Короткий план камеры","Short camera shot",2,"field.enter","В журнале scene.play с переходом и ожиданием","Log shows scene.play with a transition and wait","scene.play",
 'svs.scene.begin("bridge")\nsvs.scene.shot(2, 3, 4, 0, 1, 0, 0.4)\nsvs.scene.wait(1)\nsvs.scene.finish()'),
("Завершить свою сцену","Cancel an owned scene",1,"field.leave","Запрос отмены bridge. Реальная остановка требует активной сцены этого мода","Cancel bridge. Actual cancellation requires a running scene owned by this mod","scene.cancel",
 'svs.scene.cancel("bridge")'),

("Счётчик по картам","Count visits per map",1,"field.enter","Повторный F5 увеличивает номер входа для этой карты","Repeat F5 to increment the map-specific counter","1",
 'local k = "visits." .. e.map\nlocal n = (svs.state.get(k) or 0) + 1\nsvs.state.set(k, n)\nprint(n)'),
("Удалить значение","Delete a state value",0,"battle.end","После удаления в журнале nil","Log shows nil after removal","nil",
 'svs.state.set("round", 1)\nsvs.state.set("round", nil)\nprint(svs.state.get("round"))'),
("Обновить формат состояния","Migrate state format",2,"field.enter","Версия 2 и число 3. Второй запуск не повторяет перенос","Version 2 and count 3. Subsequent runs skip migration","2 3",
 'if not svs.state.get("v") then\n    svs.state.set("old", 3)\n    svs.state.set("v", 1)\nend\nif svs.state.get("v") == 1 then\n    svs.state.set("count", svs.state.get("old"))\n    svs.state.set("old", nil)\n    svs.state.set("v", 2)\nend\nprint(svs.state.get("v"), svs.state.get("count"))'),
("Отправить номер карты","Send a map ID",2,"field.enter","Команда для local.lesson40. Для связи оставьте ID local.lesson39 и local.lesson40","Command for local.lesson40. Keep IDs local.lesson39 and local.lesson40 for delivery","message.send",
 'svs.message.send("local.lesson40", "map", tostring(e.map))'),
("Принять сообщение своего мода","Filter incoming messages",2,"message","F5 без отправителя выводит Ignored. В игре ожидается сообщение из примера 39","F5 without sender prints Ignored. In game expect example 39 as sender","Ignored",
 'if e.sender ~= "local.lesson39" or e.name ~= "map" then\n    print("Ignored")\n    return\nend\nsvs.ui.notify("Map " .. e.value)'),
]

# Graph and Python exercises use the same ten-second simulator as the graph window.
GRAPHS = [
    ("Восстановить четверть HP", "Restore one quarter", 0, 75, [(1,0,25,50,1,1,0)]),
    ("Два тика потери HP", "Two drain ticks", 1, 40, [(0,1,5,100,2,2,0)]),
    ("Установить 60% после удара", "Set 60% after a hit", 0, 60, [(1,2,60,50,1,1,0)]),
    ("Лечение и отложенный спад", "Heal then drain", 2, 65, [(1,0,25,50,1,1,0),(0,1,10,100,2,1,1)]),
    ("Создать три тика лечения", "Generate three heal ticks", 0, 80, [(0,0,10,100,2,3,0)]),
    ("Ограничить HP снизу", "Test the lower HP bound", 1, 1, [(1,1,70,50,1,1,0)]),
    ("Ограничить лечение максимумом", "Cap recovery at maximum", 1, 100, [(1,0,80,50,1,1,0)]),
    ("Связать три действия", "Chain three actions", 2, 85, [(1,2,70,50,1,1,0),(0,1,5,100,2,1,1),(0,0,20,100,2,1,2)]),
]


def examples():
    sdk = ROOT.parent / "editor"
    sys.path.insert(0, str(sdk))
    from planeptune import Scenario, ACTIONS, EVENTS, FORMAT
    sys.path.pop(0)
    rows = []
    def add(title, topic, level, kind, event, result, want, file, code):
        rows.append(dict(index=len(rows)+1, title=title, topic=TOPICS[topic], level=level,
                         kind=kind, environment=KINDS[kind], event=event, result=result,
                         want=want, file=file, code=code.rstrip()+"\n"))

    for i, (ru,en,level,event,a,b,want,body,*tail) in enumerate(LUA):
        lines = "\n".join("    "+s for s in body.splitlines())
        source = f'svs.on("{event}", function(e)\n{lines}\nend)' + "".join("\n"+t for t in tail)
        add((ru,en),i//5,level,0,event,(a,b),want,"main.lua",source)
    for i,(ru,en,level,hp,steps) in enumerate(GRAPHS):
        graph=Scenario()
        script=['from planeptune import Scenario', 'from pathlib import Path', '', 'graph = Scenario()']
        for signal,action,amount,limit_hp,seconds,limit,after in steps:
            event,op=EVENTS[signal],ACTIONS[action]
            graph.when(event,op,amount,hp=limit_hp,seconds=seconds,limit=limit,after=after)
            script.append(f'graph.when("{event}", "{op}", {amount}, hp={limit_hp}, seconds={seconds}, limit={limit}, after={after})')
        script.extend(['path = Path(__file__).with_suffix(".svslogic.json")',
                       'if path.exists(): raise FileExistsError(path)', 'graph.save(path)', 'print(path)'])
        python=i>=4
        file="lesson.py" if python else "lesson.svslogic.json"
        code="\n".join(script) if python else json.dumps(dict(format=FORMAT,rules=graph.rows),indent=2)
        add((ru,en),9 if python else 8,level,2 if python else 1,"",
            (f"Через 10 секунд симуляции {hp} HP",f"After 10 simulated seconds expect {hp} HP"),str(hp),file,code)
    for n,(ru,en,ids) in enumerate([("Только Слайну","Only Slaynu",[110]),("Сравнить двух врагов","Compare two enemies",[110,112])]):
        data=dict(api=1,ru=ru,en=en,kind="enemy",ids=ids)
        if not n:data["levelMax"]=1
        add((ru,en),10,n,3,"",(f"ID в каталоге · {ids}",f"Catalog IDs · {ids}"),",".join(map(str,ids)),
            f"lesson{49+n}.svsext.json",json.dumps(data,ensure_ascii=False,indent=2))
    if [sum(r["kind"]==k for r in rows) for k in range(4)]!=[40,4,4,2] or len({r["code"] for r in rows})!=50:
        raise ValueError("Expected 50 distinct examples")
    return rows


if __name__ == "__main__":
    from lua_package import RUNTIME_VERSION
    Path(sys.argv[1]).write_text(json.dumps(dict(version=RUNTIME_VERSION,rows=examples()),ensure_ascii=False),"utf8")

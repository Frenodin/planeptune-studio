"""Check placement in Unity, or run the full combat and reward test on request."""
import csv
import json
import msvcrt
import os
import re
import shutil
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4

from editor import atomic, cli, creature_records, export, json_bytes, prepare as prepare_project, sha
from stand import CLIENT, FIXTURE, GAME_EXE, WORK, check_character_session, prepare


def localized(ru, en):
    return en if os.environ.get("SVS_EDITOR_LANG") == "en" else ru


def progress(ru, en):
    print("SVS_PROGRESS " + localized(ru, en), file=sys.stderr, flush=True)


def files(root, pattern):
    return {p.relative_to(root).as_posix(): sha(p) for p in root.rglob(pattern) if p.is_file()}


def move_slot(source, destination):
    for path in (source, destination):
        if not path.resolve().is_relative_to(WORK.resolve()) or path.resolve() == WORK.resolve():
            raise ValueError(localized("Путь тестового слота выходит за пределы редактора", "Test save path is outside the editor workspace") + f": {path}")
    # Windows may retain a short-lived handle after the game process exits.
    deadline=time.monotonic()+30
    while True:
        try:
            source.rename(destination)
            return
        except PermissionError as exc:
            if time.monotonic()>=deadline or getattr(exc,"winerror",None) not in (5,32) or destination.exists():
                raise
            time.sleep(.15)


def recover_slot():
    check_character_session()
    from skill_battle import restore_trial
    slot = CLIENT / "test-saves-benchmark"
    if not slot.exists():
        restore_trial()
        return
    marker = slot / ".svs-editor-run"
    tag = marker.read_text("ascii") if marker.is_file() else ""
    if not re.fullmatch(r"(?:\d{8}T\d{6}Z-[0-9a-f]{6}/(?:mod|control)|\d{8}T\d{12}Z-rb-(?:1|16|17|18|16-17-18)/mod)", tag):
        raise ValueError(localized("В тестовом клиенте находится посторонний слот", "The test client contains an unrelated save slot") + f": {slot}")
    powershell = Path(os.environ["SystemRoot"]) / "System32/WindowsPowerShell/v1.0/powershell.exe"
    query = ("[Console]::OutputEncoding=[Text.UTF8Encoding]::new($false); "
             "@(Get-Process -Name 'neptunia-sisters-vs-sisters' -ErrorAction SilentlyContinue) | "
             "ForEach-Object { if (!$_.Path) { throw 'Не удалось определить путь активного клиента' }; $_.Path }; exit 0")
    result = subprocess.run([powershell, "-NoProfile", "-NonInteractive", "-Command", query],
                            capture_output=True, encoding="utf-8", check=True, creationflags=subprocess.CREATE_NO_WINDOW)
    if any(Path(line).resolve() == (CLIENT / GAME_EXE).resolve() for line in result.stdout.splitlines()):
        raise ValueError(localized("Предыдущий бой редактора ещё выполняется", "The previous editor battle is still running"))
    # A worker may have exited between launching Unity and collecting the log.
    # Preserve its slot with that run before rolling the profile back.
    owner = slot / ".svs-profile-owner.json"
    if owner.is_file():
        log = WORK / "Runs" / tag / "profile-owner.json"
        if owner.is_symlink() or not log.is_file() or sha(log) != sha(owner):
            raise ValueError(localized("Проверьте владельца прерванного слота", "Check the interrupted slot owner"))
        record = json.loads(owner.read_text("utf8"))
        if record["run"] != tag:
            raise ValueError("Profile slot owner mismatch")
        atomic(WORK / "last-interrupted-slot.json", json_bytes(record))
    move_slot(slot, WORK / "Runs" / tag / "interrupted-saves")
    restore_trial()


def prove(events, mode, project, cards, leg, placement=False):
    with events.open(encoding="utf-8-sig", newline="") as stream:
        rows = list(csv.DictReader(stream, delimiter="\t"))

    def values(event):
        return [r["value"] for r in rows if r["event"] == event]

    def fields(event):
        return [dict(pair.split("=", 1) for pair in v.split("|") if "=" in pair) for v in values(event)]

    def require(ok, ru, en):
        if not ok:
            message = localized(ru, en)
            raise ValueError(f"{mode}: {message}. " + localized("Журнал", "Log") + f": {events}")

    if project.get("economy"):
        from encounter_balance import rewards
        project=dict(project,enemies=rewards(project["enemies"],project["economy"]))
    if project.get("difficulty"):
        from encounter_balance import adjust
        project=dict(project,enemies=[adjust(e,project["difficulty"]) for e in project["enemies"]])
    custom = project["format"] == 4
    runtime_log = (leg / "BepInEx.log").read_text("utf-8-sig", errors="replace") if custom else ""
    failure = next((line.split("|encounter.failed|", 1)[1] for line in runtime_log.splitlines()
                    if "|encounter.failed|" in line), None)
    if failure:
        raise ValueError(localized("Игра не смогла создать встречу", "The game could not create the encounter") + f" #{project['battle']}: {failure}")
    seed = json.loads((leg / "process.json").read_text("utf-8"))["seed"]
    manual = [Path(p) for p in seed if Path(p).parent.name == "SAVELIST"]
    require(len(manual) == 1 and len(values("slot.read")) == 1 and Path(values("slot.read")[0]).resolve() ==
            (CLIENT / "test-saves-benchmark" / manual[0]).resolve(), "загрузка тестового слота", "test save load")
    rule = project.get("custom", {}).get("condition") if placement else None
    gate = None
    if rule:
        samples = fields("placement.condition")
        require(len(samples)==1 and samples[0]["quest"]==str(rule["questId"]),
                "состояние выбранного сюжетного события", "selected story event state")
        count = int(samples[0]["count"])
        available = (count>0) == (rule["state"]=="completed")
        key = f"map={project['map']}|battle={project['battle']}"
        require(samples[0]["allowed"] == str(available) and
                f"encounter.condition|{key}|quest={rule['questId']}|available={available}" in runtime_log and
                fields("placement.trigger") and any(r["map"]==str(project["map"]) for r in fields("placement.field")),
                "проверка условия в выбранной точке карты", "condition evaluated at the authored field point")
        gate = dict(**rule, count=count, available=available)
        if not available:
            blocked = fields("placement.blocked")
            require(len(blocked)==1 and blocked[0]["battle"]==str(project["battle"]) and blocked[0]["map"]==str(project["map"]) and
                    float(blocked[0]["seconds"])>=1.2 and not fields("creature.arena") and not fields("creature.init") and
                    f"encounter.entered|{key}|" not in runtime_log, "скрытый маркер и отсутствие боя", "hidden marker and no battle entry")
            pos = [float(v) for v in blocked[0]["position"].split(",")]
            center = project["custom"]["center"]
            require(len(pos)==3 and (pos[0]-center["x"])**2+(pos[2]-center["z"])**2<.36 and abs(pos[1]-center["y"])<1.8,
                    "отряд стоит в центре закрытой встречи", "party stood inside the locked encounter")
            return dict(condition=gate, world=pos, enemies=[], copies=[], events=str(events))
    keys = ("hp", "ap_base", "ap_max", "str", "vit", "int", "men", "agi", "tec", "spd", "luk")
    for enemy, card in zip(project["enemies"], cards, strict=True):
        stock_stats = [str(card["stats"][k]) for k in keys]
        require(any(r["kind"] == enemy["sourceKind"] and r["id"] == str(card["id"]) and
                    r["model"] == str(card["model"]) and r["motion"] == card["motion"] and
                    r["actions"] == str(card["actions"]) and int(r["level"]) == card["level"] and
                    r["stats"].split(",") == stock_stats for r in fields("creature.original")),
                "исходная карточка персонажа", "source character record")
    arena = fields("creature.arena")
    original_ids = [str(r["enemy_id_"]) for r in cards[0]["stockRows"]]
    solo = placement and lone_dogoo(project)
    stock_ids = [] if solo else ["110"] * len(original_ids) if placement else original_ids
    expected = stock_ids + ([str(e["id"]) for e in project["enemies"]] if mode == "mod" else [])
    require([r["char"] for r in arena] == expected, "состав встречи", "encounter roster")
    require([r["char"] for r in fields("creature.master")] == (expected if custom else original_ids),
            "зарегистрированный состав встречи", "registered encounter roster")
    if custom:
        key = f"map={project['map']}|battle={project['battle']}|locator={project['locator']}"
        require("encounter.entered|"+key in runtime_log and fields("placement.trigger") and not fields("placement.slot"),
                "срабатывание собственной встречи при входе в область", "custom trigger activated by field entry")
    require(len({r["unit"] for r in arena}) == len(arena), "отдельные участники боя", "distinct battle units")
    arena_frames = {r["frame"] for r in rows if r["event"] == "creature.arena"}
    require(len(arena_frames) == 1, "все участники одновременно в бою", "all enemies present in the same frame")
    placed = []
    clones = arena[len(stock_ids):]
    if solo and not custom:
        e, = project["enemies"]
        installed = fields("placement.slot")
        require(len(installed) == 1 and int(installed[0]["slot"]) == cards[0]["slot"] and int(installed[0]["char"]) == e["id"] and
                abs(float(installed[0]["x"]) - e["x"]) < .005 and abs(float(installed[0]["z"]) - e["z"]) < .005,
                "Слайну в слоте установленного пакета", "Dogoo in the installed encounter slot")
    if placement and project["battle"] != 1021:
        require(any(r["map"] == str(project["map"]) and ("/" + cards[0]["folder"] + "/") in r["folder"] + "/"
                    for r in fields("placement.field")), "загружена выбранная локация", "selected field is loaded")
    if mode == "mod":
        for definition, card, enemy in zip(project["enemies"], cards, clones, strict=True):
            x, _, z = map(float, enemy["local"].split(","))
            require(enemy["name"] == definition["name"] and int(enemy["index"]) == (0 if solo else card["slot"]) and
                    int(enemy["map"]) == project["map"] and int(enemy["battle"]) == project["battle"] and
                    int(enemy["locator"]) == project["locator"] and abs(x - definition["x"]) < .005 and
                    abs(z - definition["z"]) < .005, f"размещение #{enemy['char']}", f"spawn position of #{enemy['char']}")
            wx, wy, wz = map(float, enemy["world"].split(","))
            if placement:
                require(abs(wx - card["center"]["x"] - x) < .02 and abs(wz - card["center"]["z"] - z) < .02,
                        "мировая точка на выбранной карте", "world position on the selected map")
                if custom:
                    observed = list(map(float, enemy["center"].split(",")))
                    require(all(abs(v-card["center"][axis])<.02 for axis,v in zip("xyz", observed)),
                            "центр пользовательской арены", "custom arena center")
            entry = dict(id=definition["id"], name=enemy["name"], x=x, z=z, world=[wx, wy, wz], placement=enemy)
            if placement and definition.get("yaw") is not None:
                body = next((r for r in fields("creature.init") if r["char"] == enemy["char"] and r["unit"] == enemy["unit"]), {})
                for row in (enemy, body):
                    require("yaw" in row and abs((float(row["yaw"])-definition["yaw"]+180)%360-180) < .6,
                            "начальный поворот модели", "initial model facing")
                entry["yaw"] = float(body["yaw"])
            if custom:
                body = next((r for r in fields("creature.init") if r["char"] == enemy["char"] and r["unit"] == enemy["unit"]), None)
                require(body, "инициализация модели противника", "enemy model initialized")
                position = list(map(float, body["position"].split(",")))
                require(len(position)==3 and all(abs(a-b)<.03 for a,b in zip(position,entry["world"])),
                        "игровая модель появилась в назначенной точке", "game model appeared at the authored point")
                entry["bodyWorld"] = position
            placed.append(entry)
    if placement:
        if gate:
            require(fields("placement.admitted")==[dict(battle=str(project["battle"]),quest=str(rule["questId"]),bodies=str(len(clones)))],
                    "старт боя и модели открытой встречи", "battle entry and spawned models in the available encounter")
            return dict(condition=gate, enemies=expected, solo=solo, arenaFrame=next(iter(arena_frames)), copies=placed, events=str(events))
        models = fields("creature.main")
        for enemy, card in zip(clones, cards, strict=True):
            require(any(r["char"] == enemy["char"] and r["unit"] == enemy["unit"] and
                        r["model"] == Path(card["prefab"]["asset"]).stem + "(Clone)" for r in models),
                    f"модель #{enemy['char']} на арене", f"battle model of #{enemy['char']}")
        frame = leg / "Появление противников.png"
        require(values("combat.main") and fields("creature.placement") == [dict(file=frame.name)] and frame.is_file(),
                "снимок размещения в бою", "placement screenshot from the active battle")
        return dict(enemies=expected, solo=solo, arenaFrame=next(iter(arena_frames)), copies=placed, screenshot=str(frame), events=str(events))

    require(any(r["victory"] == "True" and r["part"] == "WORLD" for r in fields("route.end")) and
            any(r["part"] == "WORLD" and r["enemies"] == "0" and r["victory"] == "True"
                for r in fields("creature.win")), "возврат на карту мира после победы", "victory and return to the world map")
    balances = {r["when"]: r for r in fields("creature.balance")}
    before, after = balances["before"], balances["world"]
    def xp(row):
        return {key: int(value) for key, value in (pair.split(":") for pair in row["exp"].split(",") if pair)}
    before_xp, after_xp = xp(before), xp(after)
    require(before_xp and before_xp.keys() == after_xp.keys(), "состав отряда после боя", "party membership after battle")
    payout = dict(exp=sum(int(r["rewardExp"]) for r in arena),
                  money=sum(int(r["rewardMoney"]) for r in arena),
                  discCoins=sum(int(r["rewardCoins"]) for r in arena))
    require(any(int(r["totalExp"]) == payout["exp"] and int(r["totalMoney"]) == payout["money"]
                for r in fields("creature.result")), "итоги боя", "battle result totals")
    require(int(after["money"]) - int(before["money"]) == payout["money"] and
            int(after["coins"]) - int(before["coins"]) == payout["discCoins"] and
            all(after_xp[k] - before_xp[k] == payout["exp"] for k in before_xp),
            "начисление валюты и опыта", "currency and experience credited to the party")
    drops = [int(token) for r in arena for token in r["drop"].split(",") if int(token)]
    inventories = {}
    counts = {(r["when"], int(r["item"])): int(r["stock"]) for r in fields("creature.inventory")}
    items = sorted({e["reward"]["item"] for e in project["enemies"]} - {0}) or [100002]
    for item in items:
        first, last = counts["before", item], counts["world", item]
        require(last - first >= drops.count(item), "предмет в инвентаре", "inventory drop")
        inventories[str(item)] = dict(item=item, before=first, after=last)
    result = dict(enemies=expected, victory=True, world=True, events=str(events), payout=payout,
                  inventory=inventories[str(items[0])], inventories=inventories, arenaFrame=arena_frames.pop(), copies=[])
    if mode == "control":
        return result

    with (leg / "Addressables.tsv").open(encoding="utf-8-sig", newline="") as stream:
        requests = {r["key"] for r in csv.DictReader(stream, delimiter="\t") if r["event"] == "request"}
    with (leg / "BepInEx.log").open(encoding="utf-8-sig") as stream:
        bound_profiles = [line for line in stream if "|creature.ai|" in line]
    group_frames = {}
    for row in rows:
        if row["event"] == "creature.group-screen":
            group = dict(pair.split("=", 1) for pair in row["value"].split("|"))
            if set(group["ids"].split(",")) == set(expected[1:]) and (leg / group["file"]).is_file():
                group_frames[row["frame"]] = group["file"]
    models = []
    for row in rows:
        if row["event"] == "creature.model":
            model = dict(pair.split("=", 1) for pair in row["value"].split("|"))
            model["file"] = group_frames.get(row["frame"], model["file"])
            if (leg / model["file"]).is_file():
                models.append(model)

    for definition, card, enemy in zip(project["enemies"], cards, clones, strict=True):
        clone_id, unit = enemy["char"], enemy["unit"]
        copy_stats = [r for r in fields("creature.copy-stats") if r["id"] == clone_id and
                      int(r["level"]) == definition["level"] and
                      r["stats"].split(",") == [str(definition["stats"][k]) for k in keys]]
        require(copy_stats, f"параметры копии #{clone_id}", f"clone #{clone_id} stats")
        require(int(enemy["hp"]) == definition["stats"]["hp"], f"начальное HP #{clone_id}", f"starting HP of #{clone_id}")
        model_name = Path(card["prefab"]["asset"]).stem + "(Clone)"
        matches = [r for r in models if r["unit"] == unit and r["char"] == clone_id and
                   r["base"] == str(card["model"]) and r["object"] == model_name and r["meshes"].strip(",")]
        require(matches, f"видимая модель #{clone_id}", f"visible model of #{clone_id}")
        reward = definition["reward"]
        require([int(enemy[k]) for k in ("rewardExp", "rewardMoney", "rewardCoins")] ==
                [reward[k] for k in ("exp", "money", "discCoins")] and
                [int(v) for v in enemy["drop"].split(",") if int(v)] == ([reward["item"]] if reward["item"] else []),
                f"награды #{clone_id}", f"rewards of #{clone_id}")
        ai = [r for r in fields("creature.ai-profile") if r["unit"] == unit and
              r["profile"] == "SVS.Creature." + clone_id and int(r["rows"]) > 0 and
              int(r["probability"]) == 100 and float(r["wait"]) == .3 and
              {int(v) for v in r["attacks"].split(",") if v} == set(definition["attacks"])]
        require(ai, f"ИИ и список атак #{clone_id}", f"AI and attacks of #{clone_id}")
        ai_asset = next(p["source"]["asset"] for p in card["profiles"] if p["id"] == definition["prototype"])
        require(ai_asset in requests and any(f"|profile={ai[0]['profile']}|" in line and
                f"|source={definition['prototype']}|" in line for line in bound_profiles),
                f"исходный ИИ #{clone_id}", f"source AI of #{clone_id}")
        targets = [r for r in fields("creature.target") if r["char"] == clone_id and r["unit"] == unit]
        require(targets, f"выбор цели #{clone_id}", f"target selection by #{clone_id}")
        choices = [r for r in fields("creature.choice") if r["unit"] == unit and int(r["action"]) in definition["attacks"]]
        selected_motions = {card["attackNames"][i] for i in definition["attacks"]}
        hits = [r for r in fields("creature.hit") if r["source"] == clone_id and r["unit"] == unit and
                r["victim"] in before_xp and int(r["hp1"]) < int(r["hp0"]) and
                (r["motion"] in selected_motions or r["skillMotion"] in selected_motions)]
        require(hits, f"попадание выбранной атакой #{clone_id}", f"selected attack from #{clone_id} damaged a party member")
        result["copies"].append(dict(id=definition["id"], name=definition["name"], sourceKind=definition["sourceKind"],
                                sourceId=definition["sourceId"], prototype=definition["prototype"], model=matches[0], hit=hits[0],
                                placement=enemy, target=targets[0], stats=copy_stats[0], ai=ai[0], aiAsset=ai_asset,
                                choices=choices, reward=reward, screenshot=str(leg / matches[0]["file"])))
    require(len({c["ai"]["instance"] for c in result["copies"]}) == len(result["copies"]),
            "отдельные объекты боевого ИИ", "independent battle AI instances")
    # Keep the existing single-enemy report fields for consumers that predate grouped projects.
    result.update(result["copies"][0])
    if group_frames:
        result.update(screenshot=str(leg / next(iter(group_frames.values()))), groupVisible=True)
    return result


def lone_dogoo(project):
    enemies = project["enemies"]
    return len(enemies) == 1 and enemies[0]["sourceKind"] == "enemy" and enemies[0]["sourceId"] == 110


def profile_input(run_dir, mode):
    """Pin one archive per check, including the control leg after a profile change."""
    root = os.environ.get("SVS_EDITOR_SLOT_LIBRARY")
    if not root:
        return None
    home = Path(root)
    receipt = run_dir / "profile-slot.json"
    if mode == "control" and receipt.is_file():
        route = json.loads(receipt.read_text("utf8"))
    elif not home.exists() or (home.is_dir() and not any(home.iterdir())):
        route = {"isolated": False}
    else:
        if not (home / "library.json").is_file() or not (home / "library.lock").is_file():
            raise ValueError(localized("Проверьте путь библиотеки", "Check the library path"))
        tools = Path(os.environ["SVS_EDITOR_SLOT_TOOLS"])
        route = cli(tools, "library", "saves", "--library", home, "test-seed", "--output", run_dir / "profile-seed")
        if route["isolated"] and Path(str(CLIENT) + ".library-history").exists():
            active = cli(tools, "library", "stand-status", "--library", home, "--stand", CLIENT)
            journal = active["journal"]
            if journal["state"] not in ("idle", "rolled_back"):
                owner = journal.get("selection") or {}
                if (journal["state"] != "applied" or not active["same_library"]
                        or owner.get("profile") != route["profile"] or owner.get("diagnostic")):
                    raise ValueError(localized("Профиль слота не совпадает с установкой на стенде. Сначала выполните откат.",
                                               "Slot profile differs from stand deployment. Roll it back first."))
    if mode != "control":
        atomic(receipt, json_bytes(route))
    if not route["isolated"]:
        return None
    if not re.fullmatch("[0-9a-f]{64}", route["key"]) or "SAVE001.sav" not in route["hashes"]:
        raise ValueError("Invalid test slot receipt")
    progress("Тестовый слот · " + route["profile"] + " · " + route["slot"],
             "Test slot · " + route["profile"] + " · " + route["slot"])
    return route


def prepare_slot(run_dir, mode, fixture, seed):
    route = profile_input(run_dir, mode)
    manual = []
    for record in fixture["story_source"]:
        rel = Path(record["file"])
        src = FIXTURE / "Seed" / rel
        if rel.is_absolute() or ".." in rel.parts or not src.resolve().is_relative_to((FIXTURE / "Seed").resolve()) or sha(src) != record["sha256"]:
            raise ValueError(localized("Архив тестового слота не совпал с паспортом", "The archived test save does not match its manifest"))
        if route and rel.parent.name == "SAVELIST":
            manual.append(rel)
            continue
        dst = seed / rel
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(src, dst)
    if route:
        if len(manual) != 1 or manual[0].name != "SAVE001.sav":
            raise ValueError("Expected one SAVE001.sav in stand seed")
        source = run_dir / "profile-seed"
        for name, digest in route["hashes"].items():
            if not re.fullmatch(r"(?:SAVE001\.sav(?:\.svsworldstate|\.svsquests\.json)?|PlaneptuneLua/SAVE001\.sav/[a-z0-9._-]{1,80}\.json)", name):
                raise ValueError("Unexpected profile slot entry")
            src = source / name
            dst = seed / manual[0].parent / name
            if not src.resolve().is_relative_to(source.resolve()) or dst.exists():
                raise ValueError("Invalid profile slot path")
            dst.parent.mkdir(exist_ok=True, parents=True)
            shutil.copyfile(src, dst)
            if sha(dst) != digest:
                raise ValueError("Test slot SHA-256 · " + name)
        owner = dict(profile=route["profile"], key=route["key"], slot=route["slot"],
                     run=run_dir.name + "/" + mode, revision=route["revision"])
        atomic(seed / ".svs-profile-owner.json", json_bytes(owner))
        atomic(run_dir / mode / "profile-owner.json", json_bytes(owner))


def run_client(run_dir, mode, fixture, settings, timeout, *, prepare_seed=None):
    leg = run_dir / mode
    leg.mkdir()
    profile = CLIENT / "test-saves-benchmark"
    if profile.exists():
        raise ValueError(localized("В тестовом клиенте уже открыт слот", "The test client already has an open save slot") + f": {profile}")
    seed = leg / "seed"
    seed.mkdir()
    prepare_slot(run_dir, mode, fixture, seed)
    if prepare_seed is not None:
        prepare_seed(seed)
    (seed / ".svs-story-slot").write_text("main-1150", encoding="ascii")
    (seed / ".svs-editor-run").write_text(run_dir.name + "/" + mode, encoding="ascii")
    move_slot(seed, profile)
    try:
        env = {k: v for k, v in os.environ.items() if not k.startswith(("SVS_AUDIT_", "SVS_STAND_"))}
        env.update({k: v for k, v in fixture["environment"].items() if v is not None})
        env.update(SVS_AUDIT_DIALOGUE=str(leg / "dialogue.tsv"), SVS_AUDIT_RESOURCE_LOG=str(leg / "Addressables.tsv"), SVS_AUDIT_QUEST="battle")
        env.update(settings)
        env.pop("SVS_AUDIT_EQUIPMENT", None)
        args = [CLIENT / GAME_EXE, "-screen-fullscreen", "0", "-screen-height", "720", "-screen-width", "1280",
                "-logFile", leg / "Unity.log"]
        si = subprocess.STARTUPINFO()
        si.dwFlags |= subprocess.STARTF_USESHOWWINDOW
        si.wShowWindow = subprocess.SW_HIDE
        with subprocess.Popen(args, cwd=CLIENT, env=env, startupinfo=si, stdout=subprocess.DEVNULL,
                              stderr=subprocess.DEVNULL) as process:
            atomic(leg / "process.json", json_bytes(dict(pid=process.pid, seed=files(profile, "*.sav"))))
            try:
                status = process.wait(timeout)
            finally:
                if process.poll() is None:
                    process.kill()
                    process.wait()
                log = CLIENT / "BepInEx/LogOutput.log"
                if log.exists():
                    shutil.copyfile(log, leg / "BepInEx.log")
        if status:
            raise ValueError(localized("Игра завершилась с кодом", "Game process exited with code") + f" {status:#x}: {leg}")
        return leg
    finally:
        # This directory was created above from the verified seed and belongs to this run.
        move_slot(profile, leg / "saves")


def fight(run_dir, mode, project, cards, fixture, placement=False):
    enemies = project["enemies"]
    def csv_ids(values):
        return ",".join(str(v) for v in dict.fromkeys(values) if v)
    settings = dict(SVS_AUDIT_CREATURE="1" if mode == "mod" else "control",
               SVS_AUDIT_HERO_SOURCE=csv_ids(e["sourceId"] for e in enemies if e["sourceKind"] == "hero"),
               SVS_AUDIT_ENEMY_SOURCE=csv_ids(e["sourceId"] for e in enemies if e["sourceKind"] == "enemy"),
               SVS_AUDIT_REWARD_ITEM=csv_ids(e["reward"]["item"] for e in enemies),
               SVS_AUDIT_CREATURE_ID=csv_ids(e["id"] for e in enemies))
    if placement:
        settings.update(SVS_AUDIT_PLACEMENT="1", SVS_AUDIT_PLACEMENT_MAP=str(project["map"]),
                   SVS_AUDIT_PLACEMENT_BATTLE=str(project["battle"]), SVS_AUDIT_PLACEMENT_LOCATOR=str(project["locator"]),
                   SVS_AUDIT_PLACEMENT_SOLO="1" if lone_dogoo(project) else "0")
        if project["format"] == 4:
            settings["SVS_AUDIT_CUSTOM_CENTER"] = ",".join(str(project["custom"]["center"][k]) for k in "xyz")
            rule = project["custom"].get("condition")
            if rule:
                settings.update(SVS_AUDIT_CONDITION_QUEST=str(rule["questId"]), SVS_AUDIT_CONDITION_STATE=rule["state"])
    extra_enemies = len(enemies) - 1 if mode == "mod" else 0
    leg = run_client(run_dir, mode, fixture, settings, 150 if placement else 735 + extra_enemies * 180)
    return prove(leg / "quest-events.tsv", mode, project, cards, leg, placement)


def run(project, game, bin_dir, placement=True):
    project, cards = prepare_project(game, project)
    if not placement and project["battle"] != 1021:
        raise ValueError(localized("Проверка урона и наград настроена для встречи 1021. Для этой встречи выберите проверку появления.",
                                   "The damage and reward test uses encounter 1021. Choose the spawn test for this encounter."))
    WORK.mkdir(exist_ok=True, parents=True)
    with (WORK / "battle.lock").open("a+b") as lock:
        lock.seek(0)
        try:
            msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)
        except OSError as exc:
            raise ValueError(localized("В редакторе уже запущена проверка боя", "A battle test is already running")) from exc
        progress("Подготовка тестовой копии игры…", "Preparing the test client…")
        prepare()
        recover_slot()
        tag = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ") + "-" + uuid4().hex[:6]
        run_dir = WORK / "Runs" / tag
        run_dir.mkdir(parents=True)
        try:
            return check_encounter(run_dir, project, cards, bin_dir, placement)
        except Exception as exc:
            atomic(run_dir / "error.txt", str(exc).encode("utf-8"))
            raise ValueError(f"{exc}\n" + localized("Материалы проверки", "Battle evidence") + f": {run_dir}") from exc


def check_encounter(run_dir, project, cards, bin_dir, placement):
    fixture = json.loads((FIXTURE / "Sources/stock-slot.json").read_text("utf-8-sig"))
    save_redirect = next(p["sha256"] for p in fixture["plugins"] if p["file"] == "SvsStandSaves.dll")
    plugins = CLIENT / "BepInEx/plugins"
    if sha(plugins / "SvsStandSaves.dll") != save_redirect:
        raise ValueError(localized("Проверка изоляции тестовых сохранений не прошла", "The test save isolation check failed"))
    # Read-only observations of the player's saves and Steam Cloud index.
    def player_state():
        cloud = Path(fixture["remote_path"])
        return dict(saves=files(Path(fixture["real_root"]), "*.sav"), cloud=sha(cloud) if cloud.exists() else None)

    profile = WORK / "profile"
    profile.mkdir(exist_ok=True)
    if (profile / "transaction.json").exists():
        cli(bin_dir, "rollback", "--stand", CLIENT, "--profile", profile)
    from skill_battle import OBSERVER,install_trial,restore_trial
    original=files(plugins,"*")
    observer=bin_dir/"Editor/SvsRouteAudit.dll"
    if original.get("SvsRouteAudit.dll")!=sha(observer):
        try:
            install_trial(run_dir,{OBSERVER:observer})
            report=_observe_encounter(run_dir,project,cards,bin_dir,placement,fixture,plugins,profile,player_state)
        finally:
            restore_trial()
        if files(plugins,"*")!=original:
            raise ValueError(localized("Не восстановлены плагины стенда","Stand plugins were not restored"))
    else:
        report=_observe_encounter(run_dir,project,cards,bin_dir,placement,fixture,plugins,profile,player_state)
    report["verifiedFiles"]["plugins"]=original
    atomic(run_dir / "result.json", json_bytes(report))
    return report


def _observe_encounter(run_dir,project,cards,bin_dir,placement,fixture,plugins,profile,player_state):
    base = files(plugins, "*")
    bundles = set()
    for enemy, card in zip(project["enemies"], cards, strict=True):
        ai_source = next(p["source"] for p in card["profiles"] if p["id"] == enemy["prototype"])
        bundles.update(part["bundle"] for part in (card["source"], card["encounter"], card["prefab"], ai_source))
    def inputs():
        return dict(config=files(CLIENT / "BepInEx/config", "*"), bundles={path: sha(CLIENT / path) for path in sorted(bundles)})
    original_inputs = inputs()
    player = player_state()
    atomic(run_dir / "project.json", json_bytes(project))
    progress("Сборка пакета и проверка плана установки…", "Building the package and checking the install plan…")
    archives = export(creature_records(project, cards), run_dir / "Packages", bin_dir, cards[0])
    plan = cli(bin_dir, "plan", "--stand", CLIENT, "--available", archives[0], "--available", archives[1], archives[2])
    plan_path = run_dir / "plan.json"
    atomic(plan_path, json_bytes(plan))
    try:
        receipt = cli(bin_dir, "apply", "--stand", CLIENT, "--profile", profile, "--plan", plan_path, *archives)
        atomic(run_dir / "apply.json", json_bytes(receipt))
        tested = ", ".join(f"#{e['id']}" for e in project["enemies"])
        if placement:
            progress(f"Карта {project['map']} · встреча {project['battle']}. Проверяем появление {tested}.",
                     f"Map {project['map']} · encounter {project['battle']}. Checking spawns {tested}.")
        else:
            progress(f"Идёт бой {project['battle']}. Проверяем участников {tested}.",
                     f"Running battle {project['battle']}. Testing enemies {tested}.")
        modified = fight(run_dir, "mod", project, cards, fixture, placement)
    finally:
        if (profile / "transaction.json").exists():
            rolled = cli(bin_dir, "rollback", "--stand", CLIENT, "--profile", profile)
            atomic(run_dir / "rollback.json", json_bytes(rolled))
    if files(plugins, "*") != base:
        raise ValueError(localized("После отката изменился состав или хеш файлов плагинов", "Plugin files or checksums changed after rollback"))
    control = None
    if not placement:
        progress("Первый бой пройден. Пакеты сняты. Идёт контрольный бой с того же слота.",
                 "First battle passed. Packages removed. Running the control battle from the same save.")
        control = fight(run_dir, "control", project, cards, fixture)
    if files(plugins, "*") != base or inputs() != original_inputs or player_state() != player:
        raise ValueError(localized("Итоговая сверка профиля или сохранений расходится с исходным состоянием",
                                   "The final profile or save checksums differ from the original state"))
    mode = "condition" if "condition" in modified else "placement" if placement else "full"
    report = dict(mode=mode, build=project["build"], project=project, mod=modified, control=control, rollback=True,
                  playerSavesMatch=True, verifiedFiles=dict(plugins=base, **original_inputs), report=str(run_dir / "result.json"))
    return report

"""Build the bilingual Lua reference against the exact worker used for packaging."""
import argparse
import json
from pathlib import Path
import re
import subprocess

from lua_package import RUNTIME_VERSION
from guide_notes import expand

ROOT = Path(__file__).parent
BASIC = {"on": "sf", "log": "*", "state.get": "s", "state.set": "sv"}
TYPES = dict(f="function", s="string", v="scalar?", i="int+", n="number", k="int",
             b="boolean", u="uint?", **{"*": "scalar..."})


def definitions(schema, path):
    methods = dict(BASIC)
    methods.update({name + ".get": "u" for name in schema["domains"]})
    methods.update(schema["actions"])
    methods.update(schema["functions"])
    events = set(schema["events"])
    rows = {}
    for number, line in enumerate(path.read_text("utf-8-sig").splitlines(), 1):
        if not line or line.startswith("#"):
            continue
        key, params, args, ru, en = line.split("|")
        names = params.split(",") if params else []
        event = key.startswith("@")
        name = key[1:] if event else "svs." + key
        known = key[1:] in events if event else key in methods
        if not known:
            raise ValueError(f"{path.name}:{number} missing API {name}")
        if name in rows or not ru.strip() or not en.strip():
            raise ValueError(f"{path.name}:{number} duplicate or untranslated {name}")
        sig = "" if event else methods[key]
        if not event and len(names) != len(sig):
            raise ValueError(f"{path.name}:{number} wrong arity for {name}")
        signature = (name + "  ·  " + ", ".join("e." + x for x in names) if event else
                     name + "(" + ", ".join(names) + ")")
        if sig == "u":
            ru += " Если данных нет, вернётся nil."
            en += " Returns nil if unavailable."
        code, trigger = example(key, names, args)
        rows[name] = dict(name=name, event=event, signature=signature, sig=sig,
                          types=", ".join(TYPES[t] for t in sig), ru=ru, en=en,
                          code=code, trigger=trigger)
    missing = (events | {"svs." + k for k in methods}) - rows.keys()
    if missing:
        raise ValueError(f"Undocumented API {sorted(missing)}")
    return sorted(rows.values(), key=lambda r: (r["event"], r["name"]))


def example(key, names, args):
    trigger = "field.enter"
    if key.startswith("@"):
        trigger = key[1:]
        lines = ['print(' + ", ".join("e." + x for x in names) + ')']
    elif key == "on":
        lines = ["print(e.map)"]
    elif key.startswith("scene.") and key != "scene.cancel":
        lines = ['svs.scene.begin("vista")']
        if key == "scene.shot":
            lines.append(f"svs.scene.shot({args})")
        lines.extend(['svs.ui.notify("Hello!")', "svs.scene.wait(1)", "svs.scene.finish()"])
    else:
        if "e.handle" in args:
            trigger = "enemy.spawn"
        if key == "dialogue.get":
            trigger = "dialogue.line"
        call = f"svs.{key}({args})"
        lines = []
        if key in ("quest.status", "quest.advance", "quest.claim"):
            lines.append('svs.quest.create("post", "Пост", "Post", 1, 200502, 1)')
            if key == "quest.claim":
                lines.append('svs.quest.advance("post", 0)')
        if key == "quest.status":
            lines.extend(["local q = " + call, "if q then print(q.stage, q.total) end"])
        elif key == "state.get":
            lines.append("print(" + call + ")")
        elif key in ("quest.create", "quest.advance", "quest.claim"):
            lines.append("print(" + call + ")")
        elif key.endswith(".get"):
            lines.extend(["local data = " + call, "print(data ~= nil)"])
        else:
            lines.append(call)
    return ('svs.on("' + trigger + '", function(e)\n    ' + "\n    ".join(lines) + "\nend)", trigger)


def markdown(rows, lang):
    ru = lang == "ru"
    text = [f"# Planeptune Studio · Lua {RUNTIME_VERSION}",
            "Вставьте пример в пустой скрипт, выберите указанное событие и нажмите F5. "
            "Проверка проходит локально. Перед экспортом замените ID, координаты и имена ресурсов на свои."
            if ru else "Paste an example into an empty script, select the indicated event and press F5. "
            "The check runs locally. Replace IDs, coordinates and resource names before export.",
            "Знак ? означает необязательный аргумент. int+ — положительное целое, int — от −999999 до 999999, "
            "number — от −100000 до 100000. scalar означает число, строку или логическое значение."
            if ru else "? marks an optional argument. int+ is positive, int ranges from −999999 to 999999, "
            "number from −100000 to 100000. A scalar is a number, string or boolean."]
    text.append(("[Учебник](Tutorial.ru.md) · F1 в редакторе открывает те же статьи. "
                 "Ключи содержат 1–96 латинских букв, цифр или знаков . _ -. "
                 "uint — от 0 до 4294967295, int+ — до 2147483647. "
                 "Обработчик может поставить в очередь до 32 команд. Снимок не обновляется внутри вызова."
                 if ru else "[Tutorial](Tutorial.en.md) · F1 opens the same articles in Studio. "
                 "Keys contain 1–96 ASCII letters, digits or . _ -. "
                 "uint ranges from 0 to 4294967295, int+ up to 2147483647. "
                 "Queue up to 32 commands per handler. Snapshots stay fixed during a call."))
    for event, title in [(False, "Методы" if ru else "Methods"), (True, "События" if ru else "Events")]:
        text.append("## " + title)
        for row in rows:
            if row["event"] != event:
                continue
            text.extend(["### " + row["name"], "\x60" + row["signature"] + "\x60" +
                         (" · " + row["types"] if row["types"] else ""), row[lang],
                         row[lang + "Detail"].replace("\n", "\n\n"),
                         "F5 · " + row["trigger"], "~~~lua\n" + row["code"] + "\n~~~"])
    return "\n\n".join(text) + "\n"


def verify_calls(source, filename, methods, events):
    # Check literal calls even in handlers that are not run by a test fixture.
    for i, line in enumerate(source.splitlines(), 1):
        if line.lstrip().startswith("--"):
            continue
        for match in re.finditer(r"\b(svs(?:\.\w+)+)\s*\(", line):
            if match[1] not in methods:
                raise ValueError(f"{filename}:{i} missing method {match[1]}")
        for event in re.findall(r"""\bsvs\.on\s*\(\s*["']([^"']+)["']""", line):
            if event not in events:
                raise ValueError(f"{filename}:{i} missing event {event}")


def generate(worker, sdk, annotations, check):
    with subprocess.Popen([worker], stdin=subprocess.PIPE, stdout=subprocess.PIPE) as proc:
        def call(**kw):
            proc.stdin.write(json.dumps(dict(protocol=1, **kw)).encode() + b"\n")
            proc.stdin.flush()
            return json.loads(proc.stdout.readline())

        schema = call(mode="api", source="")
        rows = definitions(schema, annotations)
        expand(rows)
        methods = {r["name"] for r in rows if not r["event"]}
        events = set(schema["events"])
        samples = sorted(sdk.glob("*.lua"))
        for path in samples:
            verify_calls(path.read_text("utf-8-sig"), path.name, methods, events)
        for row in rows:
            verify_calls(row["code"], row["name"], methods, events)
            answer = call(mode="run", source=row["code"], event=row["trigger"],
                          data=dict(handle=110, id=110, map=101001))
            if not answer.get("ok") or not answer.get("handled"):
                raise ValueError(f"{row['name']} {answer}")
        proc.stdin.close()
        if proc.wait(timeout=5):
            raise ValueError("Lua worker failed")
    outputs = {"API.json": schema, "Guide.json": dict(version=RUNTIME_VERSION, entries=rows)}
    outputs = {k: json.dumps(v, ensure_ascii=False, indent=2, sort_keys=True) + "\n" for k,v in outputs.items()}
    for lang in ("ru", "en"):
        outputs[f"Reference.{lang}.md"] = markdown(rows, lang)
    for name, content in outputs.items():
        path = sdk / name
        if check:
            if not path.exists() or path.read_text("utf-8") != content:
                raise ValueError(f"Stale {name}. Run generate_guide.py without --check")
        else:
            path.write_bytes(content.encode("utf-8"))
    print(f"Lua {RUNTIME_VERSION} / {len(methods)} methods / {len(events)} events / "
          f"{len(rows)} examples executed / {len(samples)} SDK files scanned / RU + EN")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--worker", type=Path, required=True)
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    generate(args.worker.resolve(), ROOT / "SDK", ROOT / "guide.txt", args.check)

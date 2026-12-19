# Проверка Lua из командной строки

Файл `svs-lua.exe` рядом с программой Studio принимает по одной строке JSON через стандартный вход и отвечает через стандартный вывод. Ему можно задать произвольные события и снимки без запуска игры. Обработчик выполнится, а результатом будет список команд для анализа.

## Два значения HP в одном тесте

Возьмите **второй** вариант [studio.scout](script-start.md) с поддержкой `e.handle` и сохраните его в `main.lua` в папке для опытов. Рядом создайте `scout_test.py`. Понадобится Python 3 с обычной стандартной библиотекой.

```python
import json
import subprocess
import sys
from pathlib import Path

worker = Path(sys.argv[1]).resolve()
source = Path(sys.argv[2]).read_text(encoding="utf-8-sig")

def request(mode, **fields):
    req = dict(protocol=1, mode=mode, source=source, **fields)
    line = json.dumps(req, ensure_ascii=False) + "\n"
    proc = subprocess.run([str(worker)], input=line.encode("utf-8"),
                          capture_output=True, timeout=5, check=True)
    reply = json.loads(proc.stdout)
    if not reply["ok"]:
        raise ValueError(reply["line"], reply["error"])
    return reply

print(request("check")["version"])
print(request("bind", event="timer")["events"])
state, quests = {}, {}
for hp in (288, 322):
    unit = dict(id=110, handle=10000004, hp=hp, maxHp=322)
    reply = request("run", event="enemy.spawn",
                    data=dict(id=110, handle=10000004, map=108001),
                    world={"enemy": {"10000004": unit}},
                    state=state, quests=quests)
    print(reply["handled"], reply["logs"], reply["commands"])
    state, quests = reply["state"], reply["quests"]
```

В PowerShell укажите пути к исполнителю и скрипту. Пример рассчитан на три файла в текущей папке. Для установленной Studio замените второй путь полным путём к её `svs-lua.exe` в кавычках.

```powershell
py -3 .\scout_test.py .\svs-lua.exe .\main.lua
```

```text
Lua 5.4
['enemy.spawn']
True ['Scout #110 / 288 HP'] []
True ['Guard #110 / 322 HP'] []
```

Второй случай с 322 HP — искусственная запись для проверки границы 300. Оба события сообщают номер экземпляра `10000004`. Пустая очередь в конце каждой строки ожидаема, так как пример только пишет в журнал.

## Запрос

Один объект UTF-8 в одной строке размером до 1 МиБ, включая перевод строки. Многострочный Lua сериализуется внутри строки `source`, как в примере с `json.dumps`. Неизвестные имена полей запрещены. Завершение входного потока завершает процесс.

| Поле | Как задать |
|---|---|
| `protocol`, `mode`, `source` | Обязательны. Число `1`, строковый режим и полный текст Lua |
| `event` | Одно из [21 имени](script-events.md). Обязательно кроме `api` и `check`. Для `bind` подойдёт `timer` |
| `data` | Объект, который обработчик получит как `e` |
| `world` | [Снимок](script-snapshots.md) по разделам. Числовые ключи пишите строками. Для чтения без аргумента требуется `current` |
| `state`, `quests` | Объекты состояния и книги этого мода. Для последовательных вызовов передавайте актуальные значения из предыдущего успешного ответа |
| `breakpoints` | Массив номеров строк с единицы для `debug` |

В одном процессе можно последовательно отправить много строк. Каждая создаёт чистую среду Lua. В примере для простоты каждый запрос запускает отдельный процесс. Возвращённые команды не меняют `world`. Обновляйте его сами в следующем запросе.

## Режимы и ответы

| Режим | Что происходит |
|---|---|
| `api` | Возвращает `events`, `domains`, `actions`, `functions`. Для служебного запроса передайте пустой текст |
| `check` | Компилирует текст. При успехе возвращает `checked` и `version` |
| `bind` | Выполняет верхний уровень и перечисляет подписки `events`. Нужен хотя бы один обработчик. Событие не вызывается |
| `run` | Выполняет верхний уровень и обработчик выбранного события при его наличии |
| `inspect` | Вызывает код только для чтения. Запись состояния, команды, изменение заданий и сцены запрещены |
| `debug` | Выполняет код с остановками и ожидает команды отладчика |

Запрос для получения доступного API выглядит так.

```json
{"protocol":1,"mode":"api","source":""}
```

В ответе исполнения `ok` сообщает об успехе, `handled` показывает, найден ли обработчик. `logs` содержит строки, `commands` — объекты с `op` и `args`. Поля `state` и `quests` содержат возвращённые данные. В `profile` есть `micros`, `memory` и `instructionBlocks`. Ошибка даёт `ok = false`, `error` и `line`. Нулевой номер означает, что строку определить не удалось.

## Диалог с отладчиком

Для `debug` оставьте процесс открытым. На ответ `paused = true` прочитайте `line` и `variables` с `locals`, `saved` и `current`. Следующим вводом должна быть простая строка `step`, `continue`, `detach` или `stop` без кавычек JSON. Первая выполняет шаг, вторая идёт до следующей точки, третья снимает остановки до конца вызова, последняя завершает текущий вызов с ошибкой. Повторяйте до итогового ответа.

Одноразовый `subprocess.run` из упражнения закрывает вход сразу после запроса и не подходит для диалога. Для пошаговой работы используйте [редактор](script-debug.md) или двусторонние потоки `subprocess.Popen`. Реализация протокола доступна в [main.rs](https://github.com/Frenodin/planeptune-studio/blob/v0.1-beta.1/lua/src/main.rs).

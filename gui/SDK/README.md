# Planeptune Studio · Сценарии боя · API v1

[Схема, Python или Lua](Routes.ru.md) · [Graph, Python or Lua](Routes.en.md)

Python 3.9 или новее. В папке с planeptune.py выполните `python second_wind.py`. Откройте «Встреча» → «Свои механики» → «Схема логики» → «Импорт», выберите second-wind.svslogic.json. Проверьте узлы и нажмите «Применить». Сохраните встречу и экспортируйте .svsmod. Для обратного обмена нажмите «В файл» и прочтите его через Scenario.load(path). Редактор читает только данные.

```python
from planeptune import Scenario

scenario = Scenario()
first = scenario.when("loss", "heal", 25, hp=50)
scenario.when("timer", "drain", 5, after=first, seconds=2, limit=2)
scenario.when("gain", "set", 90, after=first, hp=85)
scenario.save("second-wind.svslogic.json")
```

Метод when возвращает номер узла от 1. В after задайте номер предыдущего узла. Ноль означает начало боя. События timer, loss и gain соответствуют таймеру, потере и приросту HP. Действия heal, drain и set восстанавливают, отнимают или устанавливают долю максимума HP. Порог hp и доля amount задаются в процентах от 1 до 100. Повтор через seconds от 1 до 600 игровых секунд, всего limit от 1 до 99 срабатываний. Таймер ждёт и перед первым запуском. При нескольких сработавших правилах учитывается их порядок. Изменения HP оцениваются по разнице соседних замеров примерно каждые 0,1 с. Собственные действия сами по себе не запускают новые события потери или прироста.

Для пакетного редактирования передайте словарь проекта в `result = scenario.attach(project, 7301, battle=1011)`. Метод возвращает копию с заменой правил ровно у одного противника. При нескольких совпадениях или отсутствии цели возникает ValueError. Максимум 12 узлов на копию.

## English

Use Python 3.9+ to run `python second_wind.py`. Open Encounter → Custom mechanics → Logic graph → Import. Apply, save the project and export. Use Save file and Scenario.load(path) for the return trip. Only scenario data enters the editor. Each rule returns its one-based ID. Use after=0 for battle start, or an earlier ID. Events are timer, loss and gain. Actions heal, drain and set use percentages of maximum HP. The hp threshold is inclusive. Use 1–600 seconds between uses and 1–99 uses. A timer waits before its first use. Up to 12 rules per enemy. Scenario.attach returns a deep copy and requires a unique target.

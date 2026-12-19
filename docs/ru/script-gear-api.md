# C# API для предметов, снаряжения и навыков

Адаптеры `Svs.Items` и `Svs.Skills` используют прототипы из игры. Для предмета нужен ID предмета, а для навыка — номер его разблокировки. Вызовы ниже относятся к [игровому плагину](script-plugin.md). Пути начинаются внутри `Resources`.

## Новый предмет на основе расходника

Сохраните файл `Resources/ration.json`. Прототип `100016` — **Сгусток бодрости**. Новая запись наследует его действие и предел запаса. Тексты ниже предназначены для учебного предмета.

```json
{
  "format": 1,
  "id": 8210004,
  "prototype": 100016,
  "nameId": 9210004,
  "descriptionId": 9210005,
  "name": "Atlas ration",
  "description": "A spare ration for the return trip."
}
```

В проекте `AtlasItems` из [примера подключения](script-adapters.md) добавьте `using Svs.Items;` и замените метод `Start`.

```csharp
public void Start(PackageContext context)
{
    if (context.Build != "11797782") return;
    string ration = ItemApi.RegisterConsumable(context, "ration", "ration.json");
    context.Info("Registered " + ration);
}
```

Проверьте, что при сборке текст попал в `Resources/ration.json` рядом с DLL. Если зарегистрированный ID пакета равен `studio.atlasitems`, ожидаемый ключ — `studio.atlasitems:ration`. Пример не выдаёт предмет автоматически. При необходимости сохраните ключ в поле своего класса и позже передайте его в `ItemApi.Give`.

## Методы ItemApi

Все регистрации возвращают строковый ключ. Первый параметр — `PackageContext`, остальные — строки.

| Метод | Что требуется |
|---|---|
| `RegisterConsumable(owner, key, resource)` | Прототип расходника и его JSON |
| `RegisterCostume(owner, key, resource, meshResource)` | Костюм с подходящими владельцем и моделью тела, плюс отдельный JSON геометрии |
| `RegisterArmor(owner, key, resource, meshResource)` | Подходящий прототип брони и владелец, поля `armor.vit` и `armor.men` |
| `RegisterWeapon(owner, key, resource, meshResource)` | Подходящее оружие владельца, поля `weapon.str` и `weapon.int` и совместимая правая точка крепления `WEAPON_RIGHT_01` |
| `Give(string key, int quantity)` | Возвращает `bool`. Нужны положительное количество, активный пакет, сохранение игрока и привязанная запись. Проверяет вместимость и точное изменение запаса |

Общие поля `format = 1`, положительные `id`, `prototype`, `nameId`, `descriptionId` и непустые `name`, `description` обязательны. Текстовые ID должны различаться и быть свободными. Для брони и оружия указанные бонусы заменяют соответствующие значения в копии параметров прототипа.

### Формат meshResource

Это текст JSON. Для второй записи резервируется ключ с суффиксом `.mesh`. В заголовке нужны `format = 1`, положительные `character` и `bodyModel`, непустые `prefab` и `bone`. У оружия допускается `transPrefab`. Имена сверяйте с реальным комплектом героя.

- `vertices` содержит от 3 до 65 535 вершин вида `[x, y, z, "RRGGBB"]`. Координаты конечны, цвет — шесть шестнадцатеричных цифр.
- `triangles` содержит от 3 до 393 210 целочисленных индексов, количество кратно трём. Нумерация с нуля. Для четырёх вершин пример двух граней — `[0,1,2,0,2,3]`. Индекс `4` уже вне диапазона.
- Проверка чисел не гарантирует, что в модели существует нужная кость или совпадает точка крепления. Сообщения `items.rejected` и `items.give` помогают различать ошибки подготовки и выдачи.

## Новый начальный навык комбо

В базовой `DbUnlock` строка `6010` относится к Юни `#6` и навыку `6022`. В `DbSkill` для `6022` указаны тип `0`, мощность 50 и стоимость 2 AP. Для отдельного варианта сохраним стоимость и зададим мощность 46. Сохраните `Resources/marker.json`.

```json
{
  "skill": 81700,
  "unlock": 81701,
  "nameId": 9210006,
  "descriptionId": 9210007,
  "prototypeUnlock": 6010,
  "name": "Range marker",
  "description": "A short burst with a teal hit ring.",
  "ringRgb": "20B2AA",
  "power": 46,
  "cost": 2
}
```

Подключите [адаптер Skills](script-adapters.md) и пространство имён `Svs.Skills`. В `Start` передайте `SkillApi.RegisterComboStart(context, "marker", "marker.json")`. Для такого ресурса нужна ссылка на `SvsSkills.dll`. По журналу `skills.bound` сверьте `skill=81700`, `unlock=81701` и владельца `6`. Привязка предшествует изучению навыка.

| Метод SkillApi | Результат |
|---|---|
| `RegisterComboStart(owner, key, resource)` | Строковый ключ. Нужен прототип начала комбо, положительные `power` и `cost` |
| `RegisterExeDrive(owner, key, resource)` | Строковый ключ. Требуется прототип EXE Drive и `cost = 0` при положительной мощности |
| `Learn(string key)` | `bool`. Проверяет разблокировку в сохранении владельца навыка и добавляет её при отсутствии |
| `SelectExeDrive(string key, bool useCustom)` | `bool`. Выбирает доступный собственный EXE при `true` или прототип при `false`. Оба варианта требуют существования соответствующей разблокировки |

Используйте свободные числовые ID навыка и разблокировки, разные текстовые ID и шестизначный цвет `ringRgb`. Проверенные здесь номера не были заняты в базовых таблицах. Сверьте их с активными модами своего проекта. Полные проверки доступны в [ItemAdapter.cs](https://github.com/Frenodin/planeptune-studio/blob/v0.1-beta.1/runtime-sdk/Items/1.3.0/Adapter/ItemAdapter.cs) и [SkillAdapter.cs](https://github.com/Frenodin/planeptune-studio/blob/v0.1-beta.1/runtime-sdk/Skills/1.1.0/Adapter/SkillAdapter.cs).

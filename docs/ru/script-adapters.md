# Семь адаптеров игрового SDK

Адаптер предоставляет плагину C# отдельный интерфейс к выбранному типу игровых данных. Когда нужна только реакция на событие или изменение существующего параметра, сначала проверьте [возможности Lua](script-api.md). Прямой вызов методов адаптера требует сборки плагина и совместимого клиента.

## Выберите сборку

| Путь в `runtime-sdk` | Выходной файл | ID плагина BepInEx | Публичный класс |
|---|---|---|---|
| `Heroes/1.2.0` | `SvsHeroes.dll` | `local.svs.heroes` | `Svs.Heroes.HeroApi` |
| `Creatures/1.3.0` | `SvsCreatures.dll` | `local.svs.creatures` | `Svs.Creatures.CreatureApi` |
| `Items/1.3.0` | `SvsItems.dll` | `local.svs.items` | `Svs.Items.ItemApi` |
| `Skills/1.1.0` | `SvsSkills.dll` | `local.svs.skills` | `Svs.Skills.SkillApi` |
| `Quests/1.0.0` | `SvsQuests.dll` | `local.svs.quests` | `Svs.Quests.QuestApi` |
| `Dialogues/1.0.0` | `SvsDialogues.dll` | `local.svs.dialogues` | `Svs.Dialogues.DialogueApi` |
| `Scenario/1.2.0` | `SvsScenario.dll` | `svs.scenario` | `Svs.Scenarios.ScenarioApi` |

- [Герои и противники](script-actors-api.md) охватывают играбельную запись, портреты, состав группы и встречу с одним или несколькими противниками.
- [Предметы и навыки](script-gear-api.md) охватывают выдачу предмета, снаряжение, геометрию, начало комбо и EXE Drive.
- [Задания и диалоги](script-story-api.md) охватывают заказ на сбор, выбор на карте и добавление реплик в ADV.

Версии в путях соответствуют исходникам адаптеров. Доступность исходников не означает наличие готового архива в [общих пакетах](script-sdk.md). В частности, `SvsScenario` для ADV и Python `Scenario` для механики боя решают разные задачи.

## Собрать нужные DLL

Откройте PowerShell в корне исходников и задайте `$client` и `$out` по [инструкции подготовки](script-runtime.md). Пример собирает весь набор для проверки. При обычной разработке оставьте в списке только нужные папки и пропустите вызов для ADV, если он не нужен.

```powershell
$packages = "$out/Packages"
& '.\runtime-sdk\1.0.0\Build.ps1' -Client $client -Output $packages
$adapters = @(
    'Heroes/1.2.0', 'Creatures/1.3.0', 'Items/1.3.0',
    'Skills/1.1.0', 'Quests/1.0.0', 'Dialogues/1.0.0'
)
foreach ($adapter in $adapters) {
    $name = $adapter.Split('/')[0]
    & "./runtime-sdk/$adapter/Build.ps1" -Client $client `
        -Packages $packages -Output "$packages/Svs$name"
}
& '.\runtime-sdk\Scenario\1.2.0\Build.ps1' -Client $client -Output "$out/Story"
Get-ChildItem -LiteralPath $packages, "$out/Story" -Recurse -Filter '*.dll'
```

Первые шесть сценариев получают путь к ядру через `-Packages`. Сценарий `Scenario` сам создаёт ядро и адаптер в двух подпапках. При подготовке комплекта оставьте одну совместимую копию `SvsExtender`. Параметр `-CoreKit` у сценариев адаптеров указывает папку со сценарием сборки ядра, по умолчанию `runtime-sdk/1.0.0`.

## Подключить адаптер к своему коду

Возьмите структуру [RouteWatch](script-plugin.md) и создайте отдельный проект `Lab/AtlasItems` со своим ID и именем класса. Уберите поле `visits` и задайте пустой `public void Stop() { }`. Для работы с `ItemApi` добавьте перед объявлением класса ещё один атрибут рядом с зависимостью от ядра.

```csharp
[BepInDependency("local.svs.items", ">=1.3.0 <2.0.0")]
```

В коде объявите `using Svs.Items;` и используйте [регистрацию предмета](script-gear-api.md). При компиляции укажите путь к нужной DLL. Параметр `-AdditionalReference` принимает и массив путей.

```powershell
& '.\runtime-sdk\1.0.0\Build.ps1' -Client $client `
    -PackageSource '.\Lab\AtlasItems' -Name AtlasItems `
    -Output "$out/AtlasItems" `
    -CoreDll "$packages/SvsExtender/SvsExtender.dll" `
    -AdditionalReference "$packages/SvsItems/SvsItems.dll"
```

Ссылка при компиляции сообщает компилятору типы. Атрибут `BepInDependency` задаёт требование загрузчику. Для установки через менеджер также нужны реальные пакеты с [зависимостями](dependency.md) в манифесте. Путь к DLL и ID архива определяются содержимым комплекта автора.

## Порядок вызовов

1. В `Load` зарегистрируйте свой `IModPackage`. В `Start` проверьте `context.Build` и вызывайте методы `Register…` с этим `PackageContext`, коротким локальным ключом и путём относительно `Resources`.
2. Если метод возвращает строку, сохраните её целиком. Обычно это `package_id:key`. Успешная регистрация означает, что ресурс передан адаптеру. Проверка таблиц и прототипов может произойти позже, когда они загрузятся.
3. Для действий в поле дождитесь активной записи и нужного состояния игры. Проверяйте возвращаемые логические значения и сообщения `SVS_SDK`. При ошибке регистрации не запускайте частично подготовленную механику.
4. Освобождайте собственное состояние в `Stop`. Наличие `Stop` у пакета не означает, что каждая добавленная запись имеет отдельный публичный метод удаления.

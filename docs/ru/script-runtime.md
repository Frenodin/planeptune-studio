# Собрать игровые модули из исходников

В исходниках Studio есть отдельные сценарии сборки для ядра SDK, адаптеров редактора и исполнителя Lua. Они используют локальные сборки клиента и пишут результат в каталог разработчика. Ни установка в игру, ни запуск игры при этом не выполняются.

## Проверить окружение

Используйте исходники тега [v0.1-beta.1](https://github.com/Frenodin/planeptune-studio/tree/v0.1-beta.1), Windows x64, PowerShell 7.4 или новее и подготовленный PC-клиент SvS сборки `11797782` с BepInEx IL2CPP. Нужны папки `dotnet`, `BepInEx/core` и уже созданные библиотеки `BepInEx/interop`. Клиентские сборки не включены в исходный код Studio.

Откройте PowerShell в корне исходников. Путь `.\Lab\Client` замените каталогом подготовленного клиента. Для результатов выберите отдельную папку вне игры и стенда.

```powershell
$client = (Resolve-Path '.\Lab\Client').Path
$out = Join-Path (Get-Location).Path 'build/atlas'
$refs = @(
    'dotnet/System.Runtime.dll'
    'BepInEx/core/BepInEx.Unity.IL2CPP.dll'
    'BepInEx/interop/Assembly-CSharp.dll'
)
foreach ($file in $refs) {
    Get-Item -LiteralPath (Join-Path $client $file)
}
```

Эти три файла проверяет первый этап `editor/Build.ps1`. Для полной сборки понадобятся и другие библиотеки из тех же каталогов. При ошибке `Missing local reference` проверьте корень клиента, а не только наличие исполняемого файла игры.

## Сборка для редактора

```powershell
.\editor\Build.ps1 -Client $client -Output "$out/Editor"
Get-ChildItem -LiteralPath "$out/Editor" -Filter '*.dll'
```

Без `-Packages` сначала создаются `Packages/SvsExtender/SvsExtender.dll` с `supported-build.json` и `Packages/SvsHeroes/SvsHeroes.dll`. При повторной сборке можно указать `-Packages` с папкой, содержащей оба подкаталога. Сценарий проверяет наличие двух DLL.

| Файлы в выходной папке | Назначение |
|---|---|
| `SvsCreatures.dll`, `SvsEditorEncounter.dll` | Противники и встречи |
| `StudioSkillAssignments.dll`, `StudioCombatForms.dll` | Назначения навыков и боевые формы |
| `StudioHeroes.dll`, `StudioLooks.dll` | Игровые герои и внешность |
| `StudioFields.dll`, `StudioMapTransforms.dll`, `StudioWorld.dll` | Изменения локаций, преобразования карты и участки мира |
| `StudioStory.dll`, `StudioMedia.dll` | Сюжет и медиа |
| `SvsDeveloperRoom.dll` | Комната разработчика |
| `SvsRouteAudit.dll` | Наблюдатель проверочного клиента |

Предупреждение `Save redirector omitted` означает, что для подготовки изолированных сохранений недостаёт отдельного компонента. Для компиляции других модулей он не нужен.

## Добавить перенаправление сохранений

Вместо `.\Lab\Studio` укажите каталог установленной версии Planeptune Studio 0.1 Beta. В нём должна быть папка `Editor` с официальным `SvsStandSaves.dll`.

```powershell
$runtime = (Resolve-Path '.\Lab\Studio').Path
.\editor\Build.ps1 -Client $client -Output "$out/Editor" `
    -Packages "$out/Editor/Packages" `
    -StandSaves "$runtime/Editor/SvsStandSaves.dll"
```

Сценарий сверяет SHA-256 этого файла со значением, которое также проверяет подготовка стенда. При несовпадении убедитесь, что используете правильную версию. Наблюдатель и перенаправление предназначены для изолированного клиента. Не переносите их в основную папку Steam.

## Собрать исполнитель Lua и адаптер

Для самостоятельного [исполнителя](script-worker.md) понадобится Rust с Cargo. Первая команда запускает тесты Cargo и собирает выпуск с зависимостями из `Cargo.lock`. Вторая использует уже полученный `svs-lua.exe` и локальные игровые библиотеки.

```powershell
.\lua\Build.ps1 -Output "$out/Lua"
.\lua\Build-Bridge.ps1 -Client $client -Output "$out/Lua"
```

После первой команды в `$out/Lua` лежит `svs-lua.exe`. Вторая создаёт `SvsExtender` и `StudioLua`. В `StudioLua` должны оказаться `StudioLua.dll` и копия `svs-lua.exe`. Совпадение API можно проверить запросом `api` и сравнением с `lua/SDK/API.json`.

Для сборки комплекта служит `lua/Bundle.ps1`. Ему нужны `-Bin` с исполнителем, `-PythonPath`, `-Client` и `-RuntimeFrom` с совместимыми файлами `SDK/Runtime`. Сценарий проверяет примеры и справку, вызывает сборку адаптера, создаёт пакет Lua и копирует файлы комплекта. Перед запуском выберите отдельный каталог сборки, поскольку совпадающие имена в нём заменяются.

## Что выбрать для своей разработки

Для небольшого плагина достаточно [ядра SvsExtender](script-plugin.md). Для работы с таблицами через готовые сборки изучите [отдельные адаптеры](script-adapters.md). Точные списки библиотек приведены в [editor/Build.ps1](https://github.com/Frenodin/planeptune-studio/blob/v0.1-beta.1/editor/Build.ps1) и [lua/Build-Bridge.ps1](https://github.com/Frenodin/planeptune-studio/blob/v0.1-beta.1/lua/Build-Bridge.ps1).

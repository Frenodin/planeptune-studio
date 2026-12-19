# Первый игровой плагин для SvsExtender

Ядро `local.svs.extender` в исходниках `1.0.0` управляет загрузкой пакетов C#, текстовыми ресурсами и уведомлением о входе на поле. В примере `studio.routewatch` хранит в памяти счётчик входов в Вестибюль Башни Планептуна и пишет в журнал строку из ресурсов. Изменять данные игры для проверки компиляции не нужно.

## Файлы проекта

Создайте в рабочем каталоге следующую структуру. В `tower.txt` поместите строку `Tower visit` в UTF-8.

```text
Lab/
  RouteWatch/
    RouteWatch.cs
    Resources/
      tower.txt
```

В `RouteWatch.cs` сохраните исходный код плагина.

```csharp
using BepInEx;
using BepInEx.Unity.IL2CPP;
using Svs.Extender;

[BepInProcess("neptunia-sisters-vs-sisters.exe")]
[BepInPlugin("studio.routewatch", "Route Watch", "1.0.0")]
[BepInDependency(CorePlugin.Guid, ">=1.0.0 <2.0.0")]
public sealed class RouteWatch : BasePlugin, IModPackage
{
    private int visits;

    public override void Load()
    {
        if (!ModApi.Register("studio.routewatch", ModApi.ApiMajor, this))
            Log.LogWarning("Registration declined");
    }

    public void Start(PackageContext context)
    {
        visits = 0;
        string label = context.RegisterText("tower", "tower.txt");
        bool listening = context.OnFieldEntered(map =>
        {
            if (map != 108001) return;
            if (ModApi.TryGetText(label, out string text))
                context.Info(text.Trim() + " #" + ++visits);
        });
        if (!listening) context.Info("Field events unavailable");
    }

    public void Stop() => visits = 0;
}
```

Регистрация в `Load` добавляет пакет в очередь. Ресурс и обработчик объявляются в `Start`. Счётчик работает в рамках процесса. При первом входе на карту `108001` ожидается запись `SVS_SDK|message|studio.routewatch|Tower visit #1`, при следующем входе — номер 2. Сравнение карты выполняется до чтения текста.

## Компиляция без установки

Задайте `$client` и `$out` по [инструкции сборки](script-runtime.md) и выполните команды в корне исходников.

```powershell
$kit = '.\runtime-sdk\1.0.0\Build.ps1'
& $kit -Client $client -Output "$out/Packages"
& $kit -Client $client -Output "$out/RouteWatch" `
    -PackageSource '.\Lab\RouteWatch' -Name RouteWatch `
    -CoreDll "$out/Packages/SvsExtender/SvsExtender.dll"
Get-ChildItem -LiteralPath "$out/RouteWatch" -Recurse
```

Первый вызов создаёт ядро и `supported-build.json` в `Packages/SvsExtender`. Второй компилирует `RouteWatch.dll` и копирует `Resources/tower.txt`. Проверьте оба файла и содержимое текста. Эта пара команд не формирует архив `.svsmod`. Для подготовки пакета учитывайте зависимость от `local.svs.extender` версии `>=1.0.0 <2.0.0` и сохраните папку ресурсов рядом с DLL.

Сценарий использует C# 10 с проверкой допустимости `null`. Из `-PackageSource` читаются файлы `*.cs` только верхнего уровня по имени. Вложенные ресурсы копируются рекурсивно. Имя `-Name` начинается с латинской буквы и может содержать буквы, цифры и точки. Для других DLL и общих исходников есть массивы `-AdditionalReference` и `-AdditionalSource`.

## Публичный контракт ядра

| Член | Назначение |
|---|---|
| `ModApi.ApiMajor` | Целое `1` |
| `ModApi.GameBuild` | Строка подтверждённой сборки или `null` |
| `ModApi.Register(string id, int apiMajor, IModPackage package)` | Возвращает `bool`. Открыто во время регистрации. Нужен непустой уникальный ID из `a–z`, цифр, `.`, `-`, `_` |
| `IModPackage.Start(PackageContext context)` | Инициализация после загрузки модулей в порядке регистрации. Возвращаемого значения нет |
| `IModPackage.Stop()` | Освобождение ресурсов в обратном порядке. Также вызывается при ошибке старта своего пакета |
| `PackageContext.Id`, `PackageContext.Build` | Собственный ID и та же строка сборки, что у `ModApi.GameBuild` |
| `context.Info(string message)` | Запись со своим ID и префиксом `SVS_SDK` |
| `context.RegisterText(string key, string relativeFile)` | Во время `Start` читает текст относительно `Resources`. Уникальный локальный ключ по правилам ID. Возвращает строку `id:key` |
| `ModApi.TryGetText(string qualifiedId, out string text)` | Возвращает `true` для известного ключа уже активного пакета. Для собственного текста читайте его после завершения `Start` |
| `context.OnFieldEntered(Action<uint> handler)` | Во время `Start` регистрирует один обработчик карты. Возвращает `false` для неподдерживаемой сборки |

Регистрация, подписка и чтение общего текста требуют главного потока Unity. Используйте относительный путь к файлу внутри `Resources`. Полный путь, двоеточие в имени и выход за каталог не допускаются.

## Диагностика жизненного цикла

В журнале `SVS_SDK` успешному запуску соответствуют `registered`, `chainloader-finished`, `starting`, `started` и `ready`. При `rejected` проверьте фазу, номер API и уникальность ID. При `start-error` убедитесь, что все ресурсы существуют. Реализуйте `Stop` с учётом частичного старта.

Ядро сопоставляет версию Unity `2021.2.5f1`, архитектуру `X64` и контрольные суммы `GameAssembly.dll` и `global-metadata.dat` с [профилем сборки](https://github.com/Frenodin/planeptune-studio/blob/v0.1-beta.1/runtime-sdk/1.0.0/Core/supported-build.json). При несовпадении поле `Build` пусто и подписка на карту пропускается. Для собственных обращений к игровым объектам самостоятельно проверяйте `Build`.

На поддерживаемой сборке наблюдатель ждёт активной карты с управляемым персонажем и положительным ID. Событие `field.entered` приходит при изменении обнаруженного номера, включая переход от отсутствия карты к карте. Исключение в обработчике снимает его подписку и даёт `handler-error`. Сбой самого наблюдателя даёт `field-disabled`. Подробности в [Extender.cs](https://github.com/Frenodin/planeptune-studio/blob/v0.1-beta.1/runtime-sdk/1.0.0/Core/Extender.cs).

# Собственное расширение C# для API 2

Соберём программу `HpMargin`, которая читает HP выбранного врага и считает разницу относительно 1 650. Результат можно вернуть в Studio, показать в отдельном окне или приложить к запросу на закрепление записи. Исходники игры и ссылка на Studio.exe для компиляции не требуются.

## Обработчик запроса

Для сравнения с вашим кодом [скачайте исходник HpMargin.cs](../wiki/examples/HpMargin.cs).

Создайте отдельную папку, скопируйте в неё [StudioExtension.cs](https://github.com/Frenodin/planeptune-studio/blob/v0.1-beta.1/SDK/Extensions/StudioExtension.cs) из `SDK/Extensions` и сохраните рядом `HpMargin.cs` в UTF-8.

```csharp
using System;
using System.Windows.Forms;
using Planeptune.Extensions;

public static class HpMargin
{
    [STAThread]
    public static int Main(string[] args)
    {
        if (args.Length != 1 || args[0] != "--studio-extension") return 2;
        return Api.Run(Handle);
    }

    static Reply Handle(Request request)
    {
        var row = request.selection;
        bool en = request.language == "en";
        int hp;
        if (row.kind != "enemy" || row.stats == null ||
            !row.stats.TryGetValue("hp", out hp))
            return Reply.Note(en ? "No enemy HP" : "Нет HP противника");
        string label = "#" + row.id + " " + row.name;
        string text = label + " | HP " + hp + " | " +
            (en ? "Margin " : "Разница ") + (hp - 1650);
        if (request.action == "pin") return Reply.Pin(text);
        if (request.action == "view")
            MessageBox.Show(text, en ? "HP margin" : "Запас HP");
        else if (request.action != "measure")
            throw new ArgumentException("action");
        return Reply.Note(text);
    }
}
```

`Api.Run` проверяет версию, читает запрос и сам отвечает в стандартный вывод. Не выводите туда отладочные строки. `Reply.Note` показывает сообщение в Studio. `Reply.Pin` просит закрепить переданную ранее карточку. Обработчик проверяет категорию и наличие `hp` до вычисления.

## Сборка и манифест

В папке с двумя файлами откройте PowerShell на Windows с компилятором .NET Framework 4 и библиотекой Windows Forms. Следующие команды создают или заменяют два файла сборки `HpMargin.exe` и `HpMargin.svsext.json`.

```powershell
$fx = Join-Path $env:SystemRoot 'Microsoft.NET/Framework64/v4.0.30319'
$csc = Join-Path $fx 'csc.exe'
& $csc /nologo /target:exe /codepage:65001 /out:HpMargin.exe `
    "/reference:$fx/System.Web.Extensions.dll" `
    "/reference:$fx/System.Windows.Forms.dll" `
    .\StudioExtension.cs .\HpMargin.cs
if ($LASTEXITCODE) { throw 'Compilation failed' }

$hash = (Get-FileHash -LiteralPath .\HpMargin.exe -Algorithm SHA256).Hash
$manifest = [ordered]@{
    api = 2
    id = 'studio.hpmargin'
    ru = 'Запас HP'
    en = 'HP margin'
    entry = 'HpMargin.exe'
    sha256 = $hash.ToLowerInvariant()
    capabilities = @('selection.read', 'panel.show', 'record.pin')
    actions = @(
        @{id='measure'; kind='command'; ru='Рассчитать'; en='Measure'; categories=@('enemy')}
        @{id='view'; kind='panel'; ru='Показать'; en='View'; categories=@('enemy')}
        @{id='pin'; kind='command'; ru='Закрепить'; en='Pin'; categories=@('enemy')}
    )
}
$json = ConvertTo-Json -InputObject $manifest -Depth 6
$path = Join-Path (Get-Location).Path 'HpMargin.svsext.json'
[IO.File]::WriteAllText($path, $json, [Text.UTF8Encoding]::new($false))
```

Повторяйте создание манифеста после каждой сборки. Установите оба файла по [инструкции для расширений](script-extensions.md). Для `#130` ожидается разница 30. У героев все три действия этого модуля должны быть недоступны.

## Контракт манифеста

| Поле | Ограничения |
|---|---|
| `api` | Число `2` |
| `id` | Уникальный ID модуля, начинается со строчной латинской буквы. Затем допускаются строчные буквы ASCII, цифры, `.`, `_`, `-`. Всего 1–63 символа |
| `ru`, `en` | Обе подписи обязательны, без управляющих символов, до 100 единиц UTF-16. Правило действует и для действий |
| `entry` | Имя соседнего файла с расширением `.exe`. Основа длиной 1–64 начинается с латинской буквы или цифры, далее возможны также `_` и `-` |
| `sha256` | 64 шестнадцатеричные цифры в нижнем регистре. Размер программы от 1 байта до 32 МиБ |
| `capabilities` | Уникальные разрешённые имена, до 12. Сейчас известны три. Обязательна `selection.read`, для окна нужна `panel.show`, для закрепления — `record.pin` |
| `actions` | От 1 до 12 описаний. Каждое имеет уникальный в модуле `id` по тем же правилам, две подписи и `kind` со значением `command` или `panel` |
| `categories` | Необязательный список внутри действия из 1–64 кодов типов по правилам ключа. Без списка допускается любая выбранная запись |

Для программы и её каталога исключены точки повторной обработки файловой системы. Описание должно помещаться в [общие ограничения файлов расширений](script-filters.md).

## Обмен с редактором

Studio запускает программу с `--studio-extension` в каталоге её файла. Вход — одна строка JSON в UTF-8. Упрощённая запись теста содержит только одну характеристику.

```json
{"api":2,"language":"en","action":"measure","selection":{"kind":"enemy","id":130,"level":9,"name":"Rabii","modelKey":null,"stats":{"hp":1680}}}
```

Поле `language` равно `ru` или `en`, `action` — ID действия. Поля `selection` содержат тип, ID, уровень, отображаемое имя, ключ модели и словарь целых характеристик. У части записей данные модели или характеристик отсутствуют. Полного каталога или путей к игре в запросе нет.

Пример ответа для этого запроса состоит из двух строк.

```text
STUDIO-READY-2
{"command":"message","message":"#130 Rabii | HP 1680 | Margin 30"}
```

Для закрепления `command` меняется на `pin`. Сообщение должно быть непустым, до 1 000 единиц UTF-16 без управляющих символов. После ответа требуется код завершения 0. При ошибке можно вывести одну короткую строку в стандартный поток ошибок.

## Время ожидания

Редактор отводит до 8 секунд на передачу запроса, 10 секунд на подтверждение и 10 секунд на ответ команды. У действия `panel` на ответ есть 30 минут. После выдачи результата процесс должен завершиться за 2,5 секунды. Чтение ограничено 100 символами для подтверждения, 8 192 для ответа и 1 024 для строки ошибок. Прерывание или ошибка фиксируются в [EditorModules.cs](https://github.com/Frenodin/planeptune-studio/blob/v0.1-beta.1/gui/EditorModules.cs).

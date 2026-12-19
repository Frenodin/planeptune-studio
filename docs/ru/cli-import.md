# Проверка импорта, выбор зависимостей и очередь

Менеджер различает пути к новым архивам и хеши уже известных пакетов. Для первых начните с `library preview`, для вторых — с `library add --explain`. Оба варианта позволяют увидеть будущий состав профиля до подтверждения. Подготовьте [переменные PowerShell](commands.md).

## Повторно проверьте знакомые архивы

```powershell
$raw = & $mgr library preview --library $lib --profile $profileName $core $lua $welcome
if ($LASTEXITCODE -eq 0) {
    $preview = $raw | ConvertFrom-Json
    $preview | Select-Object active_count,new_objects,added_bytes,unresolved
    $preview.space.drives
}
```

При повторном просмотре тех же трёх архивов в Lastation получили `active_count = 3`, `new_objects = 0`, `added_bytes = 0` и `unresolved = 0`. В `space.drives` поле `reused` отражает повторно используемые байты. `required` и `missing` показывают потребность по каждому диску. При `space.ok = false` сначала освободите место.

Сверьте список `packages`, особенно активные версии, подписи и `code_paths`. Если в ответе есть нерешённые пересечения, изучите `fields` и `file_conflicts`. Для перенесённых решений проверьте `carried_fields`. При внесении согласованного набора используйте синтаксис `library import --library LIB --profile NAME --expect PREVIEW FILE.svsmod...`. Здесь `PREVIEW` — поле `token` из обычного предварительного просмотра с теми же файлами. Простой импорт архивов допускает пропуск `--expect`, но в таком случае менеджер не сверит результат с просмотренным составом.

## Разберите несовместимость

```powershell
& $mgr library preview --library $lib --profile $profileName --explain $core $lua $welcome
& $mgr library queue --library $lib --profile $profileName list
```

1. В результате `--explain` смотрите `requested`, `before`, `issues`, `errors` и `plans`. В Lastation первый план сохранял три пакета в прежнем порядке. Список `changes` был пуст и `dropped` равнялся нулю.
2. Если есть альтернативы, проверьте в каждой `order`, `changes`, `dropped` и `unresolved`. Поиск ограничен 4096 состояниями и 12 планами. При `limited = true` список может быть неполным.
3. Подставьте `token` выбранного плана вместо `SOLUTION` в `library preview --library LIB --profile NAME --solution SOLUTION FILE.svsmod...`. Ответ содержит новое подтверждение `PREVIEW` для этого набора.
4. Формат записи решения — `library import --library LIB --profile NAME --solution SOLUTION --expect PREVIEW FILE.svsmod...`. Если библиотека или файлы изменились, начните проверку заново.

Для одного архива из библиотеки используйте `library add --library LIB --profile NAME --explain SHA`. После выбора формат включения — `library add --library LIB --profile NAME --solution SOLUTION SHA`. Подтверждение `--expect` здесь не принимается. Простой `add SHA` с параметрами библиотеки сразу меняет профиль. Не смешивайте `--solution` и `--explain`.

## Обработайте очередь

Очередь принадлежит конкретной паре библиотеки и профиля. Добавьте действие к `library queue --library LIB --profile NAME`.

| Действие | Что происходит |
| --- | --- |
| `list` | Возвращает `jobs` и ключ следующей готовой строки `next`. Пустая очередь даёт `[]` и `null`. Уже включённая копия может получить пометку `duplicate`. |
| `add FILE.svsmod...` | Добавляет пути к исходным файлам в состояние `pending`. Предел очереди — 2048 строк. |
| `check KEY` | Проверяет ожидающую строку. Видны ID, версия, хеш, зависимости и состояние `ready` либо причина проблемы в `detail`. |
| `pause KEY`, `retry KEY` | Приостановить незавершённую строку или вернуть её в `pending`. Если изменился архив, добавьте его заново. |
| `fail KEY MESSAGE` | Служебная отметка об ошибке. Сообщение передают одним аргументом. |
| `remove KEY`, `clear` | Первое действие убирает указанную строку. Второе очищает только `done` и `duplicate`. |

Для готовой строки добавьте `--job KEY` к `preview` и `import`. Передавайте один и тот же путь к одному `.svsmod`. При записи обязательно `--expect PREVIEW`. Приоритет следующей строки учитывает готовые зависимости. `next` сам ничего не устанавливает. `--cancel-stdin` предназначен для управляющего процесса, который держит открытым поток ввода. Принятый байт или закрытие потока запрашивает остановку.

## Особые форматы

- Файл `profile.svschoices.json` можно передать вместе с соответствующими архивами. При несовпадении состава или устаревшем выборе менеджер откажет.
- [Комплект `profile.svscollection.json`](cli-exchange.md) требует нового имени профиля. Передавайте только этот файл.
- [Обновление `.svsdelta`](cli-updates.md) также выбирают отдельно. Для него и для комплекта нужен предварительный просмотр и `--expect`. Поиск альтернатив с `--explain` работает с обычными архивами.

После импорта проверьте [порядок и целостность](cli-library.md), затем [доверие и конфликты](cli-settings.md).

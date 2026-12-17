# Planeptune Studio · SDK расширений каталога

## Собственное окно и команда · API 2

Требуются Windows x64, PowerShell и компилятор C# из .NET Framework 4.x с WPF. В исходнике примера нет зависимостей от игры и редактора. Собирайте только знакомый вам код. Скрипт сборки запускает полученную программу, чтобы получить описание и контрольную сумму.

1. Скопируйте папку SDK/Extensions в папку для разработки. Откройте в ней PowerShell. Выполните команды ниже.
2. Откройте в редакторе «Расширения каталога». Скопируйте путь из верхней строки. Поместите туда **оба** файла из dist, SelectionInspector.exe и SelectionInspector.svsext.json. После каждой пересборки обновляйте пару вместе.
3. Выберите Слайну #110 в каталоге. Вернитесь в «Расширения каталога» → «Окна и команды» и выберите «Инспектор выделения». Сверьте путь и SHA-256 со своей сборкой. Отметьте доверие только к известной программе. Нажмите «Характеристики». Панель должна показать уровень 1 и 288 HP. Кнопка «Закрепить карточку» открывает вкладку записи. Эту команду можно также вызвать напрямую из редактора.
4. Для отключения выберите «Отключить». После сбоя редактор оставляет модуль выключенным. Проверьте причину в окне и исправьте программу. «Включить снова» снимает блокировку. Для удаления закройте окно расширения и уберите из папки оба файла.

```powershell
.\Build.ps1
.\dist\SelectionInspector.exe
.\dist\SelectionInspector.exe 1
.\dist\SelectionInspector.exe 2 'selection.read,panel.show'
```

Первая диагностика печатает требуемый API и возможности. Две последние команды специально показывают несовместимость и завершаются с кодом 2. Для запуска из PowerShell передавайте список возможностей одной строкой. В первой проверке не подходит версия. Во второй не хватает record.pin.

**Граница доверия.** Файл EXE работает с правами текущего пользователя Windows. Контрольная сумма позволяет проверить соответствие файла описанию. Она не устанавливает личность автора. Возможности ниже регулируют запросы к редактору. Сама Windows-программа сохраняет доступ к файлам и сети по правилам учётной записи. При открытии каталога редактор читает описания. Программу он запускает только по команде пользователя.

## Как изменить пример

В [SelectionInspector.cs](SelectionInspector.cs) измените Describe и Handle. Для нового модуля задайте собственный id, названия ru и en, список capabilities и от 1 до 12 действий actions. У действий есть уникальный id, два названия, вид panel или command и необязательный список categories. Сравнение категорий точное. Для другого имени программы замените обе строки SelectionInspector в именах выходных файлов в [Build.ps1](Build.ps1). Сохраните исходники в UTF-8. Метод Describe определяет имя фактической программы и вычисляет SHA-256. В [StudioExtension.cs](StudioExtension.cs) приведены точные типы и проверки.

| Возможность | Назначение |
|---|---|
| selection.read | Обязательная. Принимает снимок одной выбранной записи с полями kind, id, name, modelKey, level, stats. Модель и характеристики могут отсутствовать. |
| panel.show | Позволяет зарегистрировать действие panel с собственным окном. |
| record.pin | Разрешает ответ Reply.Pin для текущей записи. Выбрать другой ID через ответ нельзя. |

Каждое действие запускается в отдельном процессе с аргументом `--studio-extension`. SDK читает одну строку JSON в UTF-8 из stdin. Поля запроса — api, language (ru или en), action и selection. В stdout SDK пишет строку `STUDIO-READY-2` и одну строку JSON с полями command (message или pin) и message (1–1000 знаков без управляющих символов). Используйте Reply.Note для сообщения и Reply.Pin для закрепления. Диагностику направляйте в stderr. Ненулевой код выхода, неверный протокол или запрещённая команда отключают модуль. Отмена кнопкой «Остановить» не блокирует его.

Редактор проверяет до 100 описаний по 64 КиБ. Поддержан отдельный EXE рядом с описанием, до 32 МиБ. На подтверждение API отводится 10 секунд, на команду 10 секунд, на работу окна 30 минут. При смене языка сообщения самого расширения определяет request.language. Если понадобится другой каталог для испытаний, запустите отдельную тестовую сборку с SVS_EDITOR_LANGUAGE_FILE, указывающим на файл языка в каталоге испытаний. Рядом с ним редактор хранит Extensions и ExtensionState.

## Quick start · API 2

Build the trusted example with `.\Build.ps1` in a writable copy of this folder on Windows x64 with .NET Framework 4.x and WPF. Run `.\dist\SelectionInspector.exe` to print the API and capabilities. The build runs the example to generate its manifest. Copy both files from dist to the folder displayed in Catalog extensions. Select Dogoo #110, reopen Catalog extensions → Windows and commands, verify the program and choose Statistics. You should see level 1 and 288 HP. Pin record works from either window.

Only run programs you trust. They run with your Windows account permissions. SHA-256 checks consistency with the manifest. API permissions constrain messages to Studio only. A failed module stays disabled until you enable it again. The Stop button cancels the current invocation. To customise the example, edit Describe and Handle, assign a unique module ID, then rebuild and replace both files. Use the same input and output types as StudioExtension.cs.

## Фильтры каталога · API 1

В окне «Расширения каталога» скопируйте путь из первой строки. Положите туда slaynu.svsext.json и заново откройте окно. Выберите строку и нажмите «Перейти к карточке».

Copy the example into the directory shown under Catalog extensions. Reopen, select a row and click Open record.

UTF-8, *.svsext.json, up to 100 files, 64 KiB each. Required fields: api = 1, ru and en (1–100 characters). Optional predicates are combined with AND. kind matches an exact record category (hero, enemy, weapon, skill, exe, quest). ids is an array of up to 1024 numeric IDs. levelMax is inclusive. stat and minimum must be supplied together, matching the exact stats key and an inclusive integer lower bound. No scripts, DLLs or network access. Unknown properties are ignored. Invalid files are skipped, hover over the counter to see their names.

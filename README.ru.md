# Planeptune Studio 0.1 Beta.1

**[Открыть Wiki](https://frenodin.github.io/planeptune-studio/ru/)** · [Первый мод](https://frenodin.github.io/planeptune-studio/ru/first-mod.html) · [Поддерживаемые игры](https://frenodin.github.io/planeptune-studio/ru/import-support.html) · [Файлы для практики](https://frenodin.github.io/planeptune-studio/ru/exercises.html) · [English Wiki](https://frenodin.github.io/planeptune-studio/en/)

**[Скачать 0.1 Beta.1 для Windows x64 · ZIP](https://github.com/Frenodin/planeptune-studio/releases/download/v0.1-beta.1/Planeptune-Studio-0.1-Beta.1-Editor.zip)** · [Установка и примечания](https://github.com/Frenodin/planeptune-studio/releases/tag/v0.1-beta.1) · [English](README.md)

**Для первой установки** · [SVS Fix от Frenodin, установщик 1.0.1](https://github.com/Frenodin/neptunia-svs-fix/releases/tag/v1.0.1) уже содержит BepInEx Unity IL2CPP. Если Studio распознала работающий плагин, этот шаг можно пропустить.

Редактор и менеджер модов для *Neptunia: Sisters VS Sisters* в Steam, сборка `11797782`. Интерфейс на русском и английском.

[![Перемещение тёмного единорога в 3D-редакторе карты](docs/screenshots/02-Dark-Unicorn.png)](docs/screenshots/02-Dark-Unicorn.png)

| Примерка оружия | Редактор диалогов | Профили модов |
| :---: | :---: | :---: |
| [![Примерка меча на Нептун в окне анимации](docs/screenshots/01-Neptune.png)](docs/screenshots/01-Neptune.png) | [![Диалог с выбором у подозрительной точки сохранения](docs/screenshots/05-Pudding-Quest.png)](docs/screenshots/05-Pudding-Quest.png) | [![Порядок загрузки и содержимое пакетов в примере профиля](docs/screenshots/18-Mod-Manager.png)](docs/screenshots/18-Mod-Manager.png) |

<details>
<summary>Ещё 12 скриншотов · Карты, персонажи, квесты, импорт и Lua</summary>

| Виртуальный лес | Группы врагов | Условия квеста |
| :---: | :---: | :---: |
| [![Мосты, двери и точки появления в Виртуальном лесу](docs/screenshots/06-Virtua-Forest.png)](docs/screenshots/06-Virtua-Forest.png) | [![Расстановка групп противников на карте](docs/screenshots/11-Enemy-Groups.png)](docs/screenshots/11-Enemy-Groups.png) | [![Квест №1230 с условиями начала и сценой завершения](docs/screenshots/15-Quest-Conditions.png)](docs/screenshots/15-Quest-Conditions.png) |

| Каталог героев | Мастер персонажей | Навыки EXE |
| :---: | :---: | :---: |
| [![Базовые характеристики и экипировка Нептун](docs/screenshots/10-Hero-Catalog.png)](docs/screenshots/10-Hero-Catalog.png) | [![Создание игрового персонажа по шаблону](docs/screenshots/13-Hero-Wizard.png)](docs/screenshots/13-Hero-Wizard.png) | [![Назначение Нептун EXE «Сокрушительный отстрел» на 32-м уровне](docs/screenshots/14-EXE.png)](docs/screenshots/14-EXE.png) |

| Оружие | Материалы HDD | Просмотр текстур |
| :---: | :---: | :---: |
| [![Карточка Beam Katana B и бонусы к характеристикам](docs/screenshots/12-Weapons.png)](docs/screenshots/12-Weapons.png) | [![Настройка материала оружия для формы HDD](docs/screenshots/09-Materials.png)](docs/screenshots/09-Materials.png) | [![Предпросмотр текстуры TID с ночной панорамой](docs/screenshots/16-Textures.png)](docs/screenshots/16-Textures.png) |

| Megadimension VII | Re;Birth2 | Отладка Lua |
| :---: | :---: | :---: |
| [![Формы Нептун в Megadimension Neptunia VII](docs/screenshots/03-Megadimension-VII.png)](docs/screenshots/03-Megadimension-VII.png) | [![Подбор экипировки Ноар из Re;Birth2](docs/screenshots/07-ReBirth2.png)](docs/screenshots/07-ReBirth2.png) | [![Локальный тест счётчика посещений карты на Lua](docs/screenshots/17-Lua.png)](docs/screenshots/17-Lua.png) |

</details>

Нажмите на снимок, чтобы открыть его в полном размере. Руж и Шинку показаны в примере профиля и в комплект редактора не входят.

## С чего начать

1. Закройте игру и Studio. Сделайте резервные копии сохранений, модов и проектов.
2. Скачайте **SVS-Fix-1.0.1-Setup-x64.exe** со [страницы релиза Frenodin](https://github.com/Frenodin/neptunia-svs-fix/releases/tag/v1.0.1). Выберите папку с `neptunia-sisters-vs-sisters.exe`. Отдельно ставить BepInEx не нужно. Номер игрового плагина остаётся 1.0.0.
3. Распакуйте ZIP редактора вне папки игры. Запустите `Planeptune Studio Setup 0.1 Beta.exe`. Укажите ту же игру и отдельную папку для Studio. Для обновления выберите текущую папку Studio. Если только что установили SVS Fix, нажмите **Проверить**.

**Неполный загрузчик** · Запустите новый установщик SVS Fix. Если он сообщает о конфликте, сохраните копию модов и восстановите или удалите другой загрузчик его установщиком. Не удаляйте всю папку BepInEx.

**Неизвестная версия файла** · Beta.1 распознаёт оригинальные файлы Steam и поддерживаемую русификацию. Дождитесь первой переиндексации. Если ошибка осталась, пришлите относительный путь файла, его SHA-256 и номер сборки Steam.

В редакторе откройте карту, выберите противника и переместите его в 3D. Сохраните встречу и экспортируйте изменения в `.svsmod`. В менеджере можно проверить конфликты, изменить порядок загрузки и откатить установку. Для экспериментального импорта из других частей нужны локальные копии этих игр.

## Материалы для авторов модов

- [Первый мод на Lua](lua/SDK/Tutorial.ru.md)
- [Справочник Lua](lua/SDK/Reference.ru.md) и [отладка](lua/SDK/Debug.ru.md)
- [Сценарии боя, Python и Lua](gui/SDK/Routes.ru.md)
- [Расширения редактора](SDK/Extensions/README.md)

## Сборка

Понадобятся PowerShell 7.4 или новее, .NET Framework 4.8 с компилятором C#, Python 3.11 или новее, Rust с Cargo и LLVM-MinGW x64. Проверено с Rust 1.100.0 для `x86_64-pc-windows-gnu`. Добавьте инструменты в PATH и запустите в корне репозитория

```powershell
./Build.ps1
```

Сценарий запускает тесты Rust и собирает менеджер, обработчик Lua, интерфейс и модуль 3D. Для запуска требуются компоненты установленной [версии 0.1 Beta.1](https://github.com/Frenodin/planeptune-studio/releases/tag/v0.1-beta.1) и [SVS Fix](https://github.com/Frenodin/neptunia-svs-fix/releases/tag/v1.0.1). Укажите папку версии, где рядом находятся `Planeptune Studio.exe` и `SHA256SUMS.txt`. Замените путь в примере на свой.

```powershell
$runtime = 'D:\Apps\Planeptune Studio\v-85f9a70b1f5cf0b5'
./Build.ps1 -RuntimeFrom $runtime
& './build/Studio/Planeptune Studio.exe'
```

Локальная сборка получает из установленной версии среду Python, проигрыватель Unity, плагины и пакеты SDK. Сценарий сверяет контрольные суммы и помещает результат в `build/Studio`. Для [отдельной сборки игровых плагинов](runtime-sdk/README.md) нужен подготовленный клиент игры. Инструменты выпуска и часть интеграционных тестов зависят от дополнительных локальных ресурсов.

## Лицензия

Собственный код Planeptune Studio распространяется по [лицензии MIT](LICENSE). Сторонние компоненты сохраняют свои лицензии. Права на названия и материалы игр принадлежат их владельцам. Репозиторий не содержит клиент игры, моды с дополнительными персонажами и пользовательские проекты.

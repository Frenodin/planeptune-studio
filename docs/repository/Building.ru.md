# Сборка и SDK

[Planeptune Studio](../../README.ru.md) · [Руководство](https://frenodin.github.io/planeptune-studio/ru/) · [English](Building.md)

Сборка из исходников нужна для разработки. Чтобы пользоваться редактором, скачайте [готовую версию](https://github.com/Frenodin/planeptune-studio/releases/tag/v0.1-beta.1) и откройте [руководство по установке](https://frenodin.github.io/planeptune-studio/ru/install.html).

## Материалы для авторов модов

- [Первый мод на Lua](../../lua/SDK/Tutorial.ru.md)
- [Справочник Lua](../../lua/SDK/Reference.ru.md) и [отладка](../../lua/SDK/Debug.ru.md)
- [Сценарии боя, Python и Lua](../../gui/SDK/Routes.ru.md)
- [Расширения редактора](../../SDK/Extensions/README.md)

## Сборка

Понадобятся PowerShell 7.4 или новее, .NET Framework 4.8 с 64-разрядным компилятором C#, Python 3.11 или новее, Rust с Cargo и LLVM-MinGW x64. Проверено с Rust 1.100.0 для `x86_64-pc-windows-gnu`. Добавьте в `PATH` каталоги с `rustc`, `cargo`, Python и папку `bin` из LLVM-MinGW. Для первой сборки Cargo нужны зависимости из файла блокировки или доступ к ним в локальном кеше.

Выполните команду в PowerShell из корня репозитория.

```powershell
./Build.ps1
```

Сценарий запускает тесты Rust и собирает менеджер, обработчик Lua, интерфейс WPF и модуль Direct3D в `build/Studio`. Параметр `-Release` включает оптимизацию кода на Rust. Параметрами `-PythonPath` и `-Cxx` можно выбрать конкретные версии Python и clang++ из LLVM-MinGW.

### Запуск локальной сборки

1. Установите [SVS Fix от Frenodin](https://github.com/Frenodin/neptunia-svs-fix/releases/tag/v1.0.1) и [Studio 0.1 Beta.1](https://github.com/Frenodin/planeptune-studio/releases/tag/v0.1-beta.1). Закройте игру и редактор.
2. Найдите папку установленной версии, в которой рядом лежат `Planeptune Studio.exe` и `SHA256SUMS.txt`. Подставьте этот путь вместо примера.
3. Соберите и запустите локальную копию.

```powershell
$runtime = 'D:\Apps\Planeptune Studio\v-85f9a70b1f5cf0b5'
./Build.ps1 -RuntimeFrom $runtime
& './build/Studio/Planeptune Studio.exe'
```

Локальная сборка получает из установленной версии среду Python, проигрыватель Unity, плагины и пакеты SDK. Сценарий сверяет контрольные суммы и помещает результат в `build/Studio`. Для [отдельной сборки игровых плагинов](../../runtime-sdk/README.md) нужен подготовленный клиент игры. Инструменты выпуска и часть интеграционных тестов зависят от дополнительных локальных ресурсов.

## Проверки

```powershell
python -B -m unittest test_copy_workspace test_audit_release
python -B -m unittest discover -s gui -p test_package_runtime.py
python -B lua/check_examples.py build/Studio
```

Эти проверки и стандартная сборка проходят без запуска игры. Для части других тестов нужны локальные установки игр, тестовые ресурсы или отдельный стенд.

## Где искать исходники

| Папка | Содержимое |
| --- | --- |
| [src](../../src) | Библиотека модов на Rust, профили, разрешение конфликтов и восстановление |
| [gui](../../gui) | Интерфейс WPF, локализация и окно 3D |
| [editor](../../editor) | Инструменты Python для работы с данными, чтения форматов, редактирования сцен и интеграции с игрой |
| [lua](../../lua) | Обработчик Lua на Rust, связь с игрой, примеры и справочник API |
| [runtime-sdk](../../runtime-sdk) | Ядро плагинов и адаптеры на C# |
| [render](../../render) | Графические плагины и исходники шейдеров |
| [installer](../../installer) | Установщик Windows и программа запуска |

## Как сообщить об ошибке

В [обращении на GitHub](https://github.com/Frenodin/planeptune-studio/issues) укажите версию Studio, сборку игры, шаги для повторения ошибки, ожидаемый и фактический результат. Уберите из журналов личные пути и данные учётных записей. Не прикладывайте игровые файлы, сохранения или ключи подписи.

## Лицензия

Собственный код Planeptune Studio распространяется по [лицензии MIT](../../LICENSE). Сторонние компоненты сохраняют свои лицензии. Права на названия и материалы игр принадлежат их владельцам. Репозиторий не содержит клиент игры, моды с дополнительными персонажами и пользовательские проекты.

Planeptune Studio — независимый фанатский проект Frenodin. Проект не связан с Idea Factory и Compile Heart и не получил их официального одобрения.

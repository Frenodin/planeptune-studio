# Hyperdimension Neptunia Unlimited · Switch

У Unlimited отдельно хранятся модель, мимика и анимации. На примере Ciel можно сопоставить три пакета одного персонажа и узнать, из какой версии пришла каждая форма.

## Проверить RomFS и слои обновлений

В [настройках](import-start.md) выберите корень RomFS игры `01005A901EE3E000`. Первичная проверка ищет в `Data/StreamingAssets/aa/Switch` файлы `chara_c0100__qual_low_assets_all.bundle`, `chara_c0190__qual_low_assets_all.bundle` и `database_dbcharaplayer__qual_high_assets_all.bundle`. При чтении также нужны пакеты `database_strdatabase__qual_high_assets_all.bundle` и `interface_icon_charabustshot__qual_high_assets_all.bundle`.

Версия берётся из `Data/StreamingAssets/MASTER_VERSION`. Если файла нет, Studio использует `1.00`. Поддерживаются версии `1.00`–`1.03`. Для `1.03` в папке `aa` должны присутствовать базовая `Switch` и все три непустых каталога `Switch101`, `Switch102` и `Switch103`. Для каждой записи выбирается последняя доступная версия. Колонка архива показывает, где найден именно этот пакет.

## Разобрать Ciel по пакетам

1. Выберите `#3`. Тело обычной формы в проверенной версии 1.03 взято из `Switch`, HDD — из `Switch101`. Для модели ориентируйтесь на `qual_low`.
2. Найдите `chara_c0300__qual_high_assets_all.bundle` и нажмите [Открыть мимику](import-data.md). В таблице 26 строк. Пакет с пометкой `high` не обязательно содержит ещё одну сетку тела.
3. Найдите `chara_c0300_anim_base__qual_high_assets_all.bundle`. В [панели движения](import-motion.md) проверьте `10021_DG_StnbyMotion_Start_C0300` и соответствующий клип `10021_DG_StnbyMotion_Start_C0390` у HDD. Для списка читается пакет `anim_base`. Наличие соседних `anim_event` и `anim_exedrive` не гарантирует выбор клипов из них.

| Форма | Имя пакета | Клипов в списке |
|---|---|---:|
| Обычная | `chara_c0300__qual_low_assets_all.bundle` | 163 |
| HDD | `chara_c0390__qual_low_assets_all.bundle` | 153 |

## Что можно перенести

Для Ciel доступны модели и движения. Перенос [роста](import-combat.md) предусмотрен у `#1` и `#11`–`#17`. Например, Юни `#15` соответствует прототипу SvS `#6`. Проверьте раздел пропущенных навыков, даже если прочитаны все 99 уровней.

Для [карты](import-maps.md) введите `map_1600_010__qual_low_scenes_all.bundle`. Ожидаются два участка `010` и `910`. Для [видеодемонстрации навыка](import-media.md) найдите `Skill_Description_03041.usm` в `MOVIE_000.CPK`. Видео можно просмотреть и сохранить отдельно от боевого действия.

## Герои и формы

В меню [Выбрать героя…](import-heroes.md) в проверенной копии игры доступно профилей — 12, форм — 24.

| Формы | ID в этой игре и имя |
|---|---|
| Обычная + HDD | `#1` Нептун, `#2` Rouge, `#3` Ciel, `#4` Anna, `#5` Lott, `#11` Ноар, `#12` Блан, `#13` Верт, `#14` Непгир, `#15` Юни, `#16` Ром, `#17` Рам |

# Совместимость по играм и платформам

В Studio 0.2 Beta доступны 22 источника. В `v0.1-beta.1` доступны 19 из них, кроме Super Neptunia RPG и VIIR. Игра для установки модов — **Neptunia Sisters VS Sisters на PC**. Издание для Switch подключается отдельно как источник. Нажмите на название игры, чтобы увидеть проверку папки, пример героя, карту и медиа именно для этой версии.

**Источник №22.** [Producing Perfection для PS Vita](import-pp.md) позволяет проверить издание и дополнения. Таблицы ниже относятся к 21 источнику из Beta.2. Перенос героев и карт из Producing Perfection пока недоступен.

## Что показывают числа

- **Файлы** и **Медиа** — объём двух разных списков в проверенных копиях игр. В них 872 543 и 449 211 строк соответственно. Списки пересекаются. Одна строка может представлять архив, контейнер или отдельную дорожку. DLC и версия меняют итог.
- **Герои / формы** — сколько исходных профилей и моделей форм доступно мастеру в проверенных данных. 272 профилям соответствуют 437 форм. Одинаковые герои из разных игр учитываются отдельно. У VII и VIIR по четыре формы NEXT.
- **В SvS** — какие модели одного контрольного проекта для каждого из первых 19 источников были экспортированы и ранее проверены в SvS на PC, сборка `11797782`. Для Unlimited проверяли Ноар, для остальных игр Нептун. В этих проверках подтверждено 37 моделей. Другие примеры на страницах игр служат для самостоятельной проверки в редакторе.

| Издание | Основной формат | Файлы | Медиа | Герои / формы | В SvS |
|---|---|---:|---:|---:|---|
| [PC · Re;Birth1](import-rebirth1.md) | PAC · ISM2 | 43937 | 33780 | 16 / 24 | Обычная + HDD |
| [PC · Re;Birth2](import-rebirth2.md) | PAC · ISM2 | 55674 | 32773 | 22 / 30 | Обычная + HDD |
| [PC · Re;Birth3](import-rebirth3.md) | PAC · ISM2 | 65891 | 45105 | 10 / 20 | Обычная + HDD |
| [PC · Megadimension VII](import-vii.md) | PAC · ISM2 | 50708 | 45378 | 16 / 29 | Обычная + HDD + NEXT |
| [PC · Megadimension VIIR](import-viir.md) | GxArchivedFile · MDLX | 192975 | 42635 | 16 / 33 | Проверено в редакторе |
| [PC · Super Neptunia RPG](import-super-rpg.md) | Unity · Spine | 28472 | 15456 | 8 / 12 | Проверено в редакторе |
| [PC · Sega Hard Girls](import-shg.md) | PAC · ISM2 | 35481 | 18575 | 10 / 14 | Обычная + HDD |
| [PC · Game Maker R:Evolution](import-game-maker.md) | Unity · PC | 20681 | 15370 | 12 / 24 | Обычная + HDD |
| [PC · Riders VS Dogoos](import-riders.md) | Unity · PC | 5558 | 2491 | 6 / 6 | Обычная |
| [PC · Action Unleashed](import-action-u.md) | CAT · TMD0 | 10830 | 12579 | 10 / 20 | Обычная + HDD |
| [PC · MegaTagmension](import-megatag.md) | CAT · TMD0 | 15286 | 20848 | 14 / 28 | Обычная + HDD |
| [PC · Ninja Wars](import-ninja-wars.md) | TMD2 | 25364 | 2699 | 10 / 10 | HDD |
| [PC · Hyperdevotion Noire](import-noire.md) | PCK · MDL | 38306 | 13074 | 24 / 28 | Обычная + HDD |
| [PC · Virtual Stars](import-virtual-stars.md) | DAT · MDL | 40425 | 13663 | 10 / 14 | Обычная + HDD |
| [PC · 4 Goddesses Online](import-4go.md) | PAK · UAsset | 40815 | 10249 | 8 / 12 | Обычная + HDD |
| [PS3 · Neptunia (2010)](import-ps3.md) | CPK · PSSG | 29315 | 15749 | 8 / 12 | Обычная + HDD |
| [PS3 · mk2](import-mk2.md) | CPK · ISM2 | 47294 | 18095 | 13 / 21 | Обычная + HDD |
| [PS3 · Victory](import-victory.md) | CPK · ISM2 | 54069 | 25715 | 10 / 20 | Обычная + HDD |
| [PS5 · ReVerse](import-reverse.md) | CPK · ISM2 | 63135 | 30486 | 25 / 35 | Обычная + HDD |
| [Switch · Sisters VS Sisters](import-switch.md) | Unity · RomFS | 2477 | 19198 | 12 / 21 | Обычная + HDD |
| [Switch · Unlimited](import-unlimited.md) | Unity · RomFS | 5850 | 15293 | 12 / 24 | Обычная + HDD |

## Какая команда доступна

| Задача | Поддержка |
|---|---|
| [Поиск и свойства](import-browser.md), [переходы по связям](import-links.md) | Все игры. Полнота связей зависит от разметки архива и таблиц |
| [Готовый герой](import-heroes.md) и [движения](import-motion.md) | В каждом издании есть список героев. Набор форм и доступность клипов проверяются отдельно |
| [Выбор экипировки](import-sets.md) | Re;Birth1–3, VII, VIIR, Sega Hard Girls, Game Maker и Riders. Примерочная может также предложить маркированные части из других списков |
| [Предметы по имени и номеру](import-items.md) | Отдельный каталог Re;Birth1–3 |
| [Отдельное изображение](import-models.md), [миниатюры галереи](import-gallery.md), подбор скелета CL3 | Вкладка изображения есть также у Super Neptunia RPG и VIIR. Подбор скелета CL3 используется в Re;Birth1–3, VII и Sega Hard Girls |
| [GBIN, GSTR, DAT и команды CL3](import-data.md) | Re;Birth1–3, VII, VIIR, Sega Hard Girls, mk2, Victory и ReVerse. В Unity, CAT и Unreal доступны свои таблицы и ссылки |
| [Ручная карта костей](import-bones.md) | Re;Birth1–3, VII, Sega Hard Girls, Action Unleashed, MegaTagmension, Ninja Wars, три издания PS3 и ReVerse |
| [Параметры и обучение](import-combat.md) | Для совместимых профилей Game Maker, SvS на Switch и Unlimited. Подключение эффектов из игры доступно для Game Maker |
| [Локация](import-maps.md) и [медиа](import-media.md) | Все источники. Быстрый просмотр участка доступен также в mk2, Victory и ReVerse |

## Как читать заявленную поддержку

В Super Neptunia RPG и VIIR проверены сборка всех 45 форм и повторное открытие 89 проектов карт в редакторе. Столбец «В SvS» отделяет эту проверку от прежних запусков игры. В статьях об играх указаны исходные пути и ожидаемые результаты для повторения проверки.

Открытие файла, подготовка проекта, экспорт пакета и работа в самой игре — разные этапы. Для нового сочетания форм и движений проверьте каждый нужный этап. Если нужного издания нет в списке, совпадения движка или расширения файла недостаточно для подключения. Начните с [подготовки источника](import-start.md) или [диагностики](import-issues.md).

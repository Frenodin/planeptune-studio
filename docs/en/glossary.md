# Editor glossary

A record can show an item ID, a model code and an asset address together. Use this guide to decide which value to copy and match commands between the English and Russian interfaces.

## Records and assets

| Term | Meaning in Studio |
|---|---|
| Record · Запись | A game table row identified by category and ID. Uni is hero `#6` in the [catalog](catalog.md). |
| Game ID · Игровой ID | A number within one table. Selling Polaris links weapon `#603106` to shop offer `#95606`. |
| Model ID · Код модели | A visual model identifier. One character can have several models for different forms. |
| Asset · Ресурс | A mesh, texture, sound or another object stored in a file. [Resources](assets.md) helps locate the source. |
| Bundle / AssetBundle | A Unity container. Replacing the whole container can affect several records. |
| PathID | An object identifier inside a serialized Unity file. Keep the filename and container for an exact reference. |
| Source game · Донор | The game supplying the material. The [source matrix](import-support.md) distinguishes platforms and editions. |
| Prototype · Прототип | The original record used as the basis for a copy. [Vega](hero-wizard.md) uses Uni as her prototype and has an ID of her own. |

## Models and worlds

| Term | Practical meaning |
|---|---|
| Form · Форма | A visual and behavioral variant. Base, HDD and NEXT depend on [models and transition rules](hero-transformation.md). |
| Material · Материал | Describes color, textures and shader properties on a surface. A mesh can have several [materials](hero-materials.md). |
| Rig and weights · Скелет и веса | Bones define the pose. Weights describe how each bone moves a vertex. Check [cuffs and shoulders](hero-rig.md) when fitting an outfit. |
| LOD | Level of detail. For models with multiple levels, check appearance both up close and at a distance. |
| Instance · Экземпляр | A single placement on a map. Two copies of a model can have different coordinates, size and conditions. |
| Locator · Локатор | A point with a game function, such as a group spawn. The locator number and enemy ID have different roles. |
| Collider · Коллайдер | A boundary used for contact, overlap or blocked movement. It can exist without a visible model. |
| Trigger · Триггер | A condition activated by interaction or crossing a [boundary](world-triggers.md). |
| NavMesh | A walkable surface mesh. A [path check](world-navigation.md) shows whether the start and goal are connected under the current constraints. |
| Section · Участок | A part of a location with its own ID and layers. One example is section `001` of map `913207`. |
| Encounter · Встреча | One group's composition, positions and rules. A slot identifies a participant within the selected lineup. |

## Projects and deployment

| Term | What it provides |
|---|---|
| Mod project · Проект мода | Editable source files and their [change history](project-history.md). |
| Project version · Версия проекта | A named state of source documents. [Restoring](project-versions.md) creates a separate copy. |
| Preflight · Предварительная проверка | Trial export and output analysis before the final [build](project-build.md). |
| Package · Пакет | A `.svsmod` file with a manifest and library payload. |
| Dependency · Зависимость | Another package required by the selected version. See the [dependency graph](dependency.md). |
| Profile · Профиль | In the library, a package selection, order and decisions. The Settings tab also covers separate [SVS Fix configurations](graphics.md). |
| Snapshot · Снимок | A saved [profile state](snapshots.md). |
| Conflict · Конфликт | Incompatible requirements for a file or field. In the [price example](conflicts.md) the decision affects only the buy price. |
| Stand · Стенд | A [separate client](stand.md) for testing with a copied save. |
| Deployment · Применение | Writing a reviewed plan to the selected client. Profile checkboxes prepare that plan. |
| Rollback · Откат | [Restoring files](deployment.md) using the journal for a specific deployment. |
| Delta · Дельта | An [update](updates.md) containing the differences between versions. The base version is required to reconstruct the result. |

## Code and events

**Lua** is a language for [custom scripts](script-start.md). An **event** describes what happened and a **handler** runs your code. An **API** defines available calls and data, while an **SDK** supplies tools and programming interfaces. An **adapter** connects a type of edit to the running game. A [catalog extension](script-filters.md) operates in Studio. Check separately which component the client needs for a [gameplay script](script-runtime.md).

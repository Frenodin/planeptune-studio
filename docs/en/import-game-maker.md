# Neptunia Game Maker R:Evolution · PC

Game Maker offers two-form profiles, equipment changes and compatible combat effects. Use Jarga to check models and one of the eight shared characters to import growth data.

## Connect the PC edition

Find **Neptunia Game Maker REvolution** in [settings](import-start.md). The root must include `MicrosoftGame.Config` with identity `IdeaFactoryInterntionalIn.NeptuniaGameMakerREvolut`. Check two files in `Neptunia Game Maker REvolution_Data`.

- The last line of `app.info` must read `Neptunia Game Maker REvolution`.
- The `StreamingAssets/aa/catalog.json` file needs its bundles in `StreamingAssets/aa/StandaloneWindows64`. Studio gets addresses and dependencies from the catalog. A copy of the JSON alone is insufficient.

The `DLC/*/main.json` files add information about add-ons. Separate CPK archives live in `StreamingAssets/Resource/CPK`.

## Change Jarga’s outfit

1. Select `#52`. The base form path contains `C1700` and HDD uses `C1710`. Search the file list for the path endings below.
2. In base form [equipment](import-sets.md), compare Wild Scar `#301701` with Sunset Denim `#301702`. The latter has its own address, `C1760/Prefab/C1760_001.prefab`.
3. Replace DTM Jagaa Claws `#205201` with Bit Hook `#205202`. Click **Model · 3D** and inspect both hands. Try `10041_DG_Walk_Start_C1700` for a motion test.
4. Both forms list some clips ending in `C1700`. Check the binding on the intended form. Open the wizard after selecting equipment to carry it into the project.

| Form | Browser path | Listed clips |
|---|---|---:|
| Base | `Assets/AppData/Resource/Quality/HIGH/Model/Chara/C1700/Prefab/C1700_001.prefab` | 148 |
| HDD | `Assets/AppData/Resource/Quality/HIGH/Model/Chara/C1710/Prefab/C1710_001.prefab` | 129 |

## Combat and maps

The [move set](import-combat.md) can use supported `EF_BT_CO_*` and `EF_BT_PL_*` effects. Growth import is unavailable for Jarga. Choose Uni `#6` to see her skills matched to SvS events.

For a [map](import-maps.md), find `/Map/1110/010/Division/FinalizeScene.unity` under `HIGH`. Two sections are available. Review object assignments and switch-to-door links. For [media](import-media.md), try searching for `MOVIE_000.CPK` or `EVENT_001.CPK`.

## Heroes and forms

Open [Select character…](import-heroes.md). The tested edition lists 12 profiles and 24 forms.

| Forms | ID and name in this game |
|---|---|
| Base + HDD | `#1` Neptune, `#2` Noire, `#3` Blanc, `#4` Vert, `#5` Nepgear, `#6` Uni, `#7` Rom, `#8` Ram, `#50` NeptuneA, `#51` Pipi, `#52` Jarga, `#53` Lidio |

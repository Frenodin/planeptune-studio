# Compatibility by game and platform

Version `v0.1-beta.1` has 19 import sources. The mod installation target is **Neptunia Sisters VS Sisters on PC**. The Switch edition connects separately as a source. Select a game below for its folder checks, character example, map and media.

## How to read the numbers

- **Files** and **Media** count two different lists in the tested copies. They contain 642,569 and 327,719 rows respectively. The lists overlap. A row can represent an archive, a container or an individual track. DLC and release differences affect the totals.
- **Heroes / forms** counts the source profiles and form models available to the wizard in the tested data. The 248 profiles correspond to 392 forms. The same character in different games counts separately. VII includes four NEXT forms.
- **In SvS** shows which models from one sample project per edition were exported and previously verified in SvS on PC, build `11797782`. The sample was Noire for Unlimited and Neptune for the other games. These checks cover 37 models. The other examples on the game pages are exercises to try in the editor.

| Edition | Main format | Files | Media | Heroes / forms | In SvS |
|---|---|---:|---:|---:|---|
| [PC · Re;Birth1](import-rebirth1.md) | PAC · ISM2 | 40486 | 19362 | 16 / 24 | Base + HDD |
| [PC · Re;Birth2](import-rebirth2.md) | PAC · ISM2 | 55674 | 24329 | 22 / 30 | Base + HDD |
| [PC · Re;Birth3](import-rebirth3.md) | PAC · ISM2 | 65891 | 33109 | 10 / 20 | Base + HDD |
| [PC · Megadimension VII](import-vii.md) | PAC · ISM2 | 46207 | 35032 | 16 / 29 | Base + HDD + NEXT |
| [PC · Sega Hard Girls](import-shg.md) | PAC · ISM2 | 34923 | 14100 | 10 / 14 | Base + HDD |
| [PC · Game Maker R:Evolution](import-game-maker.md) | Unity · PC | 20678 | 15370 | 12 / 24 | Base + HDD |
| [PC · Riders VS Dogoos](import-riders.md) | Unity · PC | 5556 | 2491 | 6 / 6 | Base |
| [PC · Action Unleashed](import-action-u.md) | CAT · TMD0 | 10830 | 12551 | 10 / 20 | Base + HDD |
| [PC · MegaTagmension](import-megatag.md) | CAT · TMD0 | 15286 | 20801 | 14 / 28 | Base + HDD |
| [PC · Ninja Wars](import-ninja-wars.md) | TMD2 | 25364 | 2699 | 10 / 10 | HDD |
| [PC · Hyperdevotion Noire](import-noire.md) | PCK · MDL | 38306 | 13045 | 24 / 28 | Base + HDD |
| [PC · Virtual Stars](import-virtual-stars.md) | DAT · MDL | 40425 | 13293 | 10 / 14 | Base + HDD |
| [PC · 4 Goddesses Online](import-4go.md) | PAK · UAsset | 40815 | 10249 | 8 / 12 | Base + HDD |
| [PS3 · Neptunia (2010)](import-ps3.md) | CPK · PSSG | 29315 | 13299 | 8 / 12 | Base + HDD |
| [PS3 · mk2](import-mk2.md) | CPK · ISM2 | 47294 | 16442 | 13 / 21 | Base + HDD |
| [PS3 · Victory](import-victory.md) | CPK · ISM2 | 54069 | 22036 | 10 / 20 | Base + HDD |
| [PS5 · ReVerse](import-reverse.md) | CPK · ISM2 | 63135 | 25575 | 25 / 35 | Base + HDD |
| [Switch · Sisters VS Sisters](import-switch.md) | Unity · RomFS | 2477 | 18752 | 12 / 21 | Base + HDD |
| [Switch · Unlimited](import-unlimited.md) | Unity · RomFS | 5838 | 15184 | 12 / 24 | Base + HDD |

## Which action is available

| Task | Coverage |
|---|---|
| [Search and properties](import-browser.md), [related files](import-links.md) | All games. The available links depend on archive metadata and tables |
| [Preset hero](import-heroes.md) and [motion](import-motion.md) | All 19 rosters. Check forms and available clips separately |
| [Equipment selectors](import-sets.md) | Re;Birth1–3, VII, Sega Hard Girls, Game Maker and Riders. The fitting room can also offer tagged parts from other lists |
| [Items by number and name](import-items.md) | Dedicated catalog for Re;Birth1–3 |
| [Standalone image](import-models.md), [gallery thumbnails](import-gallery.md), CL3 skeleton search | Re;Birth1–3, VII and Sega Hard Girls. Other games may include textures on model materials |
| [GBIN, GSTR, DAT and CL3 commands](import-data.md) | The previous five games, mk2, Victory and ReVerse. Some formats have separate node and expression viewers |
| [Manual bone mapping](import-bones.md) | Re;Birth1–3, VII, Sega Hard Girls, Action Unleashed, MegaTagmension, Ninja Wars, the three PS3 editions and ReVerse |
| [Stats and skill learning](import-combat.md) | Compatible profiles in Game Maker, SvS on Switch and Unlimited. Importing source effects is available for Game Maker |
| [Maps](import-maps.md) and [media](import-media.md) | All 19 games. Quick section previews and separate GLB files are available for the first five |

## What support means

The index contains more entries than the 3D viewer can open. A sample of 3,714 entries yielded 3,107 complete and 607 partial preview results. A partial result can mean a mesh with missing textures or a command structure that can be read without playing a scene.

Opening a file, preparing a project, exporting a package and using it in the game are separate stages. For a new combination of forms and moves, check each stage you need. A matching engine or file extension alone cannot connect an edition outside the list. Start with [source setup](import-start.md) or [troubleshooting](import-issues.md).

# Compatibility by game and platform

Studio 0.2 Beta lists 22 sources. Version `v0.1-beta.1` covers the 19 sources that predate Super Neptunia RPG and VIIR support. The mod installation target is **Neptunia Sisters VS Sisters on PC**. The Switch edition connects separately as a source. Select a game below for its folder checks, character example, map and media.

**Source 22.** [Producing Perfection for PS Vita](import-pp.md) supports edition and add-on checks. The tables below cover the 21 sources from Beta.2. Hero and map transfer from Producing Perfection remains unavailable.

## How to read the numbers

- **Files** and **Media** count two different lists in the tested copies. They contain 872,543 and 449,211 rows respectively. The lists overlap. A row can represent an archive, a container or an individual track. DLC and release differences affect the totals.
- **Heroes / forms** counts the source profiles and form models available to the wizard in the tested data. The 272 profiles correspond to 437 forms. The same character in different games counts separately. VII and VIIR each include four NEXT forms.
- **In SvS** shows which models from one sample project per original source (19 in total) were exported and previously verified in SvS on PC, build `11797782`. The sample was Noire for Unlimited and Neptune for the other games. These checks cover 37 models. The other examples on the game pages are exercises to try in the editor.

| Edition | Main format | Files | Media | Heroes / forms | In SvS |
|---|---|---:|---:|---:|---|
| [PC · Re;Birth1](import-rebirth1.md) | PAC · ISM2 | 43937 | 33780 | 16 / 24 | Base + HDD |
| [PC · Re;Birth2](import-rebirth2.md) | PAC · ISM2 | 55674 | 32773 | 22 / 30 | Base + HDD |
| [PC · Re;Birth3](import-rebirth3.md) | PAC · ISM2 | 65891 | 45105 | 10 / 20 | Base + HDD |
| [PC · Megadimension VII](import-vii.md) | PAC · ISM2 | 50708 | 45378 | 16 / 29 | Base + HDD + NEXT |
| [PC · Megadimension VIIR](import-viir.md) | GxArchivedFile · MDLX | 192975 | 42635 | 16 / 33 | Checked in Studio |
| [PC · Super Neptunia RPG](import-super-rpg.md) | Unity · Spine | 28472 | 15456 | 8 / 12 | Checked in Studio |
| [PC · Sega Hard Girls](import-shg.md) | PAC · ISM2 | 35481 | 18575 | 10 / 14 | Base + HDD |
| [PC · Game Maker R:Evolution](import-game-maker.md) | Unity · PC | 20681 | 15370 | 12 / 24 | Base + HDD |
| [PC · Riders VS Dogoos](import-riders.md) | Unity · PC | 5558 | 2491 | 6 / 6 | Base |
| [PC · Action Unleashed](import-action-u.md) | CAT · TMD0 | 10830 | 12579 | 10 / 20 | Base + HDD |
| [PC · MegaTagmension](import-megatag.md) | CAT · TMD0 | 15286 | 20848 | 14 / 28 | Base + HDD |
| [PC · Ninja Wars](import-ninja-wars.md) | TMD2 | 25364 | 2699 | 10 / 10 | HDD |
| [PC · Hyperdevotion Noire](import-noire.md) | PCK · MDL | 38306 | 13074 | 24 / 28 | Base + HDD |
| [PC · Virtual Stars](import-virtual-stars.md) | DAT · MDL | 40425 | 13663 | 10 / 14 | Base + HDD |
| [PC · 4 Goddesses Online](import-4go.md) | PAK · UAsset | 40815 | 10249 | 8 / 12 | Base + HDD |
| [PS3 · Neptunia (2010)](import-ps3.md) | CPK · PSSG | 29315 | 15749 | 8 / 12 | Base + HDD |
| [PS3 · mk2](import-mk2.md) | CPK · ISM2 | 47294 | 18095 | 13 / 21 | Base + HDD |
| [PS3 · Victory](import-victory.md) | CPK · ISM2 | 54069 | 25715 | 10 / 20 | Base + HDD |
| [PS5 · ReVerse](import-reverse.md) | CPK · ISM2 | 63135 | 30486 | 25 / 35 | Base + HDD |
| [Switch · Sisters VS Sisters](import-switch.md) | Unity · RomFS | 2477 | 19198 | 12 / 21 | Base + HDD |
| [Switch · Unlimited](import-unlimited.md) | Unity · RomFS | 5850 | 15293 | 12 / 24 | Base + HDD |

## Which action is available

| Task | Coverage |
|---|---|
| [Search and properties](import-browser.md), [related files](import-links.md) | All games. The available links depend on archive metadata and tables |
| [Preset hero](import-heroes.md) and [motion](import-motion.md) | All 21 rosters. Check forms and available clips separately |
| [Equipment selectors](import-sets.md) | Re;Birth1–3, VII, VIIR, Sega Hard Girls, Game Maker and Riders. The fitting room can also offer tagged parts from other lists |
| [Items by number and name](import-items.md) | Dedicated catalog for Re;Birth1–3 |
| [Standalone image](import-models.md), [gallery thumbnails](import-gallery.md), CL3 skeleton search | Super Neptunia RPG and VIIR also open individual images. CL3 skeleton search applies to Re;Birth1–3, VII and Sega Hard Girls |
| [GBIN, GSTR, DAT and CL3 commands](import-data.md) | Re;Birth1–3, VII, VIIR, Sega Hard Girls, mk2, Victory and ReVerse. Unity, CAT and Unreal have their own data and link views |
| [Manual bone mapping](import-bones.md) | Re;Birth1–3, VII, Sega Hard Girls, Action Unleashed, MegaTagmension, Ninja Wars, the three PS3 editions and ReVerse |
| [Stats and skill learning](import-combat.md) | Compatible profiles in Game Maker, SvS on Switch and Unlimited. Importing source effects is available for Game Maker |
| [Maps](import-maps.md) and [media](import-media.md) | All 21 games. Quick section previews also work in mk2, Victory and ReVerse |

## What support means

For Super Neptunia RPG and VIIR, editor checks covered all 45 form builds and reopening 89 map projects. The In SvS column distinguishes those checks from earlier in-game tests. Each game page includes source paths and expected results to reproduce in Studio.

Opening a file, preparing a project, exporting a package and using it in the game are separate stages. For a new combination of forms and moves, check each stage you need. A matching engine or file extension alone cannot connect an edition outside the list. Start with [source setup](import-start.md) or [troubleshooting](import-issues.md).

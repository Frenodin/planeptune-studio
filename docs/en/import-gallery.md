# Galleries and thumbnails

A gallery entry can involve three different resources. Look for its caption in a table, its thumbnail in a texture and its movie or song in a media entry. The importer exposes them separately. There is no single action to transfer the entire gallery or its unlock progress to SvS.

## Compare one path in two games

1. In [cross-game search](import-browser.md), enter `gallery/thum/014.tid`. Go to the Re;Birth2 result. Its ID in the tested copy is `351710/data/GAME00001.pac#344`.
2. Click **Image** and check the dimensions. In Re;Birth2 this is a single-level 256 × 128 DXT1 thumbnail. Switch the [A channel and background](import-models.md) to examine the mask.
3. Open the same path in Re;Birth3. The copy at `353270/data/GAME00002.pac#761` is a single-level 512 × 256 DXT1 image. Select **1:1** to see the size difference.
4. Look for the full illustration separately. A thumbnail's dimensions, number and matching filename across games do not establish which scene it belongs to.

## Read names and descriptions

In Re;Birth3, enter `353270/data/SYSTEM00000.pac#46`. Confirm the path `database/stgallery.gbin` and click **View data**. The tested game has 101 entries. Row `5` contains `Just Chillin'`, with `101` at offset `+008`. The first number selects the row and the second is a value inside it. Compare this with Re;Birth2, whose table at `#42` has 74 entries.

In VII, search for `database_en/dbgallery.gbin`. The English table has 198 rows. Entry `5` is `DIMENSION ZERO`, with a separate credit field at `+016`. For an image example, open `gallery/thum/01104.tid` in the image viewer. It is a 432 × 256 ARGB texture. These examples illustrate different data types. The thumbnail has no confirmed link to that song.

If a path repeats, check the language and archive. Sega Hard Girls has `SYSTEM00000.pac`, `SYSTEM_CN00000.pac` and `SYSTEM_JP00000.pac`. In Re;Birth3, DLC tables can contain additional entries. See the [table viewer](import-data.md) for field interpretation.

## Find entries in other editions

| Source | Search fragment |
|---|---|
| Game Maker and Unlimited | `database_dbgallery` |
| Riders | `DbGallery.asset` |
| MegaTagmension | `ui/gallery_ui.cat/data#0` |
| Ninja Wars | `binary/Gallery/cg.bin` |
| Hyperdevotion Noire | `Extra/album.pck/album.ssa` |
| 4 Goddesses Online | `Town/Gallery/UI_GalleryCG00_00_TEX.uasset` |
| Neptunia on PS3 | `gallery/thum00.PSSG` |
| mk2, Victory, ReVerse | `GALLERY/thum/001.tid` |

These searches return index entries. Available buttons depend on the edition and format. Console TID files, for example, lack a separate **Image** action. For a song or movie, open the [media browser](import-media.md) and check the title against the preview.

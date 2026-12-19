# A custom catalog filter in JSON

An API 1 extension selects records by category, ID list, maximum level and the minimum value of one stat. All you need is a text file. You can open a match in the standard record view.

## Find two enemies to compare

You can [download early-hp.svsext.json](../wiki/examples/early-hp.svsext.json), place it in the folder from step 1 and continue at step 3.

1. Open **Game editor → Catalog extensions** after the catalog loads. Copy the path at the top. The usual location is `%LOCALAPPDATA%\SvsModManager\Extensions`. With custom settings use the path shown in the window.
2. Create a plain UTF-8 file named `early-hp.svsext.json` there. Make sure your text editor did not append `.txt`. Paste the JSON and save.

```json
{
  "api": 1,
  "ru": "До 9 уровня от 1650 HP",
  "en": "Level 9 or below with at least 1650 HP",
  "kind": "enemy",
  "ids": [120, 121, 122, 130],
  "levelMax": 9,
  "stat": "hp",
  "minimum": 1650
}
```

3. Close and reopen **Catalog extensions**. On **Catalog filters** select **Level 9 or below with at least 1650 HP**.
4. The base records in build `11797782` give two matches. Select **Rabii** and click **Open record**. Studio clears the ordinary filter and search, selects record `#130` and opens it.

| ID | Enemy | Level | HP | Included |
|---|---|---:|---:|---|
| 120 | Baby Bug | 1 | 480 | No, HP too low |
| 121 | Chiki Bug | 9 | 1,920 | Yes |
| 122 | Blank Face Bug | 20 | 2,400 | No, above level 9 |
| 130 | Rabii | 9 | 1,680 | Yes |

To keep only Chiki Bug, set `minimum` to `1700` and reopen the window. Remove the `ids` line to search the full enemy catalog. Leave the database values alone, the filter only reads them.

## Filter fields

| Key | Rule |
|---|---|
| `api` | Required integer `1`. [Programs](script-extensions.md) use API 2 |
| `ru`, `en` | Both labels are required with up to 100 UTF-16 units each |
| `kind` | One exact category code, for example `hero`, `enemy`, `item`, `weapon`, `gear`, `skill`, `exe` or `quest` |
| `ids` | Up to 1,024 integer IDs. Matching any entry suffices. An empty array matches nothing |
| `levelMax` | Inclusive upper bound on level |
| `stat`, `minimum` | Supply both or omit both. The key must exist in `stats` and meet the inclusive minimum |

Different conditions apply together. Omitting `kind` can match the same number in multiple categories. The filter examines loaded records. Use built-in search for names. For multiple stats or a calculated result on one selected record use a [C# command](script-extension-api.md).

Character records expose `hp`, `ap_base`, `ap_max`, `str`, `vit`, `int`, `men`, `agi`, `tec`, `spd` and `luk`. Luck uses `luk` in the catalog and `luc` in the [in-game Lua snapshot](script-snapshots.md).

## Missing or empty filter

Studio scans up to 100 `*.svsext.json` files directly in this folder, ordered by name, including program extensions. Each file may be up to 65,536 bytes. Files marked ReparsePoint are skipped. Check double quotes, commas, both labels and the `stat` and `minimum` pair.

The **Invalid files** count also includes incorrect program extensions. Hover over the status for a list of problem files. With no errors and no matches, remove conditions one at a time and check spelling, case and category. To remove the filter, move your JSON out of the folder and reopen the window. See the exact comparisons in [CatalogExtensions.cs](https://github.com/Frenodin/planeptune-studio/blob/v0.1-beta.1/gui/CatalogExtensions.cs).

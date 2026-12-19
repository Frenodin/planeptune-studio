# Search across games

**Search games** in the editor collects results from SvS and configured sources in one window. Use it to identify the archive behind a model or check whether another title uses the same resource name.

## Choose a search scope

1. Set source game folders in [Settings](settings.md). Open the title in [Import](import-start.md) once to rule out a path issue.
2. Enter `#200602` in the catalog and open **Search games**. The window inherits your current query. Select **SvS · PC** for this check and click **Search**.
3. Select Smart Rifle. The source record and `weapon/200602` appear at the bottom. Choose **Copy ID** or **Open** to return to the record.
4. Select **Re;Birth2** and search for `model/chara/051/002.ism2`. This needs a configured source. Opening the result takes you to the [import browser](import-browser.md) with the title and full entry ID selected.
5. Switch to **All games** and enter `051/002.ism2`. Compare the archives returned. Matching filenames do not guarantee identical content.

## What Studio matches

| Scope | Number or #ID | Text |
| --- | --- | --- |
| SvS | Catalog record number | Names and aliases, category, type, internal paths, bundle names and PathID |
| Other games | Source entry index | Name, composite ID, archive, hero and role |

Use forward slashes in paths. A query consisting entirely of a small number selects ID mode. To match digits within a filename, include a folder or extension, for example `/002.ism2`.

## Read the results

The window shows up to **200** hits per game. The displayed count can be smaller than the total number of matches. Refine the query if the desired record is beyond the first batch. **Stop** interrupts the current scan.

The reused index count tells you how many sources could use a prepared index. If the archives have changed, select **Rebuild index** and search again. This option resets after the search. Results from other games remain available even if some sources report “Path not set”.

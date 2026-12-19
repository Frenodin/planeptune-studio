# Bulk editing with CSV and TSV

Change prices and stock limits for two consumables in one import. The first row affects Healing Pod #100002 and the second affects Healing Drink #100003. Compare the fields first, then write both changes to the project.

## Export the current selection

1. Open [Record editor](project-records.md) → **Items** → **Consumables**. Finish editing the current row. Clear **Modified** and narrow the list by searching for `10000`.
2. Click **CSV / TSV…**. **Rows to export** counts all matching rows in the list. Selecting one record in the detail pane does not restrict the export to that record.
3. Choose comma-separated CSV, semicolon-separated CSV or tab-separated TSV. Click **Export selection** and choose a new file name. Studio writes UTF-8 with a BOM. Tab-separated files need the `.tsv` extension, other files use `.csv`. Existing files are kept intact.
4. Keep the original export for reference. In a copy, retain only the rows you need, the `kind` and `id` columns and the fields to change. Open ID columns as text to prevent spreadsheet software from converting them to dates or scientific notation.

## Prepare four edits

[Download stock.csv](../wiki/examples/stock.csv) to compare it against your export.

For comma-separated CSV, these three lines are a complete example.

```csv
kind,id,stock,buy
item,100002,55,480
item,100003,45,950
```

| Record | Stock limit, `stock` | Buy price, `buy` |
| --- | --- | --- |
| #100002 | 50 → 55 | 500 → 480 |
| #100003 | 50 → 45 | 1000 → 950 |

The sell price stays unchanged. To skip a field, remove the column. An empty cell for an existing field supplies an empty value and may clear text or fail numeric validation. Use separate files if the rows need different sets of columns.

## Compare and apply

1. While still in **Items**, click **Open…** and choose the edited copy. Studio detects the delimiter from the header.
2. Click **Compare**. Starting from the original values, the summary should show 2 rows, 2 changed records and 4 edits. Select each difference. Compare **In project** and **After import** beneath the list.
3. Click **Apply changes**. Studio rechecks the table, project and references, then saves the edits together. The first changed record opens. Find the second and verify its fields.
4. In a named project, undo both rows with one [History](project-history.md) step. In the shared directory you can import a matching table with the original values to reverse the edits.

The list filter limits export. On import, review **every** ID in the file. It can contain other existing rows from the selected table. Create new rows first with **Create copy**. The built-in story template #41010 is excluded from table exchange.

## Format and errors

- Use one `kind` and existing IDs without `#` or leading zeroes. Each ID must be unique. The `_title` label is optional. If included, it must match the current title. Rename through `name`.
- Keep field names case-sensitive, unique and free of surrounding spaces. Each row must have the same number of cells as the header. Preserve CSV quoting around text that contains a delimiter or line break.
- Export prefixes formula-like text with an apostrophe. Leave those prefixes intact. Studio recognises its own escaping when reading the file.
- Limits are 16 MiB per file, 4,000,000 data cells and 262,146 characters per field. If the preview is too large, split the file and compare each part again.
- **No differences** means the fields already match. If the file or project changed after comparison, repeat the preview. If a row fails validation, correct it in the copy before applying the table.

# Import preview, dependency choices and the queue

The manager accepts paths to new archives and hashes of packages already in the library. Start with `library preview` for paths or `library add --explain` for a cached hash. Both show a possible profile before committing it. Prepare the [PowerShell variables](commands.md).

## Preview known archives again

```powershell
$raw = & $mgr library preview --library $lib --profile $profileName $core $lua $welcome
if ($LASTEXITCODE -eq 0) {
    $preview = $raw | ConvertFrom-Json
    $preview | Select-Object active_count,new_objects,added_bytes,unresolved
    $preview.space.drives
}
```

Previewing the same three archives in Lastation returned `active_count = 3`, `new_objects = 0`, `added_bytes = 0` and `unresolved = 0`. Under `space.drives`, `reused` counts bytes that can be reused. `required` and `missing` show the space needed on each drive. If `space.ok = false`, free up space first.

Check the `packages` list, especially active versions, signatures and `code_paths`. For unresolved overlaps inspect `fields` and `file_conflicts`. Check `carried_fields` for decisions that carried over. To commit the reviewed set, use `library import --library LIB --profile NAME --expect PREVIEW FILE.svsmod...`. Here `PREVIEW` is the `token` from a normal preview of the same files. A basic archive import accepts requests without `--expect`, which skips the comparison against the reviewed result.

## Investigate incompatibilities

```powershell
& $mgr library preview --library $lib --profile $profileName --explain $core $lua $welcome
& $mgr library queue --library $lib --profile $profileName list
```

1. In the `--explain` response, inspect `requested`, `before`, `issues`, `errors` and `plans`. In Lastation the first plan kept the same three packages in order. The `changes` list was empty and `dropped` was zero.
2. For each alternative inspect `order`, `changes`, `dropped` and `unresolved`. Search is limited to 4096 states and 12 plans. A `limited = true` result may be incomplete.
3. Substitute the chosen plan’s `token` for `SOLUTION` in `library preview --library LIB --profile NAME --solution SOLUTION FILE.svsmod...`. The response includes a new `PREVIEW` confirmation for this set.
4. Commit with `library import --library LIB --profile NAME --solution SOLUTION --expect PREVIEW FILE.svsmod...`. If the library or files change, repeat the review from the beginning.

For one archive in the library, use `library add --library LIB --profile NAME --explain SHA`. To enable the chosen solution use `library add --library LIB --profile NAME --solution SOLUTION SHA`. This command does not accept `--expect`. A plain `add SHA` with the library arguments changes the profile immediately. Use `--solution` and `--explain` in separate calls.

## Process the queue

The queue belongs to one library and profile. Append an action to `library queue --library LIB --profile NAME`.

| Action | What happens |
| --- | --- |
| `list` | Returns `jobs` and the next ready row key `next`. An empty queue gives `[]` and `null`. An already active copy may be marked `duplicate`. |
| `add FILE.svsmod...` | Enqueues source paths as `pending`. The queue holds up to 2048 rows. |
| `check KEY` | Checks a pending row. Look for its ID, version, hash, dependencies and `ready` state or a reason in `detail`. |
| `pause KEY`, `retry KEY` | Pause an unfinished row or return it to `pending`. If the archive changed, add it again. |
| `fail KEY MESSAGE` | Internal failure marker. Pass the message as a single argument. |
| `remove KEY`, `clear` | The first removes a specific row. The second clears only `done` and `duplicate` rows. |

For a ready row add `--job KEY` to `preview` and `import`. Pass the same path to a single `.svsmod`. Writing requires `--expect PREVIEW`. The next row takes ready dependencies into account. `next` does not install anything on its own. `--cancel-stdin` is intended for a controlling process that keeps the input stream open. Receiving one byte or closing the stream requests cancellation.

## Special formats

- Pass `profile.svschoices.json` alongside the corresponding archives. A mismatched package set or a stale choice fails validation.
- A [`profile.svscollection.json` collection](cli-exchange.md) requires a new profile name. Pass only the collection file.
- Choose a [`.svsdelta` update](cli-updates.md) on its own as well. Both an update and a collection require a preview and `--expect`. Alternative search with `--explain` works on ordinary archives.

After importing, check [order and integrity](cli-library.md), then review [trust and conflicts](cli-settings.md).

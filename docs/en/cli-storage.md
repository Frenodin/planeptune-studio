# Library cleanup and relocation

Maintenance operates on the whole library. Lastation shares a library with a second profile in this example, so a single `active` flag cannot tell you whether an archive is unused. Run an [audit](cli-library.md) and check the [stand journal](cli-stand.md) first.

## Estimate what can be freed

The preview syntax is `library cleanup-preview --library LIB --stand EDITOR_CLIENT SCOPE...`. Include at least one scope from the table. This call rejects `--profile`. The manager takes locks, checks that the directories are separate and requires an `idle` or `rolled_back` stand.

| Scope | What counts |
| --- | --- |
| `cache` | Verified `.svsgeom` files in the `GeometryCache` folder alongside the test client. |
| `history` | Eligible older transactions owned by this library and shared backup objects no longer needed by retained history. The current transaction is protected. |
| `unused` | Unused releases and data no longer referenced by retained archives. Checks enabled and disabled mods, snapshots, save archives, the selection in the journal and matching dependency versions. |
| `orphans` | Data under `objects` with no index reference where the file hash matches its name. Arbitrary files and unknown archive envelopes are excluded. |

For example, to estimate the geometry cache alone, request `library cleanup-preview --library LIB --stand EDITOR_CLIENT cache`. Inspect `cache_count`, `cache_bytes` and `removed`. The last field is `false` for a preview. For other scopes also review `releases`, `transactions`, `backup_count`, `library_count`, `library_bytes`, `history_bytes` and `total_bytes`.

## Confirm the exact set you reviewed

Deletion may be irreversible. Export releases you need and keep an independent backup first. The commit syntax is `library cleanup --library LIB --stand EDITOR_CLIENT --expect PREVIEW SCOPE...`. Pass the previous preview’s `token` and the same scopes. If data changed or a previous attempt was interrupted, obtain a new estimate. Run `audit` again and check the journal afterwards.

If an old release is missing from `unused`, check [snapshots](cli-exchange.md) and [save backups](cli-saves.md). A matching dependency of a disabled package may also remain protected.

## Transfer data to a new folder

The command `library relocate --library LIB --target NEW_DIR [--stand EDITOR_CLIENT]` creates a verified copy. The source folder remains in place. Running this command on its own leaves the library path in Studio settings unchanged. If your editor uses a shared client, supply `--stand` to check its state and history.

1. Choose a new name in an existing parent directory. Keep source and destination paths separate without nesting either inside the other. Keep both separate from the test client and history.
2. Roll back any active stand deployment and release the library. The source folder should contain `library.lock` and `library.json`.
3. The manager creates a staging directory called `.svs-transfer-…`, verifies the contents and then publishes the copy under the requested name. After an interruption you can repeat the call with unchanged paths and source data. If you see `Copy differs`, choose a new path and investigate the difference.
4. Check `verified`, `files`, `profiles`, `snapshots`, `sha256` and byte counts under `bytes`, `reused` and `copied`. `stand_checked`, `history_files` and `history_sha256` describe the history check. History itself remains alongside the client.
5. Run `library audit --library NEW_DIR` and compare profiles and snapshots. Confirm which folder Studio is using before editing further. Account for changes made since the transfer before returning to the original copy.

`--cancel-stdin` and the additional `--hold` mode are intended for the editor. A byte or end of input requests cancellation. In hold mode both libraries stay locked after the `@` report line until a signal arrives. Manual calls usually need neither flag.

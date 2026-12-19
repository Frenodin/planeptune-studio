# Reading game archive directories

The executable includes several specialized readers for source games. The editor uses them to inspect assets. For `.svsmod` package checks start with [manager help and setup](commands.md). Use local files available to you and check the output format of each command.

## DW_PACK for PC Re;Birth

To see the first five entries without unpacking them, run this query in PowerShell. Enter the full path to a `.pac` part.

```powershell
$pac = Read-Host 'ARCHIVE.pac'
$raw = & $mgr dw-pack list $pac
if ($LASTEXITCODE -eq 0) {
    $directory = $raw | ConvertFrom-Json
    $directory.entries | Select-Object -First 5 index,name,stored,declared,offset
}
```

| Command | Output |
| --- | --- |
| `dw-pack list ARCHIVE.pac` | JSON with the `part` number, sizes, a hash of the header and table, counters and the `entries` array. A simple listing shows `verified` as zero. |
| `dw-pack index ARCHIVE.pac` | One text line per entry. Tab-separated index, virtual path, stored size, declared size and offset. |
| `dw-pack entry ARCHIVE.pac INDEX` | JSON for a single verified entry, including `storedSha256` for the stored bytes. The index is zero-based. |
| `dw-pack verify ARCHIVE.pac` | Checks block structure and hashes all stored entries. Inspect `verified` and `entries`. The decoded contents are checked during reading. |
| `dw-pack read ARCHIVE.pac INDEX` | A binary stream of the decoded entry up to 256 MiB. |
| `dw-pack cpk INDEX.cpk` | DW_PACK directory in tab-separated lines with part number, index and virtual path. |

In a test archive with one synthetic `relay/test.bin` entry, `index` returned index 0, sizes of 30 and 9 bytes, and offset 308. After `verify` the counter was 1 and `read` returned exactly 9 bytes. The `stored` and `declared` sizes may differ. For the same entry in a test index, `dw-pack cpk` returned part 6, index 0 and path `relay/test.bin`.

`read` and `cpk` require redirected standard output. Printing directly to a terminal may produce `binary DW_PACK output requires a pipe`. For binary data use a calling process that receives bytes without re-encoding. Avoid `ConvertFrom-Json` and text pipelines for these bytes.

## GDAT and PAK

Both commands return lines without a header and use tabs between columns. Archive paths are virtual. These commands create no file tree on disk.

| Command | Purpose and format |
| --- | --- |
| `gdat ARCHIVE.dat` | Directory for Virtual Stars on PC. Each line contains the offset, stored length, estimated type and decoded size. The reader inspects headers, including `BILZ`. |
| `pak4 ARCHIVE.pak` | UE4 PAK version 3 index for Cyberdimension Neptunia. Fields are index, path, entry offset, size and the hash recorded in the table. |

`gdat` supports 1 to 65,536 entries up to 64 MiB each. For `BILZ` it also checks a declared size of up to 128 MiB. In a synthetic two-entry test the first entry appeared as `xml` with a length of 15 bytes and the second as `raw` with a length of 9 bytes. The error `GDAT signature` indicates an unexpected file header.

For `pak4` the index limit is 64 MiB and 250,000 entries. The reader supports uncompressed entries of the expected format. If you see `PAK version or length` or `Unsupported PAK entry`, verify the game and edition. Renaming a file does not change its format.

## CPK by row number

`ps3-cpk ARCHIVE` supports the editor’s CPK variants with the table before or after the contents. Output has six columns — zero-based row number, ID, offset, stored size, extracted size and path.

A synthetic single entry produced row `0`, ID `46`, offset `4096` and sizes `9` and `9`. Supply `0` in `ps3-cpk ARCHIVE ROW`. The command with a row number writes binary content to standard output. Both sizes of the selected entry are limited to 64 MiB. This mode does not accept an empty entry.

The similarly named `dw-pack cpk` branch reads an index of a different format. Identify the archive family first. If some rows have already been printed when the process fails, treat the whole result as incomplete.

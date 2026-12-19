# Editor service commands

Some Studio actions run `svs-mod-manager.exe` as a helper process. These calls use strict data formats, and some names are absent from `--help` in version `0.10.0`. Use this page when reading logs or testing integrations. For everyday tasks start with the [library commands](commands.md).

## Project ID registry

`library ids --library LIB` reads a UTF-8 JSON request from standard input with a 4 MiB limit. There is no `--profile` argument. The registry belongs to the selected library profile. The JSON `profile` field checks whether that selection changed.

Here is a read request for the Lastation test copy. The input for `list` uses a sample owner ID and illustrative occupied numbers.

```json
{
  "action": "list",
  "profile": "Lastation",
  "owner": {
    "id": "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa",
    "title": "Northern Patrol"
  },
  "kind": "item",
  "occupied": [600001],
  "used": [600002, 603106]
}
```

We received `range = [600001, 699999]`, empty `entries` and `next = 600003`. Removing occupied numbers and keeping only `603106` in use returned `600001`. Supplying `default` instead of the selected `Lastation` produced `Profile changed`. The `next` suggestion relies on the supplied lists and cannot guarantee availability in the game tables.

- `owner.id` has 32 lowercase hexadecimal characters. `owner.title` is the project name. Use your own project data. `occupied` lists game IDs and `used` lists IDs already used by the project.
- `kind` accepts `item`, `shop`, `story`, `effect` or `skill`. See the [project registry](project-ids.md) for ranges and the interface.
- `list` reads reservations. `reserve` claims `number` or a suggested number. `release` requires a specific unused number owned by the project. `sync` validates and claims the supplied `used` numbers. The last three actions write data. Keep them separate from a preview.
- A batch can contain 1–5 `sync` requests for different types under one owner. The manager validates the full batch before committing. Empty arrays, repeated types and mixed owners are rejected.

## Resource index search

`resource-search FILE STAMP id QUERY` matches the exact index number string in a prepared index. `resource-search FILE STAMP text QUERY` looks for a case-insensitive substring in the name, string ID, archive name, hero or role. `FILE` is the editor’s binary index and `STAMP` is its expected source and version stamp.

In a synthetic single-row index with number `46`, hero `Vega` and ID `local.relay`, the queries `id 46` and `text Vega` each returned one match. `id local.relay` returned zero. In JSON, `scanned` counts scanned rows and `total` counts all matches. `hits` contains up to 200 triples of name, archive and ID.

Supported classified indexes have a 512 MiB limit and up to 2,000,000 entries. If you see `Stale or corrupt index`, check the source and refresh the index in Studio. A game archive path cannot substitute for the index.

## Scene object directory

`scene-index` reads one serialized Unity scene file up to 256 MiB from standard input. In the editor, [map_detail.py](https://github.com/Frenodin/planeptune-studio/blob/v0.1-beta.1/editor/map_detail.py) checks the source and file hash. The reader supports format 22, Unity `2021.2.5f1`, platform 19 with a type tree.

Binary output begins with `SVSI0001`. Each supported object then has six little-endian unsigned 32-bit numbers. They represent the class, Path ID, object offset and size, and GameObject name offset and length. For other types the last two values are zero. Rows are sorted by Path ID. Supported classes include Transform, MeshRenderer, MeshFilter, MeshCollider, MonoBehaviour, SkinnedMeshRenderer and LODGroup.

A test file with one `Relay` GameObject and Path ID `46` produced 32 bytes including the eight-byte header. This tests the protocol. The editor also compares GameObject and Transform counts.

## Walkable geometry

[world_nav.py](https://github.com/Frenodin/planeptune-studio/blob/v0.1-beta.1/editor/world_nav.py) supplies a headerless triangle array through standard input. Each triangle has three XYZ vertices, nine little-endian `float32` values in total, occupying 36 bytes. Coordinates must be finite and below one million in absolute value. The text below illustrates the geometry.

```text
A  (0, 0, 0)    (0, 0, 3)    (2, 0, 0)
B  (2, 0.3, 0)  (0, 0.3, 3)  (2, 0.3, 3)
```

- `nav-links STEP RADIUS HEIGHT` finds transitions between triangles. Step and radius range from 0 to 5 and height from 0 to 64. The editor computes the third argument from step, radius and slope. Output has four `uint32` values per link — two triangle indices and two edge indices. In the example above, `0.4 0.2 0.6` returned `0 1 1 0` while `0.25 0.2 0.6` returned an empty result. The 0.3 rise exceeds the second step limit.
- `nav-ceiling COUNT HEIGHT` checks headroom. Supply 1 to 500,000 walkable triangles followed by at least one obstacle triangle. Height ranges from 0.1 to 20. Output contains one byte per walkable triangle. With a copy of A raised by 1 over A, the result was `1` at height 0.6 and `0` at 1.3. One keeps the surface available.

Use binary streams for these commands and check the exit code separately. Empty `nav-links` output with exit code `0` is valid. Length or bounds errors indicate unsuitable geometry or an incorrect transfer format.

# Lua profiler

The profiler groups successful calls by mod ID and event. Mean time highlights expensive individual calls. Total time identifies a handler that spent more time across the session. You can compare local runs or open a game log.

## Collect local samples

1. Open [studio.scout](script-start.md) and select `enemy.spawn`. Click **Profiler → Local calls**.
2. For a clean measurement, click **Clear samples**. Leave the window open and press `F5` five times in the editor.
3. Enter `scout` in **Mod or event**. Check **Calls**. Calls from the lower console appear under a separate `console` entry. An empty ID uses `local.preview`.
4. Compare **Mean, µs**, **Max, µs** and **Total, ms**. Notice the different units. Time includes Lua preparation and handler execution. Waiting for debugger input is excluded.

Memory is sampled at the end of each call. The maximum in KiB is the largest of these final values. It cannot tell you the peak allocation during execution. Local samples live in the current editor session and update as you make new calls.

## Read a log

Click **Open log…** and choose `BepInEx.log` or `LogOutput.log`. You can also drop a single file into the window. Opening reads a snapshot of the log. Click **Refresh** after new events. Select **Local calls** to return. The clear button applies to local data.

To verify the calculations, save these synthetic lines as UTF-8 text and open the file in the profiler.

```text
lua.done|studio.scout|enemy.spawn|{"micros":120,"memory":32768}
lua.done|studio.scout|enemy.spawn|{"micros":180,"memory":34816}
lua.done|studio.scout|field.enter|{"micros":205,"memory":38912}
```

Expect three calls and two groups. For `enemy.spawn` the mean is 150 µs, the maximum 180 µs and the total 0.300 ms. Mean memory is 33 KiB, maximum 34 KiB. For `field.enter` the mean is 205 µs. **Slowest mean** therefore identifies `field.enter`, while **Most time** identifies `enemy.spawn`.

## Why some lines do not count

The reader accepts `lua.done` at the start of a line or immediately after `|svs.lua|`. It expects integers for `micros` and `memory`, with optional `instructionBlocks`. Errors and `lua.log` messages are separate from measurements. Lines longer than 4,096 bytes, malformed measurements and exceeded limits can increase **Skipped**. A profile holds up to 128 mods and 128 event names per mod.

If the count is empty, clear the filter and check that the handler completed successfully. See [Lua diagnostics](script-limits.md) for error analysis.

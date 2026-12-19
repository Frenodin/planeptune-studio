# Editor performance and game reports

Is a model slow to open in the editor, or does the game stutter during battle? For the editor, click **CPU** in the status bar. For gameplay, use **Settings → Monitor** and select the report for the affected run.

## Record a game session

1. Install [Graphics 1.5.0](graphics.md) through the library and apply the profile to the shared stand. For auto-tuning, disable dynamic quality in the mode you are measuring.
2. Choose **Show in-game overlay** and **Record CSV report** as needed. These are independent switches. Click **Apply** and restart the game client with the module.
3. Keep the game in the foreground. Spend at least 15 seconds in one mode, then repeat in another. Use the same route, resolution and camera position for comparisons. **Ctrl+F10** hides and restores the overlay while recording continues.
4. Return to **Monitor**, refresh reports and select the appropriate `SVS-*.csv`. **Reports folder** opens `Performance` next to your user settings. Copy the CSVs you want to keep before the next series.

## Read the table

Exploration, battles, the game menu and transitions have separate totals. A phase appears if the file contains at least one sample for it.

| Metric | How to read it |
|---|---|
| Time and FPS | Total duration and frames divided by duration. First compare how long you spent in the relevant mode. |
| Frame and maximum, ms | Average interval and longest frame. At 60 FPS the expected interval is about 16.67 ms. A noticeable pause can disappear into a good average. |
| CPU and GPU, % | Process load and the busiest 3D engine on the GPU over the available samples. Auto-tune assesses the Unity main thread separately. |
| RAM and VRAM | Peak memory usage for the phase. Compare runs of similar duration. |
| Dash | The counter is unavailable. It gives no evidence that load is zero. |

## Practice without running the game

[Download the practice CSV](../wiki/examples/SVS-demo-graphics.csv). These are synthetic inputs for testing the interface. They say nothing about the performance of any particular GPU or mod.

1. Open **Reports folder** and put the file there under its original name, `SVS-demo-graphics.csv`. Keep the header and separators intact. Click **Refresh** and select the file.
2. Under **Auto-tune from selected report**, set **Exploration** and **60 FPS**. The table shows 18 seconds, 60 FPS and 62% GPU. The proposed scale stays at 100%.
3. Switch to **Battles**. This row has 48 FPS and 97% GPU. With a target of 60, Studio proposes 85% scale, 100 m shadows, MSAA off, SMAA, FSR EASU and RCAS 35%. A 90 FPS target changes the scale to 67%.
4. Return to 60. Click **Preview settings** and review the battle options on the adjacent tab. For this exercise, click **Cancel**. When finished, remove only your practice CSV from the reports folder.

## How auto-tuning works

Targets are 60, 90, 120 and 144 FPS for exploration or battles. The analysis skips warm-up after loading or regaining focus, excludes unfocused samples and needs at least 10 seconds of usable data. A change of configuration restarts the calculation. The raw table can therefore show a longer duration.

- The sample meets the target at an average of at least 97.5% of the target with at most 5% slow frames. The slow-frame threshold is `1100 / target` ms. That gives 18.33 ms at 60 FPS and 9.17 ms at 120 FPS.
- If an existing cap or VSync is active, check it and your display refresh rate before reducing quality.
- At 90% GPU load or above, Studio considers reducing render scale and disabling MSAA. At 85% main-thread load or above with a known GPU load below 85%, it considers a shorter shadow distance.
- To be reliable, a counter must cover at least 80% of the analyzed time. Record another run if data is insufficient, the report uses an older format or dynamic quality was active. For brief spikes at a good average frame rate, repeat the route in motion.

Review the suggestion before saving. After **Apply**, start a new game session. Compare both original CSVs on the same route. A suggestion alone cannot establish a performance gain.

## Measure the editor itself

Click **CPU** at the bottom of the editor. The graph shows process load over the last 60 seconds. Look for current and peak RAM, threads and hits in the 192 MiB 3D cache. Below are timings for manager startup, reading the catalog, decoding records and loading images.

Open a model twice and compare cache hits. A window with an active DirectX 11 scene can report texture memory, available video memory counters, instances, draw calls and culled objects. Studio indicates when no scene is attached to that window. **Pause** freezes the display. For an [issue report](reports.md), include the mode, record count and the action that caused the delay.

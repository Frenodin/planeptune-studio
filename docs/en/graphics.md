# Graphics and frame limits

Two independent settings can cap frame rate. First decide whether SVS Fix should control it through a stand configuration or **Planeptune Studio Graphics** should manage each game mode. A second cap makes performance problems harder to diagnose.

## Set up the module

1. Open **Settings → Graphics and performance**. The status at the top refers to the [shared editor stand](stand.md). If the plugin is missing or outdated, click **Preview module in library…**.
2. Remove **Field Shadows** from the selected profile before importing. Check `local.svs.graphics` version **1.5.0** and its dependencies. Choose your profile and [preview the plan](deployment.md) for the shared stand.
3. After applying the profile to the stand, check `BepInEx/plugins/StudioGraphics/StudioGraphics.dll`. Reopen Settings. Select **Locations · free exploration** or **Battles**.
4. Adjust the settings, click **Apply** and restart the game client for your test. The installed status confirms that a suitable file is present. Verify behavior in the [report](monitor.md).

This page controls the game's image. To measure the editor's own 3D window, use **CPU** at the bottom of the editor.

## Compare presets

Presets change quality in the selected mode and preserve your frame cap. Each numerical preset below enables SMAA post-process anti-aliasing.

| Preset | Scale | Shadows | MSAA | FSR 1 EASU | RCAS |
|---|---:|---:|---|---|---:|
| Native resolution | 100% | 60 m | Off | Off | 0% |
| Quality | 77% | 100 m | 2× | On | 35% |
| Balanced | 67% | 60 m | Off | On | 50% |
| Performance | 59% | 40 m | Off | On | 35% |

**Game default** leaves the setting to the game. A custom preset appears when manual values no longer match a built-in combination. Start each comparison at the same camera position. Look at fine branches, highlights, weapon edges and distant shadows while moving.

- **Render scale** offers 50, 59, 67, 77, 85 or 100%. The percentage applies to each axis. A 50% scale renders roughly a quarter of the original pixel count.
- **Shadow distance** offers 40, 60, 100, 150 or 200 m. Reducing the distance can limit the number of distant objects involved in shadows.
- **MSAA** controls geometry edges. Choose Off, 2×, 4× or 8×. **SMAA** processes the rendered image and can be disabled independently.
- **AMD FSR 1 · EASU** is experimental upscaling for DirectX 11. Enabling it at native resolution selects 77%. Returning to 100% turns FSR off. The **RCAS** slider sharpens the image only while FSR is on. At 0%, EASU runs on its own.

## Give battles their own settings

For example, keep exploration at Quality, 77%. Switch to **Battles**, choose **Balanced**, set 60 FPS and enable **Dynamic quality**. Set minimums of 50% and 40 m. Switch back to locations and check that exploration still shows 77%.

The minimums limit how far quality can drop under load. As frame rate recovers, the module can return to the selected scale and distance. Enabling dynamic quality without a limit selects 60 FPS. Returning the limit to **Game default** disables it. For the first [auto-tune](monitor.md), record a separate session at fixed settings.

**Reset** affects the selected mode. If you changed both, review each one before applying.

## Choose a single frame limiter

| Control | Effect |
|---|---|
| Graphics and performance → Frame rate limit | 30, 45, 60, 75, 90, 120, 144, 165 or 240 FPS. An explicit cap disables VSync in this mode. If SVS Fix handles the frame rate, keep **Game default**. |
| Settings → Profile → FPS limit | For a configuration from `profiles.json`, this changes `FramePacing.LimitFps` in SVS Fix. Enter a whole number from 0 to 1000. An inactive configuration takes effect when you activate it. |

Check the active configuration name and stand default on the **Profile** tab. Changing a value locks the profile selector until you apply the edit or restore the original number. If the tab is unavailable, check [both paths](settings.md) and click **Refresh**. See [file-based profiles](cli-legacy.md) for a command-line check.

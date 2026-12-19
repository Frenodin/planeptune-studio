# Practice files

These thirteen small files support nine exercises. Open the walkthrough next to a file, save it in a separate folder and compare your results with the checkpoints on this page. You can keep the game closed for all nine exercises.

## Get ready

1. Create an empty practice folder. Show file extensions in Windows Explorer. A download may acquire a `.txt` suffix or a number when saved twice.
2. For record changes, work on a [project copy](project-versions.md). For mod tests, create a [separate profile](profiles.md). Leave the profile unapplied while reviewing results.
3. Open each file in a text editor and compare it with its article. Lua scripts and the C# extension run through different parts of Studio. Pick one route below.

## Change four fields from a table

Download [stock.csv](../wiki/examples/stock.csv) and open [bulk editing](project-tables.md). In Items, compare the file with a clean project.

| Item | Stock | Buy price |
| --- | --- | --- |
| #100002 | 50 → 55 | 500 → 480 |
| #100003 | 50 → 45 | 1,000 → 950 |

Look for two rows with four differences. You can close the comparison without applying. If you already applied the edits, reopen your original project copy. Comparing the edited version with the same CSV a second time should show no differences.

## Find enemies by HP

Download [early-hp.svsext.json](../wiki/examples/early-hp.svsext.json) and follow [Catalog filters](script-filters.md). Two of the four candidates should match, #121 and #130. If the filter is missing, check the extension and reopen the window. To remove it, take just your practice file out of the extensions folder.

## Print a result from Lua

1. Paste [scout.lua](../wiki/examples/scout.lua) into a [new Studio script](script-start.md). Run the local `enemy.spawn` event. Look for `Scout #110 / 288 HP` in the log.
2. Replace the entire script with [scout-runtime.lua](../wiki/examples/scout-runtime.lua). This handler also accepts a `handle` reference. Run the test again. The local result should stay the same.

The test uses built-in data. For live events you need the [test client modules](script-packages.md). If you pasted both handlers into one script, remove the first before running it.

## Compare two phases in a report

Download [SVS-demo-graphics.csv](../wiki/examples/SVS-demo-graphics.csv). The data is synthetic. Open the report in the [performance monitor](monitor.md). Each phase covers 18 seconds. At a 60 FPS target the suggested scale is 100% in the field and 85% in battle. Set the battle target to 90 FPS to see 67%. Close settings without applying. Move the sample CSV out of the reports folder after the exercise.

## Make a profile settings form

Save [radio.json](../wiki/examples/radio.json) and [build_radio.py](../wiki/examples/build_radio.py) in the same empty folder. Follow the [Python 3 packaging steps](profile-schema.md) to create `guide.radio-1.0.0.svsmod`. Import it into the practice profile. Try to save a duration of 20 seconds. Then set 8 seconds and `right`. Reopen the form to confirm that it kept 8 and `right`.

The package stores settings only. There is no in-game caption display in this exercise. To finish, disable the package or remove it from the practice profile. See [the library](library.md) for removing versions from storage.

## Extend a record with C\#

Download [HpMargin.cs](../wiki/examples/HpMargin.cs). Add the SDK source file and follow [Build an API 2 extension](script-extension-api.md). Before running it, review both files and check that the hash matches your own build. Then [run the extension commands](script-extensions.md) on the records found by the filter.

| Enemy | HP | Margin above 1,650 |
| --- | --- | --- |
| #121 | 1,920 | 270 |
| #130 | 1,680 | 30 |

To remove it, close the extensions window and move the practice files `HpMargin.svsext.json` and `HpMargin.exe` out of its folder. Keep the sources in the practice folder if you want to change the threshold.

## Build Uni’s look and check the battle rules

Studio saved these two project files against build `11797782`. They contain settings only. All models come from the game. Compare the downloads side by side with your own files. Keep your working `Combat.svsforms.json` intact because it may contain rules for other heroes.

1. Follow [the wing replacement](hero-looks.md) and [the transition tutorial](hero-transformation.md#s2). Save the look. Download [uni-polaris.svslook.json](../wiki/examples/uni-polaris.svslook.json) and compare it with the file of the same name in your `Looks` folder. Check both wings for a Y offset of `0.03` and colour `60CED4`. The `transition.keys` array should hold frames at 30% and 70%.
2. Configure [Uni’s battle form](hero-transformation.md#s1) and download [Combat.svsforms.json](../wiki/examples/Combat.svsforms.json). Compare entry `6` under `forms`. Expect level 9, threshold 70 and cost 15. The ninth and twelfth entries in `hdd.skills` should be `6043` and `6051`.

If the wings changed while the threshold stayed the same, check that you clicked **Save to project** in the battle forms window. Each window has its own save action.

## Build a hero in Blender

Download [rig_demo.py](../wiki/examples/rig_demo.py) and open the [Orbit walkthrough](hero-orbit.md). Blender generates the scene. Use Uni #6 from SvS as the prototype.

1. Create `Orbit.blend` in a separate folder and choose the normal form in the import wizard.
2. Check `-Y` forward and `+Z` up. Expect 16 bones, 33,120 triangles and 0 unweighted vertices.
3. Assign the model, save and reopen the project. Exporting this hero with a single custom model should produce five packages.

## Test Lua on a specific chest

Create an empty `Scripts/guide.chest` directory in your projects folder. Save [main.lua](../wiki/examples/main.lua) and [script.json](../wiki/examples/script.json) there. Check that the browser did not append a number or a `.txt` extension.

1. Follow [the object binding walkthrough](script-graph.md) to find chest #3 on map `108001`. Its object key is `11000003`.
2. In **Scripts**, choose **In project** → `guide.chest`, then select `object.interact`. Clear **Live stand** and press `F5`.
3. Compare the last line to `target MapLocator_TREASURE_3 11000003`. If you see only the event header, check that the files are in the same folder and the right project is selected.

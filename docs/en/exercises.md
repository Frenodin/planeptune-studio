# Practice files

These eight small files support six exercises. Open the walkthrough next to a file, save it in a separate folder and compare your results with the checkpoints on this page. You can keep the game closed for all six exercises.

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

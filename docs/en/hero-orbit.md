# Import Orbit from Blender

Build a practice robot called Orbit, use it for a new hero’s normal form and check the exported packages. You need Blender, Studio and the SvS catalog. The exercise creates the geometry, colours and skeleton on your computer. You can complete it without installing another game.

## Generate a scene

1. Save [rig_demo.py](../wiki/examples/rig_demo.py) in an empty folder. This is a readable Python script for Blender. Review it in a text editor before running it. The `make_rig` function builds the bone hierarchy. The `make_shell` function creates 46 parts and binds them to the rig.
2. Open PowerShell in that folder. Adjust the first line to point to your `blender.exe`. The second runs a separate background instance of Blender. Leave your working scene out of the command.

```powershell
$Blender = 'C:\Program Files\Blender Foundation\Blender 4.5\blender.exe'
& $Blender --background --factory-startup --disable-autoexec --python-exit-code 1 --python .\rig_demo.py -- Orbit.blend
```

3. Look for `Created` and confirm that `Orbit.blend` exists. The script stops before writing if the name is taken. For another run, change the last argument to a new name such as `Orbit2.blend`.

We tested with Blender 4.5.3 LTS. You can open the result in Blender and inspect the vertex groups. Save any changes to a separate copy to keep the original available for comparison. If Studio cannot find Blender, [set the executable path](hero-blender.md#s1).

## Choose a prototype and slot

Open Uni #6 in the catalog and choose **New hero** → **+ New hero**. Enter `Orbit` as the name and “Practice robot” as the description. Choose an unused ID. This guide uses `48`. Clear **SDK ornaments and palette** so you can see the model’s own colours. The prototype supplies the starting stats and skills.

Go to **Models and forms** → **Blender import wizard…** → **Browse…** and select `Orbit.blend`. Leave **Form** at **Normal** and **Scale** at `1`. The HDD slot will still use Uni’s inherited form.

## Check the axes

Orbit faces `-Y` with `+Z` up. Select these values in **Forward** and **Up** and click **Check**. Once the check succeeds, **Assign form** becomes available.

To reproduce a common problem, change **Forward** to `+Y` and run the check again. Studio reports “Check axes and left/right hands.” Restore `-Y` and click **Check** again. The bone assignments can stay as they are.

| Checkpoint | Original Orbit |
| --- | --- |
| Height and units | 1.71 m at one metre per unit |
| Mesh | 16,652 vertices and 33,120 triangles |
| Weights | 1 influence per vertex, 0 unweighted vertices |
| Materials | Cobalt, Midnight, Jade, Porcelain, Amber |
| Skeleton | 16 source bones and 36 additional SvS drivers |

## Trace the right arm

Open **Bone mapping…** and select `RightForeArm` in row #8. Its parent is `RightArm` and its target is `Character1_RightForeArm`. The next row shows `RightHand` mapped to `Character1_RightHand`.

A count of `16 / 52` is expected. Orbit provides all 16 required bones. Studio supplies the other 36 drivers for compatibility with the SvS skeleton. If the assignments match, click **Back**, then **Assign form**. Wait for the robot to appear on the stand.

## Save and reopen

1. Compare **Front** and **Side**. Two turquoise eyes face forward. The orange inset is on the side of the head. The viewport should report a height of 1.71 m.
2. Click **Save**, close the wizard, open it again from Uni’s card and select `Orbit #48` from the projects list. Inspect the normal form. You should see the robot again.
3. Check `Heroes/48.svshero.json`. The `prototype` field should be `6` and `normalRig` should include the model address, its hash and scale `1`. The status line can still show the prototype numbers `600 / 610`. Confirm the override in `normalRig` and the model preview. Keep `Heroes/Assets` with the project when moving it.

## Verify the five packages

Click **Export .svsmod**. On build `11797782` our export produced five packages totalling about 1.3 MB. They contain nine payload files.

| Package ID | Contents |
| --- | --- |
| `local.svs.studio.hero.48` | The hero definition and game data |
| `local.svs.studio.rig.…` | The compiled Orbit model. The suffix depends on the contents |
| `local.svs.extender`, `local.svs.heroes`, `local.svs.studio.heroes` | Three shared dependencies |

A second export with no edits reported “reused 5”. To verify the dependencies, [import the full set](library.md) into a separate profile and [preview deployment](deployment.md). You can leave the game closed. Battle motion needs a separate in-game check.

For another experiment, edit just the `Jade` colour in a copy of the script, build `Orbit2.blend` and import it into the same slot. Compare the eyes, chest stripe and wrist rings. To restore the original look, select the first robot model in the normal slot and save again.

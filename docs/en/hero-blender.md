# Exchange models with Blender and import a hero

Use **Blender ▾** in the [3D viewer](hero-viewer.md) to save the displayed model or convert a file. To get Vega moving in the game, bind your own mesh to an armature and assign the form in the [hero wizard](hero-wizard.md). Motion comes from the SvS prototype.

## Set up Blender

Studio runs Blender in the background. It accepts `.blend`, `.glb`, `.gltf` and `.fbx` files up to 512 MiB. Use trusted sources. Keep external textures and glTF buffers at the paths referenced by the scene.

If you see `PLANEPTUNE_BLENDER → blender.exe`, set the Windows environment variable `PLANEPTUNE_BLENDER` to the full path of `blender.exe` and restart Studio. With no override, Studio looks for a local Blender 4.5.3 under its tools folder and installations under `%ProgramFiles%\Blender Foundation`. An invalid override blocks automatic discovery. Each Blender call has a four-minute time limit.

## Save a model or a clip

| Command | How to use it |
| --- | --- |
| Export static model… | Open Smart Rifle #200602, choose `W1101_002` and save `rifle-study.glb`. The file contains geometry, UVs and available base textures. |
| Rig and selected clip… | Open Uni #6 in normal form. In [animation](hero-motion.md), select a clip such as `10011_DG_Idle_C0600`. After it loads, save `uni-idle.blend`. Check the exported motion, hand bindings and foot placement. |
| Convert model file… | Choose an input file and a new name in the desired format. For example, convert `rifle-study.glb` to `rifle-study.blend`. This command also appears in the world viewer. |

Always use a new file name. Wait for the output path and size in the status bar. If rig export is disabled, check for animation data, a loaded player and a real clip selected instead of the rest pose. Static export omits the rig and weights. Only a subset of material data transfers, so check colours, transparency and scale after reopening.

## Prepare a custom form for Vega

1. Leave only the hero’s mesh parts visible in Blender. Bind them to one shared armature. Each part needs one enabled Armature modifier with vertex groups and no mask group. Check the rest pose and apply the armature scale if it is mirrored or collapsed.
2. Give every vertex a positive weight on at least one deform bone. The importer keeps the four strongest influences and normalises them to a sum of one. After reduction, inspect elbows and knees as they bend.
3. Fill all material slots in use. For node materials, connect Principled BSDF to Surface. Give Base Color a solid colour or connect the Color output of Image Texture directly. Textures need UVs. Bake any mapping transformations first. File and generated images may be up to 16,384 pixels on the longest side. The hero bundle fits images within 2048 × 2048 while preserving aspect ratio.
4. Choose Uni #6 as the prototype in the wizard. In **Models and forms**, click **Blender import wizard…** → **Browse…**. Keep the **Normal** form. For a model facing `-Y` with `+Z` up, leave those axes and scale `1`. For a different orientation choose two distinct axes. Scale ranges from `0.0001` to `10000` and multiplies the scene’s unit size.
5. Click **Check**. Review height, metres per unit, bone and triangle counts, unweighted vertices, normalised weights and vertices reduced to four influences. Check the expected textures or RGBA values at the bottom of the report.

Converted height must be 0.05–25 m. A form can have up to 850,000 triangles, 250,000 vertices after splitting at UV and normal seams, 127 materials and 512 bones including additional SvS drivers. The original Blender vertex count may be lower than the report.

## Map the bones and assign the form

Open **Bone mapping…**. Select a row and use the selector below to choose the SvS bone that should drive this part. An asterisk marks required targets. Check `Hips → Spine2 → Neck → Head`, then `Spine2 → Arm → ForeArm → Hand` and `Hips → UpLeg → Leg → Foot` on each side. The table adds the `Character1_` prefix and side names.

If the forearm was assigned to the hand, for instance, set the left forearm to `Character1_LeftForeArm` and the hand to `Character1_LeftHand`. Choose **Inherit** for an extra helper when appropriate. Each target can be assigned only once. **Save** stays disabled while a required target is missing.

**Restore automatic** lets you start over. A saved map is tied to the source file path and skeleton structure. Check assignments after renaming the file and save the map again after changing the skeleton. Saving triggers another check.

Once errors are clear, click **Assign form**. Studio builds the model again and compares the result with the checked version. If you changed the file, axes, form or scale, run the check again. Inspect the selected slot in [Models and forms](hero-forms.md), adjust [vertex bindings](hero-rig.md) if needed and save the project. To undo the assignment, restore the previous slot selection and save again. The original scene stays unchanged.

Try [building and importing Orbit](hero-orbit.md) from scratch. The walkthrough includes a scene generator for Blender, reference values and a way to diagnose axis errors.

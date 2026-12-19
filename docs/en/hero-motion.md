# Animation playback, clip edits and the hero timeline

Play a motion in the viewer and check equipment in a specific pose. Built-in Unity clips offer speed, cycle and event timing edits. A hero with an assigned imported motion has a separate timeline with joint rotation keys.

## Find a pose

1. Open [Uni #6 in 3D](hero-viewer.md). Choose the normal form `C0600_001` and wait for game animations to load.
2. Select the idle clip `10011_DG_Idle_C0600` and click **Play**. **Loop** controls the preview. Click **Pause** and scrub the time slider.
3. Check shoulders, hands and [equipped weapons](hero-fitting.md) from different angles. Select **Rest pose** to return to a static model.

If the model has no controller or the controller contains no clips, static viewing remains available. For a vertex count mismatch, check that the form and motion source match.

## Change a built-in clip’s speed

1. With `10011_DG_Idle_C0600` selected, click **Edit clip…**. This button appears for a selected built-in clip when its source data is loaded.
2. Set speed to `125`%. This animation’s duration should change from about 2.667 to 2.133 seconds. Keep looping enabled, cycle offset at 0% and mirroring disabled.
3. Click **Save and preview**. After the model reloads, select the clip again and compare the duration. Edits are stored in `Unity.svsclips.json`.
4. Reopen **Edit clip…** and click **Export saved**. Note the displayed path. The command exports all saved clip edits to copies of game containers. Unsaved input is excluded.

Speed ranges from 25 to 400% and cycle offset from 0 to 100%. **Loop** and **Mirror motion** in this dialog apply to the clip data. Where event markers appear, enter times in milliseconds on the original clip. The editor scales event times when speed changes. The number and contents of events stay intact.

If several clips in a source share a name, the editor cannot identify one unambiguously. For a `Legacy / non-muscle curves` error, return to 100% speed. **Original** fills the controls with source values. Click **Save and preview** afterwards to remove a saved edit.

## Adjust motion in the hero wizard

This requires an [imported form](hero-forms.md) with a motion already assigned. Select it in the wizard preview and click **Motion timeline…**. A prototype or a form without a motion track cannot open the timeline.

1. Scrub to the first frame of the range and click **In**. Choose a later frame and click **Out**. **Full clip** restores the original bounds.
2. Select a speed and click **Play**. **Reverse** plays backwards. When a travel track exists, **In place** removes travel. With this disabled, `Ctrl+M` on the field follows the path with collision checks. SvS handles movement in combat.
3. Pause, select a joint and enter X, Y and Z offsets in whole degrees. For example, enter `0 5 0` across the three fields on the middle frame and `0 0 0` on the first and last. Click **Set key** at each position. The editor interpolates between adjacent offsets.
4. Select a key in the list to see its frame and joint. **Delete key** removes the adjustment. Use **View angle** to inspect the pose from another side.
5. Click **Use in wizard**, then save the hero project and rebuild its export. Closing the timeline without applying keeps the previous version.

Keys use original clip frame numbers. Each axis accepts −180 to 180°, with up to 2,048 keys total. One adjustment applies per joint per frame. Available speeds range from 25 to 400%. If playback and transfer are disabled, check duration. The adjusted frame interval must be 0.008–1 second and the full range at most 61 seconds.

## Additional preview controls

Imported motions can offer frame-step arrows, playback speed, **Tracks** and a shortcut to a linked effect frame. Supported faces offer an expression demo, open or blinking eyes, mouth poses and **Voice…** for a test WAV. Playing a sound in 3D leaves the hero’s assignments untouched. To save a voice line and manual timing, use [Portraits and voice](hero-media.md).

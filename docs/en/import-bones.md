# Bone mapping

**Bone mapping…** shows how joints in the selected model correspond to the SvS skeleton. Open it if [motion preview](import-motion.md) bends the wrong joint, part of an arm stays in the rest pose or Studio asks you to review an assignment.

## Where manual mapping is available

| Platform | Sources with the importer button |
|---|---|
| PC | Re;Birth1, Re;Birth2, Re;Birth3, Megadimension VII, Sega Hard Girls, Action Unleashed, MegaTagmension, Ninja Wars |
| PS3 | Hyperdimension Neptunia (2010), mk2, Victory |
| PS5 | ReVerse |

Other profiles use their game-specific binding code. Use the regular preview for available motions there. Facial poses have [separate controls](import-motion.md).

## Check an arm chain

1. In [Re;Birth2](import-rebirth2.md), choose **#8 · Uni → Base**. Leave equipment at default and click **Bone mapping…**.
2. Find `R_elbow` and `R_hand`. In the tested model they are rows `#61` and `#62`. The hand lists `R_elbow #61` as its parent. The corresponding left-side nodes `L_elbow` and `L_hand` are `#39` and `#40`.
3. Check the **SvS** column. The right elbow should map to `Character1_RightForeArm` and the hand to `Character1_RightHand`. **Left** and **Right** refer to the character’s sides.
4. Read the assignment count at the bottom. The tested profile has 110 source nodes, 52 possible targets, 50 automatic assignments and 16 required targets. Helper nodes can share a parent’s movement.
5. If everything looks correct, click **Back** without saving. Check [clip 103](import-motion.md).

## Resolve a conflict

Select a source bone in the table. Use the list below it to assign an SvS target. An asterisk marks a required target. **Inherit** is available for a helper that needs no separate motion.

| Status | Action |
|---|---|
| Auto | Keep the assignment if the joint moves correctly |
| Manual | Check the new target against the parent and opposite side |
| Conflict | Several rows claim one target. Release it on the extra row or choose another mapping |
| Missing | A required target is empty. Assign it to an appropriate node before saving |
| Stale or invalid map | Check the automatic assignments for the current form and save again |

**Save** becomes available when no conflict or missing required target remains. Use **Restore automatic** to undo an experiment. To replace a previously saved map with the automatic assignments, click **Save** after restoring.

## Where the change applies

Local settings live in `BoneMaps` next to the manager preferences. The filename accounts for the source number in the importer, character ID, form and outfit ID. The example with no outfit selected uses `2-8-normal-0.json`. The file keeps changes from the automatic mapping and a skeleton signature.

The next motion preview or **To hero wizard** action reads the mapping for that combination. A different form or outfit can have its own assignments. Previously exported packages stay unchanged. After editing, check the clip again and rebuild the form.

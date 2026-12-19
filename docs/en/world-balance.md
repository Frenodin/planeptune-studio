# Tune difficulty, rewards and battle phases

[Sentry](world-enemy.md) starts at level 1 with 307 HP. Raise her to level 3 with 405 HP, change the total rewards, check a damage formula and set up two health-based transitions. You can verify the calculations in the editor before working on phases.

## Difficulty for an entire encounter

Under **Encounter roster**, expand **Encounter difficulty**. Percentages apply to each clone in this battle at build time. The project keeps the base values in the forms. Stock enemies and other encounters in the document stay outside this calculation.

| Preset | HP | Attack | Defence |
| --- | --- | --- | --- |
| Off | No rule | No rule | No rule |
| Easy | 70% | 75% | 85% |
| Normal | 100% | 100% | 100% |
| Hard | 150% | 125% | 115% |
| Custom | 1–500% | 1–500% | 1–500% |

Select **Custom**. Enter `120`, `110` and `100` for HP, attack and defence. Set **Level** to `3` and **Growth** to `5`. Sentry's preview should read **Lv. 3 · HP 405 · STR 16 · VIT 14 · INT 19 · MEN 15**.

Level 0 preserves each original level and skips growth. Otherwise choose a target of 1–99 and growth of 0–25% per level. Each clone uses the difference between the target and its own level. Here, two steps of 5% give a growth multiplier of 110%. For HP, `307 × 1.20 × 1.10 = 405.24` rounds to 405. Lowering a level can reduce the multiplier to 1%. Zero stats remain zero, positive ones stay at least one.

Check the values after reopening. Saved multipliers may appear as **Custom** even if you started from a preset.

## Check the total reward

Open **Encounter rewards · 0–1000%**. Sentry on her own starts with 40 experience, 60 credits and 12 Disc Coins. Enter `125`, `75` and `50` percent for these. **Total** should show 50 experience, 45 credits, 6 coins and `#100001 × 1`.

Amounts round separately per clone before being added. Identical guaranteed items are grouped by ID. A zero coin rate leaves the item in place. Each total must fit within 2,147,483,647. Click **Reset to 100%** to restore base rewards.

## Damage and defence for one clone

Under **Combat profile → Damage and defense**, enable **Use custom formula**. Enter these values for Sentry.

| Field | Value | Used for |
| --- | --- | --- |
| Dealt % | 110 | Share of the attacking clone's base damage |
| Taken % | 90 | Share of damage reaching the clone |
| + STR/INT % | 50 | Bonus based on the source's attack |
| − VIT/MEN % | 50 | Reduction based on the target's defence |
| Minimum, Maximum | 5, 250 | Lower and upper bounds on positive damage |

The preview uses 100 base damage and the clone's base fields. Expect **117 / 118** outgoing and **84 / 83** incoming. Physical comes first, magical second. For example, `100 × 1.10 + 13 × 0.50 = 116.5` rounds to 117. The preview excludes difficulty adjustments, status effects and phases.

In battle, the formula first applies the outgoing percentage and STR or INT bonus, then the incoming percentage and VIT or MEN reduction. The result rounds and uses the target's limits, falling back to the source's if the target has no formula. Multipliers allow 0–500%, limits run from 1 to 99,999,999 in ascending order or equal. A zero multiplier with a minimum of 5 does not grant immunity. The formula applies to attack damage in combat. Healing, graph-driven HP changes and other operations follow separate logic.

## Status effects

Expand **Status effects**, click **+ New effect**, name the entry and choose a template. Add a second effect. Enter the numbers after selecting the type because switching templates resets the interval.

| Project name | Type | HP ≤ % | Power | Frames | Interval |
| --- | --- | --- | --- | --- | --- |
| Watch | Evasion ↑ `#8` | 65 | 12 | 300 | 0 |
| Aid | Regeneration `#1` | 45 | 2 | 360 | 90 |

Each clone supports up to ten effects. The 1–40 character name is for your project. Avoid markup and control characters. HP threshold and power are integers from 1 to 100. Duration runs from 1 to 36,000 frames. Only regeneration and poison use an interval from 1 to the full duration in frames. Leave 0 for other types.

Templates `1–10` and `11–20` form pairs. Regeneration `#1` occupies the same slot as poison `#11`. Other pairs cover vigor and weakness, haste and slow, and increases or decreases to STR, VIT, INT, MEN, evasion, accuracy and critical chance. For a negative effect choose its template and keep power positive. Each entry triggers on its clone once per battle at or below its HP threshold. Use 100 for an effect at battle start.

## Two phase transitions

Open **Boss phases**. Click **+ Add phase**, fill the first row and add a second.

| HP ≤ % | Attack % | Defense % | Attack ID | Delay, ms | Size % |
| --- | --- | --- | --- | --- | --- |
| 65 | 120 | 110 | 27 | 600 | 100 |
| 30 | 105 | 130 | −1 | 900 | 100 |

At the first transition Sentry uses the selected attack `#27`. At the second she returns to the original set of `#25` and `#27` with a different AI delay. Use `-1` for the original set. Other IDs must stay enabled in the profile. You can have up to seven transitions, strictly descending thresholds from 99 to 1%, attack and defence of 1–500%, delay of 0–10,000 ms and size of 25–300%.

Phase multipliers use initial battle stats, so 105% in the second row is relative to the starting value. Healing does not reverse a transition. If HP drops past several thresholds at once, the last phase reached becomes active.

[Custom mechanics](world-rules.md) process HP first. Status and phase checks follow. A rule that restores HP above the threshold can delay an effect or transition. Check each system separately first. To reset, remove rows with **×**, clear the formula checkbox, select **Off**, reset rewards to 100% and rebuild the project.

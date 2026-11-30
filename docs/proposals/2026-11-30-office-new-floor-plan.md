# Plan: new Office floor picture (v0.5.42)

**Status:** approved by the Human Owner (JWT) on 2026-11-30. Implemented in v0.5.42, then **reverted in v0.5.43**: the owner went back to the original grey-background floor.
**Source:** the owner supplied a new empty floor picture (`Remove_Employee_Workstation_Desks…`, 2048 × 2048, city view, no desks) and asked to switch the Office tab to it.
**Gate:** no file changes until the owner approves this plan.

## What changes

The same building and rooms as the current floor (restroom, server room, Uno's glass office, kitchen, lounge), now with the city around it instead of grey. Differences that matter for the page:

| # | New picture | Effect on `layout.json` |
|---|---|---|
| 1 | Glass meeting room at the bottom centre (x about 340–665, y about 680–950) | Nodes `Q0`–`Q3`, `LA`, `MAS`, `DIN1` and the areas `massage`, `fridge`, `shelf` now lie inside or against it. Their routes and spots must move; the room becomes a blocked area (and an occluder where people can stand behind it). |
| 2 | The long dining table is gone; a small table with two chairs is left beside the kitchen | `DIN1`–`DIN3` and `din_table`, `din_chairs_*` are replaced by one or two places at the small table. |
| 3 | The massage chair and the small fridge are gone | Spot `MAS` and the blocked areas `massage`, `fridge` are removed. |
| 4 | The kitchen bench is now a counter with stools | `kitchen_bench` is redrawn and the stools become places. |
| 5 | City all round the building (the old picture had grey) | The scene frame looks busier; checked in light and dark theme. |

Everything else (restroom, server room, bar, Uno's office, lounge furniture, the open floor) sits where it did, so those routes and areas stay.

## Steps

1. Replace `assets/office/floor.webp` with the new picture at 1024 × 1024 (WebP, quality 80, about 185 KB; the old one is 147 KB).
2. Draw the new blocked areas and occluders over the picture, as an overlay image, and move or remove the affected nodes, edges and spots. The desks, chairs, seats and aisles stay (they are separate pictures on the open floor).
3. Keep every member able to reach every seat, spot and Uno's chair (the existing reachability test) and keep spots at one person each.
4. Run: the walking-route test, the body-clearance test (v0.5.41), `tests/e2e_office.py` three times, the whole `cargo test`, and the data check. Look at the page in light and dark theme.
5. Version 0.5.42, CHANGELOG, `assets/office/README.md`, the manual's Office section only if places change.

## Change during the work (the owner chose to ask for a new picture)

The first new picture had the lounge wall touching the meeting room, so the lounge was closed on every side; the owner asked the image tool for a version with an opening. The second picture moved the wall's end a little, but it still touched the meeting room's top edge (a gap of about 2 px). I did not ask a third time: I painted out the wall's left end (x 566–656), the bookshelf and the plant with floor taken from the open area (shifted copy, edges feathered) and added a small brick end cap beside the arcade. People now enter the lounge along the wall's former end. The lounge wall became an occluder (drawn over anyone behind it), `meeting` is a blocked area, and the places are: bar 2, kitchen 1, small dining table 2, arcade, sofa 2, bean bags 2, lounge entrance 1, restroom 1, lounge entrance 2, open floor 2 (15 for 12 members: with exactly 12 everyone was taken and the page froze, found by the owner). The routes `E2 → X1 → Z1 → E3` pass between desk 8 and the wall's new end, and `G1 → P1 → P0` between desk 12 and the meeting room's corner; both are narrow and are covered by the route and body tests.

## Risk

The gap between the meeting room and the lounge wall is narrow in the new picture. If people cannot pass there with a full body (28 px wide) the lounge is reachable only along its right side; I will say so before changing more.

## Not changed

- The 12 desks, chairs, people sprites and Uno's desk (a pod-style desk set is a separate decision).
- Who sits when, and the data the Office tab reads.

# Plan: Office tab, people walk through things and on top of each other (v0.5.41)

**Status:** approved by the Human Owner (JWT) on 2026-11-30; fix 1 changed with approval (see *Change during the work*). Implemented in v0.5.41.
**Source:** the owner's report (people walk through furniture, sometimes on top of each other, and some look faint). Checked by running the Office tab headless with the fixture data and reading each person's position, opacity and z-index every 2.5 s, and by measuring `layout.json`.
**Gate:** no file changes until the owner approves this plan.

## What I found

| # | Seen | Cause |
|---|---|---|
| 1 | **Walking through furniture** | Only the desks, chairs and Uno's desk are separate pictures with a depth order. Everything else (dining table, fridge, sofa, arcade, foosball, massage chair, bar) is painted into `floor.webp`, so a person is always drawn on top of it. The routes only avoid crossing the red areas as thin lines; several pass 0.5–3 px from furniture (P0→Q0 by the fridge and dining chairs, ARC→LB by the foosball, LA2→ARC, Q1→Q2, Q2→Q2b). A person is about 28 px wide and 50 px tall, so their body covers the furniture they walk past. |
| 2 | **People on top of each other, standing** | 12 members wander between 10 free spots (the door and the server room are excluded). When no spot is free, `pick()` falls back to the bar, so 3–4 people stand on exactly the same pixel there. The headless run showed 4 people at the bar at once. |
| 3 | **People on top of each other, walking** | Everyone uses the same corridors and nobody looks ahead, so two people on one edge are drawn over each other. |
| 4 | **Faint people** | Two designed effects that are not explained on screen: someone at the restroom door fades out while "inside" (and fades back in over 0.4 s), and with a project chip selected, members working for other projects are drawn at 30 % opacity. |

## Fixes

| # | Fix | Files |
|---|---|---|
| 1 | **Clearance, checked by a test.** The walking-route test also checks the body. Along every plain edge (door and seat edges excluded), sample the feet every 4 px. The 28 × 50 px figure standing there must not overlap a red area that reaches lower on screen than its feet (furniture in front of the person). Then I move the nodes that fail until the test passes, and compare an overlay picture before and after. | `assets/office/layout.json`, `office.rs` test |
| 2 | **One person per spot.** Spots get places for more than one person where the art has room: sofa 2, dining table 3, bean bags 2, bar 2, kitchen 2. Then there are more places than members. When every place is taken, the person stays where they are and tries again later; nobody falls back to the bar. | `layout.json` (`spots` with extra positions), office script in `assets.rs` |
| 3 | **Do not walk through each other.** A walker waits while another walker is within 18 px ahead in the direction of travel, and gives up waiting after 1.5 s, so nobody gets stuck. Each person also walks 4 px to one side of the centre line (left or right by member), so two people on the same edge do not cover each other completely. | `assets.rs` |
| 4 | **Faint people explained.** The restroom fade stays, but the person's tag shows "in the restroom" while hidden. The project-chip dimming gets a one-line note under the chips: "Faded: working for another project". | `assets.rs`, `office.rs` |
| 5 | **Headless check** (new, run by hand like `tests/e2e_live.py`): `tests/e2e_office.py` opens the Office tab with the fixture data for 20 s. It fails when two standing people are within 10 px of each other, or when a person stands inside a red area. | new file |
| 6 | Version 0.5.41, CHANGELOG, the manual's Office section | |

## Change during the work (approved by the owner)

**Fix 1 now draws furniture over people behind it (occluders) instead of only moving the routes.** Moving nodes alone could not clear the body check: 15 edges still had a body over furniture, because the corridors between the desks, the fridge, the dining chairs and the lounge wall are narrower than a person. So:
- `layout.json` lists `occluders`: blocked areas that are drawn again, as a clipped copy of the floor, in front of anyone standing behind them (depth = the area's lowest point on screen). The lounge wall's left end is a separate area (`lounge_wall_end`) so it can be one.
- The body test skips occluders (they hide the person correctly) and Uno's desk (its own picture), and checks that every occluder name is a blocked area.
- Extra places (fix 2) are separate nodes rather than extra positions on a spot: `BAR2`, `DIN3`, `SOFA2`, `BEAN2`.
- The headless check (fix 5) counts two standing people as stacked only when they stay within 10 px for 2 s; passing someone for a moment is fine.

## Question for the owner

**Which faint people did you see?** Is it A or B below, or something else?
- **A:** with a project chip selected (dimming), or
- **B:** a person by the restroom (the fade).

If it is neither, a screenshot helps. Fix 4 covers both A and B.

## Not changed

- The art and the furniture pictures.
- Who sits when: working members and Uno while a session is open.
- The data the Office tab reads.

# Office tab art

Pixel art for the Office tab, embedded in the binary by `crates/adapters-web/src/office.rs`.

- `floor.webp`: the office floor (1024 x 1024), generated with an AI image tool from prompts written for UNO, watermarks removed. Since v0.5.42 it is the picture with the city around the building and the glass meeting room, without desks. In that picture the lounge's brick wall touched the meeting room, so nobody could walk into the lounge: the wall's left end, the bookshelf and the plant were painted out with floor from the open area, and the wall now ends at a small cap beside the arcade. If the picture is replaced, check that a person 28 px wide can still walk from the open floor into the lounge.
- `desk01..12.webp` / `chair01..12.webp`: one workstation per team member (Alpha..Mu, in order), split into the chair (drawn behind the seated person) and the desk (drawn in front).
- `ceo-desk.webp`: the front of Uno's desk in the glass office, drawn in front of Uno.
- `people.webp`: 13 rows (Uno, Alpha..Mu) x 7 frames (stand, walk front x2, walk back x2, sit x2), 56 x 100 px each.
- `layout.json`: where each piece goes on the floor (px), each seat, Uno's seat and the person height.

The walking routes, the wander spots and the blocked areas are in `layout.json` (`walk`, `blocked`, `desk_footprint`, `occluders`) and must match `floor.webp`. Rust tests check that no route crosses a blocked area or a desk, and that a walker's body never covers furniture in front of them unless that furniture is an occluder (drawn again over people behind it).

Mu's desk (`desk12`, v0.5.23) reuses Kappa's desk body with Mu's own items placed on it, so it matches the others in size and colour.
Lambda's row was redrawn in v0.5.23, Uno's and Epsilon's in v0.5.24; each row can be replaced on its own as long as it keeps the 7-frame, 56 x 100 px layout.

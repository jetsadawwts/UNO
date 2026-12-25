# kind: ui

1. Read the existing look first: tokens, shared components, spacing, the screens next to this one. Match it, unless the plan says otherwise.
2. BEFORE, when the app has a fake-data preview (profile `## Preview`, `Data: fake`): `python3 "<plugin>/scripts/doc_capture.py" --task <task> --shot <screen>-before=<path> --viewport 375,768,1280` (add `--start` when it is not running). AFTER the same way with `-after`. Look at each picture with Read. A login page: stop, never type a password.
3. Build it. Then type check, linter, build. Commit.

- Presentation only: no change to API calls, state, routing, access checks or exports unless the plan names it.
- Every state: empty, loading, error, very long text, Thai and English without clipping, a phone's width.
- Contrast 4.5:1 for text, visible focus, reachable by keyboard, colour never the only sign, `prefers-reduced-motion`.
- Personal or medical values: body text 14px or more, no decoration around them, no change to order, format, masking or colour meaning. Follow the profile's "Display rules for sensitive fields". A change there is NEEDS DECISION.
- No new font, icon pack or library.

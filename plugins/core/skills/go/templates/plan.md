# <task-id> — <title>

- Flow: go
- Goal: <what is different for the user when this is done, in one line>
- Measure: <the command or observation that proves it, and the result that means yes>
- Stop: <2> rounds · <4>M tokens · a file outside the list
- Critical: <yes — reason | no — reason>
<!-- yes when it touches which patient or person is shown, health, medicine or money data, access rights, or saving and deleting records.
     Unsure = yes. Only the owner lowers it to no. -->

## Files
<!-- a promise: a hook refuses any other file. `*` stays in one folder, `**` goes deeper. Name the tests too. -->
- <path/from/repo> — <what changes>

## Dependencies
none

## Steps
<!-- one Worker each: kind (code | test | ui | docs | infra | db) — what. Small enough for one commit. -->
1. test — <…>
2. code — <…>

## Verification
<!-- the project's own checks, and what already fails today -->
- On screen: <none — reason | smoke | steps | by-hand — reason>

## Rollback
- <revert the PR; and anything git cannot undo>

<!-- Critical: yes needs the next three. `- On screen: steps` needs the last one. Leave out what is not needed.

## Scenarios
### User side
| # | Who is doing what | What happens | They must see | Source | Tested by |
|---|---|---|---|---|---|
| U1 | nurse, switches patient while an answer is loading | the old answer arrives late | only the new patient's chat | bug T69 | code + screen |
### System side
| # | Where (`file:line`) | What can go wrong | Must hold | Can cause | Tested by |
|---|---|---|---|---|---|
| S1 | `src/chat.ts:40` | two requests at once | the answer goes to the chat that asked | U1 | code |

## Invariants
- I1: an answer never shows in another patient's chat — guard: src/chat.ts:52 — test: tests/chat.test.ts

## Safe because
- Fact: the chat id is fixed when the request is sent — seen: src/chat.ts:40
- Proof: hold the first answer, switch patient, let it go; the new chat stays empty (flow late-answer)

## Screen steps
### late-answer (U1)
1. open /chat?hn=TEST001
2. fill placeholder "Message" with "hello"
3. click button "Send"
4. expect text "hello"

Source: bug T<n> | owner | guide | assumed. Tested by: code | screen | code + screen | hand — <reason>.
Step words: open, click, fill, select … option, press, wait 3s, shot, expect text / no text / url has / url without,
expect request "<path>" 1 time, expect last request "<path>" with / without "<field>". Targets: button | link | label | placeholder | text | testid "…". -->

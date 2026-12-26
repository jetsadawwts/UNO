# kind: docs

- Name the reader first (user, operator, developer) and the thing they came to do. Start with that. Numbered steps, one action each, with what they should see.
- Every command, path, setting and screen text must exist: check it in the code before you write it. What you could not check stays out; name it in the report.
- The language of the project's existing documents. Change only what the plan says; keep names people already use.
- User documents: `<doc>.md` is the source and `<doc>.html` what people open, in the profile's `- User docs:` folder. One self-contained HTML file, `alt` on every image, nothing from the internet. Check: `python3 "<plugin>/scripts/doc_check.py" <files>`.
- Pictures only from a fake-data preview: `python3 "<plugin>/scripts/doc_capture.py" --task <task> --shot <doc>-<step>=<path> --viewport 1280 --assets <doc>`.
- Fake examples only: `HN 0000000`, `example.com`, `<server>`. Commit as `docs(<task>): …`.

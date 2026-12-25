#!/usr/bin/env python3
"""Tests for the UNO routing registry (phase 1).

Step 1 covers the registry file and its table in routing.md.
route.py and ledger.py get their own cases in later steps.
Run: python3 tests/test_route.py   (needs PyYAML)
"""
import re
import sys
from pathlib import Path

try:
    import yaml
except ImportError:
    print("PyYAML not installed: python3 -m pip install --user pyyaml")
    sys.exit(3)

ROOT = Path(__file__).resolve().parent.parent
REFS = ROOT / "plugins" / "core" / "skills" / "work" / "references"
REGISTRY = REFS / "responsibilities.yaml"
ROUTING_MD = REFS / "routing.md"
AGENTS = ROOT / "plugins" / "core" / "agents"
TEAM_MD = REFS / "team.md"

RULE_KEYS = {"id", "member", "agent", "deliverable", "required_at_close", "note", "when", "done_when", "repeat"}
REQUIRED_KEYS = {"id", "member", "agent", "deliverable", "required_at_close", "when"}
WHEN_KEYS = {"paths", "except_paths", "plan_sections", "events"}
EVENTS = {"request", "step-done", "branch-ready", "release", "incident", "new-module"}
TABLE_START = "<!-- registry-table:start -->"
TABLE_END = "<!-- registry-table:end -->"


def load():
    return yaml.safe_load(REGISTRY.read_text(encoding="utf-8"))


def cell(items):
    return " ".join(f"`{i}`" for i in items) if items else "—"


def render_table(reg):
    """The registry as the Markdown table that routing.md must contain, verbatim."""
    rows = ["| Rule | Member | Fires on paths | Except | Plan sections | Events | Deliverable | Needed at C4 |",
            "|---|---|---|---|---|---|---|---|"]
    for r in reg["rules"]:
        w = r["when"]
        rows.append("| {} | {} | {} | {} | {} | {} | {} | {} |".format(
            r["id"], r["member"], cell(w.get("paths")), cell(w.get("except_paths")),
            cell(w.get("plan_sections")), cell(w.get("events")), r["deliverable"],
            "yes" if r["required_at_close"] else "no"))
    return "\n".join(rows)


def team_members():
    names = set()
    for line in TEAM_MD.read_text(encoding="utf-8").splitlines():
        m = re.match(r"\|\s*([A-Z][a-z]+)\s*\|\s*`([a-z-]+)`", line)
        if m:
            names.add((m.group(1), m.group(2)))
    return names


# ---------------------------------------------------------------- registry cases

def case_loads_safely():
    reg = load()
    assert isinstance(reg, dict) and reg.get("version") == 1, "top level must be a map with version: 1"
    assert set(reg) == {"version", "rules"}, f"unknown top-level keys: {set(reg) - {'version', 'rules'}}"
    assert isinstance(reg["rules"], list) and reg["rules"], "rules must be a non-empty list"


def case_rule_shape():
    for r in load()["rules"]:
        rid = r.get("id", "?")
        assert set(r) <= RULE_KEYS, f"{rid}: unknown keys {set(r) - RULE_KEYS}"
        assert REQUIRED_KEYS <= set(r), f"{rid}: missing keys {REQUIRED_KEYS - set(r)}"
        for k in ("id", "member", "agent", "deliverable"):
            assert isinstance(r[k], str) and r[k], f"{rid}: {k} must be text"
        if "note" in r:
            assert isinstance(r["note"], str), f"{rid}: note must be text"
        assert isinstance(r["required_at_close"], bool), f"{rid}: required_at_close must be true/false"
        assert re.fullmatch(r"[a-z]+-[a-z-]+", r["id"]), f"{rid}: id must look like member-thing"


def case_when_values_are_quoted_strings():
    """Catches the YAML traps: unquoted * (alias), no/on/yes (booleans), numbers."""
    for r in load()["rules"]:
        w = r["when"]
        assert isinstance(w, dict) and w, f"{r['id']}: when must be a non-empty map"
        assert set(w) <= WHEN_KEYS, f"{r['id']}: unknown when keys {set(w) - WHEN_KEYS}"
        assert set(w) != {"except_paths"}, f"{r['id']}: except_paths alone never fires"
        for k, vals in w.items():
            assert isinstance(vals, list) and vals, f"{r['id']}.{k}: must be a non-empty list"
            for v in vals:
                assert isinstance(v, str) and v.strip() == v and v, f"{r['id']}.{k}: {v!r} is not a plain string"
                if k.endswith("paths"):
                    assert not v.startswith("/") and ".." not in v.split("/"), f"{r['id']}: {v} must be repo-relative"


def case_raw_file_quotes_every_list_item():
    """Belt and braces: in the raw text, every item inside [...] is quoted."""
    text = REGISTRY.read_text(encoding="utf-8")
    body = re.sub(r"#.*", "", text)
    for lst in re.findall(r"\[([^\]]*)\]", body, flags=re.S):
        for item in (i.strip() for i in lst.split(",")):
            if item:
                assert re.fullmatch(r'"[^"]*"', item), f"unquoted list item {item!r}"


def case_events_known():
    for r in load()["rules"]:
        for e in r["when"].get("events", []):
            assert e in EVENTS, f"{r['id']}: unknown event {e!r}"


def case_ids_unique():
    ids = [r["id"] for r in load()["rules"]]
    dup = {i for i in ids if ids.count(i) > 1}
    assert not dup, f"duplicate ids {dup}"


def case_members_are_real():
    team = team_members()
    for r in load()["rules"]:
        assert (r["member"], r["agent"]) in team, f"{r['id']}: {r['member']}/{r['agent']} is not in team.md"
        assert (AGENTS / f"{r['agent']}.md").is_file(), f"{r['id']}: no agent file {r['agent']}.md"
        assert r["member"] != "Uno", f"{r['id']}: Uno orchestrates and owns no deliverable"


def case_security_and_branch_review_always_fire():
    rules = {r["id"]: r for r in load()["rules"]}
    for rid in ("epsilon-security", "lambda-review"):
        assert "branch-ready" in rules[rid]["when"].get("events", []), f"{rid} must fire on branch-ready"
        assert rules[rid]["required_at_close"], f"{rid} must be needed at close"


def case_routing_md_table_matches():
    text = ROUTING_MD.read_text(encoding="utf-8")
    assert TABLE_START in text and TABLE_END in text, "routing.md lacks the registry-table markers"
    got = text.split(TABLE_START, 1)[1].split(TABLE_END, 1)[0].strip()
    want = render_table(load())
    if got != want:
        print("routing.md table is out of date. Expected:\n" + want)
        raise AssertionError("routing.md table does not match responsibilities.yaml")


# ---------------------------------------------------------------- ledger cases (step 2)

import json as _json
import shutil as _shutil
import subprocess as _sp
import tempfile as _tempfile

LEDGER = ROOT / "plugins" / "core" / "scripts" / "ledger.py"


class _Proj:
    """A throwaway project folder; ledger commands run against it with --repo."""

    def __enter__(self):
        self.dir = Path(_tempfile.mkdtemp(prefix="uno-ledger-"))
        return self

    def __exit__(self, *exc):
        _shutil.rmtree(self.dir, ignore_errors=True)

    def make_evidence(self, args):
        """Create the evidence files a `set` names, so the existence check passes (plain names only)."""
        for i, a in enumerate(args):
            if a == "--evidence" and i + 1 < len(args):
                name = args[i + 1]
                if name != "reply" and re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._/-]*", name) and ".." not in name:
                    p = self.dir / ".uno" / "evidence" / "T7" / name
                    p.parent.mkdir(parents=True, exist_ok=True)
                    p.write_text("evidence\n")

    def run(self, *args, make_evidence=True):
        if make_evidence and args and args[0] == "set":
            self.make_evidence(args)
        cmd = [sys.executable, str(LEDGER), args[0], "--task", "T7", "--repo", str(self.dir), *args[1:]]
        r = _sp.run(cmd, capture_output=True, text=True)
        assert "Traceback" not in r.stderr, f"traceback for {args}: {r.stderr}"
        return r

    def route(self, *rules, checkpoint="c1"):
        f = self.dir / "c1.json"
        f.write_text(_json.dumps({"checkpoint": checkpoint, "dispatch": [{"rule": r} for r in rules]}))
        return str(f)

    def init(self, *rules):
        r = self.run("init", "--from-route", self.route(*rules))
        assert r.returncode == 0, r.stderr
        return r

    def data(self):
        return _json.loads((self.dir / ".uno" / "tasks" / "T7" / "ledger.json").read_text())

    def item(self, iid):
        return next(i for i in self.data()["items"] if i["id"] == iid)


def _code(r, want, why):
    assert r.returncode == want, f"{why}: exit {r.returncode}, want {want}; stderr: {r.stderr.strip()}"


def case_ledger_init_and_no_second_init():
    with _Proj() as p:
        p.init("kappa-migration", "delta-tests")
        d = p.data()
        assert [(i["id"], i["rule"], i["role"], i["status"]) for i in d["items"]] == [
            ("L1", "delta-tests", "Delta", "open"), ("L2", "kappa-migration", "Kappa", "open")], d
        assert all(i["source"] == "c1" and i["in_plan"] for i in d["items"])
        _code(p.run("init", "--from-route", p.route("iota-infra")), 1, "second init")
        _code(p.run("show"), 0, "show after init")


def case_ledger_init_needs_c1_output():
    with _Proj() as p:
        _code(p.run("init", "--from-route", p.route("iota-infra", checkpoint="c2")), 3, "init from c2")
        _code(p.run("init", "--from-route", str(p.dir / "missing.json")), 3, "init from missing file")
        _code(p.run("init", "--from-route", p.route("no-such-rule")), 3, "unknown rule")


def case_ledger_no_duplicates():
    with _Proj() as p:
        p.init("iota-infra")
        _code(p.run("add", "--rule", "iota-infra", "--source", "c2", "--in-plan"), 1, "duplicate of open item")
        _code(p.run("set", "--item", "L1", "--status", "in-progress"), 0, "start")
        _code(p.run("add", "--rule", "iota-infra", "--source", "c2", "--in-plan"), 1, "duplicate of in-progress item")
        _code(p.run("set", "--item", "L1", "--status", "done", "--evidence", "iota/validate.txt"), 0, "finish")
        _code(p.run("add", "--rule", "iota-infra", "--source", "c2", "--in-plan"), 0, "new work after done")


def case_ledger_plan_change_must_be_explicit():
    with _Proj() as p:
        p.init("delta-tests")
        _code(p.run("add", "--rule", "theta-docs", "--source", "c3"), 3, "add without origin")
        _code(p.run("add", "--rule", "theta-docs", "--source", "c3", "--in-plan", "--plan-change-approved"), 3,
              "add with both origins")
        _code(p.run("add", "--rule", "theta-docs", "--source", "c3", "--plan-change-approved"), 0, "approved change")
        assert p.item("L2")["in_plan"] is False and p.item("L2")["source"] == "c3"
        _code(p.run("set", "--item", "L1", "--status", "dropped", "--reason", "out-of-scope"), 1,
              "drop without plan change")
        _code(p.run("set", "--item", "L1", "--status", "dropped", "--reason", "out-of-scope",
                    "--plan-change-approved"), 0, "drop with plan change")


def case_ledger_status_moves():
    with _Proj() as p:
        p.init("gamma-ui")
        _code(p.run("set", "--item", "L1", "--status", "done", "--evidence", "a.png"), 1, "open → done")
        _code(p.run("set", "--item", "L1", "--status", "in-progress"), 0, "open → in-progress")
        _code(p.run("set", "--item", "L1", "--status", "done"), 1, "done without evidence")
        _code(p.run("set", "--item", "L1", "--status", "conditionally-complete"), 1, "partial without reason")
        _code(p.run("set", "--item", "L1", "--status", "conditionally-complete", "--reason", "no-preview",
                    "--evidence", "after-1.png"), 0, "partial with reason")
        _code(p.run("set", "--item", "L1", "--status", "in-progress"), 0, "retry")
        assert p.item("L1")["reason"] is None and p.item("L1")["evidence"] == ["after-1.png"]
        _code(p.run("set", "--item", "L1", "--status", "done", "--reason", "other", "--evidence", "x.png"), 1,
              "done with a reason")
        _code(p.run("set", "--item", "L1", "--status", "done", "--evidence", "after-2.png"), 0, "done")
        assert p.item("L1")["evidence"] == ["after-1.png", "after-2.png"]
        for s in ("in-progress", "open", "incomplete"):
            _code(p.run("set", "--item", "L1", "--status", s, "--reason", "other"), 1, f"done → {s}")
        _code(p.run("set", "--item", "L9", "--status", "in-progress"), 3, "unknown item")


def case_ledger_stores_no_content():
    with _Proj() as p:
        p.init("theta-docs")
        p.run("set", "--item", "L1", "--status", "in-progress")
        for bad in ("/Users/x/secret.png", "../outside.png", "a/../../b", "~/x.png", "C:\\x.png",
                    "has space.png", ".hidden", "a" * 161, "x;rm -rf .png"):
            _code(p.run("set", "--item", "L1", "--status", "done", "--evidence", bad), 1, f"evidence {bad!r}")
        _code(p.run("set", "--item", "L1", "--status", "incomplete", "--reason", "the patient table was empty"), 3,
              "free-text reason")
        keys = set(p.item("L1"))
        assert keys == {"id", "rule", "role", "status", "source", "in_plan", "evidence", "reason", "created",
                        "updated"}, keys


def case_ledger_bad_input_is_one_line():
    with _Proj() as p:
        _code(p.run("show"), 3, "show without ledger")
        r = _sp.run([sys.executable, str(LEDGER), "show", "--task", "seven", "--repo", str(p.dir)],
                    capture_output=True, text=True)
        _code(r, 3, "bad task id")
        assert len(r.stderr.strip().splitlines()) == 1 and "Traceback" not in r.stderr, r.stderr
        r = _sp.run([sys.executable, str(LEDGER), "frobnicate"], capture_output=True, text=True)
        _code(r, 3, "unknown command")


def case_ledger_write_is_atomic():
    sys.path.insert(0, str(ROOT / "plugins" / "core" / "scripts"))
    import uno_routing
    d = Path(_tempfile.mkdtemp(prefix="uno-atomic-"))
    try:
        target = d / "ledger.json"
        uno_routing.write_json_atomic(target, {"v": 1})
        real = uno_routing.os.replace

        def boom(*a):
            raise OSError("disk full")
        uno_routing.os.replace = boom
        try:
            uno_routing.write_json_atomic(target, {"v": 2})
            raise AssertionError("write should have failed")
        except OSError:
            pass
        finally:
            uno_routing.os.replace = real
        assert _json.loads(target.read_text()) == {"v": 1}, "old ledger must survive a failed write"
        assert [f.name for f in d.iterdir()] == ["ledger.json"], f"temp file left: {list(d.iterdir())}"
    finally:
        _shutil.rmtree(d, ignore_errors=True)


def case_ledger_show_sorted():
    with _Proj() as p:
        p.init("zeta-release", "alpha-spec", "iota-infra")
        for n in range(2):
            p.run("add", "--rule", "theta-docs" if n == 0 else "gamma-ui", "--source", "c2", "--in-plan")
        out = p.run("show").stdout.splitlines()
        assert [l.split()[0] for l in out] == ["L1", "L2", "L3", "L4", "L5"], out
        assert _json.loads(p.run("show", "--json").stdout)["items"][0]["id"] == "L1"


# ---------------------------------------------------------------- route cases (step 3: C1, C2)

sys.path.insert(0, str(ROOT / "plugins" / "core" / "scripts"))
import screen_plan as sp  # noqa: E402

ROUTE = ROOT / "plugins" / "core" / "scripts" / "route.py"
ALWAYS = {"delta-tests", "epsilon-security", "lambda-review"}  # every plan has steps and ends in a branch
BASE_FILES = ["src/main.rs", "src/app.py", "src/server/mod.rs", "src/cli/mod.rs", "src/auth/mod.py",
              "web/src/App.tsx", "web/src/Old.vue", "web/package.json", "README.md", "docs/index.md", "db/migrations/001.sql",
              "Dockerfile", ".github/workflows/old.yml", "infra/variables.tf"]

# H1: 12 fixture diffs → the rules they must route to (besides ALWAYS)
H1 = [
    ("react UI", ["web/src/components/Button.tsx"], {"gamma-ui", "theta-docs"}),
    ("vue + css", ["web/src/Page.vue", "web/src/page.css"], {"gamma-ui", "theta-docs"}),
    ("sql migration", ["db/migrations/002_add_col.sql"], {"kappa-migration"}),
    ("orm model", ["src/models/user.py"], {"kappa-migration"}),
    ("dockerfile", ["Dockerfile.dev"], {"iota-infra"}),
    ("github workflow", [".github/workflows/ci.yml"], {"iota-infra"}),
    ("terraform", ["infra/main.tf"], {"iota-infra"}),
    ("readme + docs", ["README.md", "docs/guide.md"], {"theta-docs"}),
    ("auth module", ["src/auth/login.py"], {"epsilon-security", "mu-code"}),
    ("dependency bump", ["web/package.json"], {"epsilon-security", "mu-code"}),
    ("cli flag", ["src/cli/args.rs"], {"theta-docs", "mu-code"}),
    ("service source only", ["src/server/handler.rs"], {"mu-code"}),
]


class _Repo(_Proj):
    """A throwaway git repo holding BASE_FILES in one commit."""

    def __enter__(self):
        super().__enter__()
        self.git("init", "-q", "-b", "main")
        for f in BASE_FILES:
            self.write(f)
        self.base = self.commit("base")
        return self

    def git(self, *args):
        r = _sp.run(["git", "-C", str(self.dir), "-c", "user.name=t", "-c", "user.email=t" + "@" + "t.invalid", *args],
                    capture_output=True, text=True)
        assert r.returncode == 0, r.stderr
        return r.stdout.strip()

    def write(self, f, text="x\n"):
        p = self.dir / f
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text)

    def commit(self, msg, *files):
        for f in files:
            self.write(f, f"{msg}\n")
        self.git("add", "--", *files) if files else self.git("add", "-A")
        self.git("commit", "-q", "-m", msg)
        return self.git("rev-parse", "HEAD")

    def plan(self, files, ui="none", head="- Critical: no", scenarios="none: internal", steps="", screen="none — internal"):
        rows = "\n".join(f"| `{f}` | free | change |" for f in files)
        p = self.dir / ".uno" / "plans" / "T7.md"
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(f"# Plan T7\n\n{head}\n\n## Goal and acceptance check\nx\n\n## Scenarios\n{scenarios}\n\n## Screen steps\n{steps}\n\n"
                     f"## UI design (Gamma)\n{ui}\n\n## Files to change\n| File | Zone | What changes |\n|---|---|---|\n{rows}\n\n"
                     f"## Steps\n1. x\n\n## Verification\n- On screen: {screen}\n", encoding="utf-8")
        self.approve(p)
        return str(p)

    def approve(self, p):
        sys.path.insert(0, str(ROOT / "plugins" / "core" / "hooks"))
        import guard_plan
        t = p.read_text(encoding="utf-8")
        p.write_text(t + f"\nApproved-by: owner 2026-01-02 sha256:{guard_plan.plan_hash(t)}\n", encoding="utf-8")

    def route(self, *args, code=0, env=None):
        r = _sp.run([sys.executable, str(ROUTE), *args, "--repo", str(self.dir)], capture_output=True, text=True,
                    env=env)
        assert "Traceback" not in r.stderr, r.stderr
        assert r.returncode == code, f"route {args}: exit {r.returncode}, want {code}; {r.stderr.strip()}"
        return _json.loads(r.stdout) if code == 0 else r

    def ledger(self, *args):
        if args and args[0] == "set":
            self.make_evidence(args)
        r = _sp.run([sys.executable, str(LEDGER), args[0], "--task", "T7", "--repo", str(self.dir), *args[1:]],
                    capture_output=True, text=True)
        assert r.returncode == 0, r.stderr
        return r


def _rules(out, key="dispatch"):
    return {d["rule"] for d in out[key]}


def case_route_h1_twelve_fixtures():
    with _Repo() as r:
        bad = []
        for name, files, want in H1:
            got = _rules(r.route("c1", "--plan", r.plan(files)))
            if got != want | ALWAYS:
                bad.append(f"{name}: got {sorted(got)}, want {sorted(want | ALWAYS)}")
        assert not bad, "; ".join(bad)


def case_route_c1_request_and_new_module():
    with _Repo() as r:
        assert _rules(r.route("c1", "--request")) == {"alpha-spec", "beta-evidence"}
        out = r.route("c1", "--plan", r.plan(["worker/main.go"]))
        assert {"lambda-adr", "mu-code"} <= _rules(out), out          # new folder + new language
        assert "lambda-adr" in _rules(r.route("c1", "--plan", r.plan(["src/tools/Cargo.toml"])))  # new manifest
        assert "lambda-adr" not in _rules(r.route("c1", "--plan", r.plan(["src/server/x.rs"])))


def case_route_c1_ui_section():
    with _Repo() as r:
        assert "gamma-ui" not in _rules(r.route("c1", "--plan", r.plan(["src/server/x.rs"], ui="none")))
        assert "gamma-ui" not in _rules(r.route("c1", "--plan", r.plan(["src/server/x.rs"],
                                                                        ui="<paste Gamma's DESIGN PROPOSAL here:\nmore>")))
        assert "gamma-ui" in _rules(r.route("c1", "--plan", r.plan(["src/server/x.rs"], ui="Intent: a status badge")))


def case_route_output_is_stable_and_has_no_file_names():
    with _Repo() as r:
        plan = r.plan(["src/auth/secret_case_name.py", "web/src/App.tsx"])
        one = r.route("c1", "--plan", plan)
        assert one == r.route("c1", "--plan", plan), "same input must give the same output"
        text = _json.dumps(one)
        assert "secret_case_name" not in text and "App.tsx" not in text, "route output must not list files"


def case_route_c2_skips_active_items_h8():
    with _Repo() as r:
        c1 = r.dir / "c1.json"
        c1.write_text(_json.dumps(r.route("c1", "--plan", r.plan(["src/server/handler.rs"]))))
        r.ledger("init", "--from-route", str(c1))
        r.commit("step 1", "src/server/handler.rs")
        first = r.route("c2", "--since", r.base, "--task", "T7")
        assert first["dispatch"] == [] and _rules(first, "skip") == {"mu-code", "delta-tests"}, first
        assert first == r.route("c2", "--since", r.base, "--task", "T7"), "rerun must not change anything"
        ids = {i["rule"]: i["id"] for i in _json.loads(r.ledger("show", "--json").stdout)["items"]}
        r.ledger("set", "--item", ids["delta-tests"], "--status", "in-progress")
        r.ledger("set", "--item", ids["delta-tests"], "--status", "done", "--evidence", "delta-verify-1.txt")
        again = r.route("c2", "--since", r.base, "--task", "T7")
        assert _rules(again) == {"delta-tests"}, again                     # next step's review, in plan
        r.ledger("add", "--rule", "delta-tests", "--source", "c2", "--in-plan")
        assert r.route("c2", "--since", r.base, "--task", "T7")["dispatch"] == [], "dispatched twice"


def case_route_c2_out_of_plan_is_plan_change():
    with _Repo() as r:
        c1 = r.dir / "c1.json"
        c1.write_text(_json.dumps(r.route("c1", "--plan", r.plan(["src/server/handler.rs"]))))
        r.ledger("init", "--from-route", str(c1))
        r.commit("step 1", "src/server/handler.rs", "Dockerfile")
        out = r.route("c2", "--since", r.base, "--task", "T7")
        assert _rules(out, "plan_change") == {"iota-infra"} and "iota-infra" not in _rules(out), out


def case_route_project_override_is_add_only():
    with _Repo() as r:
        plan = r.plan(["web/views/home.html"])
        assert "gamma-ui" not in _rules(r.route("c1", "--plan", plan))
        o = r.dir / ".uno" / "responsibilities.yaml"
        o.write_text('version: 1\nadd:\n  gamma-ui: ["web/views/**"]\n')
        assert "gamma-ui" in _rules(r.route("c1", "--plan", plan))
        for bad in ('version: 1\nremove: ["epsilon-security"]\n',
                    'version: 1\nadd:\n  nu-review: ["**"]\n',
                    'version: 1\nadd:\n  gamma-ui: [**/x]\n',
                    'version: 1\nadd:\n  gamma-ui: "web/**"\n'):
            o.write_text(bad)
            r.route("c1", "--plan", plan, code=3)


def case_route_bad_input():
    with _Repo() as r:
        r.route("c1", "--plan", str(r.dir / "missing.md"), code=3)
        r.route("c2", "--since", r.base, "--task", "T7", code=3)            # no ledger yet
        r.route("c2", "--since", "--output=x", "--task", "T7", code=3)
        r.route("c2", "--since", "deadbeef", "--task", "T7", code=3)
        r.route("c9", code=3)
        r.route("c1", "--request", "--task", "seven", code=3)
    with _Proj() as p:  # not a git repo
        rr = _sp.run([sys.executable, str(ROUTE), "c1", "--request", "--repo", str(p.dir)], capture_output=True,
                     text=True)
        assert rr.returncode == 3 and len(rr.stderr.strip().splitlines()) == 1, rr.stderr


def case_route_without_pyyaml():
    with _Repo() as r:
        fake = r.dir / "fakeyaml"
        fake.mkdir()
        (fake / "yaml.py").write_text("raise ImportError('no yaml here')\n")
        import os as _os
        env = {**_os.environ, "PYTHONPATH": str(fake)}
        out = r.route("c1", "--request", code=3, env=env)
        assert "PyYAML not installed: python3 -m pip install --user pyyaml" in out.stderr, out.stderr


def case_glob_rules():
    sys.path.insert(0, str(ROOT / "plugins" / "core" / "scripts"))
    from route import matches
    yes = [("*.sql", "db/v2/001.sql"), ("docs/**", "docs/a/b.md"), ("**/auth/**", "src/auth/x.py"),
           ("**/auth/**", "auth/x.py"), ("**", "a/b/c"), ("Dockerfile*", "svc/Dockerfile.dev"),
           (".github/workflows/**", ".github/workflows/ci.yml"), ("**/schema.*", "schema.prisma")]
    no = [("docs/**", "src/docs/x.md"), ("*.sql", "db/x.sqlite"), ("**/auth/**", "src/oauth.py"),
          ("migrations/**", "db/migrations/1.sql"), ("*.tsx", "a.tsx.bak")]
    bad = [f"{p} should match {f}" for p, f in yes if not matches(p, f)]
    bad += [f"{p} should not match {f}" for p, f in no if matches(p, f)]
    assert not bad, "; ".join(bad)


# ---------------------------------------------------------------- route cases (step 4: C3, C4)

def _started(r, files=("src/server/handler.rs",)):
    """Repo + ledger from C1 for `files`; returns {rule: item id}."""
    c1 = r.dir / "c1.json"
    c1.write_text(_json.dumps(r.route("c1", "--plan", r.plan(list(files)))))
    r.ledger("init", "--from-route", str(c1))
    return {i["rule"]: i["id"] for i in _json.loads(r.ledger("show", "--json").stdout)["items"]}


def _handoff(r, *lines, header=True):
    f = r.dir / "handoff.txt"
    f.write_text("SUMMARY\nok\n" + ("HANDOFF\n" if header else "") + "\n".join(lines) + "\nDELIVERABLES\n- L1 — done — x\n")
    return str(f)


def _finish(r, iid, *extra):
    r.ledger("set", "--item", iid, "--status", "in-progress")
    r.ledger("set", "--item", iid, *(extra or ("--status", "done", "--evidence", "verify-ok.txt")))


def case_route_c3_handoff():
    with _Repo() as r:
        ids = _started(r)
        out = r.route("c3", "--task", "T7", "--handoff", _handoff(
            r, "- Theta — new flag needs a user guide line — src/cli/secret_flag.rs:12 — in-plan: no"))
        assert _rules(out, "plan_change") == {"theta-docs"} and not out["dispatch"], out
        assert "secret_flag" not in _json.dumps(out) and "user guide" not in _json.dumps(out), "c3 leaked text"
        # says in-plan, but the plan has no item: still the owner's call
        out = r.route("c3", "--task", "T7", "--handoff", _handoff(r, "- Kappa — index — db:1 — in-plan: yes"))
        assert _rules(out, "plan_change") == {"kappa-migration"}, out
        # in plan and active → skip; in plan and done → dispatch
        out = r.route("c3", "--task", "T7", "--handoff", _handoff(r, "- test-writer — cover x — a:1 — in-plan: yes"))
        assert _rules(out, "skip") == {"delta-tests"}, out
        _finish(r, ids["delta-tests"])
        out = r.route("c3", "--task", "T7", "--handoff", _handoff(r, "- Delta — cover x — a:1 — in-plan: yes"))
        assert _rules(out) == {"delta-tests"}, out
        # in plan but the member says no → owner decides
        out = r.route("c3", "--task", "T7", "--handoff", _handoff(r, "- Delta — cover x — a:1 — in-plan: no"))
        assert _rules(out, "plan_change") == {"delta-tests"} and not out["dispatch"], out
        # no HANDOFF block → nothing to do
        out = r.route("c3", "--task", "T7", "--handoff", _handoff(r, header=False))
        assert not (out["dispatch"] or out["skip"] or out["plan_change"]), out


def case_route_c3_bad_lines():
    with _Repo() as r:
        _started(r)
        for line in ("- Lambda — adr? — a:1 — in-plan: no",        # two rules: ambiguous
                     "- Uno — commit — a:1 — in-plan: yes",         # Uno owns nothing
                     "- Nu — review — a:1 — in-plan: yes",          # not a member
                     "- Theta: docs please"):                       # wrong shape
            r.route("c3", "--task", "T7", "--handoff", _handoff(r, line), code=3)
        assert _rules(r.route("c3", "--task", "T7", "--handoff",
                              _handoff(r, "- lambda-adr — new crate — a:1 — in-plan: no")), "plan_change") == {"lambda-adr"}
        r.route("c3", "--task", "T7", "--handoff", str(r.dir / "missing.txt"), code=3)


def _c4(r, code):
    res = _sp.run([sys.executable, str(ROUTE), "c4", "--base", r.base, "--task", "T7", "--repo", str(r.dir)],
                  capture_output=True, text=True)
    assert "Traceback" not in res.stderr, res.stderr
    assert res.returncode == code, f"c4 exit {res.returncode}, want {code}; {res.stderr.strip()} {res.stdout[-400:]}"
    return _json.loads(res.stdout)["close"]


def case_route_c4_close_codes():
    with _Repo() as r:
        ids = _started(r)
        r.commit("step 1", "src/server/handler.rs")
        close = _c4(r, 1)                                                  # everything still open
        assert close["result"] == "blocked" and len(close["blocked"]) == len(ids), close
        for rid, iid in ids.items():
            _finish(r, iid)
        close = _c4(r, 0)
        assert close["result"] == "pass" and sorted(close["done"]) == sorted(ids.values()), close
    with _Repo() as r:
        ids = _started(r)
        r.commit("step 1", "src/server/handler.rs")
        for rid, iid in ids.items():
            if rid == "epsilon-security":
                _finish(r, iid, "--status", "incomplete", "--reason", "owner-skipped")
            else:
                _finish(r, iid)
        close = _c4(r, 2)
        assert close["result"] == "pass-with-reasons" and close["partial"] == [
            {"item": ids["epsilon-security"], "rule": "epsilon-security", "status": "incomplete",
             "reason": "owner-skipped"}], close


def case_route_c4_missing_and_optional():
    with _Repo() as r:
        ids = _started(r)
        r.ledger("add", "--rule", "beta-evidence", "--source", "c2", "--in-plan")   # optional, left open
        for iid in ids.values():
            _finish(r, iid)
        r.commit("step 1", "src/server/handler.rs", "Dockerfile")                   # iota never planned
        close = _c4(r, 1)
        assert close["blocked"] == [{"item": None, "rule": "iota-infra", "reason": "required but not in the ledger"}], close
        assert len(close["optional_open"]) == 1, close
        r.ledger("add", "--rule", "iota-infra", "--source", "c4", "--plan-change-approved")
        new = {i["rule"]: i["id"] for i in _json.loads(r.ledger("show", "--json").stdout)["items"]}["iota-infra"]
        r.ledger("set", "--item", new, "--status", "dropped", "--reason", "out-of-scope", "--plan-change-approved")
        close = _c4(r, 1)                                         # dropped does not count as covered
        assert [b["rule"] for b in close["blocked"]] == ["iota-infra"], close
    with _Repo() as r:
        ids = _started(r)
        r.commit("step 1", "src/server/handler.rs")
        for iid in ids.values():
            _finish(r, iid)
        r.route("c4", "--base", "--x", "--task", "T7", code=3)
        r.route("c4", "--base", r.base, code=3)                                    # no --task



def case_route_c4_hand_edited_ledger_without_reason():
    """ledger.py never writes this, but a hand edit could: C4 must still block."""
    with _Repo() as r:
        ids = _started(r)
        r.commit("step 1", "src/server/handler.rs")
        for iid in ids.values():
            _finish(r, iid)
        f = r.dir / ".uno" / "tasks" / "T7" / "ledger.json"
        d = _json.loads(f.read_text())
        d["items"][0].update(status="incomplete", reason=None)
        f.write_text(_json.dumps(d))
        close = _c4(r, 1)
        assert close["blocked"][0]["reason"] == "incomplete without a reason", close



def case_route_ui_section_none_variants():
    with _Repo() as r:
        for ui in ("none", "none.", "None", "none (CLI, no screens)", "None — command line only"):
            assert "gamma-ui" not in _rules(r.route("c1", "--plan", r.plan(["src/server/x.rs"], ui=ui))), ui
        assert "gamma-ui" in _rules(r.route("c1", "--plan", r.plan(["src/server/x.rs"],
                                                                    ui="Intent: none of the old colours stay")))


# ---------------------------------------------------------------- scenarios and screen tests (v0.5.59)

ROWS = """### User side
| # | Who is doing what | What happens | They must see | Source | Tested by |
|---|---|---|---|---|---|
| U1 | staff on patient A | opens B | only B | bug T3 | screen |
| U2 | staff asks | the AI is slow | a wait sign | assumed | {u2} |

### System side
| # | Where | What can go wrong | Must hold | Can cause | Tested by |
|---|---|---|---|---|---|
| S1 | src/a.ts:3 | old patient in cache | not sent | U1 | code |
"""
FLOW = '### switch (U1)\n1. open /\n2. expect text "B"\n'
GUARD = "\n\n## Invariants\n- I1: the HN sent is the HN shown — guard: src/a.ts:3 — test: src/a.test.ts"
SAFE = "\n\n## Safe because\n- Fact: the chat is cleared before the first request — seen: src/a.ts:3\n- Proof: open link A, then B; the first request has a new thread_id"


def _why(r, **plan):
    return r.route("c1", "--plan", r.plan(["src/server/x.rs"], **plan), code=3).stderr


def case_c1_asks_for_scenarios_and_a_screen_level():
    good = {"scenarios": ROWS.format(u2="code"), "steps": FLOW, "screen": "steps"}
    with _Repo() as r:
        assert "mu-code" in _rules(r.route("c1", "--plan", r.plan(["src/server/x.rs"], **good)))
        assert "Critical" in _why(r, **{**good, "head": ""})
        assert "On screen" in _why(r, **{**good, "screen": "all of it"})
        assert "reason" in _why(r, **{**good, "screen": "by-hand"})
        assert "Screen steps" in _why(r, **{**good, "steps": "", "scenarios": "none: x"})
        assert "U1" in _why(r, **{**good, "steps": FLOW.replace("U1", "U2")})
        err = _why(r, **{**good, "steps": FLOW.replace("open /", "open x"), "head": ""})
        assert "path" in err and "Critical" in err, "every problem at once: " + err
        assert "Invariants" in _why(r, **{**good, "head": "- Critical: yes — patient choice"})
        r.route("c1", "--plan", r.plan(["src/server/x.rs"], **{**good, "head": "- Critical: yes — patient choice" + GUARD + SAFE}))
        assert "steps" in _why(r, **{**good, "screen": "smoke"}), "a screen scenario needs level steps"
        p = r.dir / ".uno" / "plans" / "T7.md"
        r.plan(["src/server/x.rs"], **good)
        p.write_text(p.read_text().replace("- On screen: steps", "tests only"))
        assert "On screen" in r.route("c1", "--plan", str(p), code=3).stderr


def _done(r, **plan):
    """A repo where every ledger item is done; the plan as given."""
    ids = _started(r)
    r.commit("step 1", "src/server/handler.rs")
    for iid in ids.values():
        _finish(r, iid)
    r.plan(["src/server/handler.rs"], **plan)


def _screen(r, commit=None, **parts):
    p = r.dir / ".uno" / "evidence" / "T7" / "screen.json"
    p.parent.mkdir(parents=True, exist_ok=True)
    commit = commit or r.git("rev-parse", "HEAD")
    doc = {"version": 1}
    for part, res in parts.items():
        doc[part] = {"result": res, "reason": None if res in ("pass", "fail") else "no-browser", "commit": commit}
        if part == "steps":
            doc[part]["flows"] = [{"name": "switch", "scenarios": ["U1"], "result": res if res == "fail" else "pass"}]
            doc[part]["steps"] = sp.steps_hash(sp.parse_flows((r.dir / ".uno" / "plans" / "T7.md").read_text(encoding="utf-8")))
    p.write_text(_json.dumps(doc))


def _verify(r, text, name="delta-verify.md", commit=None):
    text = f"COMMIT: {(commit or r.git('rev-parse', 'HEAD'))[:9]}\n" + ("" if "CODE:" in text or name != "delta-verify.md" else "CODE: PASS — 9 passed\n") + \
        ("" if "SAFE:" in text or name != "delta-verify.md" else "SAFE: PASS — ran it\n") + text
    p = r.dir / ".uno" / "evidence" / "T7" / name
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(text)


def case_c4_reads_the_smoke_result():
    with _Repo() as r:
        _done(r, screen="smoke")
        close = _c4(r, 2)
        assert (close["screen"]["result"], close["screen"]["why"]) == ("not-done", "smoke: never run"), close
        assert {"item": None, "rule": "screen", "status": "not-done", "reason": "smoke: never run"} in close["partial"], close
        _screen(r, smoke="pass")
        assert _c4(r, 0)["screen"] == {"level": "smoke", "result": "pass", "why": ""}
        _screen(r, smoke="fail")
        close = _c4(r, 1)
        assert close["screen"]["result"] == "fail" and close["blocked"][0]["rule"] == "screen", close
        _screen(r, smoke="not-done")
        assert _c4(r, 2)["screen"]["why"] == "smoke: no-browser"
        _screen(r, smoke="pass")
        r.commit("fix after the test", "src/server/handler.rs")
        assert _c4(r, 2)["screen"]["why"] == "smoke: tested on another commit"
        (r.dir / ".uno" / "evidence" / "T7" / "screen.json").write_text("{nope")
        assert _c4(r, 2)["screen"]["result"] == "not-done"


def case_c4_none_by_hand_and_undeclared():
    with _Repo() as r:
        _done(r)
        assert _c4(r, 0)["screen"]["result"] == "not-needed"
        r.plan(["src/server/handler.rs"], screen="by-hand — iOS app")
        close = _c4(r, 2)
        assert close["screen"] == {"level": "by-hand", "result": "by-hand", "why": "iOS app"}, close
        p = r.dir / ".uno" / "plans" / "T7.md"
        p.write_text("# Plan T7\n\n## Verification\nnpm test\n")                       # approved before v0.5.59
        r.approve(p)
        assert _c4(r, 2)["screen"]["result"] == "undeclared"
        p.write_text("# Plan T7\n\n## Verification\n- On screen: whatever\n")
        r.approve(p)
        assert _c4(r, 2)["screen"]["result"] == "undeclared"
        p.unlink()
        assert _c4(r, 2)["screen"]["result"] == "undeclared"


def case_c4_steps_need_both_parts_and_every_flow():
    good = {"scenarios": ROWS.format(u2="code"), "steps": FLOW, "screen": "steps"}
    with _Repo() as r:
        _done(r, **good)
        _verify(r, "CODE: PASS\n- U1: PASS\n- U2: PASS\n- S1: PASS — src/a.test.ts\n")
        _screen(r, steps="pass")
        assert _c4(r, 2)["screen"]["why"] == "smoke: never run"
        _screen(r, smoke="pass", steps="pass")
        close = _c4(r, 0)
        assert close["screen"]["result"] == "pass" and close["scenarios"] == {"U1": "pass", "U2": "pass", "S1": "pass"}, close
        r.plan(["src/server/handler.rs"], **{**good, "steps": FLOW + FLOW.replace("switch", "again")})
        assert _c4(r, 2)["screen"]["why"] == "steps: the plan's steps changed after the test"


def case_c4_scenarios_one_by_one():
    good = {"scenarios": ROWS.format(u2="hand — needs the real AI"), "steps": FLOW, "screen": "steps"}
    with _Repo() as r:
        _done(r, **good)
        _screen(r, smoke="pass", steps="pass")
        close = _c4(r, 2)
        assert close["scenarios"] == {"U1": "not-done", "U2": "not-done", "S1": "not-done"}, close
        _verify(r, "U1: PASS\nU2: PASS\nS1: PASS\n")
        close = _c4(r, 2)
        assert close["scenarios"]["U2"] == "not-done", "a hand check counts only from the owner"
        assert {"item": None, "rule": "scenario:U2", "status": "not-done", "reason": "hand check not reported for this commit"} in close["partial"], close
        _verify(r, "- U2: PASS — owner, 2026-12-24\n", "hand-checks.md")
        assert _c4(r, 0)["scenarios"]["U2"] == "pass"
        _verify(r, "U1: PASS\nS1: FAIL — still sent\n")
        close = _c4(r, 1)
        assert "scenario:S1" in [b["rule"] for b in close["blocked"]], close
        _verify(r, "U1: PASS\nS1: PASS\n")
        _screen(r, smoke="pass", steps="not-done")
        assert _c4(r, 2)["scenarios"]["U1"] == "not-done", "the script's result wins over the report"


def case_c4_critical_needs_the_mutation_report():
    good = {"scenarios": ROWS.format(u2="code"), "steps": FLOW, "screen": "steps", "head": "- Critical: yes — patient choice" + GUARD + SAFE}
    with _Repo() as r:
        _done(r, **good)
        _screen(r, smoke="pass", steps="pass")
        _verify(r, "U1: PASS\nU2: PASS\nS1: PASS\n")
        assert "invariant:I1" in [b["rule"] for b in _c4(r, 1)["blocked"]]
        _verify(r, "- I1: MISSED\n", "delta-mutation.md")
        assert "invariant:I1" in [b["rule"] for b in _c4(r, 1)["blocked"]]
        _verify(r, "- I1: CAUGHT — src/a.test.ts fails without the guard\n", "delta-mutation.md")
        assert _c4(r, 0)["result"] == "pass"


def _critical(r):
    good = {"scenarios": ROWS.format(u2="code"), "steps": FLOW, "screen": "steps", "head": "- Critical: yes — patient choice" + GUARD + SAFE}
    _done(r, **good)
    _screen(r, smoke="pass", steps="pass")
    _verify(r, "U1: PASS\nU2: PASS\nS1: PASS\n")
    _verify(r, "- I1: CAUGHT\n", "delta-mutation.md")
    assert _c4(r, 0)["result"] == "pass"
    return r.dir / ".uno" / "plans" / "T7.md"


def case_c4_reads_only_the_approved_plan():
    with _Repo() as r:
        p = _critical(r)
        p.write_text(p.read_text(encoding="utf-8").replace("- On screen: steps", "- On screen: none — not needed"), encoding="utf-8")
        assert "plan" in [b["rule"] for b in _c4(r, 1)["blocked"]]


def case_c4_an_unreadable_plan_blocks():
    with _Repo() as r:
        p = _critical(r)
        p.write_text(p.read_text(encoding="utf-8").replace("bug T3", "bug report"), encoding="utf-8")
        r.approve(p)
        assert "plan" in [b["rule"] for b in _c4(r, 1)["blocked"]], "one bad row must not switch every check off"


def case_c4_only_a_plain_pass_counts():
    with _Repo() as r:
        _critical(r)
        for text in ("U1: PASS | FAIL | NOT DONE — <reason>\nU2: PASS\nS1: PASS\n", "U1: PASS\nU2: PASS\nS1: PASS\nU1: FAILED again\n",
                     "U1: PASSED?\nU2: PASS\nS1: PASS\n"):
            _verify(r, text)
            assert _c4(r, 2)["scenarios"]["U1"] == "not-done", text
        _verify(r, "CODE: FAIL — 1 failed\nU1: PASS\nU2: PASS\nS1: PASS\n")
        assert "code" in [b["rule"] for b in _c4(r, 1)["blocked"]]
        _verify(r, "CODE: PASS — 9 passed\n- **U1**: PASS — src/a.test.ts\n- `U2`: PASS (flow)\nS1: PASS\n")
        assert _c4(r, 0)["result"] == "pass"
        _verify(r, "- I1: CAUGHT | MISSED\n", "delta-mutation.md")
        assert "invariant:I1" in [b["rule"] for b in _c4(r, 1)["blocked"]]


def case_c4_reports_belong_to_a_commit():
    with _Repo() as r:
        _critical(r)
        _verify(r, "U1: PASS\nU2: PASS\nS1: PASS\n", commit="0123456789")
        close = _c4(r, 1)
        assert set(close["scenarios"].values()) == {"not-done"} and [b["rule"] for b in close["blocked"]] == ["safe"], close
        _verify(r, "U1: PASS\nU2: PASS\nS1: PASS\n")
        _verify(r, "- I1: CAUGHT\n", "delta-mutation.md", commit="0123456789")
        assert "invariant:I1" in [b["rule"] for b in _c4(r, 1)["blocked"]]


def case_c4_same_name_other_steps_and_bad_files():
    with _Repo() as r:
        p = _critical(r)
        p.write_text(p.read_text(encoding="utf-8").replace('expect text "B"', 'expect text "C"'), encoding="utf-8")
        r.approve(p)
        assert _c4(r, 2)["screen"]["why"] == "steps: the plan's steps changed after the test"
    with _Repo() as r:
        _critical(r)
        f = r.dir / ".uno" / "evidence" / "T7" / "screen.json"
        doc = _json.loads(f.read_text())
        doc["steps"]["flows"][0]["result"] = "fail"
        f.write_text(_json.dumps(doc))
        assert _c4(r, 1)["screen"]["result"] == "fail", "a failed flow inside a pass"
        for flows in (5, [5], [{"name": []}], None):
            doc["steps"]["flows"] = flows
            f.write_text(_json.dumps(doc))
            assert _c4(r, 2)["screen"]["result"] == "not-done", flows
        doc["steps"].update(flows=[{"name": "switch", "result": "pass"}], failed_before=True)
        f.write_text(_json.dumps(doc))
        close = _c4(r, 2)
        assert close["screen"]["result"] == "flaky" and close["scenarios"]["U1"] == "pass", close


def case_ledger_hand_check_reason():
    with _Repo() as r:
        ids = _started(r)
        _finish(r, ids["epsilon-security"], "--status", "conditionally-complete", "--reason", "needs-hand-check")


def case_ledger_evidence_must_exist():
    with _Proj() as p:
        p.init("iota-infra", "epsilon-security", "mu-code")
        for item in ("L1", "L2", "L3"):
            p.run("set", "--item", item, "--status", "in-progress")
        _code(p.run("set", "--item", "L2", "--status", "done", "--evidence", "missing.txt", make_evidence=False), 1,
              "missing evidence")
        (p.dir / "src").mkdir()
        (p.dir / "src" / "a.py").write_text("x\n")
        _code(p.run("set", "--item", "L3", "--status", "done", "--evidence", "src/a.py", make_evidence=False), 0,
              "repo file as evidence")
        _code(p.run("set", "--item", "L1", "--status", "done", "--evidence", "reply", make_evidence=False), 0,
              "reply as evidence")


def case_ledger_delta_closes_at_verify():
    with _Proj() as p:
        p.init("delta-tests")
        p.run("set", "--item", "L1", "--status", "in-progress")
        _code(p.run("set", "--item", "L1", "--status", "done", "--evidence", "delta-tests-step1.md"), 1, "done before verify")
        _code(p.run("set", "--item", "L1", "--status", "conditionally-complete", "--reason", "other"), 1,
              "partial before verify")
        _code(p.run("set", "--item", "L1", "--status", "done", "--evidence", "delta-verify.md"), 0, "done with verify")
    with _Proj() as p:
        p.init("delta-tests")
        p.run("set", "--item", "L1", "--status", "in-progress")
        _code(p.run("set", "--item", "L1", "--status", "incomplete", "--reason", "owner-skipped"), 0, "owner skipped")



def case_route_c2_skips_done_unless_per_step_and_c4_only_checks():
    with _Repo() as r:
        ids = _started(r)
        r.commit("step 1", "src/server/handler.rs")
        _finish(r, ids["mu-code"], "--status", "done", "--evidence", "mu-step1.md")
        _finish(r, ids["delta-tests"], "--status", "done", "--evidence", "delta-verify.md")
        out = r.route("c2", "--since", r.base, "--task", "T7")
        assert _rules(out) == {"delta-tests"}, out                      # per-step: Delta again
        assert {d["rule"]: d["reason"] for d in out["skip"]}["mu-code"] == "already done", out
        for iid in (ids["epsilon-security"], ids["lambda-review"]):
            _finish(r, iid)
        res = _sp.run([sys.executable, str(ROUTE), "c4", "--base", r.base, "--task", "T7", "--repo", str(r.dir)],
                      capture_output=True, text=True)
        c4 = _json.loads(res.stdout)
        assert c4["dispatch"] == [] and res.returncode == 0, c4
        assert all(s["reason"] == "close check only" for s in c4["skip"]), c4


def case_route_dropped_items_are_not_raised_again():
    """v0.5.35: a rule whose ledger items are all dropped is skipped at C2-C4; C1 still lists it."""
    sys.path.insert(0, str(ROOT / "plugins" / "core" / "scripts"))
    import route
    rules = {"lambda-adr": {"member": "Lambda", "required_at_close": False},
             "theta-docs": {"member": "Theta", "required_at_close": True}}
    hits = {"lambda-adr": ["new-module"], "theta-docs": ["docs/**"]}
    ledger = {"items": [{"id": "L4", "rule": "lambda-adr", "status": "dropped", "reason": "out-of-scope"},
                        {"id": "L7", "rule": "theta-docs", "status": "dropped", "reason": "out-of-scope"},
                        {"id": "L8", "rule": "theta-docs", "status": "open", "reason": None}]}
    for cp in ("c2", "c3", "c4"):
        out = route.decide(cp, "T1", rules, hits, ledger)
        skip = {d["rule"]: d["reason"] for d in out["skip"]}
        assert skip.get("lambda-adr") == "dropped in the approved plan", (cp, out)
        assert not out["plan_change"], (cp, out)
        assert skip.get("theta-docs") == "already open", (cp, out)   # the open item still counts
    out = route.decide("c1", "T1", rules, hits, ledger)
    assert "lambda-adr" in {d["rule"] for d in out["dispatch"]}, out


def case_route_before_line_is_not_design():
    """v0.5.38: a UI design section with only none + BEFORE: none is empty; with design text it is filled."""
    import tempfile as _t
    sys.path.insert(0, str(ROOT / "plugins" / "core" / "scripts"))
    import route
    with _t.TemporaryDirectory() as tmp:
        p = Path(tmp, "plan.md")
        p.write_text("# Plan\n## UI design (Gamma)\nnone: no screen changes.\nBEFORE: none: no UI change.\n## Steps\n1. x\n")
        filled, _ = route.read_plan(p)
        assert not any(n.startswith("UI design") for n in filled), filled
        p.write_text("# Plan\n## UI design (Gamma)\n- Intent: match\nBEFORE: home-before-1280.png\n## Steps\n1. x\n")
        filled, _ = route.read_plan(p)
        assert any(n.startswith("UI design") for n in filled), filled


DOCS = {"head": "- Mode: docs · Tier: internal\n- Critical: no", "scenarios": "none: docs only", "screen": "none — docs only"}


def case_docs_mode_needs_only_theta_and_epsilon():
    """v0.5.64: documentation goes a shorter way, and only documentation."""
    with _Repo() as r:
        out = r.route("c1", "--plan", r.plan(["README.md", "docs/guide.md", "docs/assets/a.png", "notes/x.md"], **DOCS))
        assert _rules(out) == {"theta-docs", "epsilon-security"}, _rules(out)
        assert _rules(r.route("c1", "--plan", r.plan(["notes/x.md"], **DOCS))) == {"theta-docs", "epsilon-security"}, "any .md is Theta's"
        full = _rules(r.route("c1", "--plan", r.plan(["README.md"])))
        assert {"delta-tests", "lambda-review"} <= full, "without the mode nothing changed"
        no = lambda files, **kw: r.route("c1", "--plan", r.plan(files, **{**DOCS, **kw}), code=3).stderr
        for f in ("src/server/x.rs", "docs/site.js", "docs/conf.py", "package.json", "CLAUDE.md", "sub/AGENTS.md", "x/SKILL.md", ".github/x.md", ".claude/agents/a.md", "docs/a.mdx", "docs/a.svg"):
            assert "documentation only" in no(["README.md", f]), f
        assert "Files to change" in no([])
        assert "Critical" in no(["README.md"], head="- Mode: docs\n- Critical: yes — medicine doses" + GUARD)
        assert "On screen" in no(["README.md"], screen="smoke")
        assert "scenarios" in no(["README.md"], scenarios=ROWS.format(u2="code"), steps="")
        r.write(".uno/zones", "[forbidden]\nLEGAL.md\n[review]\ndocs/clinical/**\n")
        assert "zone" in no(["docs/clinical/dose.md"]) and "zone" in no(["LEGAL.md"])


def case_docs_mode_close():
    with _Repo() as r:
        p = r.plan(["README.md"], **DOCS)
        c1 = r.route("c1", "--plan", p, "--task", "T7")
        f = r.dir / ".uno" / "tasks" / "T7" / "c1.json"
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text(_json.dumps(c1))
        r.ledger("init", "--from-route", str(f))
        r.commit("docs", "README.md")
        c2 = r.route("c2", "--since", r.base, "--task", "T7")
        assert not c2["plan_change"] and _rules(c2) <= {"theta-docs"}, c2
        blocked = r.route("c4", "--base", r.base, "--task", "T7", code=1)
        assert "epsilon-security" in blocked.stdout, "Epsilon's verdict is still required"
        for i in _json.loads(r.ledger("show").stdout)["items"] if r.ledger("show").stdout.startswith("{") else [{"id": "L1"}, {"id": "L2"}]:
            r.ledger("set", "--item", i["id"], "--status", "in-progress")
            r.ledger("set", "--item", i["id"], "--status", "done", "--evidence", "reply")
        close = r.route("c4", "--base", r.base, "--task", "T7")["close"]
        assert close["result"] == "pass", close
        r.commit("sneaky", "src/server/x.rs")
        out = r.route("c4", "--base", r.base, "--task", "T7", code=1)
        why = " ".join(b["reason"] for b in _json.loads(out.stdout)["close"]["blocked"])
        assert "documentation only" in why and "required but not in the ledger" in why, why


def case_c1_a_critical_plan_says_why_it_is_safe():
    """v0.5.65"""
    good = {"scenarios": ROWS.format(u2="code"), "steps": FLOW, "screen": "steps"}
    head = "- Critical: yes — patient choice" + GUARD
    with _Repo() as r:
        why = lambda safe: _why(r, **good, head=head + safe)
        for safe in ("", "\n\n## Safe because\nnone", "\n\n## Safe because\n<!-- - Fact: x -->"):
            assert "Safe because" in why(safe), safe
        for safe in ("- Fact: x", "- Proof: x", "- Fact: <one fact>\n- Proof: run it", "- Fact:\n- Proof: run it"):
            assert "filled in" in why("\n\n## Safe because\n" + safe), safe
        r.route("c1", "--plan", r.plan(["src/server/x.rs"], **good, head=head + SAFE))
        r.route("c1", "--plan", r.plan(["src/server/x.rs"], **good))  # not critical: not asked for
        template = (ROOT / "plugins/core/skills/work/templates/plan.md").read_text(encoding="utf-8")
        import screen_plan
        assert screen_plan.parse_safe(template) is None, "the example in the template is a comment"


def case_c4_safe_because_must_be_proven():
    rules = lambda close, key: [b["rule"] for b in close[key]]
    with _Repo() as r:
        p = _critical(r)
        rest = "U1: PASS\nU2: PASS\nS1: PASS\n"
        for word in ("NOT DONE — no preview", "PASS | FAIL", "probably"):
            _verify(r, f"SAFE: {word}\n" + rest)
            assert "safe" in rules(_c4(r, 1), "blocked"), word
        _verify(r, "- SAFE: PASS — owner accepts it unproven, 2026-12-25\n", "hand-checks.md")
        close = _c4(r, 2)
        assert rules(close, "partial") == ["safe"], "passes with a reason, so the PR is careful"
        _verify(r, "SAFE: FAIL — B's request had A's thread_id\n" + rest)
        assert "safe" in rules(_c4(r, 1), "blocked"), "the owner's line never covers a fact that is not true"
        _verify(r, rest)
        assert _c4(r, 0)["result"] == "pass"
        _verify(r, "- SAFE: PASS — owner\n", "hand-checks.md", commit="0123456789")
        _verify(r, "SAFE: NOT DONE\n" + rest)
        assert "safe" in rules(_c4(r, 1), "blocked"), "accepted for another commit"
        # a plan approved before v0.5.65
        p.write_text(p.read_text(encoding="utf-8").replace(SAFE, ""), encoding="utf-8")
        r.approve(p)
        assert _c4(r, 0)["result"] == "pass"


CASES = [(n[5:], f) for n, f in sorted(globals().items()) if n.startswith("case_")]


def main():
    if "--print-table" in sys.argv:
        print(render_table(load()))
        return 0
    failed = 0
    for name, fn in CASES:
        try:
            fn()
        except AssertionError as e:
            failed += 1
            print(f"FAIL route: {name}: {e}")
        except yaml.YAMLError as e:  # e.g. an unquoted * read as an alias
            failed += 1
            where = getattr(e, "problem_mark", None)
            at = f" (line {where.line + 1})" if where else ""
            print(f"FAIL route: {name}: responsibilities.yaml does not parse{at}: {getattr(e, 'problem', e)}")
    print(f"UNO route tests: {len(CASES) - failed}/{len(CASES)} passed")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())

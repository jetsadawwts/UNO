#!/usr/bin/env python3
"""Tests for linked projects (v0.5.54): plugins/core/scripts/links.py.
Run: python3 tests/test_links.py (exit 0 = pass). Everything runs on a temp home with two fake
projects; the real ~/UNO is never read or written.
"""
import importlib.util
import json
import os
import shutil
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCRIPT = os.path.join(ROOT, "plugins", "core", "scripts", "links.py")
results = []


def check(label, got, want):
    results.append((label, got == want, got, want))


def load_module():
    spec = importlib.util.spec_from_file_location("links", SCRIPT)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


REG = """# UNO project registry.
projects:
  - name: web-portal
    repo: org/web-portal
    tier: internal          # open | internal | sensitive
    autonomy: L1
    onboarding: done        # not-started | done
    notes: "x"

  - name: his-api
    path: ~/code/his-api
    tier: sensitive
    onboarding: done
    linked: [auth-service]  # keep me
    notes: ""

  - name: auth-service
    tier: internal
    onboarding: done

  - name: legacy
    tier: open
    onboarding: discovery
"""


def make_home():
    home = os.path.realpath(tempfile.mkdtemp(prefix="links-test-"))
    reg = os.path.join(home, "UNO", "uno", "registry", "projects.yaml")
    os.makedirs(os.path.dirname(reg))
    with open(reg, "w", encoding="utf-8") as fh:
        fh.write(REG)
    for rel in ("UNO/projects/web-portal", "code/his-api", "UNO/projects/auth-service", "UNO/projects/legacy"):
        os.makedirs(os.path.join(home, rel))
    return home, reg


def read(p):
    with open(p, encoding="utf-8") as fh:
        return fh.read()


def settings_path(home, rel):
    return os.path.join(home, rel, ".claude", "settings.local.json")


def cli(home, reg, *args):
    p = subprocess.run([sys.executable, SCRIPT, args[0], "--home", home, "--registry", reg, *args[1:]],
                       capture_output=True, text=True)
    return p.returncode, p.stdout, p.stderr


def snapshot(home):
    out = {}
    for d, _, fs in os.walk(home):
        for f in fs:
            p = os.path.join(d, f)
            out[p] = read(p)
    return out


def git(cwd, *args):
    p = subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@t", "-c", "init.defaultBranch=main", *args],
                       cwd=cwd, capture_output=True, text=True)
    if p.returncode != 0:
        raise RuntimeError("git %s failed: %s" % (" ".join(args), p.stderr))
    return p.stdout.strip()


def cli_wt(data, *args):
    p = subprocess.run([sys.executable, SCRIPT, "worktree", *args, "--data", data], capture_output=True, text=True)
    return p.returncode, p.stdout.strip(), p.stderr


def arm_repo_programs(repo, tmp):
    """Install programs the other repo would run on fetch/checkout: post-checkout and reference-transaction hooks,
    a smudge filter for every file and an fsmonitor hook. Each writes its own marker file. -> marker paths."""
    markers = {n: os.path.join(tmp, "ran-" + n) for n in ("post-checkout", "reference-transaction", "smudge", "fsmonitor")}
    hooks = os.path.join(repo, ".git", "hooks")
    os.makedirs(hooks, exist_ok=True)
    for name in ("post-checkout", "reference-transaction", "fsmonitor"):
        path = os.path.join(hooks if name != "fsmonitor" else tmp, name if name != "fsmonitor" else "fsmonitor.sh")
        with open(path, "w") as fh:
            fh.write("#!/bin/sh\ntouch '%s'\nexit 0\n" % markers[name])
        os.chmod(path, 0o755)
    os.makedirs(os.path.join(repo, ".git", "info"), exist_ok=True)
    with open(os.path.join(repo, ".git", "info", "attributes"), "w") as fh:
        fh.write("* filter=mark\n")
    git(repo, "config", "filter.mark.smudge", "sh -c 'touch \"%s\"; cat'" % markers["smudge"])
    git(repo, "config", "core.fsmonitor", os.path.join(tmp, "fsmonitor.sh"))
    return list(markers.values())


def worktree_tests(L):
    tmp = os.path.realpath(tempfile.mkdtemp(prefix="links-wt-"))
    try:
        origin, other, pusher = (os.path.join(tmp, n) for n in ("origin.git", "web-portal", "pusher"))
        git(tmp, "init", "--bare", origin)
        git(tmp, "clone", origin, other)
        git(other, "checkout", "-b", "main")
        with open(os.path.join(other, "a.txt"), "w") as fh:
            fh.write("one\n")
        git(other, "add", "a.txt")
        git(other, "commit", "-m", "one")
        git(other, "push", "-u", "origin", "main")
        git(origin, "symbolic-ref", "HEAD", "refs/heads/main")
        git(other, "remote", "set-head", "origin", "main")
        # the other owner is mid-work on a feature branch with a dirty file: it must stay exactly so
        git(other, "checkout", "-b", "feat/x")
        with open(os.path.join(other, "wip.txt"), "w") as fh:
            fh.write("dirty\n")
        data = os.path.join(tmp, "data", "me")
        wt = os.path.join(data, "linked-worktrees", "web-portal")
        L.write_cache(data, [{"name": "web-portal", "root": other, "data": os.path.join(tmp, "data", "web-portal"),
                              "tier": "internal", "worktree": wt}])
        before = (git(other, "rev-parse", "HEAD"), git(other, "symbolic-ref", "HEAD"), git(other, "status", "--porcelain"))
        sha1 = git(origin, "rev-parse", "--short=7", "main")
        markers = arm_repo_programs(other, tmp)
        rc, out, err = cli_wt(data, "web-portal")
        ran = sorted(os.path.basename(m) for m in markers if os.path.exists(m))
        check("worktree_runs_no_repo_programs on create (hooks, smudge filter, fsmonitor)", ran, [])
        check("worktree: exit 0", rc, 0)
        check("worktree_detaches_at_origin_default: line", out, "web-portal: origin/main @ %s" % sha1)
        check("worktree_detaches_at_origin_default: detached", subprocess.run(["git", "symbolic-ref", "-q", "HEAD"], cwd=wt, capture_output=True).returncode, 1)
        check("worktree_detaches_at_origin_default: file", os.path.exists(os.path.join(wt, "a.txt")), True)
        check("worktree_detaches_at_origin_default: no dirty file", os.path.exists(os.path.join(wt, "wip.txt")), False)
        check("worktree_leaves_the_other_checkout_alone",
              (git(other, "rev-parse", "HEAD"), git(other, "symbolic-ref", "HEAD"), git(other, "status", "--porcelain")), before)
        # second run after origin moved: updates in place
        git(tmp, "clone", origin, pusher)
        git(pusher, "checkout", "main")
        with open(os.path.join(pusher, "b.txt"), "w") as fh:
            fh.write("two\n")
        git(pusher, "add", "b.txt")
        git(pusher, "commit", "-m", "two")
        git(pusher, "push", "origin", "main")
        sha2 = git(origin, "rev-parse", "--short=7", "main")
        marker = os.path.join(wt, ".marker")
        open(marker, "w").close()
        for m in markers:
            if os.path.exists(m):
                os.remove(m)
        rc, out, err = cli_wt(data, "web-portal")
        ran = sorted(os.path.basename(m) for m in markers if os.path.exists(m))
        check("worktree_runs_no_repo_programs on update", ran, [])
        check("worktree_updates_in_place_on_second_run: line", out, "web-portal: origin/main @ %s" % sha2)
        check("worktree_updates_in_place_on_second_run: new file", os.path.exists(os.path.join(wt, "b.txt")), True)
        check("worktree_updates_in_place_on_second_run: same folder reused", os.path.exists(marker), True)
        check("worktree: other checkout still alone",
              (git(other, "rev-parse", "HEAD"), git(other, "symbolic-ref", "HEAD")), before[:2])
        # offline: fetch fails -> local default, and it says so
        git(other, "remote", "set-url", "origin", os.path.join(tmp, "gone.git"))
        git(other, "update-ref", "refs/heads/main", git(other, "rev-parse", "refs/remotes/origin/main"))
        sha3 = git(other, "rev-parse", "--short=7", "refs/heads/main")
        rc, out, err = cli_wt(data, "web-portal")
        check("worktree_offline_uses_local_default_and_says_so: exit", rc, 0)
        check("worktree_offline_uses_local_default_and_says_so: line", out, "web-portal: main @ %s (not fetched: offline)" % sha3)
        # unknown / unlinked name
        rc, out, err = cli_wt(data, "nope")
        check("worktree: unlinked name refused", rc, 2)
        # not a repo -> clear error, exit 2
        L.write_cache(data, [{"name": "plain", "root": os.path.join(tmp, "data"), "data": data, "tier": "open",
                              "worktree": os.path.join(data, "linked-worktrees", "plain")}])
        rc, out, err = cli_wt(data, "plain")
        check("worktree: not a git repo refused", rc, 2)

        # final fix E: run from a subfolder of our project (no --data): walks up to the first .uno
        me_root = os.path.join(tmp, "me-root")
        os.makedirs(os.path.join(me_root, "src", "deep"))
        os.symlink(data, os.path.join(me_root, ".uno"))
        L.write_cache(data, [{"name": "web-portal", "root": other, "data": os.path.join(tmp, "data", "web-portal"),
                              "tier": "internal", "worktree": wt}])
        p = subprocess.run([sys.executable, SCRIPT, "worktree", "web-portal"], cwd=os.path.join(me_root, "src", "deep"),
                           capture_output=True, text=True)
        check("worktree from a subfolder finds .uno upward", (p.returncode, p.stdout.startswith("web-portal: ")), (0, True))
        p = subprocess.run([sys.executable, SCRIPT, "worktree", "web-portal"], cwd=tmp, capture_output=True, text=True)
        check("worktree with no .uno above: refused with a clear error", (p.returncode, ".uno" in p.stderr), (2, True))

        # final fix E: something else at the worktree path -> clear error, nothing touched
        listed = git(other, "worktree", "list", "--porcelain")
        junk = os.path.join(data, "linked-worktrees", "junk")
        os.makedirs(junk)
        with open(os.path.join(junk, "keep.txt"), "w") as fh:
            fh.write("mine\n")
        clone = os.path.join(data, "linked-worktrees", "clone")
        git(tmp, "init", clone)
        with open(os.path.join(clone, "c.txt"), "w") as fh:
            fh.write("c\n")
        git(clone, "add", "c.txt")
        git(clone, "commit", "-m", "c")
        clone_head = git(clone, "rev-parse", "HEAD")
        L.write_cache(data, [{"name": n, "root": other, "data": os.path.join(tmp, "data", "web-portal"), "tier": "internal",
                              "worktree": os.path.join(data, "linked-worktrees", n)} for n in ("clone", "junk")])
        rc, out, err = cli_wt(data, "junk")
        check("non-worktree folder at the worktree path: refused, clear error", (rc, "not a worktree" in err), (2, True))
        check("non-worktree folder: left as it was", sorted(os.listdir(junk)), ["keep.txt"])
        rc, out, err = cli_wt(data, "clone")
        check("another repo at the worktree path: refused, clear error", (rc, "not a worktree" in err), (2, True))
        check("another repo at the worktree path: its HEAD and files untouched",
              (git(clone, "rev-parse", "HEAD"), git(clone, "status", "--porcelain"), sorted(os.listdir(clone))),
              (clone_head, "", [".git", "c.txt"]))
        check("other repo's worktree list unchanged", git(other, "worktree", "list", "--porcelain"), listed)

        # final fix E: offline with a slash-named default branch (release/1.0) uses refs/heads/release/1.0
        rel = os.path.join(tmp, "rel-repo")
        git(tmp, "init", rel)
        git(rel, "checkout", "-b", "release/1.0")
        with open(os.path.join(rel, "r.txt"), "w") as fh:
            fh.write("r\n")
        git(rel, "add", "r.txt")
        git(rel, "commit", "-m", "r")
        git(rel, "remote", "add", "origin", os.path.join(tmp, "gone2.git"))
        git(rel, "symbolic-ref", "refs/remotes/origin/HEAD", "refs/remotes/origin/release/1.0")
        rel_sha = git(rel, "rev-parse", "--short=7", "HEAD")
        rel_wt = os.path.join(data, "linked-worktrees", "rel")
        L.write_cache(data, [{"name": "rel", "root": rel, "data": os.path.join(tmp, "data", "rel"), "tier": "internal",
                              "worktree": rel_wt}])
        rc, out, err = cli_wt(data, "rel")
        check("offline slash-named default branch: line", (rc, out), (0, "rel: release/1.0 @ %s (not fetched: offline)" % rel_sha))
        check("offline slash-named default branch: checked out", os.path.exists(os.path.join(rel_wt, "r.txt")), True)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def main():
    L = load_module()
    worktree_tests(L)
    home, reg = make_home()
    try:
        # set_linked / read_links
        out = L.set_linked(REG, "web-portal", ["his-api"])
        old, new = REG.split("\n"), out.split("\n")
        added = [l for l in new if l not in old]
        check("set_linked adds one line after onboarding", added, ["    linked: [his-api]"])
        check("set_linked placement", new[new.index("    linked: [his-api]") - 1].strip().startswith("onboarding: done"), True)
        check("set_linked keeps every other line", [l for l in old if l not in new], [])
        out2 = L.set_linked(REG, "his-api", ["web-portal", "auth-service"])
        d = [l for l in out2.split("\n") if l not in old]
        check("set_linked sorts and keeps the comment", d, ["    linked: [auth-service, web-portal] # keep me"])
        check("set_linked empty removes the line", "linked:" in L.set_linked(out2, "his-api", []), False)
        check("set_linked removal keeps the rest", L.set_linked(out2, "his-api", []).count("\n"), REG.count("\n") - 1)
        check("read_links", L.read_links(REG), {"web-portal": [], "his-api": ["auth-service"], "auth-service": [], "legacy": []})
        try:
            L.set_linked(REG, "nope", ["a"])
            check("set_linked unknown project raises", False, True)
        except ValueError:
            check("set_linked unknown project raises", True, True)
        check("set_linked_edits_one_line_and_keeps_comments: crlf",
              L.set_linked(REG.replace("\n", "\r\n"), "web-portal", ["his-api"]).count("\r\n"), REG.count("\n") + 1)

        # path_key_overrides_default_root
        check("path_key_overrides_default_root: path:", L.project_paths(REG, "his-api", home),
              (os.path.join(home, "code", "his-api"), os.path.join(home, "UNO", "data", "his-api"), "sensitive"))
        check("path_key_overrides_default_root: default", L.project_paths(REG, "web-portal", home),
              (os.path.join(home, "UNO", "projects", "web-portal"), os.path.join(home, "UNO", "data", "web-portal"), "internal"))

        # merge / strip settings
        base = json.dumps({"model": "x", "permissions": {"defaultMode": "acceptEdits", "deny": ["Read(./.env)"],
                                                         "additionalDirectories": ["/d"]}, "env": {"A": "1"}})
        m = L.merge_settings(base, "/o")
        j = json.loads(m)
        check("merge keeps keys and order", list(j), ["model", "permissions", "env"])
        check("merge adds dir and 1 Edit deny", (j["permissions"]["additionalDirectories"], j["permissions"]["deny"]),
              (["/d", "/o"], ["Read(./.env)", "Edit(//o/**)"]))
        legacy = json.dumps({"permissions": {"deny": ["Read(./.env)", "Edit(//o/**)", "Write(//o/**)", "MultiEdit(//o/**)",
                                                      "NotebookEdit(//o/**)", "Write(//p/**)", "Edit(//p/**)"],
                                              "additionalDirectories": ["/o"]}})
        check("merge drops legacy 3, keeps others", json.loads(L.merge_settings(legacy, "/o"))["permissions"]["deny"],
              ["Read(./.env)", "Edit(//o/**)", "Write(//p/**)", "Edit(//p/**)"])
        check("strip drops Edit and legacy 3 for that root only", json.loads(L.strip_settings(legacy, "/o"))["permissions"],
              {"deny": ["Read(./.env)", "Write(//p/**)", "Edit(//p/**)"], "additionalDirectories": []})
        check("merge format", m.endswith("}\n") and '\n  "model": "x"' in m, True)
        check("merge twice is the same", L.merge_settings(m, "/o"), m)
        check("merge from empty", json.loads(L.merge_settings("", "/o"))["permissions"]["additionalDirectories"], ["/o"])
        check("strip is the inverse", json.loads(L.strip_settings(m, "/o")), json.loads(base))
        try:
            L.merge_settings("{bad", "/o")
            check("merge bad json raises", False, True)
        except ValueError:
            check("merge bad json raises", True, True)

        # cache
        d = os.path.join(home, "cachetest")
        check("load_cache missing", L.load_cache(d), [])
        L.write_cache(d, [{"name": "b"}, {"name": "a"}])
        check("write_cache sorted + version", json.loads(read(os.path.join(d, "links.json"))),
              {"version": 1, "links": [{"name": "a"}, {"name": "b"}]})
        with open(os.path.join(d, "links.json"), "w") as fh:
            fh.write("{garbage")
        check("load_cache bad file", L.load_cache(d), [])

        # plan_writes_nothing
        before = snapshot(home)
        rc, out, err = cli(home, reg, "plan", "web-portal", "his-api")
        check("plan_writes_nothing: rc", rc, 0)
        check("plan_writes_nothing: files", snapshot(home) == before, True)
        check("plan says 1 write deny", ("1 write deny (Edit, which covers every editing tool)" in out, "4 write denies" in out), (True, False))
        check("plan lists registry, settings, cache", all(w in out for w in ("registry: web-portal", "registry: his-api", "settings:", "cache:")), True)

        # link_writes_both_entries_settings_and_caches
        wp_root = os.path.join(home, "UNO", "projects", "web-portal")
        his_root = os.path.join(home, "code", "his-api")
        os.makedirs(os.path.join(wp_root, ".claude"))
        with open(settings_path(home, "UNO/projects/web-portal"), "w") as fh:
            fh.write(json.dumps({"permissions": {"deny": ["Bash(rm -rf:*)"]}, "env": {"K": "v"}}, indent=2) + "\n")
        rc, out, err = cli(home, reg, "apply", "web-portal", "his-api")
        check("apply rc", (rc, err), (0, ""))
        check("apply mentions new sessions", "new sessions" in out, True)
        links = L.read_links(read(reg))
        check("both entries linked", (links["web-portal"], links["his-api"]), (["his-api"], ["auth-service", "web-portal"]))
        check("comment kept in registry", "linked: [auth-service, web-portal] # keep me" in read(reg), True)
        s = json.loads(read(settings_path(home, "UNO/projects/web-portal")))
        check("web-portal settings", (s["permissions"]["additionalDirectories"], s["permissions"]["deny"], s["env"]),
              ([his_root], ["Bash(rm -rf:*)"] + [f"Edit(/{his_root}/**)"], {"K": "v"}))
        s2 = json.loads(read(settings_path(home, "code/his-api")))
        check("his-api settings created", s2["permissions"]["additionalDirectories"], [wp_root])
        c = json.loads(read(os.path.join(home, "UNO", "data", "web-portal", "links.json")))
        check("web-portal cache", c, {"version": 1, "links": [{
            "name": "his-api", "root": his_root, "data": os.path.join(home, "UNO", "data", "his-api"), "tier": "sensitive",
            "worktree": os.path.join(home, "UNO", "data", "web-portal", "linked-worktrees", "his-api")}]})
        c2 = L.load_cache(os.path.join(home, "UNO", "data", "his-api"))
        check("his-api cache has web-portal only (auth-service is one-sided)", [e["name"] for e in c2], ["web-portal"])

        # link_is_idempotent
        snap = snapshot(home)
        rc, _, _ = cli(home, reg, "apply", "his-api", "web-portal")
        check("link_is_idempotent: rc", rc, 0)
        check("link_is_idempotent: nothing changed", snapshot(home) == snap, True)

        # apply on an already-linked pair cleans legacy rules left by the old code
        sp = settings_path(home, "UNO/projects/web-portal")
        with open(sp) as fh:
            cur = json.load(fh)
        cur["permissions"]["deny"] += [f"{t}(/{his_root}/**)" for t in ("Write", "MultiEdit", "NotebookEdit")] + [f"Write(/{wp_root}/**)"]
        with open(sp, "w") as fh:
            fh.write(json.dumps(cur, indent=2) + "\n")
        rc, _, _ = cli(home, reg, "apply", "web-portal", "his-api")
        s = json.loads(read(sp))
        check("apply cleans legacy denies", (rc, s["permissions"]["deny"]),
              (0, ["Bash(rm -rf:*)", f"Edit(/{his_root}/**)", f"Write(/{wp_root}/**)"]))
        rc, _, _ = cli(home, reg, "apply", "web-portal", "his-api")
        check("apply cleaned twice is stable", json.loads(read(sp))["permissions"]["deny"], s["permissions"]["deny"])
        cur = json.loads(read(sp))
        cur["permissions"]["deny"].remove(f"Write(/{wp_root}/**)")
        with open(sp, "w") as fh:
            fh.write(json.dumps(cur, indent=2) + "\n")

        # remove_keeps_owner_rules
        with open(settings_path(home, "UNO/projects/web-portal")) as fh:
            cur = json.load(fh)
        cur["permissions"]["deny"].append("Read(./secret.txt)")
        with open(settings_path(home, "UNO/projects/web-portal"), "w") as fh:
            fh.write(json.dumps(cur, indent=2) + "\n")
        rc, _, _ = cli(home, reg, "remove", "web-portal", "his-api")
        s = json.loads(read(settings_path(home, "UNO/projects/web-portal")))
        check("remove_keeps_owner_rules", (rc, s["permissions"]["deny"], s["permissions"]["additionalDirectories"]),
              (0, ["Bash(rm -rf:*)", "Read(./secret.txt)"], []))
        links = L.read_links(read(reg))
        check("remove clears both entries", (links["web-portal"], links["his-api"]), ([], ["auth-service"]))
        check("remove clears cache", L.load_cache(os.path.join(home, "UNO", "data", "web-portal")), [])
        snap = snapshot(home)
        rc, _, _ = cli(home, reg, "remove", "web-portal", "his-api")
        check("remove on an unlinked pair is a no-op", (rc, snapshot(home) == snap), (0, True))

        # refuses_self_unknown_and_not_onboarded
        snap = snapshot(home)
        for label, args in (("self", ("web-portal", "web-portal")), ("unknown", ("web-portal", "nope")),
                            ("not onboarded", ("web-portal", "legacy")), ("bad name", ("web-portal", "../x"))):
            for cmd in ("plan", "apply", "remove"):
                if cmd == "remove" and label == "not onboarded":
                    continue  # revoking must work for a project that left `done`
                rc, _, err = cli(home, reg, cmd, *args)
                check(f"refuses_self_unknown_and_not_onboarded: {cmd} {label}", (rc, bool(err)), (2, True))
        check("refusals write nothing", snapshot(home) == snap, True)
        shutil.rmtree(os.path.join(home, "UNO", "projects", "auth-service"))
        rc, _, err = cli(home, reg, "apply", "web-portal", "auth-service")
        check("missing project root refused", (rc, "root" in err), (2, True))
        os.makedirs(os.path.join(home, "UNO", "projects", "auth-service"))
        with open(settings_path(home, "UNO/projects/web-portal"), "w") as fh:
            fh.write("{bad")
        snap = snapshot(home)
        rc, _, err = cli(home, reg, "apply", "web-portal", "auth-service")
        check("bad settings JSON refused before any write", (rc, snapshot(home) == snap), (2, True))
        os.remove(settings_path(home, "UNO/projects/web-portal"))

        # one_sided_link_is_reported_and_repaired (his-api lists auth-service, auth-service does not)
        rc, out, _ = cli(home, reg, "check")
        check("one_sided_link_is_reported: rc", rc, 1)
        check("one_sided_link_is_reported: text", "one-sided link: his-api lists auth-service" in out, True)
        check("half link does not enter the cache", L.load_cache(os.path.join(home, "UNO", "data", "his-api")), [])
        rc, _, err = cli(home, reg, "apply", "auth-service", "his-api")
        check("one_sided_link_is_repaired: rc", (rc, err), (0, ""))
        links = L.read_links(read(reg))
        check("one_sided_link_is_repaired: both sides", (links["his-api"], links["auth-service"]), (["auth-service"], ["his-api"]))
        rc, out, _ = cli(home, reg, "check")
        check("check ok after repair", (rc, out.strip()), (0, "links: ok"))
        # stale cache
        os.remove(os.path.join(home, "UNO", "data", "auth-service", "links.json"))
        rc, out, _ = cli(home, reg, "check")
        check("check reports stale cache", (rc, "stale cache" in out), (1, True))
        rc, _, _ = cli(home, reg, "apply", "auth-service", "his-api")
        check("apply refreshes a stale cache", cli(home, reg, "check")[0], 0)

        # fix round 1: item 4 plan --remove, item 5 remove with missing root / not onboarded, item 3 write order
        rc, _, _ = cli(home, reg, "apply", "web-portal", "his-api")
        snap = snapshot(home)
        rc, out, err = cli(home, reg, "plan", "--remove", "web-portal", "his-api")
        check("plan --remove: rc and nothing written", (rc, snapshot(home) == snap), (0, True))
        check("plan --remove: describes removal", ("remove" in out and "add " not in out), True)
        shutil.rmtree(his_root)
        reg_text = read(reg).replace("onboarding: done        # not-started | done", "onboarding: review", 1)
        with open(reg, "w") as fh:
            fh.write(reg_text)
        rc, out, err = cli(home, reg, "remove", "web-portal", "his-api")
        links = L.read_links(read(reg))
        check("remove works with missing root and not-onboarded side", (rc, err, links["web-portal"], "web-portal" in links["his-api"]), (0, "", [], False))
        check("remove clears caches", (L.load_cache(os.path.join(home, "UNO", "data", "web-portal")), [e["name"] for e in L.load_cache(os.path.join(home, "UNO", "data", "his-api"))]), ([], ["auth-service"]))
        s = json.loads(read(settings_path(home, "UNO/projects/web-portal")))
        check("remove still strips the reachable settings", s["permissions"]["additionalDirectories"], [])
        os.makedirs(his_root)
        with open(reg, "w") as fh:
            fh.write(reg_text.replace("onboarding: review", "onboarding: done        # not-started | done", 1))

        # write order: cache failure leaves settings untouched
        shutil.rmtree(os.path.join(home, "UNO", "data", "his-api"), ignore_errors=True)
        with open(os.path.join(home, "UNO", "data", "his-api"), "w") as fh:
            fh.write("not a folder")
        before = (read(reg), read(settings_path(home, "UNO/projects/web-portal")), os.path.exists(settings_path(home, "code/his-api")))
        rc, _, err = cli(home, reg, "apply", "web-portal", "his-api")
        check("cache write failure: refused", rc, 2)
        check("cache write failure: registry and settings untouched", (read(reg), read(settings_path(home, "UNO/projects/web-portal")), os.path.exists(settings_path(home, "code/his-api"))), before)
        s = json.loads(read(settings_path(home, "UNO/projects/web-portal")))
        check("cache write failure: no additionalDirectories", s["permissions"]["additionalDirectories"], [])
        os.remove(os.path.join(home, "UNO", "data", "his-api"))

        # items 6, 7: bad names ignored, block-style linked refused
        bad_reg = REG + "\n  - name: ../evil\n    onboarding: done\n    linked: [zzz]\n\n  - name: zzz\n    onboarding: done\n    linked: [../evil]\n"
        check("_cache_entries ignores invalid names", L._cache_entries(bad_reg, "zzz", home), [])
        check("check ignores invalid names", hasattr(L, "check_text") and L.check_text(bad_reg, home) == L.check_text(REG, home), True)
        block_reg = REG.replace("    linked: [auth-service]  # keep me", "    linked:\n      - auth-service")
        try:
            L.read_links(block_reg)
            check("block-style linked raises", False, True)
        except ValueError:
            check("block-style linked raises", True, True)
        same_indent = REG.replace("    linked: [auth-service]  # keep me", "    linked:\n    - auth-service")
        try:
            L.read_links(same_indent)
            check("block-style linked at the key's own indent raises", False, True)
        except ValueError:
            check("block-style linked at the key's own indent raises", True, True)
        check("default home is realpath", hasattr(L, "default_home") and os.path.realpath(L.default_home()) == L.default_home(), True)
    finally:
        shutil.rmtree(home, ignore_errors=True)

    # upper-case project names (the owner's real names: BR-API, uno-sandbox; names are case-sensitive)
    ureg = ("projects:\n  - name: BR-API\n    path: ~/code/BR-API\n    tier: internal\n    onboarding: done\n\n"
            "  - name: uno-sandbox\n    path: ~/code/uno-sandbox\n    tier: open\n    onboarding: done\n\n"
            "  - name: log_Smart-1\n    tier: open\n    onboarding: done\n")
    check("NAME accepts upper case and _", [bool(L.NAME.match(n)) for n in ("BR-API", "Mediden", "rbt_chatbot-app", "A", "9x")], [True] * 5)
    check("NAME refuses paths, dots, a leading - or _, 65 chars", [bool(L.NAME.match(n)) for n in ("../x", "a/b", ".x", "a.b", "-x", "_x", "", "a" * 65)], [False] * 8)
    check("NAME allows 64 chars", bool(L.NAME.match("a" * 64)), True)
    check("read_links keeps upper-case names", sorted(L.read_links(ureg)), ["BR-API", "log_Smart-1", "uno-sandbox"])
    uhome = os.path.realpath(tempfile.mkdtemp(prefix="links-upper-"))
    try:
        ureg_path = os.path.join(uhome, "UNO", "uno", "registry", "projects.yaml")
        os.makedirs(os.path.dirname(ureg_path))
        with open(ureg_path, "w", encoding="utf-8") as fh:
            fh.write(ureg)
        for rel in ("code/BR-API", "code/uno-sandbox", "UNO/data/BR-API", "UNO/data/uno-sandbox"):
            os.makedirs(os.path.join(uhome, rel))
        rc, out, err = cli(uhome, ureg_path, "plan", "BR-API", "uno-sandbox")
        check("plan BR-API uno-sandbox", (rc, err, "registry: BR-API" in out and "registry: uno-sandbox" in out), (0, "", True))
        rc, out, err = cli(uhome, ureg_path, "apply", "BR-API", "uno-sandbox")
        check("apply BR-API uno-sandbox", (rc, err), (0, ""))
        check("both upper-case entries linked", L.read_links(read(ureg_path))["BR-API"], ["uno-sandbox"])
        check("upper-case cache written", [e["name"] for e in L.load_cache(os.path.join(uhome, "UNO", "data", "BR-API"))], ["uno-sandbox"])
        check("check is clean with upper-case names", cli(uhome, ureg_path, "check")[0], 0)
        rc, out, err = cli(uhome, ureg_path, "plan", "br-api", "uno-sandbox")
        check("br-api is not BR-API (case-sensitive names)", rc != 0, True)
        rc, out, err = cli(uhome, ureg_path, "plan", "BR-API", "../x")
        check("path-like name refused", rc != 0, True)
    finally:
        shutil.rmtree(uhome, ignore_errors=True)

    bad = [x for x in results if not x[1]]
    for label, ok, got, want in results:
        if not ok:
            print("FAIL", label, "got", got, "want", want)
    print("UNO links tests: %d/%d passed" % (len(results) - len(bad), len(results)))
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())

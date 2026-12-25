#!/usr/bin/env python3
"""Tests for linked projects (v0.5.54): plugins/core/hooks/guard_links.py.
Run: python3 tests/test_guard_links.py (exit 0 = pass). Builds two fake projects in a temp folder
(this project `me` and the linked `web-portal`, each with `.uno` -> its data folder) and feeds hook
events to decide() and to the real hook script. Nothing outside the temp folder is touched.
"""
import importlib.util
import json
import os
import shutil
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
HOOKS = os.path.join(ROOT, "plugins", "core", "hooks")
SCRIPT = os.path.join(HOOKS, "guard_links.py")
CLEAN_ENV = {k: v for k, v in os.environ.items() if not k.startswith(("GIT_", "ANTHROPIC_"))}
results = []


def check(label, got, want):
    results.append((label, got == want, got, want))


def load_module():
    spec = importlib.util.spec_from_file_location("guard_links", SCRIPT)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def write(path, text=""):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(text)


def run_hook(event, project, extra_env=None, raw=None):
    event.setdefault("cwd", project)
    env = dict(CLEAN_ENV, CLAUDE_PROJECT_DIR=project, **(extra_env or {}))
    r = subprocess.run([sys.executable, SCRIPT], input=raw if raw is not None else json.dumps(event),
                       capture_output=True, text=True, env=env)
    return r.returncode, r.stderr


def edit(tool, path):
    key = "notebook_path" if tool == "NotebookEdit" else "file_path"
    return {"tool_name": tool, "tool_input": {key: path, "new_string": "x", "content": "x"}}


def read(tool, path):
    key = {"Read": "file_path", "NotebookRead": "notebook_path"}.get(tool, "path")
    return {"tool_name": tool, "tool_input": {key: path, "pattern": "x"}}


def bash(cmd):
    return {"tool_name": "Bash", "tool_input": {"command": cmd}}


def setup(tmp):
    home = os.path.join(tmp, "home")
    projects = os.path.join(home, "UNO", "projects")
    datas = os.path.join(home, "UNO", "data")
    me, other = os.path.join(projects, "me"), os.path.join(projects, "web-portal")
    me_data, other_data = os.path.join(datas, "me"), os.path.join(datas, "web-portal")
    for root, data in ((me, me_data), (other, other_data)):
        os.makedirs(root)
        os.makedirs(data)
        os.symlink(data, os.path.join(root, ".uno"))
    write(os.path.join(me_data, "zones"), "[forbidden]\n[review]\n")
    write(os.path.join(other_data, "zones"), "[forbidden]\nsecrets/**\n[review]\nsrc/billing/**\n")
    write(os.path.join(other_data, "tasks.md"), "| id |\n")
    write(os.path.join(other_data, "project-profile.md"), "# profile\n")
    write(os.path.join(other_data, "plans", "T1.md"), "# plan\n")
    write(os.path.join(other, ".claude", "settings.local.json"),
          json.dumps({"permissions": {"deny": ["Read(./config/private.yml)"]}}))
    for base in (other, os.path.join(me_data, "linked-worktrees", "web-portal")):
        for rel in ("README.md", "secrets/k.txt", "src/billing/x.py", "src/app.py", "config/private.yml", ".env"):
            write(os.path.join(base, rel), "x\n")
    for i in range(5):
        write(os.path.join(other, "docs", f"g{i}.md"), "x\n")
    write(os.path.join(me, "a.txt"), "a\n")
    os.symlink(os.path.join(other, "secrets"), os.path.join(me, "sneaky"))
    write(os.path.join(me, "lib", "m.py"), "x\n")
    os.symlink(os.path.join(other, "secrets"), os.path.join(me, "lib", "inner"))
    os.symlink(os.path.join(me, "lib"), os.path.join(me, "lib", "loop"))
    real = os.path.realpath
    entry = {"name": "web-portal", "root": real(other), "data": real(other_data), "tier": "internal",
             "worktree": real(os.path.join(me_data, "linked-worktrees", "web-portal"))}
    return home, me, other, me_data, other_data, entry


V62_ALLOW = [
    "git status --short -- src .uno", "git status --short README.md docs .uno; git log --oneline -3 -- README.md",
    "git diff --stat -- .uno", "git --no-pager log --oneline -- .uno/",
    "sed -n 58,560p a.txt | cat -n | sed 's/^/ /' | head -c 24000",
    "awk '/^## Screen steps/,/^## Verification/' .uno/plans/T68.md | sed -E 's/t=eyJ[^&]*/t=<TOKEN>/' | sed -n 34,125p",
    "awk '/^## (Scenarios|Verification)/{p=1} /^## /&&!/Scen/{p=0} p' .uno/plans/T72.md",
    "git grep -nE '// (old|new)' HEAD -- src", "grep -n 'a / b' a.txt", "cut -d '/' -f 1 a.txt", "awk -F '/' '{print $1}' a.txt",
    "python3 -c \"print('a/b'.split('/'), '/'.join(['a']))\"", "node -e \"const a = ['x'].join('/'); // done\nconsole.log(a)\"",
    "python3 - <<'EOF'\ns = 'a'\n# mean\nm = 4 / 2\np = s.split('/')\nEOF",
    "cat > src/x.tsx <<'EOF'\n// a note\n/* another */\nconst A = () => <Img src=\"a\" />\nEOF",
    "cat > notes.md <<'E'\nUse `x` / `y`, a / b\nE",
]
V62_DENY = [
    "git -C / status .uno", "git diff --no-index .uno /tmp", "git add ..", "git clean -fdx ..", "git diff --output=x .uno",
    "git --work-tree=/ status", "git rm -r .uno", "git status .uno > .uno",
    "sed -n p /", "awk 'BEGIN{system(\"rm -rf / x\")}'", "echo x | sed 's,x,rm -rf / y,' | sh", "awk '{print \" / \"}' a.txt | xargs rm -rf",
    "python3 - <<'EOF'\nimport shutil\nshutil.rmtree('/')\nEOF", "python3 - <<'EOF'\nimport os\nfor r in os.walk('/'): print(r)\nEOF",
    "python3 - <<'EOF'\nimport os\nos.listdir(os.path.join('/', 'x'))\nos.listdir('/')\nEOF",
    "bash <<'EOF'\nrm -rf x / y\nEOF", "cat > go.txt <<'EOF'\nrm -rf x / y\nEOF", "cat <<'EOF' | sh\necho a / b\nEOF",
    "python3 - <<'EOF'\nx = 4 / 2\nopen('../web-portal/README.md','w')\nEOF", "sed -i 's/a / b/' ../web-portal/README.md",
    "find / -name x.py", "grep -rn 'a / b' /", "grep -rn x ..", "cut -d '/' -f1 a.txt; rm -rf /",
]


def write_cache(me_data, entries):
    write(os.path.join(me_data, "links.json"), json.dumps({"version": 1, "links": entries}, indent=2) + "\n")


def main():
    tmp = os.path.realpath(tempfile.mkdtemp(prefix="guard-links-"))
    try:
        G = load_module()
        home, me, other, me_data, other_data, entry = setup(tmp)
        cache = [entry]
        sens = [dict(entry, tier="sensitive")]
        wt = entry["worktree"]

        def d(event, c=None):
            event.setdefault("cwd", me)
            return G.decide(event, me, cache if c is None else c)

        def denied(event, c=None):
            return d(event, c) is not None

        # edit_write_multiedit_notebook_into_linked_root_denied
        for tool in ("Edit", "Write", "MultiEdit", "NotebookEdit"):
            check(f"write tool {tool} into linked root denied", denied(edit(tool, os.path.join(other, "README.md"))), True)
            check(f"write tool {tool} into own repo allowed", denied(edit(tool, os.path.join(me, "a.txt"))), False)
        check("write into linked data denied (even tasks.md)", denied(edit("Edit", os.path.join(other_data, "tasks.md"))), True)
        check("write relative ../web-portal denied", denied(edit("Write", "../web-portal/new.txt")), True)

        # bash_write_into_linked_root_denied
        for cmd in ("echo x > ../web-portal/README.md", f"cp a.txt {other}/src/app.py",
                    f"sed -i s/a/b/ {other}/src/app.py",
                    "echo x > .uno/linked-worktrees/web-portal/README.md", f"echo x >> {other}/.uno/tasks.md"):
            check(f"bash write denied: {cmd}", denied(bash(cmd)), True)
        check("bash write in own repo allowed", denied(bash("echo x > a.txt")), False)
        check("bash read of linked normal file allowed", denied(bash("cat ../web-portal/README.md")), False)
        # link_task.py add names a project, not a path: the intended hand-off passes (v0.5.54 task 3)
        plugin_scripts = os.path.join(ROOT, "plugins", "core", "scripts")
        hand_off = (f'python3 "{os.path.join(plugin_scripts, "link_task.py")}" add --to web-portal --from me:T1 '
                    '--title "Update billing client" --change "field renamed" --hit src/billing.py:42')
        check("link_task add --to <linked project> is not denied", denied(bash(hand_off)), False)

        # read_linked_forbidden_denied
        for tool in ("Read", "Grep", "Glob", "NotebookRead"):
            check(f"{tool} linked forbidden denied", denied(read(tool, os.path.join(other, "secrets", "k.txt"))), True)
        check("Glob pattern into forbidden denied",
              denied({"tool_name": "Glob", "tool_input": {"path": other, "pattern": "secrets/**"}}), True)

        # read_linked_review_denied_only_when_sensitive
        billing = os.path.join(other, "src", "billing", "x.py")
        check("review read allowed when internal", denied(read("Read", billing)), False)
        check("review read allowed when sensitive", denied(read("Read", billing), sens), False)
        check("review bash read allowed when sensitive", denied(bash(f"cat {billing}"), sens), False)
        check("forbidden still denied when sensitive", denied(read("Read", os.path.join(other, "secrets", "k.txt")), sens), True)
        check("Read deny rule still denied when sensitive", denied(read("Read", os.path.join(other, "config", "private.yml")), sens), True)
        check("review write still denied when sensitive", denied(edit("Edit", billing), sens), True)
        check("normal read allowed when sensitive", denied(read("Read", os.path.join(other, "src", "app.py")), sens), False)

        # read_linked_read_deny_rule_denied
        check("Read deny rule of other side denied", denied(read("Read", os.path.join(other, "config", "private.yml"))), True)
        check("default deny (.env) of other side denied", denied(read("Read", os.path.join(other, ".env"))), True)

        # read_linked_normal_file_allowed
        for tool in ("Read", "Grep", "Glob", "NotebookRead"):
            check(f"{tool} linked normal file allowed", d(read(tool, os.path.join(other, "README.md"))), None)
        check("Grep linked root denied (holds forbidden files)", denied(read("Grep", other)), True)

        # recursive folder reads (review fix round 1, item 1)
        check("Grep on parent folder of linked root denied", denied(read("Grep", os.path.dirname(other))), True)
        check("Grep on src allowed when internal", denied(read("Grep", os.path.join(other, "src"))), False)
        check("Grep on src allowed when sensitive", denied(read("Grep", os.path.join(other, "src")), sens), False)
        check("Grep on clean subfolder allowed", d(read("Grep", os.path.join(other, "docs"))), None)
        check("Grep on clean subfolder allowed when sensitive", d(read("Grep", os.path.join(other, "docs")), sens), None)
        check("Read on linked root folder denied", denied(read("Read", other)), True)
        check("bash grep -rn x ../web-portal denied", denied(bash("grep -rn x ../web-portal")), True)
        check("bash ls clean subfolder allowed", denied(bash("ls ../web-portal/docs")), False)
        # N1: names-only listing of a linked folder (linked read access design, rev 2)
        glob_root = {"tool_name": "Glob", "tool_input": {"path": other, "pattern": "**/*"}}
        for cmd in ("ls ../web-portal", "ls -l ../web-portal", "ls -a ../web-portal"):
            check(f"N1 one-level listing allowed: {cmd!r}", d(bash(cmd)), None)
        # final review: a listing that goes down the tree shows names inside forbidden folders, so it is walked again
        write(os.path.join(other, "secrets", "sub", "PATIENT_X.csv"), "x\n")
        for cmd in ("ls -R ../web-portal", "ls -lR ../web-portal", "ls --recursive ../web-portal",
                    "find ../web-portal -name '*.csv'", "find -L ../web-portal -name '*.csv'"):
            check(f"N1 recursive listing still walked and denied: {cmd!r}", denied(bash(cmd)), True)
        check("N1 Glob root **/* denied (goes down the tree)", denied(glob_root), True)
        check("N1 Glob */sub/*.csv denied (goes down the tree)",
              denied({"tool_name": "Glob", "tool_input": {"path": other, "pattern": "*/sub/*.csv"}}), True)
        check("N1 Glob * on root allowed (one level)",
              d({"tool_name": "Glob", "tool_input": {"path": other, "pattern": "*"}}), None)
        # final review, Critical: a names-only segment must not hide a content reader on the same path
        for cmd in ("ls ../web-portal; grep -r x ../web-portal", "ls ../web-portal && grep -r x ../web-portal",
                    "ls ../web-portal | grep -r x ../web-portal", "ls ../web-portal; rg -uu x ../web-portal",
                    "ls ../web-portal && diff -r ../web-portal ../web-portal/src",
                    "ls ../web-portal/secrets/..; grep -r x ../web-portal"):
            check(f"N1 names-only then content reader on the same path denied: {cmd!r}", denied(bash(cmd)), True)
        for cmd in ("ls ../web-portal/secrets", "ls ../web-portal/.git", "ls -R ../web-portal/.git"):
            check(f"N1 listing a forbidden folder still denied: {cmd!r}", denied(bash(cmd)), True)
        check("N1 symlink to forbidden folder: ls still denied", denied(bash("ls sneaky")), True)
        for cmd in ("grep -rn x ../web-portal", "rg x ../web-portal", "diff -r ../web-portal ../web-portal",
                    "find ../web-portal -exec cat {} \\;", "ls ../web-portal | xargs cat"):
            check(f"N1 content readers still denied: {cmd!r}", denied(bash(cmd)), True)
        check("N1 Grep root still denied (holds forbidden files)", denied(read("Grep", other)), True)
        check("N1 own worktree listing unchanged (holds forbidden files)", denied(bash("ls .uno/linked-worktrees/web-portal")), True)
        small_ls, small_grep = bash("ls ../web-portal"), read("Grep", os.path.join(other, "docs"))
        small_ls["cwd"] = small_grep["cwd"] = me
        check("N1 ls passes a folder over the walk limit", G.decide(small_ls, me, cache, 3), None)
        check("N1 Grep still refuses a folder over the walk limit", "too large" in (G.decide(small_grep, me, cache, 3) or ""), True)
        check("Grep with no path uses cwd inside linked root",
              denied({"tool_name": "Grep", "tool_input": {"pattern": "x"}, "cwd": other}), True)
        check("Grep with no path in own project allowed", d({"tool_name": "Grep", "tool_input": {"pattern": "x"}}), None)
        check("Grep own project folder allowed", d(read("Grep", me)), None)
        folder_reason = d(read("Grep", other)) or ""
        check("folder reason has English hint", "Narrow the path, or read single files with the Read tool." in folder_reason.split("\n")[0], True)
        check("folder reason has Thai hint", len(folder_reason.split("\n")) == 2 and "ระบุ path ให้แคบลง" in folder_reason.split("\n")[1], True)
        check("folder reason keeps the fixed sentence",
              folder_reason.startswith(f"UNO: '{other}' belongs to linked project web-portal (") and
              "). Its own rules apply here; read-only." in folder_reason, True)
        def capped(limit):
            try:
                return G.decide(dict(read("Grep", os.path.join(other, "docs")), cwd=me), me, cache, limit=limit)
            except TypeError as exc:
                return f"TypeError: {exc}"
        over = capped(3) or ""
        check("walk over the limit denied", "too large to check" in over and "Narrow the path" in over, True)
        check("walk under the limit allowed", capped(100), None)

        # cd / pushd targets (review fix round 1, item 2)
        check("bash cd ../web-portal && cat secrets/k.txt denied", denied(bash("cd ../web-portal && cat secrets/k.txt")), True)
        check("bash cd ../web-portal; grep -r x . denied", denied(bash("cd ../web-portal; grep -r x .")), True)
        check("bash pushd chain into secrets denied", denied(bash("pushd .. && cd web-portal/secrets && cat k.txt")), True)
        check("bash cd ../web-portal && cat README.md denied (run folder is walked)", denied(bash("cd ../web-portal && cat README.md")), True)
        run_reason = d(bash("cd ../web-portal && cat README.md")) or ""
        check("run-folder hint says single files go through Read", "read single files with the Read tool" in run_reason
              and "อ่านทีละไฟล์ด้วย Read" in run_reason, True)
        check("bash cd .. alone allowed", denied(bash("cd ..")), False)
        check("bash cd into linked then write denied", denied(bash("cd ../web-portal && echo x > README.md")), True)

        # fix round 2: a cd base inside a linked path is a folder read for recursive / pathless commands
        check("bash cd ../web-portal && rg x denied", denied(bash("cd ../web-portal && rg x")), True)
        check("bash cd ../web-portal && grep -r x denied", denied(bash("cd ../web-portal && grep -r x")), True)
        check("bash cd ../web-portal && find -exec cat denied",
              denied(bash("cd ../web-portal && find -type f -exec cat {} +")), True)
        check("bash cd ../web-portal && rg src denied (src is the pattern)", denied(bash("cd ../web-portal && rg src")), True)
        check("bash cd ../web-portal && make denied (no path words)", denied(bash("cd ../web-portal && make")), True)
        check("bash cd ../web-portal/docs && rg x denied (final fix A.5: runs inside a linked path)", denied(bash("cd ../web-portal/docs && rg x")), True)
        check("bash cd ../web-portal && cat README.md && wc -l README.md denied",
              denied(bash("cd ../web-portal && cat README.md && wc -l README.md")), True)
        check("bash later segment rg x after cat denied", denied(bash("cd ../web-portal && cat README.md; rg x")), True)
        check("bash rg x with cwd inside linked root denied", denied(dict(bash("rg x"), cwd=other)), True)
        check("bash cat README.md with cwd inside linked root denied", denied(dict(bash("cat README.md"), cwd=other)), True)

        # fix round 3: every run folder inside a linked path is walked; git walks the whole repo
        check("bash cd docs && cat g0.md denied (final fix A.5: runs inside a linked path)", denied(bash("cd ../web-portal/docs && cat g0.md")), True)
        check("bash cd docs && git log -p denied (git walks the repo)", denied(bash("cd ../web-portal/docs && git log -p")), True)
        check("bash git -C docs show HEAD:secrets/k.txt denied",
              denied(bash("git -C ../web-portal/docs show HEAD:secrets/k.txt")), True)
        check("bash git --work-tree=<other>/docs log denied", denied(bash(f"git --work-tree={other}/docs log")), True)
        check("bash git --git-dir with no .git yet denied (final fix A.2: git names a linked path)", denied(bash(f"git --git-dir {other}/.git log -p")), True)
        subprocess.run(["git", "init", "-q", other], check=True, capture_output=True, env=CLEAN_ENV)
        check("bash git --git-dir <other>/.git log -p denied (repo initialised)",
              denied(bash(f"git --git-dir {other}/.git log -p")), True)
        check("bash git --git-dir=<other>/.git log -p denied", denied(bash(f"git --git-dir={other}/.git log -p")), True)

        # fix round 4: attached -C<dir>, git behind wrappers, GIT_DIR=, popd
        check("bash env -C<docs> cat ../secrets/k.txt denied", denied(bash("env -C../web-portal/docs cat ../secrets/k.txt")), True)
        check("bash make -C<other> denied", denied(bash("make -C../web-portal")), True)
        check("bash tar -C<other> -cf denied", denied(bash("tar -C../web-portal -cf /tmp/x.tar .")), True)
        check("bash make -C<docs> denied (final fix A.2)", denied(bash("make -C../web-portal/docs")), True)
        for cmd in ("timeout 30 git log -p", "nice -n 5 git log -p", "sudo -u root git log -p",
                    "env -u X git log -p", "\\git log -p", "/usr/bin/git log -p"):
            check(f"bash cd docs && {cmd} denied (git walks the repo)", denied(bash("cd ../web-portal/docs && " + cmd)), True)
        check("bash GIT_DIR=<other>/.git git log -p denied", denied(bash("GIT_DIR=../web-portal/.git git log -p")), True)
        check("bash GIT_WORK_TREE=<docs> git log denied", denied(bash("GIT_WORK_TREE=../web-portal/docs git log")), True)
        check("bash pushd docs && cat; popd; git status denied (final fix A.2/A.5)",
              denied(bash("pushd ../web-portal/docs && cat g0.md; popd; git status")), True)
        check("bash pushd docs; popd; rg x runs in own root (allowed)",
              denied(bash("pushd ../web-portal/docs; popd; rg x")), False)
        check("bash pushd own; pushd other; popd; rg x denied (still in other)",
              denied(bash("pushd lib; pushd ../../web-portal; popd; popd; pushd ../web-portal; rg x")), True)
        check("bash env -C docs cat ../secrets/k.txt denied", denied(bash("env -C ../web-portal/docs cat ../secrets/k.txt")), True)
        check("bash make -C docs denied (final fix A.2)", denied(bash("make -C ../web-portal/docs")), True)
        check("bash make --directory=docs denied (final fix A.2)", denied(bash("make --directory=../web-portal/docs")), True)
        check("bash tar -C <other> denied", denied(bash("tar -C ../web-portal -cf /tmp/x.tar .")), True)
        for cmd in ("cd ../web-portal && make 2>/dev/null", "cd ../web-portal && git log -p 2>/dev/null",
                    "cd ../web-portal && npm test > /dev/null"):
            check(f"bash {cmd} denied", denied(bash(cmd)), True)
        check("bash git log -p 2>/dev/null with cwd inside linked root denied",
              denied(dict(bash("git log -p 2>/dev/null"), cwd=other)), True)
        check("bash git log with cwd in clean linked docs denied (git walks the repo)",
              denied(dict(bash("git log"), cwd=os.path.join(other, "docs"))), True)
        check("bash grep -C 3 x in own repo allowed (-C arg is not a folder)", denied(bash("grep -C 3 x a.txt")), False)
        cd_reason = d(bash("cd ../web-portal && rg x")) or ""
        check("cd base reason names the folder and hint", cd_reason.startswith("UNO: '../web-portal' belongs") and "Narrow the path" in cd_reason, True)

        # (a) symlink-following flags walk our own folders with links followed
        check("bash grep -R x . from root denied", denied(bash("grep -R x .")), True)
        check("bash rg -L x . from root denied", denied(bash("rg -L x .")), True)
        check("bash grep -R x lib denied (lib/inner -> linked secrets)", denied(bash("grep -R x lib")), True)
        check("bash rg --follow x lib denied", denied(bash("rg --follow x lib")), True)
        check("bash find -L lib -follow denied", denied(bash("find lib -follow -type f")), True)
        check("bash grep -r x lib allowed (only route is the symlink)", denied(bash("grep -r x lib")), False)
        check("bash grep -r x . allowed (only route is a symlink)", denied(bash("grep -r x .")), False)
        check("bash cd lib && rg -L x denied", denied(bash("cd lib && rg -L x")), True)
        check("bash cd lib && rg x allowed", denied(bash("cd lib && rg x")), False)
        check("bash grep -Rn x lib denied", denied(bash("grep -Rn x lib")), True)
        check("bash rg -L x 2>/dev/null from lib denied", denied(dict(bash("rg -L x 2>/dev/null"), cwd=os.path.join(me, "lib"))), True)
        for cmd in ("ls -R", "ls -lR .", "tree -L 2", "chmod -R u+w .", "du -L .",
                    "curl -L https://x -o a.txt && ls .", "ls -R lib", "cd -L . && ls", "grep -r x lib && ls -L lib"):
            check(f"bash {cmd} from root allowed (no content-following tool)", denied(bash(cmd)), False)
        check("bash cp -rL lib /tmp/y denied (cp follows links)", denied(bash("cp -rL lib /tmp/y")), True)
        check("bash tar -chf /tmp/y.tar lib denied (tar -h follows links)", denied(bash("tar -chf /tmp/y.tar lib")), True)
        check("bash find -L lib denied", denied(bash("find -L lib -type f")), True)
        check("bash ag --follow x lib denied", denied(bash("ag --follow x lib")), True)

        # (b) an ancestor folder that is only read gets the read reason
        anc = d(bash("echo hi > out.txt && ls ..")) or ""
        check("ancestor read word denied with walk reason", "holds " in anc and "writes are not allowed" not in anc, True)
        check("ancestor as write destination is a write", "writes are not allowed" in (d(bash("rm -rf ..")) or ""), True)
        check("ancestor as cp destination is a write",
              "writes are not allowed" in (d(bash("cp a.txt " + os.path.dirname(other))) or ""), True)

        # (c) cd option words are skipped
        check("bash cd -P ../web-portal/docs && cat g0.md denied (final fix A.5)", denied(bash("cd -P ../web-portal/docs && cat g0.md")), True)
        check("bash cd -- ../web-portal && cat secrets/k.txt denied", denied(bash("cd -- ../web-portal && cat secrets/k.txt")), True)
        check("bash cd -P ../web-portal && rg x denied", denied(bash("cd -P ../web-portal && rg x")), True)

        # linked_data_only_tasks_and_profile_readable
        check("data tasks.md readable", d(read("Read", os.path.join(other_data, "tasks.md"))), None)
        check("data project-profile.md readable", d(read("Read", os.path.join(other_data, "project-profile.md"))), None)
        check("data through root/.uno tasks.md readable", d(read("Read", os.path.join(other, ".uno", "tasks.md"))), None)
        check("data plan denied", denied(read("Read", os.path.join(other_data, "plans", "T1.md"))), True)
        check("data zones via root/.uno denied", denied(read("Read", os.path.join(other, ".uno", "zones"))), True)
        check("data folder grep denied", denied(read("Grep", other_data)), True)
        check("bash cat data plan denied", denied(bash(f"cat {other_data}/plans/T1.md")), True)
        check("bash cat data tasks.md allowed", denied(bash(f"cat {other_data}/tasks.md")), False)

        # worktree_is_covered
        check("worktree write denied", denied(edit("Edit", os.path.join(wt, "README.md"))), True)
        check("worktree forbidden read denied", denied(read("Read", os.path.join(wt, "secrets", "k.txt"))), True)
        check("worktree deny-rule read denied", denied(read("Read", os.path.join(wt, "config", "private.yml"))), True)
        check("worktree normal read allowed", d(read("Read", os.path.join(wt, "README.md"))), None)
        check("worktree via .uno path forbidden denied",
              denied(read("Read", os.path.join(me, ".uno", "linked-worktrees", "web-portal", "secrets", "k.txt"))), True)
        check("own .uno still free", d(read("Read", os.path.join(me, ".uno", "zones"))), None)

        # symlink_into_linked_forbidden_is_denied
        check("symlink Read into linked forbidden denied", denied(read("Read", os.path.join(me, "sneaky", "k.txt"))), True)
        check("symlink bash cat into linked forbidden denied", denied(bash("cat sneaky/k.txt")), True)
        check("symlink Edit into linked denied", denied(edit("Edit", "sneaky/k.txt")), True)

        # bash_relative_and_home_paths_are_checked
        old_home = os.environ.get("HOME")
        os.environ["HOME"] = home
        try:
            check("bash cat ../web-portal/.env denied", denied(bash("cat ../web-portal/.env")), True)
            check("bash rg $HOME spelling forbidden denied",
                  denied(bash("rg x $HOME/UNO/projects/web-portal/secrets")), True)
            check("bash ${HOME} spelling forbidden denied",
                  denied(bash("cat ${HOME}/UNO/projects/web-portal/secrets/k.txt")), True)
            check("bash ~ spelling forbidden denied", denied(bash("head ~/UNO/projects/web-portal/secrets/k.txt")), True)
            check("bash rm $HOME spelling denied", denied(bash("rm -rf $HOME/UNO/projects/web-portal/src")), True)
            check("Grep on linked forbidden folder denied", denied(read("Grep", os.path.join(other, "secrets"))), True)
            check("bash $HOME normal file allowed", denied(bash("cat $HOME/UNO/projects/web-portal/README.md")), False)
        finally:
            if old_home is None:
                os.environ.pop("HOME", None)
            else:
                os.environ["HOME"] = old_home

        # reason_is_english_then_thai
        reason = d(read("Read", os.path.join(other, "secrets", "k.txt")))
        lines = (reason or "").split("\n")
        p = os.path.join(other, "secrets", "k.txt")
        check("reason two lines", len(lines), 2)
        check("reason English first",
              lines[0].startswith(f"UNO: '{p}' belongs to linked project web-portal (") and
              lines[0].endswith("). Its own rules apply here; read-only."), True)
        check("reason Thai second",
              len(lines) > 1 and lines[1].startswith(f"UNO: '{p}' เป็นของโปรเจ็ตที่ลิงก์ web-portal (") and
              lines[1].endswith(") ใช้กฎของฝั่งนั้น อ่านได้อย่างเดียว"), True)
        check("reason names the zone", "secrets/**" in (reason or ""), True)

        # final fix A: Bash default-deny when a command touches a linked path
        old_home = os.environ.get("HOME")
        os.environ["HOME"] = home
        try:
            for cmd in ("mkdir ../web-portal/new", "ln -s x ../web-portal/y", "rsync -a x ../web-portal/",
                        "dd if=x of=../web-portal/f", "git -C ../web-portal/docs commit -am x",
                        "git -C ../web-portal/docs reset --hard", "cd ../web-portal/docs && git clean -fd",
                        "cd ../web-portal/docs && npm install", "find ../web-portal/docs -name x | xargs rm",
                        "cat ../web-portal/docs/x.sh | sh", "ls 2>../web-portal/src/x", "echo hi >| ../web-portal/src/new",
                        "rg --pre bash x ../web-portal/docs", "rg --pre=bash x ../web-portal/docs",
                        "rg --pre-glob '*.md' x ../web-portal/docs", "find ../web-portal/docs -fls /tmp/x",
                        "find ../web-portal/docs -delete", "find ../web-portal/docs -exec cat {} +",
                        "rm -rf ../web-po\"\"rtal/docs", "rm -rf ../w'e'b-portal/docs", "rm -rf ../w\\eb-portal/docs",
                        "rm -rf ../{web-portal,x}/docs", "cat ~/UNO/projects/web-po\"\"rtal/.env",
                        "cat ../web-portal/{secrets,docs}/*",
                        "ls ../web-portal/docs | while read f; do rm $f; done",
                        "echo x &> ../web-portal/docs/n", "echo x &>> ../web-portal/docs/n", "echo x >& ../web-portal/docs/n",
                        "cat <> ../web-portal/docs/g0.md", "echo x 1>../web-portal/docs/n",
                        "sort -o ../web-portal/docs/n ../web-portal/docs/g0.md",
                        "ls ../web-portal/docs | uniq - ../web-portal/docs/n",
                        "less -o ../web-portal/docs/n ../web-portal/docs/g0.md", "file -C -m ../web-portal/docs/g0.md",
                        "diff <(rm -rf ../web-portal/docs) a.txt", "echo $(rm -rf ../web-portal/docs)",
                        "ls ../web-portal/docs # c\nrm -rf ../web-portal/docs", "ls ../web-portal/docs\nrm -rf ../web-portal/docs",
                        "{rm,-rf,../web-portal/docs}", "rm -rf ../{web-portal,{a,b}}/docs", "rm -rf ../web-porta{l..l}/docs",
                        "rm -rf ${X}/web-portal/docs", "rm -rf $X/../web-portal/docs", "rm -rf ../web-portal/docs '",
                        "timeout 5 cat ../web-portal/docs/g0.md", "cp ../web-portal/docs/g0.md ./x",
                        "git diff --no-index ../web-portal/docs/g0.md a.txt",
                        "cd ../web-portal/docs && cat g0.md", "cat README.md"):
                event = dict(bash(cmd), cwd=other) if cmd == "cat README.md" else bash(cmd)
                check(f"A deny: {cmd!r}", denied(event), True)
            for cmd in ("cat ../web-portal/README.md", "rg x ../web-portal/src", "ls ../web-portal/src",
                        "cat ../web-portal/docs/g0.md | head -5 | sort | uniq | cut -c1-3 | tr a b | wc -l",
                        "grep x ../web-portal/docs/g0.md 2>/dev/null", "cat ../web-portal/README.md > /tmp/out.txt",
                        "find ../web-portal/docs -name '*.md'", "diff ../web-portal/docs/g0.md a.txt",
                        "stat ../web-portal/docs/g0.md", "cd ../web-portal/docs", "cd ../web-portal; cd /tmp; ls",
                        "pushd ../web-portal/docs; popd; rg x",
                        "git status", "npm test", "cargo test", "ls -R lib", "timeout 60 cargo test",
                        "git commit -m 'fix the web-portal/billing call'", "git checkout -b feat/web-portal",
                        "cat <<EOF > /tmp/n.txt\nit's fine\nEOF",
                        'python3 "%s" worktree web-portal' % os.path.join(plugin_scripts, "links.py"),
                        'python3 "%s" add --to web-portal --from me:T1 --title "Fix x" --hit src/billing/x.py:3 '
                        '--hit README.md:1' % os.path.join(plugin_scripts, "link_task.py")):
                check(f"A allow: {cmd!r}", d(bash(cmd)), None)
            check("A allow: cd /tmp with cwd inside the linked repo", d(dict(bash("cd /tmp"), cwd=other)), None)
            check("A allow: cd /tmp && ls with cwd inside the linked repo", d(dict(bash("cd /tmp && ls"), cwd=other)), None)
            check("A deny reason for a write names a write",
                  "writes are not allowed" in (d(bash("mkdir ../web-portal/new")) or ""), True)
        finally:
            if old_home is None:
                os.environ.pop("HOME", None)
            else:
                os.environ["HOME"] = old_home

        # final fix B: the guard's own switch (links.json, linked-worktrees/, the .uno link) cannot be edited
        own_cache = os.path.join(me, ".uno", "links.json")
        for tool in ("Write", "Edit", "MultiEdit", "NotebookEdit"):
            check(f"B deny: {tool} .uno/links.json", denied(edit(tool, ".uno/links.json")), True)
        check("B deny: Write <data>/links.json (absolute)", denied(edit("Write", os.path.join(me_data, "links.json"))), True)
        for cmd in ("echo '{}' > .uno/links.json", "rm .uno/links.json", "ln -sfn /tmp .uno", "mv .uno x",
                    "rm -rf .uno/", "rm -rf .uno/linked-worktrees", "cp /tmp/x .uno/links.json",
                    "truncate -s0 .uno/links.json", "rm -rf %s" % os.path.dirname(me_data),
                    "sed -i s/a/b/ .uno/links.json", "echo x >> %s" % own_cache):
            check(f"B deny: {cmd!r}", denied(bash(cmd)), True)
        protected_reason = d(bash("rm .uno/links.json")) or ""
        check("B reason names the link record", "link record" in protected_reason and "links.py" in protected_reason, True)
        for cmd in ("cat .uno/links.json", "ls -la .uno/links.json", "echo x >> .uno/audit.log", "rm .uno/plans/T1.md",
                    "mkdir -p .uno/tasks/T3", "git status"):
            check(f"B allow: {cmd!r}", d(bash(cmd)), None)
        check("B allow: Write .uno/tasks.md", d(edit("Write", ".uno/tasks.md")), None)
        check("B allow: Read .uno/links.json", d(read("Read", ".uno/links.json")), None)

        # final fix D: macOS (case-insensitive file system) - forced through the module flag on Linux
        upper = os.path.join(os.path.dirname(other), "Web-Portal")
        case_cases = [
            ("Read secrets through a case variant of the root", read("Read", os.path.join(upper, "secrets", "k.txt"))),
            ("Read a case variant of the forbidden folder", read("Read", os.path.join(other, "SECRETS", "k.txt"))),
            ("Read .ENV", read("Read", os.path.join(other, ".ENV"))),
            ("Edit through a case variant", edit("Edit", os.path.join(upper, "README.md"))),
            ("Write the data folder in another case", edit("Write", os.path.join(os.path.dirname(other_data), "WEB-PORTAL", "tasks.md"))),
            ("Read data plan in another case", read("Read", os.path.join(other_data, "PLANS", "T1.md"))),
            ("Bash rm -rf ../WEB-PORTAL/docs", bash("rm -rf ../WEB-PORTAL/docs")),
            ("Bash cat ../Web-Portal/.env", bash("cat ../Web-Portal/.env")),
            ("Bash echo > case variant", bash("echo x > ../web-PORTAL/README.md")),
            ("Write .UNO/LINKS.JSON", edit("Write", ".UNO/LINKS.JSON")),
        ]
        G.CASE_FOLD = True
        try:
            for label, event in case_cases:
                check(f"D deny (case-fold): {label}", denied(event, sens if "sensitive" in label else None), True)
            check("D allow (case-fold): Read README in another case", d(read("Read", os.path.join(upper, "README.md"))), None)
            # v0.5.60: a division sign or a printed text is not the root folder (macOS compares by parts, so "/" holds every link)
            for cmd in ("python3 -c 'print(4 / 2)'", "python3 -c 'print(9 // 2, a / b)'", "node -e 'x = a / b'", "echo a / b", "printf '%s' 'a .. b'",
                        "tr '/' ' ' < README.md", "echo done; echo /", "echo a / b; cat README.md"):
                check(f"v60 allow: {cmd}", d(bash(cmd)), None)
            for cmd in ("rm -rf /", "cp -r / /tmp/x", "find / -delete", "bash -c 'rm -rf / x'", "python3 -c \"import os; os.system('rm -rf / x')\"",
                        "python3 -c \"import shutil; shutil.rmtree('/')\"", "python3 -c \"import os; os.listdir('/')\"", "echo $(rm -rf /)", "echo / | xargs rm -rf", "rm -rf $(echo /)", "rm -rf $(echo ..)", "D=$(echo ..); rm -rf $D/web*", "for d in $(echo ..); do rm -rf $d/*; done", "echo .. > /tmp/l; rm -rf $(cat /tmp/l)", "echo .. | python3 clean.py", "D=`echo ..`; rm -rf $D", "echo ..; rm -rf x", "echo rm -rf / | sh", "printf '%s' 'rm -rf /' | bash", "echo x; rm -rf /",
                        "echo x > ../web-portal/f", "echo ../web-portal/docs > /tmp/o", "ls -R /", "python3 -c 'print(4 / 2)' /",
                        "cd .uno; python3 -c \"import shutil; shutil.rmtree('..')\"", "cd .uno; git -C .. status"):
                check(f"v60 deny: {cmd}", denied(bash(cmd)), True)
            # v0.5.62: a slash inside a sed/awk/grep script, code or a heredoc is text (real blocks from rbt-chatbot-app, 24-25 Dec 2026)
            for cmd in V62_ALLOW:
                check(f"v62 allow: {cmd}", d(bash(cmd)), None)
            for cmd in V62_DENY:
                check(f"v62 deny: {cmd}", denied(bash(cmd)), True)
            check("N1 case-fold: ls ../Web-Portal allowed", d(bash("ls ../Web-Portal")), None)
            check("N1 case-fold: ls ../WEB-PORTAL/.GIT denied", denied(bash("ls ../WEB-PORTAL/.GIT")), True)
            check("D allow (case-fold): review zone case variant (sensitive)",
                  denied(read("Read", os.path.join(other, "SRC", "Billing", "x.py")), sens), False)
            check("D allow (case-fold): data TASKS.md readable", d(read("Read", os.path.join(other_data, "TASKS.md"))), None)
        finally:
            G.CASE_FOLD = False
        check("D off (Linux default): case variant of the root is another folder",
              d(read("Read", os.path.join(upper, "secrets", "k.txt"))), None)

        # final fix E: our own data folder is not a "holder" except below linked-worktrees/
        for cmd in ("ls .uno/", "ls .uno", "ls -la .uno/", "stat .uno", "cat .uno/zones"):
            check(f"E own data allow: {cmd!r}", d(bash(cmd)), None)
        check("E own data allow: Glob path=.uno", d({"tool_name": "Glob", "tool_input": {"path": ".uno", "pattern": "*.md"}}), None)
        check("E own data allow: Read .uno (folder)", d(read("Read", ".uno")), None)
        check("E own data allow: Grep path=.uno/plans", d(read("Grep", ".uno/plans")), None)
        for cmd in ("ls .uno/linked-worktrees/web-portal", "ls -R .uno", "grep -r x .uno", "rg x .uno/"):
            check(f"E own data deny (walks the worktree): {cmd!r}", denied(bash(cmd)), True)
        check("E own data deny: Grep path=.uno while the worktree holds forbidden files", denied(read("Grep", ".uno")), True)
        # final fix E: a linked repo's .git is protected
        write(os.path.join(other, "vendor", "lib", "a.md"), "x\n")
        write(os.path.join(wt, ".git"), "gitdir: %s\n" % os.path.join(other, ".git", "worktrees", "web-portal"))
        write(os.path.join(other, "vendor", "lib", ".git", "config"), "[remote]\n\turl = https://token@x\n")
        for cmd in ("ls -R ../web-portal/.git", "cat ../web-portal/.git/config", "ls ../web-portal/.git",
                    "cat ../web-portal/vendor/lib/.git/config", "grep -r x ../web-portal/vendor"):
            check(f"E .git deny: {cmd!r}", denied(bash(cmd)), True)
        for tool, path in (("Read", os.path.join(other, ".git", "config")), ("Grep", os.path.join(other, ".git")),
                           ("Grep", os.path.join(other, "vendor"))):
            check(f"E .git deny: {tool} {path}", denied(read(tool, path)), True)
        # v0.5.62: the `.git` of the read-only worktree is a one-line pointer file, not metadata
        check("v62 worktree .git pointer is readable", d(read("Read", os.path.join(wt, ".git"))), None)
        check("v62 .uno search still denied while the worktree holds a protected file", denied(read("Grep", ".uno")), True)
        held = [os.path.join(wt, r) for r in ("secrets", "config", ".env")]
        for h in held:
            os.rename(h, os.path.join(tmp, "held-" + os.path.basename(h)))
        check("v62 Grep .uno allowed with a clean worktree", d(read("Grep", ".uno")), None)
        for cmd in ("grep -rn x .uno --include=*.md -l", 'find -L .uno docs -name "a-*"', "rg x .uno/"):
            check(f"v62 allow with a clean worktree: {cmd}", d(bash(cmd)), None)
        for h in held:
            os.rename(os.path.join(tmp, "held-" + os.path.basename(h)), h)
        os.rename(os.path.join(wt, ".git"), os.path.join(wt, ".git-file"))
        write(os.path.join(wt, ".git", "config"), "x\n")
        check("v62 a real .git folder in the worktree stays closed", denied(read("Read", os.path.join(wt, ".git", "config"))), True)
        shutil.rmtree(os.path.join(wt, ".git"))
        os.rename(os.path.join(wt, ".git-file"), os.path.join(wt, ".git"))
        write(os.path.join(wt, "sub", ".git"), "gitdir: x\n")
        check("v62 a .git file deeper in the worktree stays closed", denied(read("Read", os.path.join(wt, "sub", ".git"))), True)
        shutil.rmtree(os.path.join(wt, "sub"))
        check("E .git: reason names git metadata", "git metadata" in (d(bash("cat ../web-portal/.git/config")) or ""), True)
        check("E .git: clean folder still allowed", d(read("Grep", os.path.join(other, "vendor", "lib", "a.md"))), None)
        check("E .git: own repo .git not affected", d(bash("cat .git/config")), None)

        # main(): deny_is_audited_with_rule_linked + exit code + stderr
        write_cache(me_data, cache)
        check("link_task add through the hook process exits 0", run_hook(bash(hand_off), me), (0, ""))
        audit = os.path.join(me_data, "audit.log")
        rc, err = run_hook(read("Read", os.path.join(other, "secrets", "k.txt")), me)
        check("hook deny exits 2", rc, 2)
        check("hook deny stderr English then Thai", err.split("\n")[0].startswith("UNO: '") and "เป็นของโปรเจ็ตที่ลิงก์" in err, True)
        try:
            lines = [json.loads(l) for l in open(audit, encoding="utf-8")]
        except OSError:
            lines = []
        check("deny audited once", len(lines), 1)
        last = lines[-1] if lines else {}
        check("audit rule is linked", last.get("rule"), "linked")
        check("audit action blocked", last.get("action"), "blocked")
        check("audit has time/session/name/tool",
              all(k in last for k in ("time", "session", "name", "tool")), True)
        rc, err = run_hook(read("Read", os.path.join(other, "README.md")), me)
        check("hook allow exits 0 silently", (rc, err), (0, ""))
        check("allow not audited", len(open(audit, encoding="utf-8").read().splitlines()), 1)
        rc, _ = run_hook(bash("cat ../web-portal/.env"), me)
        check("hook bash deny exits 2", rc, 2)
        rc, _ = run_hook(edit("Write", os.path.join(other, "x.txt")), me)
        check("hook edit deny exits 2", rc, 2)

        # errors_allow
        rc, err = run_hook({}, me, raw="not json")
        check("bad stdin allows", (rc, err), (0, ""))
        write_cache(me_data, [{"name": "web-portal", "root": 5, "data": None, "tier": [], "worktree": {}}])
        rc, err = run_hook(read("Read", os.path.join(other, "secrets", "k.txt")), me)
        check("bad cache entry allows", (rc, err), (0, ""))
        write(os.path.join(me_data, "links.json"), "{broken")
        rc, err = run_hook(read("Read", os.path.join(other, "secrets", "k.txt")), me)
        check("broken cache allows", (rc, err), (0, ""))
        check("decide with junk event does not crash or deny", d({"tool_name": "Read", "tool_input": None}), None)
        write_cache(me_data, cache)
        os.rename(os.path.join(other_data, "zones"), os.path.join(other_data, "zones.bak"))
        os.makedirs(os.path.join(other_data, "zones"))
        rc, err = run_hook(read("Read", os.path.join(other, "README.md")), me)
        check("unreadable other zones: reads denied", rc, 2)
        check("unreadable other zones: reason says zones unreadable", "zones unreadable" in err, True)
        os.rmdir(os.path.join(other_data, "zones"))
        with open(os.path.join(other_data, "zones"), "wb") as fh:
            fh.write(b"\xff\xfe[forbidden]\n")
        try:
            unparsable = d(read("Read", os.path.join(other, "README.md"))) or ""
        except Exception as exc:
            unparsable = f"{type(exc).__name__}"
        check("unparsable other zones: reads denied", "zones unreadable" in unparsable, True)
        os.remove(os.path.join(other_data, "zones"))
        check("missing other zones: normal read allowed", d(read("Read", os.path.join(other, "README.md"))), None)
        check("missing other zones: deny rules still apply", denied(read("Read", os.path.join(other, ".env"))), True)
        os.rename(os.path.join(other_data, "zones.bak"), os.path.join(other_data, "zones"))
        check("missing tier: review read allowed",
              denied(read("Read", billing), [{k: v for k, v in entry.items() if k != "tier"}]), False)

        # no_cache_means_no_change
        os.remove(os.path.join(me_data, "links.json"))
        before = open(audit, encoding="utf-8").read()
        events = [read("Read", os.path.join(other, "secrets", "k.txt")), edit("Edit", os.path.join(other, "README.md")),
                  bash("cat ../web-portal/.env"), bash("rm -rf ../web-portal"), edit("Write", "a.txt"),
                  bash("git status"), read("Grep", other_data), {"tool_name": "Task", "tool_input": {}}]
        outs = [run_hook(dict(e), me) for e in events]
        check("no cache: every event allowed silently", outs, [(0, "")] * len(events))
        check("no cache: decide([]) is None", [G.decide(dict(e, cwd=me), me, []) for e in events], [None] * len(events))
        check("no cache: audit untouched", open(audit, encoding="utf-8").read(), before)
        check("no cache: Write .uno/links.json allowed (nothing to protect)",
              run_hook(edit("Write", ".uno/links.json"), me), (0, ""))
        # final fix B: an empty cache (all links removed) still protects links.json, and nothing else
        write_cache(me_data, [])
        check("B empty cache: Write .uno/links.json denied", run_hook(edit("Write", ".uno/links.json"), me)[0], 2)
        check("B empty cache: rm .uno/links.json denied", run_hook(bash("rm .uno/links.json"), me)[0], 2)
        check("B empty cache: decide([]) denies links.json edit", denied(edit("Write", ".uno/links.json"), []), True)
        check("B empty cache: linked reads not checked", run_hook(read("Read", os.path.join(other, "secrets", "k.txt")), me), (0, ""))
        check("B empty cache: other bash allowed", run_hook(bash("rm -rf ../web-portal"), me), (0, ""))
        check("B empty cache: mv .uno x denied", run_hook(bash("mv .uno x"), me)[0], 2)
        os.remove(os.path.join(me_data, "links.json"))
        # unlinked events never import the guard modules
        import io
        dep_names = ("guard_plan", "guard_secrets", "guard_zones", "links")  # final fix E: links too
        saved = {n: sys.modules.pop(n) for n in dep_names if n in sys.modules}
        old_stdin, old_dir = sys.stdin, os.environ.get("CLAUDE_PROJECT_DIR")
        try:
            sys.stdin = io.StringIO(json.dumps(dict(read("Read", os.path.join(other, "secrets", "k.txt")), cwd=me)))
            os.environ["CLAUDE_PROJECT_DIR"] = me
            rc = load_module().main()
            check("unlinked: main allows", rc, 0)
            check("unlinked: guard modules not imported", [n for n in dep_names if n in sys.modules], [])
        finally:
            sys.stdin = old_stdin
            if old_dir is None:
                os.environ.pop("CLAUDE_PROJECT_DIR", None)
            else:
                os.environ["CLAUDE_PROJECT_DIR"] = old_dir
            sys.modules.update(saved)
        links_py = os.path.join(os.path.dirname(HOOKS), "scripts", "links.py")
        write_cache(me_data, cache)
        check("links.py worktree from our root is allowed", run_hook(bash('python3 "%s" worktree web-portal' % links_py), me), (0, ""))
        plain = os.path.join(tmp, "plain")
        os.makedirs(plain)
        check("not onboarded: allowed", run_hook(bash("rm -rf /x"), plain), (0, ""))
    finally:
        shutil.rmtree(tmp, ignore_errors=True)

    bad = [x for x in results if not x[1]]
    for label, ok, got, want in results:
        if not ok:
            print("FAIL", label, "got", got, "want", want)
    print("UNO guard_links tests: %d/%d passed" % (len(results) - len(bad), len(results)))
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())

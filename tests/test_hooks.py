#!/usr/bin/env python3
"""Regression tests for UNO hooks. Run: python3 tests/test_hooks.py  (exit 0 = all pass).

Builds a throwaway git repo in a temp folder that looks like an onboarded project in personal
mode (.uno is a symlink to a data folder with zones and plans), then feeds hook events to the
real hook scripts and checks exit codes / output. No network, nothing outside that folder
(a new `~/.uno-test-*` when the temp folder is under /tmp; removed at the end).
"""
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
HOOKS = os.path.join(ROOT, "plugins", "core", "hooks")
APPROVE = os.path.join(ROOT, "scripts", "approve_plan.py")
FULL_PLAN = ("# Plan {t}\n## Goal\nx\n## UI design\nnone\n## Dependencies\n- xlsx 0.20.3\n- tokio (cargo add tokio)\n"
             "## Files to change\n## Steps\n## Verification\n## Rollback\n")
results = []
# Inside a pre-commit hook git sets GIT_INDEX_FILE, GIT_DIR etc. for the UNO repo; clear them so
# the temp repo's git commands never touch the UNO repo's index.
CLEAN_ENV = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}


def sh(*cmd, cwd):
    subprocess.run(cmd, cwd=cwd, check=True, capture_output=True, text=True, env=CLEAN_ENV)


def hook(name, event, cwd, extra_env=None):
    event.setdefault("cwd", cwd)
    env = dict({k: v for k, v in CLEAN_ENV.items() if not k.startswith("ANTHROPIC_")},
               CLAUDE_PROJECT_DIR=cwd, **(extra_env or {}))
    r = subprocess.run([sys.executable, os.path.join(HOOKS, name)], input=json.dumps(event),
                       capture_output=True, text=True, env=env)
    return r.returncode, r.stdout + r.stderr


def check(label, got, want):
    results.append((label, got == want, got, want))


def bash(cmd):
    return {"tool_name": "Bash", "tool_input": {"command": cmd}}


def edit(path, text="x"):
    return {"tool_name": "Edit", "tool_input": {"file_path": path, "new_string": text}}


def make_tmp():
    """A folder for the fake project, not under /tmp: guard_danger keeps no backup of files there."""
    base = os.path.realpath(tempfile.gettempdir()) + "/"
    if base.startswith(("/tmp/", "/private/tmp/")):
        return tempfile.mkdtemp(prefix=".uno-test-", dir=os.path.expanduser("~"))
    return tempfile.mkdtemp(prefix="uno-test-")


def main():
    tmp = make_tmp()
    try:
        return run_all(tmp)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def run_all(tmp):
    data, repo = os.path.join(tmp, "data"), os.path.join(tmp, "repo")
    os.makedirs(os.path.join(data, "plans"))
    sh("git", "init", "-q", "-b", "master", repo, cwd=tmp)
    for k, v in (("user.email", "t@example.com"), ("user.name", "tester")):
        sh("git", "config", k, v, cwd=repo)
    open(os.path.join(repo, "a.txt"), "w").write("a\n")
    os.makedirs(os.path.join(repo, ".uno"))
    open(os.path.join(repo, ".uno", "zones"), "w").write("[forbidden]\n[review]\n")
    sh("git", "add", "-A", cwd=repo); sh("git", "commit", "-qm", "init", cwd=repo)
    sh("git", "branch", "old", cwd=repo)
    sh("git", "rm", "-rq", "--cached", ".uno", cwd=repo); sh("git", "commit", "-qm", "untrack", cwd=repo)
    sh("git", "update-ref", "refs/remotes/origin/master", "HEAD", cwd=repo)
    os.replace(os.path.join(repo, ".uno", "zones"), os.path.join(data, "zones"))
    os.rmdir(os.path.join(repo, ".uno"))
    os.symlink(data, os.path.join(repo, ".uno"))
    open(os.path.join(repo, ".git", "info", "exclude"), "a").write(".uno\n")
    plan = os.path.join(data, "plans", "T7.md")

    # --- guard_git ---
    sh("git", "switch", "-q", "master", cwd=repo)
    check("git: commit on master blocked", hook("guard_git.py", bash("git commit -m x"), repo)[0], 2)
    sh("git", "switch", "-qc", "fix/T7-x", cwd=repo)
    for cmd, want in [("git commit -m x", 0), ("git push origin master", 2), ("git push --force origin x", 2),
                      ("git push --force-with-lease origin fix/T7-x", 0), ("git checkout old", 2),
                      ("git switch old", 2), ("git switch -c t old", 2), ("git switch -c t origin/master", 0),
                      ("git checkout old -- a.txt", 0), ("git cherry-pick old", 0)]:
        check(f"git: {cmd}", hook("guard_git.py", bash(cmd), repo)[0], want)
    # v0.5.33: no worktrees in onboarded projects
    for cmd, want in [("git worktree add ../wt -b x origin/master", 2), ("git worktree add --no-track ../wt", 2),
                      ("cd sub && git worktree add ../wt", 2), ("git -C . worktree add ../wt", 2),
                      ("git worktree list", 0), ("git worktree prune", 0)]:
        check(f"git: {cmd}", hook("guard_git.py", bash(cmd), repo)[0], want)
    check("git: worktree add with UNO_WORKTREE=allow",
          hook("guard_git.py", bash("git worktree add ../wt"), repo, {"UNO_WORKTREE": "allow"})[0], 0)

    # --- plan gate: edits ---
    check("plan: edit without plan", hook("guard_plan.py", edit("src/a.ts"), repo)[0], 2)
    open(plan, "w").write(FULL_PLAN.format(t="T7"))
    check("plan: edit, not approved", hook("guard_plan.py", edit("src/a.ts"), repo)[0], 2)
    check("plan: agent writes plan", hook("guard_plan.py", edit(".uno/plans/T7.md", "# p"), repo)[0], 0)
    check("plan: agent self-approves (Edit)", hook("guard_plan.py", edit(".uno/plans/T7.md", "Approved-by: me"), repo)[0], 2)
    check("plan: agent self-approves (realpath)", hook("guard_plan.py", edit(plan, "Approved-by: me"), repo)[0], 2)
    check("plan: agent runs approve script", hook("guard_plan.py", bash(f"python3 {APPROVE} T7"), repo)[0], 2)
    check("plan: agent echoes approval", hook("guard_plan.py", bash("echo Approved-by: x >> .uno/plans/T7.md"), repo)[0], 2)
    # v0.5.35: reading an Approved-by line is not approving; writing one still is
    for cmd, want in [('grep -n "Approved-by" .uno/plans/T7.md', 0), ("cat .uno/plans/T7.md", 0),
                      ("tail -1 .uno/plans/T7.md", 0), ('git show HEAD:x | grep Approved-by', 2),
                      ('git log --grep "Approved-by"', 0),
                      ("sed -i 's/x/Approved-by: me/' .uno/plans/T7.md", 2),
                      ('grep Approved-by .uno/plans/T7.md; echo Approved-by: x >> .uno/plans/T7.md', 2),
                      ('grep "Approved-by" .uno/plans/T7.md > /tmp/x', 2),
                      ("python3 scripts/approve_plan.py T7", 2), ("cat approve_plan.py", 2)]:
        check(f"plan: {cmd}", hook("guard_plan.py", bash(cmd), repo)[0], want)
    rc, msg = hook("guard_plan.py", bash("echo Approved-by: x >> .uno/plans/T7.md"), repo)
    check("plan: self-approval message names the chat approval", "`approve <task-id>`" in msg and "approve_plan.py" not in msg, True)

    # --- approve by prompt ---
    open(os.path.join(data, "plans", "T8.md"), "w").write("# Plan T8\n## Goal\nx\n")
    out = hook("approve_on_prompt.py", {"prompt": "approve T8"}, repo)[1]
    check("prompt: incomplete plan refused", "NOT approved" in out, True)
    out = hook("approve_on_prompt.py", {"prompt": "approve T99"}, repo)[1]
    check("prompt: missing plan", "no plan" in out, True)
    out = hook("approve_on_prompt.py", {"prompt": "uno-smoke smoke-123-9"}, repo)[1]
    check("smoke prompt blocked before the model", '"decision": "block"' in out and "smoke-123-9" in out, True)
    check("smoke prompt logged", '"nonce": "smoke-123-9"' in open(os.path.join(data, "audit.log")).read(), True)
    out = hook("approve_on_prompt.py", {"prompt": "please approve T7 and go"}, repo)[1]
    check("prompt: other text ignored", out.strip(), "")

    # --- bash writes before approval ---
    for cmd in ["sed -i 's/a/b/' a.txt", "echo x > src/a.ts", "cp a.txt b.txt", "rm a.txt", "tee a.txt"]:
        check(f"write before approval: {cmd}", hook("guard_plan.py", bash(cmd), repo)[0], 2)
    # v0.5.66: temp folders by every name macOS gives them, and `>` inside quotes, are not writes to the project
    S = "/private/tmp/claude-501/s/scratchpad"
    link = os.path.join(tmp, "into-project")
    os.symlink(repo, link)
    for cmd in (f"mkdir -p {S}/x && cp a.txt {S}/x/", f"cat > {S}/p.swift <<'E'\nif a > 1 {{ rm() }}\nE", f"S={S}; cp a.txt $S/; cp b ${{S}}/b",
                "grep x a 2>&1 | tee /tmp/o", 'cat > "$TMPDIR/a" <<E\nx\nE', "d=$(mktemp -d); cp a.xib $d/", "touch /var/folders/ab/c/T/x",
                "awk '$1 > 5' a.txt", "grep -c '=>' a.ts", "python3 -c 'print(1 > 0)'", f"sed -i '' 's/a/b/' {S}/a.txt", f"for f in a b; do cp $f {S}/; done",
                "echo 'cp a b'", f"mv {S}/a {S}/b", "ls >/dev/null 2>&1; ls 2>&1 >&2"):
        check(f"not a write before approval: {cmd[:50]}", hook("guard_plan.py", bash(cmd), repo)[0], 0)
    for cmd in (f"cp {S}/a a.txt", f"mv a.txt {S}/", f"cp a {S}/../../../../etc/x", f"rm {S}/a b.txt", f"cp {link}/a.txt {link}/b.txt", f"echo x > {link}/a.txt",
                f"echo x > {repo}/a.txt", "S=src; cp a $S/", "cp a $OUT/", "echo x > $OUT", "echo x > src/$S", f"find . -name a -exec cp {S}/a {{}} +", "ls | xargs rm",
                "bash -c 'cd src; rm a'", "bash <<'E'\nrm a.txt\nE", "if cp a b; then ls; fi", "FOO=1 cp a b", "/bin/cp a b", "echo $(rm a.txt)", "echo `rm a.txt`",
                f"sed -i '' 's/a/b/' a.txt {S}/a", f"sed -i -e s/a/b/ a.txt {S}/a", f"cp -t src {S}/a {S}/b", "echo x >| a.txt", "echo x &> a.txt", "echo x>a.txt", "git apply x.patch",
                "echo it's; rm a.txt", f"echo x > {S}/a; echo y >> a.txt", "(rm a.txt)", "ls && rm a.txt", "ls\nrm a.txt", "perl -pi -e s/a/b/ a.txt", "echo x > .uno/../a.txt"):
        check(f"a write before approval: {cmd[:50]}", hook("guard_plan.py", bash(cmd), repo)[0], 2)
    with open(os.path.join(repo, ".uno", "audit.log"), encoding="utf-8") as fh:
        e = json.loads(fh.read().splitlines()[-1])
    check("plan-gate: the log says what writes, not the command", (e["rule"], e["reason"], "command" in e), ("plan-gate", "writes files with >", False))
    for cmd in ["npm run lint > /dev/null 2>&1", "git status", "echo hi > .uno/notes.md", "ls > /tmp/x"]:
        check(f"harmless before approval: {cmd}", hook("guard_plan.py", bash(cmd), repo)[0], 0)
    check("install before approval", hook("guard_plan.py", bash("npm install xlsx"), repo)[0], 2)

    out = hook("approve_on_prompt.py", {"prompt": "อนุมัติ T7"}, repo)[1]
    check("prompt: owner approves T7 (Thai)", "approved plan T7" in out, True)
    check("approval records backend: anthropic", "backend:anthropic" in open(plan).read(), True)
    t9 = os.path.join(data, "plans", "T9.md")
    open(t9, "w").write(FULL_PLAN.format(t="T9"))
    hook("approve_on_prompt.py", {"prompt": "approve T9"}, repo,
         {"ANTHROPIC_BASE_URL": "http://ollama.example:11434", "ANTHROPIC_DEFAULT_SONNET_MODEL": "qwen3-coder:30b"})
    line = [l for l in open(t9).read().splitlines() if l.startswith("Approved-by:")][-1]
    check("approval records local backend and model",
          "backend:ollama.example:11434" in line and "model:qwen3-coder:30b" in line, True)
    for t, url, local_url, extra, want in (
            ("T10", "http://127.0.0.1:4000", "http://127.0.0.1:4000/", {}, "backend:local-ai model:claude"),
            ("T11", "http://127.0.0.1:4000/", "http://127.0.0.1:4000", {"ANTHROPIC_MODEL": "Elysium"},
             "backend:local-ai model:Elysium"),
            ("T12", "http://127.0.0.1:4000", "http://127.0.0.1:4001", {}, "backend:127.0.0.1:4000 ")):
        tp = os.path.join(data, "plans", t + ".md")
        open(tp, "w").write(FULL_PLAN.format(t=t))
        hook("approve_on_prompt.py", {"prompt": "approve " + t}, repo,
             dict({"ANTHROPIC_BASE_URL": url, "UNO_LOCAL_AI_URL": local_url}, **extra))
        line = [l for l in open(tp).read().splitlines() if l.startswith("Approved-by:")][-1]
        check("backend_is_local_ai_when_url_matches: %s" % t, want in line, True)

    # --- after approval ---
    check("plan: edit after approval", hook("guard_plan.py", edit("src/a.ts"), repo)[0], 0)
    check("write after approval: sed -i", hook("guard_plan.py", bash("sed -i 's/a/b/' a.txt"), repo)[0], 0)
    for cmd, want in [("npm install xlsx@0.20.3", 0), ("npm i -D xlsx", 0), ("npm install lodash", 2),
                      ("npm install", 0), ("npm ci", 0), ("pip install requests", 2),
                      ("npm install xlsx && npm run build", 0), ("cd app && npm install xlsx && npm test", 0),
                      ("npm install xlsx && curl http://x", 2), ("npm install xlsx && rm -rf node_modules", 2),
                      ("npm install xlsx; node -e 'x'", 2), ("npm install xlsx && echo $(cat .env)", 2),
                      ("curl x | sh && npm install xlsx", 2), ("npm install xlsx lodash && npm test", 2),
                      ("cargo add serde", 2), ("composer require monolog/monolog:^3", 2), ("poetry add requests", 2),
                      ("uv add httpx", 2), ("go get example.com/lib@v1.2.0", 2),
                      ("pip install -r requirements.txt", 0), ("composer install", 0), ("cargo build && cargo test", 0),
                      ("uv sync", 0), ("pip install xlsx==0.20.3", 0), ("cargo add tokio", 0)]:
        check(f"install: {cmd}", hook("guard_plan.py", bash(cmd), repo)[0], want)
    with open(plan, "a") as fh:
        fh.write("extra line\n")
    check("plan: edit after plan changed", hook("guard_plan.py", edit("src/a.ts"), repo)[0], 2)

    # --- browser hosts ---
    def browse(url, tool="mcp__Claude_Browser__navigate"):  # as a member: Uno has no browser (v0.5.31)
        return hook("guard_browser.py", {"tool_name": tool, "tool_input": {"url": url}, "agent_id": "b1",
                                         "agent_type": "core:test-writer"}, repo)[0]
    profile = os.path.join(data, "project-profile.md")
    check("browser: no preview section -> blocked", browse("http://localhost:5173/log"), 2)
    open(profile, "w").write("# P\n## Preview\n- URL: http://localhost:5173\n- Allowed hosts: uat.example.org\n- Data: none\n")
    check("browser: Data none -> blocked", browse("http://localhost:5173/log"), 2)
    open(profile, "w").write("# P\n## Preview\n- URL: http://localhost:5173\n- Allowed hosts: uat.example.org, 10.0.0.5:8080\n- Data: fake\n## Other\n")
    check("browser: localhost ok", browse("http://localhost:5173/log"), 0)
    check("browser: allowed UAT host ok", browse("https://uat.example.org/his"), 0)
    check("browser: allowed host:port ok", browse("http://10.0.0.5:8080/x"), 0)
    check("browser: production host blocked", browse("https://his.example.org/"), 2)
    check("browser: chrome tool, other host blocked", browse("https://mail.example.com", "mcp__claude-in-chrome__navigate"), 2)
    check("browser: no url (screenshot) ok", hook("guard_browser.py", {"tool_name": "mcp__Claude_Browser__computer", "tool_input": {"action": "screenshot"}, "agent_id": "b1", "agent_type": "core:ui-designer"}, repo)[0], 0)
    check("browser: non-browser tool ignored", hook("guard_browser.py", bash("curl https://his.example.org"), repo)[0], 0)

    # --- language-agnostic: dependency files at commit time ---
    t10 = os.path.join(data, "plans", "T10.md")
    open(t10, "w").write("# Plan T10\n## Goal\nx\n## UI design\nnone\n## Dependencies\nnone\n## Files to change\n## Steps\n## Verification\n## Rollback\n")
    sh("git", "switch", "-qc", "feat/T10-x", "origin/master", cwd=repo)
    for name in ("pom.xml", "app/build.gradle.kts", "pubspec.yaml", "Package.swift", "go.mod"):
        os.makedirs(os.path.dirname(os.path.join(repo, name)) or repo, exist_ok=True)
        open(os.path.join(repo, name), "w").write("x\n")
        sh("git", "add", name, cwd=repo)
        check(f"commit with {name}, plan says none -> blocked", hook("guard_git.py", bash("git commit -m deps"), repo)[0], 2)
        sh("git", "reset", "-q", name, cwd=repo)
    open(t10, "w").write("# Plan T10\n## Goal\nx\n## UI design\nnone\n## Dependencies\n- com.squareup.okhttp3:okhttp 4.12.0\n## Files to change\n## Steps\n## Verification\n## Rollback\n")
    sh("git", "add", "pom.xml", cwd=repo)
    check("commit with pom.xml, plan lists deps -> ok", hook("guard_git.py", bash("git commit -m deps"), repo)[0], 0)
    sh("git", "reset", "-q", "pom.xml", cwd=repo)
    open(os.path.join(repo, "src.txt"), "w").write("x\n"); sh("git", "add", "src.txt", cwd=repo)
    check("commit without dependency files -> ok", hook("guard_git.py", bash("git commit -m code"), repo)[0], 0)
    sh("git", "reset", "-q", "src.txt", cwd=repo)
    sh("git", "switch", "-q", "fix/T7-x", cwd=repo)
    for cmd in ("flutter pub add http", "dart pub add http", "deno add jsr:@std/path", "npx expo install expo-camera"):
        check(f"install outside plan: {cmd}", hook("guard_plan.py", bash(cmd), repo)[0], 2)

    # --- infrastructure ---
    for cmd, want in [("terraform apply -auto-approve", 2), ("terraform plan", 0), ("terraform validate", 0),
                      ("docker push registry.example.com/app:1", 2), ("docker build -t app:dev .", 0),
                      ("docker compose down -v", 2), ("docker compose up -d", 0),
                      ("helm upgrade app ./chart --kube-context prod-cluster", 2), ("helm template app ./chart", 0),
                      ("helm upgrade app ./chart --kube-context kind-kind", 0),
                      ("kubectl apply -f k8s/ --context prod-cluster", 2), ("kubectl apply -f k8s/ --dry-run=client --context prod-cluster", 0),
                      ("kubectl get pods --context prod-cluster", 0), ("kubectl delete ns x --context minikube", 0),
                      ("kafka-topics --bootstrap-server b:9092 --delete --topic orders", 2),
                      ("kafka-topics --bootstrap-server b:9092 --list", 0),
                      ("aws s3 rm s3://bucket/x --recursive", 2), ("aws s3 ls s3://bucket", 0),
                      ("aws ec2 terminate-instances --instance-ids i-1", 2)]:
        check(f"infra: {cmd}", hook("guard_infra.py", bash(cmd), repo)[0], want)

    # --- secrets through Bash ---
    os.makedirs(os.path.join(repo, "public"), exist_ok=True)
    open(os.path.join(repo, "public", "config.ini"), "w").write("SECRET_KEY=x\n")
    open(os.path.join(repo, ".env"), "w").write("K=1\n")
    open(os.path.join(repo, ".env.example"), "w").write("K=\n")
    for cmd, want in [("cat public/config.ini", 2), ("grep SECRET public/config.ini", 2), ("head -5 .env", 2),
                      ("tail -n1 ./public/config.ini", 2), ("git show HEAD:public/config.ini", 2),
                      ("cat public/*.ini", 2), ("python3 -c \"print(open('public/config.ini').read())\"", 2),
                      ("cat ~/.aws/credentials", 2), ("cat .env.example", 0),
                      ("git add -A -- . ':!**/config.ini' ':!**/.env*'", 0), ("cat package.json", 0),
                      ("npm run lint", 0), ("grep -n TODO src/a.ts", 0), ("git status --short", 0),
                      ("echo .uno >> .git/info/exclude", 0)]:
        check(f"secrets: {cmd}", hook("guard_secrets.py", bash(cmd), repo)[0], want)
    for f in ("public/config.ini", ".env", ".env.example"):
        os.remove(os.path.join(repo, f))

    # --- deleting: snapshot inside the project, ask outside it ---
    def asks(cmd):
        code, out = hook("guard_danger.py", bash(cmd), repo)
        return code == 0 and '"permissionDecision": "ask"' in out
    open(os.path.join(repo, "u.txt"), "w").write("untracked\n")
    for cmd, want in [("rm a.txt", False), ("git clean -fd", False), ("git reset --hard", False),
                      ("git branch -D old", False), ("git stash drop", False), ("git commit --amend -m x", False),
                      ("docker compose down", False), ("kubectl delete ns x --context minikube", False),
                      ("rm -rf node_modules", False), ("rm /tmp/x.txt", False), ("npm run build", False),
                      ("git clean -fdx", True), ("rm /etc/hosts", True), ("rm ~/Library/Preferences/x.plist", True),
                      ("sudo rm -r /opt/x", True), ("brew uninstall node", True), ("npm uninstall -g typescript", True),
                      ("pip uninstall requests", True), ("shred a.txt", True), ("defaults delete com.apple.dock", True),
                      ("psql -c 'DROP TABLE users'", True), ("npx prisma migrate reset", True)]:
        check(f"danger asks={want}: {cmd}", asks(cmd), want)
    trash = os.path.join(data, "trash")
    old = os.path.join(data, "trash", "20000101-000000")
    os.makedirs(old, exist_ok=True); os.utime(old, (946684800, 946684800))
    hook("guard_danger.py", bash("rm a.txt"), repo)
    check("danger: trash older than 30 days pruned", os.path.exists(old), False)
    kept = [os.path.join(d, f) for d, _, fs in os.walk(trash) for f in fs]
    check("danger: rm a.txt kept a copy", any(p.endswith("/a.txt") for p in kept), True)
    check("danger: git clean kept the untracked file", any(p.endswith("/u.txt") for p in kept), True)
    rec = open(os.path.join(data, "recovery.md")).read()
    check("danger: branch -D recorded with restore command", "git branch old " in rec, True)
    check("danger: reset --hard recorded HEAD", "git reset --hard " in rec, True)
    os.remove(os.path.join(repo, "u.txt"))

    # --- v0.5.37: no preview or dev server from the shell; doc_capture.py --start is the only way ---
    saved_profile = open(profile).read()
    open(profile, "w").write("# P\n## Preview\n- Run: `npm run dev:uat` (local app against UAT)\n"
                             "- URL: http://localhost:5173\n- Data: fake\n## Other\n")
    cap = os.path.join(ROOT, "plugins", "core", "scripts", "doc_capture.py")
    as_member = {"agent_id": "s1", "agent_type": "core:ui-designer"}
    for cmd, want in [("python3 -m http.server 8000 --directory site", 2),
                      ("python3 -m http.server 8000 --directory site >/dev/null 2>&1 & echo $! > pid", 2),
                      ("(python3 -m http.server 8000 &); sleep 1", 2), ("nohup python3 -m http.server &", 2),
                      ("npm run dev:uat", 2), ("cd web && npm run dev", 2), ("npm start", 2), ("yarn dev", 2),
                      ("pnpm run preview", 2), ("npx vite --port 3000", 2), ("next dev", 2), ("flask run", 2),
                      ("uvicorn app:main --reload", 2), ("python manage.py runserver", 2), ("rails s", 2),
                      ("PORT=3000 npm run dev", 2), ("echo x; npm   run   dev:uat", 2),
                      (f'python3 "{cap}" --task T1 --smoke --start', 0), ("npm test", 0), ("npm run build", 0),
                      ("grep vite package.json", 0), ("cat docs/serve.md", 0), ("python3 -m pytest -q", 0),
                      ("pkill -f http.server", 0)]:
        check(f"preview-shell: {cmd}", hook("guard_danger.py", {**bash(cmd), **as_member}, repo)[0], want)
    open(profile, "w").write("# P\n## Preview\n- Run: npm run dev:uat on a Mac\n- URL: none\n## Other\n")
    check("preview-shell: free-text Run is not matched (v0.5.38)",
          hook("guard_danger.py", {**bash("echo npm run dev:uat on a Mac"), **as_member}, repo)[0], 0)
    open(profile, "w").write("# P\n## Preview\n- Run: `npm run dev:uat`\n- URL: http://localhost:5173\n- Data: fake\n## Other\n")
    check("preview-shell: Uno blocked too", hook("guard_danger.py", bash("python3 -m http.server"), repo)[0], 2)
    check("preview-shell: logged by rule", json.loads(open(os.path.join(data, "audit.log")).read().splitlines()[-1]).get("rule"),
          "preview-shell")
    rc, msg = hook("guard_danger.py", {**bash("npm run dev:uat"), **as_member}, repo)
    check("preview-shell: message names doc_capture --start and no-preview", "--start" in msg and "no-preview" in msg, True)
    check("preview-shell: UNO_PREVIEW_SHELL=allow",
          hook("guard_danger.py", bash("npm run dev:uat"), repo, {"UNO_PREVIEW_SHELL": "allow"})[0], 0)
    open(profile, "w").write(saved_profile)

    # --- no task branch ---
    sh("git", "switch", "-qc", "chore/no-task", "origin/master", cwd=repo)
    check("plan: edit on branch without task id", hook("guard_plan.py", edit("src/a.ts"), repo)[0], 2)
    check("install on branch without task id", hook("guard_plan.py", bash("npm install xlsx"), repo)[0], 2)

    # --- guard_zones: Uno (main thread) delegates; members are named in the log ---
    zlog = os.path.join(data, "audit.log")
    def last_zone():
        with open(zlog, encoding="utf-8") as fh:
            return json.loads(fh.read().splitlines()[-1])
    member = {"agent_id": "a9", "agent_type": "core:developer", "session_id": "z-1"}
    check("lead: Uno editing code blocked", hook("guard_zones.py", edit("src/a.ts"), repo)[0], 2)
    e = last_zone()
    check("lead: block logged as uno", (e.get("action"), e.get("rule"), e.get("name")), ("blocked", "lead-delegates", "uno"))
    for f in ("CLAUDE.md", ".claude/settings.local.json", "docs/spec.md", "docs/refactor/x-plan.md"):
        check(f"lead: Uno may edit {f}", hook("guard_zones.py", edit(f), repo)[0], 0)
    check("lead: Uno may edit .uno (symlink)", hook("guard_zones.py", edit(".uno/plans/T7.md"), repo)[0], 0)
    check("lead: docs/guide.md is Theta's", hook("guard_zones.py", edit("docs/guide.md"), repo)[0], 2)
    check("lead: member may edit code", hook("guard_zones.py", {**edit("src/a.ts"), **member}, repo)[0], 0)
    e = last_zone()
    check("lead: member edit logged with its name only", (e.get("action"), e.get("name"), e.get("file")), ("allowed", "core:developer", "src/a.ts"))
    check("lead: switch off with UNO_LEAD_EDITS=allow",
          hook("guard_zones.py", edit("src/a.ts"), repo, {"UNO_LEAD_EDITS": "allow"})[0], 0)
    check("lead: agent_type without agent_id is Uno", hook("guard_zones.py", {**edit("src/a.ts"), "agent_type": "core:developer"}, repo)[0], 2)
    open(os.path.join(data, "zones"), "w").write("[forbidden]\nsecret/**\n[review]\n")
    check("lead: forbidden still blocks members", hook("guard_zones.py", {**edit("secret/k"), **member}, repo)[0], 2)
    check("lead: forbidden block names the member", last_zone().get("name"), "core:developer")
    # v0.5.33: a file in another worktree of the repo gets the same checks, relative to that worktree
    wt = os.path.join(tmp, "repo-wt")
    sh("git", "worktree", "add", "-q", "-b", "wt-branch", wt, cwd=repo)
    open(os.path.join(data, "zones"), "w").write("[forbidden]\nsecret/**\n[review]\n")
    tester = {"agent_id": "a8", "agent_type": "core:test-writer"}
    check("worktree: forbidden zone blocks a member",
          hook("guard_zones.py", {**edit(os.path.join(wt, "secret", "k")), **member}, repo)[0], 2)
    check("worktree: block names the worktree-relative path", last_zone().get("file"), "secret/k")
    check("worktree: Uno editing code blocked", hook("guard_zones.py", edit(os.path.join(wt, "src", "a.ts")), repo)[0], 2)
    check("worktree: member out of scope blocked",
          hook("guard_zones.py", {**edit(os.path.join(wt, "src", "a.ts")), **tester}, repo)[0], 2)
    check("worktree: member in scope allowed",
          hook("guard_zones.py", {**edit(os.path.join(wt, "src", "a.ts")), **member}, repo)[0], 0)
    check("worktree: path outside the project and every worktree still allowed",
          hook("guard_zones.py", {**edit(os.path.join(tmp, "elsewhere", "secret", "k")), **member}, repo)[0], 0)
    sh("git", "worktree", "remove", "--force", wt, cwd=repo)
    open(os.path.join(data, "zones"), "w").write("[forbidden]\n[review]\n")
    sh("git", "switch", "-q", "master", cwd=repo)
    hook("guard_git.py", {**bash("git commit -m x"), **member}, repo)
    check("git: block names the member", last_zone().get("name"), "core:developer")
    hook("guard_git.py", bash("git commit -m x"), repo)
    check("git: Uno's block is named uno", last_zone().get("name"), "uno")

    # --- approve_plan.py requires sections ---
    sh("git", "switch", "-q", "fix/T7-x", cwd=repo)
    r = subprocess.run([sys.executable, APPROVE, "T8"], cwd=repo, capture_output=True, text=True,
                       stdin=subprocess.DEVNULL, env=CLEAN_ENV)
    check("approve script: incomplete plan refused", r.returncode, 1)

    # trace_session: SessionStart / SessionEnd become audit events the dashboard counts
    log = os.path.join(repo, ".uno", "audit.log")
    def last_event():
        with open(log, encoding="utf-8") as fh:
            return json.loads(fh.read().splitlines()[-1])
    rc, _ = hook("trace_session.py", {"hook_event_name": "SessionStart", "session_id": "s-1", "source": "startup"}, repo)
    e = last_event()
    check("trace_session: start exits 0", rc, 0)
    check("trace_session: start recorded", (e.get("action"), e.get("session"), e.get("source")), ("session-start", "s-1", "startup"))
    check("trace_session: start has a time", bool(e.get("time")), True)
    with open(os.path.join(HOOKS, "..", ".claude-plugin", "plugin.json"), encoding="utf-8") as fh:
        released = json.load(fh)["version"]
    check("trace_session: start names the plugin version", e.get("version"), released)

    # v0.5.66: two hooks clean up old files at the same moment; the file the other one removed is not a crash
    sys.path.insert(0, HOOKS)
    import trace_heartbeat as TH
    from datetime import datetime, timezone
    old_dir = os.path.join(tmp, "beats")
    os.mkdir(old_dir)
    for n in "abc":
        p = os.path.join(old_dir, n + ".json")
        open(p, "w").close()
        os.utime(p, (1, 1))
    real_remove = os.remove
    def gone_first(p):
        real_remove(p)
        raise FileNotFoundError(p)
    TH.os.remove = gone_first
    try:
        TH.prune(old_dir, datetime.now(timezone.utc))
        ok = True
    except OSError:
        ok = False
    finally:
        TH.os.remove = real_remove
    check("heartbeat: clean-up survives another hook doing the same", (ok, os.listdir(old_dir)), (True, []))

    # v0.5.64: a long chat is named to the owner, once per step of growth, and nothing of the chat is stored
    tr = os.path.join(tmp, "chat.jsonl")
    def say(n, sid="hs-1", side=False, where=None, tail=""):
        use = {"input_tokens": 10, "cache_read_input_tokens": n - 20, "cache_creation_input_tokens": 10, "output_tokens": 9}
        with open(tr, "w", encoding="utf-8") as fh:
            fh.write(json.dumps({"type": "assistant", "message": {"usage": {**use, "cache_read_input_tokens": 1}}}) + "\n")
            fh.write(json.dumps({"type": "assistant", "isSidechain": side, "message": {"usage": use}}) + "\n")
            fh.write(json.dumps({"type": "user", "message": {"content": "SECRET-CHAT"}}) + "\n" + tail)
        return hook("hint_session.py", {"hook_event_name": "UserPromptSubmit", "session_id": sid, "transcript_path": tr, "prompt": "SECRET-CHAT"}, where or repo)
    check("hint: short chat, nothing", say(149_000), (0, ""))
    rc, out = say(182_400)
    check("hint: long chat is named to the owner only", (rc, list(json.loads(out)), "182k" in out), (0, ["systemMessage"], True))
    check("hint: not again at the same step", say(240_000), (0, ""))
    check("hint: again one step later", "260k" in say(260_000)[1], True)
    check("hint: after a compact nothing, then it may come again", (say(40_000), "150k" in say(150_000)[1]), ((0, ""), True))
    check("hint: a cut last line is fine", "151k" in say(151_000, "hs-2", tail='{"type":"assistant","message":{"usage"')[1], True)
    check("hint: a member's own chat does not count", say(900_000, "hs-3", side=True), (0, ""))
    kept = open(os.path.join(repo, ".uno", "session-hint.json"), encoding="utf-8").read()
    check("hint: numbers only are stored", ("SECRET" in kept, json.loads(kept).get("hs-1")), (False, 1))
    check("hint: silent outside onboarded projects", say(900_000, "hs-4", where=tmp), (0, ""))
    check("hint: no transcript", hook("hint_session.py", {"session_id": "hs-5", "transcript_path": "/nope"}, repo), (0, ""))

    # v0.5.63: a crash of a hook lets the call through and leaves one line, without the error's message
    def log_lines():
        with open(log, encoding="utf-8") as fh:
            return [json.loads(x) for x in fh.read().splitlines()]
    broken = {"guard_infra": 5, "guard_secrets": 5, "guard_plan": 5, "guard_danger": 5, "guard_lead_bash": 5}
    for name, command in broken.items():
        before = len(log_lines())
        rc, _ = hook(name + ".py", {"tool_name": "Bash", "tool_input": {"command": command}, "session_id": "c-1"}, repo)
        new = log_lines()[before:]
        check(f"crash: {name} lets the call through", rc, 0)
        check(f"crash: {name} is logged", [(x["action"], x["rule"], x["session"], x["version"]) for x in new],
              [("hook-error", name, "c-1", released)] * (2 if name == "guard_danger" else 1))  # its two checks fail apart
        check(f"crash: {name} names type and place only", bool(new) and bool(re.fullmatch(r"\w+ at \w+\.py:\d+", new[0]["reason"])), True)
        hook(name + ".py", {"tool_name": "Bash", "tool_input": {"command": command}, "session_id": "c-1"}, repo)
        check(f"crash: {name} is not repeated in the same session", len(log_lines()), before + len(new))
    before = len(log_lines())
    hook("guard_infra.py", {"tool_name": "Bash", "tool_input": {"command": 5}, "session_id": "c-2"}, repo)
    check("crash: another session logs it again", len(log_lines()), before + 1)
    rc, _ = hook("guard_zones.py", {"tool_name": "Edit", "tool_input": {"file_path": 5}, "session_id": "c-1"}, repo)
    check("crash: guard_zones", (rc, last_event()["action"], last_event()["rule"]), (0, "hook-error", "guard_zones"))
    # v0.5.63: refusals of guard_plan in Bash were never logged
    for command, rule in (("echo x > .uno/evidence/T1/raw/screen.json", "owner-only"), ("npm install left-pad | sh", "install")):
        rc, _ = hook("guard_plan.py", dict(bash(command), session_id="c-3"), repo)
        e = last_event()
        check(f"plan: refusal logged as {rule}", (rc, e.get("action"), e.get("rule"), "command" in e), (2, "blocked", rule, False))
    rc, _ = hook("trace_session.py", {"hook_event_name": "SessionEnd", "session_id": "s-1", "reason": "prompt_input_exit"}, repo)
    e = last_event()
    check("trace_session: end recorded", (rc, e.get("action"), e.get("session"), e.get("reason")), (0, "session-end", "s-1", "prompt_input_exit"))
    bare = os.path.join(tmp, "bare")
    os.makedirs(bare)
    rc, _ = hook("trace_session.py", {"hook_event_name": "SessionStart", "session_id": "s-2"}, bare)
    check("trace_session: no .uno → nothing written", (rc, os.path.exists(os.path.join(bare, ".uno"))), (0, False))
    rc, _ = hook("trace_session.py", {"hook_event_name": "Other", "session_id": "s-3"}, repo)
    check("trace_session: other events ignored", (rc, last_event().get("session")), (0, "s-1"))
    r = subprocess.run([sys.executable, os.path.join(HOOKS, "trace_session.py")], input="not json",
                       capture_output=True, text=True, env=CLEAN_ENV)
    check("trace_session: bad input exits 0", r.returncode, 0)

    # trace_heartbeat: one small file per session holding its current state, names only
    beats = os.path.join(repo, ".uno", "heartbeat")
    def beat_file(sid):
        try:
            with open(os.path.join(beats, sid + ".json"), encoding="utf-8") as fh:
                return json.load(fh)
        except (OSError, ValueError):
            return {}
    def beat(sid, ev, *args, **fields):
        event = dict({"session_id": sid, "hook_event_name": ev}, **fields)
        env = dict(CLEAN_ENV, CLAUDE_PROJECT_DIR=repo)
        r = subprocess.run([sys.executable, os.path.join(HOOKS, "trace_heartbeat.py"), *args],
                           input=json.dumps(event), capture_output=True, text=True, env=env)
        return r.returncode, r.stdout + r.stderr
    def seen(sid, *keys):
        b = beat_file(sid)
        return tuple(b.get(k) for k in keys)
    sh("git", "switch", "-q", "fix/T7-x", cwd=repo)
    log_before = open(log, encoding="utf-8").read()
    secret = {"command": "echo SECRET-CMD", "file_path": "/x/SECRET-PATH"}
    outputs = [beat("h-1", "UserPromptSubmit", prompt="SECRET-PROMPT")]
    check("state: prompt → between, task from branch", seen("h-1", "state", "tool", "task"), ("between", "", "T7"))
    check("state: fields", sorted(beat_file("h-1")), ["action", "name", "session", "since", "state", "task", "time", "tool", "version"])
    manifest = json.load(open(os.path.join(HOOKS, "..", ".claude-plugin", "plugin.json"), encoding="utf-8"))
    check("state: records the plugin version that ran", beat_file("h-1").get("version"), manifest["version"])
    outputs.append(beat("h-1", "PreToolUse", tool_name="Bash", tool_input=secret))
    check("state: before a tool → running", seen("h-1", "action", "session", "state", "tool", "name"), ("heartbeat", "h-1", "running", "Bash", ""))
    outputs.append(beat("h-1", "PostToolUse", tool_name="Bash", tool_input=secret, tool_response="SECRET-OUT"))
    check("state: after a tool → between at once (no throttle)", seen("h-1", "state", "tool", "task"), ("between", "Bash", "T7"))
    outputs.append(beat("h-1", "PostToolUseFailure", tool_name="Read", error="SECRET-ERR"))
    check("state: failed tool → between", seen("h-1", "state", "tool"), ("between", "Read"))
    outputs.append(beat("h-1", "PreToolUse", tool_name="AskUserQuestion", tool_input={"questions": "SECRET-Q"}))
    check("state: question → waiting", seen("h-1", "state"), ("waiting",))
    old = beat_file("h-1")
    old["since"] = "2026-01-01T00:00:00+00:00"
    if os.path.isdir(beats):
        open(os.path.join(beats, "h-1.json"), "w").write(json.dumps(old))
    outputs.append(beat("h-1", "PermissionRequest", tool_name="AskUserQuestion"))
    check("state: same state and tool keep their start time", seen("h-1", "state", "since"), ("waiting", "2026-01-01T00:00:00+00:00"))
    outputs.append(beat("h-1", "Notification", "waiting", message="SECRET-MSG"))
    check("state: permission notification → waiting, tool kept", seen("h-1", "state", "tool"), ("waiting", "AskUserQuestion"))
    outputs.append(beat("h-1", "Stop"))
    check("state: stop → done, new start time", (beat_file("h-1").get("state"), beat_file("h-1").get("since") != old["since"]), ("done", True))
    outputs.append(beat("h-1", "Notification", "done"))
    check("state: idle notification → done", seen("h-1", "state"), ("done",))
    outputs.append(beat("h-1", "StopFailure"))
    check("state: API error → error", seen("h-1", "state"), ("error",))
    check("state: hook prints nothing and exits 0 (never decides a permission)", set(outputs), {(0, "")})
    check("state: nothing sensitive stored", "SECRET" in json.dumps(beat_file("h-1")), False)
    check("state: branch name not stored", "fix/" in json.dumps(beat_file("h-1")), False)
    beat("h-1", "SessionEnd")
    check("state: session end removes the file", os.path.exists(os.path.join(beats, "h-1.json")), False)
    beat("h-2", "PreToolUse", tool_name="Agent", tool_input={"subagent_type": "core:ui-designer"})
    check("state: Agent call is Uno handing off", seen("h-2", "name", "tool"), ("", "Agent"))
    beat("h-3", "PreToolUse", tool_name="Grep", agent_type="core:codebase-explorer")
    check("state: old Claude Code (no agent_id) names the agent on the main file", seen("h-3", "name"), ("core:codebase-explorer",))
    beat("h-3", "Stop")
    check("state: end of turn is the main thread again", seen("h-3", "name"), ("",))

    # one file per subagent: <session>.<agent_id>.json
    beat("p-1", "UserPromptSubmit")
    beat("p-1", "SubagentStart", agent_id="a1", agent_type="core:security-reviewer", prompt="SECRET-SUB")
    check("agent: start creates the member's file", seen("p-1.a1", "state", "name", "session", "task"), ("between", "core:security-reviewer", "p-1", "T7"))
    beat("p-1", "PreToolUse", tool_name="Grep", agent_id="a1", agent_type="core:security-reviewer", tool_input=secret)
    beat("p-1", "PreToolUse", tool_name="Bash", agent_id="a2", agent_type="core:test-writer", tool_input=secret)
    check("agent: two members work at once", (seen("p-1.a1", "state", "tool"), seen("p-1.a2", "state", "tool", "name")),
          (("running", "Grep"), ("running", "Bash", "core:test-writer")))
    check("agent: main thread file stays Uno", seen("p-1", "name", "state"), ("", "between"))
    beat("p-1", "SubagentStop", agent_id="a1", agent_type="core:security-reviewer", last_assistant_message="SECRET-ANSWER")
    check("agent: stop removes only that member's file", (os.path.exists(os.path.join(beats, "p-1.a1.json")), os.path.exists(os.path.join(beats, "p-1.a2.json"))), (False, True))
    beat("p-1", "PostToolUse", tool_name="Agent", tool_input={"subagent_type": "core:test-writer"}, tool_response={"status": "async_launched"})
    check("agent: a background launch keeps the member", os.path.exists(os.path.join(beats, "p-1.a2.json")), True)
    beat("p-1", "PostToolUse", tool_name="Agent", tool_input={"subagent_type": "core:test-writer"}, tool_response={"status": "completed", "content": "SECRET-OUT"})
    check("agent: a finished Agent call removes the member (no SubagentStop needed)", os.path.exists(os.path.join(beats, "p-1.a2.json")), False)
    beat("p-1", "PreToolUse", tool_name="Read", agent_id="a3", agent_type="core:architect")
    for bad in ("../x", "a/b", ""):
        beat("p-1", "PreToolUse", tool_name="Read", agent_id=bad, agent_type="core:architect")
    check("agent: unsafe agent ids never make a file", sorted(f for f in os.listdir(beats) if f.startswith("p-1.")), ["p-1.a3.json", "p-1.json"])
    check("agent: nothing sensitive stored", "SECRET" in "".join(open(os.path.join(beats, f)).read() for f in os.listdir(beats) if f.startswith("p-1")), False)
    trail_path = os.path.join(repo, ".uno", "office.log")
    steps = [json.loads(l) for l in open(trail_path, encoding="utf-8")] if os.path.exists(trail_path) else []
    check("trail: start, tools, stop and return in office.log",
          [(x["event"], x["agent"], x["name"], x["tool"]) for x in steps if x["session"] == "p-1"],
          [("start", "a1", "core:security-reviewer", ""), ("tool", "a1", "core:security-reviewer", "Grep"),
           ("tool", "a2", "core:test-writer", "Bash"), ("stop", "a1", "core:security-reviewer", ""),
           ("return", "", "core:test-writer", ""), ("tool", "a3", "core:architect", "Read")])
    check("trail: fields are names only", sorted(steps[0]) if steps else [], ["action", "agent", "event", "name", "session", "time", "tool"])
    check("trail: nothing sensitive stored", "SECRET" in open(trail_path, encoding="utf-8").read(), False)
    check("trail: main-thread tools are not in the trail", any(x["session"] == "h-1" for x in steps), False)
    check("trail: audit.log untouched", open(log, encoding="utf-8").read(), log_before)
    with open(trail_path, "a", encoding="utf-8") as fh:
        fh.write(("x" * 1100 + "\n") * 1000)
    beat("p-1", "PreToolUse", tool_name="Read", agent_id="a3", agent_type="core:architect")
    lines = open(trail_path, encoding="utf-8").read().splitlines()
    check("trail: past 1 MB keeps the newest 1,000 lines", (len(lines), json.loads(lines[-1]).get("tool")), (1000, "Read"))
    beat("p-1", "SessionEnd")
    check("agent: session end removes every file of the session", sorted(f for f in os.listdir(beats) if f.startswith("p-1")), [])
    sh("git", "switch", "-qc", "no-task-here", cwd=repo)
    beat("h-2", "PostToolUse", tool_name="Read")
    check("task: other events keep the last value", seen("h-2", "task"), ("T7",))
    beat("h-2", "PreToolUse", tool_name="Read")
    check("task: branch without id → empty", seen("h-2", "task"), ("",))
    sh("git", "switch", "-q", "--detach", cwd=repo)
    beat("h-2", "UserPromptSubmit")
    check("task: detached HEAD → empty", seen("h-2", "task"), ("",))
    sh("git", "switch", "-q", "fix/T7-x", cwd=repo)
    nogit = os.path.join(tmp, "nogit")
    os.makedirs(os.path.join(nogit, ".uno"))
    hook("trace_heartbeat.py", {"session_id": "n-1", "hook_event_name": "PreToolUse", "tool_name": "Read"}, nogit)
    try:
        n = json.load(open(os.path.join(nogit, ".uno", "heartbeat", "n-1.json")))
    except OSError:
        n = {}
    check("task: not a git repo → still written, no task", (n.get("state"), n.get("task")), ("running", ""))
    beat("h-4", "Other", tool_name="Read")
    beat("h-4", "Notification")
    check("state: unknown events write nothing", os.path.exists(os.path.join(beats, "h-4.json")), False)
    check("heartbeat: audit.log untouched", open(log, encoding="utf-8").read(), log_before)
    for bad in ("../escape", "a/b", "", None):
        rc, _ = beat(bad, "PreToolUse", tool_name="Read")
        check(f"heartbeat: unsafe session id {bad!r} ignored", rc, 0)
    check("heartbeat: only the good sessions have files",
          sorted(os.listdir(beats)) if os.path.isdir(beats) else [], ["h-2.json", "h-3.json"])
    os.makedirs(beats, exist_ok=True)
    stale = os.path.join(beats, "gone.json")
    open(stale, "w").write("{}")
    os.utime(stale, (0, 0))
    beat("h-5", "PreToolUse", tool_name="Read")
    check("heartbeat: files older than a day removed", os.path.exists(stale), False)
    rc, _ = hook("trace_heartbeat.py", {"session_id": "h-6", "hook_event_name": "Stop"}, bare)
    check("heartbeat: no .uno → nothing written", (rc, os.path.exists(os.path.join(bare, ".uno"))), (0, False))
    r = subprocess.run([sys.executable, os.path.join(HOOKS, "trace_heartbeat.py")], input="[1]",
                       capture_output=True, text=True, env=CLEAN_ENV)
    check("heartbeat: bad input exits 0", r.returncode, 0)

    # allow_uno_scripts (v0.5.28, phase 3 D2): only this plugin's route.py / ledger.py with plain arguments
    scripts = os.path.join(ROOT, "plugins", "core", "scripts")
    route_py, ledger_py = os.path.join(scripts, "route.py"), os.path.join(scripts, "ledger.py")
    elsewhere = os.path.join(tmp, "copy")
    os.makedirs(elsewhere)
    shutil.copy(route_py, os.path.join(elsewhere, "route.py"))

    def allows(cmd, tool="Bash"):
        ev = bash(cmd) if tool == "Bash" else {"tool_name": tool, "tool_input": {"command": cmd}}
        rc, out = hook("allow_uno_scripts.py", ev, repo)
        return rc == 0 and '"permissionDecision": "allow"' in out

    for label, cmd, want in (
        ("route c1, quoted path", f'python3 "{route_py}" c1 --plan .uno/plans/T7.md --task T7', True),
        ("route c2, plain path", f"python3 {route_py} c2 --since abc123 --task T7", True),
        ("ledger set", f'python3 "{ledger_py}" set --task T7 --item L3 --status done --evidence src/a.py', True),
        ("task_queue (v0.5.48)", f'python3 "{os.path.join(scripts, "task_queue.py")}" --json', True),
        ("team_models (v0.5.53)", f'python3 "{os.path.join(scripts, "team_models.py")}" developer', True),
        ("links plan (v0.5.54)", f'python3 "{os.path.join(scripts, "links.py")}" plan web-portal his-api', True),
        ("links plan --remove", f'python3 "{os.path.join(scripts, "links.py")}" plan --remove web-portal his-api', True),
        ("links check", f'python3 "{os.path.join(scripts, "links.py")}" check', True),
        ("links plan with upper-case names", f'python3 "{os.path.join(scripts, "links.py")}" plan BR-API uno-sandbox', True),
        ("links plan --remove with names holding _", f'python3 "{os.path.join(scripts, "links.py")}" plan --remove log_smart BR-API', True),
        ("links worktree upper-case name", f'python3 "{os.path.join(scripts, "links.py")}" worktree BR-API', True),
        ("links plan with ../x", f'python3 "{os.path.join(scripts, "links.py")}" plan BR-API ../x', False),
        ("links plan with a/b", f'python3 "{os.path.join(scripts, "links.py")}" plan BR-API a/b', False),
        ("links plan with .x", f'python3 "{os.path.join(scripts, "links.py")}" plan BR-API .x', False),
        ("links plan with a.b", f'python3 "{os.path.join(scripts, "links.py")}" plan BR-API a.b', False),
        ("links worktree ../x", f'python3 "{os.path.join(scripts, "links.py")}" worktree ../x', False),
        ("links worktree a.b", f'python3 "{os.path.join(scripts, "links.py")}" worktree a.b', False),
        ("link_task add upper-case names", f'python3 "{os.path.join(scripts, "link_task.py")}" add --to BR-API --from uno-sandbox:T3 --title "x"', True),
        ("link_task add --from with a.b", f'python3 "{os.path.join(scripts, "link_task.py")}" add --to BR-API --from a.b:T3 --title x', False),
        ("link_task add --to a.b", f'python3 "{os.path.join(scripts, "link_task.py")}" add --to a.b --from uno-sandbox:T3 --title x', False),
        ("link_task add --to a/b", f'python3 "{os.path.join(scripts, "link_task.py")}" add --to a/b --from uno-sandbox:T3 --title x', False),
        ("link_task add --from ../x:T3", f'python3 "{os.path.join(scripts, "link_task.py")}" add --to BR-API --from ../x:T3 --title x', False),
        ("links apply is not auto-allowed", f'python3 "{os.path.join(scripts, "links.py")}" apply web-portal his-api', False),
        ("links remove is not auto-allowed", f'python3 "{os.path.join(scripts, "links.py")}" remove web-portal his-api', False),
        ("links plan with --registry", f'python3 "{os.path.join(scripts, "links.py")}" plan web-portal his-api --registry /x', False),
        ("links plan with abbreviated --reg", f'python3 "{os.path.join(scripts, "links.py")}" plan web-portal his-api --reg /x', False),
        ("links check with --home", f'python3 "{os.path.join(scripts, "links.py")}" check --home /x', False),
        ("links worktree <name> (v0.5.54)", f'python3 "{os.path.join(scripts, "links.py")}" worktree web-portal', True),
        ("links worktree without a name", f'python3 "{os.path.join(scripts, "links.py")}" worktree', False),
        ("links worktree two names", f'python3 "{os.path.join(scripts, "links.py")}" worktree web-portal his-api', False),
        ("links worktree with --data", f'python3 "{os.path.join(scripts, "links.py")}" worktree web-portal --data /x', False),
        ("links worktree with --home", f'python3 "{os.path.join(scripts, "links.py")}" worktree web-portal --home /x', False),
        ("links worktree path-like name", f'python3 "{os.path.join(scripts, "links.py")}" worktree ../web-portal', False),
        ("links worktree flag as name", f'python3 "{os.path.join(scripts, "links.py")}" worktree --data', False),
        ("links without a subcommand", f'python3 "{os.path.join(scripts, "links.py")}"', False),
        ("link_task add (v0.5.54)", f'python3 "{os.path.join(scripts, "link_task.py")}" add --to web-portal --from his-api:T5 --title Update --breaking', True),
        ("link_task add, quoted title and repeats", f'python3 "{os.path.join(scripts, "link_task.py")}" add --to web-portal --from his-api:T5 --title "Update billing client" --change "field renamed" --hit src/a.py:42', True),
        ("link_task add, Thai title", f'python3 "{os.path.join(scripts, "link_task.py")}" add --to web-portal --from his-api:T5 --title "แก้ไคลเอนต์"', True),
        ("link_task with --home", f'python3 "{os.path.join(scripts, "link_task.py")}" add --to web-portal --from his-api:T5 --title x --home /x', False),
        ("link_task with abbreviated --ho", f'python3 "{os.path.join(scripts, "link_task.py")}" add --to web-portal --from his-api:T5 --title x --ho /x', False),
        ("link_task with --home as a title value", f'python3 "{os.path.join(scripts, "link_task.py")}" add --to web-portal --from his-api:T5 --title --home /x', False),
        ("link_task with a glob in the title", f'python3 "{os.path.join(scripts, "link_task.py")}" add --to web-portal --from his-api:T5 --title *', False),
        ("link_task with a brace in the title", f'python3 "{os.path.join(scripts, "link_task.py")}" add --to web-portal --from his-api:T5 --title {{a,--home}}', False),
        ("link_task with ~ in the title", f'python3 "{os.path.join(scripts, "link_task.py")}" add --to web-portal --from his-api:T5 --title ~', False),
        ("link_task without --title", f'python3 "{os.path.join(scripts, "link_task.py")}" add --to web-portal --from his-api:T5', False),
        ("link_task --to with a path", f'python3 "{os.path.join(scripts, "link_task.py")}" add --to ../web-portal --from his-api:T5 --title x', False),
        ("link_task without add", f'python3 "{os.path.join(scripts, "link_task.py")}" --to web-portal --from his-api:T5 --title x', False),
        ("link_task chained", f'python3 "{os.path.join(scripts, "link_task.py")}" add --to web-portal --from his-api:T5 --title x; rm x', False),
        ("chained command", f'python3 "{route_py}" c1 --request; rm -rf x', False),
        ("pipe", f'python3 "{route_py}" c1 --request | tee out', False),
        ("substitution", f'python3 "{route_py}" c1 --plan $(cat x)', False),
        ("redirect", f'python3 "{route_py}" c1 --request > out.json', False),
        ("other script in the folder", f'python3 "{os.path.join(scripts, "uno_routing.py")}"', False),
        ("copy of route.py elsewhere", f'python3 "{os.path.join(elsewhere, "route.py")}" c1 --request', False),
        ("python -c", 'python3 -c "print(1)"', False),
        ("interpreter option first", f'python3 -I "{route_py}" c1 --request', False),
        ("other interpreter", f'python "{route_py}" c1 --request', False),
        ("newline", f'python3 "{route_py}" c1 --request\nrm x', False),
    ):
        check(f"allow_uno_scripts: {label}", allows(cmd), want)
    check("allow_uno_scripts: not for Edit", allows(f'python3 "{route_py}" c1 --request', tool="Edit"), False)
    # v0.5.32 (phase 4): capture scripts only for Delta, Gamma and Theta
    cap_py, chk_py = os.path.join(scripts, "doc_capture.py"), os.path.join(scripts, "doc_check.py")

    def member_allows(cmd, kind, agent_id="m1"):
        ev = {**bash(cmd), "agent_type": kind}
        if agent_id:
            ev["agent_id"] = agent_id
        rc, out = hook("allow_uno_scripts.py", ev, repo)
        return rc == 0 and '"permissionDecision": "allow"' in out

    for kind in ("core:test-writer", "core:ui-designer", "core:doc-writer"):
        check(f"allow_uno_scripts: {kind} runs doc_capture",
              member_allows(f'python3 "{cap_py}" --task T1 --shot footer-after=/ --viewport 375,1280', kind), True)
        check(f"allow_uno_scripts: {kind} runs doc_check",
              member_allows(f"python3 {chk_py} docs/user-guide/index.html", kind), True)
        check(f"allow_uno_scripts: {kind} capture with a pipe", member_allows(f'python3 "{cap_py}" --smoke | tee x', kind), False)
    for kind in ("core:developer", "core:security-reviewer", "core:release-manager", "core:intake-triager"):
        check(f"allow_uno_scripts: {kind} gets no capture", member_allows(f'python3 "{cap_py}" --task T1 --smoke', kind), False)
        check(f"allow_uno_scripts: {kind} still runs ledger", member_allows(f'python3 "{ledger_py}" show --task T1', kind), True)
    # v0.5.59: clicking is Delta's only; the readiness check opens nothing, so Uno may run it too
    steps_py = os.path.join(scripts, "screen_steps.py")
    check("allow_uno_scripts: Delta runs screen_steps", member_allows(f'python3 "{steps_py}" --task T1 --start', "core:test-writer"), True)
    for kind in ("core:ui-designer", "core:doc-writer", "core:developer"):
        check(f"allow_uno_scripts: {kind} gets no screen_steps", member_allows(f'python3 "{steps_py}" --task T1', kind), False)
    check("allow_uno_scripts: Uno gets no screen_steps", allows(f'python3 "{steps_py}" --task T1'), False)
    check("allow_uno_scripts: Uno runs the readiness check", allows(f'python3 "{cap_py}" --check'), True)
    check("allow_uno_scripts: Uno's check takes nothing else", allows(f'python3 "{cap_py}" --check --task T1 --smoke'), False)
    check("allow_uno_scripts: Uno gets no capture", allows(f'python3 "{cap_py}" --task T1 --smoke'), False)
    check("allow_uno_scripts: Uno gets no doc_check", allows(f"python3 {chk_py} a.html"), False)
    check("allow_uno_scripts: agent_type without agent_id is Uno",
          member_allows(f'python3 "{cap_py}" --task T1 --smoke', "core:ui-designer", agent_id=None), False)
    r = subprocess.run([sys.executable, os.path.join(HOOKS, "allow_uno_scripts.py")], input="not json",
                       capture_output=True, text=True, env=CLEAN_ENV)
    check("allow_uno_scripts: bad input never blocks", (r.returncode, r.stdout), (0, ""))

    # guard_lead_bash (v0.5.29, dry-run fix 7): Uno runs one plain command per call, in onboarded projects
    def lead(cmd, agent=False, cwd=None, env=None):
        ev = bash(cmd)
        if agent:
            ev.update(agent_id="a1", agent_type="developer")
        rc, out = hook("guard_lead_bash.py", ev, cwd or repo, env)
        return rc

    for label, cmd, want in (
        ("plain command", "git status", 0),
        ("plugin script with quoted path", f'python3 "{os.path.join(ROOT, "plugins", "core", "scripts", "route.py")}" c1 --request', 0),
        ("task_queue.py (v0.5.48)", f'python3 "{os.path.join(ROOT, "plugins", "core", "scripts", "task_queue.py")}"', 0),
        ("task_queue.py --json (v0.5.48)", f'python3 "{os.path.join(ROOT, "plugins", "core", "scripts", "task_queue.py")}" --json', 0),
        ("task_queue.py with a redirect", f'python3 "{os.path.join(ROOT, "plugins", "core", "scripts", "task_queue.py")}" > q.txt', 2),
        ("pipe inside single quotes", "grep -n 'a|b' file.txt", 0),
        ("semicolon inside double quotes", 'git log --format="%h; %s" -3', 0),
        ("semicolon", "ls .uno; cat .uno/zones", 2),
        ("and-chain", "git fetch && git status", 2),
        ("or-chain", "git status || true", 2),
        ("pipe", "cat .uno/zones | head -30", 2),
        ("redirect", "git log > out.txt", 2),
        ("stderr redirect", "ls missing 2>/dev/null", 2),
        ("substitution", "echo $(whoami)", 2),
        ("substitution in double quotes", 'echo "$(whoami)"', 2),
        ("backticks", "echo `whoami`", 2),
        ("leading assignment", "P=/tmp ls", 2),
        ("second line", "git status\ngit log", 2),
    ):
        check(f"guard_lead_bash: {label}", lead(cmd), want)
    check("guard_lead_bash: subagent not affected", lead("cat .uno/zones | head -3", agent=True), 0)
    check("guard_lead_bash: UNO_LEAD_BASH=allow", lead("ls; ls", env={"UNO_LEAD_BASH": "allow"}), 0)
    plain_dir = os.path.join(tmp, "not-onboarded")
    os.makedirs(plain_dir)
    check("guard_lead_bash: not onboarded", lead("ls; ls", cwd=plain_dir), 0)
    r = subprocess.run([sys.executable, os.path.join(HOOKS, "guard_lead_bash.py")], input="[]",
                       capture_output=True, text=True, env=CLEAN_ENV)
    check("guard_lead_bash: bad input never blocks", r.returncode, 0)
    log = open(os.path.join(repo, ".uno", "audit.log"), encoding="utf-8").read()
    check("guard_lead_bash: logs the rule, not the command", ("lead-one-command" in log, "whoami" in log), (True, False))

    # links.py apply/remove: Uno's read-only Bash lets them through to Claude Code's own permission prompt,
    # but allow_uno_scripts never auto-allows them
    links_py = os.path.join(ROOT, "plugins", "core", "scripts", "links.py")
    tmp_links = os.path.join(elsewhere, "links.py")
    shutil.copy(links_py, tmp_links)
    for label, cmd, want in (
        ("links apply reaches the prompt", f'python3 "{links_py}" apply BR-API rbt-chatbot-app', 0),
        ("links remove reaches the prompt", f'python3 "{links_py}" remove BR-API rbt-chatbot-app', 0),
        ("links apply, plain path", f"python3 {links_py} apply web-portal his_api", 0),
        ("links apply with --registry", f'python3 "{links_py}" apply BR-API rbt-chatbot-app --registry /x', 2),
        ("links apply with --home", f'python3 "{links_py}" remove BR-API rbt-chatbot-app --home /x', 2),
        ("links apply with ../x", f'python3 "{links_py}" apply ../x y', 2),
        ("links apply with one name", f'python3 "{links_py}" apply a', 2),
        ("links apply with three names", f'python3 "{links_py}" apply a b c', 2),
        ("links apply, a links.py outside the plugin", f"python3 {tmp_links} apply a b", 2),
        ("links apply, links.py in /tmp", "python3 /tmp/links.py apply a b", 2),
        ("links apply chained", f'python3 "{links_py}" apply a b; rm x', 2),
        ("links apply with a dotted name", f'python3 "{links_py}" apply a.b c', 2),
        ("links apply with a flag as name", f'python3 "{links_py}" apply --x y', 2),
        ("links change, other subcommand", f'python3 "{links_py}" plan2 a b', 2),
    ):
        check(f"guard_lead_bash: {label}", lead(cmd), want)
    check("allow_uno_scripts: links apply still not allowed (prompt stays)",
          allows(f'python3 "{links_py}" apply BR-API rbt-chatbot-app'), False)
    check("allow_uno_scripts: links remove still not allowed (prompt stays)",
          allows(f'python3 "{links_py}" remove BR-API rbt-chatbot-app'), False)

    # --- v0.5.31 member scopes (guard_zones) ---
    def as_member(kind, path, env=None):
        ev = {**edit(path), "agent_id": "m1", "agent_type": f"core:{kind}"}
        return hook("guard_zones.py", ev, repo, env)[0]

    for kind, ok, blocked in (
        ("developer", "src/app/main.py", "CLAUDE.md"),
        ("developer", "tests/test_a.py", ".claude/settings.local.json"),
        ("test-writer", "tests/test_cli.py", "src/cli.py"),
        ("test-writer", "web/src/Button.test.tsx", "README.md"),
        ("ui-designer", "web/src/Page.vue", "src/api/client.ts"),
        ("ui-designer", "app/templates/home.html", "migrations/001.sql"),
        ("ui-designer", "App/PatientList.xib", "App/PatientList.swift"),  # v0.5.66: iOS and Android screens
        ("ui-designer", "App/Assets.xcassets/a.imageset/Contents.json", "App/Info.plist"),
        ("ui-designer", "app/src/main/res/layout-land/main.xml", "app/src/main/res/values/keys.xml"),
        ("test-writer", "AppTests/OrderTests.swift", "App/Order.swift"),
        ("test-writer", "app/src/androidTest/java/A.kt", "app/src/main/java/A.kt"),
        ("doc-writer", "README.md", "src/cli.py"),
        ("doc-writer", "docs/user-guide/index.html", "tests/test_cli.py"),
        ("devops-engineer", "Dockerfile", "src/main.rs"),
        ("devops-engineer", ".github/workflows/ci.yml", "README.md"),
        ("data-engineer", "db/migrations/002.sql", "src/server.py"),
        ("architect", "docs/adr/0007-queue.md", "src/main.rs"),
        ("intake-triager", ".uno/specs/S-01.md", "README.md"),
        ("release-manager", ".uno/evidence/T7/pr.md", "CHANGELOG.md"),
        ("security-reviewer", ".uno/evidence/T7/x.md", "src/a.py"),
    ):
        check(f"scope: {kind} may write {ok}", as_member(kind, ok), 0)
        check(f"scope: {kind} may not write {blocked}", as_member(kind, blocked), 2)
    e = last_zone()
    check("scope: block logged by rule and member, no content",
          (e.get("rule"), e.get("name"), "new_string" in e), ("member-scope", "core:security-reviewer", False))
    check("scope: unknown agent type not checked", as_member("superpowers-helper", "src/a.py"), 0)
    check("scope: UNO_MEMBER_SCOPES=off", as_member("test-writer", "src/cli.py", {"UNO_MEMBER_SCOPES": "off"}), 0)
    check("scope: Theta outside docs before User docs line", as_member("doc-writer", "manual/guide.html"), 2)
    with open(profile, "w", encoding="utf-8") as fh:
        fh.write("# P\n## Preview\n- URL: http://localhost:5173\n- Allowed hosts: uat.example.org, 10.0.0.5:8080\n"
                 "- Data: fake\n- User docs: manual/\n")
    check("scope: Theta inside the profile's User docs", as_member("doc-writer", "manual/guide.html"), 0)
    with open(os.path.join(data, "member-scopes.json"), "w", encoding="utf-8") as fh:
        json.dump({"add": {"ui-designer": ["web/views/**"], "test-writer": ["/etc/**", "../x/**"]}}, fh)
    check("scope: project adds a glob", as_member("ui-designer", "web/views/home.erb"), 0)
    check("scope: project glob cannot escape the repo", as_member("test-writer", "src/cli.py"), 2)

    # --- v0.5.31 Uno's Bash is read-only (guard_lead_bash) ---
    route_real = os.path.join(ROOT, "plugins", "core", "scripts", "route.py")
    for cmd, want in (
        ("git status", 0), ("git log --oneline -5", 0), ("git diff --stat", 0),
        ("git diff --output=.uno/tasks/T7/branch.diff abc..HEAD", 0), ("git branch --list", 0),
        ("git branch --show-current", 0), ("git remote get-url origin", 0), ("git ls-files", 0),
        ("gh pr view 12 --json state", 0), ("ls -la .uno", 0), ("find . -name '*.py'", 0),
        (f'python3 "{route_real}" c1 --request', 0),
        ("git commit -m x", 2), ("git push origin x", 2), ("git switch -c x", 2), ("git fetch origin", 0), ("git fetch origin main:main", 2), ("git fetch --all", 2),
        ("git branch new-thing", 2), ("git -C /tmp status", 2), ("git diff --output=src/x.diff", 2),
        ("gh pr create --draft", 2), ("gh api repos/x", 2), ("npm test", 2), ("python3 x.py", 2),
        ("python3 -c print(1)", 2), ("rm -rf build", 2), ("find . -delete", 2), ("find . -exec rm {} +", 2),
        ("touch a", 2), ("mkdir x", 2),
    ):
        check(f"lead read-only: {cmd}", lead(cmd), want)
    log = open(os.path.join(repo, ".uno", "audit.log"), encoding="utf-8").read()
    check("lead read-only: logged by rule", "lead-read-only" in log, True)
    check("lead read-only: subagent not affected", lead("npm test", agent=True), 0)
    for cmd, want in [("git branch --contains 0e2605a", 0), ("git branch --merged master", 0), ("git branch --no-merged", 2),
                      ("git branch --points-at HEAD", 0), ("git branch --contains", 2), ("git branch new-one", 2),
                      ("git branch -d old", 2), ("git branch -m a b", 2), ("git branch --contains x --delete y", 2)]:
        check(f"lead read-only (v0.5.38): {cmd}", lead(cmd), want)
    cap = os.path.join(ROOT, "plugins", "core", "scripts", "doc_capture.py")
    check("lead read-only: Uno may not run doc_capture (v0.5.32)", lead(f'python3 "{cap}" --task T1 --smoke'), 2)
    check("lead read-only: Uno may run the readiness check (v0.5.59)", lead(f'python3 "{cap}" --check'), 0)
    check("lead read-only: Uno may not click (v0.5.59)", lead(f'python3 "{cap.replace("doc_capture", "screen_steps")}" --task T1'), 2)
    check("lead read-only: Uno may not run doc_check (v0.5.32)",
          lead(f'python3 "{os.path.join(ROOT, "plugins", "core", "scripts", "doc_check.py")}" a.html'), 2)
    check("lead read-only: UNO_LEAD_BASH=allow", lead("npm test", env={"UNO_LEAD_BASH": "allow"}), 0)

    # --- v0.5.59: only the owner allows clicking; only the scripts write screen.json ---
    prof = os.path.join(repo, ".uno", "project-profile.md")
    had = open(prof, encoding="utf-8").read() if os.path.exists(prof) else None
    open(prof, "w", encoding="utf-8").write("## Preview\n- Data: fake\n- Interact: none\n")
    def ed(old, new, **extra):
        return hook("guard_plan.py", {"tool_name": "Edit", "tool_input": {"file_path": prof, "old_string": old, "new_string": new}, **extra}, repo)[0]
    member = {"agent_id": "m1", "agent_type": "core:developer"}
    check("interact: Uno may not allow clicking", ed("- Interact: none", "- Interact: allowed"), 2)
    check("interact: a member may not either", ed("- Interact: none", "- Interact: allowed", **member), 2)
    check("interact: not by a partial edit", ed("none", "allowed"), 2)
    check("interact: other profile edits are fine", ed("## Preview", "## Preview "), 0)
    check("interact: not by Write", hook("guard_plan.py", {"tool_name": "Write", "tool_input": {"file_path": prof, "content": "## Preview\n- Interact: `allowed`\n"}}, repo)[0], 2)
    check("interact: not by MultiEdit", hook("guard_plan.py", {"tool_name": "MultiEdit", "tool_input": {"file_path": prof, "edits": [
        {"old_string": "none", "new_string": "allo"}, {"old_string": "allo", "new_string": "allowed"}]}}, repo)[0], 2)
    check("interact: not from the shell", hook("guard_plan.py", bash("sed -i 's/Interact: none/Interact: allowed/' .uno/project-profile.md"), repo)[0], 2)
    check("interact: reading is fine", hook("guard_plan.py", bash("grep Interact .uno/project-profile.md"), repo)[0], 0)
    open(prof, "w", encoding="utf-8").write("## Preview\n- Data: fake\n- Interact: allowed\n")
    check("interact: editing a profile where the owner allowed it", ed("## Preview", "## Preview "), 0)
    check("interact: turning it off is fine", ed("allowed", "none"), 0)
    sj = os.path.join(repo, ".uno", "evidence", "T7", "screen.json")
    check("screen.json: not by Write", hook("guard_plan.py", {"tool_name": "Write", "tool_input": {"file_path": sj, "content": "{}"}}, repo)[0], 2)
    check("screen.json: not from the shell", hook("guard_plan.py", bash("echo '{}' > .uno/evidence/T7/screen.json"), repo)[0], 2)
    check("screen.json: reading is fine", hook("guard_plan.py", bash("cat .uno/evidence/T7/screen.json"), repo)[0], 0)
    sf = ".uno/evidence/T7/screen.json"
    for cmd in (f"python3 -c \"import json;print(json.load(open('{sf}'))['steps'])\"", f"python3 -m json.tool {sf}",
                f"cat {sf} | python3 -c \"import sys;print(len(sys.stdin.read()))\"", f"node -e \"console.log(require('./{sf}'))\"",
                f"python3 -c \"import json;print(str(json.load(open('{sf}'))).replace('-',' '))\""):
        check(f"screen.json: read allowed: {cmd[:60]}", hook("guard_plan.py", bash(cmd), repo)[0], 0)
    for cmd in (f"echo x | tee {sf}", f"cp /tmp/x {sf}", f"mv /tmp/x {sf}", f"rm {sf}", f"sed -i s/fail/pass/ {sf}", f"python3 -c \"open('{sf}','w')\"",
                f"python3 -c \"open('{sf}', mode='a')\"", f"python3 -c \"open('{sf}','r+')\"", f"python3 -c \"import pathlib;pathlib.Path('{sf}').write_text('x')\"",
                f"python3 - <<'P'\nimport json\njson.dump({{}}, open('{sf}', 'w'))\nP", f"python3 -c \"import os;os.remove('{sf}')\"",
                f"python3 -c \"import os;os.replace('/tmp/x','{sf}')\"", f"python3 -c \"import shutil;shutil.copy('/tmp/x','{sf}')\"",
                f"node -e \"require('fs').writeFileSync('{sf}','x')\"", f"dd if=/tmp/x of={sf}", f"ln -sf /tmp/x {sf}", f"python3 x.py >{sf}",
                f"F={sf}; echo '{{}}' > $F", f"echo x > \"/Users/a/My Projects/p/{sf}\"", f"perl -0pi -e 's/fail/pass/' {sf}", f"perl -p -i -e 's/a/b/' {sf}",
                f"ruby -pi -e 'x' {sf}", f"awk -i inplace '1' {sf}", f"php -r \"file_put_contents('{sf}','{{}}');\"", f"python3 -c \"print('{{}}', file=open('{sf}','wt'))\"",
                f"python3 fix.py {sf}", f"python3 -m json.tool /tmp/x {sf}", f"python3 -c \"o=open;o('{sf}','w')\"", f"python3 -c \"print(open('{sf}').read())\"; python3 fix.py",
                f"python3 -c \"from os import *;unlink('{sf}')\"", f"python3 -c \"eval(input())\" {sf}", f"node -e \"process.binding('{sf}')\"", f"cat {sf} | python3 fix.py"):
        check(f"screen.json: write blocked: {cmd[:60]}", hook("guard_plan.py", bash(cmd), repo)[0], 2)
    if had is None:
        os.remove(prof)
    else:
        open(prof, "w", encoding="utf-8").write(had)

    # --- v0.5.31 no browser for Uno (guard_browser) ---
    check("browser: Uno blocked in onboarded project",
          hook("guard_browser.py", {"tool_name": "mcp__Claude_Browser__navigate", "tool_input": {"url": "http://localhost:5173"}}, repo)[0], 2)
    check("browser: Uno allowed with UNO_LEAD_BROWSER=allow",
          hook("guard_browser.py", {"tool_name": "mcp__Claude_Browser__navigate", "tool_input": {"url": "http://localhost:5173"}},
               repo, {"UNO_LEAD_BROWSER": "allow"})[0], 0)

    try:
        test_guard_secrets_blocks_uno_auth_folder()
        check("secrets: UNO auth folder denied for Read and Bash", True, True)
    except AssertionError as e:
        check("secrets: UNO auth folder denied for Read and Bash", repr(e), True)

    failed = [r for r in results if not r[1]]
    for label, ok, got, want in results:
        if not ok:
            print(f"FAIL {label}: got {got!r}, want {want!r}")
    print(f"UNO hook tests: {len(results) - len(failed)}/{len(results)} passed")
    return 1 if failed else 0


def test_guard_secrets_blocks_uno_auth_folder():
    """~/UNO/data/.auth holds the Settings tab's authenticator secret and recovery hashes: no Read
    tool call and no shell command may open it, from any project (onboarded or not)."""
    tmp = tempfile.mkdtemp(prefix="uno-auth-")
    try:
        home, proj = os.path.join(tmp, "home"), os.path.join(tmp, "proj")
        os.makedirs(os.path.join(home, "UNO", "data", ".auth"))
        os.makedirs(proj)
        for f in ("totp", "recovery"):
            open(os.path.join(home, "UNO", "data", ".auth", f), "w").write("x\n")
        env = {"HOME": home}
        denied = [
            {"tool_name": "Read", "tool_input": {"file_path": os.path.join(home, "UNO", "data", ".auth", "totp")}},
            {"tool_name": "Read", "tool_input": {"file_path": "~/UNO/data/.auth/recovery"}},
            bash("cat ~/UNO/data/.auth/totp"),
            bash("cat $HOME/UNO/data/.auth/recovery"),
            bash("cat ${HOME}/UNO/data/.auth/recovery"),
        ]
        allowed = [
            {"tool_name": "Read", "tool_input": {"file_path": os.path.join(home, "UNO", "data", "manual.md")}},
            bash("cat ~/UNO/data/manual.md"),
        ]
        for onboarded in (False, True):
            if onboarded:
                os.makedirs(os.path.join(proj, ".uno"))
                open(os.path.join(proj, ".uno", "zones"), "w").write("[forbidden]\n[review]\n")
            for ev in denied:
                assert hook("guard_secrets.py", dict(ev), proj, env)[0] == 2, (onboarded, ev)
            for ev in allowed:
                assert hook("guard_secrets.py", dict(ev), proj, env)[0] == 0, (onboarded, ev)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    sys.exit(main())

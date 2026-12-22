#!/usr/bin/env python3
"""Keep the forks of the GrapheneOS build up to date (see repos.xml).

1. sync="release": the latest stable GrapheneOS release tag is merged into our
   branch, server-side and never forced. The history of the GrapheneOS forks is
   linear between releases, so only our own changes can conflict.
2. sync="branch:<name>": that branch of the parent repo is merged.
3. When every release fork has the new release, our platform_manifest is
   regenerated from the GrapheneOS manifest of that release (manifest.py).
   After a conflict it stays on the old release, so it never mixes the two.
4. One issue per problem (label `sync-conflict`), updated on repeat, closed
   automatically once the problem is gone.
"""
import base64
import json
import os
import re
import sys
import time
import urllib.error
import urllib.request

import manifest

OWNER = "murikbmx"
DRY_RUN = os.environ.get("DRY_RUN", "false") == "true"
CHECK_TOKEN = os.environ.get("CHECK_TOKEN", "false") == "true"
SELF_REPO = os.environ["GITHUB_REPOSITORY"]
LABEL = "sync-conflict"
RELEASE_URL = "https://releases.grapheneos.org/shiba-stable"
# More new commits than this is a move to another Android version: do it by hand.
MAX_PENDING = 2000

FORK_TOKEN = os.environ["FORK_SYNC_TOKEN"]
ISSUE_TOKEN = os.environ["GITHUB_TOKEN"]


def api(method, path, token=FORK_TOKEN, body=None, ok=(200, 201, 204)):
    """Returns (status, json). Retries transient errors."""
    url = path if path.startswith("http") else f"https://api.github.com/{path}"
    data = json.dumps(body).encode() if body is not None else None
    for attempt in range(4):
        req = urllib.request.Request(url, data=data, method=method)
        req.add_header("Authorization", f"Bearer {token}")
        req.add_header("Accept", "application/vnd.github+json")
        req.add_header("X-GitHub-Api-Version", "2022-11-28")
        if data:
            req.add_header("Content-Type", "application/json")
        try:
            with urllib.request.urlopen(req, timeout=60) as r:
                raw = r.read()
                return r.status, (json.loads(raw) if raw else {})
        except urllib.error.HTTPError as e:
            raw = e.read()
            try:
                payload = json.loads(raw) if raw else {}
            except ValueError:
                payload = {"message": raw.decode(errors="replace")[:300]}
            if e.code in (500, 502, 503, 504) or (
                e.code == 403 and "rate limit" in str(payload).lower()
            ):
                time.sleep(10 * (attempt + 1))
                continue
            return e.code, payload
        except urllib.error.URLError:
            time.sleep(10 * (attempt + 1))
    return 599, {"message": "network error after retries"}


# ---------------------------------------------------------------- issues
_issues = None


def open_issues():
    global _issues
    if _issues is None:
        _issues = {}
        page = 1
        while True:
            st, js = api(
                "GET",
                f"repos/{SELF_REPO}/issues?state=open&labels={LABEL}&per_page=100&page={page}",
                token=ISSUE_TOKEN,
            )
            if st != 200 or not js:
                break
            for i in js:
                _issues[i["title"]] = i["number"]
            page += 1
    return _issues


def report_problem(title, body):
    if DRY_RUN:
        return
    issues = open_issues()
    if title in issues:
        api(
            "POST",
            f"repos/{SELF_REPO}/issues/{issues[title]}/comments",
            token=ISSUE_TOKEN,
            body={"body": f"Still failing.\n\n{body}"},
        )
    else:
        st, js = api(
            "POST",
            f"repos/{SELF_REPO}/issues",
            token=ISSUE_TOKEN,
            body={"title": title, "body": body, "labels": [LABEL]},
        )
        if st == 201:
            issues[title] = js["number"]


def resolve_problem(title):
    if DRY_RUN:
        return
    issues = open_issues()
    if title in issues:
        n = issues.pop(title)
        api(
            "POST",
            f"repos/{SELF_REPO}/issues/{n}/comments",
            token=ISSUE_TOKEN,
            body={"body": "Resolved: the sync now succeeds."},
        )
        api(
            "PATCH",
            f"repos/{SELF_REPO}/issues/{n}",
            token=ISSUE_TOKEN,
            body={"state": "closed", "state_reason": "completed"},
        )


# ---------------------------------------------------------------- sync
def compare(repo, base, head):
    st, js = api("GET", f"repos/{OWNER}/{repo}/compare/{base}...{head}")
    return js if st == 200 else None


def latest_release():
    with urllib.request.urlopen(RELEASE_URL, timeout=60) as r:
        tag = r.read().decode().split()[0]
    if not re.fullmatch(r"\d{10}", tag):
        raise ValueError(f"unexpected release: {tag!r}")
    return tag


def merge_ref(repo, parent, ref, branch):
    """Merge a tag or branch of `parent` into our `branch`. The commit is
    pinned in the fork by a temporary branch and merged server-side."""
    title = f"[graphene] {repo}: conflict with {parent}"
    st, js = api("GET", f"repos/{parent}/commits/{ref}")
    if st != 200:
        return "error", f"{parent} {ref}: {st} {js.get('message', '')}"
    sha = js["sha"]
    cmp = compare(repo, branch, sha)
    if cmp is None:
        return "error", f"compare {branch}...{sha[:12]} failed"
    pending = cmp["ahead_by"]
    if pending == 0:
        resolve_problem(title)
        return "up to date", ref
    if pending > MAX_PENDING:
        report_problem(title, f"{pending} new commits in `{ref}`: probably a new "
                              "Android version, port the changes by hand.")
        return "CONFLICT", f"{pending} commits in {ref}, by hand"
    if DRY_RUN:
        return "dry-run", f"{pending} commits from {ref}"
    tmp = f"fork-sync/{ref}"
    st, js = api("POST", f"repos/{OWNER}/{repo}/git/refs",
                 body={"ref": f"refs/heads/{tmp}", "sha": sha})
    if st == 422:  # left over from an interrupted run
        st, js = api("PATCH", f"repos/{OWNER}/{repo}/git/refs/heads/{tmp}",
                     body={"sha": sha, "force": True})
    if st not in (200, 201):
        return "error", f"temp branch: {st} {js.get('message', '')}"
    try:
        st, js = api("POST", f"repos/{OWNER}/{repo}/merges",
                     body={"base": branch, "head": tmp,
                           "commit_message": f"Merge {parent} {ref} into {branch}"})
    finally:
        api("DELETE", f"repos/{OWNER}/{repo}/git/refs/heads/{tmp}")
    if st in (201, 204):
        resolve_problem(title)
        return "merged", f"{pending} commits from {ref}"
    if st == 409:
        report_problem(
            title,
            f"Merging `{ref}` of `{parent}` into `{OWNER}/{repo}` branch `{branch}` "
            f"conflicts ({pending} commits).\n\n```\n"
            f"git fetch https://github.com/{parent} {ref}\n"
            "git merge FETCH_HEAD   # fix conflicts\n"
            f"git push https://github.com/{OWNER}/{repo} HEAD:{branch}\n```\n"
            "The manifest stays on the previous release until this is fixed.")
        return "CONFLICT", f"{pending} commits from {ref}"
    return "error", f"merge: {st} {js.get('message', '')}"


def get_file(repo, path, ref):
    st, js = api("GET", f"repos/{repo}/contents/{path}?ref={ref}")
    if st != 200:
        raise RuntimeError(f"{repo}/{path}@{ref}: {st} {js.get('message', '')}")
    return base64.b64decode(js["content"]).decode(), js["sha"]


def update_manifest(tag, conf, projects):
    upstream, _ = get_file(conf["upstream"], "default.xml", f"refs/tags/{tag}")
    text = manifest.generate(upstream, conf, projects)
    current, sha = get_file(conf["fork"], "default.xml", conf["revision"])
    if text == current:
        return "up to date", tag
    if DRY_RUN:
        return "dry-run", f"would move to {tag}"
    st, js = api("PUT", f"repos/{conf['fork']}/contents/default.xml",
                 body={"message": f"{tag}: Use murikbmx forks for modified projects",
                       "content": base64.b64encode(text.encode()).decode(),
                       "sha": sha, "branch": conf["revision"]})
    if st not in (200, 201):
        return "error", f"{st} {js.get('message', '')}"
    return "merged", f"now {tag}"


def check_token(repo, branch):
    """Create and delete a temporary branch: does the token have write access?"""
    st, js = api("GET", f"repos/{OWNER}/{repo}/git/ref/heads/{branch}")
    if st != 200:
        return "error", f"{branch}: {st} {js.get('message', '')}"
    st, js = api("POST", f"repos/{OWNER}/{repo}/git/refs",
                 body={"ref": "refs/heads/fork-sync/token-check", "sha": js["object"]["sha"]})
    if st != 201:
        return "error", f"no write access: {st} {js.get('message', '')}"
    api("DELETE", f"repos/{OWNER}/{repo}/git/refs/heads/fork-sync/token-check")
    return "up to date", "write access"


def main():
    conf, projects = manifest.load()
    rows, failed = [], False
    fork = conf["fork"].split("/", 1)[1]
    if CHECK_TOKEN:
        targets = [(p["name"], p["revision"]) for p in projects if p["sync"] != "manual"]
        for repo, branch in targets + [(fork, conf["revision"])]:
            res, note = check_token(repo, branch)
            rows.append((repo, branch, res, note))
            failed |= res == "error"
    else:
        tag = latest_release()
        release_ok = True
        for p in projects:
            repo, branch, sync = p["name"], p["revision"], p["sync"]
            if sync == "manual":
                continue
            st, info = api("GET", f"repos/{OWNER}/{repo}")
            parent = (info.get("parent") or {}).get("full_name") if st == 200 else None
            if not parent:
                res, note = "error", f"repo lookup {st}, or not a fork"
            else:
                ref = tag if sync == "release" else sync.split(":", 1)[1]
                res, note = merge_ref(repo, parent, ref, branch)
            rows.append((repo, branch, res, note))
            if res in ("CONFLICT", "error"):
                failed = True
                release_ok &= sync != "release"
        if release_ok:
            res, note = update_manifest(tag, conf, projects)
        else:
            res, note = "skipped", f"not all forks have {tag}"
        rows.append((fork, conf["revision"], res, note))
        failed |= res == "error"

    mode = "(token check)" if CHECK_TOKEN else "(dry run)" if DRY_RUN else ""
    lines = [f"### GrapheneOS fork sync {mode}", "",
             "| Repo | Branch | Result | Note |", "|---|---|---|---|"]
    lines += ["| " + " | ".join(map(str, r)) + " |" for r in rows]
    text = "\n".join(lines)
    print(text)
    if os.environ.get("GITHUB_STEP_SUMMARY"):
        with open(os.environ["GITHUB_STEP_SUMMARY"], "a") as fh:
            fh.write(text + "\n")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())

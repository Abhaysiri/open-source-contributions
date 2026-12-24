#!/usr/bin/env python3
"""Regenerate README.md with the state of every PR raised since SINCE. Needs the gh CLI and GH_TOKEN."""
import json, os, subprocess, sys
from datetime import datetime, timezone

AUTHOR = os.environ.get("PR_AUTHOR", "Abhaysiri")
SINCE = "2026-11-21"
EXCLUDE = ["sagemath/sage", "systemd/systemd", "cozystack"]  # "owner/name" excludes a repo, bare "owner" a whole org
QUERY = """query($q:String!,$after:String){search(query:$q,type:ISSUE,first:50,after:$after){
 issueCount pageInfo{hasNextPage endCursor} nodes{... on PullRequest{
  number title url state isDraft reviewDecision createdAt updatedAt repository{nameWithOwner}
  reviews(first:100){nodes{author{__typename login}}}}}}}"""
SECTIONS = {"Merged": ["merged"], "In review": ["approved", "changes requested", "in review"],
            "Open": ["open"], "Draft": ["draft"]}  # closed PRs are hidden


def status(pr):
    if pr["state"] != "OPEN":
        return pr["state"].lower()
    if pr["isDraft"]:
        return "draft"
    if pr["reviewDecision"] == "CHANGES_REQUESTED":
        return "changes requested"
    if pr["reviewDecision"] == "APPROVED":
        return "approved"
    human = any(r["author"] and r["author"]["__typename"] == "User" and r["author"]["login"] != AUTHOR
                for r in pr["reviews"]["nodes"])
    return "in review" if human else "open"


def fetch():
    prs, after = [], None
    q = f"is:pr is:public author:{AUTHOR} created:>={SINCE} sort:created-desc" + "".join(f" -{'repo' if '/' in r else 'org'}:{r}" for r in EXCLUDE)
    while True:
        args = ["gh", "api", "graphql", "-f", f"query={QUERY}", "-f", f"q={q}"]
        if after:
            args += ["-f", f"after={after}"]
        s = json.loads(subprocess.check_output(args, encoding="utf-8"))["data"]["search"]
        prs += s["nodes"]
        if not s["pageInfo"]["hasNextPage"]:
            return prs
        after = s["pageInfo"]["endCursor"]


def render(prs):
    groups = {n: sorted((p for p in prs if status(p) in sts), key=lambda p: (p['repository']['nameWithOwner'].lower(), p['number'])) for n, sts in SECTIONS.items()}
    lines = [" · ".join(f"**{len(g)}** {n.lower()}" for n, g in groups.items() if g), ""]
    for name, group in groups.items():
        if not group:
            continue
        lines += [f"## {name} ({len(group)})", "", "| PR | Title | Status | Raised |", "|---|---|---|---|"]
        for p in group:
            title = p["title"].replace("|", "\\|")
            lines.append(f"| [{p['repository']['nameWithOwner']}#{p['number']}]({p['url']}) | {title} | {status(p)} | {p['createdAt'][:10]} |")
        lines.append("")
    return "\n".join(lines)


def main():
    prs = fetch()
    if not prs:
        sys.exit("Search returned nothing; keeping the last good README.")
    body = render(prs)
    if os.path.exists("README.md") and open("README.md", encoding="utf-8").read().endswith(body):
        return print("No changes.")
    now = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    head = (f"# Open source contributions by @{AUTHOR}\n\nPull requests raised since {SINCE}. "
            f"Last changed {now}; checked every 12 hours by GitHub Actions.\n\n")
    open("README.md", "w", encoding="utf-8", newline="\n").write(head + body)
    print(f"Wrote {len(prs)} PRs.")


def selftest():
    base = {"state": "OPEN", "isDraft": False, "reviewDecision": None, "reviews": {"nodes": []}}
    assert status(base) == "open"
    assert status({**base, "isDraft": True}) == "draft"
    assert status({**base, "state": "MERGED"}) == "merged"
    bot = {"author": {"__typename": "Bot", "login": "ci"}}
    human = {"author": {"__typename": "User", "login": "someone"}}
    assert status({**base, "reviews": {"nodes": [bot]}}) == "open"
    assert status({**base, "reviews": {"nodes": [human]}}) == "in review"
    pr = {**base, "repository": {"nameWithOwner": "a/b"}, "number": 1, "url": "u", "title": "x|y", "createdAt": "2026-01-01T"}
    out = render([pr, {**pr, "state": "MERGED"}])
    assert out.index("## Merged (1)") < out.index("## Open (1)") and "x\\|y" in out
    print("ok")


if __name__ == "__main__":
    selftest() if "--selftest" in sys.argv else main()

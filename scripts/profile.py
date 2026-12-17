"""Draw the profile: the stump, the tech stack and the contact links, then update README.md.

    python scripts/profile.py                 # live: reads your GitHub data (needs GITHUB_TOKEN)
    python scripts/profile.py --demo          # sample data, no token needed
    python scripts/profile.py --data f.json   # from a snapshot saved with --save-data

Everything it draws goes to dist/. README.md is only changed between the
<!-- profile:start --> and <!-- profile:end --> markers; anything outside them (your snake) is left alone.
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import random
import re
import sys
import urllib.request
from html import escape
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import stump as ST          # noqa: E402
import sections as SE       # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
START, END = "<!-- profile:start -->", "<!-- profile:end -->"


# --------------------------------------------------------------------------- #
# GitHub data
# --------------------------------------------------------------------------- #
def gql(token: str, query: str, variables: dict | None = None) -> dict:
    req = urllib.request.Request(
        "https://api.github.com/graphql",
        data=json.dumps({"query": query, "variables": variables or {}}).encode(),
        headers={"Authorization": f"bearer {token}", "User-Agent": "stump-profile"})
    with urllib.request.urlopen(req, timeout=60) as r:
        body = json.load(r)
    if body.get("errors"):
        raise SystemExit(f"GitHub API error: {body['errors']}")
    return body["data"]


USER_Q = """
query($login: String!, $cursor: String) {
  user(login: $login) {
    name login bio location createdAt
    repositories(first: 100, after: $cursor, ownerAffiliations: OWNER, isFork: false, privacy: PUBLIC) {
      totalCount
      pageInfo { hasNextPage endCursor }
      nodes { name description createdAt pushedAt
              languages(first: 10, orderBy: {field: SIZE, direction: DESC}) { edges { size node { name } } } }
    }
  }
}"""


def fetch(login: str, token: str, today: dt.date) -> dict:
    """A snapshot of everything the drawings need, in plain JSON."""
    user, repos, cursor = None, [], None
    while True:
        u = gql(token, USER_Q, {"login": login, "cursor": cursor})["user"]
        if u is None:
            raise SystemExit(f"No GitHub user named {login}")
        user = user or u
        repos += u["repositories"]["nodes"]
        if not u["repositories"]["pageInfo"]["hasNextPage"]:
            break
        cursor = u["repositories"]["pageInfo"]["endCursor"]
    joined = dt.date.fromisoformat(user["createdAt"][:10])
    first = max(joined.year, today.year - 24)
    aliases = "\n".join(
        f'y{y}: contributionsCollection(from: "{y}-01-01T00:00:00Z", to: "{min(dt.date(y, 12, 31), today)}T23:59:59Z") '
        f'{{ contributionCalendar {{ weeks {{ contributionDays {{ date contributionCount }} }} }} }}'
        for y in range(first, today.year + 1))
    cal = gql(token, f'query($login: String!) {{ user(login: $login) {{ {aliases} }} }}', {"login": login})["user"]
    days = {}
    for v in cal.values():
        for w in v["contributionCalendar"]["weeks"]:
            for d in w["contributionDays"]:
                if d["date"] >= joined.isoformat():
                    days[d["date"]] = d["contributionCount"]
    return {
        "login": user["login"], "name": user.get("name") or "", "bio": user.get("bio") or "",
        "location": user.get("location") or "", "joined": joined.isoformat(), "days": days,
        "repo_count": user["repositories"]["totalCount"],
        "repos": [{"name": r["name"], "description": r.get("description") or "", "created": r["createdAt"][:10],
                   "pushed": (r.get("pushedAt") or r["createdAt"])[:10],
                   "languages": {e["node"]["name"]: e["size"] for e in (r.get("languages") or {}).get("edges", [])}}
                  for r in repos],
    }


def demo(cfg: dict, today: dt.date) -> dict:
    """Sample data shaped like a real account, for trying the drawings without a token."""
    rnd = random.Random(7)
    joined = today.replace(year=today.year - 3, month=9, day=4) if today.month > 9 else dt.date(today.year - 3, 9, 4)
    days, d = {}, joined
    while d <= today:
        age = (d - joined).days / 365
        busy = 0.25 + 0.9 * age
        gap = dt.date(joined.year + 1, 5, 2) <= d <= dt.date(joined.year + 1, 8, 27)
        n = 0 if gap or rnd.random() > min(.85, .3 + .2 * age) else int(rnd.expovariate(1 / (2 + 6 * busy * busy)))
        days[d.isoformat()] = n
        d += dt.timedelta(days=1)
    names = [p["repo"] for p in cfg.get("projects", [])] or ["first-project", "second-project"]
    repos = []
    for i, n in enumerate(names):
        c = today - dt.timedelta(days=60 + 110 * i)
        repos.append({"name": n, "description": "", "created": c.isoformat(), "pushed": (today - dt.timedelta(days=3 * i + 3)).isoformat(),
                      "languages": {"JavaScript": 400000 - 30000 * i, "Python": 220000 + 9000 * i, "TypeScript": 90000,
                                    "Java": 40000, "CSS": 22000, "HTML": 9000}})
    return {"login": cfg.get("login") or "your-username", "name": "", "bio": "Student, security and full-stack developer",
            "location": "India", "joined": joined.isoformat(), "days": days, "repo_count": 31, "repos": repos}


# --------------------------------------------------------------------------- #
# From snapshot + config to what the drawings take
# --------------------------------------------------------------------------- #
def short_desc(desc: str, n: int = 40) -> str:
    desc = (desc or "").strip().rstrip(".")
    for stop in (". ", ", ", " that ", " which "):
        if stop in desc[:n + 20] and desc.index(stop) > 12:
            desc = desc[:desc.index(stop)]
            break
    if len(desc) <= n:
        return desc
    out = ""
    for w in desc.split():
        if len(out) + len(w) + 1 > n:
            break
        out = f"{out} {w}".strip()
    return out.rstrip(",;:") + "…"


def languages(snap: dict, cfg: dict) -> list[list]:
    skip = {x.lower() for x in cfg.get("excludeLanguages", [])}
    tot: dict[str, int] = {}
    for r in snap["repos"]:
        for name, size in r["languages"].items():
            if name.lower() not in skip:
                tot[name] = tot.get(name, 0) + size
    return [[k, v] for k, v in sorted(tot.items(), key=lambda kv: -kv[1])]


def one_line(text: str) -> str:
    """GitHub bios can hold line breaks; a break inside README HTML ends the HTML block and shows it as text."""
    return " ".join(str(text or "").split())


def prepare(snap: dict, cfg: dict, today: dt.date) -> tuple[dict, dict, dict]:
    by_name = {r["name"].lower(): r for r in snap["repos"]}
    skills: dict = cfg.get("skills", {})
    projects = []
    for p in cfg.get("projects", []):
        r = by_name.get(p["repo"].lower())
        if not r:
            print(f"note: no public repository named {p['repo']}, skipped", file=sys.stderr)
            continue
        projects.append({"name": r["name"], "created": r["created"],
                         "lines": [s for s in p.get("skills", []) if s in skills],
                         "tagline": p.get("tagline") or short_desc(r["description"])})
    data = {"login": snap["login"], "name": one_line(cfg.get("name") or snap["name"] or snap["login"]),
            "bio": one_line(cfg.get("bio") or snap["bio"]), "location": one_line(cfg.get("location", snap["location"])),
            "joined": snap["joined"], "days": snap["days"], "repo_count": snap["repo_count"]}
    lately = ""
    if snap["repos"]:
        r = max(snap["repos"], key=lambda r: r["pushed"])
        p = dt.date.fromisoformat(r["pushed"])
        lately = f"Lately: {r['name']}, last push {p.day} {p.strftime('%b')}"
    # roots: the skills your projects use, each with its language and first tools
    used = [s for s in skills if any(s in p["lines"] for p in projects)] or list(skills)
    roots = {s: ", ".join([skills[s]["base"]] + skills[s].get("tools", [])[:2]) for s in used[:4]}
    stump_cfg = {"skills": roots, "projects": projects, "lately": cfg.get("lately", lately),
                 "status": cfg.get("status", "")}
    return data, stump_cfg, skills


# --------------------------------------------------------------------------- #
# README
# --------------------------------------------------------------------------- #
def picture(dark: str, light: str, alt: str, width: str = "100%") -> str:
    return (f'<picture><source media="(prefers-color-scheme: dark)" srcset="{dark}"/>'
            f'<source media="(prefers-color-scheme: light)" srcset="{light}"/>'
            f'<img src="{dark}" alt="{escape(alt, quote=True)}" width="{width}"/></picture>')


def contact_url(c: dict) -> str:
    url = c.get("url") or c.get("value", "")
    if "@" in url and not url.startswith(("http", "mailto:")):
        url = "mailto:" + url
    return url


def readme_block(data: dict, cfg: dict, skills: dict, contacts: list[dict], repo: str, branch: str, theme: str) -> str:
    raw = f"https://raw.githubusercontent.com/{repo}/{branch}/dist"
    alt = one_line(f"{data['name']}: {data['bio']}".strip(": "))
    out = [START, "",
           f'<a href="{raw}/stump-{theme}.svg"><img src="dist/stump-{theme}.svg" width="100%" alt="{escape(alt, quote=True)}"/></a>',
           ""]
    if skills:
        alt_s = one_line("Tech stack. " + "; ".join(f"{s}: {', '.join([v['base']] + v.get('tools', []))}" for s, v in skills.items()))
        out += ["<br/><br/>", "", picture("dist/stack-dark.svg", "dist/stack-light.svg", alt_s), ""]
    if contacts:
        out += ["<br/><br/>", "", picture("dist/contact-dark.svg", "dist/contact-light.svg",
                                         cfg.get("contactTitle", "Get in touch")), "", '<p align="left">']
        w = f"{min(24, 96 // max(len(contacts), 1))}%"
        for i, c in enumerate(contacts):
            out.append(f'<a href="{escape(contact_url(c), quote=True)}">'
                       + picture(f"dist/link-{i}-dark.svg", f"dist/link-{i}-light.svg", one_line(f"{c['label']}: {c['value']}"), w)
                       + "</a>")
        out += ["</p>", ""]
    out += [END]
    return "\n".join(out)


def update_readme(path: Path, block: str) -> bool:
    text = path.read_text() if path.exists() else ""
    if START in text and END in text:
        new = text[:text.index(START)] + block + text[text.index(END) + len(END):]
    else:
        new = block + "\n\n" + text
    if new != text:
        path.write_text(new)
        return True
    return False


# --------------------------------------------------------------------------- #
def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--demo", action="store_true")
    ap.add_argument("--data")
    ap.add_argument("--save-data")
    ap.add_argument("--today")
    ap.add_argument("--config", default=str(ROOT / "profile.config.json"))
    ap.add_argument("--repo-root", default=str(ROOT))
    a = ap.parse_args()

    cfg = json.loads(Path(a.config).read_text())
    today = dt.date.fromisoformat(a.today) if a.today else dt.datetime.now(dt.timezone.utc).date()
    login = cfg.get("login") or (os.environ.get("GITHUB_REPOSITORY", "/").split("/")[0])
    if a.data:
        snap = json.loads(Path(a.data).read_text())
    elif a.demo:
        snap = demo(cfg, today)
    else:
        token = os.environ.get("GITHUB_TOKEN") or os.environ.get("GH_TOKEN")
        if not token:
            raise SystemExit("Set GITHUB_TOKEN (or run with --demo).")
        if not login:
            raise SystemExit('Set "login" in profile.config.json.')
        snap = fetch(login, token, today)
    if a.save_data:
        Path(a.save_data).write_text(json.dumps(snap))

    root = Path(a.repo_root)
    dist = root / "dist"
    dist.mkdir(exist_ok=True)
    theme = cfg.get("theme", "blueprint")
    if theme not in ST.THEMES:
        raise SystemExit(f'"theme" must be one of {", ".join(ST.THEMES)}')
    data, stump_cfg, skills = prepare(snap, cfg, today)
    for old in dist.glob("stump-*.svg"):
        old.unlink()
    (dist / f"stump-{theme}.svg").write_text(ST.stump(data, stump_cfg, today, theme))
    langs = languages(snap, cfg)
    contacts = [c for c in cfg.get("contact", []) if c.get("value")]
    for old in dist.glob("link-*.svg"):
        old.unlink()
    for mode in ("dark", "light"):
        if skills:
            (dist / f"stack-{mode}.svg").write_text(SE.techstack_bare(langs, skills, mode))
        if contacts:
            (dist / f"contact-{mode}.svg").write_text(
                SE.contact_bare(mode, cfg.get("contactTitle", "Get in touch"), cfg.get("contactCaption", "")))
            for i, c in enumerate(contacts):
                (dist / f"link-{i}-{mode}.svg").write_text(SE.contact_link(c["label"], c["value"], mode))
    repo = os.environ.get("GITHUB_REPOSITORY") or f"{data['login']}/{data['login']}"
    branch = os.environ.get("GITHUB_REF_NAME") or cfg.get("branch", "main")
    changed = update_readme(root / "README.md", readme_block(data, cfg, skills, contacts, repo, branch, theme))
    print(f"drew {data['login']}: {sum(snap['days'].values()):,} contributions since {snap['joined']}, "
          f"{len(stump_cfg['projects'])} projects, {len(skills)} skills; README {'updated' if changed else 'unchanged'}")


if __name__ == "__main__":
    main()
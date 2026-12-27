"""Render the three public activity cards using only GitHub's REST API."""
from card_layout import layouts
from collections import Counter
from datetime import datetime
from html import escape
import json
import os
from pathlib import Path
import re
import unicodedata
from urllib.parse import urlencode
from urllib.request import Request, urlopen
from xml.etree import ElementTree
from zoneinfo import ZoneInfo

OWNER = "rikkirch"
ROOT = Path(__file__).resolve().parents[1]
BOT_MESSAGE = "chore: refresh public profile cards"
COLORS = ["#29736d", "#577da1", "#ba6c35", "#82678a"]


def api(path, **params):
    url = "https://api.github.com/" + path + "?" + urlencode(params)
    headers = {"Accept": "application/vnd.github+json",
               "Authorization": "Bearer " + os.environ["GH_TOKEN"]}
    with urlopen(Request(url, headers=headers), timeout=25) as response:
        data = json.load(response)
    if isinstance(data, dict) and data.get("incomplete_results"):
        raise RuntimeError("Incomplete GitHub search, keeping previous cards")
    return data


def collect(get=api):
    languages = Counter()
    page = 1
    while True:
        repos = get(f"users/{OWNER}/repos", type="owner", per_page=100, page=page)
        for repo in repos:
            if repo["private"] is False and repo["owner"]["login"] == OWNER:
                languages[repo["language"] or "Unclassified"] += 1
        if len(repos) < 100:
            break
        page += 1

    # GitHub commit search indexes default branches. Never publish raw messages
    # from private repositories, co-authors, automation, or unverified authors.
    matches = get("search/commits", q=f"author:{OWNER} is:public merge:false",
                  sort="author-date", order="desc", per_page=50)
    commits = []
    seen = set()
    for hit in matches["items"]:
        if hit["repository"]["private"] is not False or (hit["author"] or {}).get("login") != OWNER:
            continue
        commit = hit["commit"]
        subject = " ".join(commit["message"].partition("\n")[0].split())
        subject = "".join(c for c in subject if not unicodedata.category(c).startswith("C"))
        if not subject or subject == BOT_MESSAGE or hit["sha"] in seen:
            continue
        seen.add(hit["sha"])
        stamp = datetime.fromisoformat(commit["author"]["date"].replace("Z", "+00:00"))
        commits.append((stamp.astimezone(ZoneInfo("America/Chicago")).strftime("%b %d").upper(), subject))
        if len(commits) == 3:
            break

    def count(state):
        return get("search/issues", q=f"is:pr author:{OWNER} is:public {state}",
                   per_page=1)["total_count"]

    pulls = [count("is:open"), count("is:merged"), count("is:closed is:unmerged")]
    return languages, commits, pulls


def label(x, y, value, size=13, bold=False, color="#233e49", anchor="start"):
    weight = "bold" if bold else "normal"
    return (f'<text x="{x}" y="{y}" font-size="{size}" font-weight="{weight}" '
            f'fill="{color}" text-anchor="{anchor}">{escape(str(value))}</text>')


def dot(x, y, radius, color):
    return f'<circle cx="{x}" cy="{y}" r="{radius}" fill="{color}"/>'


def total(n, noun):
    return label(17, 76, n, 28, True) + label(26 + 16 * len(str(n)), 75, noun, color="#46616a")


def shorten(value, limit):
    # Budget extra space for wide characters. Remove control codes, including bidi overrides.
    clean = "".join(c for c in value if not unicodedata.category(c).startswith("C"))
    width = 0
    for i, c in enumerate(clean):
        width += 14 if unicodedata.east_asian_width(c) in "WF" else (
            12 if c in "MWwm@%" else 9 if c.isupper() else 7.5 if c.isascii() else 12)
        if width > limit - 14:
            return clean[:i].rstrip() + "…"
    return clean


def subject_lines(subject):
    first = shorten(subject, 205)
    if not first.endswith("…") or first == subject:
        return [first]
    split = first[:-1].rfind(" ")
    if split < 8:
        split = len(first) - 1
    rest = subject[split:].strip()
    last = shorten(rest, 205)
    if last != rest and " " in last:
        last = last.rsplit(" ", 1)[0] + "…"
    return [subject[:split].strip(), last]


def repository_card(languages):
    rows = sorted(languages.items(), key=lambda pair: (-pair[1], pair[0]))
    if len(rows) > 4:
        rows = rows[:3] + [("Other", sum(n for _, n in rows[3:]))]
    n = sum(languages.values())
    body = total(n, "public repository" if n == 1 else "public repositories")
    used = 0
    for i, (name, count) in enumerate(rows):
        color = COLORS[i]
        start = round(225 * used / n)
        used += count
        end = round(225 * used / n)
        body += f'<rect x="{17+start}" y="89" width="{max(1,end-start-3)}" height="9" rx="3" fill="{color}"/>'
        body += dot(21, 119+i*21, 4, color) + label(33, 123+i*21, shorten(name, 165))
        body += label(239, 123+i*21, count, bold=True, anchor="end")
    return f"{n} public repositories by primary language. " + ", ".join(f"{k} {v}" for k,v in rows), body


def commit_card(commits):
    if not commits:
        return "No public commits found", label(17, 82, "No public commits found")
    body = f'<path d="M22 60V{60+47*(len(commits)-1)}" stroke="#b8cbc9" stroke-width="2"/>'
    for i, (date, subject) in enumerate(commits):
        y = 60 + 47*i
        body += dot(22, y, 5, "#f6f8f7") + dot(22, y, 3.6, COLORS[0 if i else 2])
        body += label(36, y+4, date, 11, True, "#46616a")
        for line, words in enumerate(subject_lines(subject)):
            body += label(36, y+20+line*15, words, 12.5)
    return ". ".join(f"{d} {shorten(s, 480)}" for d,s in commits), body


def pull_card(counts):
    n = sum(counts)
    body = total(n, "public pull request" if n == 1 else "public pull requests")
    body += '<path d="M18 98H237" stroke="#becfce" stroke-width="2.5"/>'
    body += '<path d="M18 98H68Q83 98 95 111T122 124H237" stroke="#759e9b" stroke-width="2.5" fill="none"/>'
    body += "".join(dot(x, 98, 4, COLORS[0]) for x in (22, 67, 235))
    body += "".join(dot(x, 124, 4, COLORS[2]) for x in (124, 162, 200, 235))
    for i, (title, count) in enumerate(zip(["Open", "Merged", "Closed"], counts)):
        x = 17 + i*77
        body += label(x, 166, count, 19, True) + label(x, 187, title, 12, False, "#46616a")
    return f"{counts[0]} open, {counts[1]} merged, {counts[2]} closed without merging", body


def render(data, folder):
    cards = {"repositories": repository_card(data[0]), "commits": commit_card(data[1]),
             "pulls": pull_card(data[2])}
    result = {}
    for key, (description, body) in cards.items():
        # Keep the original illustration, frame and heading above the first text node.
        path = folder / f"activity-{key}.svg"
        source = path.read_text()
        prefix, sep, _ = source.partition("</text>")
        if not sep or "<desc " not in prefix:
            raise ValueError("Missing card header")
        prefix = re.sub(r'(<desc [^>]*>).*?</desc>', lambda m: m[1]+escape(description)+"</desc>", prefix)
        svg = prefix + sep + "\n" + body + "\n</g>\n</svg>\n"
        ElementTree.fromstring(svg)
        result[path] = svg
    grids = layouts("activity", result.values())
    result.update({folder / name: svg for name, svg in grids.items()})
    return result


if __name__ == "__main__":
    for target, svg in render(collect(), ROOT / "assets").items():
        if not target.exists() or target.read_text() != svg:
            target.write_text(svg)

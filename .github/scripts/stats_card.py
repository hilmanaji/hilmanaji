#!/usr/bin/env python3
"""
Render a GitHub stats card (SVG) that includes private contributions.

The public github-readme-stats instance only sees public activity. This card
reads the contribution calendar with our own token, so private contributions
(shown on the profile when "Private contributions" is enabled) are counted.

Usage:
  GITHUB_TOKEN=... python3 stats_card.py <username> <output.svg>
"""
import json
import os
import sys
import urllib.request
from html import escape

QUERY = """
query($login: String!) {
  user(login: $login) {
    name
    login
    contributionsCollection {
      contributionCalendar { totalContributions }
      restrictedContributionsCount
      totalCommitContributions
      totalPullRequestContributions
      totalPullRequestReviewContributions
      totalIssueContributions
    }
    repositories(ownerAffiliations: OWNER, isFork: false, first: 100) {
      nodes { stargazerCount }
    }
  }
}
"""

# same palette as github-readme-stats "transparent" theme, readable in light and dark mode
TITLE = "#006AFF"
TEXT = "#417E87"


def fetch(login, token):
    body = json.dumps({"query": QUERY, "variables": {"login": login}}).encode()
    req = urllib.request.Request(
        "https://api.github.com/graphql", data=body,
        headers={"Authorization": f"bearer {token}", "Content-Type": "application/json",
                 "User-Agent": "stats-card"})
    with urllib.request.urlopen(req, timeout=30) as r:
        data = json.load(r)
    if "errors" in data:
        raise SystemExit(f"GitHub API error: {data['errors']}")
    return data["data"]["user"]


def fmt(n):
    return f"{n:,}".replace(",", ".")


def render(user):
    c = user["contributionsCollection"]
    stars = sum(r["stargazerCount"] for r in user["repositories"]["nodes"])
    rows = [
        ("Contributions (last year):", c["contributionCalendar"]["totalContributions"]),
        ("Private Contributions:", c["restrictedContributionsCount"]),
        ("Public Commits:", c["totalCommitContributions"]),
        ("Pull Requests &amp; Reviews:", c["totalPullRequestContributions"]
         + c["totalPullRequestReviewContributions"]),
        ("Issues:", c["totalIssueContributions"]),
        ("Total Stars Earned:", stars),
    ]
    name = escape(user["name"] or user["login"])
    w, h = 400, 60 + 25 * len(rows)
    out = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="0 0 {w} {h}" '
           f'font-family="\'Segoe UI\',Ubuntu,Sans-Serif">',
           f'<text x="25" y="35" fill="{TITLE}" font-size="18" font-weight="600">{name}\'s GitHub Stats</text>']
    for i, (label, value) in enumerate(rows):
        y = 70 + i * 25
        out.append(f'<text x="25" y="{y}" fill="{TEXT}" font-size="14" font-weight="600">{label}</text>'
                   f'<text x="260" y="{y}" fill="{TEXT}" font-size="14" font-weight="700">{fmt(value)}</text>')
    out.append('</svg>')
    return "".join(out)


def main():
    if len(sys.argv) != 3:
        raise SystemExit(__doc__)
    login, path = sys.argv[1], sys.argv[2]
    token = os.environ.get("GITHUB_TOKEN")
    if not token:
        raise SystemExit("GITHUB_TOKEN is not set")
    user = fetch(login, token)
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        f.write(render(user))
    print(f"wrote {path}")


if __name__ == "__main__":
    main()

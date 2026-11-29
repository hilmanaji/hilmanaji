#!/usr/bin/env python3
"""
Render a GitHub contribution calendar as an animated PCBA (SMT line) SVG.

Each day of the last year is a pad on a PCB. Days with contributions get an
SMD component, bigger for busier days (0402 resistor -> capacitor -> SOT -> IC).
Animation loop: pick-and-place nozzle places components column by column,
the board goes through reflow, then an AOI camera scans it and shows PASS.

Usage:
  GITHUB_TOKEN=... python3 pcba_contrib.py <username> <output.svg>
  python3 pcba_contrib.py --demo <output.svg>     # random data, no network
"""
import json
import os
import random
import sys
import urllib.request
from datetime import date, timedelta

# ---------- layout ----------
CELL = 13            # grid pitch (px)
GRID_X = 46          # left offset of the grid inside the svg
GRID_Y = 52          # top offset
WEEKS = 53
WIDTH = GRID_X + WEEKS * CELL + 34
HEIGHT = GRID_Y + 7 * CELL + 62

# ---------- timeline (fractions of one loop) ----------
DUR = 16             # seconds per loop
PLACE_START, PLACE_END = 0.04, 0.58
REFLOW_START, REFLOW_END = 0.60, 0.72
AOI_START, AOI_END = 0.74, 0.86
HOLD_END = 0.97      # components disappear between HOLD_END and 1.0

# ---------- colors ----------
BOARD = "#0f4d36"
BOARD_EDGE = "#0a3a28"
COPPER = "#c9a227"
SILK = "#e8efe9"
SOLDER = "#b8bcc2"
BODY = "#1d1f22"
CAP = "#b98b5a"
CYAN = "#00B6FF"
PASS = "#3ddc84"
REFLOW = "#ff8a3d"

QUERY = """
query($login: String!) {
  user(login: $login) {
    contributionsCollection {
      contributionCalendar {
        totalContributions
        weeks { contributionDays { date weekday contributionCount contributionLevel } }
      }
    }
  }
}
"""

LEVELS = {"NONE": 0, "FIRST_QUARTILE": 1, "SECOND_QUARTILE": 2,
          "THIRD_QUARTILE": 3, "FOURTH_QUARTILE": 4}


def fetch(login, token):
    body = json.dumps({"query": QUERY, "variables": {"login": login}}).encode()
    req = urllib.request.Request(
        "https://api.github.com/graphql", data=body,
        headers={"Authorization": f"bearer {token}", "Content-Type": "application/json",
                 "User-Agent": "pcba-contrib"})
    with urllib.request.urlopen(req, timeout=30) as r:
        data = json.load(r)
    if "errors" in data:
        raise SystemExit(f"GitHub API error: {data['errors']}")
    cal = data["data"]["user"]["contributionsCollection"]["contributionCalendar"]
    weeks = [[(d["weekday"], LEVELS.get(d["contributionLevel"], 0), d["contributionCount"])
              for d in w["contributionDays"]] for w in cal["weeks"]]
    return weeks[-WEEKS:], cal["totalContributions"]


def demo():
    rnd = random.Random(7)
    weeks, total = [], 0
    for _ in range(WEEKS):
        week = []
        for wd in range(7):
            c = rnd.choice([0, 0, 0, 1, 2, 3, 5, 8, 12])
            lvl = 0 if c == 0 else (1 if c < 3 else 2 if c < 6 else 3 if c < 10 else 4)
            week.append((wd, lvl, c))
            total += c
        weeks.append(week)
    return weeks, total


def kt(*pairs):
    """keyTimes/values helper: pairs of (time, value) -> (keyTimes, values)."""
    return ";".join(f"{t:.4f}" for t, _ in pairs), ";".join(str(v) for _, v in pairs)


def appear(t_on, extra=""):
    """opacity animation: hidden until t_on, visible until HOLD_END, then fade."""
    k, v = kt((0, 0), (t_on, 0), (min(t_on + 0.006, HOLD_END), 1), (HOLD_END, 1), (1, 0))
    return (f'<animate attributeName="opacity" dur="{DUR}s" repeatCount="indefinite" '
            f'keyTimes="{k}" values="{v}" {extra}/>')


def component(x, y, level):
    """SMD part centred in a cell at (x, y) = cell top-left."""
    cx, cy = x + CELL / 2, y + CELL / 2
    if level == 1:   # 0402 resistor
        return (f'<rect x="{cx-4}" y="{cy-2}" width="8" height="4" fill="{BODY}"/>'
                f'<rect x="{cx-4}" y="{cy-2}" width="2" height="4" fill="{SOLDER}"/>'
                f'<rect x="{cx+2}" y="{cy-2}" width="2" height="4" fill="{SOLDER}"/>')
    if level == 2:   # 0603 capacitor
        return (f'<rect x="{cx-4.5}" y="{cy-2.5}" width="9" height="5" fill="{CAP}"/>'
                f'<rect x="{cx-4.5}" y="{cy-2.5}" width="2" height="5" fill="{SOLDER}"/>'
                f'<rect x="{cx+2.5}" y="{cy-2.5}" width="2" height="5" fill="{SOLDER}"/>')
    if level == 3:   # SOT-23
        return (f'<rect x="{cx-1}" y="{cy-5}" width="2" height="2" fill="{SOLDER}"/>'
                f'<rect x="{cx-4}" y="{cy+3}" width="2" height="2" fill="{SOLDER}"/>'
                f'<rect x="{cx+2}" y="{cy+3}" width="2" height="2" fill="{SOLDER}"/>'
                f'<rect x="{cx-4.5}" y="{cy-3}" width="9" height="6" rx="0.5" fill="{BODY}"/>')
    # level 4: QFN / IC
    pins = "".join(
        f'<rect x="{cx-5.5}" y="{cy-3.5+i*2.5}" width="1.2" height="1.2" fill="{SOLDER}"/>'
        f'<rect x="{cx+4.3}" y="{cy-3.5+i*2.5}" width="1.2" height="1.2" fill="{SOLDER}"/>'
        for i in range(3))
    return (pins + f'<rect x="{cx-4.5}" y="{cy-4.5}" width="9" height="9" rx="0.8" fill="{BODY}"/>'
            f'<circle cx="{cx-2.5}" cy="{cy-2.5}" r="0.8" fill="#6b6f75"/>')


def render(weeks, total, login):
    out = []
    a = out.append
    a(f'<svg xmlns="http://www.w3.org/2000/svg" width="{WIDTH}" height="{HEIGHT}" '
      f'viewBox="0 0 {WIDTH} {HEIGHT}" font-family="ui-monospace,SFMono-Regular,Menlo,Consolas,monospace">')

    # board
    a(f'<rect x="4" y="4" width="{WIDTH-8}" height="{HEIGHT-8}" rx="10" fill="{BOARD}" '
      f'stroke="{BOARD_EDGE}" stroke-width="3"/>')
    for hx, hy in [(16, 16), (WIDTH - 16, 16), (16, HEIGHT - 16), (WIDTH - 16, HEIGHT - 16)]:
        a(f'<circle cx="{hx}" cy="{hy}" r="6" fill="none" stroke="{COPPER}" stroke-width="2"/>'
          f'<circle cx="{hx}" cy="{hy}" r="3" fill="{BOARD_EDGE}"/>')
    # decorative traces
    ty = GRID_Y + 7 * CELL + 12
    a(f'<path d="M{GRID_X} {ty} H{GRID_X + 180} l8 8 H{GRID_X + 420} l8 -8 H{GRID_X + WEEKS*CELL}" '
      f'fill="none" stroke="{COPPER}" stroke-opacity="0.35" stroke-width="1.5"/>')
    a(f'<path d="M{GRID_X - 18} {GRID_Y} V{GRID_Y + 7*CELL}" stroke="{COPPER}" '
      f'stroke-opacity="0.35" stroke-width="1.5"/>')

    # silkscreen
    a(f'<text x="{GRID_X}" y="30" fill="{SILK}" font-size="12" font-weight="700">'
      f'{login.upper()} · CONTRIBUTION PCBA</text>')
    a(f'<text x="{WIDTH - 34}" y="30" fill="{SILK}" font-size="10" text-anchor="end" opacity="0.8">'
      f'REV {date.today().year} · LINE SMT-01</text>')
    for i, d in enumerate(["M", "W", "F"]):
        a(f'<text x="{GRID_X - 28}" y="{GRID_Y + (1 + 2*i) * CELL + 9}" fill="{SILK}" '
          f'font-size="8" opacity="0.7">{d}</text>')

    # pads + components
    n_weeks = len(weeks)
    for wi, week in enumerate(weeks):
        x = GRID_X + wi * CELL
        t_on = PLACE_START + (PLACE_END - PLACE_START) * (wi + 0.5) / n_weeks
        parts = []
        for wd, level, _ in week:
            y = GRID_Y + wd * CELL
            a(f'<rect x="{x+2}" y="{y+2}" width="{CELL-4}" height="{CELL-4}" rx="1" '
              f'fill="{COPPER}" opacity="0.18"/>')
            if level:
                parts.append(component(x, y, level))
        if parts:
            a(f'<g opacity="0">{"".join(parts)}{appear(t_on)}</g>')

    # pick-and-place head: steps column by column, then parks
    xs = [(0, GRID_X - 12)]
    for wi in range(n_weeks):
        t = PLACE_START + (PLACE_END - PLACE_START) * wi / n_weeks
        xs.append((t, GRID_X + wi * CELL + CELL / 2 - 5))
    xs += [(PLACE_END, GRID_X + (n_weeks - 1) * CELL + CELL / 2 - 5), (PLACE_END + 0.04, GRID_X - 12), (1, GRID_X - 12)]  # back to home
    k, v = kt(*xs)
    a(f'<g><rect y="{GRID_Y - 14}" width="10" height="7" rx="2" fill="{CYAN}">'
      f'<animate attributeName="x" dur="{DUR}s" repeatCount="indefinite" calcMode="linear" keyTimes="{k}" values="{v}"/></rect>'
      f'<rect y="{GRID_Y - 7}" width="2" height="5" fill="{SILK}">'
      f'<animate attributeName="x" dur="{DUR}s" repeatCount="indefinite" calcMode="linear" keyTimes="{k}" '
      f'values="{";".join(str(float(val) + 4) for _, val in xs)}"/></rect></g>')
    a(f'<line x1="{GRID_X - 12}" y1="{GRID_Y - 14}" x2="{GRID_X + n_weeks*CELL + 14}" y2="{GRID_Y - 14}" '
      f'stroke="{SILK}" stroke-opacity="0.25" stroke-width="1"/>')

    # reflow glow
    k, v = kt((0, 0), (REFLOW_START, 0), ((REFLOW_START + REFLOW_END) / 2, 0.28), (REFLOW_END, 0), (1, 0))
    a(f'<rect x="{GRID_X - 4}" y="{GRID_Y - 4}" width="{n_weeks*CELL + 8}" height="{7*CELL + 8}" rx="4" '
      f'fill="{REFLOW}" opacity="0"><animate attributeName="opacity" dur="{DUR}s" repeatCount="indefinite" '
      f'keyTimes="{k}" values="{v}"/></rect>')

    # AOI scan line
    k, v = kt((0, GRID_X - 6), (AOI_START, GRID_X - 6), (AOI_END, GRID_X + n_weeks * CELL + 4), (1, GRID_X + n_weeks * CELL + 4))
    ko, vo = kt((0, 0), (AOI_START, 0), (AOI_START + 0.005, 0.9), (AOI_END, 0.9), (AOI_END + 0.005, 0), (1, 0))
    a(f'<rect y="{GRID_Y - 6}" width="3" height="{7*CELL + 12}" fill="{CYAN}" opacity="0">'
      f'<animate attributeName="x" dur="{DUR}s" repeatCount="indefinite" keyTimes="{k}" values="{v}"/>'
      f'<animate attributeName="opacity" dur="{DUR}s" repeatCount="indefinite" keyTimes="{ko}" values="{vo}"/></rect>')

    # status bar (one label per stage)
    sy = HEIGHT - 20
    stages = [
        (0, PLACE_START, "STANDBY", SILK),
        (PLACE_START, PLACE_END, "PICK &amp; PLACE ▸ MOUNTING COMPONENTS", CYAN),
        (PLACE_END, AOI_START, "REFLOW ▸ 245 °C PEAK", REFLOW),
        (AOI_START, AOI_END, "AOI ▸ INSPECTING", CYAN),
        (AOI_END, 1.0, f"AOI PASS ✓ · {total:,} CONTRIBUTIONS".replace(",", "."), PASS),
    ]
    for t0, t1, label, color in stages:
        pairs = [(0, 0)]
        if t0 > 0:
            pairs.append((t0, 0))
        pairs.append((min(t0 + 0.002, 1), 1))
        if t1 < 1:
            pairs += [(t1, 1), (min(t1 + 0.002, 1), 0)]
        if pairs[-1][0] < 1:
            pairs.append((1, pairs[-1][1]))
        k, v = kt(*pairs)
        a(f'<text x="{GRID_X}" y="{sy}" fill="{color}" font-size="11" font-weight="700" opacity="0">{label}'
          f'<animate attributeName="opacity" dur="{DUR}s" repeatCount="indefinite" keyTimes="{k}" values="{v}"/></text>')

    # legend
    lx = WIDTH - 70 - 4 * 22
    a(f'<text x="{lx - 8}" y="{sy}" fill="{SILK}" font-size="8" text-anchor="end" opacity="0.7">LESS</text>')
    for i in range(1, 5):
        a(f'<g transform="translate({lx + (i-1)*22 - 2},{sy - 10})">{component(0, 0, i)}</g>')
    a(f'<text x="{WIDTH - 64}" y="{sy}" fill="{SILK}" font-size="8" opacity="0.7">MORE</text>')

    a('</svg>')
    return "".join(out)


def main():
    if len(sys.argv) != 3:
        raise SystemExit(__doc__)
    who, path = sys.argv[1], sys.argv[2]
    if who == "--demo":
        weeks, total = demo()
        login = "hilmanaji"
    else:
        token = os.environ.get("GITHUB_TOKEN")
        if not token:
            raise SystemExit("GITHUB_TOKEN is not set")
        weeks, total = fetch(who, token)
        login = who
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        f.write(render(weeks, total, login))
    print(f"wrote {path} ({total} contributions)")


if __name__ == "__main__":
    main()

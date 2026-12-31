#!/usr/bin/env python3
"""draws activity.svg: the last year of contributions, with a snake that eats them.

    GITHUB_TOKEN=... python3 assets/activity.py [login] [output file]

.github/workflows/activity.yml runs this every day. it borrows the colours and
the card look from build.py.
"""

from __future__ import annotations

import heapq
import json
import os
import sys
import urllib.request
from datetime import date

from build import AMBER, BG, CYAN, DIM, EDGE, MUTED, OUT, TEXT, svg, t

LEVELS = ["NONE", "FIRST_QUARTILE", "SECOND_QUARTILE", "THIRD_QUARTILE", "FOURTH_QUARTILE"]
SHADES = ["#121A31", "#17453F", "#23786C", "#3BB3A1", CYAN]
PITCH, CELL = 21, 17
X0, Y0 = 45, 66
LENGTH = 6  # snake segments
STEP = 0.075  # seconds per square

QUERY = """query($login: String!) { user(login: $login) { contributionsCollection { contributionCalendar {
  totalContributions weeks { contributionDays { date weekday contributionLevel } } } } } }"""


def fetch(login: str) -> dict:
    req = urllib.request.Request(
        "https://api.github.com/graphql",
        data=json.dumps({"query": QUERY, "variables": {"login": login}}).encode(),
        headers={"Authorization": f"bearer {os.environ['GITHUB_TOKEN']}"},
    )
    with urllib.request.urlopen(req, timeout=30) as r:
        reply = json.load(r)
    if reply.get("errors"):
        sys.exit(f"github said no: {reply['errors']}")
    return reply["data"]["user"]["contributionsCollection"]["contributionCalendar"]


def route(food: dict, cols: int) -> tuple[list, dict]:
    """walk the grid eating the palest squares first, and note the step each one goes on"""
    left, pos, facing = dict(food), (-1, 3), (1, 0)
    path, eaten = [pos], {}

    def walk(goals) -> None:
        nonlocal pos, facing
        # cheapest way to any goal. no u-turns, and squares due later cost extra to cross
        level = min((left[g] for g in goals if g in left), default=9)
        queue, seen = [(0, 0, pos, facing, ())], set()
        n = 0
        while queue:
            cost, _, at, way, steps = heapq.heappop(queue)
            if at in goals and steps:
                break
            if (at, way) in seen:
                continue
            seen.add((at, way))
            for d in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                nxt = (at[0] + d[0], at[1] + d[1])
                if d == (-way[0], -way[1]) or not (-2 <= nxt[0] <= cols + 1 and -1 <= nxt[1] <= 7):
                    continue
                n += 1
                extra = 6 * max(0, left.get(nxt, 0) - level) + (0.2 if d != way else 0)
                heapq.heappush(queue, (cost + 1 + extra, n, nxt, d, steps + (nxt,)))
        for nxt in steps:
            facing = (nxt[0] - pos[0], nxt[1] - pos[1])
            pos = nxt
            path.append(pos)
            if left.pop(pos, None):
                eaten[pos] = len(path) - 1

    while left:
        low = min(left.values())
        walk({p for p, lv in left.items() if lv == low})
    walk({(pos[0], 7)} if pos[1] != 7 else {(pos[0] - 1, 7)})  # leave by the bottom edge
    for goal in ((-2, 7), (-2, 3), (-1, 3)):  # and back round to the start
        if pos != goal:
            walk({goal})
    return path, eaten


def draw(cal: dict) -> str:
    weeks = cal["weeks"]
    cols, W, H = len(weeks), 1200, 288
    xy = lambda c, r: (X0 + c * PITCH, Y0 + r * PITCH)
    grid, months, last = {}, [], None
    for c, week in enumerate(weeks):
        for day in week["contributionDays"]:
            grid[c, day["weekday"]] = LEVELS.index(day["contributionLevel"])
        first = date.fromisoformat(week["contributionDays"][0]["date"])
        if first.month != last and first.day <= 7 and c < cols - 1:
            months.append((c, first.strftime("%b").lower()))
        last = first.month
    food = {p: lv for p, lv in grid.items() if lv}
    path, eaten = route(food, cols)
    total = len(path) - 1
    dur = total * STEP
    pct = lambda step: f"{100 * step / total:.2f}%"

    css, cells = [], []
    for (c, r), lv in sorted(grid.items()):
        x, y = xy(c, r)
        cells.append(f'<rect x="{x}" y="{y}" width="{CELL}" height="{CELL}" rx="4" fill="{SHADES[0]}"/>')
        if lv:
            at, back = eaten[c, r], total * (0.965 + 0.03 * c / cols)
            css.append(f"@keyframes e{c}_{r}{{0%,{pct(at)}{{opacity:1}}{pct(at + .4)},{pct(back)}{{opacity:0}}{pct(back + 3)},100%{{opacity:1}}}}")
            cells.append(f'<rect class="a" style="animation-name:e{c}_{r}" x="{x}" y="{y}" width="{CELL}" height="{CELL}" rx="4" fill="{SHADES[lv]}"/>')

    # one set of turns, shared by every segment. each one just runs a step later
    turns = [i for i in range(total + 1) if i in (0, total) or
             (path[i][0] - path[i - 1][0], path[i][1] - path[i - 1][1]) != (path[i + 1][0] - path[i][0], path[i + 1][1] - path[i][1])]
    css.append("@keyframes go{" + "".join(
        f"{pct(i)}{{transform:translate({xy(*path[i])[0]}px,{xy(*path[i])[1]}px)}}" for i in turns) + "}")
    snake = []
    for k in reversed(range(LENGTH)):
        inset = k * 0.7
        size = CELL - 2 * inset
        eyes = f'<circle cx="6" cy="6" r="1.8" fill="{BG}"/><circle cx="11" cy="6" r="1.8" fill="{BG}"/>' if k == 0 else ""
        snake.append(f'<g class="s" style="animation-delay:{(k - LENGTH) * STEP - dur + LENGTH * STEP:.3f}s"><rect x="{inset:.1f}" y="{inset:.1f}" width="{size:.1f}" height="{size:.1f}" rx="{5 if k else 6}" fill="{AMBER}" fill-opacity="{1 - k * .1:.1f}"/>{eyes}</g>')

    style = (
        f"<style>.a,.s{{animation-duration:{dur:.2f}s;animation-timing-function:linear;animation-iteration-count:infinite}}"
        f".s{{animation-name:go}}{''.join(css)}@media (prefers-reduced-motion:reduce){{.a{{animation:none}}.s{{display:none}}}}</style>"
    )
    y = H - 28
    count = f"{cal['totalContributions']:,}"
    foot = (
        f'<line x1="28" y1="{H - 58}" x2="{W - 28}" y2="{H - 58}" stroke="{EDGE}"/>'
        f'<text x="28" y="{y}" font-size="16" fill="{MUTED}"><tspan fill="{CYAN}">&gt;</tspan> <tspan fill="{TEXT}" font-weight="700">{count}</tspan> contributions in the last year</text>'
        f'<text x="{W - 190}" y="{y}" font-size="14" fill="{MUTED}" text-anchor="end">less</text>'
        + "".join(f'<rect x="{W - 180 + i * 21}" y="{y - 14}" width="{CELL}" height="{CELL}" rx="4" fill="{s}"/>' for i, s in enumerate(SHADES))
        + f'<text x="{W - 28}" y="{y}" font-size="14" fill="{MUTED}" text-anchor="end">more</text>'
    )
    labels = "".join(f'<text x="{xy(c, 0)[0]}" y="36" font-size="14" fill="{DIM}">{t(m)}</text>' for c, m in months)
    frame = f'<rect x="0.5" y="0.5" width="{W-1}" height="{H-1}" rx="16" fill="{BG}" stroke="{EDGE}"/>'
    clip = f'<clipPath id="card"><rect x="1" y="1" width="{W-2}" height="{H-2}" rx="16"/></clipPath>'
    body = style + clip + frame + labels + "".join(cells) + f'<g clip-path="url(#card)">{"".join(snake)}</g>' + foot
    print(f"{count} contributions, {len(food)} squares to eat, {total} steps, {dur:.0f}s loop")
    return svg(W, H, body, f"{count} contributions in the last year")


if __name__ == "__main__":
    login = sys.argv[1] if len(sys.argv) > 1 else "rishon-g"
    out = sys.argv[2] if len(sys.argv) > 2 else OUT / "activity.svg"
    with open(out, "w", encoding="utf-8") as f:
        f.write(draw(fetch(login)))

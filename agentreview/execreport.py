"""The monthly report for senior executives and the CEO.

Built only from the weekly status numbers (status.snapshot), so every figure can be traced to a
weekly run. One page: the overall position in a minute, the key risk indicators against their
targets, what changed, the top risks with owners, the decisions executives need to make, and
whether the control itself is working.

Status words carry the meaning; colour only repeats it. Targets are proposals for the risk
committee to set (see docs/human-oversight.md).
"""

from __future__ import annotations

import datetime as dt
import json
from dataclasses import dataclass
from pathlib import Path

GREEN, AMBER, RED = "On target", "Watch", "Action needed"
ICON = {GREEN: "🟢", AMBER: "🟠", RED: "🔴"}
RANK = {GREEN: 0, AMBER: 1, RED: 2}
CRITICAL_INVENTORY = ("shadow_agent", "unapproved_running", "decommissioned_running", "scope_drift",
                      "control_self_test")


@dataclass(frozen=True)
class Kri:
    name: str
    value: str
    previous: str
    target: str
    status: str
    meaning: str


def load_history(path: str | Path) -> list[dict]:
    p = Path(path)
    if not p.exists():
        return []
    return [json.loads(line) for line in p.read_text(encoding="utf-8").splitlines() if line.strip()]


def _count(snap: dict, section: str, *kinds: str) -> int:
    return sum(snap.get(section, {}).get(k, 0) for k in kinds)


def kris(snap: dict, prev: dict | None) -> list[Kri]:
    p = prev or {}
    live, good = snap["live"], snap["good"]
    running_unapproved = _count(snap, "agent_issues", "now_rejected") + _count(
        snap, "inventory_issues", "unapproved_running", "decommissioned_running")
    inventory = _count(snap, "inventory_issues", "shadow_agent", "scope_drift")
    overdue = _count(snap, "agent_issues", "condition_overdue")
    rereview = _count(snap, "agent_issues", "rereview_overdue")
    st = snap.get("self_test")
    ev = snap.get("evidence")
    prev_run = (_count(p, "agent_issues", "now_rejected")
                + _count(p, "inventory_issues", "unapproved_running", "decommissioned_running")) if p else None

    def was(value):
        return "–" if value is None else str(value)

    out = [
        Kri("Live agents in good standing", f"{good} of {live}", f"{p['good']} of {p['live']}" if p else "–",
            "all", GREEN if good == live else AMBER if live and good / live >= 0.9 else RED,
            "Signed, within their conditions and review dates"),
        Kri("Rejected or unapproved agents running", str(running_unapproved), was(prev_run), "0",
            GREEN if running_unapproved == 0 else RED, "An agent acting without a valid approval"),
        Kri("Shadow agents and access drift", str(inventory),
            was(_count(p, "inventory_issues", "shadow_agent", "scope_drift") if p else None), "0",
            GREEN if inventory == 0 else RED, "Found by comparing the inventory with the identity provider"),
        Kri("Fixes past their due date", str(overdue), was(_count(p, "agent_issues", "condition_overdue") if p else None),
            "0", GREEN if overdue == 0 else AMBER if overdue <= 2 else RED, "Conditions accepted at sign-off, not met"),
        Kri("Re-reviews overdue", str(rereview), was(_count(p, "agent_issues", "rereview_overdue") if p else None), "0",
            GREEN if rereview == 0 else AMBER, "Agents past their review cycle"),
    ]
    if st:
        out.append(Kri("Control self-test", f"{st[0]} of {st[1]}", f"{p['self_test'][0]} of {p['self_test'][1]}"
                       if p.get("self_test") else "–", "all caught", GREEN if st[0] == st[1] else RED,
                       "Known flaws planted each week; the review must catch every one"))
    if ev and ev[1]:
        pct = round(100 * ev[0] / ev[1])
        # A programme measure, not an incident: it is never what turns the month red.
        out.append(Kri("Claimed controls with proof linked", f"{ev[0]} of {ev[1]} ({pct}%)",
                       f"{p['evidence'][0]} of {p['evidence'][1]}" if p.get("evidence") else "–", "100% by pilot day 60",
                       GREEN if pct == 100 else AMBER,
                       "Medium and high risk: a link to the configuration that proves each claimed control"))
    return out


def _decisions(snap: dict, open_since: dict[str, str]) -> list[str]:
    asks = []
    for i in snap.get("issues", []):
        kind = i["kind"].split(":")[0]
        who = i["agent"] or i["kind"].split(":", 1)[-1]
        if kind in ("now_rejected", "unapproved_running", "decommissioned_running"):
            asks.append(f"**Stop {who} now**, or the CISO and Chief Risk Officer accept the risk in writing for a "
                        f"fixed period. {i['text']}")
        elif kind == "shadow_agent":
            asks.append(f"**Name an owner within 7 days or disable it.** {i['text']}")
        elif kind == "control_self_test":
            asks.append("**Hold new agent approvals** until the review is fixed: it no longer catches every "
                        "known flaw.")
        elif kind == "condition_overdue" and open_since.get(f"{i['agent']}:{i['kind']}"):
            asks.append(f"**Escalate {i['agent']} to its business owner:** {i['text']} Open since "
                        f"{open_since[i['agent'] + ':' + i['kind']]} (technical owner: {i['owner'] or 'none'}). The "
                        "owner sets a firm fix date or asks for a signed exception.")
    return list(dict.fromkeys(asks))


def monthly(month: str, history: list[dict], organization: str = "Acme Financial (fictional)",
            events: list[tuple] | None = None) -> str:
    """The report for one month (YYYY-MM), from the weekly snapshots."""
    in_month = [s for s in history if s["as_of"].startswith(month)]
    if not in_month:
        return f"# AI agent risk report: {month}\n\nNo weekly status ran this month: monitoring has stopped.\n"
    snap = in_month[-1]
    before = [s for s in history if s["as_of"] < in_month[0]["as_of"]]
    prev = before[-1] if before else None
    first_seen: dict[str, str] = {}
    for s in history:
        if s["as_of"] > snap["as_of"]:
            break
        for k in s.get("problems", []):
            first_seen.setdefault(k, s["as_of"])
        for k in list(first_seen):
            if k not in s.get("problems", []):
                first_seen.pop(k)
    long_open = {k: v for k, v in first_seen.items() if v < in_month[0]["as_of"]}
    ks = kris(snap, prev)
    overall = max((k.status for k in ks), key=lambda x: RANK[x])
    title_month = dt.date.fromisoformat(month + "-01").strftime("%B %Y")
    new = sorted(set(snap.get("problems", [])) - set(prev.get("problems", []) if prev else []))
    fixed = sorted(set(prev.get("problems", []) if prev else []) - set(snap.get("problems", [])))
    asks = _decisions(snap, long_open)
    live, good = snap["live"], snap["good"]
    lines = [
        f"# AI agent risk report: {title_month}", "",
        f"_{organization} · for the CEO and the executive committee · from {len(in_month)} weekly status "
        f"run{'s' if len(in_month) != 1 else ''}, the last on {snap['as_of']}_", "",
        "## In one minute", "",
        f"- **Overall: {ICON[overall]} {overall}.** {good} of {live} live AI agents are in good standing.",
        f"- {len(new)} new problem{'s' if len(new) != 1 else ''} found this month; {len(fixed)} fixed since the last "
        f"report.",
        f"- {len(asks)} decision{'s' if len(asks) != 1 else ''} needed from executives." if asks
        else "- No decisions needed from executives this month.", "",
        "## Key risk indicators", "",
        "| Indicator | This month | Last month | Target | Status | What it measures |",
        "|---|---|---|---|---|---|",
        *[f"| {k.name} | {k.value} | {k.previous} | {k.target} | {ICON[k.status]} {k.status} | {k.meaning} |"
          for k in ks], "",
    ]
    if asks:
        lines += ["## Decisions needed", "", *[f"{n}. {a}" for n, a in enumerate(asks, 1)], ""]
    top = sorted(snap.get("issues", []), key=lambda i: (i["severity"] != "critical", i["agent"], i["kind"]))[:6]
    if top:
        lines += ["## Top risks and who owns them", "", "| Agent | Problem | Owner | Open since |", "|---|---|---|---|"]
        for i in top:
            key = f"{i['agent']}:{i['kind']}" if i["agent"] else i["kind"]
            lines.append(f"| {i['agent'] or 'Inventory'} | {i['text']} | {i['owner'] or 'Unassigned'} | "
                         f"{first_seen.get(key, snap['as_of'])} |")
        lines.append("")
    if events:
        lines += ["## What happened this month", "", *[f"- {d}: {t}" for d, t in events], ""]
    if fixed:
        lines += [f"**Fixed since the last report:** {', '.join(fixed)}.", ""]
    months: dict[str, dict] = {}
    for s in history:
        if s["as_of"] <= snap["as_of"]:
            months[s["as_of"][:7]] = s
    trend = list(months.items())[-6:]
    if len(trend) > 1:
        lines += ["## Trend", "", "| Month | In good standing | Fixes past due | Inventory issues |",
                  "|---|---|---|---|"]
        for m_, s in trend:
            lines.append(f"| {m_} | {s['good']} of {s['live']} | {_count(s, 'agent_issues', 'condition_overdue')} | "
                         f"{sum(s.get('inventory_issues', {}).values())} |")
        lines.append("")
    st = snap.get("self_test")
    lines += ["## Is the control itself working?", "",
              f"- Weekly status ran {len(in_month)} time{'s' if len(in_month) != 1 else ''} this month."
              + (" A watchdog raises an alarm if a week is missed." if len(in_month) else ""),
              (f"- Self-test: {st[0]} of {st[1]} planted flaws caught." if st else
               "- Self-test: not run in this period."),
              "- Every fix is drafted by rules and applied only by the owning team; none was applied by the tool.",
              "", "_Targets are proposals for the risk committee to set. Status words carry the meaning; the "
              "colour only repeats it._", ""]
    return "\n".join(lines)

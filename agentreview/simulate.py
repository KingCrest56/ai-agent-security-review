"""Twelve fictional months: does an approval stay true?

Starting from the signed baseline, a timeline of dated events is applied to copies of the
inventory, the signed decisions and the identity-provider export. The status report runs on
each report day. Two scenarios run on the same timeline:

- A, approved and then left alone: only things that happen *to* the organization occur
  (owners leave, someone connects an unreviewed agent, access drifts) and time passes.
- B, the monthly status report is acted on: the same events, plus the scripted fixes and the
  routine responses a team makes after each report (access reviews, re-reviews, renewals).

Nothing here is a forecast. It is a test of whether the controls notice what they should.
"""

from __future__ import annotations

import copy
import datetime as dt
from dataclasses import dataclass, field
from pathlib import Path

import yaml

from . import evaluate as ev
from . import status as st
from .decision import Approval, RecordedDecision
from .manifest import Manifest, design_sha, parse_date
from .policy import Policy

ROUTINE = {"access_review_due", "new_finding:IAM-04", "model_evaluation_due", "new_finding:MOD-01",
           "identity_expiring", "rereview_due", "rereview_overdue"}


def _months(start: dt.date, n: int, day: int) -> list[dt.date]:
    out, y, mth = [], start.year, start.month
    for _ in range(n + 1):
        out.append(dt.date(y, mth, day))
        y, mth = (y + 1, 1) if mth == 12 else (y, mth + 1)
    return out


def _set(raw: dict, path: str, value) -> None:
    node = raw
    parts = path.split(".")
    for part in parts[:-1]:
        node = node.setdefault(part, {})
    if value is None:
        node.pop(parts[-1], None)
    else:
        node[parts[-1]] = value


@dataclass
class World:
    raws: dict[str, dict]
    decisions: dict[str, RecordedDecision]
    export: list[dict]
    policy: Policy
    log: list[tuple[dt.date, str]] = field(default_factory=list)

    def manifest(self, agent_id: str) -> Manifest:
        raw = self.raws[agent_id]
        return Manifest(path=agent_id, raw=raw, sha=design_sha(raw))

    def sign(self, agent_id: str, on: dt.date, note: str = "") -> None:
        m = self.manifest(agent_id)
        r = ev.review(m, self.policy, on)
        if r.recommendation == "reject":
            self.log.append((on, f"{agent_id}: sign-off refused, the review now rejects it"))
            return
        before = self.decisions.get(agent_id)
        carried = before and set(before.conditions_accepted) & {f.id for f in r.conditions}
        accepted_on = (before.conditions_accepted_on or before.decided_on) if carried else (on if r.conditions else None)
        self.decisions[agent_id] = RecordedDecision(
            agent=agent_id, manifest_sha=m.sha, decision=r.recommendation,
            approvals=tuple(Approval(role, on) for role in r.required_approvers),
            conditions_accepted=tuple(sorted({f.id for f in r.conditions})), conditions_accepted_on=accepted_on)
        self.log.append((on, f"{agent_id}: signed off ({r.recommendation.replace('_', ' ')}){' - ' + note if note else ''}"))

    def apply(self, e: dict) -> None:
        on = e["date"]
        if "set" in e:
            for path, value in e["set"].items():
                _set(self.raws[e["agent"]], path, value)
        if "export_add" in e:
            row = dict(e["export_add"])
            row["scopes"] = set(str(row["scopes"]).split())
            self.export.append(row)
        if "export_remove" in e:
            self.export = [r for r in self.export if r["identity"] != e["export_remove"]]
        if "export_scopes" in e:
            for r in self.export:
                if r["identity"] == e["export_scopes"]["identity"]:
                    r["scopes"] = set(str(e["export_scopes"]["scopes"]).split())
        if e.get("sign"):
            self.sign(e["agent"], on, e.get("note", ""))
        elif e.get("note"):
            self.log.append((on, e["note"]))

    def report(self, on: dt.date) -> st.Report:
        manifests = [self.manifest(a) for a in sorted(self.raws)]
        return st.build(manifests, self.decisions, self.export, self.policy, on)


def _routine_events(rep: st.Report, world: World, lag: int, slow: dict) -> list[dict]:
    """What a team does after reading the report: routine items only."""
    events = []
    for a in rep.live:
        kinds = {i.kind for i in a.issues}
        if not kinds & ROUTINE:
            continue
        when = rep.as_of + dt.timedelta(days=slow.get(a.id, lag))
        changes = {}
        if kinds & {"access_review_due", "new_finding:IAM-04"}:
            changes["identity.last_access_review"] = when
        if kinds & {"model_evaluation_due", "new_finding:MOD-01"}:
            changes["model.last_evaluated"] = when
        resign = bool(kinds & {"rereview_due", "rereview_overdue"})
        if "identity_expiring" in kinds:
            expires = parse_date(world.raws[a.id]["identity"].get("expires"))
            changes["identity.expires"] = dt.date(expires.year + 1, expires.month, expires.day)
            resign = True
        events.append({"date": when, "agent": a.id, "set": changes, "sign": resign, "kind": "routine",
                       "note": "routine response to the monthly report"})
    return events


@dataclass
class Month:
    on: dt.date
    live: int
    good: int
    out: list[str]
    inventory: list[str]
    keys: set[str]
    report: st.Report | None = None


def scenario(timeline: dict, manifests: list[Manifest], decisions: dict, export: list[dict], policy: Policy,
             act: bool) -> tuple[list[Month], World]:
    population = set(timeline.get("population") or [m.id for m in manifests])
    manifests = [m for m in manifests if m.id in population]
    decisions = {k: v for k, v in decisions.items() if k in population}
    world = World({m.id: copy.deepcopy(m.raw) for m in manifests}, dict(decisions), copy.deepcopy(export), policy)
    events = sorted((e for e in timeline["events"] if act or e["kind"] == "change"), key=lambda e: e["date"])
    pending = list(events)
    months = []
    lag, slow = int(timeline.get("routine_response_days", 7)), timeline.get("slow_teams") or {}
    for on in _months(timeline["start"], int(timeline["months"]), int(timeline.get("report_day", 8))):
        due = sorted((e for e in pending if e["date"] <= on), key=lambda e: e["date"])
        pending = [e for e in pending if e["date"] > on]
        for e in due:
            world.apply(e)
        rep = world.report(on)
        keys = {f"{a.id}:{i.kind}" for a in rep.live for i in a.issues if i.severity != st.WARNING}
        keys |= {i.kind for i in rep.inventory_issues}
        months.append(Month(on, len(rep.live), len(rep.live) - len(rep.out_of_compliance),
                            [a.id for a in rep.out_of_compliance], [i.text for i in rep.inventory_issues], keys, rep))
        if act:
            pending += _routine_events(rep, world, lag, slow)
    return months, world


def _table(months: list[Month]) -> list[str]:
    lines = ["| Report | Live agents | In good standing | Out of compliance | Inventory issues |",
             "|---|---|---|---|---|"]
    for mo in months:
        lines.append(f"| {mo.on} | {mo.live} | {mo.good} | {len(mo.out)}{' (' + ', '.join(mo.out) + ')' if mo.out else ''} "
                     f"| {len(mo.inventory)} |")
    return lines


def _lifetimes(months: list[Month]) -> dict[str, int]:
    """How many consecutive reports each issue stayed open."""
    spans: dict[str, int] = {}
    for i, mo in enumerate(months):
        for k in mo.keys:
            if i == 0 or k not in months[i - 1].keys:
                spans[f"{k}@{mo.on}"] = sum(1 for _ in _streak(months, i, k))
    return spans


def _streak(months, i, k):
    while i < len(months) and k in months[i].keys:
        yield months[i]
        i += 1


def run(timeline_path: Path, manifests: list[Manifest], decisions_dir: Path, export_path: Path, policy: Policy) -> str:
    timeline = yaml.safe_load(timeline_path.read_text(encoding="utf-8"))
    decisions = st.load_decisions(decisions_dir)
    export = st.read_export(export_path)
    a, _ = scenario(timeline, manifests, decisions, export, policy, act=False)
    b, world = scenario(timeline, manifests, decisions, export, policy, act=True)
    life = _lifetimes(b)
    long_open = sorted((k, n) for k, n in life.items() if n >= 2)
    first_all_out = next((m.on for m in a if m.live and m.good == 0), None)
    lines = [
        "# Twelve fictional months", "",
        "_Generated by `agentreview simulate` from [simulation/timeline.yaml](../simulation/timeline.yaml). "
        "Fictional events, fictional company._", "",
        timeline.get("intro", "").strip(), "",
        "## Scenario A: approved, then left alone", "",
        "Only the things that happen *to* the organization occur, and time passes. Nobody acts on a report.", "",
        *_table(a), "",
        f"**Result:** {a[0].good} of {a[0].live} live agents in good standing at sign-off; "
        f"{'none from ' + str(first_all_out) if first_all_out else str(a[-1].good) + ' at the end'}. "
        f"At the last report, {len(a[-1].inventory)} inventory issue(s) were still open.", "",
        "## Scenario B: the monthly status report is acted on", "",
        f"The same events, plus the scripted fixes, plus routine responses within "
        f"{timeline.get('routine_response_days', 7)} days of each report "
        f"(slower for: {', '.join(f'{k} {v} days' for k, v in (timeline.get('slow_teams') or {}).items()) or 'none'}).", "",
        *_table(b), "",
        f"**Result:** {len(life)} problems detected over the year; {len(life) - len(long_open)} were fixed before the "
        f"next report, {len(long_open)} stayed open for two or more reports"
        + (": " + "; ".join(f"`{k.split('@')[0]}` from {k.split('@')[1]} ({n} reports)" for k, n in long_open) if long_open else "")
        + ".", "",
        "## What happened in scenario B", "",
        *[f"- {d}: {t}" for d, t in sorted(world.log) if "routine response" not in t], "",
        f"Plus {sum(1 for _, t in world.log if 'routine response' in t)} routine responses (access reviews, "
        "re-reviews, identity renewals, model re-evaluations).", "",
    ]
    if timeline.get("lessons"):
        lines += ["## What this taught us", "", *[f"- {x}" for x in timeline["lessons"]], ""]
    return "\n".join(lines)


def reports(timeline_path: Path, manifests: list[Manifest], decisions_dir: Path, export_path: Path,
            policy: Policy, organization: str) -> dict[str, str]:
    """The reports executives and owners would have received in scenario B, by file name.

    One monthly executive report per month, and one weekly status (with each owner's actions) from
    the month things went most wrong. The simulation reports monthly, so each month's executive
    report rests on one status run; a real month has four or five.
    """
    from . import execreport
    timeline = yaml.safe_load(timeline_path.read_text(encoding="utf-8"))
    months, world = scenario(timeline, manifests, st.load_decisions(decisions_dir), st.read_export(export_path),
                             policy, act=True)
    results = ev.inject_faults(manifests, policy)
    self_test = [sum(r.caught for r in results), len(results)]
    history = []
    for mo in months:
        snap = st.snapshot(mo.report)
        snap["self_test"] = self_test
        history.append(snap)
    out: dict[str, str] = {}
    for i in range(1, len(months)):
        lo, hi = months[i - 1].on, months[i].on
        events = [(d, t) for d, t in sorted(world.log) if lo < d <= hi and "routine response" not in t]
        routine = sum(1 for d, t in world.log if lo < d <= hi and "routine response" in t)
        if routine:
            events.append((hi, f"{routine} routine response(s) to the last report (access reviews, re-reviews, "
                               "renewals)"))
        month = hi.strftime("%Y-%m")
        out[f"monthly-{month}.md"] = execreport.monthly(month, history[: i + 1], organization, events)
    worst = min(months[1:], key=lambda mo: mo.good)
    out[f"weekly-status-{worst.on}.md"] = st.markdown(worst.report)
    names = sorted(k for k in out if k.startswith("monthly-"))
    index = ["# Reports from the twelve fictional months", "",
             "_Generated by `agentreview simulate --reports docs/reports` from scenario B (the report is acted on). "
             "Fictional company, fictional events._", "",
             "**For executives and the CEO:** one monthly report, built only from the weekly status runs.", "",
             *[f"- [{dt.date.fromisoformat(n[8:15] + '-01').strftime('%B %Y')}]({n})" for n in names], "",
             "**For owners and engineers:** the weekly status, with each owner's actions. Sample from the worst "
             f"month: [{worst.on}](weekly-status-{worst.on}.md).", ""]
    out["README.md"] = "\n".join(index)
    return out

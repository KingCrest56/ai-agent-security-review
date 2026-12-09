"""Is every live agent still approved today? The control after go-live.

An approval is a point-in-time decision. This report re-runs every review as of a given date
and compares the inventory with what the identity provider actually holds:

- approvals that no longer cover the agent (new findings, a changed design, an owner who left)
- conditions past their due date, re-reviews overdue, identities about to expire
- shadow agents: identities tagged as AI agents with no manifest
- agents running although they were never approved
- scope drift: access the identity holds beyond the approved design
"""

from __future__ import annotations

import csv
import datetime as dt
from dataclasses import dataclass, field
from pathlib import Path

from . import evaluate as ev
from . import exceptions as exc
from .decision import RecordedDecision, gate, load_decision
from .manifest import Manifest, parse_date
from .policy import Policy

CRITICAL, HIGH, WARNING = "critical", "high", "warning"
SOON_DAYS = 30


@dataclass(frozen=True)
class Issue:
    severity: str
    kind: str      # stable key, so the same issue can be followed month to month
    text: str
    owner: str     # who acts


@dataclass
class AgentStatus:
    id: str
    name: str
    tier: str
    state: str     # "In good standing" | "Out of compliance" | "Not approved"
    issues: list[Issue] = field(default_factory=list)


@dataclass
class Report:
    as_of: dt.date
    agents: list[AgentStatus]
    inventory_issues: list[Issue]
    self_test: tuple[int, int] | None = None     # planted flaws caught, of total: the control tests itself
    evidence: tuple[int, int] | None = None      # claimed controls with linked proof, of claims (medium/high risk)
    exceptions: list = field(default_factory=list)

    @property
    def live(self) -> list[AgentStatus]:
        return [a for a in self.agents if a.state != "Not approved"]

    @property
    def out_of_compliance(self) -> list[AgentStatus]:
        return [a for a in self.agents if a.state == "Out of compliance"]

    @property
    def problems(self) -> list[Issue]:
        return [i for a in self.agents for i in a.issues if i.severity != WARNING] + self.inventory_issues

    @property
    def clean(self) -> bool:
        return not self.problems


def read_export(path: str | Path) -> list[dict]:
    """The identity provider's list of non-human identities tagged as AI agents."""
    with open(path, newline="", encoding="utf-8") as f:
        return [{**row, "scopes": set(row["scopes"].split())} for row in csv.DictReader(f)]


def load_decisions(folder: str | Path) -> dict[str, RecordedDecision]:
    return {p.stem: load_decision(p) for p in sorted(Path(folder).glob("AG-*.yaml"))}


def _conditions_accepted_on(d: RecordedDecision) -> dt.date:
    return d.conditions_accepted_on or d.decided_on


def agent_status(m: Manifest, decision: RecordedDecision | None, policy: Policy, today: dt.date,
                 exceptions: list | None = None) -> AgentStatus:
    r = ev.review(m, policy, today)
    owner, tech = r.decision_owner, r.conditions_owner
    if decision is None:
        return AgentStatus(m.id, m.name, r.tier, "Not approved")
    issues: list[Issue] = []
    ok, why = gate(r, decision, today)
    if not ok:
        if r.recommendation == "reject":
            issues.append(Issue(CRITICAL, "now_rejected", "Now fails review and must stop: " + "; ".join(
                f"{f.id} {f.detail}" for f in r.blocking), owner))
        elif decision.manifest_sha != m.sha:
            issues.append(Issue(HIGH, "design_changed", f"The design changed after sign-off (signed version "
                                                        f"{decision.manifest_sha}, now {m.sha}); it needs a new decision.",
                                owner))
        else:
            new = [f for f in r.conditions if f.id not in decision.conditions_accepted]
            for f in new:
                issues.append(Issue(HIGH, f"new_finding:{f.id}", f"New finding since approval, {f.id}: {f.detail}",
                                    tech if f.id in ("IAM-04", "MOD-01") else owner))
            if not new:
                issues.append(Issue(HIGH, "decision_invalid", why, owner))
    accepted_on = _conditions_accepted_on(decision)
    due = accepted_on + dt.timedelta(days=policy.condition_due_days[r.tier])
    for f in r.conditions:
        if f.id in decision.conditions_accepted and today > due:
            granted = exc.active(exceptions or [], m.id, f.id, policy, today)
            if granted:
                issues.append(Issue(WARNING, f"exception:{f.id}",
                                    f"Condition {f.id} was due {due}; a signed exception gives until {granted.expires} "
                                    f"({granted.reason}).", tech))
                if (granted.expires - today).days <= 14:
                    issues.append(Issue(WARNING, f"exception_expiring:{f.id}",
                                        f"The exception for {f.id} ends {granted.expires}.", owner))
                continue
            gone = exc.lapsed(exceptions or [], m.id, f.id, today)
            issues.append(Issue(HIGH, f"condition_overdue:{f.id}",
                                f"Condition {f.id} ({f.check.title.lower()}) was due {due} and is still open"
                                + (f"; its exception ended {gone.expires}." if gone else "."), tech))
    review_due = decision.decided_on + dt.timedelta(days=policy.review_every_days[r.tier])
    if today > review_due:
        issues.append(Issue(HIGH, "rereview_overdue", f"Re-review was due {review_due}.", owner))
    elif (review_due - today).days <= SOON_DAYS:
        issues.append(Issue(WARNING, "rereview_due", f"Re-review due {review_due}.", owner))
    expires = parse_date(m.get("identity.expires"))
    if expires and today <= expires and (expires - today).days <= policy.identity_expiry_warning_days:
        issues.append(Issue(WARNING, "identity_expiring", f"The agent's identity expires {expires}.", tech))
    last = parse_date(m.get("identity.last_access_review"))
    if last:
        nxt = last + dt.timedelta(days=policy.max_days_since_access_review)
        if today <= nxt and (nxt - today).days <= SOON_DAYS:
            issues.append(Issue(WARNING, "access_review_due", f"Access review due {nxt}.", tech))
    evaluated = parse_date(m.get("model.last_evaluated"))
    if evaluated:
        nxt = evaluated + dt.timedelta(days=policy.max_days_since_model_evaluation)
        if today <= nxt and (nxt - today).days <= SOON_DAYS:
            issues.append(Issue(WARNING, "model_evaluation_due", f"Model re-evaluation due {nxt}.", tech))
    state = "Out of compliance" if any(i.severity != WARNING for i in issues) else "In good standing"
    return AgentStatus(m.id, m.name, r.tier, state, issues)


def reconcile(manifests: dict[str, Manifest], decisions: dict[str, RecordedDecision],
              export: list[dict]) -> list[Issue]:
    """Compare the inventory with the identities that actually exist."""
    issues = []
    seen = set()
    for row in export:
        agent_id = (row.get("agent_id") or "").strip()
        ident = row["identity"]
        if agent_id and agent_id not in manifests and getattr(decisions.get(agent_id), "decision", "") == "decommission":
            issues.append(Issue(CRITICAL, f"decommissioned_running:{agent_id}",
                                f"{agent_id} was decommissioned, but its identity '{ident}' is still live: disable it.",
                                "Identity Engineering"))
            continue
        if not agent_id or agent_id not in manifests:
            issues.append(Issue(CRITICAL, f"shadow_agent:{ident}",
                                f"Shadow agent: identity '{ident}' ({row.get('source')}) is tagged as an AI agent but has "
                                "no manifest, review or owner.", "Identity Engineering"))
            continue
        seen.add(agent_id)
        m = manifests[agent_id]
        if agent_id not in decisions:
            issues.append(Issue(CRITICAL, f"unapproved_running:{agent_id}",
                                f"{agent_id} {m.name} has a live identity '{ident}' but was never approved.",
                                (m.raw.get("owner") or {}).get("business") or "Identity Engineering"))
        extra = row["scopes"] - set(map(str, m.get("identity.scopes") or []))
        if extra:
            issues.append(Issue(CRITICAL, f"scope_drift:{agent_id}",
                                f"Scope drift: {agent_id} holds {', '.join(sorted(extra))}, which the approved design "
                                "does not include.", (m.raw.get("owner") or {}).get("technical") or ""))
    for agent_id in decisions:
        if agent_id in manifests and agent_id not in seen:
            issues.append(Issue(HIGH, f"no_identity:{agent_id}",
                                f"{agent_id} is approved, but the identity provider has no identity for it: retired "
                                "without updating the inventory, or running under another account?",
                                (manifests[agent_id].raw.get("owner") or {}).get("technical") or ""))
    return issues


def build(manifests: list[Manifest], decisions: dict[str, RecordedDecision], export: list[dict] | None,
          policy: Policy, today: dt.date, exceptions: list | None = None, self_test: bool = False) -> Report:
    from .remediate import evidence_coverage
    by_id = {m.id: m for m in manifests}
    agents = [agent_status(m, decisions.get(m.id), policy, today, exceptions) for m in manifests]
    inventory = reconcile(by_id, decisions, export) if export is not None else []
    live = [by_id[a.id] for a in agents if a.state != "Not approved"]
    rep = Report(today, agents, inventory, evidence=evidence_coverage(live, policy, today),
                 exceptions=[e for e in exceptions or [] if exc.active(exceptions, e.agent, e.check, policy, today)])
    if self_test:  # monitor the monitor: the planted flaws must still all be caught
        results = ev.inject_faults(manifests, policy)
        rep.self_test = (sum(r.caught for r in results), len(results))
        if rep.self_test[0] < rep.self_test[1]:
            rep.inventory_issues.append(Issue(
                CRITICAL, "control_self_test",
                f"The review missed {rep.self_test[1] - rep.self_test[0]} of {rep.self_test[1]} planted flaws: the "
                "control itself is not working. Hold new approvals until it is fixed.", "AI governance lead"))
    return rep


def snapshot(rep: Report) -> dict:
    """The week's numbers in a stable form, kept as history for the monthly report."""
    kinds: dict[str, int] = {}
    for a in rep.live:
        for i in a.issues:
            k = i.kind.split(":")[0]
            kinds[k] = kinds.get(k, 0) + 1
    inv: dict[str, int] = {}
    for i in rep.inventory_issues:
        k = i.kind.split(":")[0]
        inv[k] = inv.get(k, 0) + 1
    return {"as_of": rep.as_of.isoformat(), "live": len(rep.live),
            "good": len(rep.live) - len(rep.out_of_compliance),
            "out_of_compliance": [a.id for a in rep.out_of_compliance],
            "agent_issues": kinds, "inventory_issues": inv,
            "problems": sorted({f"{a.id}:{i.kind}" for a in rep.live for i in a.issues if i.severity != WARNING}
                               | {i.kind for i in rep.inventory_issues}),
            "issues": [{"agent": a.id, "severity": i.severity, "kind": i.kind, "text": i.text, "owner": i.owner}
                       for a in rep.live for i in a.issues if i.severity != WARNING]
                      + [{"agent": "", "severity": i.severity, "kind": i.kind, "text": i.text, "owner": i.owner}
                         for i in rep.inventory_issues],
            "self_test": list(rep.self_test) if rep.self_test else None,
            "evidence": list(rep.evidence) if rep.evidence else None,
            "exceptions": [f"{e.agent}:{e.check}:{e.expires}" for e in rep.exceptions]}


def markdown(rep: Report) -> str:
    live, out = rep.live, rep.out_of_compliance
    lines = [f"## AI agent inventory status: {rep.as_of}", "",
             f"**{len(live) - len(out)} of {len(live)} live agents in good standing.** "
             f"{len(out)} out of compliance, {len(rep.inventory_issues)} inventory issue(s) "
             f"(shadow agents, unapproved agents running, scope drift).", ""]
    if rep.self_test:
        caught, total = rep.self_test
        lines += [f"**Control self-test:** {caught} of {total} planted flaws caught"
                  + (" (the review is working)." if caught == total else ": **the review itself is failing.**"), ""]
    if rep.evidence and rep.evidence[1]:
        lines += [f"**Proof linked for claimed controls (medium and high risk):** {rep.evidence[0]} of "
                  f"{rep.evidence[1]}.", ""]
    if rep.exceptions:
        lines += ["**Signed exceptions in force:** " + "; ".join(f"{e.agent} {e.check} until {e.expires}"
                                                                for e in rep.exceptions), ""]
    if rep.inventory_issues:
        lines += ["### Inventory against the identity provider", ""]
        lines += [f"- **{i.severity}** {i.text} _Owner: {i.owner}_" for i in rep.inventory_issues] + [""]
    todo: dict[str, list[str]] = {}
    for a in rep.live:
        for i in a.issues:
            if i.severity != WARNING:
                todo.setdefault(i.owner or "Unassigned", []).append(f"{a.id}: {i.text}")
    for i in rep.inventory_issues:
        todo.setdefault(i.owner or "Unassigned", []).append(i.text)
    if todo:
        lines += ["### What each owner needs to do", "",
                  "Where the review can draft the fix, it opens a *Proposed fixes* issue for the agent; nothing "
                  "changes until the team applies it.", ""]
        for who in sorted(todo):
            lines += [f"**{who}**", *[f"- {t}" for t in todo[who]], ""]
    lines += ["### Live agents", "", "| Agent | Risk | State | Issues |", "|---|---|---|---|"]
    for a in rep.live:
        issues = "<br>".join(f"{i.severity}: {i.text} _({i.owner})_" for i in a.issues) or "none"
        lines.append(f"| {a.id} {a.name} | {a.tier} | {a.state} | {issues} |")
    not_live = [a for a in rep.agents if a.state == "Not approved"]
    if not_live:
        lines += ["", f"Not approved (not live): {', '.join(a.id for a in not_live)}."]
    return "\n".join(lines) + "\n"

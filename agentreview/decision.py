"""From findings to a decision record the accountable people sign.

The tool recommends; people decide. No agent goes live on a recommendation alone: its business
owner (and, for a high-risk agent, the CISO) records the decision in decisions/<agent id>.yaml
against this exact version of the design. A rejection cannot be signed off.
"""

from __future__ import annotations

import datetime as dt
from dataclasses import dataclass, field
from pathlib import Path

import yaml

from .checks import BLOCK, CONDITION, Finding
from .manifest import HIGH_IMPACT_ACTIONS, Manifest
from .policy import Policy

APPROVE, CONDITIONS, REJECT = "approve", "approve_with_conditions", "reject"
LABEL = {APPROVE: "Approve", CONDITIONS: "Approve with conditions", REJECT: "Reject"}


def risk_tier(m: Manifest) -> tuple[str, list[str]]:
    """High, medium or low, with the reasons. Drives due dates and how often the agent is re-reviewed."""
    data = m.raw.get("data") or []
    actions = {t.get("action") for t in m.tools}
    high, medium = [], []
    if actions & {"payment", "identity_admin"}:
        high.append("can move money or change access")
    if any(d.get("classification") == "restricted" for d in data):
        high.append("reads restricted data")
    if m.get("affects_individuals"):
        high.append("affects decisions about people")
    if m.raw.get("autonomy") == "act_autonomously" and actions & HIGH_IMPACT_ACTIONS:
        high.append("acts on its own with high-impact tools")
    if high:
        return "high", high
    if any(d.get("classification") == "confidential" or d.get("personal_data") for d in data):
        medium.append("reads confidential or personal data")
    if actions - {"read"}:
        medium.append("can change things")
    if m.untrusted_inputs:
        medium.append("reads content from outside the company")
    if medium:
        return "medium", medium
    return "low", ["read-only, internal data, no outside content"]


@dataclass(frozen=True)
class Review:
    manifest: Manifest
    findings: tuple[Finding, ...]
    tier: str
    tier_reasons: tuple[str, ...]
    recommendation: str
    reviewed_on: dt.date
    conditions_due: dt.date | None
    next_review: dt.date | None
    residual_risk: str
    policy_sha: str = ""
    required_approvers: tuple[str, ...] = ()
    summary: str = ""
    summary_source: str = "template"
    notes: tuple[str, ...] = field(default=())

    @property
    def blocking(self) -> list[Finding]:
        return [f for f in self.findings if f.severity == BLOCK]

    @property
    def conditions(self) -> list[Finding]:
        return [f for f in self.findings if f.severity == CONDITION]

    @property
    def decision_owner(self) -> str:
        return (self.manifest.raw.get("owner") or {}).get("business") or "(none named)"

    @property
    def conditions_owner(self) -> str:
        return (self.manifest.raw.get("owner") or {}).get("technical") or "(none named)"


def decide(m: Manifest, findings: list[Finding], policy: Policy, today: dt.date) -> Review:
    tier, reasons = risk_tier(m)
    blocking = [f for f in findings if f.severity == BLOCK]
    conditions = [f for f in findings if f.severity == CONDITION]
    owner = (m.raw.get("owner") or {}).get("business") or "the business owner"
    if blocking:
        rec, due, nxt = REJECT, None, None
        residual = (f"Not acceptable as designed: {len(blocking)} blocking finding(s) must be fixed and the agent "
                    "re-reviewed before go-live. No one can accept these risks on the agent's behalf.")
    elif conditions:
        rec = CONDITIONS
        due = today + dt.timedelta(days=policy.condition_due_days[tier])
        nxt = today + dt.timedelta(days=policy.review_every_days[tier])
        residual = (f"Until the {len(conditions)} condition(s) are met by {due}, these risks remain open: "
                    + "; ".join(sorted({f.check.title.lower() for f in conditions}))
                    + f". {owner} accepts them by recording the decision.")
    else:
        rec, due = APPROVE, None
        nxt = today + dt.timedelta(days=policy.review_every_days[tier])
        residual = f"No open findings. {owner} remains accountable for the agent's use."
    owner_role = (m.raw.get("owner") or {}).get("business") or "business owner"
    approvers = tuple(owner_role if a == "business_owner" else a for a in policy.acceptance_authority[tier])
    return Review(m, tuple(findings), tier, tuple(reasons), rec, today, due, nxt, residual,
                  policy_sha=policy.sha, required_approvers=approvers)


# --- Recorded decisions --------------------------------------------------------------------

@dataclass(frozen=True)
class Approval:
    role: str
    on: dt.date


@dataclass(frozen=True)
class RecordedDecision:
    agent: str
    manifest_sha: str
    decision: str
    approvals: tuple[Approval, ...]
    conditions_accepted: tuple[str, ...]
    # The date the conditions were first accepted. Re-signing does not restart the clock.
    conditions_accepted_on: dt.date | None = None

    @property
    def decided_on(self) -> dt.date:
        return max(a.on for a in self.approvals)


def _d(value) -> dt.date:
    return value if isinstance(value, dt.date) else dt.date.fromisoformat(str(value))


def load_decision(path: str | Path) -> RecordedDecision:
    raw = yaml.safe_load(Path(path).read_text(encoding="utf-8"))
    approvals = [Approval(str(a["role"]), _d(a["date"])) for a in raw.get("approvals") or []]
    if not approvals and raw.get("decided_by"):  # the single-signature form
        approvals = [Approval(str(raw["decided_by"]), _d(raw["decided_on"]))]
    return RecordedDecision(
        agent=str(raw.get("agent", "")), manifest_sha=str(raw.get("manifest_sha", "")),
        decision=str(raw.get("decision", "")), approvals=tuple(approvals),
        conditions_accepted=tuple(raw.get("conditions_accepted") or ()),
        conditions_accepted_on=_d(raw["conditions_accepted_on"]) if raw.get("conditions_accepted_on") else None,
    )


DECOMMISSION = "decommission"


def decommission_gate(agent_id: str, last_design: dict, recorded: RecordedDecision | None,
                      today: dt.date) -> tuple[bool, str]:
    """May this agent's manifest be removed? Only with a signed decommission record: removing the file
    must not be a way to take an agent out of review while it keeps running."""
    owner = str((last_design.get("owner") or {}).get("business") or "the business owner")
    if recorded is None:
        return False, (f"Removing {agent_id} needs a decommission record: keep decisions/{agent_id}.yaml with "
                       f"'decision: {DECOMMISSION}', signed by {owner}, once its identity is disabled.")
    problems = []
    if recorded.agent != agent_id:
        problems.append(f"the record is for {recorded.agent}, not {agent_id}")
    if recorded.decision != DECOMMISSION:
        problems.append(f"it records '{recorded.decision}', not '{DECOMMISSION}'")
    if owner not in {a.role for a in recorded.approvals}:
        problems.append(f"missing signature: {owner}")
    if any(a.on > today for a in recorded.approvals):
        problems.append("a signature is dated in the future")
    if problems:
        return False, "The decommission record does not cover this removal: " + "; ".join(problems) + "."
    return True, f"Decommissioned, signed by {', '.join(sorted(a.role for a in recorded.approvals))}."


def gate(review: Review, recorded: RecordedDecision | None, today: dt.date | None = None) -> tuple[bool, str]:
    """May this version of the agent go live? Returns (allowed, why)."""
    m, today = review.manifest, today or review.reviewed_on
    if review.recommendation == REJECT:
        return False, f"{len(review.blocking)} blocking finding(s). Fix them and resubmit; a rejection cannot be signed off."
    who = " and ".join(review.required_approvers)
    if recorded is None:
        return False, (f"{LABEL[review.recommendation]} needs a signed decision from {who}: add "
                       f"decisions/{m.id}.yaml for design version {m.sha}.")
    problems = []
    if recorded.agent != m.id:
        problems.append(f"the decision is for {recorded.agent}, not {m.id}")
    if recorded.manifest_sha != m.sha:
        problems.append(f"it was signed for design version {recorded.manifest_sha}, but this is {m.sha}: "
                        "the design changed after sign-off")
    # A decision that accepted conditions still covers the agent once those conditions are closed:
    # fixing a problem must never invalidate an approval. New conditions are caught below.
    if recorded.decision not in (APPROVE, CONDITIONS):
        problems.append(f"'{recorded.decision}' is not a decision that lets an agent go live")
    elif review.conditions and recorded.decision == APPROVE:
        problems.append("it records 'approve', but the review now has conditions")
    signed = {a.role for a in recorded.approvals}
    missing_signers = [r for r in review.required_approvers if r not in signed]
    if missing_signers:
        problems.append(f"missing signature(s): {', '.join(missing_signers)}")
    future = [a.role for a in recorded.approvals if a.on > today]
    if future:
        problems.append(f"dated in the future: {', '.join(future)}")
    missing = sorted({f.id for f in review.conditions} - set(recorded.conditions_accepted))
    if missing:
        problems.append(f"conditions not accepted: {', '.join(missing)}")
    if problems:
        return False, "The recorded decision does not cover this review: " + "; ".join(problems) + "."
    extra = f", accepting {len(review.conditions)} condition(s)" if review.conditions else ""
    return True, f"Signed by {', '.join(sorted(signed))} on {recorded.decided_on}{extra}."

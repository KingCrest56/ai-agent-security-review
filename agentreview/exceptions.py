"""Signed exceptions: more time for a condition, accepted in writing by a risk approver.

A team that cannot meet a condition by its due date asks for an exception (an issue form
starts it). The exception file names the agent, the condition, the reason, what reduces the
risk meanwhile, who accepted it, and when it ends. Rules:

- Only a condition can be excepted. A blocking finding cannot: a rejected agent stays rejected.
- A risk approver (owners.yaml) must sign, and no signature may be dated in the future.
- It lasts at most the policy's max_exception_days from its last signature, then lapses on its own.
- While it is active, the overdue condition shows as a warning, not a failure; when it lapses,
  the failure comes back.
"""

from __future__ import annotations

import datetime as dt
from dataclasses import dataclass
from pathlib import Path

import yaml

from . import checks
from .decision import Approval
from .manifest import parse_date
from .policy import Policy


@dataclass(frozen=True)
class RiskException:
    agent: str
    check: str
    reason: str
    compensating_control: str
    approvals: tuple[Approval, ...]
    expires: dt.date
    path: str = ""

    @property
    def signed_on(self) -> dt.date:
        return max(a.on for a in self.approvals)


def load(path: str | Path) -> RiskException:
    raw = yaml.safe_load(Path(path).read_text(encoding="utf-8")) or {}
    approvals = tuple(Approval(str(a.get("role", "")), parse_date(a.get("date"))) for a in raw.get("approvals") or [])
    return RiskException(str(raw.get("agent", "")), str(raw.get("check", "")), str(raw.get("reason", "")),
                         str(raw.get("compensating_control", "")), approvals, parse_date(raw.get("expires")), str(path))


def load_dir(folder: str | Path) -> list[RiskException]:
    folder = Path(folder)
    if not folder.exists():
        return []
    return [load(p) for p in sorted(folder.glob("*.yaml")) + sorted(folder.glob("*.yml"))]


def problems(e: RiskException, policy: Policy, today: dt.date) -> list[str]:
    out = []
    if not e.agent or not e.check:
        out.append("an exception must name the agent and the condition (check ID)")
    elif e.check not in checks.BY_ID:
        out.append(f"{e.check} is not a check")
    if not e.reason.strip() or not e.compensating_control.strip():
        out.append("an exception must give the reason and what reduces the risk meanwhile")
    if not e.approvals or any(a.on is None for a in e.approvals):
        out.append("an exception must be signed, with a date for each signature")
        return out
    if not {a.role for a in e.approvals} & set(policy.risk_approvers):
        out.append(f"a risk approver ({', '.join(policy.risk_approvers)}) must sign an exception")
    if any(a.on > today for a in e.approvals):
        out.append("a signature is dated in the future")
    if e.expires is None:
        out.append("an exception must have an end date")
    elif e.expires < e.signed_on or (e.expires - e.signed_on).days > policy.max_exception_days:
        out.append(f"an exception may last at most {policy.max_exception_days} days from its last signature")
    return out


def active(exceptions: list[RiskException], agent: str, check: str, policy: Policy,
           today: dt.date) -> RiskException | None:
    for e in exceptions:
        if e.agent == agent and e.check == check and not problems(e, policy, today) and today <= e.expires:
            return e
    return None


def lapsed(exceptions: list[RiskException], agent: str, check: str, today: dt.date) -> RiskException | None:
    for e in exceptions:
        if e.agent == agent and e.check == check and e.expires is not None and today > e.expires:
            return e
    return None

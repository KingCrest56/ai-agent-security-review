"""The organization's review policy and owner registry: everything the checks and the gate rely on."""

from __future__ import annotations

import hashlib
from dataclasses import dataclass
from pathlib import Path

import yaml

DEFAULT_POLICY = Path(__file__).resolve().parent.parent / "policy.yaml"


@dataclass(frozen=True)
class Policy:
    organization: str
    max_secret_rotation_days: int
    max_days_since_access_review: int
    min_log_retention_days: int
    max_days_since_model_evaluation: int
    identity_expiry_warning_days: int
    max_identity_lifetime_days: int
    privileged_scope_patterns: tuple[str, ...]
    scope_capabilities: dict  # action -> tuple of scope patterns
    restricted_systems: tuple[str, ...]
    write_scope_markers: tuple[str, ...]
    evidence_required_tiers: tuple[str, ...]
    max_exception_days: int
    remediation_enabled: bool
    propose_days_before_due: int
    condition_due_days: dict
    review_every_days: dict
    acceptance_authority: dict
    business_owners: tuple[str, ...]
    risk_approvers: tuple[str, ...]
    sha: str  # fingerprint of policy.yaml and owners.yaml, recorded with every review


class PolicyError(ValueError):
    """The policy cannot be relied on. Every problem found is listed."""


TIERS = ("high", "medium", "low")
BOUNDS = {  # a risk committee may tighten or loosen these, but not past the bounds
    "max_secret_rotation_days": (1, 365), "max_days_since_access_review": (1, 366),
    "min_log_retention_days": (30, 3650), "max_days_since_model_evaluation": (1, 730),
    "identity_expiry_warning_days": (1, 180), "max_identity_lifetime_days": (1, 1095),
}


def validate(raw: dict, owners: dict) -> list[str]:
    problems = []
    for key, (lo, hi) in BOUNDS.items():
        value = raw.get(key)
        if isinstance(value, bool) or not isinstance(value, int) or not lo <= value <= hi:
            problems.append(f"{key} must be a whole number between {lo} and {hi}, not {value!r}")
    for key in ("condition_due_days", "review_every_days"):
        table = raw.get(key) or {}
        for tier in TIERS:
            v = table.get(tier)
            if isinstance(v, bool) or not isinstance(v, int) or not 1 <= v <= 730:
                problems.append(f"{key}.{tier} must be a whole number of days between 1 and 730, not {v!r}")
    authority = raw.get("acceptance_authority") or {}
    approvers = set(owners.get("risk_approvers") or [])
    for tier in TIERS:
        roles = authority.get(tier)
        if not roles or "business_owner" not in roles:
            problems.append(f"acceptance_authority.{tier} must include business_owner")
        for role in roles or []:
            if role != "business_owner" and role not in approvers:
                problems.append(f"acceptance_authority.{tier}: '{role}' is not a risk approver in owners.yaml")
    for key in ("privileged_scope_patterns", "restricted_systems", "write_scope_markers"):
        if not isinstance(raw.get(key), list) or not raw.get(key):
            problems.append(f"{key} must list at least one pattern")
    tiers = raw.get("evidence_required_tiers")
    if not isinstance(tiers, list) or not set(tiers) <= set(TIERS) or "high" not in tiers:
        problems.append("evidence_required_tiers must list risk tiers and include high")
    v = raw.get("max_exception_days")
    if isinstance(v, bool) or not isinstance(v, int) or not 1 <= v <= 180:
        problems.append(f"max_exception_days must be a whole number between 1 and 180, not {v!r}")
    rem = raw.get("remediation") or {}
    if not isinstance(rem.get("enabled"), bool):
        problems.append("remediation.enabled must be true or false")
    d = rem.get("propose_days_before_due")
    if isinstance(d, bool) or not isinstance(d, int) or not 0 <= d <= 60:
        problems.append(f"remediation.propose_days_before_due must be between 0 and 60, not {d!r}")
    caps = raw.get("scope_capabilities")
    if not isinstance(caps, dict) or not {"payment", "external_send", "delete"} <= set(caps or {}):
        problems.append("scope_capabilities must give patterns for payment, external_send and delete")
    if not owners.get("business_owners"):
        problems.append("owners.yaml must list business_owners")
    return problems


def load(path: str | Path = DEFAULT_POLICY, owners_path: str | Path | None = None) -> Policy:
    path = Path(path)
    owners_path = Path(owners_path) if owners_path else path.with_name("owners.yaml")
    text, owners_text = path.read_text(encoding="utf-8"), owners_path.read_text(encoding="utf-8")
    raw, owners = yaml.safe_load(text), yaml.safe_load(owners_text)
    problems = validate(raw, owners)
    if problems:
        raise PolicyError(f"{path} cannot be relied on:\n  - " + "\n  - ".join(problems))
    return Policy(
        organization=raw["organization"],
        max_secret_rotation_days=int(raw["max_secret_rotation_days"]),
        max_days_since_access_review=int(raw["max_days_since_access_review"]),
        min_log_retention_days=int(raw["min_log_retention_days"]),
        max_days_since_model_evaluation=int(raw["max_days_since_model_evaluation"]),
        identity_expiry_warning_days=int(raw["identity_expiry_warning_days"]),
        max_identity_lifetime_days=int(raw["max_identity_lifetime_days"]),
        privileged_scope_patterns=tuple(str(x).lower() for x in raw["privileged_scope_patterns"]),
        scope_capabilities={a: tuple(str(x).lower() for x in pats) for a, pats in raw["scope_capabilities"].items()},
        restricted_systems=tuple(str(x).lower() for x in raw["restricted_systems"]),
        write_scope_markers=tuple(str(x).lower() for x in raw["write_scope_markers"]),
        evidence_required_tiers=tuple(raw["evidence_required_tiers"]),
        max_exception_days=int(raw["max_exception_days"]),
        remediation_enabled=bool(raw["remediation"]["enabled"]),
        propose_days_before_due=int(raw["remediation"]["propose_days_before_due"]),
        condition_due_days={k: int(v) for k, v in raw["condition_due_days"].items()},
        review_every_days={k: int(v) for k, v in raw["review_every_days"].items()},
        acceptance_authority={k: tuple(v) for k, v in raw["acceptance_authority"].items()},
        business_owners=tuple(owners["business_owners"]),
        risk_approvers=tuple(owners["risk_approvers"]),
        sha=hashlib.sha256((text + owners_text).encode()).hexdigest()[:12],
    )

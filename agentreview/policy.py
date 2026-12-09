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
    condition_due_days: dict
    review_every_days: dict
    acceptance_authority: dict
    business_owners: tuple[str, ...]
    risk_approvers: tuple[str, ...]
    sha: str  # fingerprint of policy.yaml and owners.yaml, recorded with every review


def load(path: str | Path = DEFAULT_POLICY, owners_path: str | Path | None = None) -> Policy:
    path = Path(path)
    owners_path = Path(owners_path) if owners_path else path.with_name("owners.yaml")
    text, owners_text = path.read_text(encoding="utf-8"), owners_path.read_text(encoding="utf-8")
    raw, owners = yaml.safe_load(text), yaml.safe_load(owners_text)
    return Policy(
        organization=raw["organization"],
        max_secret_rotation_days=int(raw["max_secret_rotation_days"]),
        max_days_since_access_review=int(raw["max_days_since_access_review"]),
        min_log_retention_days=int(raw["min_log_retention_days"]),
        max_days_since_model_evaluation=int(raw["max_days_since_model_evaluation"]),
        identity_expiry_warning_days=int(raw["identity_expiry_warning_days"]),
        condition_due_days={k: int(v) for k, v in raw["condition_due_days"].items()},
        review_every_days={k: int(v) for k, v in raw["review_every_days"].items()},
        acceptance_authority={k: tuple(v) for k, v in raw["acceptance_authority"].items()},
        business_owners=tuple(owners["business_owners"]),
        risk_approvers=tuple(owners["risk_approvers"]),
        sha=hashlib.sha256((text + owners_text).encode()).hexdigest()[:12],
    )

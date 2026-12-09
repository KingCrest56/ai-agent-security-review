"""The organization's review policy: the thresholds every check uses."""

from __future__ import annotations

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
    condition_due_days: dict
    review_every_days: dict


def load(path: str | Path = DEFAULT_POLICY) -> Policy:
    raw = yaml.safe_load(Path(path).read_text(encoding="utf-8"))
    return Policy(
        organization=raw["organization"],
        max_secret_rotation_days=int(raw["max_secret_rotation_days"]),
        max_days_since_access_review=int(raw["max_days_since_access_review"]),
        min_log_retention_days=int(raw["min_log_retention_days"]),
        condition_due_days={k: int(v) for k, v in raw["condition_due_days"].items()},
        review_every_days={k: int(v) for k, v in raw["review_every_days"].items()},
    )

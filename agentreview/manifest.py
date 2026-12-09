"""Agent manifests: what an AI agent is for, what it can reach and what it can do.

A manifest is the design submitted for review, one YAML file per agent or MCP connection.
The review reads only the manifest. Whether the deployed agent matches it is a separate
check (see the README's limitations).
"""

from __future__ import annotations

import copy
import datetime as dt
import hashlib
import json
from dataclasses import dataclass, field
from pathlib import Path

import yaml

AUTONOMY = ("suggest_only", "act_with_approval", "act_autonomously")
ENVIRONMENTS = ("azure", "aws", "gcp", "on_prem", "saas")
CLASSIFICATIONS = ("public", "internal", "confidential", "restricted")
UNTRUSTED_INPUTS = ("email", "web", "uploaded_documents", "retrieved_documents", "other_agents", "tickets",
                    "customer_chat")
IDENTITY_TYPES = ("workload_identity", "service_account", "user_delegated", "api_key")
CREDENTIALS = ("short_lived_token", "static_secret")
ACTIONS = ("read", "write", "delete", "payment", "external_send", "identity_admin")
PUBLISHERS = ("internal", "third_party")

WRITE_ACTIONS = {"write", "delete", "payment", "external_send", "identity_admin"}
CHANGE_ACTIONS = {"write", "delete"}  # these must say which classification of data they change

# Routine attestations that are updated without changing the design. They are excluded from the
# design hash, so a quarterly access review or a model re-evaluation does not need a new sign-off;
# any other change to the manifest does.
ATTESTATION_FIELDS = (("identity", "last_access_review"), ("model", "last_evaluated"))
HIGH_IMPACT_ACTIONS = {"delete", "payment", "external_send", "identity_admin"}


class ManifestError(ValueError):
    """The manifest cannot be reviewed as written. Every problem found is listed."""


@dataclass(frozen=True)
class Manifest:
    path: str
    raw: dict
    sha: str = field(compare=False)

    # Convenience views. Everything else is read through get().
    @property
    def id(self) -> str:
        return self.raw["id"]

    @property
    def name(self) -> str:
        return self.raw["name"]

    @property
    def tools(self) -> list[dict]:
        return self.raw.get("tools") or []

    @property
    def untrusted_inputs(self) -> list[str]:
        """Declared untrusted sources, plus the ones implied by the design.

        Content returned by a third-party MCP server, or by another agent, is outside content too,
        whether or not the manifest lists it.
        """
        found = [i for i in (self.raw.get("untrusted_inputs") or []) if i != "none"]
        if any(s.get("publisher") == "third_party" for s in self.raw.get("mcp_servers") or []):
            found.append("third_party_mcp_responses")
        if self.raw.get("agents_called"):
            found.append("other_agents")
        return list(dict.fromkeys(found))

    def get(self, path: str, default=None):
        """Read a dotted path such as 'identity.scopes'."""
        node = self.raw
        for part in path.split("."):
            if not isinstance(node, dict) or part not in node:
                return default
            node = node[part]
        return node


def _date(value) -> dt.date | None:
    if value in (None, ""):
        return None
    return value if isinstance(value, dt.date) else dt.date.fromisoformat(str(value))


def design_sha(raw: dict) -> str:
    """Hash of the design: every field except routine attestations, in a canonical form."""
    design = copy.deepcopy(raw)
    for section, key in ATTESTATION_FIELDS:
        if isinstance(design.get(section), dict):
            design[section].pop(key, None)
    canonical = json.dumps(design, sort_keys=True, default=str, separators=(",", ":"))
    return hashlib.sha256(canonical.encode()).hexdigest()[:12]


# Known fields. An unknown field is an error, so a misspelt key cannot hide a risk:
# every check treats a missing control as absent (fail closed).
FIELDS = {
    "": {"id", "name", "purpose", "environment", "autonomy", "owner", "data", "untrusted_inputs", "identity",
         "tools", "mcp_servers", "agents_called", "code_execution", "memory", "controls", "logging",
         "affects_individuals", "customer_facing", "discloses_ai", "model"},
    "owner": {"business", "technical", "sponsor_active"},
    "identity": {"type", "credential", "secret_rotation_days", "scopes", "standing_admin", "expires",
                 "last_access_review"},
    "controls": {"kill_switch", "rate_limits", "input_isolation"},
    "logging": {"tool_calls", "prompts", "retention_days"},
    "memory": {"persistent", "writes_from_untrusted", "validated"},
    "code_execution": {"enabled", "sandboxed", "network_egress"},
    "model": {"provider", "name", "version_pinned", "last_evaluated"},
    "data[]": {"name", "classification", "personal_data"},
    "tools[]": {"name", "action", "requires_human_approval", "allowlist", "writes_to"},
    "mcp_servers[]": {"name", "publisher", "verified", "version_pinned"},
    "agents_called[]": {"name", "authenticated"},
}


def _unknown_fields(raw: dict) -> list[str]:
    problems = [f"unknown field '{k}'" for k in raw if k not in FIELDS[""]]
    for section in ("owner", "identity", "controls", "logging", "memory", "code_execution", "model"):
        value = raw.get(section)
        if isinstance(value, dict):
            problems += [f"unknown field '{section}.{k}'" for k in value if k not in FIELDS[section]]
    for section in ("data", "tools", "mcp_servers", "agents_called"):
        for i, item in enumerate(raw.get(section) or []):
            if not isinstance(item, dict):
                problems.append(f"{section}[{i}] must be a mapping")
                continue
            problems += [f"unknown field '{section}[{i}].{k}'" for k in item if k not in FIELDS[section + "[]"]]
    return problems


def validate(raw: dict) -> list[str]:
    problems: list[str] = _unknown_fields(raw)

    def need(path: str):
        node = raw
        for part in path.split("."):
            if not isinstance(node, dict) or node.get(part) in (None, ""):
                problems.append(f"{path} is required")
                return None
            node = node[part]
        return node

    def one_of(path: str, value, allowed):
        if value is not None and value not in allowed:
            problems.append(f"{path} '{value}' must be one of: {', '.join(allowed)}")

    for p in ("id", "name", "purpose", "environment", "autonomy", "identity.type", "identity.credential",
              "model.provider", "model.name"):
        need(p)
    # Facts that would let a risky agent pass if left out must be stated explicitly.
    for key in ("affects_individuals", "customer_facing"):
        if not isinstance(raw.get(key), bool):
            problems.append(f"{key} must be stated as true or false")
    if raw.get("customer_facing") is True and not isinstance(raw.get("discloses_ai"), bool):
        problems.append("discloses_ai must be stated as true or false for a customer-facing agent")
    for key in ("untrusted_inputs", "data", "tools"):
        if not raw.get(key):
            problems.append(f"{key} must list at least one entry (use [none] for no untrusted inputs)")
    if not (raw.get("identity") or {}).get("scopes"):
        problems.append("identity.scopes must list the agent's access")
    if not isinstance((raw.get("identity") or {}).get("standing_admin"), bool):
        problems.append("identity.standing_admin must be stated as true or false")
    if not isinstance((raw.get("model") or {}).get("version_pinned"), bool):
        problems.append("model.version_pinned must be stated as true or false")
    if "owner" not in raw or not isinstance(raw.get("owner"), dict):
        problems.append("owner is required (business, technical, sponsor_active)")
    one_of("environment", raw.get("environment"), ENVIRONMENTS)
    one_of("autonomy", raw.get("autonomy"), AUTONOMY)
    ident = raw.get("identity") or {}
    one_of("identity.type", ident.get("type"), IDENTITY_TYPES)
    one_of("identity.credential", ident.get("credential"), CREDENTIALS)
    for section, key in (("identity", "expires"), ("identity", "last_access_review"), ("model", "last_evaluated")):
        try:
            _date((raw.get(section) or {}).get(key))
        except (ValueError, TypeError):
            problems.append(f"{section}.{key} must be a date in YYYY-MM-DD form")
    for i, d in enumerate(raw.get("data") or []):
        one_of(f"data[{i}].classification", d.get("classification"), CLASSIFICATIONS)
    for value in raw.get("untrusted_inputs") or []:
        one_of("untrusted_inputs", value, (*UNTRUSTED_INPUTS, "none"))
    for i, t in enumerate(raw.get("tools") or []):
        one_of(f"tools[{i}].action", t.get("action"), ACTIONS)
        if t.get("action") in CHANGE_ACTIONS:
            if t.get("writes_to") is None:
                problems.append(f"tools[{i}] ({t.get('name')}) changes data: writes_to must name its classification")
            one_of(f"tools[{i}].writes_to", t.get("writes_to"), CLASSIFICATIONS)
        if t.get("action") in WRITE_ACTIONS and raw.get("autonomy") == "suggest_only":
            problems.append(f"tools[{i}] ({t.get('name')}) can {t.get('action')}, but autonomy is suggest_only: "
                            "the manifest contradicts itself")
    for i, s in enumerate(raw.get("mcp_servers") or []):
        one_of(f"mcp_servers[{i}].publisher", s.get("publisher"), PUBLISHERS)
    return problems


def load(path: str | Path) -> Manifest:
    text = Path(path).read_text(encoding="utf-8")
    raw = yaml.safe_load(text)
    if not isinstance(raw, dict):
        raise ManifestError(f"{path}: not a manifest")
    problems = validate(raw)
    if problems:
        raise ManifestError(f"{path} cannot be reviewed as written:\n  - " + "\n  - ".join(problems))
    return Manifest(path=str(path), raw=raw, sha=design_sha(raw))


def load_dir(path: str | Path) -> list[Manifest]:
    return [load(p) for p in sorted(Path(path).glob("*.yaml"))]


def parse_date(value) -> dt.date | None:
    return _date(value)

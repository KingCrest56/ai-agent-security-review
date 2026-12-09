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
import re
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

# A fix proposal leaves this in any value only the team can supply. The review refuses a manifest
# that still holds one, so an unfilled proposal can never go live.
PLACEHOLDER = "REPLACE-WITH-"
# Evidence is a link to the configuration, ticket or record that proves a claimed control.
EVIDENCE_RE = re.compile(r"^(https://\S+|[A-Z][A-Z0-9]+-\d+)$")


def claims(raw: dict) -> dict[str, str]:
    """The safety controls the design claims are in place, by a stable ID, with a plain description.

    A claim is a statement about how the running system is configured. Identity facts are not here:
    they are checked against the identity provider's export instead.
    """
    out: dict[str, str] = {}
    controls = raw.get("controls") or {}
    for key, text in (("kill_switch", "a tested way to stop the agent"), ("rate_limits", "rate limits on actions"),
                      ("input_isolation", "outside content kept apart from instructions")):
        if controls.get(key) is True:
            out[f"controls.{key}"] = text
    ex = raw.get("code_execution") or {}
    if ex.get("enabled") is True:
        if ex.get("sandboxed") is True:
            out["code_execution.sandboxed"] = "generated code runs in a sandbox"
        if ex.get("network_egress") is False:
            out["code_execution.network_egress"] = "the sandbox cannot reach the internet"
    if (raw.get("memory") or {}).get("validated") is True:
        out["memory.validated"] = "content is checked before it is written to memory"
    logging = raw.get("logging") or {}
    if logging.get("tool_calls") is True:
        out["logging.tool_calls"] = "every tool call is logged"
    if logging.get("prompts") is True:
        out["logging.prompts"] = "prompts are logged"
    if raw.get("discloses_ai") is True:
        out["discloses_ai"] = "customers are told they are dealing with an AI"
    if (raw.get("model") or {}).get("version_pinned") is True:
        out["model.version_pinned"] = "the model version is pinned"
    for t in raw.get("tools") or []:
        if isinstance(t, dict) and t.get("requires_human_approval") is True:
            out[f"tools.{t.get('name')}.requires_human_approval"] = f"a person approves each {t.get('name')} action"
        if isinstance(t, dict) and t.get("allowlist"):
            out[f"tools.{t.get('name')}.allowlist"] = f"{t.get('name')} can only send to listed destinations"
    for srv in raw.get("mcp_servers") or []:
        if isinstance(srv, dict):
            for key, text in (("verified", "publisher verified"), ("version_pinned", "pinned to a version")):
                if srv.get(key) is True:
                    out[f"mcp_servers.{srv.get('name')}.{key}"] = f"MCP server {srv.get('name')}: {text}"
    for a in raw.get("agents_called") or []:
        if isinstance(a, dict) and a.get("authenticated") is True:
            out[f"agents_called.{a.get('agent')}.authenticated"] = f"calls to {a.get('agent')} are authenticated"
    return out


def _placeholders(node, path: str = "") -> list[str]:
    if isinstance(node, dict):
        return sum((_placeholders(v, f"{path}.{k}" if path else str(k)) for k, v in node.items()), [])
    if isinstance(node, list):
        return sum((_placeholders(v, f"{path}[{i}]") for i, v in enumerate(node)), [])
    return [path] if isinstance(node, str) and PLACEHOLDER in node else []


class ManifestError(ValueError):
    """The manifest cannot be reviewed as written. Every problem found is listed."""


@dataclass(frozen=True)
class Manifest:
    path: str
    raw: dict
    sha: str = field(compare=False)
    # Called agents resolved against the inventory: id -> Manifest, or None if not in the inventory.
    # None when the review runs on a single manifest without its inventory.
    callees: dict | None = field(default=None, compare=False)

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
        if self.raw.get("customer_facing") is True:
            found.append("customer_chat")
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
    design.pop("evidence", None)  # proof that a claim is true is not part of the design
    for section, key in ATTESTATION_FIELDS:
        if isinstance(design.get(section), dict):
            design[section].pop(key, None)
    canonical = json.dumps(design, sort_keys=True, default=str, separators=(",", ":"))
    return hashlib.sha256(canonical.encode()).hexdigest()


# Known fields. An unknown field is an error, so a misspelt key cannot hide a risk:
# every check treats a missing control as absent (fail closed).
FIELDS = {
    "": {"id", "name", "purpose", "environment", "autonomy", "owner", "data", "untrusted_inputs", "identity",
         "tools", "mcp_servers", "agents_called", "code_execution", "memory", "controls", "logging",
         "affects_individuals", "customer_facing", "discloses_ai", "model", "evidence"},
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
    "agents_called[]": {"agent", "name", "authenticated"},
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


BOOLEANS = ("affects_individuals", "customer_facing", "discloses_ai", "owner.sponsor_active", "identity.standing_admin",
            "controls.kill_switch", "controls.rate_limits", "controls.input_isolation", "logging.tool_calls",
            "logging.prompts", "memory.persistent", "memory.writes_from_untrusted", "memory.validated",
            "code_execution.enabled", "code_execution.sandboxed", "code_execution.network_egress", "model.version_pinned")
INTEGERS = ("identity.secret_rotation_days", "logging.retention_days")
SECTIONS = ("owner", "identity", "controls", "logging", "memory", "code_execution", "model")
LISTS = ("data", "untrusted_inputs", "tools", "mcp_servers", "agents_called")


def _types(raw: dict) -> list[str]:
    """A value of the wrong type is refused, never guessed: "flase" is not false, and "yes" is not true."""
    problems = []
    for key in SECTIONS:
        if key in raw and not isinstance(raw[key], dict):
            problems.append(f"{key} must be a mapping of fields, not {raw[key]!r}")
    for key in LISTS:
        if key in raw and not isinstance(raw[key], list):
            problems.append(f"{key} must be a list")
    for path in BOOLEANS:
        section, _, key = path.rpartition(".")
        node = raw.get(section) if section else raw
        if isinstance(node, dict) and key in node and node[key] is not None and not isinstance(node[key], bool):
            problems.append(f"{path} must be true or false, not {node[key]!r}")
    for path in INTEGERS:
        section, _, key = path.rpartition(".")
        node = raw.get(section)
        if isinstance(node, dict) and node.get(key) is not None and (
                isinstance(node[key], bool) or not isinstance(node[key], int) or node[key] < 0):
            problems.append(f"{path} must be a whole number of days, not {node[key]!r}")
    for i, t in enumerate(raw.get("tools") or []):
        if not isinstance(t, dict):
            continue
        if not t.get("action"):
            problems.append(f"tools[{i}] ({t.get('name')}) must state its action")
        if "requires_human_approval" in t and not isinstance(t["requires_human_approval"], bool):
            problems.append(f"tools[{i}].requires_human_approval must be true or false, not "
                            f"{t['requires_human_approval']!r}; model a threshold as a separate tool")
        allow = t.get("allowlist")
        if allow is not None and (not isinstance(allow, list) or any(
                not isinstance(a, str) or "*" in a or not a.strip() for a in allow)):
            problems.append(f"tools[{i}].allowlist must list named destinations; wildcards are not an allowlist")
    for i, srv in enumerate(raw.get("mcp_servers") or []):
        if isinstance(srv, dict):
            for key in ("publisher", "verified", "version_pinned"):
                if key not in srv:
                    problems.append(f"mcp_servers[{i}].{key} must be stated")
            for key in ("verified", "version_pinned"):
                if key in srv and not isinstance(srv[key], bool):
                    problems.append(f"mcp_servers[{i}].{key} must be true or false")
    for i, a in enumerate(raw.get("agents_called") or []):
        if isinstance(a, dict):
            if not a.get("agent"):
                problems.append(f"agents_called[{i}].agent must name the called agent's ID")
            if not isinstance(a.get("authenticated"), bool):
                problems.append(f"agents_called[{i}].authenticated must be true or false")
    owner = raw.get("owner")
    if isinstance(owner, dict) and not isinstance(owner.get("sponsor_active"), bool):
        problems.append("owner.sponsor_active must be stated as true or false")
    memory = raw.get("memory")
    if isinstance(memory, dict) and memory.get("writes_from_untrusted") is True and \
            [i for i in raw.get("untrusted_inputs") or [] if i != "none"] == []:
        problems.append("memory.writes_from_untrusted is true, but untrusted_inputs says none: the manifest "
                        "contradicts itself")
    return problems


def _evidence(raw: dict) -> list[str]:
    ev = raw.get("evidence")
    if ev is None:
        return []
    if not isinstance(ev, dict):
        return ["evidence must map each claimed control to the link that proves it"]
    made = claims(raw)
    problems = []
    for key, link in ev.items():
        if key not in made:
            problems.append(f"evidence.{key} is for a control the design does not claim")
        if not isinstance(link, str) or (PLACEHOLDER not in link and not EVIDENCE_RE.match(link)):
            problems.append(f"evidence.{key} must be an https link or a ticket ID (such as CHG-1234), not {link!r}")
    return problems


def validate(raw: dict) -> list[str]:
    problems: list[str] = _unknown_fields(raw) + _types(raw) + _evidence(raw)
    problems += [f"{p} still holds a fix placeholder: replace it with the real value before review"
                 for p in _placeholders(raw)]
    if problems and any("must be a mapping" in p or "must be a list" in p for p in problems):
        return problems  # the rest of validation assumes the shape is right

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
            hint = " (use [none] if there are none)" if key == "untrusted_inputs" else ""
            problems.append(f"{key} must list at least one entry{hint}")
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


def manifest_files(path: str | Path) -> list[Path]:
    """Every manifest under the folder, in any subfolder, with either YAML extension."""
    root = Path(path)
    return sorted(p for p in root.rglob("*") if p.suffix in (".yaml", ".yml") and p.is_file())


def load_dir(path: str | Path) -> list[Manifest]:
    """The whole inventory. Agent IDs must be unique and match their file names, so a second file
    with the same ID cannot hide a risky design behind a harmless one."""
    manifests = [load(p) for p in manifest_files(path)]
    problems = []
    seen: dict[str, str] = {}
    for m in manifests:
        if not Path(m.path).name.startswith(f"{m.id}-") and Path(m.path).stem != m.id:
            problems.append(f"{m.path}: file name must start with its id ({m.id}-...)")
        if m.id in seen:
            problems.append(f"{m.path}: id {m.id} is already used by {seen[m.id]}")
        seen.setdefault(m.id, m.path)
    if problems:
        raise ManifestError("The inventory cannot be reviewed as written:\n  - " + "\n  - ".join(problems))
    by_id = {m.id: m for m in manifests}
    for m in manifests:  # an agent that calls another is reviewed with what that agent can do
        called = [a.get("agent") for a in (m.raw.get("agents_called") or [])]
        object.__setattr__(m, "callees", {c: by_id.get(c) for c in called})
    return manifests


def parse_date(value) -> dt.date | None:
    return _date(value)

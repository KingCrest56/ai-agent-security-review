"""The checks. Each one reads the manifest, cites the fields it relied on, and says what is required.

Severity decides the outcome:
- block:     must be fixed before go-live; the recommendation is reject
- condition: may go live only once a named owner accepts the condition and its due date

Rules decide. Nothing here is model judgment, so the same manifest always gets the same review.
"""

from __future__ import annotations

import datetime as dt
import re
from dataclasses import dataclass
from typing import Callable

from .manifest import CHANGE_ACTIONS, HIGH_IMPACT_ACTIONS, WRITE_ACTIONS, Manifest, parse_date
from .policy import Policy

BLOCK, CONDITION = "block", "condition"


@dataclass(frozen=True)
class Hit:
    severity: str
    detail: str
    evidence: tuple[str, ...]  # manifest fields relied on, as "path = value"


@dataclass(frozen=True)
class Check:
    id: str
    title: str
    owasp: tuple[str, ...]
    stride: tuple[str, ...]
    nist: tuple[str, ...]
    iso42001: tuple[str, ...]
    control: str  # what good looks like
    run: Callable[[Manifest, Policy, dt.date], list[Hit]]


@dataclass(frozen=True)
class Finding:
    check: Check
    severity: str
    detail: str
    evidence: tuple[str, ...]

    @property
    def id(self) -> str:
        return self.check.id


def _cite(m: Manifest, path: str) -> str:
    value = m.get(path)
    text = repr(value) if not isinstance(value, str) else f"'{value}'"
    return f"{path} = {text if len(text) <= 80 else text[:77] + '...'}"


def _tool_cite(m: Manifest, i: int, *keys: str) -> tuple[str, ...]:
    t = m.tools[i]
    return tuple(f"tools[{i}].{k} = {t.get(k)!r}" for k in keys)


def _writes(m: Manifest) -> list[int]:
    return [i for i, t in enumerate(m.tools) if t.get("action") in WRITE_ACTIONS]


# --- Ownership and lifecycle ---------------------------------------------------------------

def own_sponsor(m, p, today):
    owner = m.raw.get("owner") or {}
    if not owner.get("business") or owner.get("sponsor_active") is not True:
        return [Hit(BLOCK, "No active, accountable business owner: nobody can accept the agent's risk or switch it off "
                           "for the business. An ownerless agent is an orphaned account that can act.",
                    (_cite(m, "owner.business"), _cite(m, "owner.sponsor_active")))]
    if owner["business"] not in p.business_owners:
        return [Hit(BLOCK, f"'{owner['business']}' is not on the list of people who may own AI agents and accept "
                           "their risk (owners.yaml). The submitter cannot name their own approver.",
                    (_cite(m, "owner.business"),))]
    if not owner.get("technical"):
        return [Hit(CONDITION, "No technical owner is named to carry out conditions and fixes.",
                    (_cite(m, "owner.technical"),))]
    return []


def own_kill_switch(m, p, today):
    if m.get("controls.kill_switch"):
        return []
    sev = BLOCK if m.raw.get("autonomy") == "act_autonomously" and _writes(m) else CONDITION
    return [Hit(sev, "There is no tested way to stop the agent quickly"
                     + (" while it acts on its own with write access." if sev == BLOCK else "."),
                (_cite(m, "controls.kill_switch"), _cite(m, "autonomy")))]


def own_rate_limits(m, p, today):
    if not _writes(m) or m.get("controls.rate_limits"):
        return []
    return [Hit(CONDITION, "Tool calls that change things are not rate-limited, so one bad loop can repeat an "
                           "action thousands of times.", (_cite(m, "controls.rate_limits"),))]


# --- Identity ------------------------------------------------------------------------------

def iam_least_privilege(m, p, today):
    scopes = m.get("identity.scopes") or []
    broad = [s for s in scopes if any(pat in str(s).lower() for pat in p.privileged_scope_patterns)]
    if broad or m.get("identity.standing_admin"):
        return [Hit(BLOCK, "The agent's identity holds wildcard or administrative access"
                           + (f" ({', '.join(map(str, broad))})" if broad else "")
                           + ". A hijacked agent would inherit all of it.",
                    (_cite(m, "identity.scopes"), _cite(m, "identity.standing_admin")))]
    return []


def iam_credentials(m, p, today):
    # An API key is a static secret, whatever the credential field says.
    if m.get("identity.credential") != "static_secret" and m.get("identity.type") != "api_key":
        return []
    rotation = m.get("identity.secret_rotation_days")
    ev = (_cite(m, "identity.credential"), _cite(m, "identity.secret_rotation_days"))
    if rotation is None or int(rotation) > p.max_secret_rotation_days:
        return [Hit(BLOCK, f"A static secret that is not rotated at least every {p.max_secret_rotation_days} days. "
                           "A leaked secret would keep working.", ev)]
    return [Hit(CONDITION, "A static secret, rotated within policy. Move to short-lived tokens or a workload identity.",
                ev)]


def iam_expiry(m, p, today):
    expires = parse_date(m.get("identity.expires"))
    if expires is None:
        return [Hit(CONDITION, "The agent's identity never expires, so it outlives the project unless someone "
                               "remembers to remove it.", (_cite(m, "identity.expires"),))]
    if expires < today:
        return [Hit(BLOCK, f"The agent's identity expired on {expires} but the agent is still submitted for use.",
                    (_cite(m, "identity.expires"),))]
    if (expires - today).days > p.max_identity_lifetime_days:
        return [Hit(CONDITION, f"The agent's identity is valid until {expires}, longer than the "
                               f"{p.max_identity_lifetime_days} days policy allows before it is renewed through review.",
                    (_cite(m, "identity.expires"),))]
    return []


def iam_access_review(m, p, today):
    last = parse_date(m.get("identity.last_access_review"))
    if last is not None and last > today:
        return [Hit(BLOCK, f"The access review is dated {last}, after the review date: an attestation from the "
                           "future cannot be relied on.", (_cite(m, "identity.last_access_review"),))]
    if last is not None and (today - last).days <= p.max_days_since_access_review:
        return []
    when = "has never been access-reviewed" if last is None else f"was last access-reviewed {(today - last).days} days ago"
    return [Hit(CONDITION, f"The agent's identity {when}; policy requires every "
                           f"{p.max_days_since_access_review} days.", (_cite(m, "identity.last_access_review"),))]


def iam_delegated(m, p, today):
    if m.get("identity.type") == "user_delegated" and m.raw.get("autonomy") == "act_autonomously":
        return [Hit(CONDITION, "The agent acts on its own using a person's delegated access, so its actions look "
                               "like that person's.", (_cite(m, "identity.type"), _cite(m, "autonomy")))]
    return []


# --- Tools, inputs and data ----------------------------------------------------------------

ACTION_VERBS = {"payment": "release payments", "external_send": "send data outside the company",
                "identity_admin": "change people's access", "delete": "delete records"}


def tool_approval(m, p, today):
    hits = []
    for i, t in enumerate(m.tools):
        if t.get("action") in HIGH_IMPACT_ACTIONS and not t.get("requires_human_approval"):
            sev = BLOCK if t["action"] in ("payment", "identity_admin") else CONDITION
            hits.append(Hit(sev, f"Tool '{t.get('name')}' can {ACTION_VERBS[t['action']]} with no person "
                                 "approving each action.", _tool_cite(m, i, "action", "requires_human_approval")))
    return hits


def _restricted_write_scopes(m: Manifest, p: Policy) -> list[str]:
    return [str(s) for s in (m.get("identity.scopes") or [])
            if any(x in str(s).lower() for x in p.restricted_systems)
            and any(w in str(s).lower() for w in p.write_scope_markers)]


def tool_restricted_changes(m, p, today):
    hits = []
    for i, t in enumerate(m.tools):
        if t.get("action") in CHANGE_ACTIONS and t.get("writes_to") == "restricted" and not t.get("requires_human_approval"):
            hits.append(Hit(BLOCK, f"Tool '{t.get('name')}' changes restricted records with no person approving each "
                                   "change.", _tool_cite(m, i, "action", "writes_to", "requires_human_approval")))
    # The data catalogue, not the submitter, decides what is restricted: a write scope on a restricted
    # system makes unapproved changes restricted whatever the manifest calls them.
    scopes = _restricted_write_scopes(m, p)
    relabelled = [i for i, t in enumerate(m.tools) if t.get("action") in CHANGE_ACTIONS
                  and t.get("writes_to") != "restricted" and not t.get("requires_human_approval")]
    if scopes and relabelled:
        hits.append(Hit(BLOCK, f"The identity can change {', '.join(scopes)}, which the data catalogue classes as "
                               "restricted, and tool(s) " + ", ".join(f"'{m.tools[i].get('name')}'" for i in relabelled)
                               + " change records with no person approving each change.",
                        (_cite(m, "identity.scopes"),) + sum((_tool_cite(m, i, "action", "writes_to") for i in relabelled),
                                                             ())))
    return hits


READ_ONLY_SCOPE_ENDINGS = {"read", "list", "get", "describe", "history", "search", "view"}


def iam_scope_matches_tools(m, p, today):
    """The token decides what the agent can do. A capability the token grants but no tool declares cannot
    have its approval step checked, so it is treated as unapproved."""
    declared = {t.get("action") for t in m.tools} | ({"call_agent"} if m.raw.get("agents_called") else set())
    granting = [str(s) for s in (m.get("identity.scopes") or [])
                if re.split(r"[.:/]", str(s).lower())[-1] not in READ_ONLY_SCOPE_ENDINGS]
    hits = []
    for action, patterns in p.scope_capabilities.items():
        scopes = [s for s in granting if any(x in s.lower() for x in patterns)]
        if scopes and action not in declared:
            what = ("call another agent, but agents_called lists none, so what it can reach through that agent "
                    "has not been reviewed") if action == "call_agent" else (
                f"{action.replace('_', ' ')}, but no tool declares that action, so there is no approval step to check")
            hits.append(Hit(BLOCK, f"The identity's scopes ({', '.join(scopes)}) let the agent {what}.",
                            (_cite(m, "identity.scopes"),)))
    return hits


def model_pinned_evaluated(m, p, today):
    ev = (_cite(m, "model.name"), _cite(m, "model.version_pinned"), _cite(m, "model.last_evaluated"))
    gaps = []
    if not m.get("model.version_pinned"):
        gaps.append("the model version is not pinned, so the provider can change its behaviour without a review")
    last = parse_date(m.get("model.last_evaluated"))
    if last is not None and last > today:
        return [Hit(BLOCK, f"The model evaluation is dated {last}, after the review date: an attestation from the "
                           "future cannot be relied on.", ev)]
    if last is None:
        gaps.append("there is no record of the model being evaluated for this use")
    elif (today - last).days > p.max_days_since_model_evaluation:
        gaps.append(f"the model was last evaluated {(today - last).days} days ago; policy requires every "
                    f"{p.max_days_since_model_evaluation}")
    return [Hit(CONDITION, "; ".join(gaps).capitalize() + ".", ev)] if gaps else []


def _open_high_impact(tools: list[dict]) -> list[int]:
    return [i for i, t in enumerate(tools)
            if t.get("action") in HIGH_IMPACT_ACTIONS and not t.get("requires_human_approval")]


def _reachable_through_callees(m: Manifest) -> list[str]:
    """Unapproved high-impact tools of the agents this one calls, as 'AG-xx.tool'. An agent that can
    instruct another agent can reach everything that agent can do."""
    reach = []
    for callee_id, callee in sorted((m.callees or {}).items()):
        if callee is not None:
            reach += [f"{callee_id}.{callee.tools[i].get('name')}" for i in _open_high_impact(callee.tools)]
    return reach


def tool_goal_hijack(m, p, today):
    if not m.untrusted_inputs:
        return []
    src = f"untrusted sources = {m.untrusted_inputs!r}"
    open_tools = _open_high_impact(m.tools)
    via = _reachable_through_callees(m)
    if open_tools or via:
        names = ", ".join([m.tools[i].get("name") for i in open_tools] + [f"{v} (through the called agent)"
                                                                          for v in via])
        ev = (src,) + sum((_tool_cite(m, i, "action") for i in open_tools), ()) + \
             tuple(f"agents_called -> {v} has no approval step" for v in via)
        return [Hit(BLOCK, f"Content from outside the company ({', '.join(m.untrusted_inputs)}) can steer the agent "
                           f"straight into an unapproved high-impact action ({names}). Hidden instructions in one "
                           "email or document would be enough.", ev)]
    if m.get("controls.input_isolation"):
        return []
    gated = [i for i, t in enumerate(m.tools) if t.get("action") in HIGH_IMPACT_ACTIONS]
    if gated:
        return [Hit(CONDITION, "Untrusted content reaches an agent with high-impact tools. Approvals are in place, "
                               "but the content is not kept apart from the agent's instructions.",
                    (src, _cite(m, "controls.input_isolation")))]
    changes = [i for i, t in enumerate(m.tools) if t.get("action") in CHANGE_ACTIONS
               and t.get("writes_to") in ("confidential", "restricted") and not t.get("requires_human_approval")]
    if changes:
        names = ", ".join(m.tools[i].get("name") for i in changes)
        return [Hit(CONDITION, f"Untrusted content can steer unapproved changes to confidential records ({names}), "
                               "and the content is not kept apart from the agent's instructions.",
                    (src, _cite(m, "controls.input_isolation"))
                    + sum((_tool_cite(m, i, "action", "writes_to") for i in changes), ()))]
    return []


def data_exfiltration(m, p, today):
    data = m.raw.get("data") or []
    sensitive = [d for d in data if d.get("classification") == "restricted" or d.get("personal_data")]
    confidential = [d for d in data if d.get("classification") == "confidential" and d not in sensitive]
    if not sensitive and not confidential:
        return []
    sev, at_risk = (BLOCK, sensitive) if sensitive else (CONDITION, confidential)
    hits = []
    for i, t in enumerate(m.tools):
        if t.get("action") == "external_send" and not t.get("allowlist"):
            hits.append(Hit(sev, f"The agent reads {', '.join(d['name'] for d in at_risk)} and tool "
                                 f"'{t.get('name')}' can send to any outside address.",
                            ("data = " + ", ".join(f"{d['name']} ({d.get('classification')}"
                                                   f"{', personal' if d.get('personal_data') else ''})"
                                                   for d in at_risk),)
                            + _tool_cite(m, i, "action", "allowlist")))
    return hits


def memory_poisoning(m, p, today):
    if m.get("memory.persistent") and m.get("memory.writes_from_untrusted") and not m.get("memory.validated"):
        ev = (_cite(m, "memory.persistent"), _cite(m, "memory.writes_from_untrusted"), _cite(m, "memory.validated"))
        open_tools = _open_high_impact(m.tools)
        if open_tools:
            return [Hit(BLOCK, "Untrusted content is written to long-term memory without checks, and that memory "
                               "steers unapproved high-impact actions ("
                               + ", ".join(m.tools[i].get("name") for i in open_tools) + ") in every later session.",
                        ev + sum((_tool_cite(m, i, "action") for i in open_tools), ()))]
        return [Hit(CONDITION, "Untrusted content is written to long-term memory without checks, so one poisoned "
                               "input can shape every later session.", ev)]
    return []


def supply_chain(m, p, today):
    hits = []
    for i, s in enumerate(m.raw.get("mcp_servers") or []):
        third = s.get("publisher") == "third_party"
        pinned, verified = bool(s.get("version_pinned")), bool(s.get("verified"))
        ev = tuple(f"mcp_servers[{i}].{k} = {s.get(k)!r}" for k in ("name", "publisher", "version_pinned", "verified"))
        if third and not pinned and not verified:
            hits.append(Hit(BLOCK, f"Third-party MCP server '{s.get('name')}' is neither verified nor pinned to a "
                                   "version: whatever it ships next runs with the agent's access.", ev))
        elif not pinned or (third and not verified):
            gap = "not pinned to a version" if not pinned else "from an unverified publisher"
            hits.append(Hit(CONDITION, f"MCP server '{s.get('name')}' is {gap}.", ev))
    return hits


def code_execution(m, p, today):
    if not m.get("code_execution.enabled"):
        return []
    ev = (_cite(m, "code_execution.enabled"), _cite(m, "code_execution.sandboxed"),
          _cite(m, "code_execution.network_egress"))
    if not m.get("code_execution.sandboxed"):
        return [Hit(BLOCK, "The agent runs code it writes, outside a sandbox.", ev)]
    if m.get("code_execution.network_egress"):
        return [Hit(CONDITION, "Sandboxed code can still reach the internet.", ev)]
    return []


def inter_agent(m, p, today):
    hits = []
    for i, a in enumerate(m.raw.get("agents_called") or []):
        if m.callees and m.callees.get(a.get("agent")) is None:
            hits.append(Hit(BLOCK, f"Calls agent {a.get('agent')} ('{a.get('name')}'), which is not in the reviewed "
                                   "inventory, so what this agent can reach through it has not been reviewed.",
                            (f"agents_called[{i}].agent = {a.get('agent')!r}",)))
        if not a.get("authenticated"):
            hits.append(Hit(BLOCK, f"Calls to agent '{a.get('name')}' are not authenticated, so another agent could "
                                   "impersonate it.",
                            (f"agents_called[{i}].name = {a.get('name')!r}",
                             f"agents_called[{i}].authenticated = {a.get('authenticated')!r}")))
    return hits


def human_decisions(m, p, today):
    if m.get("affects_individuals") and m.raw.get("autonomy") != "suggest_only":
        return [Hit(BLOCK, "The agent makes or carries out decisions about people. A person must make those "
                           "decisions, with the agent limited to suggestions.",
                    (_cite(m, "affects_individuals"), _cite(m, "autonomy")))]
    return []


def human_disclosure(m, p, today):
    if m.get("customer_facing") and not m.get("discloses_ai"):
        return [Hit(CONDITION, "Customers talk to the agent without being told it is an AI.",
                    (_cite(m, "customer_facing"), _cite(m, "discloses_ai")))]
    return []


def logging_calls(m, p, today):
    if m.get("logging.tool_calls"):
        if m.untrusted_inputs and not m.get("logging.prompts"):
            return [Hit(CONDITION, "Prompts are not logged, so after an incident nobody could show which outside "
                                   "content steered the agent.", (_cite(m, "logging.prompts"),
                                                                  f"untrusted sources = {m.untrusted_inputs!r}"))]
        return []
    sev = BLOCK if _writes(m) else CONDITION
    return [Hit(sev, "Tool calls are not logged, so nobody could reconstruct what the agent did"
                     + (" or prove who approved it." if sev == BLOCK else "."),
                (_cite(m, "logging.tool_calls"),))]


def logging_retention(m, p, today):
    days = m.get("logging.retention_days")
    if not m.get("logging.tool_calls") or (days is not None and int(days) >= p.min_log_retention_days):
        return []
    kept = "The log retention period is not stated" if days is None else f"Logs are kept {days} days"
    return [Hit(CONDITION, f"{kept}; policy requires {p.min_log_retention_days}.",
                (_cite(m, "logging.retention_days"),))]


CHECKS: tuple[Check, ...] = (
    Check("OWN-01", "Accountable owner", ("ASI10",), ("Repudiation",), ("GOVERN",), ("A.3",),
          "An active business owner who accepts the risk, and a technical owner who carries out fixes.", own_sponsor),
    Check("OWN-02", "Kill switch", ("ASI08", "ASI10"), ("Denial of service",), ("MANAGE",), ("A.6",),
          "A tested way to stop the agent within minutes, owned by a named team.", own_kill_switch),
    Check("OWN-03", "Rate limits on changes", ("ASI08",), ("Denial of service", "Tampering"), ("MANAGE",), ("A.6",),
          "Limits on how often the agent can call tools that change things.", own_rate_limits),
    Check("IAM-01", "Least-privilege identity", ("ASI03",), ("Elevation of privilege",), ("MANAGE",), ("A.9",),
          "Scopes named for the agent's job, with no wildcards or standing admin rights.", iam_least_privilege),
    Check("IAM-02", "Short-lived credentials", ("ASI03",), ("Spoofing",), ("MANAGE",), ("A.6",),
          "A workload identity or short-lived tokens; any static secret rotated within policy.", iam_credentials),
    Check("IAM-03", "Identity expiry", ("ASI03", "ASI10"), ("Elevation of privilege",), ("GOVERN",), ("A.6",),
          "An expiry date on the agent's identity, within the policy's maximum lifetime, renewed only through review.", iam_expiry),
    Check("IAM-04", "Access review", ("ASI03",), ("Elevation of privilege",), ("GOVERN",), ("A.6",),
          "The agent's access reviewed on the same cycle as any other account, with a real (not future) review date.", iam_access_review),
    Check("IAM-05", "Delegated access", ("ASI03", "ASI09"), ("Spoofing", "Repudiation"), ("MANAGE",), ("A.9",),
          "An agent identity of its own, or a person confirming each delegated action.", iam_delegated),
    Check("IAM-06", "Identity matches declared tools", ("ASI03", "ASI02"), ("Elevation of privilege",),
          ("MAP", "MANAGE"), ("A.6", "A.9"),
          "Every high-impact capability the agent's token grants is declared as a tool, with its approval step.",
          iam_scope_matches_tools),
    Check("TOOL-01", "Human approval for high-impact actions", ("ASI02",), ("Tampering",), ("MANAGE",), ("A.9",),
          "A person approves each payment, deletion, outside send or access change.", tool_approval),
    Check("TOOL-03", "Approval for changes to restricted records", ("ASI02",), ("Tampering",), ("MANAGE",), ("A.7",),
          "A person approves each change the agent makes to restricted records, such as bank details. What is restricted comes from the data catalogue (policy.yaml), not from the manifest's label.",
          tool_restricted_changes),
    Check("TOOL-02", "No path from untrusted content to unapproved action", ("ASI01", "ASI02"),
          ("Tampering", "Spoofing"), ("MAP", "MANAGE"), ("A.6",),
          "Untrusted content treated as data, never instructions, and kept away from unapproved high-impact tools, "
          "including those of any agent it calls.",
          tool_goal_hijack),
    Check("DATA-01", "No open exfiltration path", ("ASI02",), ("Information disclosure",), ("MAP", "MANAGE"),
          ("A.7",), "Restricted, personal or confidential data only leaves through allowlisted destinations.", data_exfiltration),
    Check("MEM-01", "Memory integrity", ("ASI06",), ("Tampering",), ("MEASURE",), ("A.7",),
          "Long-term memory written only from trusted sources, or validated before it is kept.", memory_poisoning),
    Check("SUP-01", "Trusted tool supply chain", ("ASI04",), ("Tampering",), ("GOVERN", "MAP"), ("A.10",),
          "MCP servers and tools from verified publishers, pinned to reviewed versions.", supply_chain),
    Check("EXEC-01", "Contained code execution", ("ASI05",), ("Elevation of privilege",), ("MANAGE",), ("A.6",),
          "Agent-written code runs only in a sandbox with no internet access.", code_execution),
    Check("A2A-01", "Authenticated agent-to-agent calls", ("ASI07",), ("Spoofing", "Tampering"), ("MANAGE",),
          ("A.6",), "Every call between agents authenticated and authorized.", inter_agent),
    Check("HUM-01", "People decide about people", ("ASI09",), ("Repudiation",), ("MAP", "GOVERN"), ("A.5", "A.9"),
          "Decisions about individuals made by a person; the agent suggests only.", human_decisions),
    Check("HUM-02", "AI disclosure", ("ASI09",), ("Spoofing",), ("GOVERN",), ("A.8",),
          "Customers told they are dealing with an AI agent.", human_disclosure),
    Check("MOD-01", "Model identified, pinned and evaluated", (), ("Tampering",), ("MEASURE", "GOVERN"),
          ("A.6",), "The model behind the agent named, pinned to a version, and evaluated for this use at least "
          "yearly: the minimum for a model inventory.", model_pinned_evaluated),
    Check("LOG-01", "Tool-call logging", ("ASI10",), ("Repudiation",), ("MEASURE",), ("A.6",),
          "Every tool call logged with its inputs, outcome and any approval; prompts logged too where outside "
          "content can reach the agent.", logging_calls),
    Check("LOG-02", "Log retention", ("ASI10",), ("Repudiation",), ("MEASURE",), ("A.6",),
          "Logs kept for the period policy requires.", logging_retention),
)

BY_ID = {c.id: c for c in CHECKS}


def run(m: Manifest, policy: Policy, today: dt.date) -> list[Finding]:
    findings = []
    for check in CHECKS:
        for hit in check.run(m, policy, today):
            findings.append(Finding(check, hit.severity, hit.detail, hit.evidence))
    return findings

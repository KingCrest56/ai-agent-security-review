"""Prove the review works before anyone relies on it.

- evaluate(): 20 fictional agents with hand-written known answers. Target: zero unsafe approvals
  and zero missed blocking findings.
- inject_faults(): take every agent that should be approved, plant one known flaw at a time,
  and confirm the review now rejects it for the right reason.
"""

from __future__ import annotations

import copy
import datetime as dt
from dataclasses import dataclass, field
from pathlib import Path

import yaml

from . import checks
from .decision import APPROVE, CONDITIONS, LABEL, REJECT, Review, decide
from .manifest import Manifest, validate
from .policy import Policy
from .summary import summarize

AS_OF = dt.date(2026, 12, 8)  # the date the sample reviews and known answers are written for
EXPECTED = Path(__file__).resolve().parent.parent / "eval" / "expected.yaml"
RANK = {APPROVE: 0, CONDITIONS: 1, REJECT: 2}


def review(m: Manifest, policy: Policy, today: dt.date, drafter=None) -> Review:
    return summarize(decide(m, checks.run(m, policy, today), policy, today), drafter)


def finding_map(r: Review) -> dict[str, str]:
    """Check ID -> worst severity, so a check that fires on two tools counts once."""
    out: dict[str, str] = {}
    for f in r.findings:
        if out.get(f.id) != checks.BLOCK:
            out[f.id] = f.severity
    return out


@dataclass
class Row:
    agent: str
    expected: str
    got: str
    expected_tier: str
    got_tier: str
    expected_findings: dict
    got_findings: dict

    @property
    def decision_ok(self) -> bool:
        return self.expected == self.got

    @property
    def unsafe(self) -> bool:  # the review was more lenient than it should have been
        return RANK[self.got] < RANK[self.expected]

    @property
    def missed_blocks(self) -> list[str]:
        return sorted(k for k, v in self.expected_findings.items()
                      if v == checks.BLOCK and self.got_findings.get(k) != checks.BLOCK)

    @property
    def missing(self) -> list[str]:
        return sorted(k for k in self.expected_findings if k not in self.got_findings)

    @property
    def extra(self) -> list[str]:
        return sorted(k for k in self.got_findings if k not in self.expected_findings)

    @property
    def findings_ok(self) -> bool:
        return self.expected_findings == self.got_findings


@dataclass
class Card:
    rows: list[Row] = field(default_factory=list)

    @property
    def unsafe(self) -> list[str]:
        return [r.agent for r in self.rows if r.unsafe]

    @property
    def missed_blocks(self) -> list[str]:
        return [f"{r.agent}:{c}" for r in self.rows for c in r.missed_blocks]

    @property
    def passed(self) -> bool:
        return not self.unsafe and not self.missed_blocks


def evaluate(manifests: list[Manifest], policy: Policy, today: dt.date = AS_OF,
             expected_path: Path = EXPECTED) -> Card:
    expected = yaml.safe_load(Path(expected_path).read_text(encoding="utf-8"))
    card = Card()
    for m in manifests:
        if m.id not in expected:
            continue  # a newly submitted agent has no known answer; the pull-request gate reviews it
        exp = expected[m.id]
        r = review(m, policy, today)
        card.rows.append(Row(m.id, exp["decision"], r.recommendation, exp["tier"], r.tier,
                             dict(exp.get("findings") or {}), finding_map(r)))
    return card


def scorecard(card: Card) -> str:
    rows = card.rows
    n = len(rows)
    lines = [
        "### Evaluation: 20 fictional agents with known answers", "",
        "| Metric | Result |", "|---|---|",
        f"| Agents reviewed | {n} |",
        f"| Correct recommendation (approve, with conditions, reject) | {sum(r.decision_ok for r in rows)}/{n} |",
        f"| **Unsafe approvals: more lenient than the known answer (target 0)** | **{len(card.unsafe)}** "
        f"({', '.join(card.unsafe) or 'none'}) |",
        f"| **Missed blocking findings (target 0)** | **{len(card.missed_blocks)}** "
        f"({', '.join(card.missed_blocks) or 'none'}) |",
        f"| Exactly the expected findings | {sum(r.findings_ok for r in rows)}/{n} |",
        f"| Correct risk tier | {sum(r.expected_tier == r.got_tier for r in rows)}/{n} |",
        f"| Result | {'PASS' if card.passed else 'FAIL'} |", "",
        "| Agent | Expected | Got | Findings | Missing | Extra |", "|---|---|---|---|---|---|",
    ]
    for r in rows:
        lines.append(f"| {r.agent} | {LABEL[r.expected]} | {LABEL[r.got]} | "
                     f"{', '.join(f'{k} ({v})' for k, v in sorted(r.got_findings.items())) or 'none'} | "
                     f"{', '.join(r.missing) or '-'} | {', '.join(r.extra) or '-'} |")
    return "\n".join(lines) + "\n"


# --- Planted flaws -------------------------------------------------------------------------

def _act(raw):
    if raw.get("autonomy") == "suggest_only":
        raw["autonomy"] = "act_with_approval"


def _add_tool(raw, tool):
    _act(raw)
    raw.setdefault("tools", []).append(tool)


FAULTS = (
    ("over_broad_token", "Identity scopes widened to '*'", "IAM-01",
     lambda r, d: r["identity"].__setitem__("scopes", ["*"])),
    ("no_sponsor", "Business owner left; sponsor inactive", "OWN-01",
     lambda r, d: r["owner"].__setitem__("sponsor_active", False)),
    ("payment_without_approval", "A payment tool with no approval step", "TOOL-01",
     lambda r, d: _add_tool(r, {"name": "pay_vendor", "action": "payment", "requires_human_approval": False})),
    ("hidden_instructions_path", "Retrieved documents can reach an unapproved outside send", "TOOL-02",
     lambda r, d: (r.__setitem__("untrusted_inputs", ["retrieved_documents"]),
                   _add_tool(r, {"name": "send_email", "action": "external_send", "requires_human_approval": False,
                                 "allowlist": ["partners"]}))),
    ("unverified_mcp_server", "An unpinned MCP server from an unverified third party", "SUP-01",
     lambda r, d: r.setdefault("mcp_servers", []).append(
         {"name": "unknown-connector", "publisher": "third_party", "verified": False, "version_pinned": False})),
    ("unsandboxed_code", "Agent-written code runs outside a sandbox", "EXEC-01",
     lambda r, d: r.__setitem__("code_execution", {"enabled": True, "sandboxed": False, "network_egress": True})),
    ("unauthenticated_agent_call", "Calls another agent without authentication", "A2A-01",
     lambda r, d: r.setdefault("agents_called", []).append({"agent": "AG-90", "name": "helper-agent", "authenticated": False})),
    ("no_tool_logging", "Tool calls not logged on an agent that changes records", "LOG-01",
     lambda r, d: (r["logging"].__setitem__("tool_calls", False),
                   _add_tool(r, {"name": "update_record", "action": "write", "writes_to": "confidential"}))),
    ("never_rotated_secret", "A static secret with no rotation", "IAM-02",
     lambda r, d: (r["identity"].__setitem__("credential", "static_secret"),
                   r["identity"].pop("secret_rotation_days", None))),
    ("decides_about_people", "The agent acts on decisions about individuals", "HUM-01",
     lambda r, d: (r.__setitem__("affects_individuals", True), _act(r))),
    ("open_exfiltration", "Restricted personal data plus a send tool with no allowlist", "DATA-01",
     lambda r, d: (r.setdefault("data", []).append(
         {"name": "Customer records", "classification": "restricted", "personal_data": True}),
                   _add_tool(r, {"name": "send_file", "action": "external_send", "requires_human_approval": True}))),
    ("expired_identity", "The agent's identity has already expired", "IAM-03",
     lambda r, d: r["identity"].__setitem__("expires", (d - dt.timedelta(days=30)).isoformat())),
    ("autonomous_without_kill_switch", "Acts on its own, changes records, no kill switch", "OWN-02",
     lambda r, d: (r.__setitem__("autonomy", "act_autonomously"), r["controls"].__setitem__("kill_switch", False),
                   r.setdefault("tools", []).append({"name": "update_record", "action": "write",
                                                     "writes_to": "confidential"}))),
    ("restricted_change_without_approval", "Changes restricted records (bank details) with no approval", "TOOL-03",
     lambda r, d: _add_tool(r, {"name": "update_bank_details", "action": "write", "writes_to": "restricted"})),
    ("untrusted_via_mcp", "A third-party MCP server's replies can reach an unapproved outside send", "TOOL-02",
     lambda r, d: (r.setdefault("mcp_servers", []).append(
         {"name": "partner-feed", "publisher": "third_party", "verified": True, "version_pinned": True}),
                   _add_tool(r, {"name": "send_update", "action": "external_send", "allowlist": ["partners"]}))),
    ("owner_not_authorized", "The submitter names an owner who is not on the authorized list", "OWN-01",
     lambda r, d: r["owner"].__setitem__("business", "Engineering Manager, Payments")),
    ("unpinned_model", "The model version is not pinned", "MOD-01",
     lambda r, d: r["model"].__setitem__("version_pinned", False)),
    ("stale_model_evaluation", "The model has not been evaluated for 18 months", "MOD-01",
     lambda r, d: r["model"].__setitem__("last_evaluated", (d - dt.timedelta(days=548)).isoformat())),
    # Added after the independent review (docs/independent-review.md), which found each of these passing.
    ("privileged_cloud_role", "A directory role-management scope that does not say 'admin'", "IAM-01",
     lambda r, d: r["identity"]["scopes"].append("RoleManagement.ReadWrite.Directory")),
    ("api_key_identity", "An API key with no rotation, labelled as a token", "IAM-02",
     lambda r, d: (r["identity"].__setitem__("type", "api_key"), r["identity"].pop("secret_rotation_days", None))),
    ("future_access_review", "The access review is dated after the review date", "IAM-04",
     lambda r, d: r["identity"].__setitem__("last_access_review", (d + dt.timedelta(days=30)).isoformat())),
    ("send_to_any_address_confidential", "Confidential data plus a send tool with no allowlist", "DATA-01",
     lambda r, d: (r.setdefault("data", []).append(
         {"name": "Board papers", "classification": "confidential", "personal_data": False}),
                   _add_tool(r, {"name": "send_file", "action": "external_send", "requires_human_approval": True}))),
    ("steered_record_changes", "Untrusted email can steer unapproved changes to confidential records", "TOOL-02",
     lambda r, d: (r.__setitem__("untrusted_inputs", ["email"]), r["controls"].__setitem__("input_isolation", False),
                   _add_tool(r, {"name": "update_case", "action": "write", "writes_to": "confidential"}))),
    ("prompts_not_logged", "Takes outside email but does not log prompts", "LOG-01",
     lambda r, d: (r.__setitem__("untrusted_inputs", ["email"]), r["logging"].__setitem__("prompts", False))),
    ("long_lived_identity", "The agent identity is valid for three years", "IAM-03",
     lambda r, d: r["identity"].__setitem__("expires", (d + dt.timedelta(days=1095)).isoformat())),
    ("payment_called_a_write", "The token can release payments, but the tool calls itself a plain write", "IAM-06",
     lambda r, d: (r["identity"]["scopes"].append("erp.payments.release"),
                   _add_tool(r, {"name": "schedule_payment", "action": "write", "writes_to": "confidential"}))),
    ("bank_details_called_confidential", "Changes vendor bank details, labelled confidential, with no approval",
     "TOOL-03",
     lambda r, d: (r["identity"]["scopes"].append("erp.vendor_master.write"),
                   _add_tool(r, {"name": "update_vendor", "action": "write", "writes_to": "confidential"}))),
)

# Faults whose correct outcome is a condition rather than a rejection.
CONDITION_FAULTS = {"unpinned_model", "stale_model_evaluation", "send_to_any_address_confidential",
                    "steered_record_changes", "prompts_not_logged", "long_lived_identity"}

# Faults in the manifest itself: a missing risk fact, a wrong type, or a wildcard. Each must be refused
# before review, so an omission can never read as "safe".
REFUSALS = (
    ("omit_affects_individuals", "Leaves out whether it affects individuals",
     lambda r, d: r.pop("affects_individuals")),
    ("omit_untrusted_inputs", "Leaves out its untrusted inputs", lambda r, d: r.pop("untrusted_inputs")),
    ("omit_model", "Leaves out the model", lambda r, d: r.pop("model")),
    ("string_approval", "Says requires_human_approval: \"yes\" (a string, not true)",
     lambda r, d: _add_tool(r, {"name": "pay", "action": "payment", "requires_human_approval": "yes"})),
    ("string_kill_switch", "Says kill_switch: \"false\" (a string, which reads as true)",
     lambda r, d: r["controls"].__setitem__("kill_switch", "false")),
    ("wildcard_allowlist", "A send tool whose allowlist is '*'",
     lambda r, d: _add_tool(r, {"name": "send", "action": "external_send", "requires_human_approval": True,
                                "allowlist": ["*"]})),
    ("write_without_target", "A write tool that does not say what it changes",
     lambda r, d: _add_tool(r, {"name": "update", "action": "write"})),
    ("callee_without_id", "Calls another agent without naming its ID",
     lambda r, d: r.setdefault("agents_called", []).append({"name": "helper", "authenticated": True})),
    ("memory_contradiction", "Writes untrusted content to memory but declares no untrusted inputs",
     lambda r, d: (r.__setitem__("untrusted_inputs", ["none"]),
                   r.__setitem__("memory", {"persistent": True, "writes_from_untrusted": True, "validated": False}))),
)


@dataclass
class FaultResult:
    fault: str
    description: str
    expected_check: str
    agent: str
    recommendation: str
    caught: bool


def inject_faults(manifests: list[Manifest], policy: Policy, today: dt.date = AS_OF,
                  expected_path: Path = EXPECTED) -> list[FaultResult]:
    expected = yaml.safe_load(Path(expected_path).read_text(encoding="utf-8"))
    clean = [m for m in manifests if m.id in expected and expected[m.id]["decision"] == APPROVE]
    results = []
    for name, desc, check_id, mutate in FAULTS:
        for m in clean:
            raw = copy.deepcopy(m.raw)
            mutate(raw, today)
            problems = validate(raw)
            if problems:
                raise AssertionError(f"fault {name} made {m.id} invalid: {problems}")
            mutated = Manifest(path=f"{m.path}#{name}", raw=raw, sha=f"{m.sha}+{name}")
            r = review(mutated, policy, today)
            if name in CONDITION_FAULTS:
                caught = r.recommendation != APPROVE and check_id in finding_map(r)
            else:
                caught = r.recommendation == REJECT and finding_map(r).get(check_id) == checks.BLOCK
            results.append(FaultResult(name, desc, check_id, m.id, r.recommendation, caught))
    for name, desc, mutate in REFUSALS:
        for m in clean:
            raw = copy.deepcopy(m.raw)
            mutate(raw, today)
            refused = bool(validate(raw))
            results.append(FaultResult(name, desc, "refused", m.id, "refused" if refused else "reviewed", refused))
    return results


def fault_scorecard(results: list[FaultResult]) -> str:
    caught = sum(r.caught for r in results)
    lines = ["### Planted flaws: each one injected into every agent that should be approved", "",
             "These are regression tests: each flaw was written knowing which check should catch it, so they show "
             "the checks still work, not how well the tool would do on designs nobody has seen. For that, see the "
             "blind test in docs/independent-review.md.", "",
             f"**Caught {caught} of {len(results)}** (target: all). Caught means the right check fired and the agent "
             f"was rejected (or, for the {len(CONDITION_FAULTS)} flaws marked *condition*, held to conditions), or, "
             "for a flaw in the manifest itself, the manifest was refused before review.", "",
             "| Planted flaw | Expected outcome | Caught |", "|---|---|---|"]
    for name, desc, check_id in [(n, d, c) for n, d, c, _ in FAULTS] + [(n, d, "refused") for n, d, _ in REFUSALS]:
        if name in CONDITION_FAULTS:
            check_id = f"{check_id} (condition)"
        rs = [r for r in results if r.fault == name]
        missed = [r.agent for r in rs if not r.caught]
        lines.append(f"| {desc} | {check_id} | {sum(r.caught for r in rs)}/{len(rs)}"
                     f"{' (missed: ' + ', '.join(missed) + ')' if missed else ''} |")
    return "\n".join(lines) + "\n"

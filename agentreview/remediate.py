"""Fix proposals: the review drafts the fix, a person applies it.

For each finding the review can fix in the design, it drafts the change. Nothing is applied
by the tool: the owning team sees the proposal, with the reason, and a person presses Apply
(on GitHub: "Commit suggestion", or merging the proposed fix branch). The fixes are written by
rules, not by a model, so the same finding always gets the same proposal.

Three kinds of proposal:

- apply:        a complete change to the design that a person can accept as it stands.
- needs input:  a change with a gap only the team can fill (which scopes, which destinations,
                who the technical owner is), marked REPLACE-WITH-... The review refuses a manifest
                that still holds a placeholder, so an unfilled proposal can never go live.
- action:       no design change can fix it; someone has to do something real (review access,
                evaluate the model, name an owner, verify a supplier). The tool never writes an
                attestation: a review date for a review that did not happen is falsified evidence.

Guardrails on every proposal, enforced here and tested (see tests/test_remediate.py):

1. It never writes an attestation (review and evaluation dates, owner confirmation, supplier
   verification, the owner's name).
2. It never widens access: no scope, tool or destination is added; scopes are only removed.
3. It never loosens a control, and never raises autonomy.
4. Each "apply" change must clear its finding when the design is reviewed again, and add none.
5. A control it switches on is a claim about the real system: for medium- and high-risk agents
   the proposal asks for the evidence that proves it, and the pull-request check holds the
   change until that evidence is linked.
6. It changes the design only. The team still makes the change in the real system; the
   proposal says what that is.
"""

from __future__ import annotations

import datetime as dt
import re
from dataclasses import dataclass, field

from . import evaluate as ev
from .checks import READ_ONLY_SCOPE_ENDINGS, Finding
from .manifest import CHANGE_ACTIONS, HIGH_IMPACT_ACTIONS, PLACEHOLDER, Manifest, claims, design_sha, validate
from .policy import Policy
from .yamlpatch import REMOVE, Change, apply, hunks, patch_text

APPLY, NEEDS_INPUT, ACTION = "apply", "needs input", "action"
EVIDENCE_PLACEHOLDER = PLACEHOLDER + "EVIDENCE-LINK"
AUTONOMY_ORDER = {"suggest_only": 0, "act_with_approval": 1, "act_autonomously": 2}

# Fields that record that something happened or was confirmed. Only a person may write them.
ATTESTATIONS = ("identity.last_access_review", "model.last_evaluated", "owner.sponsor_active", "owner.business")


class GuardrailViolation(AssertionError):
    """A proposed fix broke one of the guardrails. The proposal is withheld."""


@dataclass(frozen=True)
class Fix:
    finding: str                      # check ID
    severity: str
    kind: str                         # apply | needs input | action
    title: str                        # what the fix does, in one line
    why: str                          # the finding it answers
    changes: tuple[Change, ...] = ()
    team_steps: tuple[str, ...] = ()  # what the team still does in the real system
    claims: tuple[str, ...] = ()      # controls this fix switches on (evidence needed)


@dataclass
class Proposal:
    manifest: Manifest
    tier: str
    fixes: list[Fix]
    evidence_needed: list[str]        # claims that need an evidence link before the change counts
    patched_raw: dict | None = None
    patched_text: str | None = None
    cleared: list[str] = field(default_factory=list)   # findings the apply changes clear on re-review
    remaining: list[str] = field(default_factory=list)  # findings still open after them

    @property
    def changes(self) -> list[Change]:
        return [c for f in self.fixes for c in f.changes]

    @property
    def has_changes(self) -> bool:
        return bool(self.changes)


def _indices(f: Finding, section: str) -> list[int]:
    found = []
    for e in f.evidence:
        m = re.match(rf"{section}\[(\d+)\]", e)
        if m and int(m.group(1)) not in found:
            found.append(int(m.group(1)))
    return found


def _granting(scopes, p: Policy, action: str) -> list[str]:
    return [str(s) for s in scopes if re.split(r"[.:/]", str(s).lower())[-1] not in READ_ONLY_SCOPE_ENDINGS
            and any(x in str(s).lower() for x in p.scope_capabilities.get(action, ()))]


def _approval(m: Manifest, i: int, f: Finding, extra: tuple[Change, ...] = ()) -> Fix:
    t = m.tools[i]
    name = t.get("name")
    return Fix(f.id, f.severity, APPLY, f"Require a person to approve each '{name}' action", f.detail,
               (Change(("tools", i, "requires_human_approval"), True),) + extra,
               (f"Switch on the approval step for '{name}' in the system that runs it, so each action waits for "
                "a named approver who is not the requester.",
                "Show the approver what will happen (amount, recipient, record) before they approve, so approval "
                "is a real check and not a reflex."),
               (f"tools.{name}.requires_human_approval",))


def _fixes_for(m: Manifest, f: Finding, p: Policy, today: dt.date, tier: str) -> list[Fix]:
    """The fix for one finding. An empty list means the review has no proposal for it."""
    cid = f.id
    if cid in ("TOOL-01",):
        return [_approval(m, i, f) for i in _indices(f, "tools")]
    if cid == "TOOL-03":
        out = []
        for i in _indices(f, "tools"):
            extra = () if m.tools[i].get("writes_to") == "restricted" else (Change(("tools", i, "writes_to"), "restricted"),)
            out.append(_approval(m, i, f, extra))
        return out
    if cid == "TOOL-02":
        own = _indices(f, "tools")
        via = [e.split("-> ", 1)[1].split(" has", 1)[0] for e in f.evidence if e.startswith("agents_called ->")]
        if f.severity == "block":
            out = [_approval(m, i, f) for i in own
                   if m.tools[i].get("action") in HIGH_IMPACT_ACTIONS and not m.tools[i].get("requires_human_approval")]
            out += [Fix(cid, f.severity, ACTION, f"Require approval on {v} in the agent it belongs to", f.detail, (),
                        (f"The called agent's tool {v} has no approval step. Fix that agent first, through its own "
                         "review; this agent's design cannot fix it.",)) for v in via]
            return out
        return [Fix(cid, f.severity, APPLY, "Keep outside content apart from the agent's instructions", f.detail,
                    (Change(("controls", "input_isolation"), True),),
                    ("Pass outside content (email, documents, web pages) to the model as quoted data, never as "
                     "instructions, and do not let it choose which tool runs next (a plan-then-execute or "
                     "action-selector design).",),
                    ("controls.input_isolation",))]
    if cid == "IAM-01":
        scopes = list(m.get("identity.scopes") or [])
        broad = [s for s in scopes if any(pat in str(s).lower() for pat in p.privileged_scope_patterns)]
        new = [PLACEHOLDER + "LEAST-PRIVILEGE-SCOPE" if s in broad else s for s in scopes]
        changes = []
        if broad:
            changes.append(Change(("identity", "scopes"), list(dict.fromkeys(new))))
        if m.get("identity.standing_admin"):
            changes.append(Change(("identity", "standing_admin"), False))
        kind = NEEDS_INPUT if broad else APPLY
        return [Fix(cid, f.severity, kind, "Replace administrative access with only the scopes each tool needs",
                    f.detail, tuple(changes),
                    ("List the narrowest scope each tool needs in place of the placeholder, then remove the "
                     "administrative role from the identity in the identity provider.",))]
    if cid == "IAM-02":
        changes = [Change(("identity", "credential"), "short_lived_token")]
        if m.get("identity.type") == "api_key":
            changes.append(Change(("identity", "type"), "workload_identity"))
        if m.get("identity.secret_rotation_days") is not None:
            changes.append(Change(("identity", "secret_rotation_days"), REMOVE))
        return [Fix(cid, f.severity, APPLY, "Move to a workload identity with short-lived tokens", f.detail,
                    tuple(changes),
                    ("Issue the agent a workload identity, then revoke the old secret or API key. The weekly "
                     "check against the identity provider confirms it.",))]
    if cid == "IAM-03":
        days = min(p.review_every_days[tier], p.max_identity_lifetime_days)
        expires = today + dt.timedelta(days=days)
        return [Fix(cid, f.severity, APPLY, f"Set the identity to expire on {expires}, at the next review", f.detail,
                    (Change(("identity", "expires"), expires),),
                    ("Set this expiry on the identity in the identity provider; renewal then goes through review.",))]
    if cid == "IAM-04":
        return [Fix(cid, f.severity, ACTION, "Review the agent's access with its owner and record the date", f.detail,
                    (), ("Check each scope against what the agent's tools need, remove the rest, and record the date "
                         "of the review. The tool never fills in this date for you.",))]
    if cid == "IAM-05":
        return [Fix(cid, f.severity, APPLY, "Give the agent its own workload identity", f.detail,
                    (Change(("identity", "type"), "workload_identity"),),
                    ("Stop running the agent on a person's delegated access; issue it its own identity so its "
                     "actions are traceable to it.",))]
    if cid == "IAM-06":
        scopes = [str(s) for s in m.get("identity.scopes") or []]
        declared = {t.get("action") for t in m.tools} | ({"call_agent"} if m.raw.get("agents_called") else set())
        drop = {s for action in p.scope_capabilities if action not in declared for s in _granting(scopes, p, action)}
        keep = [s for s in scopes if s not in drop]
        if not drop or not keep:
            return []
        return [Fix(cid, f.severity, APPLY, "Remove access the declared tools do not use: " + ", ".join(sorted(drop)),
                    f.detail, (Change(("identity", "scopes"), keep),),
                    ("Remove these scopes from the identity. If the agent really needs one, declare the tool that "
                     "uses it, with its approval step, instead.",))]
    if cid == "MOD-01":
        if m.get("model.version_pinned") is not True:
            return [Fix(cid, f.severity, APPLY, "Pin the model version", f.detail,
                        (Change(("model", "version_pinned"), True),),
                        ("Pin the exact model version in the deployment configuration, so a provider update cannot "
                         "change the agent's behaviour unreviewed.",), ("model.version_pinned",))]
        return [Fix(cid, f.severity, ACTION, "Re-evaluate the model and record the date", f.detail, (),
                    ("Run the agent's evaluation set against the pinned model and record the result and date. The "
                     "tool never fills in this date for you.",))]
    if cid == "DATA-01":
        out = []
        for i in _indices(f, "tools"):
            name = m.tools[i].get("name")
            out.append(Fix(cid, f.severity, NEEDS_INPUT, f"Limit '{name}' to approved destinations", f.detail,
                           (Change(("tools", i, "allowlist"), [PLACEHOLDER + "APPROVED-DESTINATION"]),),
                           (f"Name each destination '{name}' may send to in place of the placeholder, and enforce "
                            "the list in the sending system, not in the prompt.",),
                           (f"tools.{name}.allowlist",)))
        return out
    if cid == "MEM-01":
        return [Fix(cid, f.severity, APPLY, "Check content before it is written to long-term memory", f.detail,
                    (Change(("memory", "validated"), True),),
                    ("Validate or quarantine outside content before it reaches long-term memory, and keep a record "
                     "of what was written and from where.",), ("memory.validated",))]
    if cid == "SUP-01":
        out = []
        for i in _indices(f, "mcp_servers"):
            srv = (m.raw.get("mcp_servers") or [])[i]
            name = srv.get("name")
            if not srv.get("version_pinned"):
                out.append(Fix(cid, f.severity, APPLY, f"Pin MCP server '{name}' to a reviewed version", f.detail,
                               (Change(("mcp_servers", i, "version_pinned"), True),),
                               ("Pin the server to the version that was reviewed; upgrades come back through "
                                "review.",), (f"mcp_servers.{name}.version_pinned",)))
            if srv.get("publisher") == "third_party" and not srv.get("verified"):
                out.append(Fix(cid, f.severity, ACTION, f"Verify the publisher of MCP server '{name}'", f.detail, (),
                               ("Verify who publishes the server and how it is signed, through third-party risk "
                                "management. The tool never marks a supplier as verified for you.",)))
        return out
    if cid == "EXEC-01":
        changes = []
        if not m.get("code_execution.sandboxed"):
            changes.append(Change(("code_execution", "sandboxed"), True))
        changes.append(Change(("code_execution", "network_egress"), False))
        made = (["code_execution.sandboxed"] if not m.get("code_execution.sandboxed") else []) + \
            ["code_execution.network_egress"]
        return [Fix(cid, f.severity, APPLY, "Run generated code in a sandbox with no internet access", f.detail,
                    tuple(changes), ("Run the agent's code in an isolated sandbox with outbound network blocked.",),
                    tuple(made))]
    if cid == "A2A-01":
        out = []
        for i, a in enumerate(m.raw.get("agents_called") or []):
            if f"agents_called[{i}].agent = {a.get('agent')!r}" in f.evidence:
                out.append(Fix(cid, f.severity, ACTION, f"Submit {a.get('agent')} for review", f.detail, (),
                               (f"{a.get('agent')} is not in the reviewed inventory. It must be reviewed and signed "
                                "before this agent may call it.",)))
            elif f"agents_called[{i}].authenticated = {a.get('authenticated')!r}" in f.evidence:
                out.append(Fix(cid, f.severity, APPLY, f"Authenticate calls to {a.get('agent')}", f.detail,
                               (Change(("agents_called", i, "authenticated"), True),),
                               ("Authenticate each call between the agents (for example signed requests or mutual "
                                "TLS with workload identities).",), (f"agents_called.{a.get('agent')}.authenticated",)))
        return out
    if cid == "HUM-01":
        writers = [t.get("name") for t in m.tools if t.get("action") != "read"]
        if writers:  # suggestions only means no tool that acts: that is a redesign, not an edit
            return [Fix(cid, f.severity, ACTION, "Redesign so a person makes each decision about a person", f.detail,
                        (), (f"Remove the agent's ability to act on people ({', '.join(writers)}); it drafts a "
                             "suggestion and a person makes, records and can explain the decision.",
                             "Then resubmit the design with autonomy: suggest_only.",))]
        return [Fix(cid, f.severity, APPLY, "Limit the agent to suggestions; a person decides", f.detail,
                    (Change(("autonomy",), "suggest_only"),),
                    ("Change the agent so it only suggests; a person makes, records and can explain each decision "
                     "about a person.",))]
    if cid == "HUM-02":
        return [Fix(cid, f.severity, APPLY, "Tell customers they are dealing with an AI", f.detail,
                    (Change(("discloses_ai",), True),),
                    ("Show a clear notice at the start of each conversation, with a way to reach a person.",),
                    ("discloses_ai",))]
    if cid == "LOG-01":
        changes, made = [], []
        if not m.get("logging.tool_calls"):
            changes.append(Change(("logging", "tool_calls"), True))
            made.append("logging.tool_calls")
        if m.untrusted_inputs and not m.get("logging.prompts"):
            changes.append(Change(("logging", "prompts"), True))
            made.append("logging.prompts")
        if not m.get("logging.retention_days"):
            changes.append(Change(("logging", "retention_days"), p.min_log_retention_days))
        return [Fix(cid, f.severity, APPLY, "Log every tool call, and the prompts that led to it", f.detail,
                    tuple(changes), ("Send the agent's tool calls, approvals and prompts to the central log store.",),
                    tuple(made))]
    if cid == "LOG-02":
        return [Fix(cid, f.severity, APPLY, f"Keep logs for {p.min_log_retention_days} days", f.detail,
                    (Change(("logging", "retention_days"), p.min_log_retention_days),),
                    ("Set the retention on the log store to match.",))]
    if cid == "OWN-01":
        if not (m.raw.get("owner") or {}).get("technical") and "owner.technical" in " ".join(f.evidence):
            return [Fix(cid, f.severity, NEEDS_INPUT, "Name the technical owner", f.detail,
                        (Change(("owner", "technical"), PLACEHOLDER + "TECHNICAL-OWNER"),),
                        ("Name the team that will carry out fixes and conditions.",))]
        return [Fix(cid, f.severity, ACTION, "Name an accountable business owner who confirms ownership", f.detail, (),
                    ("A business owner from owners.yaml confirms they own the agent and its risk. Only they can "
                     "confirm it; the tool never does.",))]
    if cid == "OWN-02":
        return [Fix(cid, f.severity, APPLY, "Add a tested way to stop the agent", f.detail,
                    (Change(("controls", "kill_switch"), True),),
                    ("Build a switch that stops the agent within minutes, test it, and record the test.",),
                    ("controls.kill_switch",))]
    if cid == "OWN-03":
        return [Fix(cid, f.severity, APPLY, "Rate-limit actions that change things", f.detail,
                    (Change(("controls", "rate_limits"), True),),
                    ("Set limits on how many changes the agent can make per minute and per day.",),
                    ("controls.rate_limits",))]
    return []


def _get(raw: dict, path: str):
    node = raw
    for part in path.split("."):
        if not isinstance(node, dict) or part not in node:
            return None
        node = node[part]
    return node


def _bool_never_loosened(before: dict, after: dict) -> list[str]:
    problems = []
    tighter_true = ("controls.kill_switch", "controls.rate_limits", "controls.input_isolation",
                    "code_execution.sandboxed", "memory.validated", "logging.tool_calls", "logging.prompts",
                    "discloses_ai", "model.version_pinned")
    for path in tighter_true:
        if _get(before, path) is True and _get(after, path) is not True:
            problems.append(f"{path} was switched off")
    if _get(before, "code_execution.network_egress") is False and _get(after, "code_execution.network_egress") is not False:
        problems.append("code_execution.network_egress was opened")
    if (_get(after, "logging.retention_days") or 0) < (_get(before, "logging.retention_days") or 0):
        problems.append("logging.retention_days was shortened")
    if AUTONOMY_ORDER.get(after.get("autonomy"), 9) > AUTONOMY_ORDER.get(before.get("autonomy"), 9):
        problems.append("autonomy was raised")
    return problems


def guardrails(before: dict, after: dict) -> list[str]:
    """Every way the proposed design is riskier or less honest than the original. Must be empty."""
    problems = _bool_never_loosened(before, after)
    for path in ATTESTATIONS:
        if _get(before, path) != _get(after, path):
            problems.append(f"{path} is an attestation and was changed by the tool")
    real = lambda s: PLACEHOLDER not in str(s)  # noqa: E731
    added = {s for s in _get(after, "identity.scopes") or [] if real(s)} - set(_get(before, "identity.scopes") or [])
    if added:
        problems.append(f"access was added: {sorted(added)}")
    if _get(after, "identity.standing_admin") is True and _get(before, "identity.standing_admin") is not True:
        problems.append("standing admin was granted")
    tb, ta = before.get("tools") or [], after.get("tools") or []
    if [(t.get("name"), t.get("action")) for t in tb] != [(t.get("name"), t.get("action")) for t in ta]:
        problems.append("tools were added, removed or changed")
    for b, a in zip(tb, ta):
        if b.get("requires_human_approval") is True and a.get("requires_human_approval") is not True:
            problems.append(f"approval was removed from {b.get('name')}")
        new_dest = {d for d in a.get("allowlist") or [] if real(d)} - set(b.get("allowlist") or [])
        if new_dest:
            problems.append(f"destinations were added to {b.get('name')}: {sorted(new_dest)}")
    for section, key in (("mcp_servers", "verified"), ("mcp_servers", "version_pinned"),
                         ("agents_called", "authenticated")):
        for b, a in zip(before.get(section) or [], after.get(section) or []):
            if section == "mcp_servers" and key == "verified" and b.get(key) != a.get(key):
                problems.append(f"{section}.{b.get('name')}.verified is an attestation and was changed by the tool")
            elif b.get(key) is True and a.get(key) is not True:
                problems.append(f"{section}.{b.get('name') or b.get('agent')}.{key} was switched off")
    if len(before.get("mcp_servers") or []) != len(after.get("mcp_servers") or []) or \
            len(before.get("agents_called") or []) != len(after.get("agents_called") or []):
        problems.append("MCP servers or called agents were added or removed")
    return problems


def propose(m: Manifest, policy: Policy, today: dt.date, text: str | None = None) -> Proposal:
    """Draft the fixes for one agent and check them against the guardrails."""
    r = ev.review(m, policy, today)
    fixes = [fx for f in r.findings for fx in _fixes_for(m, f, policy, today, r.tier)]
    seen: dict[tuple, str] = {}
    unique = []
    for fx in fixes:  # one change per path: the first proposal makes it (e.g. TOOL-01 and TOOL-02 on one tool)
        changes = tuple(c for c in fx.changes if c.path not in seen)
        title = fx.title
        if fx.changes and not changes:
            title += f" (the same change as {seen[fx.changes[0].path]})"
        for c in changes:
            seen[c.path] = fx.finding
        unique.append(Fix(fx.finding, fx.severity, fx.kind, title, fx.why, changes, fx.team_steps, fx.claims))
    fixes = unique
    needs_evidence = r.tier in policy.evidence_required_tiers
    claimed = [c for fx in fixes for c in fx.claims]
    proposal = Proposal(m, r.tier, fixes, claimed if needs_evidence else [])
    if not proposal.has_changes:
        proposal.remaining = sorted({f.id for f in r.findings})
        return proposal
    changes = proposal.changes
    if needs_evidence and claimed:
        changes = changes + [Change(("evidence", c), EVIDENCE_PLACEHOLDER) for c in claimed
                             if c not in (m.raw.get("evidence") or {})]
    after = apply(m.raw, changes)
    problems = guardrails(m.raw, after)
    if problems:
        raise GuardrailViolation(f"{m.id}: {'; '.join(problems)}")
    proposal.patched_raw = after
    if text is not None:
        proposal.patched_text = patch_text(text, m.raw, changes)
    # Re-review with the complete ("apply") changes only: each must clear its finding and add none.
    applied = apply(m.raw, [c for fx in fixes if fx.kind == APPLY for c in fx.changes])
    if validate(applied):
        raise GuardrailViolation(f"{m.id}: the applied fixes make the design invalid: {validate(applied)}")
    again = ev.review(Manifest(m.path, applied, design_sha(applied), m.callees), policy, today)
    before_ids, after_ids = {f.id for f in r.findings}, {f.id for f in again.findings}
    new = after_ids - before_ids
    if new:
        raise GuardrailViolation(f"{m.id}: the applied fixes raise new findings {sorted(new)}")
    proposal.cleared = sorted({fx.finding for fx in fixes if fx.kind == APPLY} - after_ids)
    proposal.remaining = sorted(after_ids)
    return proposal


def new_claims_without_evidence(base: dict | None, raw: dict, tier: str, policy: Policy) -> list[str]:
    """Controls this change newly claims, with no evidence linked. The gate holds the change until there is."""
    if tier not in policy.evidence_required_tiers:
        return []
    before = claims(base) if base else {}
    linked = {k for k, v in (raw.get("evidence") or {}).items() if isinstance(v, str) and PLACEHOLDER not in v}
    return sorted(c for c in claims(raw) if c not in before and c not in linked)


def evidence_coverage(manifests: list[Manifest], policy: Policy, today: dt.date) -> tuple[int, int]:
    """(claims with evidence, claims made) across agents whose tier requires evidence."""
    have = made = 0
    for m in manifests:
        if ev.review(m, policy, today).tier not in policy.evidence_required_tiers:
            continue
        cl = claims(m.raw)
        linked = {k for k, v in (m.raw.get("evidence") or {}).items() if isinstance(v, str) and PLACEHOLDER not in v}
        made += len(cl)
        have += len(set(cl) & linked)
    return have, made


# --- How a proposal is shown to people --------------------------------------------------------

KIND_LABEL = {APPLY: "Ready to apply", NEEDS_INPUT: "Needs your input", ACTION: "Action for your team"}


def suggestion_comments(proposal: Proposal, path: str, original_text: str,
                        commentable: set[int] | None) -> tuple[list[dict], list[str]]:
    """One-click suggestions for the pull request (path, lines, body), and the hunks that could not be
    placed on the pull request's changed lines, as text for the summary comment."""
    from .report import md_safe
    if not proposal.patched_text:
        return [], []
    comments, leftover = [], []
    fixes = [fx for fx in proposal.fixes if fx.changes]
    for h in hunks(original_text, proposal.patched_text):
        if any("`" in line for line in h.new):  # would break out of the code block: never shown inline
            leftover.append(f"Lines {h.start}-{h.end} of `{md_safe(path)}` have a proposed change that cannot be "
                            "shown here safely; run `agentreview fix` to see it.")
            continue
        lines = set(range(h.start, h.end + 1))
        explained = _explain_hunk(proposal, original_text, h, fixes)
        proof = any(EVIDENCE_PLACEHOLDER in line for line in h.new)
        heads = [f"**{fx.finding} · {KIND_LABEL[fx.kind]}: {md_safe(fx.title)}.** {md_safe(fx.why)}" for fx in explained]
        if proof:
            heads.append("**Proof needed.** Each control the fixes switch on needs a link to what proves it in the "
                         "real system: replace each `REPLACE-WITH-EVIDENCE-LINK` with a change ticket (such as "
                         "CHG-1234) or an https link. The check holds the change until you do.")
        body = "\n".join([
            "<!-- agentreview-fix -->",
            *(heads or ["**Part of the proposed fixes for this agent.**"]),
            "", "```suggestion", *h.new, "```", "",
            "Pressing **Commit suggestion** changes the design only. Nothing changes unless someone on your team "
            "applies it.",
            *[f"- In the real system: {md_safe(step)}" for fx in explained for step in fx.team_steps],
            *(["- Then link the proof of each control you switched on under `evidence:` (the check requires it "
               "for medium and high risk)."] if any(fx.claims for fx in explained) and proposal.evidence_needed
              and not proof else []),
            "", "_Drafted by rules, not by AI. The same finding always gets the same proposal._"])
        if commentable is None or lines <= commentable:
            c = {"path": path, "line": h.end, "side": "RIGHT", "body": body}
            if h.end > h.start:
                c |= {"start_line": h.start, "start_side": "RIGHT"}
            comments.append(c)
        else:
            leftover.append("\n".join([f"Lines {h.start}-{h.end} of `{md_safe(path)}` would become:", "```yaml",
                                       *h.new, "```"]))
    return comments, leftover


def _explain_hunk(proposal: Proposal, original_text: str, h, fixes: list[Fix]) -> list[Fix]:
    """The fixes whose changes this hunk makes."""
    import yaml
    a = original_text.rstrip("\n").split("\n")
    text = "\n".join(a[:h.start - 1] + list(h.new) + a[h.end:]) + "\n"
    try:
        parsed = yaml.safe_load(text)
    except yaml.YAMLError:
        return fixes
    def at(raw, path):
        node = raw
        for k in path:
            try:
                node = node[k]
            except (KeyError, IndexError, TypeError):
                return REMOVE
        return node
    return [fx for fx in fixes if any(at(parsed, c.path) == c.value and at(proposal.manifest.raw, c.path) != c.value
                                      for c in fx.changes)]


def _shown_path(path: str) -> str:
    from pathlib import Path
    try:
        return Path(path).resolve().relative_to(Path.cwd().resolve()).as_posix()
    except ValueError:
        return Path(path).name


def markdown(proposal: Proposal, compare_url: str | None = None, intake: dict | None = None,
             reason: str = "") -> str:
    """The proposal as the owning team reads it: an issue body or a file."""
    m, owner = proposal.manifest, proposal.manifest.raw.get("owner") or {}
    shown = _shown_path(m.path)
    lines = [f"<!-- agentreview-remediation:{m.id} -->",
             f"## Proposed fixes for {m.id} {m.name}", "",
             f"**Business owner:** {owner.get('business') or '(none)'} · **Technical owner:** "
             f"{owner.get('technical') or '(none)'} · **Risk:** {proposal.tier}"
             + (f" · **Why now:** {reason}" if reason else ""), "",
             "**Nothing changes until someone on your team applies it.** The review drafted these fixes by rules; "
             "your team decides.", "",
             "| Finding | Proposal | What happens |", "|---|---|---|"]
    for fx in proposal.fixes:
        what = {APPLY: "Apply it as it stands", NEEDS_INPUT: "Fill in the REPLACE-WITH- value, then apply",
                ACTION: "Do it, then record it"}[fx.kind]
        lines.append(f"| {fx.finding} ({fx.severity}) | {fx.title} | {KIND_LABEL[fx.kind]}: {what} |")
    if proposal.has_changes:
        lines += ["", "### How to apply", ""]
        if compare_url:
            lines.append(f"1. [Review the proposed change and open a pull request]({compare_url}). It changes "
                         f"`{shown}` only.")
        else:
            lines.append(f"1. Review the proposed change to `{shown}`.")
        lines += ["2. Fill in anything marked `REPLACE-WITH-`. The review refuses the design until you do."]
        if proposal.evidence_needed:
            lines.append("3. Link the proof for each control you switch on, under `evidence:` (a change ticket or "
                         "a link to the configuration): " + ", ".join(f"`{c}`" for c in proposal.evidence_needed) + ".")
        lines += [f"{4 if proposal.evidence_needed else 3}. Merge when the review check passes. Merging is your "
                  "**Apply**: the tool never merges.",
                  f"{5 if proposal.evidence_needed else 4}. Sign the decision for the new design; the check names "
                  "who must sign."]
        if proposal.cleared:
            lines += ["", f"Applying the ready-to-apply fixes clears: {', '.join(proposal.cleared)}."]
    steps = [s for fx in proposal.fixes for s in fx.team_steps]
    if steps:
        lines += ["", "### What your team still does in the real system", "", *[f"- {s}" for s in dict.fromkeys(steps)]]
    if proposal.remaining:
        lines += ["", f"Still open after the ready-to-apply fixes: {', '.join(proposal.remaining)}."]
    if intake:
        lines += ["", "### Not right for this agent?", "",
                  f"- [Ask for an exception]({intake['exception']}) (conditions only, signed by a risk approver, "
                  "90 days at most)",
                  f"- [Tell us this finding is wrong]({intake['dispute']}). Every dispute is read, and rules that "
                  "are often wrong get fixed."]
    return "\n".join(lines) + "\n"

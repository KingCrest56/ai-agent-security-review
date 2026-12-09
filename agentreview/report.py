"""Decision records, pull-request comments and the review index."""

from __future__ import annotations

import json

from . import __version__
from .checks import CHECKS
from .decision import APPROVE, CONDITIONS, LABEL, REJECT, Review
from .frameworks import ISO_42001_ANNEX_A, OWASP_AGENTIC

ICON = {APPROVE: "🟢", CONDITIONS: "🟡", REJECT: "🔴"}
SEV = {"block": "Blocks go-live", "condition": "Condition"}


def _owasp(ids) -> str:
    return ", ".join(f"{i} {OWASP_AGENTIC[i]}" for i in ids)


def decision_record(r: Review, organization: str) -> str:
    m = r.manifest
    raw = m.raw
    tools = ", ".join(f"{t.get('name')} ({t.get('action')}{', approval' if t.get('requires_human_approval') else ''})"
                      for t in m.tools) or "none"
    data = ", ".join(f"{d.get('name')} ({d.get('classification')}{', personal' if d.get('personal_data') else ''})"
                     for d in raw.get("data") or []) or "none"
    lines = [
        f"# {m.id} {m.name}: {ICON[r.recommendation]} {LABEL[r.recommendation]}",
        "",
        f"_Security design review for an AI agent at {organization}. Synthetic example._",
        "",
        "| | |",
        "|---|---|",
        f"| Purpose | {raw.get('purpose')} |",
        f"| Recommendation | **{LABEL[r.recommendation]}** |",
        f"| Risk tier | {r.tier.capitalize()}: {', '.join(r.tier_reasons)} |",
        f"| Decision owner (accepts the risk) | {r.decision_owner} |",
        f"| Conditions owner (makes the fixes) | {r.conditions_owner} |",
        f"| Reviewed | {r.reviewed_on}, design version `{m.sha}`, policy version `{r.policy_sha}` |",
        f"| Must sign before go-live | {', '.join(r.required_approvers) if r.recommendation != REJECT else 'n/a: fix and resubmit'} |",
        f"| Conditions due | {r.conditions_due or 'n/a'} |",
        f"| Next review | {r.next_review or 'after the blocking findings are fixed'} |",
        "",
        "## Summary for the decision owner",
        "",
        r.summary,
        "",
        f"_Summary drafted by: {r.summary_source}. The outcome above comes from the checks, not the summary._",
        "",
        "## What the agent is",
        "",
        "| | |",
        "|---|---|",
        f"| Environment | {raw.get('environment')} |",
        f"| Autonomy | {raw.get('autonomy')} |",
        f"| Identity | {m.get('identity.type')}, {m.get('identity.credential')}; scopes: "
        f"{', '.join(map(str, m.get('identity.scopes') or [])) or 'none'} |",
        f"| Data | {data} |",
        f"| Tools | {tools} |",
        f"| Content from outside | {', '.join(m.untrusted_inputs) or 'none'} |",
        f"| MCP servers | {', '.join(s.get('name') for s in raw.get('mcp_servers') or []) or 'none'} |",
        "",
        "## Findings",
        "",
    ]
    if not r.findings:
        lines.append("None. Every check passed.")
    for f in sorted(r.findings, key=lambda f: (f.severity != "block", f.id)):
        c = f.check
        lines += [
            f"### {f.id} {c.title}: {SEV[f.severity]}",
            "",
            f.detail,
            "",
            f"- **Required:** {c.control}",
            f"- **Evidence (from the manifest):** " + "; ".join(f"`{e}`" for e in f.evidence),
            f"- **OWASP Agentic Top 10:** {_owasp(c.owasp)}",
            f"- **STRIDE:** {', '.join(c.stride)} · **NIST AI RMF:** {', '.join(c.nist)} · **ISO/IEC 42001 Annex A:** "
            + ", ".join(f"{a} {ISO_42001_ANNEX_A[a]}" for a in c.iso42001),
            "",
        ]
    lines += ["## Residual risk", "", r.residual_risk, ""]
    if r.recommendation != REJECT:
        lines += ["## Decision", "",
                  f"No agent goes live on a recommendation alone. {' and '.join(r.required_approvers)} sign(s) in "
                  f"`decisions/{m.id}.yaml`:", "", "```yaml",
                  f"agent: {m.id}", f"manifest_sha: {m.sha}", f"decision: {r.recommendation}", "approvals:"]
        lines += [f"  - {{role: \"{a}\", date: YYYY-MM-DD}}" for a in r.required_approvers]
        lines += ["conditions_accepted: [" + ", ".join(sorted({f.id for f in r.conditions})) + "]", "```", ""]
    for note in r.notes:
        lines += [f"> {note}", ""]
    lines.append(f"_agentreview {__version__}. Every finding cites the manifest fields it relied on._")
    return "\n".join(lines) + "\n"


def md_safe(text) -> str:
    """Submitter-written text, made inert in a pull-request comment: no tables broken, no HTML, no
    links or images, no @mentions."""
    text = " ".join(str(text).split())
    for ch, rep in (("\\", "\\\\"), ("|", "\\|"), ("<", "&lt;"), (">", "&gt;"), ("`", "'"),
                    ("[", "\\["), ("]", "\\]"), ("!", "\\!"), ("*", "\\*"), ("_", "\\_")):
        text = text.replace(ch, rep)
    return text.replace("@", "@\u200b")


def pr_comment(results: list[tuple[Review, bool, str]], removals: list[tuple[str, str, bool, str]] = (),
               notices: list[str] = (), blocked: bool | None = None, proposals: dict | None = None) -> str:
    """One comment per pull request, covering every changed agent."""
    allowed_all = all(ok for _, ok, _ in results) and all(ok for *_, ok, _ in removals)
    if blocked is not None:
        allowed_all = allowed_all and not blocked
    lines = ["<!-- agentreview -->",
             f"## AI agent security review: {'✅ may merge' if allowed_all else '⛔ blocked'}", ""]
    for n in notices:
        lines += [f"> {n}", ""]
    if results:
        lines += ["| Agent | Recommendation | Risk | Blocking | Conditions | Can go live? |",
                  "|---|---|---|---|---|---|"]
    for r, ok, why in results:
        lines.append(f"| {md_safe(r.manifest.id)} {md_safe(r.manifest.name)} | {ICON[r.recommendation]} "
                     f"{LABEL[r.recommendation]} | {r.tier} | {len(r.blocking)} | {len(r.conditions)} | "
                     f"{'Yes' if ok else 'No'}: {md_safe(why)} |")
    if removals:
        lines += ["", "| Removed agent | Can be removed? |", "|---|---|"]
        lines += [f"| {md_safe(i)} {md_safe(name)} | {'Yes' if ok else 'No'}: {md_safe(why)} |"
                  for i, name, ok, why in removals]
    for r, ok, why in results:
        lines += ["", f"### {md_safe(r.manifest.id)} {md_safe(r.manifest.name)}", "", md_safe(r.summary), ""]
        for f in sorted(r.findings, key=lambda f: (f.severity != "block", f.id)):
            lines.append(f"- **{f.id} {f.check.title}** ({SEV[f.severity].lower()}, "
                         f"{', '.join(f.check.owasp) or 'no OWASP item'}): {md_safe(f.detail)}")
        lines += _proposal_lines((proposals or {}).get(r.manifest.id))
    lines += ["", "_Rules decide the outcome and draft the fixes; people apply them and the decision owner signs. "
                  "Full records: `agentreview review`._"]
    return "\n".join(lines) + "\n"


def _proposal_lines(entry) -> list[str]:
    if not entry:
        return []
    from .remediate import KIND_LABEL
    proposal, placed, leftover = entry
    lines = ["", "**Proposed fixes.** Nothing changes unless you apply them."
             + (" Ready-to-apply changes have a **Commit suggestion** button on the *Files changed* tab." if placed else "")]
    for fx in proposal.fixes:
        lines.append(f"- {fx.finding} · {KIND_LABEL[fx.kind]}: {md_safe(fx.title)}")
    if proposal.evidence_needed:
        lines.append("- Then link the proof under `evidence:` for: " + ", ".join(f"`{c}`" for c in proposal.evidence_needed))
    lines += ["", *leftover] if leftover else []
    return lines


def index(reviews: list[Review]) -> str:
    counts = {k: sum(r.recommendation == k for r in reviews) for k in (APPROVE, CONDITIONS, REJECT)}
    lines = ["# Sample reviews", "",
             f"{len(reviews)} fictional agents: {counts[APPROVE]} approve, {counts[CONDITIONS]} approve with "
             f"conditions, {counts[REJECT]} reject.", "",
             "| Agent | Environment | Risk | Recommendation | Findings |", "|---|---|---|---|---|"]
    for r in reviews:
        ids = ", ".join(f.id for f in sorted(r.findings, key=lambda f: (f.severity != "block", f.id))) or "none"
        lines.append(f"| [{r.manifest.id} {r.manifest.name}]({r.manifest.id}.md) | {r.manifest.raw.get('environment')} "
                     f"| {r.tier} | {ICON[r.recommendation]} {LABEL[r.recommendation]} | {ids} |")
    return "\n".join(lines) + "\n"


def checks_catalog() -> str:
    lines = ["# Checks", "", "Every check reads the manifest and cites the fields it relied on. "
             "`block` means reject until fixed; `condition` means go live only once the owner accepts it.", "",
             "| ID | Check | Required | OWASP Agentic Top 10 | STRIDE | NIST AI RMF | ISO/IEC 42001 Annex A |",
             "|---|---|---|---|---|---|---|"]
    for c in CHECKS:
        lines.append(f"| {c.id} | {c.title} | {c.control} | {_owasp(c.owasp)} | {', '.join(c.stride)} | "
                     f"{', '.join(c.nist)} | {', '.join(c.iso42001)} |")
    covered = sorted({o for c in CHECKS for o in c.owasp})
    lines += ["", f"OWASP Agentic Top 10 coverage: {len(covered)} of 10 ({', '.join(covered)})."]
    return "\n".join(lines) + "\n"


def record_json(r: Review) -> str:
    return json.dumps({
        "schema": "agentreview.decision/1", "agentreview_version": __version__,
        "agent": r.manifest.id, "name": r.manifest.name, "manifest_sha": r.manifest.sha,
        "policy_sha": r.policy_sha, "required_approvers": list(r.required_approvers),
        "reviewed_on": r.reviewed_on.isoformat(), "risk_tier": r.tier, "tier_reasons": list(r.tier_reasons),
        "recommendation": r.recommendation, "decision_owner": r.decision_owner,
        "conditions_owner": r.conditions_owner,
        "conditions_due": r.conditions_due.isoformat() if r.conditions_due else None,
        "next_review": r.next_review.isoformat() if r.next_review else None,
        "residual_risk": r.residual_risk, "summary": r.summary, "summary_source": r.summary_source,
        "findings": [{"check": f.id, "title": f.check.title, "severity": f.severity, "detail": f.detail,
                      "evidence": list(f.evidence), "owasp": list(f.check.owasp), "stride": list(f.check.stride),
                      "nist_ai_rmf": list(f.check.nist), "iso42001": list(f.check.iso42001)} for f in r.findings],
    }, indent=2) + "\n"

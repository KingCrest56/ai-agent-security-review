"""Fix proposals: the review drafts, a person applies, and the guardrails always hold."""

import copy
import datetime as dt
from pathlib import Path

import pytest
import yaml

from agentreview import evaluate as ev
from agentreview import manifest as mf
from agentreview import remediate as rm
from agentreview.yamlpatch import Change, hunks, patch_text
from conftest import AS_OF, ROOT


def _variants(agents, policy):
    """Every agent in the inventory, plus every planted flaw in every agent that should pass."""
    expected = yaml.safe_load((ROOT / "eval" / "expected.yaml").read_text())
    out = list(agents.values())
    clean = [m for m in agents.values() if expected.get(m.id, {}).get("decision") == "approve"]
    for name, _, _, mutate in ev.FAULTS:
        for m in clean:
            raw = copy.deepcopy(m.raw)
            mutate(raw, AS_OF)
            out.append(mf.Manifest(path=m.path, raw=raw, sha=mf.design_sha(raw)))
    return out


def test_every_proposal_keeps_the_guardrails(agents, policy):
    """No proposal widens access, loosens a control, raises autonomy, writes an attestation, or adds a finding."""
    count = 0
    for m in _variants(agents, policy):
        proposal = rm.propose(m, policy, AS_OF)  # raises GuardrailViolation on any breach
        if proposal.patched_raw is not None:
            assert rm.guardrails(m.raw, proposal.patched_raw) == [], m.id
            count += 1
    assert count >= 100


def test_every_finding_in_the_planted_flaws_gets_a_proposal_or_an_action(agents, policy):
    for m in _variants(agents, policy):
        r = ev.review(m, policy, AS_OF)
        proposal = rm.propose(m, policy, AS_OF)
        assert {f.id for f in r.findings} <= {fx.finding for fx in proposal.fixes}, m.id


def test_the_tool_never_writes_an_attestation(variant, policy):
    stale = variant("AG-01", lambda r: (r["identity"].__setitem__("last_access_review", dt.date(2025, 1, 1)),
                                        r["model"].__setitem__("last_evaluated", dt.date(2024, 1, 1))))
    proposal = rm.propose(stale, policy, AS_OF)
    by_id = {fx.finding: fx for fx in proposal.fixes}
    assert by_id["IAM-04"].kind == rm.ACTION and not by_id["IAM-04"].changes
    assert by_id["MOD-01"].kind == rm.ACTION and not by_id["MOD-01"].changes
    assert "never fills in this date" in " ".join(by_id["IAM-04"].team_steps)


def test_a_breach_is_withheld_not_proposed(agents):
    before = agents["AG-04"].raw
    widened = copy.deepcopy(before)
    widened["identity"]["scopes"].append("erp:*")
    widened["identity"]["last_access_review"] = AS_OF
    problems = rm.guardrails(before, widened)
    assert any("access was added" in p for p in problems)
    assert any("attestation" in p for p in problems)


def test_applying_the_ready_fixes_clears_the_findings(agents, policy):
    m = agents["AG-04"]
    proposal = rm.propose(m, policy, AS_OF, Path(m.path).read_text())
    assert set(proposal.cleared) == {"TOOL-01", "TOOL-02", "LOG-01"}
    applied = rm.apply(m.raw, [c for fx in proposal.fixes if fx.kind == rm.APPLY for c in fx.changes])
    again = ev.review(mf.Manifest(m.path, applied, mf.design_sha(applied)), policy, AS_OF)
    assert not again.findings


def test_an_unfilled_proposal_can_never_go_live(agents, policy):
    """A 'needs input' fix leaves a placeholder that the review refuses, as does unlinked evidence."""
    m = agents["AG-06"]  # administrative scope: only the team knows the narrow ones
    proposal = rm.propose(m, policy, AS_OF)
    assert any(fx.kind == rm.NEEDS_INPUT for fx in proposal.fixes)
    problems = mf.validate(proposal.patched_raw)
    assert any("fix placeholder" in p for p in problems)


def test_the_proposed_text_is_exactly_the_proposed_design_for_every_agent(agents, policy):
    for m in agents.values():
        text = Path(m.path).read_text()
        proposal = rm.propose(m, policy, AS_OF, text)
        if proposal.has_changes:
            assert proposal.patched_text is not None, m.id
            assert yaml.safe_load(proposal.patched_text) == proposal.patched_raw, m.id


def test_the_text_editor_gives_up_rather_than_guess():
    text = "a: 1\nb: {x: 1}\n"
    assert patch_text(text, {"a": 1, "b": {"x": 1}}, [Change(("b", "y"), True)]) == "a: 1\nb: {x: 1, y: true}\n"
    assert patch_text("a: 1\n", {"a": 1}, [Change(("tools", 3, "x"), True)]) is None


def test_one_click_suggestions_sit_on_the_changed_lines(agents, policy):
    m = agents["AG-04"]
    text = Path(m.path).read_text()
    proposal = rm.propose(m, policy, AS_OF, text)
    comments, leftover = rm.suggestion_comments(proposal, "agents/AG-04-payment-release.yaml", text, None)
    assert comments and not leftover
    first = comments[0]
    assert "```suggestion" in first["body"] and "requires_human_approval: true" in first["body"]
    assert "Nothing changes unless someone on your team applies it" in first["body"]
    assert first["body"].startswith("<!-- agentreview-fix -->")
    # Lines the pull request did not change cannot carry a suggestion: they go to the summary instead.
    comments, leftover = rm.suggestion_comments(proposal, "agents/AG-04-payment-release.yaml", text, set())
    assert not comments and leftover
    assert len(hunks(text, proposal.patched_text)) == len(leftover)


def test_a_newly_claimed_control_needs_its_proof(agents, policy):
    m = agents["AG-03"]  # high risk
    base = copy.deepcopy(m.raw)
    raw = copy.deepcopy(m.raw)
    raw["controls"]["input_isolation"] = True
    assert rm.new_claims_without_evidence(base, raw, "high", policy) == ["controls.input_isolation"]
    raw["evidence"] = {"controls.input_isolation": "CHG-2041"}
    assert mf.validate(raw) == []
    assert rm.new_claims_without_evidence(base, raw, "high", policy) == []
    assert rm.new_claims_without_evidence(base, raw, "low", policy) == []
    assert mf.design_sha(raw) == mf.design_sha({k: v for k, v in raw.items() if k != "evidence"})


@pytest.mark.parametrize("link,ok", [("https://grc.example/evidence/1", True), ("CHG-1234", True),
                                     ("trust me", False), ("http://insecure.example", False)])
def test_evidence_must_be_a_link_or_a_ticket(agents, link, ok):
    raw = copy.deepcopy(agents["AG-01"].raw)
    claimed = next(iter(mf.claims(raw)))
    raw["evidence"] = {claimed: link}
    assert (mf.validate(raw) == []) is ok


def test_evidence_for_a_control_the_design_does_not_claim_is_refused(agents):
    raw = copy.deepcopy(agents["AG-01"].raw)
    raw["evidence"] = {"code_execution.sandboxed": "CHG-1"}
    assert any("does not claim" in p for p in mf.validate(raw))


def test_switching_proposals_off_stops_them(tmp_path, monkeypatch):
    from agentreview.cli import main
    policy = (ROOT / "policy.yaml").read_text().replace("  enabled: true", "  enabled: false")
    (tmp_path / "policy.yaml").write_text(policy)
    (tmp_path / "owners.yaml").write_text((ROOT / "owners.yaml").read_text())
    assert main(["remediate", "--policy", str(tmp_path / "policy.yaml"), "--as-of", "2027-02-08",
                 "--out", str(tmp_path / "out")]) == 0
    assert not (tmp_path / "out").exists() or not any((tmp_path / "out").iterdir())


def test_the_weekly_run_drafts_fixes_only_where_needed(tmp_path):
    from agentreview.cli import main
    assert main(["remediate", "--as-of", "2026-12-08", "--out", str(tmp_path / "now")]) == 0
    assert not any((tmp_path / "now").iterdir())  # all signed today, nothing due yet
    assert main(["remediate", "--as-of", "2027-02-08", "--out", str(tmp_path / "later"),
                 "--repo", "owner/repo"]) == 0
    meta = yaml.safe_load((tmp_path / "later" / "AG-11" / "meta.json").read_text())
    assert meta["path"] == "agents/AG-11-soc-alert-triage.yaml" and meta["branch"] == "fix/AG-11"
    issue = (tmp_path / "later" / "AG-11" / "issue.md").read_text()
    assert "compare/main...fix/AG-11" in issue and "Nothing changes until someone on your team applies it" in issue
    assert "template=exception-request.yml" in issue


def test_a_change_that_could_break_out_of_the_code_block_is_never_shown_inline(agents, policy):
    m = agents["AG-04"]
    text = Path(m.path).read_text().replace("release_payment", "release`payment")
    raw = yaml.safe_load(text)
    tricky = mf.Manifest(path=m.path, raw=raw, sha=mf.design_sha(raw))
    proposal = rm.propose(tricky, policy, AS_OF, text)
    comments, leftover = rm.suggestion_comments(proposal, "agents/x.yaml", text, None)
    assert all("release`payment" not in c["body"] for c in comments)
    assert any("cannot be shown here safely" in item for item in leftover)

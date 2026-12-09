"""The go-live gate: the tool recommends; the accountable people decide."""

import dataclasses
import datetime as dt

from agentreview import evaluate as ev
from agentreview.decision import APPROVE, CONDITIONS, Approval, RecordedDecision, gate
from conftest import AS_OF, ROOT


def _review(agents, policy, agent_id):
    return ev.review(agents[agent_id], policy, AS_OF)


def _signed(r, **change):
    d = RecordedDecision(agent=r.manifest.id, manifest_sha=r.manifest.sha, decision=r.recommendation,
                         approvals=tuple(Approval(role, AS_OF) for role in r.required_approvers),
                         conditions_accepted=tuple(f.id for f in r.conditions), conditions_accepted_on=AS_OF)
    return dataclasses.replace(d, **change)


def test_no_agent_goes_live_on_a_recommendation_alone(agents, policy):
    r = _review(agents, policy, "AG-01")
    assert r.recommendation == APPROVE
    ok, why = gate(r, None)
    assert not ok and "Chief Compliance Officer" in why
    assert gate(r, _signed(r))[0]


def test_reject_cannot_be_signed_off(agents, policy):
    r = _review(agents, policy, "AG-04")
    ok, why = gate(r, _signed(r, decision=CONDITIONS))
    assert not ok and "cannot be signed off" in why


def test_high_risk_agents_need_the_ciso_as_well(agents, policy):
    r = _review(agents, policy, "AG-03")
    assert r.tier == "high" and r.required_approvers == ("Director, Accounts Payable", "CISO")
    owner_only = _signed(r, approvals=(Approval("Director, Accounts Payable", AS_OF),))
    ok, why = gate(r, owner_only)
    assert not ok and "missing signature(s): CISO" in why
    assert gate(r, _signed(r))[0]


def test_a_decision_on_an_older_design_does_not_carry_over(agents, policy):
    r = _review(agents, policy, "AG-03")
    ok, why = gate(r, _signed(r, manifest_sha="0123456789ab"))
    assert not ok and "design changed after sign-off" in why


def test_only_the_accountable_owner_can_sign(agents, policy):
    r = _review(agents, policy, "AG-20")
    ok, why = gate(r, _signed(r, approvals=(Approval("GRC Engineering", AS_OF),)))
    assert not ok and "Director, Internal Audit" in why


def test_every_condition_must_be_accepted(agents, policy):
    r = _review(agents, policy, "AG-20")
    ok, why = gate(r, _signed(r, conditions_accepted=("LOG-02",)))
    assert not ok and "OWN-03" in why


def test_signatures_cannot_be_dated_in_the_future(agents, policy):
    r = _review(agents, policy, "AG-20")
    later = tuple(Approval(a.role, AS_OF + dt.timedelta(days=3)) for a in _signed(r).approvals)
    ok, why = gate(r, _signed(r, approvals=later), AS_OF)
    assert not ok and "future" in why


def test_closing_a_condition_does_not_invalidate_the_approval(agents, policy, variant):
    """Found by the 12-month simulation: fixing a problem must never cost the agent its approval."""
    r = _review(agents, policy, "AG-20")
    signed = _signed(r)
    fixed = variant("AG-20", lambda raw: raw["logging"].update(retention_days=400))
    signed_fixed = dataclasses.replace(signed, manifest_sha=fixed.sha)
    assert gate(ev.review(fixed, policy, AS_OF), signed_fixed)[0]


def test_conditions_and_next_review_follow_the_risk_tier(agents, policy):
    high, medium = _review(agents, policy, "AG-03"), _review(agents, policy, "AG-20")
    assert (high.conditions_due - AS_OF).days == policy.condition_due_days["high"]
    assert (medium.next_review - AS_OF).days == policy.review_every_days["medium"]


def test_decisions_on_file_still_cover_their_agents(agents, policy):
    """A signed decision is tied to one version of the design; this fails if the design moved on."""
    from agentreview.decision import load_decision
    files = sorted((ROOT / "decisions").glob("AG-*.yaml"))
    from conftest import BASELINE
    assert len([f for f in files if f.stem in BASELINE]) == 12  # the published inventory's signed agents
    for path in files:
        recorded = load_decision(path)
        ok, why = gate(_review(agents, policy, recorded.agent), recorded)
        assert ok, (path.name, why)

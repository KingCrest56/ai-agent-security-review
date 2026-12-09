"""The go-live gate: the tool recommends, the accountable owner decides."""

import dataclasses
import datetime as dt

from agentreview import evaluate as ev
from agentreview.decision import CONDITIONS, RecordedDecision, gate
from conftest import AS_OF


def _review(agents, policy, agent_id):
    return ev.review(agents[agent_id], policy, AS_OF)


def _signed(r, **change):
    d = RecordedDecision(agent=r.manifest.id, manifest_sha=r.manifest.sha, decision=CONDITIONS,
                         decided_by=r.decision_owner, decided_on=dt.date(2026, 12, 9),
                         conditions_accepted=tuple(f.id for f in r.conditions))
    return dataclasses.replace(d, **change)


def test_approve_goes_live_without_a_signature(agents, policy):
    assert gate(_review(agents, policy, "AG-01"), None)[0]


def test_reject_cannot_be_signed_off(agents, policy):
    r = _review(agents, policy, "AG-04")
    ok, why = gate(r, _signed(r, decision=CONDITIONS))
    assert not ok and "cannot be signed off" in why


def test_conditions_need_the_owners_decision(agents, policy):
    r = _review(agents, policy, "AG-03")
    ok, why = gate(r, None)
    assert not ok and "Director, Accounts Payable" in why
    assert gate(r, _signed(r))[0]


def test_a_decision_on_an_older_design_does_not_carry_over(agents, policy):
    r = _review(agents, policy, "AG-03")
    ok, why = gate(r, _signed(r, manifest_sha="0123456789ab"))
    assert not ok and "design changed after sign-off" in why


def test_only_the_accountable_owner_can_accept_the_risk(agents, policy):
    r = _review(agents, policy, "AG-03")
    ok, why = gate(r, _signed(r, decided_by="Finance Systems Engineering"))
    assert not ok and "accountable owner" in why


def test_every_condition_must_be_accepted(agents, policy):
    r = _review(agents, policy, "AG-20")
    ok, why = gate(r, _signed(r, conditions_accepted=("LOG-02",)))
    assert not ok and "OWN-03" in why


def test_conditions_and_next_review_follow_the_risk_tier(agents, policy):
    high, medium = _review(agents, policy, "AG-03"), _review(agents, policy, "AG-20")
    assert (high.conditions_due - AS_OF).days == policy.condition_due_days["high"]
    assert (medium.next_review - AS_OF).days == policy.review_every_days["medium"]


def test_decisions_on_file_still_cover_their_agents(agents, policy):
    """A signed decision is tied to one version of the design; this fails if the design moved on."""
    from pathlib import Path

    from agentreview.decision import load_decision
    from conftest import ROOT
    files = sorted(Path(ROOT / "decisions").glob("AG-*.yaml"))
    assert files
    for path in files:
        recorded = load_decision(path)
        ok, why = gate(_review(agents, policy, recorded.agent), recorded)
        assert ok, (path.name, why)

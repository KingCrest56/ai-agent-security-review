"""After go-live: approvals that lapse, conditions that slip, and what the identity provider shows."""

import dataclasses
import datetime as dt

from agentreview import status as st
from agentreview.decision import Approval
from conftest import AS_OF, BASELINE, ROOT


def _baseline():
    decisions = {k: v for k, v in st.load_decisions(ROOT / "decisions").items() if k in BASELINE}
    return decisions, st.read_export(ROOT / "inventory" / "identity_export.csv")


def test_baseline_is_clean(agents, policy):
    decisions, export = _baseline()
    rep = st.build([m for k, m in agents.items() if k in BASELINE], decisions, export, policy, AS_OF)
    assert rep.clean and len(rep.live) == 12


def test_overdue_access_review_and_condition_are_flagged(agents, policy):
    decisions, _ = _baseline()
    a = st.agent_status(agents["AG-20"], decisions["AG-20"], policy, dt.date(2027, 3, 8))
    kinds = {i.kind for i in a.issues}
    assert a.state == "Out of compliance"
    assert {"new_finding:IAM-04", "condition_overdue:OWN-03", "condition_overdue:LOG-02"} <= kinds


def test_re_signing_does_not_restart_the_condition_clock(agents, policy):
    decisions, _ = _baseline()
    d = decisions["AG-20"]
    resigned = dataclasses.replace(d, approvals=(Approval("Director, Internal Audit", dt.date(2027, 2, 1)),))
    a = st.agent_status(agents["AG-20"], resigned, policy, dt.date(2027, 2, 10))
    assert "condition_overdue:OWN-03" in {i.kind for i in a.issues}


def test_warnings_come_before_deadlines(agents, policy):
    decisions, _ = _baseline()
    a = st.agent_status(agents["AG-01"], decisions["AG-01"], policy, dt.date(2027, 6, 8))
    assert "identity_expiring" in {i.kind for i in a.issues}


def test_reconcile_finds_shadow_agents_unapproved_agents_and_drift(agents, policy):
    decisions, export = _baseline()
    export = [dict(r) for r in export] + [
        {"identity": "svc-unknown", "agent_id": "", "source": "Entra ID", "scopes": {"mail.send"}},
        {"identity": "svc-payment-release", "agent_id": "AG-04", "source": "Entra ID", "scopes": {"payments.release"}},
    ]
    for r in export:
        if r["agent_id"] == "AG-15":
            r["scopes"] = r["scopes"] | {"crm.contacts.export"}
    export = [r for r in export if r["agent_id"] != "AG-18"]
    kinds = {i.kind for i in st.reconcile(agents, decisions, export)}
    assert kinds == {"shadow_agent:svc-unknown", "unapproved_running:AG-04", "scope_drift:AG-15", "no_identity:AG-18"}

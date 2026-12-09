"""After go-live: signed exceptions, the control's self-test, and the monthly report for executives."""

import datetime as dt

from agentreview import exceptions as exc
from agentreview import execreport
from agentreview import status as st
from agentreview.decision import Approval
from conftest import BASELINE, ROOT

LATER = dt.date(2027, 2, 8)  # AG-11's conditions (IAM-02, OWN-02) fell due on 2027-02-06


def _status(agents, policy, exceptions=(), self_test=False, on=LATER):
    decisions = {k: v for k, v in st.load_decisions(ROOT / "decisions").items() if k in BASELINE}
    return st.build([m for k, m in agents.items() if k in BASELINE], decisions, None, policy, on,
                    list(exceptions), self_test=self_test)


def _issue_kinds(rep, agent):
    return {i.kind: i.severity for a in rep.agents if a.id == agent for i in a.issues}


def _exception(**over):
    base = dict(agent="AG-11", check="IAM-02", reason="vendor release in March",
                compensating_control="secret rotated every 30 days", expires=dt.date(2027, 3, 31),
                approvals=(Approval("CISO", dt.date(2027, 1, 5)),))
    return exc.RiskException(**(base | over))


def test_a_signed_exception_turns_an_overdue_condition_into_a_warning(agents, policy):
    without = _issue_kinds(_status(agents, policy), "AG-11")
    assert without["condition_overdue:IAM-02"] == st.HIGH
    granted = _status(agents, policy, [_exception()])
    kinds = _issue_kinds(granted, "AG-11")
    assert "condition_overdue:IAM-02" not in kinds and kinds["exception:IAM-02"] == st.WARNING
    assert kinds["condition_overdue:OWN-02"] == st.HIGH  # only the excepted condition
    assert granted.exceptions and "Signed exceptions in force" in st.markdown(granted)


def test_an_exception_lapses_on_its_own(agents, policy):
    rep = _status(agents, policy, [_exception(expires=dt.date(2027, 2, 1))])
    issue = next(i for a in rep.agents if a.id == "AG-11" for i in a.issues if i.kind == "condition_overdue:IAM-02")
    assert "exception ended 2027-02-01" in issue.text


def test_an_exception_needs_a_risk_approver_a_real_date_and_a_limit(policy):
    today = dt.date(2027, 2, 8)
    assert exc.problems(_exception(), policy, today) == []
    assert any("risk approver" in p for p in exc.problems(
        _exception(approvals=(Approval("Treasurer", dt.date(2027, 1, 5)),)), policy, today))
    assert any("future" in p for p in exc.problems(
        _exception(approvals=(Approval("CISO", dt.date(2027, 3, 1)),)), policy, today))
    assert any("at most" in p for p in exc.problems(_exception(expires=dt.date(2027, 12, 31)), policy, today))


def test_an_exception_cannot_rescue_a_rejected_agent(agents, policy, variant):
    broken = variant("AG-11", lambda r: r["identity"]["scopes"].append("erp:*"))
    agents = dict(agents) | {"AG-11": broken}
    rep = _status(agents, policy, [_exception(check="IAM-01")])
    assert _issue_kinds(rep, "AG-11")["now_rejected"] == st.CRITICAL


def test_the_weekly_run_tests_the_control_itself(agents, policy):
    rep = _status(agents, policy, self_test=True, on=dt.date(2026, 12, 8))
    assert rep.self_test == (144, 144)
    snap = st.snapshot(rep)
    assert snap["self_test"] == [144, 144] and snap["live"] == 12 and snap["good"] == 12
    assert "Control self-test:** 144 of 144" in st.markdown(rep)


def test_the_weekly_status_tells_each_owner_what_to_do(agents, policy):
    text = st.markdown(_status(agents, policy))
    assert "What each owner needs to do" in text and "**Detection Engineering**" in text


def test_the_monthly_report_is_built_from_the_weekly_numbers(agents, policy):
    history = [st.snapshot(_status(agents, policy, self_test=True, on=dt.date(2026, 12, 8))),
               st.snapshot(_status(agents, policy, self_test=True, on=LATER))]
    text = execreport.monthly("2027-02", history)
    assert text.startswith("# AI agent risk report: February 2027")
    assert "Overall: 🔴 Action needed" in text and "| Fixes past their due date |" in text
    assert "| Control self-test | 144 of 144 |" in text
    calm = execreport.monthly("2026-12", history[:1])
    assert "Overall: 🟠 Watch" in calm and "🔴" not in calm  # missing proof is a programme gap, never red


def test_a_month_with_no_status_run_says_monitoring_has_stopped():
    assert "monitoring has stopped" in execreport.monthly("2027-05", [{"as_of": "2027-04-30", "live": 1, "good": 1}])


def test_the_published_reports_reproduce_exactly(tmp_path):
    from agentreview.cli import main
    main(["simulate", "--out", str(tmp_path / "sim.md"), "--reports", str(tmp_path / "reports")])
    published = list((ROOT / "docs" / "reports").glob("*.md"))
    assert len(published) == 14  # 12 monthly reports, a weekly sample and the index
    for f in published:
        assert (tmp_path / "reports" / f.name).read_text() == f.read_text(), f.name

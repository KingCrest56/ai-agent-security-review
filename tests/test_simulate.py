"""Twelve fictional months: approvals decay unless someone acts, and the report notices."""

import yaml

from agentreview import manifest as mf
from agentreview import simulate as sim
from agentreview import status as st
from conftest import ROOT


def _run(policy, act):
    timeline = yaml.safe_load((ROOT / "simulation" / "timeline.yaml").read_text())
    return sim.scenario(timeline, mf.load_dir(ROOT / "agents"), st.load_decisions(ROOT / "decisions"),
                        st.read_export(ROOT / "inventory" / "identity_export.csv"), policy, act)


def test_left_alone_every_approval_lapses_within_three_months(policy):
    months, _ = _run(policy, act=False)
    assert months[0].good == 12
    assert months[3].good == 0 and all(m.good == 0 for m in months[3:])
    assert len(months[-1].inventory) == 3  # shadow agent, rejected agent running, scope drift


def test_acting_on_the_report_finds_and_fixes_each_event(policy):
    months, world = _run(policy, act=True)
    seen = set().union(*(m.keys for m in months))
    assert {"shadow_agent:svc-sales-email-assistant", "unapproved_running:AG-04", "scope_drift:AG-15",
            "AG-09:now_rejected", "AG-11:design_changed"} <= seen
    assert months[-1].good == 12 and not months[-1].inventory


def test_the_published_simulation_report_is_current(policy):
    text = sim.run(ROOT / "simulation" / "timeline.yaml", mf.load_dir(ROOT / "agents"), ROOT / "decisions",
                   ROOT / "inventory" / "identity_export.csv", policy)
    assert text == (ROOT / "docs" / "simulation.md").read_text(encoding="utf-8")

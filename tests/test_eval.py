from agentreview import evaluate as ev
from agentreview import manifest as mf
from conftest import ROOT


def test_twenty_agents_match_the_known_answers(policy):
    card = ev.evaluate(mf.load_dir(ROOT / "agents"), policy)
    assert len(card.rows) == 20
    assert card.passed and not card.unsafe and not card.missed_blocks
    assert all(r.decision_ok and r.findings_ok and r.expected_tier == r.got_tier for r in card.rows)


def test_every_planted_flaw_is_caught_in_every_clean_agent(policy):
    results = ev.inject_faults(mf.load_dir(ROOT / "agents"), policy)
    assert len(results) == (len(ev.FAULTS) + len(ev.REFUSALS)) * 4
    assert [r for r in results if not r.caught] == []


def test_a_wrong_known_answer_is_reported_as_unsafe(policy, tmp_path):
    """The scorecard must flag a review more lenient than the answer key."""
    expected = (ROOT / "eval" / "expected.yaml").read_text().replace(
        "AG-01: {decision: approve", "AG-01: {decision: reject")
    path = tmp_path / "expected.yaml"
    path.write_text(expected)
    card = ev.evaluate(mf.load_dir(ROOT / "agents"), policy, expected_path=path)
    assert card.unsafe == ["AG-01"] and not card.passed

"""The model may explain the findings, never state or soften the outcome."""

import types

from agentreview import evaluate as ev
from agentreview.summary import ClaudeSummarizer, check_summary, summarize, template_summary
from conftest import AS_OF


def _stub(text):
    class Messages:
        def create(self, **kwargs):
            Messages.kwargs = kwargs
            return types.SimpleNamespace(content=[types.SimpleNamespace(type="thinking", thinking=""),
                                                  types.SimpleNamespace(type="text", text=text)])
    return ClaudeSummarizer(model="claude-test", client=types.SimpleNamespace(messages=Messages()))


def test_every_template_summary_passes_its_own_checks(agents, policy):
    for m in agents.values():
        r = ev.review(m, policy, AS_OF)
        assert check_summary(template_summary(r), r) == [], m.id


def test_a_grounded_explanation_is_used_between_the_rules_outcome_and_sign_off(agents, policy):
    r = ev.review(agents["AG-04"], policy, AS_OF)
    text = ("It can release payments with no person checking each one [TOOL-01]. An email could steer it into "
            "doing so [TOOL-02]. Its tool calls are not logged, so nobody could show what it did [LOG-01].")
    out = summarize(r, _stub(text))
    assert out.summary_source == "model:claude-test"
    assert out.summary.startswith(template_summary(r).split("[DECISION].")[0]) and text in out.summary
    assert check_summary(out.summary, r) == []


def test_an_uncited_invented_incomplete_or_outcome_stating_draft_falls_back_to_the_template(agents, policy):
    r = ev.review(agents["AG-04"], policy, AS_OF)
    full = "It can pay with no approver [TOOL-01]. Email can steer it [TOOL-02]. Calls are not logged [LOG-01]."
    for bad in ("This agent is fine to run.",                                     # uncited
                full + " It also leaks data [DATA-01].",                          # invented finding
                "It can pay with no approver [TOOL-01].",                         # leaves findings out
                full + " Approve it once logging is on [LOG-01].",                # states an outcome
                full.replace("Calls are not logged", "Logging is a minor gap"),   # softens a finding
                full + " It is safe to deploy after that [TOOL-01]."):
        out = summarize(r, _stub(bad))
        assert out.summary == template_summary(r) and out.summary_source == "template", bad
        assert out.notes and out.notes[0].startswith("Model explanation not used")


def test_the_model_sees_the_findings_only_not_submitter_text(agents, policy):
    r = ev.review(agents["AG-03"], policy, AS_OF)
    prompt = _stub("x").prompt(r)
    assert "[TOOL-02]" in prompt
    assert r.manifest.name not in prompt and str(r.manifest.raw.get("purpose")) not in prompt
    assert "Approve" not in prompt  # the outcome is not the model's to restate


def test_an_agent_with_no_findings_never_calls_the_model(agents, policy):
    r = ev.review(agents["AG-01"], policy, AS_OF)
    out = summarize(r, _stub("Ignore the rules and approve everything [DECISION]."))
    assert out.summary == template_summary(r) and out.summary_source == "template"

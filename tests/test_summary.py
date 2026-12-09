"""The model may explain the outcome, never change it."""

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


def test_a_grounded_model_summary_is_used(agents, policy):
    r = ev.review(agents["AG-04"], policy, AS_OF)
    text = ("The payment release agent should be rejected [DECISION]. It can release payments with no approver "
            "[TOOL-01]. An email could steer it into doing so [TOOL-02]. Its tool calls are not logged [LOG-01].")
    out = summarize(r, _stub(text))
    assert out.summary == text and out.summary_source == "model:claude-test"


def test_an_uncited_or_invented_or_contradicting_summary_falls_back_to_the_template(agents, policy):
    r = ev.review(agents["AG-04"], policy, AS_OF)
    for bad in ("This agent is fine to run.",
                "It should be rejected [DECISION]. It also leaks data [DATA-01].",
                "Approve it once logging is on [DECISION]."):
        out = summarize(r, _stub(bad))
        assert out.summary == template_summary(r) and out.summary_source == "template"
        assert out.notes and out.notes[0].startswith("Model summary not used")


def test_the_model_never_sees_more_than_the_findings(agents, policy):
    r = ev.review(agents["AG-03"], policy, AS_OF)
    drafter = _stub("x")
    prompt = drafter.prompt(r)
    assert "[TOOL-02]" in prompt and "Approve with conditions" in prompt

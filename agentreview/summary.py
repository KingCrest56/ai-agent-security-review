"""The decision owner's summary: the outcome from the rules, the explanation optionally from a model.

The outcome sentence and the sign-off sentence always come from the template, so no model wording can
change or soften the recommendation. A model may only explain the findings, and its explanation is used
only if:
- every sentence cites at least one finding ID, and every cited ID is a real finding in this review,
- every finding in the review is cited at least once, so none is left out,
- it uses no outcome or reassurance words (approve, reject, recommend, go live, deploy, safe, minor ...).
The model is given the findings only: not the agent's name or purpose, which a submitter writes and could
use to plant instructions. Otherwise the template explanation is used and the reason is recorded.
"""

from __future__ import annotations

import os
import re

from .decision import LABEL, REJECT, Review

CITE = re.compile(r"\[([A-Z0-9]+-\d{2}|DECISION)\]")
SENTENCE_SPLIT = re.compile(r"(?<=[.!?])\s+")
TRAILING = re.compile(r"([.!?])((?:\s*\[[A-Z0-9-]+\])+)")
# Words that state or soften an outcome. The outcome is the template's job, never the model's.
OUTCOME = re.compile(r"\b(approve[ds]?|reject\w*|recommend\w*|go(es)?[- ]live|deploy\w*|launch\w*|"
                     r"sign[- ]?off|accept(s|ed|able)?|safe(ly)?|harmless|minor|negligible|low[- ]risk|"
                     r"ignor\w*|no action|not a concern|nothing to worry|fine)\b", re.I)


def _outcome_sentence(r: Review) -> str:
    return (f"{r.manifest.name} is a {r.tier}-risk agent: {', '.join(r.tier_reasons)}, and the recommendation is "
            f"to {LABEL[r.recommendation].lower()} [DECISION].")


def _explanation(r: Review) -> str:
    lines = []
    if r.blocking:
        lines.append("Must be fixed first: "
                     + "; ".join(f"{f.check.title.lower()} [{f.id}]" for f in r.blocking) + ".")
    if r.conditions:
        lines.append("Conditions the owner takes on, each with a due date: "
                     + "; ".join(f"{f.check.title.lower()} [{f.id}]" for f in r.conditions) + ".")
    return " ".join(lines)


def _sign_off(r: Review) -> str:
    if r.recommendation == REJECT:
        return ""
    return (f"{' and '.join(r.required_approvers)} must sign the decision, and the agent comes back for review by "
            f"{r.next_review} [DECISION].")


def compose(r: Review, explanation: str) -> str:
    return " ".join(x for x in (_outcome_sentence(r), explanation, _sign_off(r)) if x)


def template_summary(r: Review) -> str:
    return compose(r, _explanation(r))


def check_explanation(text: str, r: Review) -> list[str]:
    """Reasons a drafted explanation cannot be used. Empty means it passes."""
    problems = []
    known = {f.id for f in r.findings}
    moved = TRAILING.sub(lambda m: m.group(2) + m.group(1), text.strip())
    sentences = [x for x in SENTENCE_SPLIT.split(moved) if x]
    if not sentences:
        return ["the explanation is empty"]
    cited = set()
    for x in sentences:
        ids = CITE.findall(x)
        if not ids:
            problems.append(f"uncited sentence: \"{x[:80]}\"")
        for i in ids:
            if i not in known:
                problems.append(f"cites {i}, which is not a finding in this review")
            cited.add(i)
    left_out = sorted(known - cited)
    if left_out:
        problems.append(f"leaves out finding(s) {', '.join(left_out)}")
    word = OUTCOME.search(text)
    if word:
        problems.append(f"uses the outcome word '{word.group(0)}': the outcome comes from the rules, not the model")
    return problems


def check_summary(text: str, r: Review) -> list[str]:
    """Checks a whole summary: it must open with the rules' outcome sentence and end with its sign-off."""
    head, tail = _outcome_sentence(r), _sign_off(r)
    if not text.startswith(head) or (tail and not text.endswith(tail)):
        return ["the outcome or sign-off sentence is not the one the rules produced"]
    middle = text[len(head):len(text) - len(tail)].strip()
    return check_explanation(middle, r) if r.findings else ([] if not middle else ["explains findings that do not exist"])


class ClaudeSummarizer:
    """Drafts the owner's summary with Claude. Needs `pip install -e '.[llm]'` and ANTHROPIC_API_KEY."""

    SYSTEM = ("You explain the findings of an AI agent security review to the business owner who must act on "
              "them. Use only the findings given. Do not add findings or change their severity. Do not state, "
              "suggest or soften any outcome: the outcome is written separately. Never use the words approve, "
              "reject, recommend, go live, deploy, safe, minor or accept. Write one or two plain sentences per "
              "finding, cover every finding, and end every sentence with the finding IDs it relies on in square "
              "brackets, e.g. [TOOL-01].")

    def __init__(self, model: str | None = None, client=None, max_tokens: int = 4096):
        self.model = model or os.getenv("AGENTREVIEW_MODEL", "claude-sonnet-5-5")
        self.max_tokens = max_tokens
        self._client = client

    @property
    def client(self):
        if self._client is None:
            import anthropic
            self._client = anthropic.Anthropic()
        return self._client

    def prompt(self, r: Review) -> str:
        # Findings only: the agent's name and purpose are submitter text and stay out of the prompt.
        lines = [f"Risk tier: {r.tier}.", "Findings:"]
        lines += [f"- [{f.id}] {f.severity}: {f.check.title}. {f.detail}" for f in r.findings]
        return "\n".join(lines)

    def __call__(self, r: Review) -> str:
        response = self.client.messages.create(
            model=self.model, max_tokens=self.max_tokens, system=self.SYSTEM,
            messages=[{"role": "user", "content": self.prompt(r)}])
        return "".join(getattr(b, "text", "") for b in response.content
                       if getattr(b, "type", "text") == "text").strip()


def summarize(r: Review, drafter=None) -> Review:
    """Attach a summary: the rules' outcome, explained by the model if its draft passes, else by the template."""
    from dataclasses import replace
    if drafter is None or not r.findings:
        return replace(r, summary=template_summary(r), summary_source="template")
    draft = drafter(r)
    problems = check_explanation(draft, r)
    if problems:
        return replace(r, summary=template_summary(r), summary_source="template",
                       notes=r.notes + ("Model explanation not used: " + "; ".join(problems),))
    return replace(r, summary=compose(r, draft), summary_source=f"model:{getattr(drafter, 'model', 'unknown')}")

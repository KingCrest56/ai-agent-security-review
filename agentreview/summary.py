"""The decision owner's summary: drafted by a model or a template, then checked against the findings.

The rules decide the outcome. The model only explains it, and its draft is used only if:
- every sentence cites a finding ID or [DECISION],
- every cited ID is a real finding in this review,
- it does not state a different outcome from the recommendation.
Otherwise the template summary is used and the reason is recorded.
"""

from __future__ import annotations

import os
import re

from .decision import APPROVE, CONDITIONS, LABEL, REJECT, Review

CITE = re.compile(r"\[([A-Z0-9]+-\d{2}|DECISION)\]")
SENTENCE_SPLIT = re.compile(r"(?<=[.!?])\s+")
TRAILING = re.compile(r"([.!?])((?:\s*\[[A-Z0-9-]+\])+)")
OUTCOME_WORDS = {
    REJECT: re.compile(r"\breject", re.I),
    CONDITIONS: re.compile(r"\bwith conditions\b|\bconditional", re.I),
    APPROVE: re.compile(r"\bapprove(?:d)?\b(?! with conditions)", re.I),
}


def template_summary(r: Review) -> str:
    name, rec = r.manifest.name, LABEL[r.recommendation].lower()
    lines = [f"{name} is a {r.tier}-risk agent: {', '.join(r.tier_reasons)}, and the recommendation is to "
             f"{rec} [DECISION]."]
    if r.blocking:
        lines.append("It cannot go live until these are fixed: "
                     + "; ".join(f"{f.check.title.lower()} [{f.id}]" for f in r.blocking) + ".")
    if r.conditions:
        lines.append(f"{'It also needs' if r.blocking else 'It may go live once the owner accepts'}: "
                     + "; ".join(f"{f.check.title.lower()} [{f.id}]" for f in r.conditions) + ".")
    if r.recommendation != REJECT:
        lines.append(f"{r.decision_owner} signs the decision, and the agent comes back for review by "
                     f"{r.next_review} [DECISION].")
    return " ".join(lines)


def check_summary(text: str, r: Review) -> list[str]:
    """Reasons the drafted summary cannot be used. Empty means it passes."""
    problems = []
    known = {f.id for f in r.findings} | {"DECISION"}
    moved = TRAILING.sub(lambda m: m.group(2) + m.group(1), text.strip())
    sentences = [s for s in SENTENCE_SPLIT.split(moved) if s]
    if not sentences:
        return ["the summary is empty"]
    for s in sentences:
        ids = CITE.findall(s)
        if not ids:
            problems.append(f"uncited sentence: \"{s[:80]}\"")
        for i in ids:
            if i not in known:
                problems.append(f"cites {i}, which is not a finding in this review")
    for outcome, pattern in OUTCOME_WORDS.items():
        if outcome != r.recommendation and pattern.search(text):
            if outcome == APPROVE and r.recommendation == CONDITIONS:
                continue  # "approve with conditions" contains "approve"
            problems.append(f"states '{LABEL[outcome]}', but the recommendation is '{LABEL[r.recommendation]}'")
    return problems


class ClaudeSummarizer:
    """Drafts the owner's summary with Claude. Needs `pip install -e '.[llm]'` and ANTHROPIC_API_KEY."""

    SYSTEM = ("You write the summary a business owner reads before signing off an AI agent security review. "
              "Use only the findings given. Do not add findings, change their severity or change the "
              "recommendation. Write 3 to 5 plain sentences, and end every sentence with the finding IDs it "
              "relies on in square brackets, e.g. [TOOL-01], or [DECISION] for the recommendation itself.")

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
        lines = [f"Agent: {r.manifest.name} ({r.manifest.id}). Purpose: {r.manifest.raw.get('purpose')}",
                 f"Risk tier: {r.tier} ({', '.join(r.tier_reasons)}).",
                 f"Recommendation [DECISION]: {LABEL[r.recommendation]}. Decision owner: {r.decision_owner}.",
                 "Findings:"]
        lines += [f"- [{f.id}] {f.severity}: {f.check.title}. {f.detail}" for f in r.findings] or ["- none"]
        return "\n".join(lines)

    def __call__(self, r: Review) -> str:
        response = self.client.messages.create(
            model=self.model, max_tokens=self.max_tokens, system=self.SYSTEM,
            messages=[{"role": "user", "content": self.prompt(r)}])
        return "".join(getattr(b, "text", "") for b in response.content
                       if getattr(b, "type", "text") == "text").strip()


def summarize(r: Review, drafter=None) -> Review:
    """Attach a summary: the model's if it passes the checks, otherwise the template's."""
    from dataclasses import replace
    if drafter is None:
        return replace(r, summary=template_summary(r), summary_source="template")
    draft = drafter(r)
    problems = check_summary(draft, r)
    if problems:
        return replace(r, summary=template_summary(r), summary_source="template",
                       notes=r.notes + ("Model summary not used: " + "; ".join(problems),))
    return replace(r, summary=draft, summary_source=f"model:{getattr(drafter, 'model', 'unknown')}")

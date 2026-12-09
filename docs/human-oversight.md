# Human in the loop, guardrails and monitoring

The rule throughout: **rules find the problem and draft the fix; people decide and apply it.** Nothing in
this repository approves an agent, applies a fix, grants an exception or switches an agent off on its own.
Fictional organization, synthetic data.

## 1. Where people are in the loop

| Decision | Who makes it | What the tool does | What the tool never does |
|---|---|---|---|
| May this agent go live? | The business owner; the CISO too for high risk | Runs 22 checks, writes the decision record, names who must sign | Sign, or approve anything with no human decision |
| Apply a fix | The owning team: **Commit suggestion** on the pull request, or merging the fix branch | Drafts the fix by rules, explains why, lists what to do in the real system and what proof to link | Commit, merge or push to `main`; write a review date or any other attestation |
| More time for a condition | A risk approver signs an exception (at most 90 days) | Checks the rules, shows it in every report, brings the failure back when it ends | Grant one; except a blocking finding |
| "This finding is wrong" | The AI governance lead | Takes the dispute through a form and tracks the dispute rate | Drop a finding before the dispute is resolved |
| Stop an agent | The business owner, or the CISO and Chief Risk Officer | Puts "stop now" in front of executives in the monthly report | Switch an agent off |
| Change the review itself | Code owners | Re-reviews every agent and shows which sign-offs the change would break | Review or approve its own change |

The agents being reviewed must keep people in the loop too: a person approves each high-impact action
(TOOL-01, TOOL-03), a person makes decisions about people (HUM-01), there is a tested way to stop the agent
(OWN-02), and customers are told they are dealing with an AI (HUM-02).

## 2. From finding to Apply

```mermaid
flowchart LR
    F[Finding] --> D[Fix drafted by rules]
    D --> G{Guardrails hold?}
    G -- no --> W[Proposal withheld, and said so]
    G -- yes --> K{Kind}
    K -- ready to apply --> S[Suggestion on the pull request, or a fix branch and an issue for the owner]
    K -- needs input --> S
    K -- action --> A[Issue: what the team must do in the real system]
    S --> H[A person reviews it]
    H -- Commit suggestion / merge --> E[Proof linked under evidence:]
    E --> R[Review runs again; the owner signs the new design]
    H -- no --> X[Ask for an exception, or dispute the finding]
```

Three kinds of proposal:

- **Ready to apply**: a complete change to the design, such as `requires_human_approval: true` on a payment tool.
- **Needs input**: a change with a gap only the team can fill, such as the narrow scopes that replace an
  administrator role. The gap is marked `REPLACE-WITH-…`, and the review refuses a design that still holds
  one, so an unfilled proposal can never go live.
- **Action**: no design change can fix it. Someone must review the access, evaluate the model, name an owner or
  verify a supplier. The tool never fills in those dates or confirmations: a review date for a review that did
  not happen is falsified evidence.

Try it: `agentreview fix AG-04` prints the proposal for the payment release agent and, with `--out`, writes
the proposed manifest beside it. The original is never changed.

## 3. Guardrails on the fixer itself

Every proposal is checked before anyone sees it, and the tests run every check on every agent and on all
27 planted flaws in every agent that should pass ([tests/test_remediate.py](../tests/test_remediate.py)):

1. It never writes an attestation: access-review and model-evaluation dates, the owner's confirmation, the
   owner's name, or that a supplier is verified.
2. It never widens access: no scope, tool or destination is added. Scopes are only ever removed.
3. It never loosens a control or raises the agent's autonomy.
4. Every ready-to-apply change must clear its finding when the design is reviewed again, and add none.
5. A control it switches on is a claim about the real system. For medium- and high-risk agents the
   pull-request check holds the change until the proof is linked under `evidence:` (an https link or a change
   ticket such as `CHG-1234`).
6. It changes the design only, and says what the team must still change in the real system.

A proposal that would break any of these is withheld, and the pull-request comment says so. Fixes are drafted
by rules, not by a model, so the same finding always gets the same proposal and an auditor can re-perform it.
The weekly proposals can be switched off with `remediation.enabled: false` in policy.yaml or the repository
variable `REMEDIATION_ENABLED=false`; neither affects the review itself.

## 4. Approvals that are not rubber stamps

A person pressing Apply is only a control if they look first. Automation bias, leaning on an automated
suggestion even when it is wrong, appears in experts as well as novices and is not prevented by training
(Parasuraman and Manzey, 2010). The EU AI Act names it in its human-oversight article. So the design does the
work, not a reminder:

- **Show the change, not a button.** Each suggestion shows the exact lines, the finding it answers and what
  the team must still do in the real system.
- **Make people supply what only they know.** Scopes, destinations and proof are left as gaps to fill, not
  guessed.
- **Proof, not assertion.** A newly claimed control needs a link to its configuration or change ticket, and the
  monthly report tracks how many claims have proof.
- **Someone other than the requester.** Code-owner review on `decisions/`, `exceptions/` and the review code;
  the approval step the review asks for on payments names an approver who is not the requester.
- **One proposal per agent, not a flood.** The weekly run updates one issue per agent instead of opening a new
  one each week.
- **Measure it.** The dispute rate and the time from proposal to apply are the signals that approvals have
  become a reflex (see section 8).

## 5. Continuous monitoring, and monitoring the monitor

| What | When | Where it goes |
|---|---|---|
| Every live agent re-reviewed as of today; inventory compared with the identity provider | Weekly | One status issue, updated in place, with each owner's actions |
| **Self-test:** the 36 known flaws planted again; the review must catch every one | Weekly | Status report; a miss is a critical issue: "hold new approvals" |
| Fix proposals for agents that need them | Weekly | One fix branch and one issue per agent |
| The week's numbers kept | Weekly | `status-history` branch, one line per run |
| **Watchdog:** has the weekly run succeeded in the last 8 days? | Daily | An issue (and a failed run) if not; closed when it recovers |
| Monthly report for executives | First week of the month | An issue, from the kept numbers only |

Every run keeps its reports and proposals as build artifacts for 400 days, so a sample of any week can be
re-examined.

## 6. Intake for the teams affected

Every proposal links to three forms ([.github/ISSUE_TEMPLATE](../.github/ISSUE_TEMPLATE)):

- **Ask for an exception**: more time for a condition, signed by a risk approver, at most 90 days
  ([exceptions/](../exceptions/README.md)). Blocking findings cannot be excepted.
- **Tell us a finding is wrong**: the finding stands until resolved; rules that teams often find wrong get
  fixed. Google's experience with suggested fixes in code review was that a tool people keep using needs a
  low "not useful" rate, which they kept below 10% (Sadowski et al.).
- **Submit a new agent**: tells the governance team a pull request is coming.

## 7. Who gets which report

| Audience | Report | Built from |
|---|---|---|
| Agent owners and engineers | Weekly status: each owner's actions, proposed fixes | The weekly run |
| CISO, Chief Risk Officer, CEO, executive committee | [Monthly report](reports/README.md): the position in a minute, key risk indicators against targets, top risks with owners, decisions needed, whether the control itself works | The kept weekly numbers only |
| Board risk committee (planned) | Quarterly: the same indicators over the quarter, plus Internal Audit's view | Monthly reports and Internal Audit |

This follows the IIA's Three Lines Model: the teams that own agents act on the weekly report (first line),
the AI governance function runs the review and the monthly report (second line), and Internal Audit tests it
independently and reports to the board (third line).

The twelve monthly reports from the fictional year are in [docs/reports](reports/README.md). In the worst
month the report shows 8 of 12 agents in good standing, a shadow agent and four overdue fixes. It asks
executives for one decision: name an owner for the shadow agent within 7 days or disable it.

## 8. How this lines up with standards and research

| Source | What it asks for | Where it is here |
|---|---|---|
| EU AI Act, Article 14(4) (high-risk systems; for stand-alone systems these obligations now apply from 2 December 2027) | Overseers can stay aware of automation bias (b), override or disregard the output (d), and stop the system safely (e) | Section 4; every fix can be declined, disputed or excepted; OWN-02 kill switch |
| ISO/IEC 42001:2023 | Monitoring and evaluation (clause 9.1), nonconformity and corrective action (10.2), reporting of concerns (A.3.3), operation and monitoring (A.6.2.6), event logs (A.6.2.8) | Weekly status and self-test; fix proposals; dispute form; LOG-01/02 |
| ISO/IEC 42005:2025 | AI system impact assessment across the life cycle | Not yet: see open items |
| NIST AI RMF 1.0 | Ongoing monitoring planned (GOVERN 1.5); feedback and appeal (MEASURE 3.3); ways to disengage a system (MANAGE 2.4); post-deployment monitoring with override, appeal and change management (MANAGE 4.1) | Weekly status; dispute and exception forms; kill switch; fix flow through pull requests |
| OWASP Top 10 for Agentic Applications 2026, ASI09 Human-Agent Trust Exploitation | Over-reliance on confident agent output | Section 4 |
| Google, *Approach for Secure AI Agents* (2025) | Well-defined human controllers, carefully limited powers, observable actions and planning | OWN-01, IAM checks, LOG checks; the fixer itself only drafts |
| Beurer-Kellner et al., *Design Patterns for Securing LLM Agents against Prompt Injections* (2025) | Patterns that stop untrusted content choosing the agent's actions, such as plan-then-execute and action-selector | The TOOL-02 fix tells teams to use them |
| Willison, the "lethal trifecta" (2025) | Private data + untrusted content + a way to send data out is exploitable | DATA-01 and TOOL-02 |
| Marginean et al., *SapFix* (Facebook, ICSE 2019) | Machine-generated fixes, proposed to engineers who approve them before they ship | The whole fix flow |
| Sadowski et al., Tricorder (Google, ICSE 2015; CACM 2018) | Findings and suggested fixes inside code review; a "not useful" button; false positives kept low | One-click suggestions; the dispute form and dispute-rate target |
| Parasuraman and Manzey, *Human Factors* 52(3), 2010 | Automation bias affects experts and is not cured by training | Section 4 |
| IIA, *Three Lines Model* (2020) | Clear first-line, second-line and third-line roles, reporting to the governing body | Section 7 |
| OSFI Guideline E-23 (effective 1 May 2027) | Enterprise-wide model risk management, AI included: inventory, ownership, monitoring | The whole repository; the 90-day pilot creates operating evidence |

## 9. What is still open

- **Proof for existing claims.** New claims need proof; the 20 fictional agents' existing claims have none,
  so the monthly report shows 0% coverage. A real pilot would set a date by which every claim is linked.
- **Time to apply and dispute rate are not measured yet.** They need real use. The targets proposed: a median
  under 7 days from proposal to apply, and under 10% of findings disputed.
- **No impact assessment.** ISO/IEC 42005 impact assessments for agents that affect people are not part of
  the review yet.
- **Sign-offs live in files.** Code-owner review protects them; an approval system that authenticates the
  signer would be stronger.

## Sources

- EU AI Act, Article 14: https://ai-act-service-desk.ec.europa.eu/en/ai-act/article-14
- AI Omnibus timeline: https://fpf.org/blog/the-ai-act-implementation-timeline-what-changes-under
- ISO/IEC 42005:2025: https://www.iso.org/standard/42005
- NIST AI 600-1, Generative AI Profile: https://doi.org/10.6028/NIST.AI.600-1
- OWASP ASI09: https://genai.owasp.org/agentic-applications-2026/asi09-human-agent-trust-exploitation/
- Google's Approach for Secure AI Agents: https://research.google/pubs/an-introduction-to-googles-approach-for-secure-ai-agents/
- Design Patterns for Securing LLM Agents against Prompt Injections: https://arxiv.org/abs/2506.08837
- The lethal trifecta: https://simonwillison.net/2025/Jun/16/the-lethal-trifecta/
- SapFix: https://ieeexplore.ieee.org/abstract/document/8804442
- Lessons from Building Static Analysis Tools at Google: https://cacm.acm.org/magazines/2018/4/226371-lessons-from-building-static-analysis-tools-at-google/pdf
- Complacency and Bias in Human Use of Automation: https://pubmed.ncbi.nlm.nih.gov/21077562/
- IIA Three Lines Model: https://www.theiia.org/globalassets/documents/resources/the-iias-three-lines-model-an-update-of-the-three-lines-of-defense-july-2020/three-lines-model-updated-english.pdf
- OSFI Guideline E-23: https://www.osfi-bsif.gc.ca/en/guidance/guidance-library/guideline-e-23-model-risk-management-2027

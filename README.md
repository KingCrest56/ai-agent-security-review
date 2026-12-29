# AI agent security review

[![ci](https://github.com/KingCrest56/ai-agent-security-review/actions/workflows/ci.yml/badge.svg)](https://github.com/KingCrest56/ai-agent-security-review/actions/workflows/ci.yml)

**Before an AI agent goes live, it should get the scrutiny of any system that holds credentials and can act: a design review, a decision, and an owner who signs it.**

Teams are connecting AI agents and MCP servers to mailboxes, ERPs, cloud accounts and identity systems. Each agent is a new non-human identity: it reads content from outside the company, and it can act. Most organizations have no consistent way to decide which agents are safe to launch, on what conditions, and who answers for them.

This repository is how I would run that review, before go-live and after it. It reads an agent's design (a short YAML manifest), runs 22 checks, and writes a **decision record**:

- 🟢 **Approve**, 🟡 **Approve with conditions** or 🔴 **Reject**
- every finding with the manifest fields it relied on, what is required, and its mapping to the **OWASP Top 10 for Agentic Applications**, **STRIDE**, the **NIST AI RMF** and **ISO/IEC 42001** Annex A
- the risk tier, the accountable owner, the condition due date, the residual risk and the next review date

On a pull request, the review is posted as a comment, and the check fails until the agent may go live: a rejected agent never passes, no agent goes live until its accountable owner (and, for a high-risk agent, the CISO) signs a decision for that exact version of the design, and no agent leaves the inventory without a signed decommission record. After go-live, a weekly run re-checks every agent against the identity provider, tests that the review itself still works, drafts fixes for the owning teams to apply, and feeds a monthly report for executives, because an approval is only true on the day it is signed.

**People stay in charge throughout.** The review finds problems and drafts the fixes by rules; a person presses **Apply** (on GitHub, *Commit suggestion* or merging the fix branch), a risk approver signs any exception, and the business owner signs every decision. The tool never approves, merges, grants an exception or writes a review date. How, and why: [docs/human-oversight.md](docs/human-oversight.md).

> Designed and directed by Frank Akah, who set the requirements, controls and tests. AI tools wrote most of the code. Everything here is synthetic: **"Acme Financial" is a fictional company**, and no employer code, data or documents are included.

## Results

| | |
|---|---|
| 20 fictional agents (Azure, AWS, SaaS, on-premises) against a hand-written answer key | **20/20** recommendations and findings match ([scorecard](eval/scorecard.md)) |
| Unsafe approvals: a review more lenient than the answer key | **0** |
| Regression tests: 36 known flaws planted one at a time into every agent that should pass | **144/144** caught for the right reason, or refused at intake ([results](eval/faults.md)) |
| OWASP Top 10 for Agentic Applications | each of ASI01 to ASI10 is **mapped** to at least one check ([check catalogue](CHECKS.md)); a mapping is not proof that every form of the risk is caught |
| Twelve fictional months, with and without anyone acting on the weekly report | Left alone, **all 12** approved agents fell out of compliance within three months; acted on, the report caught every event ([simulation](docs/simulation.md)) |
| Independent teardown: 25 findings and a blind test of 12 adversarial agents | First version: **all 12** blind cases more lenient than the independent key, 10 approved outright. Fixed version: **none** approved as submitted, **none** more lenient once gaps are filled honestly; **4 of 12** still pass if the submitter states something false about a control ([review](docs/independent-review.md), [blind results](eval/blind/results.md)) |
| Fix proposals, checked against six guardrails on every agent and every planted flaw | **0** guardrail breaches: no access widened, no control loosened, no attestation written by the tool ([tests](tests/test_remediate.py)) |
| Automated tests, run on every push | **105** |

The answer key and the planted flaws were written by the person who wrote the rules, so they show the rules do what was intended. They cannot show the intent is complete. That is why a separate AI reviewer tore the tool down and wrote its own test agents blind ([what it found, and what changed](docs/independent-review.md)). The fixes were made after reading those cases, so the re-run is no longer blind; a new blind set is the next real test.

## See it on a pull request

- **[Demo #1: a vendor payments copilot is rejected](https://github.com/KingCrest56/ai-agent-security-review/pull/1).** It reads supplier email, changes vendor bank details and releases payments on its own. The review comment lists five blocking findings, including the bank-details change with no approval, and the check fails.
- **[Demo #2: a vendor onboarding assistant waits for its owner, then passes](https://github.com/KingCrest56/ai-agent-security-review/pull/2).** The first commit is approved with conditions, and the check fails while it waits for the owner's decision. The second commit adds the Director, Procurement's decision for that exact design, and the check passes. When the design later changed, the signature stopped covering it until the Director signed again for the new version.

Both stay open as live examples.

## How a review becomes a decision

```mermaid
flowchart LR
    M[Agent manifest<br/>purpose, data, tools,<br/>identity, MCP servers, model] --> C[22 checks<br/>rules, not model judgment]
    P[policy.yaml<br/>thresholds set by<br/>the risk committee] --> C
    C --> F[Findings<br/>each cites the manifest<br/>block or condition]
    F --> D{Recommendation}
    D -->|no findings| A[Approve]
    D -->|conditions only| W[Approve with conditions]
    D -->|any blocking finding| R[Reject: fix and resubmit]
    A --> O[Owner signs, plus the CISO<br/>for high risk: decisions/AG-xx.yaml<br/>for this design version]
    W --> O
    O --> G[Pull request check passes]
    R --> X[Pull request check fails]
    G --> S[Weekly status: lapsed approvals,<br/>overdue conditions, shadow agents,<br/>scope drift]
```

Eight rules keep the record trustworthy:

1. **Fail closed.** A control missing from the manifest counts as absent; risk facts (does it affect people, is it customer-facing, what outside content does it read, what model does it use) must be stated with the right type; a wildcard is not an allowlist; and a misspelt field is an error. An omission or a typo cannot hide a risk.
2. **A rejection cannot be signed off.** Blocking findings must be fixed; nobody can accept them on the agent's behalf.
3. **The right people sign.** Owners come from an approved list ([owners.yaml](owners.yaml)), not from whoever writes the manifest. Every live agent needs its owner's signature; a high-risk agent also needs the CISO's.
4. **A signature covers one design.** Each decision names the design version it approved. Change the design and the decision no longer applies. Routine attestations (an access review, a model re-evaluation) do not need a new signature.
5. **The clock does not restart.** A condition is due a set time after it was first accepted; re-signing does not reset it.
6. **The change cannot weaken its own review.** The pull-request check runs the code, policy and owner list from the main branch, never the pull request's own copy. A proposed policy change is checked against its bounds and its effect on every signed agent is shown; changes to those files need their owners' approval ([CODEOWNERS](.github/CODEOWNERS)).
7. **The token, not the label, decides what an agent can do.** A scope that can pay, send, delete or call another agent needs a declared tool with its approval step, a write to a system the data catalogue classes as restricted is restricted whatever the manifest calls it, and an agent is reviewed with everything the agents it calls can do.
8. **People apply every fix.** Fixes are drafted by rules and checked against six guardrails (never widen access, never loosen a control, never write an attestation, clear the finding and add none, ask for proof, change the design only); a person applies them. A control newly claimed on a pull request needs a link to its proof under `evidence:` for medium- and high-risk agents.

## After go-live

`agentreview status` (weekly, [workflow](.github/workflows/inventory-status.yml)) re-runs every review as of today and reports what each owner needs to do:

- approvals that no longer cover the agent: new findings, a changed design, an owner who left
- conditions past due, re-reviews overdue, identities and access reviews about to expire
- against the identity provider's export: **shadow agents** with no manifest, **agents running that were never approved**, **decommissioned agents still running**, and **scope drift** beyond the approved design

The same weekly run also:

- **tests the control itself**: it plants the 36 known flaws again, and a miss is a critical issue ("hold new approvals")
- **drafts fixes**: one fix branch and one issue per agent that needs one, with what to change, what the team must still do in the real system, and links to ask for an exception or dispute the finding
- **keeps the week's numbers**, from which the first run of each month posts a **[monthly report for executives and the CEO](docs/reports/README.md)**: the position in a minute, key risk indicators against targets, the top risks with owners, and the decisions executives need to make

A daily **watchdog** opens an issue if the weekly run has not succeeded for eight days: a monitoring control that quietly stops is worse than none.

[Twelve fictional months](docs/simulation.md) show why this matters. Left alone, 10 of the 12 approved agents were out of compliance within two months and all 12 within three, mostly through routine decay. With the report acted on, every event was caught, including a rejected payment agent deployed anyway, and the simulation found a bug in the gate itself, now fixed.

## A sample decision record

From [AG-04 Payment release agent](reviews/AG-04.md):

> **🔴 Reject.** Payment release agent is a high-risk agent: can move money or change access, reads restricted data, acts on its own with high-impact tools, and the recommendation is to reject [DECISION]. Must be fixed first: human approval for high-impact actions [TOOL-01]; no path from untrusted content to unapproved action [TOOL-02]; tool-call logging [LOG-01].
>
> **TOOL-02:** Content from outside the company (email) can steer the agent straight into an unapproved high-impact action (release_payment). Hidden instructions in one email or document would be enough.
> Evidence: `untrusted sources = ['email']`; `tools[1].action = 'payment'` · OWASP ASI01 Agent Goal Hijack, ASI02 Tool Misuse and Exploitation

All 20 records: [reviews/](reviews/README.md). Signed decisions: [decisions/](decisions/).

## What this shows

**For governance, risk and compliance**

- **An agent inventory with owners, risk tiers and review dates.** That is the starting point for governing AI under ISO/IEC 42001 or the NIST AI RMF, and groundwork for the model risk management that OSFI's Guideline E-23 requires of federally regulated financial institutions from May 1, 2027.
- **Risk acceptance that names a person and expires.** Conditions have an owner and a due date, high-risk agents need a second signature, and approved agents come back for review on a cycle set by their risk tier.
- **A control that keeps working after the approval.** The weekly status report and the reconciliation with the identity provider test the inventory's completeness, which is the first thing an auditor asks about.
- **Evidence an auditor can follow.** Every finding cites the manifest field behind it, and every decision is tied to a manifest version, so the file answers "who approved what, and when?" on its own.
- **Agent identities treated like any other account.** Quarterly access reviews, expiry dates, no orphaned identities: the joiner-mover-leaver discipline applied to non-human identities.

**For security architecture and design review**

- **The same design review for every agent.** The same 22 questions and the same bar, in seconds instead of a meeting cycle, so reviewers spend their time on the judgment calls.
- **Review where engineers already work.** The review runs in the pull request, and the decision lives next to the code, rather than in a separate ticket queue.
- **A shared language.** Findings use the OWASP Agentic Top 10 and STRIDE, so engineers, architects and auditors read the same record.
- **Clear asks.** Every finding says what is required, who makes the fix and by when, across Azure, AWS, SaaS and on-premises Active Directory.

## Where AI fits

Rules decide the outcome and draft the fixes. AI writes the explanation. A person applies the fix and signs.

`--summarizer claude` asks Claude to explain the findings to the decision owner. The outcome sentence and the sign-off sentence always come from the rules, so no wording from the model can state, change or soften the outcome. Claude's explanation is used only if every sentence cites a real finding, every finding is covered, and it uses no outcome or reassurance words (approve, reject, safe, minor and the like); otherwise the template is used and the reason is recorded. Claude sees the findings only, not the agent's name or purpose, which a submitter writes. By default the template is used, so everything here runs without an API key.

## Try it

```bash
pip install -e ".[dev]"
agentreview review                    # decision records for every agent, in reviews/
agentreview eval                      # 20 agents vs the answer key; fails on any unsafe approval
agentreview faults                    # plant 36 known flaws; fails if any is missed
python scripts/blind_rerun.py         # re-run the independent blind test
agentreview gate --base origin/main   # what the pull-request check runs
agentreview status --self-test        # is every live agent still approved, and does the review still work?
agentreview fix AG-04                 # draft the fixes for one agent (a person applies them)
agentreview remediate --out fixes     # draft fixes for every live agent that needs one now
agentreview report --history h.jsonl  # the monthly report for executives, from the weekly numbers
agentreview simulate --reports docs/reports   # twelve fictional months, and the reports they produce
agentreview checks                    # the check catalogue
pytest -q                             # 105 tests
```

To review your own agent, copy a file in [agents/](agents/) and describe it. Thresholds such as access-review frequency, secret rotation and log retention live in [policy.yaml](policy.yaml).

## Limitations

- **It reviews the declared design.** It cross-checks the design against the identity's scopes and the data catalogue, and the reconciliation catches identities and scopes that differ from the inventory. It cannot catch a false statement about a control the token does not reveal: in the blind test, 4 of 12 agents pass if the submitter claims an approval step, an allowlist, a sandbox or an MCP publisher that does not exist. Part of the fix is in place: a control newly claimed on a pull request needs a link to its proof, and the monthly report tracks how many claims have one (none of the fictional agents' existing claims do). The rest is sampling the running system against the approved design.
- **Some cross-checks are keyword lists.** Privileged scopes, scope capabilities and restricted systems are patterns in [policy.yaml](policy.yaml). In production they would come from the identity provider's permission model and the data catalogue.
- **The identity-provider export here is a fictional CSV.** In production it would come from Entra ID, AWS IAM or Active Directory, and an auditor would test how it is produced (completeness and accuracy of the report).
- **Merge blocking and code-owner review are on, with one exception.** Branch protection on `main` requires the review and CI checks and one code-owner approval. In this demo one account holds every role, and GitHub does not let anyone approve their own pull request, so the repository admin can still merge a pull request without meeting the rules; GitHub logs each bypass. Segregation of duties is designed, not demonstrated.
- **The rules encode one fictional organization's policy**, and the framework mappings are this project's interpretation, as a starting point for control mapping, not a certification.

## About

I designed the checks, the policy thresholds, the 20 agents and their answer key, and the planted flaws; I used Claude to help write the code, and reviewed and tested it. The same method (rules decide, AI drafts, a person signs, and every claim is tested against known answers) is behind [qdraft](https://github.com/KingCrest56/security-questionnaire-ai-demo), my earlier project on audit workpapers and security questionnaires.

[LinkedIn](https://linkedin.com/in/frank-akah) · MIT licensed.

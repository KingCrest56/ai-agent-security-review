# AI agent security review

[![ci](https://github.com/KingCrest56/ai-agent-security-review/actions/workflows/ci.yml/badge.svg)](https://github.com/KingCrest56/ai-agent-security-review/actions/workflows/ci.yml)

**Before an AI agent goes live, it should get the scrutiny of any system that holds credentials and can act: a design review, a decision, and an owner who signs it.**

Teams are connecting AI agents and MCP servers to mailboxes, ERPs, cloud accounts and identity systems. Each agent is a new non-human identity: it reads content from outside the company, and it can act. Most organizations have no consistent way to decide which agents are safe to launch, on what conditions, and who answers for them.

This repository is how I would run that review. It reads an agent's design (a short YAML manifest), runs 19 checks, and writes a **decision record**:

- 🟢 **Approve**, 🟡 **Approve with conditions** or 🔴 **Reject**
- every finding with the manifest fields it relied on, what is required, and its mapping to the **OWASP Top 10 for Agentic Applications**, **STRIDE**, the **NIST AI RMF** and **ISO/IEC 42001** Annex A
- the risk tier, the accountable owner, the condition due date, the residual risk and the next review date

On a pull request, the review is posted as a comment, and the check fails until the agent may go live: a rejected agent never passes, and an agent approved with conditions passes only after its accountable owner signs a decision for that exact version of the design.

> Built by Frank Akah. Everything here is synthetic: **"Acme Financial" is a fictional company**, and no employer code, data or documents are included.

## Results

| | |
|---|---|
| 20 fictional agents (Azure, AWS, SaaS, on-premises) against a hand-written answer key | **20/20** recommendations and findings match ([scorecard](eval/scorecard.md)) |
| Unsafe approvals: a review more lenient than the answer key | **0** |
| Known flaws planted one at a time into every agent that should pass | **52/52** caught, each for the right reason ([results](eval/faults.md)) |
| OWASP Top 10 for Agentic Applications coverage | **10 of 10** (ASI01 to ASI10, [check catalogue](CHECKS.md)) |
| Automated tests, run on every push | **42** |

The answer key was written by hand from each manifest before the checks were run. The planted flaws include an over-broad token, an agent with no owner, a payment tool with no approval step, instructions hidden in a retrieved document reaching an unapproved send, an unverified MCP server, and unsandboxed code execution.

## See it on a pull request

- **[Demo #1: a vendor payments copilot is rejected](https://github.com/KingCrest56/ai-agent-security-review/pull/1).** It reads supplier email, changes vendor bank details and releases payments on its own. The review comment lists four blocking findings, and the check fails.
- **[Demo #2: a vendor onboarding assistant waits for its owner, then passes](https://github.com/KingCrest56/ai-agent-security-review/pull/2).** The first commit is approved with conditions, and the check fails while it waits for the owner's decision. The second commit adds the Director, Procurement's decision for that exact design, and the check passes.

Both stay open as live examples.

## How a review becomes a decision

```mermaid
flowchart LR
    M[Agent manifest<br/>purpose, data, tools,<br/>identity, MCP servers] --> C[19 checks<br/>rules, not model judgment]
    P[policy.yaml<br/>thresholds set by<br/>the risk committee] --> C
    C --> F[Findings<br/>each cites the manifest<br/>block or condition]
    F --> D{Recommendation}
    D -->|no findings| A[Approve]
    D -->|conditions only| W[Approve with conditions]
    D -->|any blocking finding| R[Reject: fix and resubmit]
    W --> O[Accountable owner signs<br/>decisions/AG-xx.yaml<br/>for this manifest version]
    A --> G[Pull request check passes]
    O --> G
    R --> X[Pull request check fails]
```

Three rules keep the record trustworthy:

1. **Fail closed.** A control missing from the manifest counts as absent, and a misspelt field is an error, so a typo cannot hide a risk.
2. **A rejection cannot be signed off.** Blocking findings must be fixed; nobody can accept them on the agent's behalf.
3. **A signature covers one design.** Each decision names the manifest version it approved. Change the design and the decision no longer applies.

## A sample decision record

From [AG-04 Payment release agent](reviews/AG-04.md):

> **🔴 Reject.** Payment release agent is a high-risk agent: can move money or change access, reads restricted data, acts on its own with high-impact tools, and the recommendation is to reject. It cannot go live until these are fixed: human approval for high-impact actions [TOOL-01]; no path from untrusted content to unapproved action [TOOL-02]; tool-call logging [LOG-01].
>
> **TOOL-02:** Content from outside the company (email) can steer the agent straight into an unapproved high-impact action (release_payment). Hidden instructions in one email or document would be enough.
> Evidence: `untrusted_inputs = ['email']`; `tools[1].action = 'payment'` · OWASP ASI01 Agent Goal Hijack, ASI02 Tool Misuse and Exploitation

All 20 records: [reviews/](reviews/README.md). Signed decisions: [decisions/](decisions/).

## What this shows

**For governance, risk and compliance**

- **An agent inventory with owners, risk tiers and review dates.** That is the starting point for governing AI under ISO/IEC 42001 or the NIST AI RMF, and groundwork for the model risk management that OSFI's Guideline E-23 requires of federally regulated financial institutions from May 1, 2027.
- **Risk acceptance that names a person and expires.** Conditions have an owner and a due date; approved agents come back for review on a cycle set by their risk tier.
- **Evidence an auditor can follow.** Every finding cites the manifest field behind it, and every decision is tied to a manifest version, so the file answers "who approved what, and when?" on its own.
- **Agent identities treated like any other account.** Quarterly access reviews, expiry dates, no orphaned identities: the joiner-mover-leaver discipline applied to non-human identities.

**For security architecture and design review**

- **The same design review for every agent.** The same 19 questions and the same bar, in seconds instead of a meeting cycle, so reviewers spend their time on the judgment calls.
- **Review where engineers already work.** The review runs in the pull request, and the decision lives next to the code, rather than in a separate ticket queue.
- **A shared language.** Findings use the OWASP Agentic Top 10 and STRIDE, so engineers, architects and auditors read the same record.
- **Clear asks.** Every finding says what is required, who makes the fix and by when, across Azure, AWS, SaaS and on-premises Active Directory.

## Where AI fits

Rules decide the outcome. AI writes the explanation. A person signs.

`--summarizer claude` asks Claude to write the decision owner's summary from the findings. The summary is used only if every sentence cites a real finding and it does not contradict the recommendation; otherwise the template summary is used and the reason is recorded. Claude never sees more than the findings, and it cannot change the outcome. By default the template is used, so everything here runs without an API key.

## Try it

```bash
pip install -e ".[dev]"
agentreview review                    # decision records for every agent, in reviews/
agentreview eval                      # 20 agents vs the answer key; fails on any unsafe approval
agentreview faults                    # plant 13 known flaws; fails if any is missed
agentreview gate --base origin/main   # what the pull-request check runs
agentreview checks                    # the check catalogue
pytest -q                             # 42 tests
```

To review your own agent, copy a file in [agents/](agents/) and describe it. Thresholds such as access-review frequency, secret rotation and log retention live in [policy.yaml](policy.yaml).

## Limitations

- **It reviews the declared design, not the running agent.** The next step is to compare each manifest with the live identity provider, API gateway and MCP configuration, and flag drift.
- **The rules encode one fictional organization's policy.** The thresholds are in `policy.yaml`, but a real organization would tune the checks with its architects and risk committee.
- **Framework mappings are this project's interpretation**, as a starting point for control mapping, not a certification.
- **Merge blocking needs branch protection.** The check fails as described; making it a required status check is a repository setting.

## About

I designed the checks, the policy thresholds, the 20 agents and their answer key, and the planted flaws; I used Claude to help write the code, and reviewed and tested it. The same method (rules decide, AI drafts, a person signs, and every claim is tested against known answers) is behind [qdraft](https://github.com/KingCrest56/security-questionnaire-ai-demo), my earlier project on audit workpapers and security questionnaires.

[LinkedIn](https://linkedin.com/in/frank-akah) · MIT licensed.

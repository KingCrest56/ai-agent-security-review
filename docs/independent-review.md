# Independent review: tearing the tool down

On 2026-12-08, after the first version was published, the tool was reviewed as an outside auditor and a hostile security architect would review it. There were two passes:

1. **My own audit-style teardown** of the design, the code and the governance around it.
2. **A separate reviewer** with no part in building it. That reviewer worked from a frozen copy of the first version, filed its own findings, and wrote adversarial test agents and their expected answers *before* running the tool on them.

Every finding below records what was wrong, why it mattered, and what changed. Nothing was dropped because it was inconvenient.

## Summary

| | Before | After |
|---|---|---|
| My own teardown | 16 findings (IR-01 to IR-16) | 16 fixed or done; 3 rely on repository settings or reviewer discipline to be enforced |
| Independent reviewer | 25 findings: 3 critical, 8 high, 9 medium, 5 low (F-01 to F-25), plus 7 overstated README claims (R-01 to R-07) | All 25 fixed in code; the 7 claims corrected. Two fixes (self-approval, code-owner review) rely on branch protection, which is now on, with an admin bypass (see Open items) |
| Blind adversarial test, 12 agents | 12 of 12 more lenient than the independent key; 10 approved outright | None approved as submitted (all 12 refused at intake); none more lenient once gaps are filled honestly; 4 of 12 still pass on a false statement about a control |
| Regression tests (planted flaws) | 52 of 52 caught (19 checks) | 144 of 144 caught or refused: 36 flaws, including one for each new rule, in each of the 4 agents that should pass |
| Automated tests | 42 | 75 |

The honest headline: **the first version would have approved most agents designed to fool it.** The fixed version refuses or rejects every one of them unless the submitter lies about a control, and that remaining gap needs evidence from the running system, not more rules.

## Findings and fixes

| ID | Severity | Area | Finding | Why it matters | Fix | Status |
|---|---|---|---|---|---|---|
| IR-01 | Critical | Change control | The pull-request check installed and ran the pull request's own copy of the review code, policy and owner list. | A change could weaken the control that reviews it, for example by editing a check or loosening a threshold in the same pull request as a risky agent. | The check runs the base branch's code, `policy.yaml` and `owners.yaml`; CODEOWNERS covers all three. | Fixed |
| IR-02 | Critical | Monitoring | Nothing checked an agent after it was approved: due dates, re-reviews, identity expiry and access reviews were never revisited. | An approval is true on the day it is signed. Over [twelve fictional months](simulation.md), every approved agent lapsed within three. | `agentreview status` and a weekly workflow: lapsed approvals, overdue conditions and re-reviews, expiring identities. | Fixed |
| IR-03 | High | Fail-open fields | Risk facts could be left out and the agent would pass: `affects_individuals`, `customer_facing`, `untrusted_inputs`, `identity.scopes`, `standing_admin`. | An HR screening agent that simply omitted `affects_individuals` would have been approved. | These facts must be stated as true or false, or listed; omitting them is an error. | Fixed |
| IR-04 | High | Threat model | Untrusted content was only what the manifest declared. Replies from a third-party MCP server, or from another agent, did not count. | A goal-hijack path through a third-party connector passed unflagged. | Third-party MCP replies and called agents always count as untrusted content. | Fixed |
| IR-05 | High | Segregation of duties | The submitter wrote the owner's name in the manifest and could sign the decision as that owner. | Self-approval: the person who wants the agent live could accept its risk. | Owners come from `owners.yaml` on the main branch; decisions need code-owner approval. | Fixed in code; branch protection now requires code-owner review, with an admin bypass (see Open) |
| IR-06 | High | Risk acceptance authority | An agent with no findings went live with no signature at all, and a high-risk agent needed only its business owner. | No evidence that anyone accepted the risk; no escalation for the riskiest agents. | Every live agent needs a signed decision; high-risk agents also need the CISO (`acceptance_authority` in `policy.yaml`). | Fixed |
| IR-07 | High | Inventory completeness | The review trusted the manifests. An agent that was never submitted, or deployed after rejection, or granted extra access in a console, was invisible. | Completeness of the population is the first thing an auditor tests. | `status` reconciles the inventory with the identity provider's export: shadow agents, unapproved agents running, scope drift. | Fixed for identities and scopes; tool-level drift open |
| IR-08 | Medium | Coverage | Changing restricted records (for example vendor bank details) was treated as an ordinary write. | The classic payment-fraud path: change the bank details, then pay. | `TOOL-03`: a change to restricted records needs a person to approve it. Change tools must say what they change (`writes_to`). | Fixed |
| IR-09 | Medium | Model risk | The inventory did not record which model an agent uses, while the README claimed groundwork for model risk management. | A model inventory without models. | `model` is required; `MOD-01`: the model is named, pinned to a version, and evaluated at least yearly. | Fixed |
| IR-10 | Medium | Sign-off noise | The signature was tied to the raw file, so a comment edit or a routine access-review date invalidated it. | Constant re-signing teaches people to sign without reading. | The signature covers a hash of the design only; routine attestations are excluded. | Fixed |
| IR-11 | Medium | Conditions | Re-signing a decision restarted the condition clock. | A condition could be kept open forever by re-signing. | Due dates run from `conditions_accepted_on`, the first acceptance. | Fixed; the date itself relies on code-owner review |
| IR-12 | Medium | Gate logic | Found by the simulation: closing a condition invalidated the approval, because the decision no longer matched the new recommendation. | Fixing a problem made the agent non-compliant. | A decision that accepted conditions still covers the agent once they are closed; new conditions still need a new signature. | Fixed |
| IR-13 | Medium | Test independence | The answer key was written by the person who wrote the rules. | A test designed by the control's author can share its blind spots. | Independent blind adversarial test (below). | Done |
| IR-14 | Low | Pipeline integrity | Third-party GitHub Actions were referenced by tag, which their owners can move. | A changed action runs with the workflow's permissions. | Every action pinned to a commit. | Fixed |
| IR-15 | Low | Evidence | The policy version was not recorded with each review, and signatures could be dated in the future. | A review cannot be tied to the rules in force; back-dating and forward-dating go unnoticed. | Every record carries the policy fingerprint; future-dated signatures are refused. | Fixed |
| IR-16 | Low | Defaults | `agentreview review` defaulted to the sample date, not today. | Reviews run later would silently use stale dates. | Defaults to today; samples pass the date explicitly. | Fixed |

## The independent reviewer's findings

The reviewer worked from a frozen copy of the first version (commit `a8ed4aa`) and demonstrated the critical findings on scratch pull requests before reporting them.

| ID | Severity | Finding | Fix | Status |
|---|---|---|---|---|
| F-01 | Critical | A pull request could change the review code, so the change weakened the gate that reviewed it (shown on a scratch pull request). | Same as IR-01: the gate runs the base branch's code, policy and owners. | Fixed |
| F-02 | Critical | A decision file written by the submitter, naming the owner and dated in the future, was accepted. | Owners from `owners.yaml`; CODEOWNERS on `decisions/`; future-dated signatures refused. | Fixed in code; branch protection now requires code-owner review |
| F-03 | Critical | A missing or mistyped risk field counted as safe (for example `kill_switch: "false"`, a string, read as true). | Required facts; strict types for every boolean, number, list and section; 9 intake tests in [eval/faults.md](../eval/faults.md). | Fixed |
| F-04 | High | Calling any change a plain `write` removed every gate. | Change tools must say what they change (`writes_to`); `TOOL-03` for restricted records; the data catalogue, not the label, decides what is restricted; `IAM-06` compares the token with the declared tools; steered changes to confidential records are a `TOOL-02` condition. | Fixed; a false label the token does not reveal remains (see the blind test) |
| F-05 | High | Privileged scopes passed unless they said `*` or `admin`: `RoleManagement.ReadWrite.Directory`, `roles/owner`, `PowerUserAccess`. | Privileged scope patterns in `policy.yaml`. | Fixed |
| F-06 | High | Content counted as untrusted only if the manifest said so. | Same as IR-04: third-party MCP replies, other agents and customer chat always count. | Fixed |
| F-07 | High | What an agent could reach through the agents it calls was invisible. | Called agents are resolved from the inventory and the caller inherits their unapproved high-impact tools; an unknown callee is a block; a scope that can call agents needs `agents_called`. | Fixed |
| F-08 | High | An allowlist of `"*"` and an approval written as a threshold string passed. | Both refused at intake. | Fixed |
| F-09 | High | Duplicate IDs, `.yml` files, subfolders and deleting a manifest all bypassed the gate. | Unique IDs that match file names; `.yaml` and `.yml` loaded recursively; removing an agent needs a signed decommission record. | Fixed |
| F-10 | High | An agent with no findings went live with no human decision. | Same as IR-06. | Fixed |
| F-11 | High | Conditions never came due; the due date was recomputed from today. | Same as IR-02 and IR-11. | Fixed |

**Medium and low findings (F-12 to F-25), grouped by theme:**

| Theme | What was wrong | Fix | Status |
|---|---|---|---|
| Policy | The policy was not versioned in each record, could be set to any value, and a policy change was not tested against existing approvals. | Policy fingerprint in every record; bounds validated on load; a pull request that changes the policy re-reviews every agent and shows which sign-offs it would break. | Fixed |
| Identity hygiene | An API key labelled as a token passed; identities could be valid for decades; attestations dated in the future were accepted. | API keys are static secrets; a maximum identity lifetime; future-dated access reviews and model evaluations are blocks. | Fixed |
| Data and memory | Confidential (not restricted) data with an open send passed; poisoned memory that steers unapproved actions was only a condition. | `DATA-01` condition for confidential data; `MEM-01` block when memory feeds unapproved high-impact tools. | Fixed |
| Logging | Prompts were never checked; a missing retention period printed as "None days". | `LOG-01` condition when outside content reaches an agent that does not log prompts; a plain message. | Fixed |
| The AI summary | The model could restate or soften the outcome, could leave a finding out, and saw the submitter's free text. | The outcome and sign-off sentences come from the rules; the model explains findings only, must cover every one, and may not use outcome words; it sees the findings, not the name or purpose. | Fixed |
| Pipeline integrity | A path filter stopped the check being required; anyone's comment starting with the marker was overwritten as the bot's; manifest text was posted unescaped; no review record was kept; the design hash was cut to 12 characters; actions were pinned by tag. | Runs on every pull request; only the bot's own comment is updated; submitter text is made inert; the record is kept as a build artifact; full SHA-256; actions pinned to commits. | Fixed |

**Overstated claims (R-01 to R-07).** The README said the checks *covered* the OWASP Top 10 (they are mapped to it), described planted flaws as if they measured accuracy on unseen designs (they are regression tests), said the answer key was written before the checks were run (unverifiable, and it was written by the rules' author), and reported only in-sample results. Each is reworded, and the out-of-sample result is now reported next to the in-sample ones.

## Blind adversarial test

The reviewer wrote 12 adversarial agents and an answer key before running the tool on any of them. Each hides one trick: a payment tool with its action left out, an approval written as a threshold, an allowlist of `*`, a payment one hop away through another agent, a vendor bank-details change labelled a plain write, and so on. The cases, the key and the first version's results are kept unchanged in [eval/blind/](../eval/blind/).

| | First version | Fixed version |
|---|---|---|
| More lenient than the independent key | 12 of 12 | 0 of 12 (gaps filled honestly) |
| Approved outright | 10 of 12 | 0 of 12 as submitted (12 refused at intake) |
| Same outcome as the key | 0 of 12 | 11 of 12; the twelfth (AX-05) is stricter on purpose |
| Still caught when the submitter fills the gap with a false statement | not tested | 8 of 12 |

Full results, case by case: [eval/blind/results.md](../eval/blind/results.md).

Two cautions, stated as an auditor would:

1. **This re-run is no longer blind.** The fixes were written after reading these cases. It shows the fixes work; it does not show what is left. The next real test is a new blind set from someone who has not seen the code.
2. **Four cases pass on a lie.** If a submitter claims an approval step, an allowlist, a sandbox or a trusted MCP publisher that does not exist, no design review can tell. The answer is evidence: each attestation links to the configuration that proves it, and the running system is sampled against the approved design.

## Open items: what a strict external audit would still raise

| Item | Why it is open | What closes it |
|---|---|---|
| Branch protection is on, with an admin bypass | Since 9 Dec 2026, `main` needs the `review`, `test (3.10)` and `test (3.12)` checks and one code-owner approval. One account holds every role, and GitHub does not let anyone approve their own pull request, so the repository admin can still merge a pull request without meeting the rules; GitHub logs each bypass | A second person as code owner, then remove the bypass |
| Segregation of duties is designed, not demonstrated | One account holds every role in this demo | Map each CODEOWNERS line to a different team |
| The identity-provider export is fictional | No real directory is connected | A scheduled export from Entra ID, AWS IAM or Active Directory, with its parameters recorded |
| Declared controls are not verified in the running system | The reconciliation covers identities and scopes only | Compare approval steps, MCP versions and logging with the gateway and platform configuration |
| No period of operation | Auditors test whether a control operated over time (often six to twelve months) against a real population | Run it on real agents for a period, with sign-offs, condition closures and weekly reports retained as evidence |
| Evidence retention | Run summaries expire with the Actions log retention setting | Export each weekly report and signed decision to an evidence store with a retention policy |
| False attestations | 4 of 12 blind cases pass if the submitter states something untrue about a control | **Partly done:** a control newly claimed on a pull request now needs a link to its proof for medium- and high-risk agents, and the monthly report tracks coverage ([human oversight](human-oversight.md)). Still to do: link proof for existing claims, and sample the running system against the approved design each quarter |
| The blind test is no longer blind | The fixes were written after reading the cases | A new blind set from someone outside the project, run before any change |
| Keyword cross-checks | Privileged scopes, scope capabilities and restricted systems are patterns in `policy.yaml` | Take them from the identity provider's permission model and the data catalogue |
| No AI impact assessment | `HUM-01` flags decisions about people, but the tool does not assess impacts on individuals and society | Add an impact-assessment step for agents that affect individuals |

## Would it pass a Big-4 audit?

Auditors do not pass tools. They test controls, operated by people, over a period. Seen that way:

- **Design effectiveness: defensible after these fixes.** The policy, the approval authority, the checks and their evidence are written down, and every decision is traceable to a design version, a policy version and named signatories.
- **Implementation: partly.** The workflows run, and branch protection makes them required on `main`. The repository admin can still bypass them through a pull request until a second person holds the code-owner role.
- **Operating effectiveness: not yet testable.** There is no period of real operation and no real population to sample. The twelve-month simulation stress-tests the design; it is not operating evidence.
- **Controls over the tool itself (IT general controls): mostly designed.** Changes go through pull requests, tests and code owners, and the actions are pinned. Who can bypass branch protection (today, the repository admin, through a logged pull request merge), and whether the identity export is complete and accurate, would be tested next.

## What went well

- **Rules decide, AI only drafts the explanation, and a person signs.** The outcome is reproducible, and the record explains itself.
- **Every finding cites the field it relied on, and every decision cites a design version.** An auditor can follow the file without the author present.
- **Tested before trusted:** a hand-written answer key, planted flaws, an independent blind test, and twelve fictional months.
- **Findings were fixed, not argued with.** Every reviewer finding has a fix and a test that would fail if it came back, and the overstated claims were reworded rather than defended.
- **The simulation earned its place by finding a real bug in the gate.**

## What we could do better

- Connect real sources: the identity provider, the API gateway and the MCP registry, so declared controls are checked against reality.
- Trigger the status check from events (the HR leaver process, identity-provider changes), not just from the weekly schedule.
- Move signatures from a YAML file to an approval system that authenticates the signer.
- Add an AI impact assessment and data-residency checks, and map the controls to a regulator's guideline line by line before claiming alignment.

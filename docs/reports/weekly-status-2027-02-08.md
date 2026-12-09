## AI agent inventory status: 2027-02-08

**8 of 12 live agents in good standing.** 4 out of compliance, 1 inventory issue(s) (shadow agents, unapproved agents running, scope drift).

**Proof linked for claimed controls (medium and high risk):** 0 of 78.

### Inventory against the identity provider

- **critical** Shadow agent: identity 'svc-sales-email-assistant' (Entra ID) is tagged as an AI agent but has no manifest, review or owner. _Owner: Identity Engineering_

### What each owner needs to do

Where the review can draft the fix, it opens a *Proposed fixes* issue for the agent; nothing changes until the team applies it.

**Collaboration Platform team**
- AG-12: Condition IAM-05 (delegated access) was due 2027-02-06 and is still open.
- AG-12: Condition MEM-01 (memory integrity) was due 2027-02-06 and is still open.

**Detection Engineering**
- AG-11: Condition IAM-02 (short-lived credentials) was due 2027-02-06 and is still open.

**GRC Engineering**
- AG-20: Condition OWN-03 (rate limits on changes) was due 2027-02-06 and is still open.

**Identity Engineering**
- Shadow agent: identity 'svc-sales-email-assistant' (Entra ID) is tagged as an AI agent but has no manifest, review or owner.

**Marketing Technology team**
- AG-15: New finding since approval, IAM-04: The agent's identity was last access-reviewed 103 days ago; policy requires every 90 days.

### Live agents

| Agent | Risk | State | Issues |
|---|---|---|---|
| AG-01 Policy Q&A assistant | low | In good standing | none |
| AG-03 Invoice triage agent | high | In good standing | warning: Access review due 2027-02-08. _(Finance Systems Engineering)_ |
| AG-05 Pull-request code reviewer | medium | In good standing | warning: Access review due 2027-02-16. _(Developer Platform team)_ |
| AG-07 Customer email responder | medium | In good standing | none |
| AG-09 Security questionnaire drafter | medium | In good standing | warning: Access review due 2027-02-10. _(GRC Engineering)_ |
| AG-10 Cloud cost optimizer | medium | In good standing | warning: Access review due 2027-02-18. _(Cloud Platform team)_ |
| AG-11 SOC alert triage agent | medium | Out of compliance | high: Condition IAM-02 (short-lived credentials) was due 2027-02-06 and is still open. _(Detection Engineering)_<br>warning: Access review due 2027-02-23. _(Detection Engineering)_ |
| AG-12 Meeting notes agent | medium | Out of compliance | high: Condition IAM-05 (delegated access) was due 2027-02-06 and is still open. _(Collaboration Platform team)_<br>high: Condition MEM-01 (memory integrity) was due 2027-02-06 and is still open. _(Collaboration Platform team)_ |
| AG-14 Treasury reconciliation agent | medium | In good standing | none |
| AG-15 Marketing content agent | medium | Out of compliance | high: New finding since approval, IAM-04: The agent's identity was last access-reviewed 103 days ago; policy requires every 90 days. _(Marketing Technology team)_ |
| AG-18 Access review assistant | medium | In good standing | warning: Access review due 2027-02-19. _(Identity Engineering)_ |
| AG-20 Audit evidence collector | medium | Out of compliance | high: Condition OWN-03 (rate limits on changes) was due 2027-02-06 and is still open. _(GRC Engineering)_<br>warning: Access review due 2027-02-24. _(GRC Engineering)_ |

Not approved (not live): AG-02, AG-04, AG-06, AG-08, AG-13, AG-16, AG-17, AG-19.

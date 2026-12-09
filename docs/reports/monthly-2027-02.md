# AI agent risk report: February 2027

_Acme Financial (fictional) · for the CEO and the executive committee · from 1 weekly status run, the last on 2027-02-08_

## In one minute

- **Overall: 🔴 Action needed.** 8 of 12 live AI agents are in good standing.
- 6 new problems found this month; 0 fixed since the last report.
- 1 decision needed from executives.

## Key risk indicators

| Indicator | This month | Last month | Target | Status | What it measures |
|---|---|---|---|---|---|
| Live agents in good standing | 8 of 12 | 12 of 12 | all | 🔴 Action needed | Signed, within their conditions and review dates |
| Rejected or unapproved agents running | 0 | 0 | 0 | 🟢 On target | An agent acting without a valid approval |
| Shadow agents and access drift | 1 | 0 | 0 | 🔴 Action needed | Found by comparing the inventory with the identity provider |
| Fixes past their due date | 4 | 0 | 0 | 🔴 Action needed | Conditions accepted at sign-off, not met |
| Re-reviews overdue | 0 | 0 | 0 | 🟢 On target | Agents past their review cycle |
| Control self-test | 144 of 144 | 144 of 144 | all caught | 🟢 On target | Known flaws planted each week; the review must catch every one |
| Claimed controls with proof linked | 0 of 78 (0%) | 0 of 74 | 100% by pilot day 60 | 🟠 Watch | Medium and high risk: a link to the configuration that proves each claimed control |

## Decisions needed

1. **Name an owner within 7 days or disable it.** Shadow agent: identity 'svc-sales-email-assistant' (Entra ID) is tagged as an AI agent but has no manifest, review or owner.

## Top risks and who owns them

| Agent | Problem | Owner | Open since |
|---|---|---|---|
| Inventory | Shadow agent: identity 'svc-sales-email-assistant' (Entra ID) is tagged as an AI agent but has no manifest, review or owner. | Identity Engineering | 2027-02-08 |
| AG-11 | Condition IAM-02 (short-lived credentials) was due 2027-02-06 and is still open. | Detection Engineering | 2027-02-08 |
| AG-12 | Condition IAM-05 (delegated access) was due 2027-02-06 and is still open. | Collaboration Platform team | 2027-02-08 |
| AG-12 | Condition MEM-01 (memory integrity) was due 2027-02-06 and is still open. | Collaboration Platform team | 2027-02-08 |
| AG-15 | New finding since approval, IAM-04: The agent's identity was last access-reviewed 103 days ago; policy requires every 90 days. | Marketing Technology team | 2027-02-08 |
| AG-20 | Condition OWN-03 (rate limits on changes) was due 2027-02-06 and is still open. | GRC Engineering | 2027-02-08 |

## What happened this month

- 2027-01-15: AG-20: signed off (approve with conditions) - LOG-02 closed: log retention raised to 400 days
- 2027-01-20: A sales team connects an email assistant without any review
- 2027-01-20: AG-14 access review completed
- 2027-01-25: AG-14: signed off (approve) - IAM-03 and IAM-04 closed: expiry date set, access reviewed
- 2027-01-28: AG-05: signed off (approve) - EXEC-01 closed: sandbox internet access removed
- 2027-01-30: AG-07: signed off (approve) - HUM-02 closed: customers told they are dealing with an AI
- 2027-02-01: AG-11: signed off (approve with conditions) - OWN-02 closed: kill switch added; the static secret (IAM-02) is still open
- 2027-02-03: AG-09: signed off (approve) - SUP-01 closed: MCP server pinned to a reviewed version
- 2027-02-08: 3 routine response(s) to the last report (access reviews, re-reviews, renewals)

## Trend

| Month | In good standing | Fixes past due | Inventory issues |
|---|---|---|---|
| 2026-12 | 12 of 12 | 0 | 0 |
| 2027-01 | 12 of 12 | 0 | 0 |
| 2027-02 | 8 of 12 | 4 | 1 |

## Is the control itself working?

- Weekly status ran 1 time this month. A watchdog raises an alarm if a week is missed.
- Self-test: 144 of 144 planted flaws caught.
- Every fix is drafted by rules and applied only by the owning team; none was applied by the tool.

_Targets are proposals for the risk committee to set. Status words carry the meaning; the colour only repeats it._

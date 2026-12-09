# AI agent risk report: March 2027

_Acme Financial (fictional) · for the CEO and the executive committee · from 1 weekly status run, the last on 2027-03-08_

## In one minute

- **Overall: 🟠 Watch.** 11 of 12 live AI agents are in good standing.
- 0 new problems found this month; 5 fixed since the last report.
- 1 decision needed from executives.

## Key risk indicators

| Indicator | This month | Last month | Target | Status | What it measures |
|---|---|---|---|---|---|
| Live agents in good standing | 11 of 12 | 8 of 12 | all | 🟠 Watch | Signed, within their conditions and review dates |
| Rejected or unapproved agents running | 0 | 0 | 0 | 🟢 On target | An agent acting without a valid approval |
| Shadow agents and access drift | 0 | 1 | 0 | 🟢 On target | Found by comparing the inventory with the identity provider |
| Fixes past their due date | 1 | 4 | 0 | 🟠 Watch | Conditions accepted at sign-off, not met |
| Re-reviews overdue | 0 | 0 | 0 | 🟢 On target | Agents past their review cycle |
| Control self-test | 144 of 144 | 144 of 144 | all caught | 🟢 On target | Known flaws planted each week; the review must catch every one |
| Claimed controls with proof linked | 0 of 80 (0%) | 0 of 78 | 100% by pilot day 60 | 🟠 Watch | Medium and high risk: a link to the configuration that proves each claimed control |

## Decisions needed

1. **Escalate AG-12 to its business owner:** Condition IAM-05 (delegated access) was due 2027-02-06 and is still open. Open since 2027-02-08 (technical owner: Collaboration Platform team). The owner sets a firm fix date or asks for a signed exception.

## Top risks and who owns them

| Agent | Problem | Owner | Open since |
|---|---|---|---|
| AG-12 | Condition IAM-05 (delegated access) was due 2027-02-06 and is still open. | Collaboration Platform team | 2027-02-08 |

## What happened this month

- 2027-02-12: Shadow agent disabled; the sales team is asked to submit it for review
- 2027-02-15: AG-12: signed off (approve with conditions) - MEM-01 closed, late: memory writes validated; delegated access (IAM-05) still open
- 2027-02-20: AG-20: signed off (approve) - OWN-03 closed, late: rate limits added
- 2027-03-01: AG-11: signed off (approve) - IAM-02 closed, late: static secret replaced with a workload identity
- 2027-03-08: 8 routine response(s) to the last report (access reviews, re-reviews, renewals)

**Fixed since the last report:** AG-11:condition_overdue:IAM-02, AG-12:condition_overdue:MEM-01, AG-15:new_finding:IAM-04, AG-20:condition_overdue:OWN-03, shadow_agent:svc-sales-email-assistant.

## Trend

| Month | In good standing | Fixes past due | Inventory issues |
|---|---|---|---|
| 2026-12 | 12 of 12 | 0 | 0 |
| 2027-01 | 12 of 12 | 0 | 0 |
| 2027-02 | 8 of 12 | 4 | 1 |
| 2027-03 | 11 of 12 | 1 | 0 |

## Is the control itself working?

- Weekly status ran 1 time this month. A watchdog raises an alarm if a week is missed.
- Self-test: 144 of 144 planted flaws caught.
- Every fix is drafted by rules and applied only by the owning team; none was applied by the tool.

_Targets are proposals for the risk committee to set. Status words carry the meaning; the colour only repeats it._

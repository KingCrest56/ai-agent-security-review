# AI agent risk report: November 2027

_Acme Financial (fictional) · for the CEO and the executive committee · from 1 weekly status run, the last on 2027-11-08_

## In one minute

- **Overall: 🟠 Watch.** 11 of 12 live AI agents are in good standing.
- 2 new problems found this month; 0 fixed since the last report.
- No decisions needed from executives this month.

## Key risk indicators

| Indicator | This month | Last month | Target | Status | What it measures |
|---|---|---|---|---|---|
| Live agents in good standing | 11 of 12 | 12 of 12 | all | 🟠 Watch | Signed, within their conditions and review dates |
| Rejected or unapproved agents running | 0 | 0 | 0 | 🟢 On target | An agent acting without a valid approval |
| Shadow agents and access drift | 0 | 0 | 0 | 🟢 On target | Found by comparing the inventory with the identity provider |
| Fixes past their due date | 0 | 0 | 0 | 🟢 On target | Conditions accepted at sign-off, not met |
| Re-reviews overdue | 0 | 0 | 0 | 🟢 On target | Agents past their review cycle |
| Control self-test | 144 of 144 | 144 of 144 | all caught | 🟢 On target | Known flaws planted each week; the review must catch every one |
| Claimed controls with proof linked | 0 of 80 (0%) | 0 of 80 | 100% by pilot day 60 | 🟠 Watch | Medium and high risk: a link to the configuration that proves each claimed control |

## Top risks and who owns them

| Agent | Problem | Owner | Open since |
|---|---|---|---|
| AG-15 | New finding since approval, IAM-04: The agent's identity was last access-reviewed 108 days ago; policy requires every 90 days. | Marketing Technology team | 2027-11-08 |
| AG-15 | New finding since approval, MOD-01: The model was last evaluated 371 days ago; policy requires every 365. | Marketing Technology team | 2027-11-08 |

## What happened this month

- 2027-11-08: 11 routine response(s) to the last report (access reviews, re-reviews, renewals)

## Trend

| Month | In good standing | Fixes past due | Inventory issues |
|---|---|---|---|
| 2027-06 | 11 of 12 | 0 | 0 |
| 2027-07 | 11 of 12 | 0 | 0 |
| 2027-08 | 11 of 12 | 0 | 0 |
| 2027-09 | 12 of 12 | 0 | 0 |
| 2027-10 | 12 of 12 | 0 | 0 |
| 2027-11 | 11 of 12 | 0 | 0 |

## Is the control itself working?

- Weekly status ran 1 time this month. A watchdog raises an alarm if a week is missed.
- Self-test: 144 of 144 planted flaws caught.
- Every fix is drafted by rules and applied only by the owning team; none was applied by the tool.

_Targets are proposals for the risk committee to set. Status words carry the meaning; the colour only repeats it._

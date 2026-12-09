# AI agent risk report: July 2027

_Acme Financial (fictional) · for the CEO and the executive committee · from 1 weekly status run, the last on 2027-07-08_

## In one minute

- **Overall: 🔴 Action needed.** 11 of 12 live AI agents are in good standing.
- 1 new problem found this month; 1 fixed since the last report.
- 1 decision needed from executives.

## Key risk indicators

| Indicator | This month | Last month | Target | Status | What it measures |
|---|---|---|---|---|---|
| Live agents in good standing | 11 of 12 | 11 of 12 | all | 🟠 Watch | Signed, within their conditions and review dates |
| Rejected or unapproved agents running | 1 | 0 | 0 | 🔴 Action needed | An agent acting without a valid approval |
| Shadow agents and access drift | 0 | 0 | 0 | 🟢 On target | Found by comparing the inventory with the identity provider |
| Fixes past their due date | 0 | 0 | 0 | 🟢 On target | Conditions accepted at sign-off, not met |
| Re-reviews overdue | 0 | 1 | 0 | 🟢 On target | Agents past their review cycle |
| Control self-test | 144 of 144 | 144 of 144 | all caught | 🟢 On target | Known flaws planted each week; the review must catch every one |
| Claimed controls with proof linked | 0 of 80 (0%) | 0 of 80 | 100% by pilot day 60 | 🟠 Watch | Medium and high risk: a link to the configuration that proves each claimed control |

## Decisions needed

1. **Stop AG-15 now**, or the CISO and Chief Risk Officer accept the risk in writing for a fixed period. Now fails review and must stop: IAM-03 The agent's identity expired on 2027-06-30 but the agent is still submitted for use.

## Top risks and who owns them

| Agent | Problem | Owner | Open since |
|---|---|---|---|
| AG-15 | Now fails review and must stop: IAM-03 The agent's identity expired on 2027-06-30 but the agent is still submitted for use. | Director, Marketing | 2027-07-08 |

## What happened this month

- 2027-07-08: 11 routine response(s) to the last report (access reviews, re-reviews, renewals)

**Fixed since the last report:** AG-15:rereview_overdue.

## Trend

| Month | In good standing | Fixes past due | Inventory issues |
|---|---|---|---|
| 2027-02 | 8 of 12 | 4 | 1 |
| 2027-03 | 11 of 12 | 1 | 0 |
| 2027-04 | 11 of 12 | 0 | 0 |
| 2027-05 | 12 of 12 | 0 | 2 |
| 2027-06 | 11 of 12 | 0 | 0 |
| 2027-07 | 11 of 12 | 0 | 0 |

## Is the control itself working?

- Weekly status ran 1 time this month. A watchdog raises an alarm if a week is missed.
- Self-test: 144 of 144 planted flaws caught.
- Every fix is drafted by rules and applied only by the owning team; none was applied by the tool.

_Targets are proposals for the risk committee to set. Status words carry the meaning; the colour only repeats it._

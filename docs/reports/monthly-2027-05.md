# AI agent risk report: May 2027

_Acme Financial (fictional) · for the CEO and the executive committee · from 1 weekly status run, the last on 2027-05-08_

## In one minute

- **Overall: 🔴 Action needed.** 12 of 12 live AI agents are in good standing.
- 2 new problems found this month; 1 fixed since the last report.
- 1 decision needed from executives.

## Key risk indicators

| Indicator | This month | Last month | Target | Status | What it measures |
|---|---|---|---|---|---|
| Live agents in good standing | 12 of 12 | 11 of 12 | all | 🟢 On target | Signed, within their conditions and review dates |
| Rejected or unapproved agents running | 1 | 1 | 0 | 🔴 Action needed | An agent acting without a valid approval |
| Shadow agents and access drift | 1 | 0 | 0 | 🔴 Action needed | Found by comparing the inventory with the identity provider |
| Fixes past their due date | 0 | 0 | 0 | 🟢 On target | Conditions accepted at sign-off, not met |
| Re-reviews overdue | 0 | 0 | 0 | 🟢 On target | Agents past their review cycle |
| Control self-test | 144 of 144 | 144 of 144 | all caught | 🟢 On target | Known flaws planted each week; the review must catch every one |
| Claimed controls with proof linked | 0 of 80 (0%) | 0 of 80 | 100% by pilot day 60 | 🟠 Watch | Medium and high risk: a link to the configuration that proves each claimed control |

## Decisions needed

1. **Stop AG-04 now**, or the CISO and Chief Risk Officer accept the risk in writing for a fixed period. AG-04 Payment release agent has a live identity 'svc-payment-release' but was never approved.

## Top risks and who owns them

| Agent | Problem | Owner | Open since |
|---|---|---|---|
| Inventory | Scope drift: AG-15 holds crm.contacts.export, which the approved design does not include. | Marketing Technology team | 2027-05-08 |
| Inventory | AG-04 Payment release agent has a live identity 'svc-payment-release' but was never approved. | Treasurer | 2027-05-08 |

## What happened this month

- 2027-04-10: Someone grants AG-15 extra CRM export access directly in the SaaS admin console
- 2027-04-15: AG-09: signed off (approve) - The Chief Risk Officer takes over AG-09 and signs a new decision
- 2027-05-05: The payment release agent (AG-04), rejected in December, is deployed anyway
- 2027-05-08: 4 routine response(s) to the last report (access reviews, re-reviews, renewals)

**Fixed since the last report:** AG-09:now_rejected.

## Trend

| Month | In good standing | Fixes past due | Inventory issues |
|---|---|---|---|
| 2026-12 | 12 of 12 | 0 | 0 |
| 2027-01 | 12 of 12 | 0 | 0 |
| 2027-02 | 8 of 12 | 4 | 1 |
| 2027-03 | 11 of 12 | 1 | 0 |
| 2027-04 | 11 of 12 | 0 | 0 |
| 2027-05 | 12 of 12 | 0 | 2 |

## Is the control itself working?

- Weekly status ran 1 time this month. A watchdog raises an alarm if a week is missed.
- Self-test: 144 of 144 planted flaws caught.
- Every fix is drafted by rules and applied only by the owning team; none was applied by the tool.

_Targets are proposals for the risk committee to set. Status words carry the meaning; the colour only repeats it._

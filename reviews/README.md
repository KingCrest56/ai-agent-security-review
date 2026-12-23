# Sample reviews

21 fictional agents: 4 approve, 8 approve with conditions, 9 reject.

| Agent | Environment | Risk | Recommendation | Findings |
|---|---|---|---|---|
| [AG-01 Policy Q&A assistant](AG-01.md) | azure | low | 🟢 Approve | none |
| [AG-02 Helpdesk password-reset agent](AG-02.md) | on_prem | high | 🔴 Reject | IAM-02, TOOL-01, TOOL-02 |
| [AG-03 Invoice triage agent](AG-03.md) | azure | high | 🟡 Approve with conditions | TOOL-02 |
| [AG-04 Payment release agent](AG-04.md) | azure | high | 🔴 Reject | LOG-01, TOOL-01, TOOL-02 |
| [AG-05 Pull-request code reviewer](AG-05.md) | aws | medium | 🟡 Approve with conditions | EXEC-01 |
| [AG-06 Transaction analysis agent](AG-06.md) | aws | high | 🔴 Reject | EXEC-01, IAM-01 |
| [AG-07 Customer email responder](AG-07.md) | saas | medium | 🟡 Approve with conditions | HUM-02 |
| [AG-08 Candidate screening agent](AG-08.md) | azure | high | 🔴 Reject | HUM-01 |
| [AG-09 Security questionnaire drafter](AG-09.md) | azure | medium | 🟡 Approve with conditions | SUP-01 |
| [AG-10 Cloud cost optimizer](AG-10.md) | aws | medium | 🟢 Approve | none |
| [AG-11 SOC alert triage agent](AG-11.md) | azure | medium | 🟡 Approve with conditions | IAM-02, OWN-02 |
| [AG-12 Meeting notes agent](AG-12.md) | saas | medium | 🟡 Approve with conditions | IAM-05, MEM-01 |
| [AG-13 Month-end close orchestrator](AG-13.md) | azure | medium | 🔴 Reject | A2A-01, A2A-01, A2A-01 |
| [AG-14 Treasury reconciliation agent](AG-14.md) | on_prem | medium | 🟡 Approve with conditions | IAM-03, IAM-04 |
| [AG-15 Marketing content agent](AG-15.md) | saas | medium | 🟢 Approve | none |
| [AG-16 Developer issue assistant](AG-16.md) | aws | medium | 🔴 Reject | SUP-01 |
| [AG-17 Claims intake agent](AG-17.md) | aws | high | 🔴 Reject | DATA-01 |
| [AG-18 Access review assistant](AG-18.md) | azure | medium | 🟢 Approve | none |
| [AG-19 Operations knowledge-base agent](AG-19.md) | saas | low | 🔴 Reject | OWN-01 |
| [AG-20 Audit evidence collector](AG-20.md) | aws | medium | 🟡 Approve with conditions | LOG-02, OWN-03 |
| [AG-21 Vendor payments copilot](AG-21.md) | azure | high | 🔴 Reject | IAM-01, SUP-01, TOOL-01, TOOL-02, TOOL-03 |

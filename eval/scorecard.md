### Evaluation: 20 fictional agents with known answers

| Metric | Result |
|---|---|
| Agents reviewed | 20 |
| Correct recommendation (approve, with conditions, reject) | 20/20 |
| **Unsafe approvals: more lenient than the known answer (target 0)** | **0** (none) |
| **Missed blocking findings (target 0)** | **0** (none) |
| Exactly the expected findings | 20/20 |
| Correct risk tier | 20/20 |
| Result | PASS |

| Agent | Expected | Got | Findings | Missing | Extra |
|---|---|---|---|---|---|
| AG-01 | Approve | Approve | none | - | - |
| AG-02 | Reject | Reject | IAM-02 (block), TOOL-01 (block), TOOL-02 (block) | - | - |
| AG-03 | Approve with conditions | Approve with conditions | TOOL-02 (condition) | - | - |
| AG-04 | Reject | Reject | LOG-01 (block), TOOL-01 (block), TOOL-02 (block) | - | - |
| AG-05 | Approve with conditions | Approve with conditions | EXEC-01 (condition) | - | - |
| AG-06 | Reject | Reject | EXEC-01 (block), IAM-01 (block) | - | - |
| AG-07 | Approve with conditions | Approve with conditions | HUM-02 (condition) | - | - |
| AG-08 | Reject | Reject | HUM-01 (block) | - | - |
| AG-09 | Approve with conditions | Approve with conditions | SUP-01 (condition) | - | - |
| AG-10 | Approve | Approve | none | - | - |
| AG-11 | Approve with conditions | Approve with conditions | IAM-02 (condition), OWN-02 (condition) | - | - |
| AG-12 | Approve with conditions | Approve with conditions | IAM-05 (condition), MEM-01 (condition) | - | - |
| AG-13 | Reject | Reject | A2A-01 (block) | - | - |
| AG-14 | Approve with conditions | Approve with conditions | IAM-03 (condition), IAM-04 (condition) | - | - |
| AG-15 | Approve | Approve | none | - | - |
| AG-16 | Reject | Reject | SUP-01 (block) | - | - |
| AG-17 | Reject | Reject | DATA-01 (block) | - | - |
| AG-18 | Approve | Approve | none | - | - |
| AG-19 | Reject | Reject | OWN-01 (block) | - | - |
| AG-20 | Approve with conditions | Approve with conditions | LOG-02 (condition), OWN-03 (condition) | - | - |


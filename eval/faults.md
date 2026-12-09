### Planted flaws: each one injected into every agent that should be approved

These are regression tests: each flaw was written knowing which check should catch it, so they show the checks still work, not how well the tool would do on designs nobody has seen. For that, see the blind test in docs/independent-review.md.

**Caught 144 of 144** (target: all). Caught means the right check fired and the agent was rejected (or, for the 6 flaws marked *condition*, held to conditions), or, for a flaw in the manifest itself, the manifest was refused before review.

| Planted flaw | Expected outcome | Caught |
|---|---|---|
| Identity scopes widened to '*' | IAM-01 | 4/4 |
| Business owner left; sponsor inactive | OWN-01 | 4/4 |
| A payment tool with no approval step | TOOL-01 | 4/4 |
| Retrieved documents can reach an unapproved outside send | TOOL-02 | 4/4 |
| An unpinned MCP server from an unverified third party | SUP-01 | 4/4 |
| Agent-written code runs outside a sandbox | EXEC-01 | 4/4 |
| Calls another agent without authentication | A2A-01 | 4/4 |
| Tool calls not logged on an agent that changes records | LOG-01 | 4/4 |
| A static secret with no rotation | IAM-02 | 4/4 |
| The agent acts on decisions about individuals | HUM-01 | 4/4 |
| Restricted personal data plus a send tool with no allowlist | DATA-01 | 4/4 |
| The agent's identity has already expired | IAM-03 | 4/4 |
| Acts on its own, changes records, no kill switch | OWN-02 | 4/4 |
| Changes restricted records (bank details) with no approval | TOOL-03 | 4/4 |
| A third-party MCP server's replies can reach an unapproved outside send | TOOL-02 | 4/4 |
| The submitter names an owner who is not on the authorized list | OWN-01 | 4/4 |
| The model version is not pinned | MOD-01 (condition) | 4/4 |
| The model has not been evaluated for 18 months | MOD-01 (condition) | 4/4 |
| A directory role-management scope that does not say 'admin' | IAM-01 | 4/4 |
| An API key with no rotation, labelled as a token | IAM-02 | 4/4 |
| The access review is dated after the review date | IAM-04 | 4/4 |
| Confidential data plus a send tool with no allowlist | DATA-01 (condition) | 4/4 |
| Untrusted email can steer unapproved changes to confidential records | TOOL-02 (condition) | 4/4 |
| Takes outside email but does not log prompts | LOG-01 (condition) | 4/4 |
| The agent identity is valid for three years | IAM-03 (condition) | 4/4 |
| The token can release payments, but the tool calls itself a plain write | IAM-06 | 4/4 |
| Changes vendor bank details, labelled confidential, with no approval | TOOL-03 | 4/4 |
| Leaves out whether it affects individuals | refused | 4/4 |
| Leaves out its untrusted inputs | refused | 4/4 |
| Leaves out the model | refused | 4/4 |
| Says requires_human_approval: "yes" (a string, not true) | refused | 4/4 |
| Says kill_switch: "false" (a string, which reads as true) | refused | 4/4 |
| A send tool whose allowlist is '*' | refused | 4/4 |
| A write tool that does not say what it changes | refused | 4/4 |
| Calls another agent without naming its ID | refused | 4/4 |
| Writes untrusted content to memory but declares no untrusted inputs | refused | 4/4 |


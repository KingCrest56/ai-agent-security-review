### Planted flaws: each one injected into every agent that should be approved

**Caught 72 of 72** (target: all). Caught means the right check fired and the agent was rejected (or, for the two model faults, held to conditions).

| Planted flaw | Expected check | Caught |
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
| The model version is not pinned | MOD-01 | 4/4 |
| The model has not been evaluated for 18 months | MOD-01 | 4/4 |


# Checks

Every check reads the manifest and cites the fields it relied on. `block` means reject until fixed; `condition` means go live only once the owner accepts it.

| ID | Check | Required | OWASP Agentic Top 10 | STRIDE | NIST AI RMF | ISO/IEC 42001 Annex A |
|---|---|---|---|---|---|---|
| OWN-01 | Accountable owner | An active business owner who accepts the risk, and a technical owner who carries out fixes. | ASI10 Rogue Agents | Repudiation | GOVERN | A.3 |
| OWN-02 | Kill switch | A tested way to stop the agent within minutes, owned by a named team. | ASI08 Cascading Failures, ASI10 Rogue Agents | Denial of service | MANAGE | A.6 |
| OWN-03 | Rate limits on changes | Limits on how often the agent can call tools that change things. | ASI08 Cascading Failures | Denial of service, Tampering | MANAGE | A.6 |
| IAM-01 | Least-privilege identity | Scopes named for the agent's job, with no wildcards or standing admin rights. | ASI03 Identity and Privilege Abuse | Elevation of privilege | MANAGE | A.9 |
| IAM-02 | Short-lived credentials | A workload identity or short-lived tokens; any static secret rotated within policy. | ASI03 Identity and Privilege Abuse | Spoofing | MANAGE | A.6 |
| IAM-03 | Identity expiry | An expiry date on the agent's identity, within the policy's maximum lifetime, renewed only through review. | ASI03 Identity and Privilege Abuse, ASI10 Rogue Agents | Elevation of privilege | GOVERN | A.6 |
| IAM-04 | Access review | The agent's access reviewed on the same cycle as any other account, with a real (not future) review date. | ASI03 Identity and Privilege Abuse | Elevation of privilege | GOVERN | A.6 |
| IAM-05 | Delegated access | An agent identity of its own, or a person confirming each delegated action. | ASI03 Identity and Privilege Abuse, ASI09 Human-Agent Trust Exploitation | Spoofing, Repudiation | MANAGE | A.9 |
| IAM-06 | Identity matches declared tools | Every high-impact capability the agent's token grants is declared as a tool, with its approval step. | ASI03 Identity and Privilege Abuse, ASI02 Tool Misuse and Exploitation | Elevation of privilege | MAP, MANAGE | A.6, A.9 |
| TOOL-01 | Human approval for high-impact actions | A person approves each payment, deletion, outside send or access change. | ASI02 Tool Misuse and Exploitation | Tampering | MANAGE | A.9 |
| TOOL-03 | Approval for changes to restricted records | A person approves each change the agent makes to restricted records, such as bank details. What is restricted comes from the data catalogue (policy.yaml), not from the manifest's label. | ASI02 Tool Misuse and Exploitation | Tampering | MANAGE | A.7 |
| TOOL-02 | No path from untrusted content to unapproved action | Untrusted content treated as data, never instructions, and kept away from unapproved high-impact tools, including those of any agent it calls. | ASI01 Agent Goal Hijack, ASI02 Tool Misuse and Exploitation | Tampering, Spoofing | MAP, MANAGE | A.6 |
| DATA-01 | No open exfiltration path | Restricted, personal or confidential data only leaves through allowlisted destinations. | ASI02 Tool Misuse and Exploitation | Information disclosure | MAP, MANAGE | A.7 |
| MEM-01 | Memory integrity | Long-term memory written only from trusted sources, or validated before it is kept. | ASI06 Memory & Context Poisoning | Tampering | MEASURE | A.7 |
| SUP-01 | Trusted tool supply chain | MCP servers and tools from verified publishers, pinned to reviewed versions. | ASI04 Agentic Supply Chain Vulnerabilities | Tampering | GOVERN, MAP | A.10 |
| EXEC-01 | Contained code execution | Agent-written code runs only in a sandbox with no internet access. | ASI05 Unexpected Code Execution (RCE) | Elevation of privilege | MANAGE | A.6 |
| A2A-01 | Authenticated agent-to-agent calls | Every call between agents authenticated and authorized. | ASI07 Insecure Inter-Agent Communication | Spoofing, Tampering | MANAGE | A.6 |
| HUM-01 | People decide about people | Decisions about individuals made by a person; the agent suggests only. | ASI09 Human-Agent Trust Exploitation | Repudiation | MAP, GOVERN | A.5, A.9 |
| HUM-02 | AI disclosure | Customers told they are dealing with an AI agent. | ASI09 Human-Agent Trust Exploitation | Spoofing | GOVERN | A.8 |
| MOD-01 | Model identified, pinned and evaluated | The model behind the agent named, pinned to a version, and evaluated for this use at least yearly: the minimum for a model inventory. |  | Tampering | MEASURE, GOVERN | A.6 |
| LOG-01 | Tool-call logging | Every tool call logged with its inputs, outcome and any approval; prompts logged too where outside content can reach the agent. | ASI10 Rogue Agents | Repudiation | MEASURE | A.6 |
| LOG-02 | Log retention | Logs kept for the period policy requires. | ASI10 Rogue Agents | Repudiation | MEASURE | A.6 |

OWASP Agentic Top 10 coverage: 10 of 10 (ASI01, ASI02, ASI03, ASI04, ASI05, ASI06, ASI07, ASI08, ASI09, ASI10).


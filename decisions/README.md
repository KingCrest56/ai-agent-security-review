# Decisions

When a review recommends **approve with conditions**, the agent may go live only after its accountable business owner records a decision here, one file per agent:

```yaml
agent: AG-03
manifest_sha: 6e8f0df61f24        # the exact version of the design being approved
decision: approve_with_conditions
decided_by: Director, Accounts Payable   # must be the owner named in the manifest
decided_on: 2026-12-08
conditions_accepted: [TOOL-02]           # every condition in the review
```

The pull-request check refuses a decision that names a different owner, leaves out a condition, or was made on an earlier version of the manifest. A **reject** cannot be signed off: the design has to change.

The two files here are synthetic examples.

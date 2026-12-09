# Signed exceptions

An exception gives a team more time to meet a **condition** (never a blocking finding). It is
signed by a risk approver from [owners.yaml](../owners.yaml), lasts at most `max_exception_days`
from its last signature (policy.yaml), and lapses on its own. Start one with the
"Ask for an exception" issue form; the file it produces looks like this:

```yaml
agent: AG-11
check: IAM-02
reason: The vendor's platform supports workload identity only from its March release.
compensating_control: Secret rotated every 30 days and stored in the vault; alerts on any use outside the agent's host.
approvals:
  - {role: CISO, date: 2027-01-05}
  - {role: "Head of IT Service Management", date: 2027-01-05}
expires: 2027-03-31
```

While an exception is in force, the weekly status shows the overdue condition as a warning and
lists the exception; when it ends, the failure comes back. There are none in force today.

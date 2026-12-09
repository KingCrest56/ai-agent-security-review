"""Export the fictional year's monthly report numbers (scenario B) as JSON for a dashboard.

Writes three files to the folder given (default: build/report-data):
  kris.json       one row per monthly report: the key risk indicators
  risks.json      the top open problems in each month, with owners
  decisions.json  the decisions each month's report asks executives for
  events.json     what happened in each month

Each file is {"rows": [...], "meta": [...]}, and the meta carries this script's own text, so the
numbers can be traced and re-run. Run from the repository root:
  python scripts/export_report_data.py build/report-data
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from agentreview import evaluate as ev  # noqa: E402
from agentreview import execreport  # noqa: E402
from agentreview import manifest as mf  # noqa: E402
from agentreview import policy as pol  # noqa: E402
from agentreview import simulate as sim  # noqa: E402
from agentreview import status as st  # noqa: E402


def main(out: Path) -> None:
    policy = pol.load()
    manifests = mf.load_dir(ROOT / "agents")
    timeline = yaml.safe_load((ROOT / "simulation" / "timeline.yaml").read_text(encoding="utf-8"))
    months, world = sim.scenario(timeline, manifests, st.load_decisions(ROOT / "decisions"),
                                 st.read_export(ROOT / "inventory" / "identity_export.csv"), policy, act=True)
    results = ev.inject_faults(manifests, policy)
    self_test = [sum(r.caught for r in results), len(results)]
    history = []
    for mo in months:
        snap = st.snapshot(mo.report)
        snap["self_test"] = self_test
        history.append(snap)
    kris, risks, decisions, events = [], [], [], []
    for i, snap in enumerate(history):
        month = snap["as_of"][:7]
        prev = history[i - 1] if i else None
        ks = {k.name: k for k in execreport.kris(snap, prev)}
        overall = max((k.status for k in ks.values()), key=lambda s: execreport.RANK[s])
        new = set(snap["problems"]) - set(prev["problems"] if prev else [])
        fixed = set(prev["problems"] if prev else []) - set(snap["problems"])
        first_seen: dict[str, str] = {}
        for s in history[: i + 1]:
            for k in s["problems"]:
                first_seen.setdefault(k, s["as_of"])
            for k in list(first_seen):
                if k not in s["problems"]:
                    first_seen.pop(k)
        asks = execreport._decisions(snap, {k: v for k, v in first_seen.items() if v < snap["as_of"]})
        count = lambda section, *kinds: sum(snap.get(section, {}).get(k, 0) for k in kinds)  # noqa: E731
        kris.append({
            "month": month, "report_date": snap["as_of"], "live": snap["live"], "good": snap["good"],
            "running_unapproved": count("agent_issues", "now_rejected")
            + count("inventory_issues", "unapproved_running", "decommissioned_running"),
            "shadow_or_drift": count("inventory_issues", "shadow_agent", "scope_drift"),
            "fixes_past_due": count("agent_issues", "condition_overdue"),
            "rereviews_overdue": count("agent_issues", "rereview_overdue"),
            "self_test_caught": self_test[0], "self_test_total": self_test[1],
            "proof_linked": snap["evidence"][0], "claims_made": snap["evidence"][1],
            "new_problems": len(new), "fixed_since_last": len(fixed), "decisions_needed": len(asks),
            "overall": overall,
        })
        for issue in sorted(snap["issues"], key=lambda x: (x["severity"] != "critical", x["agent"], x["kind"])):
            key = f"{issue['agent']}:{issue['kind']}" if issue["agent"] else issue["kind"]
            risks.append({"month": month, "agent": issue["agent"] or "Inventory", "problem": issue["text"],
                          "owner": issue["owner"] or "Unassigned", "severity": issue["severity"],
                          "open_since": first_seen.get(key, snap["as_of"])})
        for n, text in enumerate(asks, 1):
            decisions.append({"month": month, "n": n, "decision": text.replace("**", "")})
        if prev:
            lo, hi = prev["as_of"], snap["as_of"]
            for d, t in sorted(world.log):
                if lo < d.isoformat() <= hi and "routine response" not in t:
                    events.append({"month": month, "date": d.isoformat(), "event": t})
    code = Path(__file__).read_text(encoding="utf-8")
    meta = [{"label": "export_report_data.py", "value": code, "type": "code", "lang": "python"},
            {"label": "Input", "value": "simulation/timeline.yaml, scenario B (the monthly report is acted on)"},
            {"label": "Repository", "value": "github.com/KingCrest56/ai-agent-security-review"}]
    out.mkdir(parents=True, exist_ok=True)
    for name, rows in (("kris", kris), ("risks", risks), ("decisions", decisions), ("events", events)):
        (out / f"{name}.json").write_text(json.dumps({"rows": rows, "meta": meta}, indent=1), encoding="utf-8")
    print(f"Wrote {len(kris)} months, {len(risks)} risks, {len(decisions)} decisions, {len(events)} events to {out}")


if __name__ == "__main__":
    main(Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "build" / "report-data")

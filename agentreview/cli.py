"""agentreview command line.

    agentreview review                     # review every agent in agents/, write reviews/
    agentreview eval                       # 20 agents vs known answers; fails on any unsafe approval
    agentreview faults                     # plant known flaws; fails if any is missed
    agentreview gate --base origin/main    # pull-request check: changed agents only
    agentreview checks                     # the check catalogue
"""

from __future__ import annotations

import argparse
import datetime as dt
import subprocess
import sys
from pathlib import Path

from . import evaluate as ev
from . import manifest as mf
from . import policy as pol
from . import report
from .decision import load_decision, gate as gate_decision

ROOT = Path(__file__).resolve().parent.parent


def _date(s: str) -> dt.date:
    return dt.date.fromisoformat(s)


def _drafter(name: str | None):
    if name == "claude":
        from .summary import ClaudeSummarizer
        return ClaudeSummarizer()
    return None


def cmd_review(args) -> int:
    policy = pol.load(args.policy)
    paths = [Path(p) for p in args.paths] or sorted(Path(args.agents).glob("*.yaml"))
    manifests = [mf.load(p) for p in paths]
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    drafter = _drafter(args.summarizer)
    reviews = []
    for m in manifests:
        r = ev.review(m, policy, args.as_of, drafter)
        reviews.append(r)
        (out / f"{m.id}.md").write_text(report.decision_record(r, policy.organization), encoding="utf-8")
        (out / f"{m.id}.json").write_text(report.record_json(r), encoding="utf-8")
        print(f"{m.id:6} {report.LABEL[r.recommendation]:24} {r.tier:6} "
              f"{', '.join(f.id for f in r.findings) or 'no findings'}")
    if not args.paths:
        (out / "README.md").write_text(report.index(reviews), encoding="utf-8")
    print(f"Wrote {len(reviews)} decision record(s) to {out}/")
    return 0


def cmd_eval(args) -> int:
    card = ev.evaluate(mf.load_dir(args.agents), pol.load(args.policy), args.as_of)
    print(ev.scorecard(card))
    return 0 if card.passed else 1


def cmd_faults(args) -> int:
    results = ev.inject_faults(mf.load_dir(args.agents), pol.load(args.policy), args.as_of)
    print(ev.fault_scorecard(results))
    return 0 if all(r.caught for r in results) else 1


def changed_files(base: str) -> list[str]:
    out = subprocess.run(["git", "diff", "--name-only", f"{base}...HEAD", "--", "agents", "decisions"],
                         capture_output=True, text=True, check=True).stdout
    return [line for line in out.splitlines() if line.strip()]


def cmd_gate(args) -> int:
    policy = pol.load(args.policy)
    files = args.files or changed_files(args.base)
    by_id = {m.id: m for m in mf.load_dir(args.agents)}
    ids = set()
    for f in files:
        p = Path(f)
        if p.parts and p.parts[0] == "decisions":
            ids.add(p.stem)
        elif p.suffix == ".yaml" and p.exists():
            ids.add(mf.load(p).id)
    results = []
    for agent_id in sorted(ids):
        if agent_id not in by_id:
            continue  # the agent was removed; nothing to review
        r = ev.review(by_id[agent_id], policy, args.as_of, _drafter(args.summarizer))
        decision_path = Path(args.decisions) / f"{agent_id}.yaml"
        recorded = load_decision(decision_path) if decision_path.exists() else None
        ok, why = gate_decision(r, recorded, args.as_of)
        results.append((r, ok, why))
    if not results:
        print("No agent manifests changed.")
        return 0
    comment = report.pr_comment(results)
    if args.comment:
        Path(args.comment).write_text(comment, encoding="utf-8")
    print(comment)
    return 0 if all(ok for _, ok, _ in results) else 1


def cmd_status(args) -> int:
    from . import status as st
    export = st.read_export(args.export) if args.export and Path(args.export).exists() else None
    rep = st.build(mf.load_dir(args.agents), st.load_decisions(args.decisions), export, pol.load(args.policy),
                   args.as_of)
    text = st.markdown(rep)
    if args.out:
        Path(args.out).write_text(text, encoding="utf-8")
    print(text)
    return 0 if rep.clean else 1


def cmd_simulate(args) -> int:
    from . import simulate as sim
    text = sim.run(Path(args.timeline), mf.load_dir(args.agents), Path(args.decisions), Path(args.export),
                   pol.load(args.policy))
    if args.out:
        Path(args.out).write_text(text, encoding="utf-8")
    print(text)
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="agentreview", description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="command", required=True)

    def common(p, default_as_of):
        p.add_argument("--agents", default=str(ROOT / "agents"), help="Folder of agent manifests")
        p.add_argument("--policy", default=str(pol.DEFAULT_POLICY), help="Review policy (policy.yaml)")
        p.add_argument("--as-of", type=_date, default=default_as_of, help="Review date, YYYY-MM-DD")

    r = sub.add_parser("review", help="Review agents and write decision records")
    common(r, dt.date.today())
    r.add_argument("paths", nargs="*", help="Specific manifests (default: every file in --agents)")
    r.add_argument("--out", default=str(ROOT / "reviews"))
    r.add_argument("--summarizer", choices=["template", "claude"], default="template")

    e = sub.add_parser("eval", help="Score the review against 20 known answers")
    common(e, ev.AS_OF)
    f = sub.add_parser("faults", help="Plant known flaws and confirm each is caught")
    common(f, ev.AS_OF)

    g = sub.add_parser("gate", help="Pull-request check for changed agents")
    common(g, dt.date.today())
    g.add_argument("--base", default="origin/main", help="Compare against this git ref")
    g.add_argument("--decisions", default="decisions", help="Folder of signed decisions")
    g.add_argument("--files", nargs="*", help="Changed files (default: from git diff)")
    g.add_argument("--comment", help="Write the pull-request comment here")
    g.add_argument("--summarizer", choices=["template", "claude"], default="template")

    s = sub.add_parser("status", help="Is every live agent still approved? Lifecycle and inventory report")
    common(s, dt.date.today())
    s.add_argument("--decisions", default=str(ROOT / "decisions"))
    s.add_argument("--export", default=str(ROOT / "inventory" / "identity_export.csv"),
                   help="Identity provider export of identities tagged as AI agents")
    s.add_argument("--out", help="Also write the report here")

    sm = sub.add_parser("simulate", help="Run the inventory through a fictional timeline, month by month")
    common(sm, ev.AS_OF)
    sm.add_argument("--timeline", default=str(ROOT / "simulation" / "timeline.yaml"))
    sm.add_argument("--decisions", default=str(ROOT / "decisions"))
    sm.add_argument("--export", default=str(ROOT / "inventory" / "identity_export.csv"))
    sm.add_argument("--out")

    sub.add_parser("checks", help="Print the check catalogue")

    args = parser.parse_args(argv)
    try:
        if args.command == "review":
            return cmd_review(args)
        if args.command == "eval":
            return cmd_eval(args)
        if args.command == "faults":
            return cmd_faults(args)
        if args.command == "gate":
            return cmd_gate(args)
        if args.command == "status":
            return cmd_status(args)
        if args.command == "simulate":
            return cmd_simulate(args)
        print(report.checks_catalog())
        return 0
    except mf.ManifestError as exc:
        print(exc, file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())

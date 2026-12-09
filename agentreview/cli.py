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
    # Load the whole inventory so agent-to-agent calls are reviewed with what the called agent can do.
    manifests = mf.load_dir(args.agents)
    if args.paths:
        wanted = {Path(p).resolve() for p in args.paths}
        manifests = [m for m in manifests if Path(m.path).resolve() in wanted] or [mf.load(p) for p in args.paths]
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


# Changes to these re-review every agent: they change how all agents are judged.
POLICY_FILES = ("policy.yaml", "owners.yaml")
CODE_PATHS = ("agentreview/", ".github/", "pyproject.toml")


def changed_files(base: str) -> list[tuple[str, str]]:
    """(status, path) for every file the pull request changes. Renames count as a removal and an addition."""
    out = subprocess.run(["git", "diff", "--name-status", "--no-renames", f"{base}...HEAD"],
                         capture_output=True, text=True, check=True).stdout
    return [tuple(line.split("\t", 1)) for line in out.splitlines() if "\t" in line]


def _base_manifest(base: str, path: str) -> dict | None:
    import yaml
    out = subprocess.run(["git", "show", f"{base}:{path}"], capture_output=True, text=True)
    try:
        raw = yaml.safe_load(out.stdout) if out.returncode == 0 else None
    except yaml.YAMLError:
        return None
    return raw if isinstance(raw, dict) else None


def cmd_gate(args) -> int:
    from .decision import decommission_gate
    policy = pol.load(args.policy)
    changes = [("M", f) for f in args.files] if args.files else changed_files(args.base)
    by_id = {m.id: m for m in mf.load_dir(args.agents)}
    ids, removed, notices, blocked = set(), {}, [], False
    policy_changed = code_changed = False
    for status, f in changes:
        p = Path(f)
        top = p.parts[0] if p.parts else ""
        if f in POLICY_FILES:
            policy_changed = True
        elif any(f == c or f.startswith(c) for c in CODE_PATHS):
            code_changed = True
        elif top == "agents" and p.suffix in (".yaml", ".yml"):
            if status.startswith("D"):
                raw = _base_manifest(args.base, f) or {}
                if raw.get("id") and str(raw["id"]) not in by_id:
                    removed[str(raw["id"])] = raw
            elif p.exists():
                ids.add(mf.load(p).id)
        elif top == "decisions" and p.suffix in (".yaml", ".yml"):
            ids.add(p.stem)
    if policy_changed or code_changed:
        ids |= set(by_id)
        notices.append("This pull request changes " + " and ".join(
            x for x, on in (("the review policy or owner list", policy_changed), ("the review code", code_changed))
            if on) + ", so every agent was re-reviewed. The review ran with the base branch's code and policy; "
            "a code owner must approve the change itself.")
    if policy_changed:
        try:
            proposed = pol.load(args.proposed_policy)
        except Exception as e:  # noqa: BLE001 - any failure to load the proposed policy blocks it
            blocked = True
            notices.append(f"⛔ The proposed policy cannot be relied on: {report.md_safe(e)}")
        else:
            lost = []
            for agent_id, m in sorted(by_id.items()):
                path = Path(args.decisions) / f"{agent_id}.yaml"
                if not path.exists():
                    continue
                ok, _ = gate_decision(ev.review(m, proposed, args.as_of), load_decision(path), args.as_of)
                if not ok:
                    lost.append(agent_id)
            notices.append("Under the proposed policy, " + (
                f"{len(lost)} signed agent(s) would no longer be covered by their sign-off and must be re-reviewed "
                f"after merge: {', '.join(lost)}." if lost else "every signed agent stays covered."))
    results = []
    for agent_id in sorted(ids):
        if agent_id not in by_id:
            continue  # a decision for an agent that is being removed is checked below
        r = ev.review(by_id[agent_id], policy, args.as_of, _drafter(args.summarizer))
        decision_path = Path(args.decisions) / f"{agent_id}.yaml"
        recorded = load_decision(decision_path) if decision_path.exists() else None
        ok, why = gate_decision(r, recorded, args.as_of)
        results.append((r, ok, why))
    removals = []
    for agent_id, raw in sorted(removed.items()):
        decision_path = Path(args.decisions) / f"{agent_id}.yaml"
        recorded = load_decision(decision_path) if decision_path.exists() else None
        ok, why = decommission_gate(agent_id, raw, recorded, args.as_of)
        removals.append((agent_id, str(raw.get("name", "")), ok, why))
    if not results and not removals and not notices:
        print("No agent manifests, decisions or review controls changed.")
        return 0
    comment = report.pr_comment(results, removals, notices, blocked)
    if args.comment:
        Path(args.comment).write_text(comment, encoding="utf-8")
    if args.record:
        import json
        Path(args.record).write_text(json.dumps(
            {"as_of": args.as_of.isoformat(), "policy_sha": policy.sha,
             "agents": [json.loads(report.record_json(r)) | {"may_go_live": ok, "why": why} for r, ok, why in results],
             "removals": [{"agent": i, "may_remove": ok, "why": why} for i, _, ok, why in removals],
             "notices": notices}, indent=2, default=str), encoding="utf-8")
    print(comment)
    return 0 if all(ok for _, ok, _ in results) and all(ok for *_, ok, _ in removals) and not blocked else 1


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
    g.add_argument("--proposed-policy", default="policy.yaml",
                   help="The pull request's policy, checked (never used) when it changes")
    g.add_argument("--record", help="Write the machine-readable review record here (kept as evidence)")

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

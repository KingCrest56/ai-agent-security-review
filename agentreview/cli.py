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
import re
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


def _rel(path: str) -> str:
    """A manifest's path relative to the repository, as git and pull-request comments name it."""
    p = Path(path)
    try:
        return p.resolve().relative_to(Path.cwd().resolve()).as_posix()
    except ValueError:
        return p.as_posix()


def _commentable_lines(base: str, path: str) -> set[int]:
    """Lines of the pull request's version of a file that a review comment can be placed on."""
    out = subprocess.run(["git", "diff", "--unified=3", f"{base}...HEAD", "--", path],
                         capture_output=True, text=True).stdout
    lines: set[int] = set()
    for m in re.finditer(r"^@@ -\d+(?:,\d+)? \+(\d+)(?:,(\d+))? @@", out, re.M):
        start, count = int(m.group(1)), int(m.group(2) or 1)
        lines |= set(range(start, start + count))
    return lines


def cmd_gate(args) -> int:
    from .decision import decommission_gate
    policy = pol.load(args.policy)
    changes = [("M", f) for f in args.files] if args.files else changed_files(args.base)
    by_id = {m.id: m for m in mf.load_dir(args.agents)}
    ids, removed, notices, blocked = set(), {}, [], False
    edited = set()  # agents whose manifest this pull request changes: only these get fix suggestions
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
                edited.add(mf.load(p).id)
        elif top == "decisions" and p.suffix in (".yaml", ".yml"):
            ids.add(p.stem)
        elif top == "exceptions" and p.suffix in (".yaml", ".yml") and not status.startswith("D") and p.exists():
            from . import exceptions as exc
            found = exc.problems(exc.load(p), policy, args.as_of)
            if found:
                blocked = True
            notices.append(f"Exception {p.name}: " + ("⛔ " + "; ".join(found) if found else
                                                       "valid; it extends the condition's due date until it ends."))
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
    from . import remediate as rm
    results, proposals, suggestions = [], {}, []
    for agent_id in sorted(ids):
        if agent_id not in by_id:
            continue  # a decision for an agent that is being removed is checked below
        m = by_id[agent_id]
        r = ev.review(m, policy, args.as_of, _drafter(args.summarizer))
        decision_path = Path(args.decisions) / f"{agent_id}.yaml"
        recorded = load_decision(decision_path) if decision_path.exists() else None
        ok, why = gate_decision(r, recorded, args.as_of)
        rel = _rel(m.path)
        if not args.files:  # on a pull request: a newly claimed control needs its proof linked
            unproven = rm.new_claims_without_evidence(_base_manifest(args.base, rel), m.raw, r.tier, policy)
            if unproven:
                ok, why = False, (f"{why} " if ok else f"{why} Also: ") + (
                    "these controls are newly claimed with no evidence linked under evidence: "
                    + ", ".join(unproven) + ". Link the change ticket or configuration that proves each one.")
        results.append((r, ok, why))
        if r.findings and agent_id in edited:
            text = Path(m.path).read_text(encoding="utf-8")
            try:
                proposal = rm.propose(m, policy, args.as_of, text)
            except rm.GuardrailViolation as e:  # a proposal that breaks a guardrail is withheld, and said so
                notices.append(f"No fix proposed for {agent_id}: {report.md_safe(e)}")
                continue
            commentable = None if args.files else _commentable_lines(args.base, rel)
            found, leftover = rm.suggestion_comments(proposal, rel, text, commentable)
            suggestions += found
            proposals[agent_id] = (proposal, bool(found), leftover)
    removals = []
    for agent_id, raw in sorted(removed.items()):
        decision_path = Path(args.decisions) / f"{agent_id}.yaml"
        recorded = load_decision(decision_path) if decision_path.exists() else None
        ok, why = decommission_gate(agent_id, raw, recorded, args.as_of)
        removals.append((agent_id, str(raw.get("name", "")), ok, why))
    if not results and not removals and not notices:
        print("No agent manifests, decisions or review controls changed.")
        return 0
    comment = report.pr_comment(results, removals, notices, blocked, proposals)
    if args.suggestions:
        import json
        Path(args.suggestions).write_text(json.dumps(suggestions, indent=2), encoding="utf-8")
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
    from . import exceptions as exc
    from . import status as st
    export = st.read_export(args.export) if args.export and Path(args.export).exists() else None
    rep = st.build(mf.load_dir(args.agents), st.load_decisions(args.decisions), export, pol.load(args.policy),
                   args.as_of, exc.load_dir(args.exceptions), self_test=args.self_test)
    text = st.markdown(rep)
    if args.out:
        Path(args.out).write_text(text, encoding="utf-8")
    if args.json:
        import json
        Path(args.json).write_text(json.dumps(st.snapshot(rep), indent=2), encoding="utf-8")
    print(text)
    return 0 if rep.clean else 1


def _intake(repo: str | None) -> dict | None:
    if not repo:
        return None
    base = f"https://github.com/{repo}/issues/new"
    return {"exception": f"{base}?template=exception-request.yml", "dispute": f"{base}?template=finding-dispute.yml"}


def cmd_fix(args) -> int:
    """Draft the fixes for one agent. Writes the proposed manifest; never changes the original."""
    from . import remediate as rm
    policy = pol.load(args.policy)
    by_id = {m.id: m for m in mf.load_dir(args.agents)}
    if args.agent not in by_id:
        print(f"No agent {args.agent} in {args.agents}", file=sys.stderr)
        return 2
    m = by_id[args.agent]
    proposal = rm.propose(m, policy, args.as_of, Path(m.path).read_text(encoding="utf-8"))
    text = rm.markdown(proposal, intake=_intake(args.repo))
    if args.out:
        out = Path(args.out)
        out.mkdir(parents=True, exist_ok=True)
        (out / "proposal.md").write_text(text, encoding="utf-8")
        if proposal.patched_text:
            (out / Path(m.path).name).write_text(proposal.patched_text, encoding="utf-8")
    print(text)
    return 0


def cmd_remediate(args) -> int:
    """Draft fixes for live agents that need them now, one folder per agent, for the weekly run to
    turn into a fix branch and an issue for the owning team. It never applies a fix."""
    import json
    from . import exceptions as exc
    from . import remediate as rm
    from . import status as st
    policy = pol.load(args.policy)
    if not policy.remediation_enabled:
        print("Fix proposals are switched off in policy.yaml (remediation.enabled: false).")
        return 0
    manifests = mf.load_dir(args.agents)
    decisions = st.load_decisions(args.decisions)
    rep = st.build(manifests, decisions, None, policy, args.as_of, exc.load_dir(args.exceptions))
    by_id = {m.id: m for m in manifests}
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    written = []
    for a in rep.live:
        m, d = by_id[a.id], decisions[a.id]
        r = ev.review(m, policy, args.as_of)
        due = (d.conditions_accepted_on or d.decided_on) + dt.timedelta(days=policy.condition_due_days[r.tier])
        reasons = [i.text for i in a.issues if i.severity != st.WARNING]
        if r.conditions and 0 <= (due - args.as_of).days <= policy.propose_days_before_due:
            reasons.append(f"conditions {', '.join(f.id for f in r.conditions)} fall due {due}")
        if not reasons or not r.findings:
            continue
        try:
            proposal = rm.propose(m, policy, args.as_of, Path(m.path).read_text(encoding="utf-8"))
        except rm.GuardrailViolation as e:
            print(f"Withheld the proposal for {a.id}: {e}", file=sys.stderr)
            continue
        branch = f"fix/{a.id}"
        compare = f"https://github.com/{args.repo}/compare/main...{branch}?expand=1" if args.repo else None
        folder = out / a.id
        folder.mkdir(exist_ok=True)
        (folder / "issue.md").write_text(rm.markdown(proposal, compare if proposal.patched_text else None,
                                                     _intake(args.repo), reason="; ".join(x.rstrip(".") for x in reasons)), encoding="utf-8")
        if proposal.patched_text:
            (folder / "manifest.yaml").write_text(proposal.patched_text, encoding="utf-8")
        owner = m.raw.get("owner") or {}
        (folder / "meta.json").write_text(json.dumps(
            {"agent": a.id, "name": m.name, "path": _rel(m.path), "branch": branch,
             "has_change": bool(proposal.patched_text), "owner": owner.get("business"),
             "technical_owner": owner.get("technical"), "title": f"Proposed fixes: {a.id} {m.name}"},
            indent=2), encoding="utf-8")
        written.append(a.id)
    print(f"Drafted fix proposals for {len(written)} agent(s): {', '.join(written) or 'none'}.")
    return 0


def cmd_report(args) -> int:
    from . import execreport
    month = args.month or (args.as_of.replace(day=1) - dt.timedelta(days=1)).strftime("%Y-%m")
    text = execreport.monthly(month, execreport.load_history(args.history), pol.load(args.policy).organization)
    if args.out:
        Path(args.out).write_text(text, encoding="utf-8")
    print(text)
    return 0


def cmd_simulate(args) -> int:
    from . import simulate as sim
    policy = pol.load(args.policy)
    text = sim.run(Path(args.timeline), mf.load_dir(args.agents), Path(args.decisions), Path(args.export), policy)
    if args.out:
        Path(args.out).write_text(text, encoding="utf-8")
    if args.reports:
        folder = Path(args.reports)
        folder.mkdir(parents=True, exist_ok=True)
        for name, body in sim.reports(Path(args.timeline), mf.load_dir(args.agents), Path(args.decisions),
                                      Path(args.export), policy, policy.organization).items():
            (folder / name).write_text(body, encoding="utf-8")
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
    g.add_argument("--suggestions", help="Write one-click fix suggestions for the pull request here (JSON)")

    s = sub.add_parser("status", help="Is every live agent still approved? Lifecycle and inventory report")
    common(s, dt.date.today())
    s.add_argument("--decisions", default=str(ROOT / "decisions"))
    s.add_argument("--export", default=str(ROOT / "inventory" / "identity_export.csv"),
                   help="Identity provider export of identities tagged as AI agents")
    s.add_argument("--out", help="Also write the report here")
    s.add_argument("--exceptions", default=str(ROOT / "exceptions"), help="Folder of signed exceptions")
    s.add_argument("--self-test", action="store_true", help="Also plant the known flaws and confirm each is caught")
    s.add_argument("--json", help="Write the week's numbers here, for the monthly report")

    fx = sub.add_parser("fix", help="Draft fixes for one agent (a person applies them)")
    common(fx, dt.date.today())
    fx.add_argument("agent", help="Agent ID, such as AG-04")
    fx.add_argument("--out", help="Write proposal.md and the proposed manifest here")
    fx.add_argument("--repo", help="owner/name, for links to the exception and dispute forms")

    rmd = sub.add_parser("remediate", help="Draft fixes for every live agent that needs one now")
    common(rmd, dt.date.today())
    rmd.add_argument("--decisions", default=str(ROOT / "decisions"))
    rmd.add_argument("--exceptions", default=str(ROOT / "exceptions"))
    rmd.add_argument("--out", required=True)
    rmd.add_argument("--repo", help="owner/name, for the compare and form links")

    sm = sub.add_parser("simulate", help="Run the inventory through a fictional timeline, month by month")
    common(sm, ev.AS_OF)
    sm.add_argument("--timeline", default=str(ROOT / "simulation" / "timeline.yaml"))
    sm.add_argument("--decisions", default=str(ROOT / "decisions"))
    sm.add_argument("--export", default=str(ROOT / "inventory" / "identity_export.csv"))
    sm.add_argument("--out")
    sm.add_argument("--reports", help="Also write the monthly executive reports from scenario B to this folder")

    rp = sub.add_parser("report", help="Monthly report for executives, from the weekly status history")
    common(rp, dt.date.today())
    rp.add_argument("--history", required=True, help="Weekly snapshots, one JSON object per line")
    rp.add_argument("--month", help="YYYY-MM (default: the month before --as-of)")
    rp.add_argument("--out")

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
        if args.command == "report":
            return cmd_report(args)
        if args.command == "fix":
            return cmd_fix(args)
        if args.command == "remediate":
            return cmd_remediate(args)
        print(report.checks_catalog())
        return 0
    except mf.ManifestError as exc:
        print(exc, file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())

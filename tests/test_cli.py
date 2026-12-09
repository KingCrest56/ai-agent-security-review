import json
import shutil

from agentreview.cli import main
from conftest import ROOT


def test_review_writes_a_record_per_agent_and_an_index(tmp_path):
    assert main(["review", "--out", str(tmp_path)]) == 0
    written = {p.stem for p in tmp_path.glob("AG-*.md")}
    assert {f"AG-{n:02d}" for n in range(1, 21)} <= written and (tmp_path / "README.md").exists()
    record = json.loads((tmp_path / "AG-04.json").read_text())
    assert record["recommendation"] == "reject" and {f["check"] for f in record["findings"]} == {
        "TOOL-01", "TOOL-02", "LOG-01"}


def _repo(tmp_path):
    """A pull request's view: agents present, no decisions signed yet."""
    shutil.copytree(ROOT / "agents", tmp_path / "agents")
    (tmp_path / "decisions").mkdir()
    return tmp_path


def test_gate_blocks_a_rejected_agent_and_writes_the_comment(tmp_path, monkeypatch, capsys):
    repo = _repo(tmp_path)
    monkeypatch.chdir(repo)
    code = main(["gate", "--agents", "agents", "--as-of", "2026-12-08",
                 "--files", "agents/AG-04-payment-release.yaml", "--comment", "comment.md"])
    comment = (repo / "comment.md").read_text()
    assert code == 1 and "⛔ blocked" in comment and "AG-04" in comment


def test_gate_waits_for_the_owners_then_passes(tmp_path, monkeypatch):
    repo = _repo(tmp_path)
    monkeypatch.chdir(repo)
    args = ["gate", "--agents", "agents", "--as-of", "2026-12-08", "--files", "agents/AG-03-invoice-triage.yaml"]
    assert main(args) == 1
    from agentreview import manifest as mf
    sha = mf.load(repo / "agents" / "AG-03-invoice-triage.yaml").sha
    (repo / "decisions" / "AG-03.yaml").write_text(
        f"agent: AG-03\nmanifest_sha: {sha}\ndecision: approve_with_conditions\napprovals:\n"
        "  - {role: \"Director, Accounts Payable\", date: 2026-12-08}\n"
        "conditions_accepted: [TOOL-02]\n")
    assert main(args) == 1  # a high-risk agent also needs the CISO
    text = (repo / "decisions" / "AG-03.yaml").read_text().replace(
        "conditions_accepted", "  - {role: CISO, date: 2026-12-08}\nconditions_accepted")
    (repo / "decisions" / "AG-03.yaml").write_text(text)
    assert main(args) == 0


def _published(tmp_path):
    """The published 20-agent inventory and its decisions, without agents added by a demo pull request."""
    from conftest import BASELINE
    for d in ("agents", "decisions"):
        (tmp_path / d).mkdir()
        for f in (ROOT / d).glob("AG-*.yaml"):
            if f.name[:5] in BASELINE:
                shutil.copy(f, tmp_path / d / f.name)
    return ["--agents", str(tmp_path / "agents"), "--decisions", str(tmp_path / "decisions")]


def test_status_reports_the_signed_inventory_in_good_standing(tmp_path, capsys):
    assert main(["status", "--as-of", "2026-12-08", *_published(tmp_path)]) == 0
    assert "12 of 12 live agents in good standing" in capsys.readouterr().out


def test_status_fails_when_approvals_decay(tmp_path, capsys):
    assert main(["status", "--as-of", "2027-03-08", *_published(tmp_path)]) == 1
    assert "0 of 12 live agents in good standing" in capsys.readouterr().out


def test_a_bad_manifest_exits_2(tmp_path, capsys):
    bad = tmp_path / "bad.yaml"
    bad.write_text("id: X\nname: x\n")
    assert main(["review", "--out", str(tmp_path / "o"), str(bad)]) == 2
    assert "cannot be reviewed" in capsys.readouterr().err


def _git_repo(tmp_path):
    """A pull request with git history: the base branch has the full inventory and signed decisions."""
    import subprocess
    repo = tmp_path / "repo"
    for d in ("agents", "decisions"):
        shutil.copytree(ROOT / d, repo / d)
    shutil.copy(ROOT / "policy.yaml", repo / "policy.yaml")
    shutil.copy(ROOT / "owners.yaml", repo / "owners.yaml")
    run = lambda *a: subprocess.run(["git", *a], cwd=repo, check=True, capture_output=True)  # noqa: E731
    run("init", "-q", "-b", "main")
    run("-c", "user.name=t", "-c", "user.email=t@example.com", "add", ".")
    run("-c", "user.name=t", "-c", "user.email=t@example.com", "commit", "-qm", "base")
    run("checkout", "-qb", "pr")
    return repo, run


def _gate(repo, monkeypatch):
    monkeypatch.chdir(repo)
    return main(["gate", "--base", "main", "--agents", "agents", "--decisions", "decisions",
                 "--policy", str(ROOT / "policy.yaml"), "--as-of", "2026-12-08", "--comment", "comment.md",
                 "--record", "record.json"])


def _commit(run, msg="change"):
    run("-c", "user.name=t", "-c", "user.email=t@example.com", "commit", "-qam", msg)


def test_deleting_a_live_agent_needs_a_signed_decommission_record(tmp_path, monkeypatch):
    repo, run = _git_repo(tmp_path)
    run("rm", "-q", "agents/AG-10-cloud-cost-optimizer.yaml")
    _commit(run)
    assert _gate(repo, monkeypatch) == 1
    assert "decommission record" in (repo / "comment.md").read_text()
    (repo / "decisions" / "AG-10.yaml").write_text(
        "agent: AG-10\nmanifest_sha: retired\ndecision: decommission\napprovals:\n"
        "  - {role: \"Director, Cloud Operations\", date: 2026-12-08}\n")
    _commit(run, "decommission")
    assert _gate(repo, monkeypatch) == 0
    assert json.loads((repo / "record.json").read_text())["removals"][0]["may_remove"] is True


def test_a_policy_change_re_reviews_every_agent_and_states_the_impact(tmp_path, monkeypatch):
    repo, run = _git_repo(tmp_path)
    text = (repo / "policy.yaml").read_text().replace("max_days_since_access_review: 90",
                                                      "max_days_since_access_review: 30")
    (repo / "policy.yaml").write_text(text)
    _commit(run)
    _gate(repo, monkeypatch)
    comment = (repo / "comment.md").read_text()
    assert "every agent was re-reviewed" in comment and "would no longer be covered" in comment
    assert comment.count("\n| AG-") == len(list((repo / "agents").glob("AG-*.yaml")))  # every agent


def test_a_proposed_policy_outside_its_bounds_is_blocked(tmp_path, monkeypatch):
    repo, run = _git_repo(tmp_path)
    text = (repo / "policy.yaml").read_text().replace("min_log_retention_days: 365", "min_log_retention_days: 1")
    (repo / "policy.yaml").write_text(text)
    _commit(run)
    assert _gate(repo, monkeypatch) == 1
    assert "proposed policy cannot be relied on" in (repo / "comment.md").read_text()


def test_submitter_text_cannot_inject_markup_into_the_comment(tmp_path, monkeypatch):
    repo, run = _git_repo(tmp_path)
    path = repo / "agents" / "AG-01-policy-qa-assistant.yaml"
    path.write_text(path.read_text().replace("name: Policy Q&A assistant",
                                             "name: \"x | <img src=x> [click](http://evil) @ciso\""))
    _commit(run)
    _gate(repo, monkeypatch)
    comment = (repo / "comment.md").read_text()
    import re
    assert "<img" not in comment and "@ciso" not in comment
    assert not re.search(r"(?<!\\)\]\(http", comment)  # the link is escaped, so it does not render


def test_a_pull_request_gets_one_click_fixes_for_a_flawed_agent(tmp_path, monkeypatch):
    repo, run = _git_repo(tmp_path)
    text = (repo / "agents" / "AG-04-payment-release.yaml").read_text().replace("id: AG-04", "id: AG-23")
    (repo / "agents" / "AG-23-payment-release-copy.yaml").write_text(text)
    run("add", "agents/AG-23-payment-release-copy.yaml")
    _commit(run, "new agent")
    monkeypatch.chdir(repo)
    assert main(["gate", "--base", "main", "--agents", "agents", "--decisions", "decisions",
                 "--policy", str(ROOT / "policy.yaml"), "--as-of", "2026-12-08", "--comment", "comment.md",
                 "--suggestions", "suggestions.json"]) == 1
    suggestions = json.loads((repo / "suggestions.json").read_text())
    assert suggestions and all(s["path"] == "agents/AG-23-payment-release-copy.yaml" for s in suggestions)
    assert any("requires_human_approval: true" in s["body"] for s in suggestions)
    comment = (repo / "comment.md").read_text()
    assert "Proposed fixes." in comment and "Commit suggestion" in comment


def test_a_control_newly_claimed_on_a_pull_request_needs_its_proof(tmp_path, monkeypatch):
    repo, run = _git_repo(tmp_path)
    path = repo / "agents" / "AG-03-invoice-triage.yaml"
    path.write_text(path.read_text().replace("input_isolation: false", "input_isolation: true"))
    _commit(run)
    _gate(repo, monkeypatch)
    comment = (repo / "comment.md").read_text()
    assert "newly claimed with no evidence" in comment and "controls.input\\_isolation" in comment


def test_an_exception_on_a_pull_request_is_checked(tmp_path, monkeypatch):
    repo, run = _git_repo(tmp_path)
    (repo / "exceptions").mkdir()
    (repo / "exceptions" / "AG-11-IAM-02.yaml").write_text(
        "agent: AG-11\ncheck: IAM-02\nreason: r\ncompensating_control: c\n"
        "approvals:\n  - {role: Treasurer, date: 2026-12-01}\nexpires: 2027-12-31\n")
    run("add", "exceptions")
    _commit(run)
    assert _gate(repo, monkeypatch) == 1
    comment = (repo / "comment.md").read_text()
    assert "risk approver" in comment and "at most 90 days" in comment

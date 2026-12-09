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


def test_status_reports_the_signed_inventory_in_good_standing(capsys):
    assert main(["status", "--as-of", "2026-12-08"]) == 0
    assert "12 of 12 live agents in good standing" in capsys.readouterr().out


def test_status_fails_when_approvals_decay(capsys):
    assert main(["status", "--as-of", "2027-03-08"]) == 1
    assert "0 of 12 live agents in good standing" in capsys.readouterr().out


def test_a_bad_manifest_exits_2(tmp_path, capsys):
    bad = tmp_path / "bad.yaml"
    bad.write_text("id: X\nname: x\n")
    assert main(["review", "--out", str(tmp_path / "o"), str(bad)]) == 2
    assert "cannot be reviewed" in capsys.readouterr().err

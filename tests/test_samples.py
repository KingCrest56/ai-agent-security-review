"""The published decision records must be exactly what the current code produces.

If a change alters them, run scripts/regenerate.sh and commit the result.
"""

import yaml

from agentreview.cli import main
from conftest import ROOT


def test_published_reviews_and_catalogue_reproduce_exactly(tmp_path, capsys):
    expected = yaml.safe_load((ROOT / "eval" / "expected.yaml").read_text())
    assert main(["review", "--as-of", "2026-12-08", "--out", str(tmp_path)]) == 0
    for agent_id in expected:
        for ext in ("md", "json"):
            published = (ROOT / "reviews" / f"{agent_id}.{ext}").read_text(encoding="utf-8")
            assert (tmp_path / f"{agent_id}.{ext}").read_text(encoding="utf-8") == published, f"{agent_id}.{ext}"
    capsys.readouterr()
    assert main(["checks"]) == 0
    assert capsys.readouterr().out == (ROOT / "CHECKS.md").read_text(encoding="utf-8")

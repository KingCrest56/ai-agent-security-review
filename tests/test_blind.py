"""The independent blind test, re-run against the current code (eval/blind/)."""

import importlib.util

from conftest import ROOT


def _script():
    spec = importlib.util.spec_from_file_location("blind_rerun", ROOT / "scripts" / "blind_rerun.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_no_blind_case_is_approved_as_submitted_or_more_lenient_than_the_key_when_honest(tmp_path, monkeypatch):
    br = _script()
    monkeypatch.setattr(br, "BLIND", tmp_path)
    import shutil
    shutil.copytree(ROOT / "eval" / "blind", tmp_path, dirs_exist_ok=True)
    br.main()
    text = (tmp_path / "results.md").read_text()
    assert "| Approved outright | 10 of 12 | 0 of 12 as submitted (12 refused at intake) |" in text
    assert "| More lenient than the independent key | 12 of 12 | 0 of 12 (gaps filled honestly) |" in text


def test_the_published_blind_results_are_current(tmp_path, monkeypatch):
    br = _script()
    import shutil
    shutil.copytree(ROOT / "eval" / "blind", tmp_path, dirs_exist_ok=True)
    monkeypatch.setattr(br, "BLIND", tmp_path)
    br.main()
    assert (tmp_path / "results.md").read_text() == (ROOT / "eval" / "blind" / "results.md").read_text()
